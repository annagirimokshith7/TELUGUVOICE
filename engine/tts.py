"""Multilingual TTS facade: auto engine selection, chunking, catalogs.

This is the front door of the v3 engine layer::

    from engine import speak, list_languages, list_voices

    result = speak("నమస్కారం", language="te")          # auto engine
    result = speak("Hello", language="en", engine="kokoro")
    result = speak("నమస్కారం", language="te", engine="indicf5",
                   ref_audio="clip.wav", ref_text="...")   # voice clone

Long texts are split into sentence chunks for the local torch engines
(VITS/flow-matching models degrade on very long inputs) and the chunk
WAVs are concatenated with short breathing gaps.
"""

from __future__ import annotations

import re
from pathlib import Path

from engine import languages as _languages
from engine.engines import (
    REGISTRY,
    SynthesisResult,
    TTSEngineError,
    register_default,
)

#: Engines that prefer sentence-chunked input for long texts.
_CHUNKED_ENGINES = frozenset({"mms", "kokoro", "indicf5", "omnivoice"})
_CHUNK_LIMIT = 300
_CHUNK_GAP_S = 0.22

#: Auto-selection priority per language family (first available wins).
_PRIORITY_INDIC = ("indicf5", "omnivoice", "mms", "edge")
_PRIORITY_DEFAULT = ("omnivoice", "kokoro", "edge", "mms")

_SENTENCE_SPLIT = re.compile(r"(?<=[।॥.!?！？])\s+")


def split_sentences(text: str, maxlen: int = _CHUNK_LIMIT) -> list[str]:
    """Split ``text`` into speakable chunks of at most ~``maxlen`` chars.

    Splits on sentence punctuation first; over-long sentences are then
    split on word boundaries so no chunk exceeds ``maxlen``.
    """
    text = re.sub(r"\s+", " ", (text or "")).strip()
    if not text:
        return []
    parts = [part.strip() for part in _SENTENCE_SPLIT.split(text) if part.strip()]
    if not parts:
        parts = [text]
    chunks: list[str] = []
    for part in parts:
        while len(part) > maxlen * 1.5:
            cut = part.rfind(" ", 0, maxlen)
            if cut <= 0:
                cut = maxlen
            chunks.append(part[:cut].strip())
            part = part[cut:].strip()
        chunks.append(part)
    # merge tiny neighbours
    merged: list[str] = []
    for chunk in chunks:
        if merged and len(merged[-1]) + len(chunk) + 1 <= maxlen:
            merged[-1] = f"{merged[-1]} {chunk}"
        else:
            merged.append(chunk)
    return merged


def _auto_chain(code: str) -> list:
    registry = register_default()
    priority = _PRIORITY_INDIC if _languages.is_indic(code) else _PRIORITY_DEFAULT
    chain = [registry.get(name) for name in priority if name in registry.names()]
    if code == "te":
        chain.append(registry.get("builtin"))
    return chain


def _concat_wav(results: list[SynthesisResult]) -> SynthesisResult:
    """Concatenate same-format canonical WAV results with breathing gaps."""
    import struct

    first = results[0]
    sample_rate = first.sample_rate
    gap = b"\x00\x00" * int(_CHUNK_GAP_S * sample_rate)
    payload = bytearray()
    for index, result in enumerate(results):
        if index:
            payload += gap
        payload += result.audio[44:]  # canonical WAV: data starts at 44
    header = first.audio[:44]
    riff_size = 36 + len(payload)
    data_size = len(payload)
    header = header[:4] + struct.pack("<I", riff_size) + header[8:40] + struct.pack("<I", data_size)
    audio = header + bytes(payload)
    return SynthesisResult(
        audio=audio,
        sample_rate=sample_rate,
        fmt="wav",
        engine=first.engine,
        voice=first.voice,
        language=first.language,
        meta={**first.meta, "chunks": len(results)},
    )


def _synthesize_chunked(engine, text: str, code: str, voice, rate, kwargs) -> SynthesisResult:
    chunks = split_sentences(text)
    results = [
        engine.synthesize(chunk, code, voice=voice, rate=rate, **kwargs)
        for chunk in chunks
    ]
    if any(result.fmt != "wav" for result in results):
        return results[0]
    return _concat_wav(results)


