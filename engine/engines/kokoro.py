"""``kokoro`` engine — hexgrad/Kokoro-82M (local, fast, premium tier).

82M-parameter StyleTTS2-style model, Apache-2.0 weights, remarkable
quality for its size.  Covers English, Hindi and six more languages
(Telugu is not supported — use ``indicf5`` for that).  24 kHz output,
near-real-time even on CPU; the optional ``kokoro`` pip package handles
its own phonemization (misaki).
"""

from __future__ import annotations

from engine.engines import (
    SynthesisResult,
    TTSEngine,
    TTSEngineError,
    TIER_PREMIUM,
    VoiceInfo,
)

#: Language code -> KPipeline lang_code letter + default voice.
KOKORO_LANGS: dict[str, tuple[str, str]] = {
    "en": ("a", "af_heart"),
    "hi": ("h", "hf_alpha"),
    "es": ("e", "ef_dora"),
    "fr": ("f", "ff_siwis"),
    "it": ("i", "if_sara"),
    "pt": ("p", "pf_dora"),
    "ja": ("j", "jf_alpha"),
    "zh": ("z", "zf_xiaobei"),
}

_PIPELINE_CACHE: dict[str, object] = {}


class KokoroEngine(TTSEngine):
    """Kokoro-82M local synthesis (fast premium tier)."""

    name = "kokoro"
    title = "Kokoro-82M (local, fast premium)"
    tier = TIER_PREMIUM
    offline = True
    languages = frozenset(KOKORO_LANGS)

    def available(self) -> bool:
        try:
            import kokoro  # noqa: F401
        except ImportError:
            return False
        return True

    def voices(self, language: str) -> list[VoiceInfo]:
        from engine.languages import get

        code = get(language).code
        entry = KOKORO_LANGS.get(code)
        if entry is None:
            return []
        letter, voice_id = entry
        return [
            VoiceInfo(
                id=voice_id,
                name=voice_id,
                language=code,
                description=f"Kokoro lang_code '{letter}' default voice",
            ),
            VoiceInfo(
                id=f"{letter}f_{voice_id[3:]}" if voice_id[1] == "f" else voice_id,
                name=f"{voice_id} (alt registry)",
                language=code,
                description="second catalog entry",
            ),
        ][:1]

    def _pipeline(self, letter: str):
        if letter in _PIPELINE_CACHE:
            return _PIPELINE_CACHE[letter]
        from kokoro import KPipeline

        pipeline = KPipeline(lang_code=letter, repo_id="hexgrad/Kokoro-82M")
        _PIPELINE_CACHE[letter] = pipeline
        return pipeline

    @staticmethod
    def unload() -> None:
        _PIPELINE_CACHE.clear()
        from engine import devices

        devices.clear_gpu_cache()

    def synthesize(
        self,
        text: str,
        language: str,
        voice: str | None = None,
        rate: float = 1.0,
        **kwargs,
    ) -> SynthesisResult:
        import numpy as np

        from engine.languages import get

        code = get(language).code
        entry = KOKORO_LANGS.get(code)
        if entry is None:
            raise TTSEngineError(f"kokoro does not cover {code!r}")
        letter, default_voice = entry
        clamped = min(1.5, max(0.5, float(rate)))
        try:
            pipeline = self._pipeline(letter)
            chunks = [
                np.asarray(result.audio, dtype=np.float32)
                for result in pipeline(text, voice=voice or default_voice, speed=clamped)
            ]
        except TTSEngineError:
            raise
        except Exception as error:
            raise TTSEngineError(f"kokoro synthesis failed: {error}") from error
        if not chunks:
            raise TTSEngineError("kokoro produced no audio")
        samples = np.concatenate(chunks)
        return self._wav_result(
            samples,
            24000,
            voice or default_voice,
            code,
            meta={"kind": "kokoro-82m"},
        )


ENGINE = KokoroEngine()
