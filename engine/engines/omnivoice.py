"""``omnivoice`` engine — k2-fsa/OmniVoice (zero-shot, 600+ languages).

OmniVoice is a diffusion-language-model TTS covering more than 600
languages with zero-shot voice cloning from a 3-25 second reference and
text-described voice design.  Code is Apache-2.0; the pretrained weights
are CC-BY-NC (personal/research use).  24 kHz output, fp16 CUDA,
RTF ~0.025 on datacenter GPUs — comfortably interactive on an RTX 4050.

Install: ``pip install omnivoice`` (plus torch).  Usage follows the
official card::

    from omnivoice import OmniVoice
    model = OmniVoice.from_pretrained("k2-fsa/OmniVoice",
                                      device_map="cuda:0", dtype=torch.float16)
    audio = model.generate(text=..., ref_audio="ref.wav", ref_text="...")
"""

from __future__ import annotations

from engine.engines import (
    SynthesisResult,
    TTSEngine,
    TTSEngineError,
    TIER_PREMIUM,
    VoiceInfo,
)

REPO_ID = "k2-fsa/OmniVoice"

#: Curated language coverage (the model itself spans 600+ languages).
OMNIVOICE_LANGS = frozenset(
    {
        "te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa", "or", "as",
        "ur", "en", "es", "fr", "de", "it", "pt", "ru", "ar", "ja", "ko", "zh",
    }
)

_MODEL_CACHE: dict = {}


class OmniVoiceEngine(TTSEngine):
    """OmniVoice zero-shot TTS (600+ languages, voice cloning)."""

    name = "omnivoice"
    title = "OmniVoice (zero-shot TTS, 600+ languages, cloning)"
    tier = TIER_PREMIUM
    offline = True
    needs_gpu = True
    languages = OMNIVOICE_LANGS

    def available(self) -> bool:
        try:
            import omnivoice  # noqa: F401
        except ImportError:
            return False
        return True

    def voices(self, language: str) -> list[VoiceInfo]:
        from engine.languages import get

        code = get(language).code
        if code not in OMNIVOICE_LANGS:
            return []
        return [
            VoiceInfo(
                id="default",
                name="Default speaker",
                language=code,
                description="model default voice",
            ),
            VoiceInfo(
                id="clone",
                name="Voice clone",
                language=code,
                description="pass ref_audio (3-25 s) + ref_text to clone a voice",
            ),
            VoiceInfo(
                id="design",
                name="Voice design",
                language=code,
                description="describe the voice via voice_description text",
            ),
        ]

    def _model(self):
        if "model" in _MODEL_CACHE:
            return _MODEL_CACHE["model"]
        from engine import devices

        torch = devices.prepare_torch()
        from omnivoice import OmniVoice

        device = devices.best_device()
        dtype = torch.float16 if devices.best_dtype() == "float16" else torch.float32
        device_map = device if device == "cpu" else f"{device}:0"
        model = OmniVoice.from_pretrained(REPO_ID, device_map=device_map, dtype=dtype)
        _MODEL_CACHE["model"] = model
        return model

    @staticmethod
    def unload() -> None:
        _MODEL_CACHE.clear()
        from engine import devices

        devices.clear_gpu_cache()

    def synthesize(
        self,
        text: str,
        language: str,
        voice: str | None = None,
        rate: float = 1.0,
        ref_audio: str | None = None,
        ref_text: str | None = None,
        voice_description: str | None = None,
        **kwargs,
    ) -> SynthesisResult:
        import numpy as np

        from engine.languages import get

        code = get(language).code
        if code not in OMNIVOICE_LANGS:
            raise TTSEngineError(f"omnivoice does not cover {code!r}")
        model = self._model()
        generate_kwargs: dict = {"text": text}
        if ref_audio is not None:
            generate_kwargs["ref_audio"] = ref_audio
            if ref_text:
                generate_kwargs["ref_text"] = ref_text
        elif voice_description:
            generate_kwargs["voice_description"] = voice_description
        try:
            audio = model.generate(**generate_kwargs)
        except Exception as error:
            raise TTSEngineError(
                "omnivoice generation failed — for cloning pass ref_audio "
                f"(3-25 s clip) + ref_text; original error: {error}"
            ) from error
        # Card: audio is a list of np.ndarray (T,) at 24 kHz.
        chunks = audio if isinstance(audio, (list, tuple)) else [audio]
        samples = np.concatenate([np.asarray(chunk, dtype=np.float32) for chunk in chunks])
        clamped = min(1.5, max(0.5, float(rate)))
        if clamped != 1.0:
            indexes = np.arange(0, len(samples) - 1, clamped)
            samples = np.interp(indexes, np.arange(len(samples)), samples)
        return self._wav_result(
            samples,
            24000,
            voice or ("clone" if ref_audio else "default"),
            code,
            meta={"kind": "omnivoice", "cloned": ref_audio is not None},
        )


ENGINE = OmniVoiceEngine()
