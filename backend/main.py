"""TELUGUVOICE FastAPI backend.

v1 endpoints (unchanged contract):

* ``GET  /api/health``   — service/version probe.
* ``GET  /api/engines``  — legacy engine catalogue (neural + offline).
* ``POST /api/phonemes`` — Telugu G2P analysis.
* ``POST /api/tts``      — synthesize to WAV (offline) or MP3 (neural).
* ``GET  /api/tts``      — same, via query parameters.
* ``GET  /api/samples``  — demo phrase catalogue.

v3 endpoints (multilingual / GPU / dubbing):

* ``GET  /api/languages``       — language registry + covering engines.
* ``GET  /api/voices``          — voice catalogue per language/engine.
* ``GET  /api/catalog``         — engine catalogue with availability.
* ``GET  /api/gpu``             — device / VRAM report.
* ``POST /api/speak``           — multilingual synthesis (auto engine).
* ``POST /api/dub``             — upload a video, start a dubbing job.
* ``GET  /api/dub/{job_id}``    — job status / report.
* ``GET  /api/dub/{job_id}/file`` — download the dubbed video.
"""

from __future__ import annotations

import base64
import tempfile
import threading
import uuid
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Query, Response, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

import engine
from engine import dub as engine_dub
from engine import neural as engine_neural
from engine import tts as engine_tts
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


class SpeakRequest(BaseModel):
    """Request body for ``POST /api/speak`` (v3 multilingual engine)."""

    text: str
    language: str = "te"
    engine: str | None = None          # None = auto
    voice: str | None = None
    rate: float = 1.0
    ref_audio_b64: str | None = None   # base64 audio for voice cloning
    ref_text: str | None = None        # transcript of ref audio
    voice_description: str | None = None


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


# ---------------------------------------------------------------------------
# v3: multilingual engines, GPU, dubbing
# ---------------------------------------------------------------------------


@app.get("/api/languages")
def languages_endpoint() -> dict[str, object]:
    """Language registry with the engines covering each language."""
    return {"languages": engine_tts.list_languages()}


@app.get("/api/voices")
def voices_endpoint(
    language: str | None = Query(None),
    engine: str | None = Query(None),
) -> dict[str, object]:
    """Voice catalogue filtered by language and/or engine."""
    return {"voices": engine_tts.list_voices(language=language, engine=engine)}


@app.get("/api/catalog")
def catalog_endpoint() -> dict[str, object]:
    """Full engine catalogue with availability and GPU info."""
    return {
        "engines": engine_tts.list_engines(),
        "gpu": engine_tts.gpu_report(),
    }


@app.get("/api/gpu")
def gpu_endpoint() -> dict[str, object]:
    """Device / VRAM report (CUDA auto-detection for the RTX 4050 path)."""
    return engine_tts.gpu_report()


@app.post("/api/speak")
def speak_endpoint(request: SpeakRequest) -> Response:
    """Multilingual synthesis through the auto-selected neural engine.

    The endpoint is synchronous (FastAPI threadpool) because local torch
    inference is CPU/GPU bound; heavy jobs use the /api/dub job queue.
    """
    _require_pronounceable(request.text)
    clamped = min(RATE_MAX, max(RATE_MIN, request.rate))
    ref_audio_path: str | None = None
    if request.ref_audio_b64:
        try:
            raw = base64.b64decode(request.ref_audio_b64, validate=False)
        except Exception as error:
            raise HTTPException(status_code=400, detail="ref_audio_b64 is not valid base64") from error
        ref_dir = Path(tempfile.gettempdir()) / "teluguvoice-refs"
        ref_dir.mkdir(exist_ok=True)
        ref_file = ref_dir / f"ref-{uuid.uuid4().hex}.audio"
        ref_file.write_bytes(raw)
        ref_audio_path = str(ref_file)
    try:
        result = engine_tts.speak(
            request.text,
            language=request.language,
            engine=request.engine,
            voice=request.voice,
            rate=clamped,
            ref_audio=ref_audio_path,
            ref_text=request.ref_text,
            voice_description=request.voice_description,
        )
    except ValueError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    except Exception as error:
        raise HTTPException(status_code=503, detail=str(error)) from error
    media_type = "audio/wav" if result.fmt == "wav" else "audio/mpeg"
    filename = f"teluguvoice.{result.extension}"
    return Response(
        content=result.audio,
        media_type=media_type,
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


# ---------------------------------------------------------------------------
# Dubbing jobs (video in, dubbed video out)
# ---------------------------------------------------------------------------

_JOBS: dict[str, dict[str, object]] = {}


@app.post("/api/dub")
def dub_upload(
    video: UploadFile = File(...),
    target_lang: str = Form("te"),
    engine: str | None = Form(None),
    voice: str | None = Form(None),
    source_lang: str | None = Form(None),
    keep_background: bool = Form(True),
    background_volume: float = Form(0.12),
    asr_model: str = Form("small"),
) -> dict[str, str]:
    """Upload a video and start a local dubbing job (ASR+translate+TTS+mux)."""
    job_id = uuid.uuid4().hex
    workdir = Path(tempfile.gettempdir()) / f"teluguvoice-dub-{job_id}"
    workdir.mkdir(parents=True, exist_ok=True)
    suffix = Path(video.filename or "video.mp4").suffix or ".mp4"
    input_path = workdir / f"input{suffix}"
    input_path.write_bytes(video.file.read())
    output_path = workdir / "dubbed.mp4"
    _JOBS[job_id] = {"status": "queued", "progress": [], "output": str(output_path)}

    def _run_job() -> None:
        _JOBS[job_id]["status"] = "running"

        def _progress(stage: str, detail: str = "") -> None:
            _JOBS[job_id]["progress"].append({"stage": stage, "detail": detail})

        try:
            report = engine_dub.dub_video(
                str(input_path),
                str(output_path),
                engine_dub.DubOptions(
                    target_lang=target_lang,
                    source_lang=source_lang,
                    engine=engine,
                    voice=voice,
                    keep_background=keep_background,
                    background_volume=background_volume,
                    asr_model=asr_model,
                ),
                progress=_progress,
            )
            _JOBS[job_id].update(
                status="done",
                source_lang=report.source_lang,
                segments=len(report.segments),
                warnings=report.warnings,
            )
        except Exception as error:
            _JOBS[job_id].update(status="error", error=str(error))

    threading.Thread(target=_run_job, daemon=True).start()
    return {"job_id": job_id, "status": "queued"}


@app.get("/api/dub/{job_id}")
def dub_status(job_id: str) -> dict[str, object]:
    """Status and report of a dubbing job."""
    job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job id")
    return dict(job)


@app.get("/api/dub/{job_id}/file")
def dub_file(job_id: str) -> FileResponse:
    """Download the dubbed video once the job finished."""
    job = _JOBS.get(job_id)
    if job is None:
        raise HTTPException(status_code=404, detail="unknown job id")
    if job.get("status") != "done":
        raise HTTPException(status_code=409, detail=f"job not finished ({job.get('status')})")
    output = Path(str(job["output"]))
    if not output.exists():
        raise HTTPException(status_code=410, detail="dubbed file no longer available")
    return FileResponse(output, media_type="video/mp4", filename="teluguvoice-dubbed.mp4")


# Serve the local dashboard when the sibling frontend build exists.
_FRONTEND_DIR = Path(__file__).resolve().parent.parent / "frontend"
if _FRONTEND_DIR.is_dir():
    app.mount("/", StaticFiles(directory=str(_FRONTEND_DIR), html=True), name="frontend")
