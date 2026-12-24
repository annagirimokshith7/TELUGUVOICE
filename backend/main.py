"""TELUGUVOICE FastAPI backend.

Endpoints:

* ``GET  /api/health``   — service/version probe.
* ``POST /api/phonemes`` — G2P analysis: phones, syllables, warnings.
* ``POST /api/tts``      — synthesize text to a ``audio/wav`` attachment.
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

_EMPTY_TEXT_DETAIL = "text must contain pronounceable content"


class PhonemesRequest(BaseModel):
    """Request body for ``POST /api/phonemes``."""

    text: str


class TtsRequest(BaseModel):
    """Request body for ``POST /api/tts``."""

    text: str
    rate: float = 1.0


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


def _tts_response(text: str, rate: float) -> Response:
    """Shared implementation of the POST/GET TTS endpoints."""
    _require_pronounceable(text)
    clamped = min(RATE_MAX, max(RATE_MIN, rate))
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


@app.post("/api/phonemes")
def phonemes(request: PhonemesRequest) -> dict[str, object]:
    """G2P analysis: phone records, syllable strings and warnings."""
    _require_pronounceable(request.text)
    phones, warnings = to_phones(request.text)
    syllables = roman_syllables(request.text)
    return {"phones": phones, "syllables": syllables, "warnings": warnings}


@app.post("/api/tts")
def tts_post(request: TtsRequest) -> Response:
    """Synthesize ``text`` (rate clamped to 0.5-1.5) into a WAV response."""
    return _tts_response(request.text, request.rate)


@app.get("/api/tts")
def tts_get(text: str = Query(...), rate: float = 1.0) -> Response:
    """Synthesize ``text`` given via query parameters into a WAV response."""
    return _tts_response(text, rate)


@app.get("/api/samples")
def samples() -> dict[str, list[dict[str, str]]]:
    """Demo phrase catalogue for the dashboard."""
    return {"samples": SAMPLES}


# Serve the local dashboard when the sibling frontend build exists.
_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
