"""Canonical phone inventory and synthesis parameters for TELUGUVOICE.

This module is the single source of truth for the acoustic specification:
vowel formant targets, consonant manner/place/voicing data, burst
frequencies, transition loci, and every fixed constant used by the
deterministic formant synthesizer in :mod:`engine.synth`.

The tables encode the TELUGUVOICE v1.0.0 canonical specification.  A few
values the specification leaves open are fixed here once (marked
``# chosen``) so that every implementation of the engine is bit-for-bit
deterministic.
"""

from __future__ import annotations

from dataclasses import dataclass

#: Audio sample rate (Hz) used across the whole engine.
SAMPLE_RATE: int = 22050

# ---------------------------------------------------------------------------
# Formant bank
# ---------------------------------------------------------------------------

#: Resonator bandwidths (Hz) for F1 / F2 / F3.
FORMANT_BW = (80.0, 90.0, 120.0)
#: Parallel mix gains for F1 / F2 / F3.
FORMANT_GAIN = (1.0, 0.63, 0.40)

# ---------------------------------------------------------------------------
# Source model (voiced impulse train + LCG white noise)
# ---------------------------------------------------------------------------

F0_START_HZ = 135.0
F0_END_HZ = 95.0
#: Maximum per-phone f0 jitter, as a fraction of the base f0 (+/- 3%).
F0_JITTER = 0.03

LCG_SEED = 42
LCG_MULTIPLIER = 1664525
LCG_INCREMENT = 1013904223
LCG_MODULUS = 2**32

# ---------------------------------------------------------------------------
# Consonant realization constants (component durations in ms, bandwidths,
# gains).  Stop/affricate realizations are built from these fixed parts;
# the table ``ms`` for stops/affricates is a nominal value only.
# ---------------------------------------------------------------------------

NASAL_GAIN = 0.55
PREVOICE_MS = 25.0
CLOSURE_MS = 10.0
BURST_MS = 12.0
ASPIRATION_MS = 60.0
AFFRICATE_FRIC_MS = 50.0
BURST_BW_HZ = 1000.0
BURST_GAIN = 0.7
SIBILANT_BW_HZ = 1200.0
SIBILANT_GAIN = 0.5
ASPIRATION_GAIN = 0.35
PREVOICE_GAIN = 0.30  # chosen: spec marks pre-voicing optional, level unspecified
BREATH_GAIN = 0.25  # /h/ broadband noise

# ---------------------------------------------------------------------------
# Transitions, fades, timing and output limits
# ---------------------------------------------------------------------------

CV_RAMP_MS = 50.0
VC_RAMP_MS = 40.0
F1_ONSET_HZ = 250.0
FADE_MS = 12.0
PEAK_TARGET = 0.85
RATE_MIN = 0.5
RATE_MAX = 1.5


# ---------------------------------------------------------------------------
# Vowels
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class VowelSpec:
    """Acoustic specification of one vowel phone.

    ``glide`` optionally holds the end-target formant triple of a
    diphthong; the synthesizer interpolates linearly from ``f1/f2/f3``
    to ``glide`` across the phone.
    """

    id: str
    f1: float
    f2: float
    f3: float
    ms: int
    glide: tuple[float, float, float] | None = None


VOWELS: dict[str, VowelSpec] = {
    "a": VowelSpec("a", 700, 1200, 2600, 140),
    "aa": VowelSpec("aa", 650, 1150, 2550, 240),
    "i": VowelSpec("i", 350, 2100, 2900, 130),
    "ii": VowelSpec("ii", 320, 2150, 2950, 240),
    "u": VowelSpec("u", 380, 850, 2400, 130),
    "uu": VowelSpec("uu", 340, 800, 2350, 240),
    "ru": VowelSpec("ru", 350, 1100, 1900, 200),
    "e": VowelSpec("e", 480, 1900, 2700, 140),
    "ee": VowelSpec("ee", 450, 1900, 2700, 240),
    "o": VowelSpec("o", 480, 900, 2500, 150),
    "oo": VowelSpec("oo", 450, 850, 2450, 250),
    "ai": VowelSpec("ai", 700, 1200, 2600, 260, glide=(350, 2100, 2900)),
    "au": VowelSpec("au", 700, 1200, 2600, 270, glide=(380, 850, 2400)),
}


# ---------------------------------------------------------------------------
# Consonants
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class ConsonantSpec:
    """Specification of one consonant phone.

    ``burst_hz`` is the band-pass centre of the stop/affricate burst or
    sibilant frication; 0 means broadband (/h/).  ``formants`` holds the
    murmur targets for nasals and the (fixed or gliding) targets for
    liquids and approximants.  ``am_hz``/``am_depth`` describe trill
    amplitude modulation, ``glide_f2`` the F2 glide of /y/.
    """

    id: str
    manner: str  # stop | affricate | nasal | sibilant | fricative | trill | lateral | approximant
    place: str  # velar | palatal | retroflex | dental | labial | alveolar | glottal
    voiced: bool
    burst_hz: int
    ms: int
    aspirated: bool = False
    formants: tuple[float, float, float] | None = None
    am_hz: float | None = None
    am_depth: float | None = None
    glide_f2: tuple[float, float] | None = None


