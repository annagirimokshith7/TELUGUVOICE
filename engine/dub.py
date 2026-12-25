"""Video dubbing pipeline: extract -> transcribe -> translate -> speak -> mux.

A local, keyless re-implementation of the architecture popularized by
AI4Bharat's Chitralekha and SoniTranslate::

    video --ffmpeg--> audio (16 kHz mono)
          --faster-whisper--> timed source segments
          --IndicTrans2--> translated segments
          --engine TTS (IndicF5 / OmniVoice / MMS / ...)--> dubbed clips
          --ffmpeg--> re-timed mix muxed onto the original video

Only ``ffmpeg``/``ffprobe`` (system binaries) are hard requirements; the
ASR / translation / TTS pieces are lazy imports with actionable errors.
All pure logic (timing fitting) is in small functions covered by tests.
"""

from __future__ import annotations

import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

#: Minimum silence kept between consecutive dubbed segments (seconds).
SEGMENT_GAP_S = 0.15
#: Speed-up clamp when a dubbed clip is longer than its slot (atempo).
DEFAULT_MAX_SPEEDUP = 1.6


class DubError(RuntimeError):
    """Raised when the dubbing pipeline cannot complete."""


@dataclass
class DubOptions:
    """User-facing dubbing configuration."""

    target_lang: str = "te"
    source_lang: str | None = None       # ASR hint; None = auto-detect
    engine: str | None = None            # synthesis engine; None = auto
    voice: str | None = None
    ref_audio: str | None = None         # voice-clone reference clip
    ref_text: str | None = None
    keep_background: bool = True         # mix original audio under the dub
    background_volume: float = 0.12      # original audio level when kept
    max_speedup: float = DEFAULT_MAX_SPEEDUP
    asr_model: str = "small"


@dataclass
class DubSegment:
    """One planned dubbed segment."""

    index: int
    start: float
    end: float
    source: str
    translation: str
    audio_path: str
    duration: float
    atempo: float = 1.0
    overflow: bool = False               # dub runs past the slot end


@dataclass
class DubReport:
    """Result metadata for UIs and logs."""

    output: str
    source_lang: str
    target_lang: str
    engine: str
    voice: str
    segments: list[DubSegment] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


# ---------------------------------------------------------------------------
# ffmpeg helpers
# ---------------------------------------------------------------------------


def _require_ffmpeg() -> None:
    if shutil.which("ffmpeg") is None or shutil.which("ffprobe") is None:
        raise DubError(
            "ffmpeg/ffprobe are required for dubbing — install ffmpeg "
            "(https://ffmpeg.org) and make sure both are on PATH"
        )


def _run(args: list[str]) -> None:
    _require_ffmpeg()
    try:
        subprocess.run(args, check=True, capture_output=True, text=True)
    except subprocess.CalledProcessError as error:
        tail = (error.stderr or "")[-800:]
        raise DubError(f"ffmpeg failed ({' '.join(args[:3])}...): {tail}") from error


def extract_audio(video: str, wav_out: str, sample_rate: int = 16000) -> str:
    """Extract mono speech-band audio from ``video`` into ``wav_out``."""
    _run(
        [
            "ffmpeg", "-y", "-i", video,
            "-vn", "-ac", "1", "-ar", str(sample_rate),
            "-acodec", "pcm_s16le", wav_out,
        ]
    )
    return wav_out


def probe_duration(path: str) -> float:
    """Media duration in seconds via ffprobe."""
    _require_ffmpeg()
    result = subprocess.run(
        [
            "ffprobe", "-v", "error", "-show_entries", "format=duration",
            "-of", "default=nw=1:nk=1", path,
        ],
        capture_output=True, text=True, check=True,
    )
    try:
        return float(result.stdout.strip())
    except ValueError as error:
        raise DubError(f"could not probe duration of {path!r}") from error


# ---------------------------------------------------------------------------
# Pure timing helpers (unit-tested without ffmpeg)
# ---------------------------------------------------------------------------


