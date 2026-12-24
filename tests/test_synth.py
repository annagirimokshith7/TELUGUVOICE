"""Duration, determinism and output-bound tests for the synthesis engine."""

from __future__ import annotations

import math
import struct

import pytest

from engine import SAMPLE_RATE, synthesize, to_phones, write_wav
from engine.synth import LCG, total_duration_ms
from engine.wav import validate_wav


def _phones(text: str) -> list[dict]:
    return to_phones(text)[0]


def test_sample_rate_is_22050() -> None:
    assert SAMPLE_RATE == 22050


def test_duration_math() -> None:
    a = _phones("అ")
    assert total_duration_ms(a, 1.0) == 140
    assert total_duration_ms(a, 0.5) == 70  # rate 0.5 halves every duration
    assert total_duration_ms(a, 1.5) == 210
    halo = _phones("హలో")
    assert total_duration_ms(halo, 1.0) == 570  # 90 + 140 + 90 + 250
    assert total_duration_ms(halo, 0.5) == 285


def test_sample_count_matches_duration() -> None:
    halo = _phones("హలో")
    samples = synthesize(halo)
    ms = total_duration_ms(halo, 1.0)
    assert abs(len(samples) - ms * SAMPLE_RATE / 1000.0) <= 4  # per-phone rounding slack


def test_rate_scales_sample_count() -> None:
    halo = _phones("హలో")
    full = len(synthesize(halo, rate=1.0))
    half = len(synthesize(halo, rate=0.5))
    assert abs(2 * half - full) <= 8  # exact up to per-phone rounding


def test_determinism() -> None:
    phones = _phones("నమస్కారం")
    first = synthesize(phones)
    second = synthesize(phones)
    assert first == second
    assert write_wav(first) == write_wav(second)


def test_non_silence() -> None:
    wav = write_wav(synthesize(_phones("హలో")))
    info = validate_wav(wav)
    values = struct.unpack(f"<{info['frames']}h", wav[44:])
    rms = math.sqrt(sum(v * v for v in values) / len(values))
    assert rms > 100  # int16 scale


def test_output_bounds_and_peak() -> None:
    samples = synthesize(_phones("హలో"))
    assert all(-1.0 <= v <= 1.0 for v in samples)
    assert max(abs(v) for v in samples) == pytest.approx(0.85, abs=1e-9)


def test_rate_is_clamped() -> None:
    phones = _phones("అ")
    assert synthesize(phones, rate=0.1) == synthesize(phones, rate=0.5)
    assert synthesize(phones, rate=9.0) == synthesize(phones, rate=1.5)


def test_lcg_first_value_and_determinism() -> None:
    one = LCG(42)
    two = LCG(42)
    a = [one.next_u32() for _ in range(6)]
    b = [two.next_u32() for _ in range(6)]
    assert a == b
    assert a[0] == 1083814273  # (1664525 * 42 + 1013904223) mod 2**32


def test_lcg_bipolar_range() -> None:
    gen = LCG(42)
    values = [gen.next_bipolar() for _ in range(1000)]
    assert all(-1.0 <= v < 1.0 for v in values)


def test_empty_phone_list() -> None:
    assert synthesize([]) == []
    assert total_duration_ms([], 1.0) == 0


def test_pause_only_is_silent_but_valid() -> None:
    phones = _phones("???")
    samples = synthesize(phones)
    assert all(v == 0.0 for v in samples)
    info = validate_wav(write_wav(samples))
    assert info["frames"] == len(samples)
    assert info["duration"] == pytest.approx(1.5, abs=0.05)  # 3 x 500 ms


def test_stop_durations_are_component_based() -> None:
    # k = 10 closure + 12 burst; gh = 25 prevoice + 10 + 12 + 60 aspiration.
    k = {"id": "k", "type": "consonant", "ms": 70, "syllable": None}
    gh = {"id": "gh", "type": "consonant", "ms": 70, "syllable": None}
    assert total_duration_ms([k], 1.0) == 22
    assert total_duration_ms([gh], 1.0) == 107
