"""Tests for the video dubbing pipeline (pure timing + ffmpeg integration)."""

from __future__ import annotations

import math
import shutil
import subprocess
import tempfile
from pathlib import Path

import pytest

from engine import dub
from engine.asr import Segment
from engine.wav import write_wav


# ---------------------------------------------------------------- pure logic


def test_compute_atempo_speeds_up_only_when_needed() -> None:
    assert dub.compute_atempo(4.0, 5.0, 1.6) == 1.0      # fits already
    assert dub.compute_atempo(10.0, 5.0, 1.6) == 1.6     # clamped
    assert dub.compute_atempo(6.0, 5.0, 1.6) == 1.2      # exact fit
    assert dub.compute_atempo(0.0, 5.0, 1.6) == 1.0      # degenerate guard
    assert dub.compute_atempo(5.0, 0.0, 1.6) == 1.0


def test_plan_timeline_no_collision() -> None:
    placements = dub.plan_timeline(
        starts=[0.0, 3.0], ends=[2.0, 5.0], dub_durations=[1.5, 1.0]
    )
    assert [p[0] for p in placements] == [0.0, 3.0]
    assert all(p[1] == 1.0 for p in placements)
    assert all(not p[2] for p in placements)


def test_plan_timeline_speeds_up_on_collision() -> None:
    # segment 0 occupies 0..2s but the dub needs 4s -> must speed up
    placements = dub.plan_timeline(
        starts=[0.0, 2.0], ends=[2.0, 4.0], dub_durations=[4.0, 1.0], max_speedup=2.0
    )
    atempo_0 = placements[0][1]
    assert atempo_0 >= 1.9  # close to the clamp
    assert placements[0][2] is False  # 4.0 / ~2.0 fits the 2s slot


def test_plan_timeline_flags_overflow() -> None:
    placements = dub.plan_timeline(
        starts=[0.0], ends=[1.0], dub_durations=[10.0], max_speedup=1.2
    )
    assert placements[0][2] is True  # 10 / 1.2 > 1s slot -> overflow flagged


# ---------------------------------------------------------------- ffmpeg


def _ffmpeg_available() -> bool:
    return shutil.which("ffmpeg") is not None and shutil.which("ffprobe") is not None


def _make_test_video(path: Path, seconds: float = 2.0) -> None:
    subprocess.run(
        [
            "ffmpeg", "-y",
            "-f", "lavfi", "-i", f"testsrc=duration={seconds}:size=128x72:rate=10",
            "-f", "lavfi", "-i", f"sine=frequency=440:duration={seconds}",
            "-c:v", "libx264", "-pix_fmt", "yuv420p", "-c:a", "aac",
            "-shortest", str(path),
        ],
        check=True, capture_output=True,
    )


def _fake_tts(text: str, options, out_path: Path) -> Path:
    sr = 16000
    samples = [0.2 * math.sin(i / 12.0) for i in range(sr)]  # 1 s tone
    wav = write_wav(samples, sample_rate=sr)
    target = out_path.with_suffix(".wav")
    target.write_bytes(wav)
    return target


def test_probe_duration_and_extract(tmp_path) -> None:
    if not _ffmpeg_available():
        pytest.skip("ffmpeg not installed")
    video = tmp_path / "clip.mp4"
    _make_test_video(video, 2.0)
    duration = dub.probe_duration(str(video))
    assert 1.8 <= duration <= 2.4
    wav = dub.extract_audio(str(video), str(tmp_path / "audio.wav"))
    assert Path(wav).exists() and Path(wav).stat().st_size > 1000


def test_dub_video_end_to_end_with_fake_models(tmp_path) -> None:
    if not _ffmpeg_available():
        pytest.skip("ffmpeg not installed")
    video = tmp_path / "clip.mp4"
    _make_test_video(video, 3.0)
    output = tmp_path / "dubbed.mp4"

    def fake_asr(audio_path: str, options):
        return (
            [Segment(0.2, 1.2, "hello there"), Segment(1.5, 2.6, "second line")],
            "en",
        )

    def fake_translate(texts, src, tgt):
        assert texts == ["hello there", "second line"]
        return ["నమస్కారం", "ధన్యవాదాలు"]

    options = dub.DubOptions(target_lang="te", keep_background=True)
    report = dub.dub_video(
        str(video), str(output), options,
        asr_fn=fake_asr, translate_fn=fake_translate, tts_fn=_fake_tts,
    )
    assert output.exists() and output.stat().st_size > 5000
    assert report.source_lang == "en"
    assert report.target_lang == "te"
    assert len(report.segments) == 2
    assert report.segments[0].translation == "నమస్కారం"
    assert dub.probe_duration(str(output)) > 2.5


def test_dub_video_without_speech_fails(tmp_path) -> None:
    video = tmp_path / "clip.mp4"
    if not _ffmpeg_available():
        pytest.skip("ffmpeg not installed")
    _make_test_video(video, 1.0)

    def silent_asr(audio_path: str, options):
        return ([], "en")

    with pytest.raises(dub.DubError, match="no speech"):
        dub.dub_video(
            str(video), str(tmp_path / "out.mp4"),
            dub.DubOptions(), asr_fn=silent_asr,
        )


def test_dub_video_requires_ffmpeg(tmp_path, monkeypatch) -> None:
    monkeypatch.setattr(dub, "_require_ffmpeg", lambda: None)
    monkeypatch.setattr(dub.shutil, "which", lambda name: None)
    with pytest.raises(dub.DubError, match="ffmpeg"):
        dub.dub_video("in.mp4", "out.mp4", dub.DubOptions(), asr_fn=lambda p, o: ([], "en"))