def speak(
    text: str,
    language: str = "te",
    engine: str | None = None,
    voice: str | None = None,
    rate: float = 1.0,
    ref_audio: str | None = None,
    ref_text: str | None = None,
    voice_description: str | None = None,
    strict: bool = False,
) -> SynthesisResult:
    """Synthesize ``text`` in ``language`` and return a :class:`SynthesisResult`.

    ``engine=None`` auto-selects the best available engine for the
    language (AI4Bharat IndicF5 first for Indic languages, OmniVoice for
    the rest).  With ``strict=True`` no fallback happens — the requested
    engine must succeed or :class:`TTSEngineError` is raised.
    """
    lang = _languages.get(language)
    text = (text or "").strip()
    if not text:
        raise ValueError("text must contain pronounceable content")
    registry = register_default()
    if engine is None:
        chain = _auto_chain(lang.code)
    else:
        chain = [registry.get(engine)]
    kwargs = {
        "ref_audio": ref_audio,
        "ref_text": ref_text,
        "voice_description": voice_description,
    }
    failures: list[str] = []
    for candidate in chain:
        if not candidate.available():
            failures.append(f"{candidate.name}: dependencies missing")
            continue
        if not candidate.supports(lang.code) or not candidate.voices(lang.code):
            failures.append(f"{candidate.name}: language not covered")
            continue
        try:
            if candidate.name in _CHUNKED_ENGINES and len(text) > _CHUNK_LIMIT:
                return _synthesize_chunked(candidate, text, lang.code, voice, rate, kwargs)
            return candidate.synthesize(
                text, lang.code, voice=voice, rate=rate, **kwargs
            )
        except Exception as error:  # try the next engine
            failures.append(f"{candidate.name}: {error}")
    detail = "; ".join(failures) or "no engine available"
    if strict:
        raise TTSEngineError(detail)
    raise TTSEngineError(
        f"all engines failed for {lang.code!r} ({detail}) — install extras or check docs/GPU.md"
    )


def speak_to_file(
    path: str | Path,
    text: str,
    language: str = "te",
    engine: str | None = None,
    voice: str | None = None,
    rate: float = 1.0,
    **kwargs,
) -> SynthesisResult:
    """Synthesize and write to ``path`` (extension auto-fixed per format)."""
    result = speak(text, language, engine, voice, rate, **kwargs)
    target = Path(path)
    if target.suffix.lower() != f".{result.extension}":
        target = target.with_suffix(f".{result.extension}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(result.audio)
    return result


def list_languages() -> list[dict]:
    """Languages with the engines that currently support each."""
    registry = register_default()
    out = []
    for code in _languages.all_codes():
        covered = [
            eng.name
            for eng in registry.all()
            if eng.supports(code) and eng.voices(code)
        ]
        entry = _languages.describe(code)
        entry["engines"] = covered
        out.append(entry)
    return out


def list_engines(available_only: bool = False) -> list[dict]:
    """Engine catalogue for UIs and the Voice Studio."""
    registry = register_default()
    engines = registry.available() if available_only else registry.all()
    return [
        {
            "name": eng.name,
            "title": eng.title,
            "available": eng.available(),
            "offline": eng.offline,
            "tier": eng.tier,
            "languages": sorted(eng.languages),
        }
        for eng in engines
    ]


def list_voices(language: str | None = None, engine: str | None = None) -> list[dict]:
    """Voice catalogue, optionally filtered by language and/or engine."""
    registry = register_default()
    codes = [_languages.get(language).code] if language else _languages.all_codes()
    names = [engine] if engine else registry.names()
    out: list[dict] = []
    for name in names:
        try:
            candidate = registry.get(name)
        except TTSEngineError:
            continue
        if not candidate.available():
            continue
        for code in codes:
            for voice in candidate.voices(code):
                out.append(
                    {
                        "engine": candidate.name,
                        "id": voice.id,
                        "name": voice.name,
                        "language": code,
                        "gender": voice.gender,
                        "description": voice.description,
                    }
                )
    return out


def gpu_report() -> dict:
    """Device/VRAM report (lazily imports devices helpers)."""
    from engine import devices

    return devices.describe()
