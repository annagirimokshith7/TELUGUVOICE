"""``indicf5`` engine — AI4Bharat IndicF5 (local, near-human, Telugu flagship).

IndicF5 (``ai4bharat/IndicF5``, MIT license, 0.4B parameters) is a
near-human polyglot TTS trained on 1417 hours of Indian speech (Rasa,
IndicTTS, LIMMITS, IndicVoices-R).  It covers 11 Indian languages
including Telugu and takes a short reference clip (``ref_audio_path`` +
``ref_text``) for voice continuity — meaning it can clone a narrator's
voice from a 5-second sample.  24 kHz output, fp16 on the RTX 4050.

Reference prompts are fetched from the model repo's ``prompts/`` folder
on first use (mapped by 3-letter language prefix, e.g. TEL -> te).
"""

from __future__ import annotations

from engine.engines import (
    SynthesisResult,
    TTSEngine,
    TTSEngineError,
    TIER_PREMIUM,
    VoiceInfo,
)

REPO_ID = "ai4bharat/IndicF5"

#: Indic languages covered (per the model card).
INDICF5_LANGS = frozenset(
    {"te", "hi", "ta", "kn", "ml", "bn", "mr", "gu", "pa", "or", "as"}
)

#: Model-repo 3-letter prompt prefix per language code.
_PROMPT_PREFIX = {
    "te": "TEL", "hi": "HIN", "ta": "TAM", "kn": "KAN", "ml": "MAL",
    "bn": "BEN", "mr": "MAR", "gu": "GUJ", "pa": "PAN", "or": "ORI",
    "as": "ASM",
}

_MODEL_CACHE: dict = {}
_PROMPT_CACHE: dict[str, str] = {}


class IndicF5Engine(TTSEngine):
    """AI4Bharat IndicF5 near-human synthesis (GPU recommended)."""

    name = "indicf5"
    title = "AI4Bharat IndicF5 (near-human, 11 Indic languages)"
    tier = TIER_PREMIUM
    offline = True
    needs_gpu = True
    languages = INDICF5_LANGS

    def available(self) -> bool:
        try:
            import torch  # noqa: F401
            import transformers  # noqa: F401
        except ImportError:
            return False
        return True

    def voices(self, language: str) -> list[VoiceInfo]:
        from engine.languages import get

        code = get(language).code
        if code not in INDICF5_LANGS:
            return []
        return [
            VoiceInfo(
                id="prompt",
                name="Repo prompt voice",
                language=code,
                description="reference clip bundled in the model repo",
            ),
            VoiceInfo(
                id="clone",
                name="Voice clone",
                language=code,
                description="pass ref_audio + ref_text (5-10 s clip) to clone any voice",
            ),
        ]

    def _model(self):
        if "model" in _MODEL_CACHE:
            return _MODEL_CACHE["model"]
        from engine import devices

        devices.prepare_torch()  # torch.jit shim for transformers 4.x
        from transformers import AutoModel

        model = AutoModel.from_pretrained(REPO_ID, trust_remote_code=True)
        device = devices.best_device()
        model = model.to(device).eval()
        _MODEL_CACHE["model"] = (model, device)
        return _MODEL_CACHE["model"]

    def _prompt_audio(self, code: str) -> str | None:
        """Download (and cache) one repo prompt clip for ``code``."""
        if code in _PROMPT_CACHE:
            return _PROMPT_CACHE[code]
        prefix = _PROMPT_PREFIX.get(code)
        if prefix is None:
            return None
        try:
            from huggingface_hub import hf_hub_download, list_repo_files

            candidates = [
                name
                for name in list_repo_files(REPO_ID, repo_type="model")
                if name.startswith(f"prompts/{prefix}")
                and name.lower().endswith((".wav", ".mp3", ".flac"))
            ]
            if not candidates:
                return None
            path = hf_hub_download(REPO_ID, filename=candidates[0], repo_type="model")
        except Exception:
            return None
        _PROMPT_CACHE[code] = path
        return path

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
        **kwargs,
    ) -> SynthesisResult:
        import numpy as np

        from engine.languages import get

        code = get(language).code
        if code not in INDICF5_LANGS:
            raise TTSEngineError(f"IndicF5 does not cover {code!r}")
        model, _device = self._model()
        if ref_audio is None:
            if voice == "clone" or (voice not in (None, "prompt")):
                raise TTSEngineError(
                    "IndicF5 voice cloning needs ref_audio (a 5-10 s wav/mp3) "
                    "+ ref_text (its transcript); use voice='prompt' for the repo voice"
                )
            ref_audio = self._prompt_audio(code)
            if ref_audio is None:
                raise TTSEngineError(
                    "no reference prompt available and no ref_audio given — "
                    "pass ref_audio=/path/clip.wav (and ref_text) to synthesize"
                )
        try:
            audio = model(text, ref_audio_path=ref_audio, ref_text=ref_text)
        except Exception as error:
            message = str(error)
            if "401" in message or "gated" in message.lower() or "restricted" in message.lower():
                raise TTSEngineError(
                    "ai4bharat/IndicF5 is a gated Hugging Face repo: open "
                    "https://huggingface.co/ai4bharat/IndicF5, accept the terms "
                    "with a free account, then authenticate once with "
                    "`huggingface-cli login` or set HF_TOKEN. Until then the "
                    "auto chain falls back to mms/edge/builtin."
                ) from error
            raise TTSEngineError(f"IndicF5 synthesis failed: {error}") from error
        samples = np.asarray(audio)
        if samples.dtype == np.int16:
            samples = samples.astype(np.float32) / 32768.0
        samples = samples.astype(np.float32)
        clamped = min(1.5, max(0.5, float(rate)))
        if clamped != 1.0:
            step = clamped
            indexes = np.arange(0, len(samples) - 1, step)
            samples = np.interp(indexes, np.arange(len(samples)), samples)
        return self._wav_result(
            samples,
            24000,
            voice or "prompt",
            code,
            meta={"kind": "indicf5", "ref_audio": ref_audio},
        )


ENGINE = IndicF5Engine()
