"""TELUGUVOICE FastAPI backend.

Endpoints:

* ``GET  /api/health``   — service/version probe.
* ``GET  /api/engines``  — engine catalogue and neural voices.
* ``POST /api/phonemes`` — G2P analysis: phones, syllables, warnings.
* ``POST /api/tts``      — synthesize text to audio; WAV (offline engine)
  or MP3 (neural engine) attachment, selected by the ``engine`` field.
* ``GET  /api/tts``      — same, via query parameters.
* ``GET  /api/samples``  — demo phrase catalogue.

CORS is open to all origins.  When a sibling ``frontend/`` directory
exists next to this package it is mounted at ``/`` (static HTML), so the
dashboard is served by the same process locally.
"""

from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI, HTTPException, Query, Response
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import engine
from engine import neural as engine_neural
from engine import roman_syllables, synthesize, to_phones, write_wav

app = FastAPI(title="TELUGUVOICE", version=engine.VERSION)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

RATE_MIN = 0.5
RATE_MAX = 1.5

VALID_ENGINES = {"auto", "neural", "offline"}

_EMPTY_TEXT_DETAIL = "text must contain pronounceable content"
_ENGINE_DETAIL = "engine must be one of: auto, neural, offline"


class PhonemesRequest(BaseModel):
    """Request body for ``POST /api/phonemes``."""

    text: str


class TtsRequest(BaseModel):
    """Request body for ``POST /api/tts``."""

    text: str
    rate: float = 1.0
    engine: str = "offline"
    voice: str = "shruti"


SAMPLES: list[dict[str, str]] = [
    {"text": "హలో", "roman": "halō", "meaning_en": "Hello"},
    {"text": "నమస్కారం", "roman": "namaskāraṃ", "meaning_en": "Greetings"},
    {"text": "ధన్యవాదాలు", "roman": "dhanyavādālu", "meaning_en": "Thank you"},
    {"text": "మీరు ఎలా ఉన్నారు?", "roman": "mīru elā unnāru?", "meaning_en": "How are you?"},
    {
        "text": "తెలుగు భాష చాలా అందమైనది",
        "roman": "telugu bhāṣa chālā andamainadi",
        "meaning_en": "The Telugu language is very beautiful",
    },
]


def _require_pronounceable(text: str) -> None:
    """Reject empty or whitespace-only text with HTTP 400."""
    if not text or not text.strip():
        raise HTTPException(status_code=400, detail=_EMPTY_TEXT_DETAIL)


def _require_engine(engine_choice: str) -> None:
    """Reject unknown engine names with HTTP 400."""
    if engine_choice not in VALID_ENGINES:
        raise HTTPException(status_code=400, detail=_ENGINE_DETAIL)


async def _neural_response(text: str, rate: float, voice: str) -> Response:
    """Synthesize via the neural engine; HTTP 503 when the service is down."""
    try:
        mp3 = await engine_neural.synthesize_mp3(text, voice=voice, rate=rate)
    except engine_neural.NeuralEngineError as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    return Response(
        content=mp3,
        media_type="audio/mpeg",
        headers={"Content-Disposition": 'attachment; filename="teluguvoice.mp3"'},
    )


async def _tts_response(
    text: str, rate: float, engine_choice: str, voice: str
) -> Response:
    """Shared implementation of the POST/GET TTS endpoints."""
    _require_pronounceable(text)
    _require_engine(engine_choice)
    clamped = min(RATE_MAX, max(RATE_MIN, rate))
    if engine_choice == "neural":
        return await _neural_response(text, clamped, voice)
    if engine_choice == "auto":
        try:
            mp3 = await engine_neural.synthesize_mp3(
                text, voice=voice, rate=clamped
            )
        except engine_neural.NeuralEngineError:
            pass  # fall through to the always-available offline engine
        else:
            return Response(
                content=mp3,
                media_type="audio/mpeg",
                headers={
                    "Content-Disposition": 'attachment; filename="teluguvoice.mp3"'
                },
            )
    phones, _warnings = to_phones(text)
    samples = synthesize(phones, rate=clamped)
    wav = write_wav(samples)
    return Response(
        content=wav,
        media_type="audio/wav",
        headers={"Content-Disposition": 'attachment; filename="teluguvoice.wav"'},
    )


@app.get("/api/health")
def health() -> dict[str, str]:
    """Liveness and version probe."""
    return {"status": "ok", "service": "teluguvoice", "version": engine.VERSION}


@app.get("/api/engines")
def engines() -> dict[str, object]:
    """Synthesis engine catalogue (neural availability probed lazily)."""
    try:
        import edge_tts  # noqa: F401

        neural_available = True
    except ImportError:
        neural_available = False
    return {
        "engines": [
            {
                "id": "neural",
                "label": "Microsoft neural voices (edge-tts)",
                "available": neural_available,
                "needs_network": True,
            },
            {
                "id": "offline",
                "label": "Offline formant synthesizer",
                "available": True,
                "needs_network": False,
            },
        ],
        "voices": [
            {"id": name, "catalog": voice, "lang": "te-IN"}
            for name, voice in engine_neural.VOICES.items()
        ],
    }


@app.post("/api/phonemes")
def phonemes(request: PhonemesRequest) -> dict[str, object]:
    """G2P analysis: phone records, syllable strings and warnings."""
    _require_pronounceable(request.text)
    phones, warnings = to_phones(request.text)
    syllables = roman_syllables(request.text)
    return {"phones": phones, "syllables": syllables, "warnings": warnings}


@app.post("/api/tts")
async def tts_post(request: TtsRequest) -> Response:
    """Synthesize ``text`` into WAV (offline) or MP3 (neural) by ``engine``."""
    return await _tts_response(
        request.text, request.rate, request.engine, request.voice
    )


@app.get("/api/tts")
async def tts_get(
    text: str = Query(...),
    rate: float = 1.0,
    engine: str = "offline",
    voice: str = "shruti",
) -> Response:
    """Synthesize ``text`` given via query parameters."""
    return await _tts_response(text, rate, engine, voice)


@app.get("/api/samples")
def samples() -> dict[str, list[dict[str, str]]]:
    """Demo phrase catalogue for the dashboard."""
    return {"samples": SAMPLES}


# Serve the local dashboard when the sibling frontend build exists.
_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
