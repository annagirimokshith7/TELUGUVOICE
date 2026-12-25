"""Speech recognition for the dubbing pipeline via faster-whisper.

``faster-whisper`` (CTranslate2) transcribes 4x faster than
openai-whisper and runs on CPU with int8 or on CUDA with fp16 — on the
RTX 4050 a ``small`` model transcribes Indic speech near real time.
Install: ``pip install faster-whisper``.
"""

from __future__ import annotations

from typing import NamedTuple

from engine import devices


class Segment(NamedTuple):
    """One timed transcript segment."""

    start: float
    end: float
    text: str


def available() -> bool:
    """True when faster-whisper is importable."""
    try:
        import faster_whisper  # noqa: F401
    except ImportError:
        return False
    return True


def transcribe(
    path: str,
    language: str | None = None,
    model_size: str = "small",
    device: str | None = None,
) -> tuple[list[Segment], str]:
    """Transcribe ``path``; returns (segments, detected_language)."""
    if not available():
        raise RuntimeError(
            "transcription needs faster-whisper — pip install faster-whisper"
        )
    from faster_whisper import WhisperModel

    device = device or devices.best_device()
    compute_type = "float16" if device == "cuda" else "int8"
    model = WhisperModel(model_size, device=device, compute_type=compute_type)
    segments, info = model.transcribe(
        str(path),
        language=language,
        vad_filter=True,
        vad_parameters={"min_silence_duration_ms": 300},
    )
    out = [
        Segment(segment.start, segment.end, segment.text.strip())
        for segment in segments
        if segment.text and segment.text.strip()
    ]
    return out, info.language or "unknown"
