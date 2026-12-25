"""Translation for the dubbing pipeline via AI4Bharat IndicTrans2.

IndicTrans2 covers all 22 scheduled Indic languages plus English with
three model directions: en->indic, indic->en and indic->indic.  Models
are MIT-licensed and downloaded from Hugging Face on first use; the
``IndicTransToolkit`` provides text normalization (IndicProcessor).

Install::

    pip install torch transformers sentencepiece
    pip install git+https://github.com/AI4Bharat/IndicTransToolkit.git

Optional quantization: pass ``load_in_8bit=True`` (needs bitsandbytes)
to halve VRAM on 6 GB laptop GPUs.
"""

from __future__ import annotations

from engine import languages as _languages

#: Direction -> Hugging Face model id (MIT license).
INDICTRANS_MODELS: dict[str, str] = {
    "en-indic": "ai4bharat/indictrans2-en-indic-1B",
    "indic-en": "ai4bharat/indictrans2-indic-en-1B",
    "indic-indic": "ai4bharat/indictrans2-indic-indic-1B",
}

_TRANSLATOR_CACHE: dict[str, "Translator"] = {}


def direction_for(src: str, tgt: str) -> str:
    """IndicTrans2 direction for a language pair."""
    src_indic = _languages.is_indic(src)
    tgt_indic = _languages.is_indic(tgt)
    if not src_indic and not tgt_indic:
        raise ValueError(
            f"IndicTrans2 translates between English and Indic languages, got {src!r}->{tgt!r}"
        )
    if not src_indic:
        return "en-indic"
    if not tgt_indic:
        return "indic-en"
    return "indic-indic"


def toolkit_available() -> bool:
    """True when torch + transformers + IndicTransToolkit are importable."""
    try:
        import torch  # noqa: F401
        import transformers  # noqa: F401
        from IndicTransToolkit import IndicProcessor  # noqa: F401
    except ImportError:
        return False
    return True


class Translator:
    """Lazy, cached IndicTrans2 translation for one direction."""

    def __init__(self, direction: str, device: str | None = None, load_in_8bit: bool = False):
        import torch
        from IndicTransToolkit import IndicProcessor
        from transformers import AutoModelForSeq2SeqLM, AutoTokenizer

        from engine import devices

        self.direction = direction
        model_name = INDICTRANS_MODELS[direction]
        self.device = device or devices.best_device()
        dtype = torch.float16 if devices.best_dtype() == "float16" else torch.float32
        self.processor = IndicProcessor(inference=True)
        self.tokenizer = AutoTokenizer.from_pretrained(model_name, trust_remote_code=True)
        load_kwargs: dict = {"trust_remote_code": True}
        if load_in_8bit and self.device == "cuda":
            load_kwargs["load_in_8bit"] = True
        else:
            load_kwargs["torch_dtype"] = dtype
        self.model = AutoModelForSeq2SeqLM.from_pretrained(model_name, **load_kwargs)
        if not load_in_8bit:
            self.model = self.model.to(self.device)
        self.model.eval()

    def translate(self, texts: list[str], src: str, tgt: str) -> list[str]:
        """Translate ``texts`` (source-language strings) into ``tgt``."""
        import torch

        src_flores = _languages.get(src).flores
        tgt_flores = _languages.get(tgt).flores
        batch = self.processor.preprocess(
            texts, src_lang=src_flores, tgt_lang=tgt_flores
        )
        encoded = self.tokenizer(
            batch,
            return_tensors="pt",
            padding=True,
            truncation=True,
        ).to(self.device)
        with torch.inference_mode():
            generated = self.model.generate(
                **encoded,
                use_cache=True,
                min_length=1,
                max_new_tokens=256,
                num_beams=5,
                num_return_sequences=1,
            )
        decoded = self.tokenizer.batch_decode(
            generated.detach().cpu().tolist(), skip_special_tokens=True
        )
        try:
            return self.processor.postprocess(
                decoded, src_lang=src_flores, tgt_lang=tgt_flores
            )
        except TypeError:  # older toolkit signature
            eng_lang = tgt_flores if self.direction == "en-indic" else src_flores
            return self.processor.postprocess(decoded, eng_lang=eng_lang)

    def unload(self) -> None:
        from engine import devices

        del self.model
        devices.clear_gpu_cache()


def get_translator(src: str, tgt: str) -> Translator:
    """Cached translator for the src->tgt direction."""
    direct = direction_for(src, tgt)
    if direct not in _TRANSLATOR_CACHE:
        _TRANSLATOR_CACHE[direct] = Translator(direct)
    return _TRANSLATOR_CACHE[direct]


def translate_texts(texts: list[str], src: str, tgt: str) -> list[str]:
    """Convenience wrapper: translate a batch of strings."""
    if src == tgt or not texts:
        return list(texts)
    if not toolkit_available():
        raise RuntimeError(
            "translation needs torch + transformers + IndicTransToolkit — "
            "pip install torch transformers sentencepiece && "
            "pip install git+https://github.com/AI4Bharat/IndicTransToolkit.git"
        )
    return get_translator(src, tgt).translate(texts, src, tgt)
