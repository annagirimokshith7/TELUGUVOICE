"""``mms`` engine — Meta MMS-TTS VITS models (local, torch).

One lightweight VITS checkpoint per language (~75M parameters) from the
facebook/mms-tts family, loaded through ``transformers``.  Runs fine on
CPU and flies on the RTX 4050.  16 kHz mono WAV output.  This is the
workhorse offline neural tier for Telugu when AI4Bharat models are not
downloaded yet.
"""

from __future__ import annotations

from engine.engines import (
    SynthesisResult,
    TTSEngine,
    TTSEngineError,
    TIER_HIGH,
    VoiceInfo,
)

#: Language code -> MMS checkpoint repo.
MMS_REPOS: dict[str, str] = {
    "te": "facebook/mms-tts-tel",
    "hi": "facebook/mms-tts-hin",
    "ta": "facebook/mms-tts-tam",
    "kn": "facebook/mms-tts-kan",
    "ml": "facebook/mms-tts-mal",
    "bn": "facebook/mms-tts-ben",
    "mr": "facebook/mms-tts-mar",
    "gu": "facebook/mms-tts-guj",
    "pa": "facebook/mms-tts-pan",
    "or": "facebook/mms-tts-ory",
    "as": "facebook/mms-tts-asm",
    "ur": "facebook/mms-tts-urd",
    "en": "facebook/mms-tts-eng",
}

_MODEL_CACHE: dict[str, tuple] = {}


class MMSEngine(TTSEngine):
    """Local VITS synthesis via Meta MMS-TTS checkpoints."""

    name = "mms"
    title = "Meta MMS-TTS (local VITS, 16 kHz)"
    tier = TIER_HIGH
    offline = True
    languages = frozenset(MMS_REPOS)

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
        if code not in MMS_REPOS:
            return []
        return [
            VoiceInfo(
                id="vits",
                name=f"MMS VITS ({MMS_REPOS[code]})",
                language=code,
                description="single-speaker VITS checkpoint",
            )
        ]

    def _load(self, repo: str):
        """Load and cache (model, tokenizer) for one checkpoint."""
        if repo in _MODEL_CACHE:
            return _MODEL_CACHE[repo]
        from engine import devices

        devices.prepare_torch()  # torch.jit shim for transformers 4.x
        from transformers import AutoTokenizer, VitsModel

        model = VitsModel.from_pretrained(repo)
        tokenizer = AutoTokenizer.from_pretrained(repo)
        device = devices.best_device()
        dtype_name = devices.best_dtype()
        if device == "cuda" and dtype_name == "float16":
            model = model.half()
        model = model.to(device).eval()
        _MODEL_CACHE[repo] = (model, tokenizer, device)
        return _MODEL_CACHE[repo]

    @staticmethod
    def unload() -> None:
        """Drop cached models and free GPU memory."""
        _MODEL_CACHE.clear()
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
        import torch  # noqa: F401  (availability checked)

        from engine.languages import get

        code = get(language).code
        repo = MMS_REPOS.get(code)
        if repo is None:
            raise TTSEngineError(f"no MMS checkpoint for {code!r}")
        model, tokenizer, device = self._load(repo)
        inputs = tokenizer(text, return_tensors="pt").to(device)
        try:
            with torch.no_grad():
                waveform = model(**inputs).waveform
        except Exception as error:
            raise TTSEngineError(f"MMS synthesis failed: {error}") from error
        samples = waveform.squeeze().detach().cpu().float().numpy()
        clamped = min(1.5, max(0.5, float(rate)))
        if clamped != 1.0:  # cheap resample-based speed change
            import numpy as np

            step = clamped
            indexes = np.arange(0, len(samples) - 1, step)
            samples = np.interp(indexes, np.arange(len(samples)), samples)
        return self._wav_result(
            samples,
            16000,
            voice or "vits",
            code,
            meta={"kind": "mms-vits", "repo": repo},
        )


ENGINE = MMSEngine()
