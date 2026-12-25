"""Hermetic tests for the neural engine module (network fully mocked)."""

from __future__ import annotations

import pytest

from engine import neural


class _FakeCommunicate:
    """Records constructor args; yields audio + metadata chunks."""

    calls: list[dict[str, object]] = []

    def __init__(self, text: str, voice: str, rate: str | None = None) -> None:
        self.text = text
        self.voice = voice
        self.rate = rate
        _FakeCommunicate.calls.append(
            {"text": text, "voice": voice, "rate": rate}
        )

    async def stream(self):
        yield {"type": "WordBoundary", "data": b"metadata-not-audio"}
        yield {"type": "audio", "data": b"ID3-header"}
        yield {"type": "audio", "data": b"frame-data"}


class _FailingCommunicate:
    def __init__(self, text: str, voice: str, rate: str | None = None) -> None:
        pass

    async def stream(self):
        yield {"type": "audio", "data": b"chunk"}
        raise OSError("websocket closed mid-stream")


class _SilentCommunicate:
    def __init__(self, text: str, voice: str, rate: str | None = None) -> None:
        pass

    async def stream(self):
        yield {"type": "WordBoundary", "data": b"no-audio-here"}


class _FakeEdgeTts:
    Communicate = _FakeCommunicate


def _install_fake(monkeypatch, communicate_cls) -> None:
    class _Module:
        pass

    _module = _Module()
    _module.Communicate = communicate_cls
    monkeypatch.setattr(neural, "_load_edge_tts", lambda: _module)


# ---------------------------------------------------------------- rate mapping

@pytest.mark.parametrize(
    ("rate", "expected"),
    [
        (1.0, "+0%"),
        (0.5, "-50%"),
        (1.5, "+50%"),
        (1.05, "+5%"),
        (0.95, "-5%"),
        (0.1, "-50%"),  # clamped
        (99.0, "+50%"),  # clamped
    ],
)
def test_rate_string(rate: float, expected: str) -> None:
    assert neural.rate_string(rate) == expected


# ---------------------------------------------------------------- voices


def test_resolve_voice_short_names() -> None:
    assert neural.resolve_voice("shruti") == "te-IN-ShrutiNeural"
    assert neural.resolve_voice("mohan") == "te-IN-MohanNeural"
    assert neural.resolve_voice("  SHRUTI ") == "te-IN-ShrutiNeural"


def test_resolve_voice_unknown_raises() -> None:
    with pytest.raises(neural.NeuralEngineError, match="unknown voice"):
        neural.resolve_voice("robovoice")


# ---------------------------------------------------------------- synthesis


def test_synthesize_mp3_joins_audio_chunks_only(monkeypatch) -> None:
    _install_fake(monkeypatch, _FakeCommunicate)
    _FakeCommunicate.calls.clear()
    result = neural.synthesize_neural("హలో", voice="mohan", rate=1.2)
    assert result.mp3 == b"ID3-headerframe-data"
    assert result.voice == "mohan"
    assert result.rate == 1.2
    # The fake catalog voice and mapped rate string reached the service.
    assert _FakeCommunicate.calls == [
        {"text": "హలో", "voice": "te-IN-MohanNeural", "rate": "+20%"}
    ]


def test_synthesize_mp3_empty_text_is_rejected() -> None:
    with pytest.raises(neural.NeuralEngineError, match="pronounceable"):
        neural.synthesize_neural("   ")


def test_synthesize_mp3_unknown_voice_is_rejected(monkeypatch) -> None:
    _install_fake(monkeypatch, _FakeCommunicate)
    with pytest.raises(neural.NeuralEngineError, match="unknown voice"):
        neural.synthesize_neural("హలో", voice="nope")


def test_resolve_voice_catalog_id_passthrough() -> None:
    assert neural.resolve_voice("hi-IN-SwaraNeural") == "hi-IN-SwaraNeural"
    assert (
        neural.resolve_voice("en-US-AvaMultilingualNeural")
        == "en-US-AvaMultilingualNeural"
    )
    assert neural.resolve_voice("ja-JP-NanamiNeural") == "ja-JP-NanamiNeural"


def test_resolve_voice_multilingual_short_names() -> None:
    assert neural.resolve_voice("swara") == "hi-IN-SwaraNeural"
    assert neural.resolve_voice("nanami") == "ja-JP-NanamiNeural"
    assert neural.resolve_voice("shruti") == "te-IN-ShrutiNeural"
    assert neural.resolve_voice("MOHAN") == "te-IN-MohanNeural"


def test_resolve_voice_rejects_malformed_ids() -> None:
    with pytest.raises(neural.NeuralEngineError, match="unknown voice"):
        neural.resolve_voice("not-a-voice")
    with pytest.raises(neural.NeuralEngineError, match="unknown voice"):
        neural.resolve_voice("te-IN-EvilNeural$inject")


def test_synthesize_mp3_catalog_voice_reaches_service(monkeypatch) -> None:
    _install_fake(monkeypatch, _FakeCommunicate)
    _FakeCommunicate.calls.clear()
    neural.synthesize_neural("नमस्ते", voice="hi-IN-SwaraNeural")
    assert _FakeCommunicate.calls[0]["voice"] == "hi-IN-SwaraNeural"


def test_synthesize_mp3_stream_error_wrapped(monkeypatch) -> None:
    _install_fake(monkeypatch, _FailingCommunicate)
    with pytest.raises(neural.NeuralEngineError, match="neural synthesis failed"):
        neural.synthesize_neural("హలో")


def test_synthesize_mp3_no_audio_is_rejected(monkeypatch) -> None:
    _install_fake(monkeypatch, _SilentCommunicate)
    with pytest.raises(neural.NeuralEngineError, match="no audio received"):
        neural.synthesize_neural("హలో")


def test_missing_package_is_wrapped(monkeypatch) -> None:
    def _raise():
        raise neural.NeuralEngineError("edge-tts is not installed")

    monkeypatch.setattr(neural, "_load_edge_tts", _raise)
    with pytest.raises(neural.NeuralEngineError, match="not installed"):
        neural.synthesize_neural("హలో")
