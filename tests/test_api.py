"""API tests for the TELUGUVOICE FastAPI backend."""

from __future__ import annotations

from fastapi.testclient import TestClient

from backend.main import app
from engine.wav import validate_wav

client = TestClient(app)


def test_health() -> None:
    response = client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok", "service": "teluguvoice", "version": "1.0.0"}


def test_phonemes() -> None:
    response = client.post("/api/phonemes", json={"text": "హలో"})
    assert response.status_code == 200
    body = response.json()
    assert [p["id"] for p in body["phones"]] == ["h", "a", "l", "oo"]
    assert body["syllables"] == ["ha", "loo"]
    assert body["warnings"] == []
    record = body["phones"][0]
    assert set(record) == {"id", "type", "ms", "syllable"}
    assert record["type"] == "consonant"
    assert record["ms"] == 90


def test_phonemes_reference_case() -> None:
    response = client.post("/api/phonemes", json={"text": "నమస్కారం"})
    assert response.status_code == 200
    body = response.json()
    assert [p["id"] for p in body["phones"]] == ["n", "a", "m", "a", "s", "k", "aa", "r", "a", "m"]
    assert body["syllables"] == ["na", "mas", "kaa", "ram"]


def test_phonemes_empty_text_is_400() -> None:
    for text in ("", "   ", "\n\t "):
        response = client.post("/api/phonemes", json={"text": text})
        assert response.status_code == 400
        assert response.json() == {"detail": "text must contain pronounceable content"}


def test_tts_post() -> None:
    response = client.post("/api/tts", json={"text": "హలో", "rate": 1.0})
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("audio/wav")
    assert response.headers["content-disposition"] == 'attachment; filename="teluguvoice.wav"'
    info = validate_wav(response.content)
    assert info["sample_rate"] == 22050
    assert info["channels"] == 1
    assert info["bits"] == 16
    assert info["frames"] > 0
    assert info["duration"] > 0.5


def test_tts_get() -> None:
    response = client.get("/api/tts", params={"text": "నమస్కారం", "rate": 1.1})
    assert response.status_code == 200
    info = validate_wav(response.content)
    assert info["sample_rate"] == 22050
    assert info["frames"] > 0


def test_tts_empty_text_is_400() -> None:
    for text in ("", "   "):
        response = client.post("/api/tts", json={"text": text})
        assert response.status_code == 400
        assert response.json() == {"detail": "text must contain pronounceable content"}


def test_tts_rate_is_clamped() -> None:
    low = client.post("/api/tts", json={"text": "హలో", "rate": 0.1})
    half = client.post("/api/tts", json={"text": "హలో", "rate": 0.5})
    high = client.post("/api/tts", json={"text": "హలో", "rate": 99.0})
    top = client.post("/api/tts", json={"text": "హలో", "rate": 1.5})
    assert low.status_code == half.status_code == 200
    assert high.status_code == top.status_code == 200
    assert low.content == half.content  # 0.1 clamps to 0.5, no error
    assert high.content == top.content  # 99.0 clamps to 1.5, no error


def test_samples_catalogue() -> None:
    response = client.get("/api/samples")
    assert response.status_code == 200
    data = response.json()["samples"]
    assert len(data) == 5
    for sample in data:
        assert {"text", "roman", "meaning_en"} <= set(sample)
    assert data[0]["text"] == "హలో"
    assert data[0]["meaning_en"] == "Hello"
    assert data[3]["text"] == "మీరు ఎలా ఉన్నారు?"
