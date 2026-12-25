"""Tests for the v3 multilingual layer: languages, devices, engines, facade."""

from __future__ import annotations

import math

import pytest

from engine import devices, tts
from engine.engines import REGISTRY, TTSEngine, TTSEngineError, register_default
from engine.languages import INDIC_CODES, get, normalize_code
from engine.wav import validate_wav


# ---------------------------------------------------------------- languages


def test_normalize_code_region_and_aliases() -> None:
    assert normalize_code("te-IN") == "te"
    assert normalize_code("TELUGU") == "te"
    assert normalize_code("tel") == "te"
    assert normalize_code("hi") == "hi"


def test_normalize_code_unknown_raises_value_error() -> None:
    with pytest.raises(ValueError):
        normalize_code("klingon")


def test_indic_codes_cover_telugu() -> None:
    assert "te" in INDIC_CODES
    assert "en" not in INDIC_CODES


def test_get_returns_registry_entry() -> None:
    lang = get("te-IN")
    assert lang.code == "te"
    assert lang.native == "తెలుగు"
    assert lang.flores == "tel_Telu"


# ---------------------------------------------------------------- devices


def test_devices_report_shape() -> None:
    report = devices.describe()
    assert report["device"] in {"cuda", "mps", "cpu"}
    assert report["dtype"] in {"float16", "float32"}
    assert isinstance(report["torch_installed"], bool)


def test_fits_in_vram_never_crashes() -> None:
    assert devices.fits_in_vram(100.0) in {True, False}


# ---------------------------------------------------------------- registry


def test_register_default_registers_all_engines() -> None:
    registry = register_default()
    for name in ("builtin", "edge", "mms", "kokoro", "indicf5", "omnivoice"):
        assert name in registry.names()


def test_unknown_engine_raises() -> None:
    with pytest.raises(TTSEngineError):
        REGISTRY.get("does-not-exist")


def test_builtin_always_available_and_ranked_for_telugu() -> None:
    builtin = REGISTRY.get("builtin")
    assert builtin.available() is True
    ranked = [engine.name for engine in REGISTRY.ranked_for("te")]
    assert "builtin" in ranked


def test_builtin_rejects_non_telugu() -> None:
    builtin = REGISTRY.get("builtin")
    with pytest.raises(ValueError):
        builtin.synthesize("hello", "en")


# ---------------------------------------------------------------- facade


class _FakeEngine(TTSEngine):
    name = "fake"
    title = "Fake engine"
    tier = 99
    languages = frozenset({"te", "en"})

    def available(self) -> bool:
        return True

    def synthesize(self, text, language, voice=None, rate=1.0, **kwargs):
        sr = 8000
        samples = [0.1 * math.sin(i / 8.0) for i in range(sr)]
        return self._wav_result(samples, sr, voice or "fake-voice", language)


def test_speak_with_explicit_engine() -> None:
    register_default()
    REGISTRY.register(_FakeEngine())
    result = tts.speak("హలో", language="te", engine="fake")
    assert result.fmt == "wav"
    assert result.engine == "fake"
    assert result.language == "te"
    info = validate_wav(result.audio)
    assert info["sample_rate"] == 8000
    assert info["frames"] > 0


def test_speak_builtin_offline_telugu() -> None:
    result = tts.speak("హలో", language="te", engine="builtin")
    assert result.engine == "builtin"
    info = validate_wav(result.audio)
    assert info["duration"] > 0.4


def test_speak_unknown_language_is_value_error() -> None:
    with pytest.raises(ValueError):
        tts.speak("hello", language="klingon")


def test_speak_empty_text_is_value_error() -> None:
    with pytest.raises(ValueError):
        tts.speak("   ", language="te")


def test_speak_strict_raises_on_bad_engine() -> None:
    # builtin only covers Telugu: French under strict mode must raise
    with pytest.raises(TTSEngineError):
        tts.speak("bonjour", language="fr", engine="builtin", strict=True)


def test_speak_to_file_writes_wav(tmp_path) -> None:
    target = tmp_path / "out.wav"
    result = tts.speak_to_file(target, "హలో", language="te", engine="builtin")
    assert target.exists()
    assert target.stat().st_size == len(result.audio)
    assert validate_wav(target.read_bytes())["frames"] > 0


def test_split_sentences_respects_limits() -> None:
    text = " ".join(f"వాక్యం సంఖ్య {i}." for i in range(40))
    chunks = tts.split_sentences(text, maxlen=80)
    assert len(chunks) > 1
    assert all(len(chunk) <= 80 * 1.5 + 1 for chunk in chunks)
    assert " ".join(chunks).startswith("వాక్యం")


def test_split_sentences_empty() -> None:
    assert tts.split_sentences("   ") == []


def test_catalogs_are_json_friendly() -> None:
    langs = tts.list_languages()
    assert any(entry["code"] == "te" for entry in langs)
    engines = tts.list_engines()
    assert {entry["name"] for entry in engines} >= {"builtin", "edge"}
    voices = tts.list_voices(language="te", engine="builtin")
    assert voices[0]["engine"] == "builtin"
