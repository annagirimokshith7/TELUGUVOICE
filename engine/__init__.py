"""TELUGUVOICE — multilingual, GPU-accelerated text-to-speech.

Layers:

* ``engine.synth``  — deterministic offline formant core (Telugu, stdlib-only).
* ``engine.neural`` — keyless Microsoft neural voices (edge-tts extra).
* ``engine.tts``    — v3 multi-engine facade: builtin / edge / mms / kokoro /
  indicf5 (AI4Bharat IndicF5) / omnivoice (k2-fsa OmniVoice), with GPU
  auto-detection (``engine.devices``), a language registry
  (``engine.languages``), translation (``engine.translate``) and a local
  video-dubbing pipeline (``engine.dub``).
"""

from __future__ import annotations

from engine.phones import SAMPLE_RATE
from engine.synth import synthesize, total_duration_ms
from engine.telugu import roman_syllables, to_phones
from engine.wav import validate_wav, write_wav
from engine.tts import (
    gpu_report,
    list_engines,
    list_languages,
    list_voices,
    speak,
    speak_to_file,
)

VERSION = "3.0.0"

__all__ = [
    "SAMPLE_RATE",
    "VERSION",
    "to_phones",
    "roman_syllables",
    "synthesize",
    "write_wav",
    "validate_wav",
    "speak",
    "speak_to_file",
    "list_languages",
    "list_engines",
    "list_voices",
    "gpu_report",
]