def compute_atempo(dub_seconds: float, slot_seconds: float, max_speedup: float) -> float:
    """ffmpeg ``atempo`` value needed to fit ``dub_seconds`` into ``slot_seconds``.

    Always >= 1.0 (atempo only speeds up); capped at ``max_speedup``.
    """
    if slot_seconds <= 0 or dub_seconds <= 0:
        return 1.0
    ratio = dub_seconds / slot_seconds
    if ratio <= 1.0:
        return 1.0
    return round(min(ratio, max(1.0, max_speedup)), 3)


def plan_timeline(
    starts: list[float],
    ends: list[float],
    dub_durations: list[float],
    max_speedup: float = DEFAULT_MAX_SPEEDUP,
    gap: float = SEGMENT_GAP_S,
) -> list[tuple[float, float, bool]]:
    """Place dubbed clips on the original timeline.

    Returns ``(placement_start, atempo, overflow)`` per segment.  A clip
    may use the natural gap after its slot (up to the next segment's
    start minus ``gap``); when it is still too long it is sped up
    (clamped at ``max_speedup``) and, if that is not enough, the clip
    overflows (flagged) rather than colliding.
    """
    placements: list[tuple[float, float, bool]] = []
    count = len(starts)
    for index in range(count):
        start = starts[index]
        if index + 1 < count:
            limit = max(ends[index], starts[index + 1] - gap)
        else:
            limit = ends[index]
        slot = max(limit - start, 0.2)
        atempo = compute_atempo(dub_durations[index], slot, max_speedup)
        fitted = dub_durations[index] / atempo
        overflow = fitted > slot + 0.01
        placements.append((start, atempo, overflow))
    return placements


# ---------------------------------------------------------------------------
# Default ASR / translation / TTS hooks
# ---------------------------------------------------------------------------


def _default_asr(audio_wav: str, options: DubOptions):
    from engine import asr

    return asr.transcribe(
        audio_wav, language=options.source_lang, model_size=options.asr_model
    )


def _default_translate(texts: list[str], src: str, tgt: str) -> list[str]:
    from engine import translate

    return translate.translate_texts(texts, src, tgt)


def _default_tts(text: str, options: DubOptions, out_path: Path) -> Path:
    from engine import tts

    result = tts.speak(
        text,
        language=options.target_lang,
        engine=options.engine,
        voice=options.voice,
        ref_audio=options.ref_audio,
        ref_text=options.ref_text,
    )
    suffix = f".{result.extension}"
    path = out_path.with_suffix(suffix)
    path.write_bytes(result.audio)
    return path


# ---------------------------------------------------------------------------
# Pipeline
# ---------------------------------------------------------------------------