CONSONANTS: dict[str, ConsonantSpec] = {
    # velar stops
    "k": ConsonantSpec("k", "stop", "velar", False, 2000, 70),
    "kh": ConsonantSpec("kh", "stop", "velar", False, 2000, 70, aspirated=True),
    "g": ConsonantSpec("g", "stop", "velar", True, 1900, 70),
    "gh": ConsonantSpec("gh", "stop", "velar", True, 1900, 70, aspirated=True),
    "ng": ConsonantSpec("ng", "nasal", "velar", True, 0, 90, formants=(300, 1100, 2300)),
    # palatal affricates + nasal
    "ch": ConsonantSpec("ch", "affricate", "palatal", False, 3500, 90),
    "chh": ConsonantSpec("chh", "affricate", "palatal", False, 3500, 90, aspirated=True),
    "j": ConsonantSpec("j", "affricate", "palatal", True, 3200, 90),
    "jh": ConsonantSpec("jh", "affricate", "palatal", True, 3200, 90, aspirated=True),
    "ny": ConsonantSpec("ny", "nasal", "palatal", True, 0, 90, formants=(280, 2200, 2900)),
    # retroflex stops + nasal
    "T": ConsonantSpec("T", "stop", "retroflex", False, 1600, 80),
    "Th": ConsonantSpec("Th", "stop", "retroflex", False, 1600, 80, aspirated=True),
    "D": ConsonantSpec("D", "stop", "retroflex", True, 1500, 80),
    "Dh": ConsonantSpec("Dh", "stop", "retroflex", True, 1500, 80, aspirated=True),
    "N": ConsonantSpec("N", "nasal", "retroflex", True, 0, 95, formants=(280, 1000, 2200)),
    # dental stops + nasal
    "t": ConsonantSpec("t", "stop", "dental", False, 4000, 70),
    "th": ConsonantSpec("th", "stop", "dental", False, 4000, 70, aspirated=True),
    "d": ConsonantSpec("d", "stop", "dental", True, 3800, 70),
    "dh": ConsonantSpec("dh", "stop", "dental", True, 3800, 70, aspirated=True),
    "n": ConsonantSpec("n", "nasal", "dental", True, 0, 90, formants=(300, 1300, 2500)),
    # labial stops + nasal
    "p": ConsonantSpec("p", "stop", "labial", False, 800, 70),
    "ph": ConsonantSpec("ph", "stop", "labial", False, 800, 70, aspirated=True),
    "b": ConsonantSpec("b", "stop", "labial", True, 750, 70),
    "bh": ConsonantSpec("bh", "stop", "labial", True, 750, 70, aspirated=True),
    "m": ConsonantSpec("m", "nasal", "labial", True, 0, 95, formants=(280, 900, 2200)),
    # approximants, trills, laterals (F1/F2/F3 chosen where unspecified)
    "y": ConsonantSpec("y", "approximant", "palatal", True, 0, 70,
                       formants=(280, 280, 3000), glide_f2=(280, 2200)),
    "r": ConsonantSpec("r", "trill", "alveolar", True, 0, 80,
                       formants=(400, 1300, 2500), am_hz=22.0, am_depth=0.7),
    "rr": ConsonantSpec("rr", "trill", "retroflex", True, 0, 110,
                        formants=(400, 1100, 2000), am_hz=18.0, am_depth=0.7),
    "l": ConsonantSpec("l", "lateral", "dental", True, 0, 90, formants=(350, 1100, 2400)),
    "L": ConsonantSpec("L", "lateral", "retroflex", True, 0, 110, formants=(350, 1000, 2200)),
    "v": ConsonantSpec("v", "approximant", "labial", True, 0, 70, formants=(350, 850, 2400)),
    # sibilants
    "sh1": ConsonantSpec("sh1", "sibilant", "palatal", False, 4200, 110),
    "sh2": ConsonantSpec("sh2", "sibilant", "retroflex", False, 3000, 120),
    "s": ConsonantSpec("s", "sibilant", "dental", False, 5000, 110),
    # glottal fricative
    "h": ConsonantSpec("h", "fricative", "glottal", False, 0, 90),
}


#: Pause phone id.
PAUSE_ID = "pau"


#: F2 place loci used for CV / VC formant transitions.  The glottal place
#: of /h/ is intentionally absent, which means "no ramp".  The alveolar
#: locus (trill /r/) is chosen to share the dental locus.
F2_LOCUS: dict[str, float] = {
    "labial": 900.0,
    "dental": 1700.0,
    "alveolar": 1700.0,  # chosen: alveolar shares the dental locus
    "retroflex": 1300.0,
    "palatal": 2000.0,
    "velar": 2300.0,
}


#: Spoken-out digit words, as phone id tuples (0..9).
DIGIT_WORDS: dict[str, tuple[str, ...]] = {
    "0": ("s", "u", "n", "n", "a"),  # sunna
    "1": ("o", "k", "a", "t", "i"),  # okati
    "2": ("r", "e", "n", "D", "u"),  # rendu
    "3": ("m", "uu", "D", "u"),  # muudu
    "4": ("n", "aa", "l", "u", "g", "u"),  # naalugu
    "5": ("ai", "d", "u"),  # aidu
    "6": ("aa", "r", "u"),  # aaru
    "7": ("ee", "D", "u"),  # eedu
    "8": ("e", "n", "i", "m", "i", "d", "i"),  # enimidi
    "9": ("t", "o", "m", "m", "i", "d", "i"),  # tommidi
}


def get_vowel(phone_id: str) -> VowelSpec | None:
    """Return the vowel spec for ``phone_id`` or ``None``."""
    return VOWELS.get(phone_id)


def get_consonant(phone_id: str) -> ConsonantSpec | None:
    """Return the consonant spec for ``phone_id`` or ``None``."""
    return CONSONANTS.get(phone_id)


def is_vowel_id(phone_id: str) -> bool:
    """True when ``phone_id`` names a vowel phone."""
    return phone_id in VOWELS


def is_consonant_id(phone_id: str) -> bool:
    """True when ``phone_id`` names a consonant phone."""
    return phone_id in CONSONANTS
