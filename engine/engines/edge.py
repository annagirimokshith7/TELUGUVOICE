"""``edge`` engine — keyless Microsoft neural voices (edge-tts).

Free, no account, no API key: uses the Edge Read-Aloud endpoint through
the optional ``edge-tts`` package (extra ``teluguvoice[neural]``).
Covers Telugu plus dozens of other locales and returns MP3 audio
(24 kHz mono).  Quality tier HIGH — very natural, but requires network
and is a cloud service.
"""

from __future__ import annotations

import asyncio

from engine.engines import (
    SynthesisResult,
    TTSEngine,
    TTSEngineError,
    TIER_HIGH,
    VoiceInfo,
)

#: Curated catalog voice per language (used when the live voice list is
#: unavailable); short name -> catalog id.
_FALLBACK_VOICES: dict[str, str] = {
    "te": "te-IN-ShrutiNeural",
    "hi": "hi-IN-SwaraNeural",
    "ta": "ta-IN-PallaviNeural",
    "kn": "kn-IN-SapnaNeural",
    "ml": "ml-IN-SobhanaNeural",
    "bn": "bn-IN-TanishaaNeural",
    "mr": "mr-IN-AarohiNeural",
    "gu": "gu-IN-DhwaniNeural",
    "pa": "pa-IN-NeerjaNeural",
    "ur": "ur-IN-GulNeural",
    "en": "en-US-AvaMultilingualNeural",
    "es": "es-ES-ElviraNeural",
    "fr": "fr-FR-DeniseNeural",
    "de": "de-DE-KatjaNeural",
    "it": "it-IT-GiuseppeNeural",
    "pt": "pt-BR-FranciscaNeural",
    "ru": "ru-RU-SvetlanaNeural",
    "ar": "ar-SA-ZariyahNeural",
    "ja": "ja-JP-NanamiNeural",
    "ko": "ko-KR-SunHiNeural",
    "zh": "zh-CN-XiaoxiaoNeural",
}

_LANGUAGES = frozenset(_FALLBACK_VOICES)

_VOICE_LIST_CACHE: list[dict] | None = None


class EdgeEngine(TTSEngine):
    """Keyless neural voices via the Edge Read-Aloud service."""

    name = "edge"
    title = "Microsoft neural voices (edge-tts, keyless cloud)"
    tier = TIER_HIGH
    offline = False
    languages = _LANGUAGES

    def available(self) -> bool:
        try:
            import edge_tts  # noqa: F401
        except ImportError:
            return False
        return True

    # ------------------------------------------------------------------
    # Voice catalogue
    # ------------------------------------------------------------------
    def _live_voices(self) -> list[dict]:
        """List Edge voices (cached); empty on failure."""
        global _VOICE_LIST_CACHE
        if _VOICE_LIST_CACHE is not None:
            return _VOICE_LIST_CACHE
        try:
            import edge_tts

            _VOICE_LIST_CACHE = asyncio.run(edge_tts.list_voices())
        except Exception:
            _VOICE_LIST_CACHE = []
        return _VOICE_LIST_CACHE

    def voices(self, language: str) -> list[VoiceInfo]:
        from engine.languages import get

        code = get(language).code
        locale_prefix = f"{_locale(code)}-"
        found: list[VoiceInfo] = []
        for entry in self._live_voices():
            short = entry.get("ShortName", "")
            if short.startswith(locale_prefix):
                found.append(
                    VoiceInfo(
                        id=short,
                        name=short.split("-")[-1].replace("Neural", ""),
                        language=code,
                        gender=entry.get("Gender", "unknown"),
                        description=",".join(entry.get("VoiceTag", {}).get("ContentCategories", [])),
                    )
                )
        if not found:
            catalog = _FALLBACK_VOICES.get(code)
            if catalog:
                found.append(
                    VoiceInfo(
                        id=catalog,
                        name=catalog.split("-")[-1].replace("Neural", ""),
                        language=code,
                        description="catalog default",
                    )
                )
        return found

    # ------------------------------------------------------------------
    # Synthesis
    # ------------------------------------------------------------------
    def synthesize(
        self,
        text: str,
        language: str,
        voice: str | None = None,
        rate: float = 1.0,
        **kwargs,
    ) -> SynthesisResult:
        try:
            import edge_tts
        except ImportError as error:
            raise TTSEngineError(
                "edge-tts is not installed — install teluguvoice[neural]"
            ) from error
        from engine.languages import get

        code = get(language).code
        if code not in self.languages:
            raise TTSEngineError(f"edge engine does not cover {code!r}")
        resolved = voice or self.voices(code)[0].id
        clamped = min(1.5, max(0.5, float(rate)))
        percent = f"{round((clamped - 1.0) * 100):+d}%"
        chunks: list[bytes] = []
        try:
            communicate = edge_tts.Communicate(text, resolved, rate=percent)

            async def _drain() -> None:
                async for part in communicate.stream():
                    if part["type"] == "audio":
                        chunks.append(part["data"])

            asyncio.run(asyncio.wait_for(_drain(), timeout=60.0))
        except TTSEngineError:
            raise
        except Exception as error:
            raise TTSEngineError(f"edge synthesis failed: {error}") from error
        if not chunks:
            raise TTSEngineError("no audio received from the neural service")
        return SynthesisResult(
            audio=b"".join(chunks),
            sample_rate=24000,
            fmt="mp3",
            engine=self.name,
            voice=resolved,
            language=code,
            meta={"kind": "edge-neural"},
        )


def _locale(code: str) -> str:
    """Short code -> primary Edge locale prefix."""
    return {"zh": "zh-CN", "pt": "pt-BR", "en": "en-US"}.get(code, f"{code}-IN" if code in {
        "te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa", "ur",
    } else code)


ENGINE = EdgeEngine()
