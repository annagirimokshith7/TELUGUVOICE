"""Neural Telugu TTS via the Microsoft Edge Read-Aloud service.

The offline formant engine stays the always-available baseline; this
module adds human-sounding neural voices on top:

* ``te-IN-ShrutiNeural`` — female, warm narration (short name "shruti")
* ``te-IN-MohanNeural``  — male, conversational   (short name "mohan")

Synthesis goes through the keyless Edge Read-Aloud endpoint via the
optional ``edge-tts`` dependency (install extra ``teluguvoice[neural]``)
and returns MP3 audio (24 kHz / 48 kbps mono).  Every failure mode —
missing package, network trouble, empty stream — raises
:class:`NeuralEngineError` so callers can decide whether to fall back to
the offline engine.
"""

from __future__ import annotations

import asyncio
from dataclasses import dataclass

RATE_MIN = 0.5
RATE_MAX = 1.5
SYNTHESIS_TIMEOUT_S = 30.0

VOICES: dict[str, str] = {
    "shruti": "te-IN-ShrutiNeural",
    "mohan": "te-IN-MohanNeural",
}
DEFAULT_VOICE = "shruti"


class NeuralEngineError(RuntimeError):
    """Raised when neural synthesis is unavailable or fails."""


@dataclass(frozen=True)
class NeuralResult:
    """A successful neural synthesis."""

    mp3: bytes
    voice: str
    rate: float


def rate_string(rate: float) -> str:
    """Map a 0.5–1.5 duration multiplier onto edge-tts signed percent."""
    clamped = min(RATE_MAX, max(RATE_MIN, rate))
    return f"{round((clamped - 1.0) * 100):+d}%"


def resolve_voice(voice: str) -> str:
    """Return the catalog voice id for a short name; raise on unknown."""
    key = (voice or "").strip().lower()
    if key not in VOICES:
        known = ", ".join(sorted(VOICES))
        raise NeuralEngineError(f"unknown voice {voice!r} (known: {known})")
    return VOICES[key]


def _load_edge_tts():
    """Import edge-tts lazily so the offline engine never needs it."""
    try:
        import edge_tts
    except ImportError as error:
        raise NeuralEngineError(
            "edge-tts is not installed — install teluguvoice[neural]"
        ) from error
    return edge_tts


async def synthesize_mp3(
    text: str, voice: str = DEFAULT_VOICE, rate: float = 1.0
) -> bytes:
    """Synthesize ``text`` to MP3 bytes via the Edge Read-Aloud service."""
    if not text or not text.strip():
        raise NeuralEngineError("text must contain pronounceable content")
    catalog_voice = resolve_voice(voice)
    edge_tts = _load_edge_tts()
    chunks: list[bytes] = []
    try:
        communicate = edge_tts.Communicate(
            text, catalog_voice, rate=rate_string(rate)
        )

        async def _drain() -> None:
            async for chunk in communicate.stream():
                if chunk["type"] == "audio":
                    chunks.append(chunk["data"])

        await asyncio.wait_for(_drain(), timeout=SYNTHESIS_TIMEOUT_S)
    except NeuralEngineError:
        raise
    except Exception as error:
        raise NeuralEngineError(f"neural synthesis failed: {error}") from error
    if not chunks:
        raise NeuralEngineError("no audio received from the neural service")
    return b"".join(chunks)


def synthesize_neural(
    text: str, voice: str = DEFAULT_VOICE, rate: float = 1.0
) -> NeuralResult:
    """Blocking wrapper around :func:`synthesize_mp3` for the CLI."""
    mp3 = asyncio.run(synthesize_mp3(text, voice=voice, rate=rate))
    return NeuralResult(mp3=mp3, voice=voice, rate=rate)
