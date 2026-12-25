"""Language registry for multilingual synthesis and translation.

Each entry carries the BCP-47-ish short code used across the engine
layer plus the Flores-200 code that AI4Bharat's IndicTrans2 expects.
Region-qualified inputs (``te-IN``) and English names (``telugu``) are
normalized to the short code.
"""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Language:
    """One supported language."""

    code: str          # short code used by the engine layer ("te")
    name: str          # English name
    native: str        # native-script name
    script: str        # writing system
    flores: str        # Flores-200 code for IndicTrans2 ("tel_Telu")
    indic: bool        # covered by AI4Bharat Indic models


LANGUAGES: dict[str, Language] = {
    lang.code: lang
    for lang in (
        Language("te", "Telugu", "తెలుగు", "Telugu", "tel_Telu", True),
        Language("hi", "Hindi", "हिन्दी", "Devanagari", "hin_Deva", True),
        Language("ta", "Tamil", "தமிழ்", "Tamil", "tam_Taml", True),
        Language("kn", "Kannada", "ಕನ್ನಡ", "Kannada", "kan_Knda", True),
        Language("ml", "Malayalam", "മലയാളം", "Malayalam", "mal_Mlym", True),
        Language("bn", "Bengali", "বাংলা", "Bengali", "ben_Beng", True),
        Language("mr", "Marathi", "मराठी", "Devanagari", "mar_Deva", True),
        Language("gu", "Gujarati", "ગુજરાતી", "Gujarati", "guj_Gujr", True),
        Language("pa", "Punjabi", "ਪੰਜਾਬੀ", "Gurmukhi", "pan_Guru", True),
        Language("or", "Odia", "ଓଡ଼ିଆ", "Odia", "ori_Orya", True),
        Language("as", "Assamese", "অসমীয়া", "Bengali", "asm_Beng", True),
        Language("ur", "Urdu", "اردو", "Arabic", "urd_Arab", True),
        Language("en", "English", "English", "Latin", "eng_Latn", False),
        Language("es", "Spanish", "Español", "Latin", "spa_Latn", False),
        Language("fr", "French", "Français", "Latin", "fra_Latn", False),
        Language("de", "German", "Deutsch", "Latin", "deu_Latn", False),
        Language("it", "Italian", "Italiano", "Latin", "ita_Latn", False),
        Language("pt", "Portuguese", "Português", "Latin", "por_Latn", False),
        Language("ru", "Russian", "Русский", "Cyrillic", "rus_Cyrl", False),
        Language("ar", "Arabic", "العربية", "Arabic", "arb_Arab", False),
        Language("ja", "Japanese", "日本語", "Japanese", "jpn_Jpan", False),
        Language("ko", "Korean", "한국어", "Hangul", "kor_Hang", False),
        Language("zh", "Chinese", "中文", "Han", "zho_Hans", False),
    )
}

#: Aliases accepted by :func:`normalize_code`.
_ALIASES: dict[str, str] = {
    "telugu": "te", "hindi": "hi", "tamil": "ta", "kannada": "kn",
    "malayalam": "ml", "bengali": "bn", "marathi": "mr", "gujarati": "gu",
    "punjabi": "pa", "odia": "or", "oriya": "or", "assamese": "as",
    "urdu": "ur", "english": "en", "tel": "te", "hin": "hi", "eng": "en",
}

#: Codes that AI4Bharat Indic models (IndicF5 / Indic Parler-TTS) cover.
INDIC_CODES: frozenset[str] = frozenset(
    code for code, lang in LANGUAGES.items() if lang.indic
)


def normalize_code(language: str) -> str:
    """Normalize ``te-IN`` / ``TELUGU`` / ``tel`` style input to ``te``.

    Raises ``ValueError`` for languages outside the registry.
    """
    raw = (language or "").strip()
    base = raw.split("-")[0].split("_")[0].lower()
    base = _ALIASES.get(base, base)
    if base not in LANGUAGES:
        known = ", ".join(sorted(LANGUAGES))
        raise ValueError(f"unsupported language {language!r} (supported: {known})")
    return base


def get(language: str) -> Language:
    """Registry entry for ``language`` (normalized)."""
    return LANGUAGES[normalize_code(language)]


def all_codes() -> list[str]:
    """Sorted list of registry codes."""
    return sorted(LANGUAGES)


def is_indic(code: str) -> bool:
    """True when ``code`` is one of the scheduled Indic languages."""
    return get(code).indic


def describe(code: str) -> dict[str, str]:
    """JSON-friendly language descriptor."""
    lang = get(code)
    return {
        "code": lang.code,
        "name": lang.name,
        "native": lang.native,
        "script": lang.script,
        "indic": lang.indic,
    }