def dub_video(
    video: str,
    output: str,
    options: DubOptions | None = None,
    asr_fn=None,
    translate_fn=None,
    tts_fn=None,
    progress=None,
) -> DubReport:
    """Dub ``video`` into ``options.target_lang`` and write ``output``.

    ``asr_fn(audio_path) -> (segments, lang)``, ``translate_fn(texts, src,
    tgt) -> list[str]`` and ``tts_fn(text, options, path) -> Path`` are
    injectable for tests; defaults wire the engine modules together.
    ``progress(stage, detail)`` receives human-readable stage updates.
    """
    options = options or DubOptions()
    _require_ffmpeg()
    report = DubReport(
        output=output, source_lang="?", target_lang=options.target_lang,
        engine=options.engine or "auto", voice=options.voice or "auto",
    )

    def emit(stage: str, detail: str = "") -> None:
        if progress:
            progress(stage, detail)

    workdir = Path(tempfile.mkdtemp(prefix="teluguvoice-dub-"))
    try:
        emit("extract", "extracting audio")
        audio_wav = extract_audio(video, str(workdir / "source.wav"))
        original_duration = probe_duration(video)

        emit("asr", "transcribing")
        segments, src_lang = (asr_fn or _default_asr)(audio_wav, options)
        report.source_lang = src_lang
        segments = [segment for segment in segments if segment.text.strip()]
        if not segments:
            raise DubError("no speech detected in the input video")

        emit("translate", f"{len(segments)} segments")
        translations = (translate_fn or _default_translate)(
            [segment.text for segment in segments], src_lang, options.target_lang
        )

        emit("tts", "synthesizing dubbed clips")
        clip_paths: list[Path] = []
        for index, segment in enumerate(segments):
            clip = (tts_fn or _default_tts)(
                translations[index], options, workdir / f"seg_{index:04d}"
            )
            clip_paths.append(clip)

        emit("fit", "fitting clips to the timeline")
        durations = [probe_duration(str(path)) for path in clip_paths]
        placements = plan_timeline(
            [segment.start for segment in segments],
            [segment.end for segment in segments],
            durations,
            max_speedup=options.max_speedup,
        )
        for index, (start, atempo, overflow) in enumerate(placements):
            report.segments.append(
                DubSegment(
                    index=index,
                    start=start,
                    end=segments[index].end,
                    source=segments[index].text,
                    translation=translations[index],
                    audio_path=str(clip_paths[index]),
                    duration=durations[index],
                    atempo=atempo,
                    overflow=overflow,
                )
            )
            if overflow:
                report.warnings.append(
                    f"segment {index} overflows its slot even at {atempo}x speed"
                )

        emit("mux", "building the dubbed track")
        mixed_wav = _build_mix(
            audio_wav, clip_paths, placements, options, original_duration, workdir
        )
        _mux_video(video, mixed_wav, output)
        emit("done", output)
        return report
    finally:
        shutil.rmtree(workdir, ignore_errors=True)


def _build_mix(
    audio_wav: str,
    clips: list[Path],
    placements: list[tuple[float, float, bool]],
    options: DubOptions,
    original_duration: float,
    workdir: Path,
) -> str:
    """Assemble the dubbed track with ffmpeg and return the WAV path."""
    args: list[str] = ["ffmpeg", "-y"]
    filters: list[str] = []
    if options.keep_background:
        args += ["-i", audio_wav]
        bg = 0
        filters.append(f"[{bg}:a]volume={options.background_volume}[bg]")
        base_label = "[bg]"
    else:
        args += [
            "-f", "lavfi", "-i",
            f"anullsrc=r=16000:cl=mono:d={original_duration:.3f}",
        ]
        bg = 0
        base_label = f"[{bg}:a]"
    for index, (path, (start, atempo, _overflow)) in enumerate(zip(clips, placements)):
        args += ["-i", str(path)]
        input_index = index + 1
        chain = f"[{input_index}:a]"
        steps: list[str] = []
        if atempo > 1.001:
            steps.append(f"atempo={atempo}")
        delay_ms = int(round(start * 1000))
        steps.append(f"adelay={delay_ms}:all=1")
        filters.append(f"{chain}{','.join(steps)}[s{index}]")
    mix_inputs = base_label + "".join(f"[s{i}]" for i in range(len(clips)))
    filters.append(
        f"{mix_inputs}amix=inputs={len(clips) + 1}:normalize=0[mix]"
    )
    script = workdir / "filters.txt"
    script.write_text(";".join(filters), encoding="utf-8")
    mixed = str(workdir / "mixed.wav")
    args += [
        "-filter_complex_script", str(script),
        "-map", "[mix]", "-ac", "1", "-ar", "16000",
        "-acodec", "pcm_s16le", mixed,
    ]
    _run(args)
    return mixed


def _mux_video(video: str, mixed_wav: str, output: str) -> None:
    _run(
        [
            "ffmpeg", "-y", "-i", video, "-i", mixed_wav,
            "-map", "0:v:0", "-map", "1:a:0",
            "-c:v", "copy", "-c:a", "aac", "-b:a", "192k",
            "-shortest", output,
        ]
    )
