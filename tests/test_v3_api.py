"""Tests for the v3 API endpoints (multilingual, catalog, GPU)."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app
from engine.wav import validate_wav

client = TestClient(app)


def test_health_is_v3() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json()["version"] == "3.0.0"


def test_languages_endpoint() -> None:
    response = client.get("/api/languages")
    assert response.status_code == 200
    languages = response.json()["languages"]
    telugu = next(entry for entry in languages if entry["code"] == "te")
    assert telugu["native"] == "తెలుగు"
    assert "builtin" in telugu["engines"]


def test_voices_endpoint_filters() -> None:
    response = client.get("/api/voices", params={"language": "te", "engine": "builtin"})
    assert response.status_code == 200
    voices = response.json()["voices"]
    assert voices and voices[0]["engine"] == "builtin"


def test_catalog_endpoint_shape() -> None:
    response = client.get("/api/catalog")
    assert response.status_code == 200
    body = response.json()
    names = {entry["name"] for entry in body["engines"]}
    assert {"builtin", "edge", "mms", "kokoro", "indicf5", "omnivoice"} <= names
    assert set(body["gpu"]) >= {"device", "dtype", "torch_installed"}


def test_gpu_endpoint() -> None:
    response = client.get("/api/gpu")
    assert response.status_code == 200
    assert response.json()["device"] in {"cuda", "mps", "cpu"}


def test_speak_builtin_wav() -> None:
    response = client.post(
        "/api/speak",
        json={"text": "హలో", "language": "te", "engine": "builtin"},
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/wav")
    assert validate_wav(response.content)["frames"] > 0


def test_speak_unknown_language_is_400() -> None:
    response = client.post(
        "/api/speak", json={"text": "hello", "language": "klingon"}
    )
    assert response.status_code == 400


def test_speak_unsupported_language_is_503() -> None:
    response = client.post(
        "/api/speak", json={"text": "bonjour", "language": "fr", "engine": "builtin"}
    )
    assert response.status_code == 503


def test_speak_empty_text_is_400() -> None:
    response = client.post("/api/speak", json={"text": "   "})
    assert response.status_code == 400


def test_v1_tts_contract_unchanged() -> None:
    response = client.post("/api/tts", json={"text": "హలో"})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/wav")
    assert validate_wav(response.content)["sample_rate"] == 22050
