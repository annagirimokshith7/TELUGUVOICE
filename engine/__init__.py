"""TELUGUVOICE — offline-first Telugu text-to-speech.

Pure-stdlib offline engine: Telugu grapheme-to-phoneme conversion
(:func:`to_phones` / :func:`roman_syllables`), deterministic formant
synthesis (:func:`synthesize` at 22050 Hz), and canonical 16-bit WAV
output (:func:`write_wav`).  No third-party dependencies.

Optional neural layer: :mod:`engine.neural` adds human-sounding
Microsoft voices (``te-IN-ShrutiNeural`` / ``te-IN-MohanNeural``) via
the keyless edge-tts service when the ``teluguvoice[neural]`` extra
is installed.
"""

from __future__ import annotations

from engine.phones import SAMPLE_RATE
from engine.synth import synthesize, total_duration_ms
from engine.telugu import roman_syllables, to_phones
from engine.wav import validate_wav, write_wav

VERSION = "2.0.0"

__all__ = [
    "SAMPLE_RATE",
    "VERSION",
    "to_phones",
    "roman_syllables",
    "synthesize",
    "write_wav",
]
