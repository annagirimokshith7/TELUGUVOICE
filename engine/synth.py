"""Deterministic formant synthesis for TELUGUVOICE.

Pipeline (22050 Hz, mono, float samples in ``[-1, 1]``):

1. Per phone, realized sample counts are derived from the canonical
   durations (vowels/nasals/liquids/fricatives/pauses use the table
   ``ms``; stops and affricates are built from fixed components:
   pre-voicing + closure + burst [+ aspiration] and burst + frication
   [+ aspiration]).
2. Voiced phones are driven by an impulse train whose f0 declines
   linearly from 135 Hz to 95 Hz across the whole utterance, with a
   deterministic +/-3% per-phone jitter drawn from the shared LCG
   (seed 42, re-seeded at every :func:`synthesize` call).
3. The source passes through a bank of three parallel resonators
   (F1/F2/F3, bandwidths 80/90/120 Hz, gains 1.0/0.63/0.40).  Vowel
   formants glide (diphthongs) and ramp toward consonant place loci for
   CV/VC transitions; nasals use fixed murmur formants at gain 0.55;
   trills add amplitude modulation.
4. Unvoiced phones use LCG white noise through RBJ band-pass biquads.
5. Every phone gets a 12 ms linear fade in/out; the rate multiplier
   (clamped to 0.5-1.5) scales all durations including pauses.
6. Post-processing: DC removal, then peak normalization to 0.85.

The module is pure Python stdlib and free of wall-clock or random state:
identical input always yields identical output.
"""

from __future__ import annotations

import math
from typing import TYPE_CHECKING, Sequence

from engine.phones import (
    AFFRICATE_FRIC_MS,
    ASPIRATION_GAIN,
    ASPIRATION_MS,
    BURST_BW_HZ,
    BURST_GAIN,
    BURST_MS,
    CLOSURE_MS,
    CONSONANTS,
    F0_END_HZ,
    F0_JITTER,
    F0_START_HZ,
    F1_ONSET_HZ,
    FADE_MS,
    FORMANT_BW,
    FORMANT_GAIN,
    F2_LOCUS,
    LCG_INCREMENT,
    LCG_MODULUS,
    LCG_MULTIPLIER,
    LCG_SEED,
    NASAL_GAIN,
    PEAK_TARGET,
    PREVOICE_GAIN,
    PREVOICE_MS,
    RATE_MAX,
    RATE_MIN,
    SAMPLE_RATE,
    SIBILANT_BW_HZ,
    SIBILANT_GAIN,
    BREATH_GAIN,
    VOWELS,
    CV_RAMP_MS,
    VC_RAMP_MS,
)

if TYPE_CHECKING:  # pragma: no cover - typing only
    from engine.telugu import PhoneRecord


#: Samples per ms of the fixed ramp/fade constants.
_FADE_SAMPLES = int(round(FADE_MS * SAMPLE_RATE / 1000.0))
_CV_RAMP_SAMPLES = int(round(CV_RAMP_MS * SAMPLE_RATE / 1000.0))
_VC_RAMP_SAMPLES = int(round(VC_RAMP_MS * SAMPLE_RATE / 1000.0))


class LCG:
    """Spec linear congruential generator: x = (1664525x + 1013904223) mod 2**32.

    Used both for the +/-3% per-phone f0 jitter and for the white-noise
    source.  A single shared instance is re-seeded at the start of every
    :func:`synthesize` call, which keeps the whole pipeline deterministic.
    """

    __slots__ = ("_state",)

    def __init__(self, seed: int = LCG_SEED) -> None:
        self._state = seed

    def next_u32(self) -> int:
        """Next raw 32-bit state value."""
        self._state = (LCG_MULTIPLIER * self._state + LCG_INCREMENT) % LCG_MODULUS
        return self._state

    def next_bipolar(self) -> float:
        """Next white-noise sample in ``[-1, 1)``."""
        return 2.0 * (self.next_u32() / LCG_MODULUS) - 1.0

    def next_jitter(self) -> float:
        """Next per-phone f0 multiplier, 1 +/- 3%."""
        return 1.0 + F0_JITTER * self.next_bipolar()


# ---------------------------------------------------------------------------
# Filters (coefficient caches are pure functions of frequency)
# ---------------------------------------------------------------------------

_RESONATOR_CACHE: dict[tuple[int, int], tuple[float, float]] = {}
_BANDPASS_CACHE: dict[tuple[int, int], tuple[float, float, float, float]] = {}


def _resonator_coeffs(freq: float, bw: float) -> tuple[float, float]:
    """Coefficients (a1, a2) of y[n] = x[n] + a1*y[n-1] - a2*y[n-2]."""
    key = (int(round(freq)), int(round(bw)))
    coeffs = _RESONATOR_CACHE.get(key)
    if coeffs is None:
        r = math.exp(-math.pi * bw / SAMPLE_RATE)
        theta = 2.0 * math.pi * freq / SAMPLE_RATE
        coeffs = (2.0 * r * math.cos(theta), r * r)
        _RESONATOR_CACHE[key] = coeffs
    return coeffs


def _bandpass_coeffs(freq: float, bw: float) -> tuple[float, float, float, float]:
    """Normalized RBJ band-pass biquad coefficients (0 dB peak gain).

    Returns ``(b0, b2, a1, a2)`` for the direct form I difference
    equation ``y = b0*x + b2*x2 + a1*y1 + a2*y2`` with ``b1 = 0``; Q is
    derived from the bandwidth as ``Q = f / bw``.
    """
    key = (int(round(freq)), int(round(bw)))
    coeffs = _BANDPASS_CACHE.get(key)
    if coeffs is None:
        w0 = 2.0 * math.pi * freq / SAMPLE_RATE
        q = freq / bw
        alpha = math.sin(w0) / (2.0 * q)
        a0 = 1.0 + alpha
        coeffs = (
            alpha / a0,
            -alpha / a0,
            2.0 * math.cos(w0) / a0,       # -a1/a0, sign folded for DF1
            (alpha - 1.0) / a0,             # -a2/a0, sign folded for DF1
        )
        _BANDPASS_CACHE[key] = coeffs
    return coeffs


class _Resonator:
    """One two-pole formant resonator with an output gain."""

    __slots__ = ("_a1", "_a2", "_gain", "_y1", "_y2")

    def __init__(self, freq: float, bw: float, gain: float = 1.0) -> None:
        self._a1, self._a2 = _resonator_coeffs(freq, bw)
        self._gain = gain
        self._y1 = 0.0
        self._y2 = 0.0

    def set_frequency(self, freq: float, bw: float) -> None:
        """Update coefficients (cached) for a gliding formant target."""
        self._a1, self._a2 = _resonator_coeffs(freq, bw)

    def process(self, x: float) -> float:
        y = x + self._a1 * self._y1 - self._a2 * self._y2
        self._y2 = self._y1
        self._y1 = y
        return self._gain * y


class _FormantBank:
    """Three parallel formant resonators mixed 1.0 / 0.63 / 0.40."""

    __slots__ = ("_resonators",)

    def __init__(self) -> None:
        self._resonators = tuple(
            _Resonator(500.0, bw, gain) for bw, gain in zip(FORMANT_BW, FORMANT_GAIN)
        )

    def process(self, x: float, freqs: tuple[float, float, float]) -> float:
        r0, r1, r2 = self._resonators
        r0.set_frequency(freqs[0], FORMANT_BW[0])
        r1.set_frequency(freqs[1], FORMANT_BW[1])
        r2.set_frequency(freqs[2], FORMANT_BW[2])
        return r0.process(x) + r1.process(x) + r2.process(x)


class _Bandpass:
    """RBJ band-pass biquad for noise excitation."""

    __slots__ = ("_b0", "_b2", "_a1", "_a2", "_x2", "_y1", "_y2")

    def __init__(self, freq: float, bw: float) -> None:
        self._b0, self._b2, self._a1, self._a2 = _bandpass_coeffs(freq, bw)
        self._x2 = 0.0
        self._y1 = 0.0
        self._y2 = 0.0

    def process(self, x: float) -> float:
        y = self._b0 * x + self._b2 * self._x2 + self._a1 * self._y1 + self._a2 * self._y2
        self._x2 = x
        self._y2 = self._y1
        self._y1 = y
        return y


class _ImpulseTrain:
    """Voiced source: exactly one unit impulse per fundamental period."""

    __slots__ = ("_phase",)

    def __init__(self) -> None:
        self._phase = 0.0

    def next(self, f0: float) -> float:
        self._phase += f0 / SAMPLE_RATE
        if self._phase >= 1.0:
            self._phase -= 1.0
            return 1.0
        return 0.0


# ---------------------------------------------------------------------------
# Duration model
# ---------------------------------------------------------------------------


def _clamp_rate(rate: float) -> float:
    """Clamp the rate multiplier into [0.5, 1.5]; NaN falls back to 1.0."""
    value = float(rate)
    if value != value:  # NaN
        return 1.0
    if value < RATE_MIN:
        return RATE_MIN
    if value > RATE_MAX:
        return RATE_MAX
    return value


def _phone_ms(phone: PhoneRecord) -> float:
    """Realized base duration of one phone record (ms, before rate)."""
    if phone["type"] != "consonant":
        return float(phone["ms"])
    spec = CONSONANTS.get(phone["id"])
    if spec is None:
        return float(phone["ms"])
    if spec.manner == "stop":
        ms = CLOSURE_MS + BURST_MS
        if spec.voiced:
            ms += PREVOICE_MS
        if spec.aspirated:
            ms += ASPIRATION_MS
        return ms
    if spec.manner == "affricate":
        ms = BURST_MS + AFFRICATE_FRIC_MS
        if spec.aspirated:
            ms += ASPIRATION_MS
        return ms
    return float(phone["ms"])


def _phone_samples(phone: PhoneRecord, rate: float) -> int:
    """Realized sample count of one phone record at ``rate``."""
    return int(round(_phone_ms(phone) * rate * SAMPLE_RATE / 1000.0))


def total_duration_ms(phones: Sequence[PhoneRecord], rate: float = 1.0) -> int:
    """Total synthesized duration of ``phones`` in milliseconds.

    Consistent with the sample count produced by :func:`synthesize`
    (both derive from the same per-phone rounding).
    """
    rate = _clamp_rate(rate)
    total_samples = sum(_phone_samples(phone, rate) for phone in phones)
    return int(round(total_samples / SAMPLE_RATE * 1000.0))


def _alloc(total: int, part_ms: Sequence[float]) -> list[int]:
    """Split ``total`` samples across parts proportional to their ms."""
    if not part_ms:
        return []
    ms_sum = sum(part_ms)
    counts = [int(round(total * part / ms_sum)) for part in part_ms[:-1]]
    counts.append(total - sum(counts))
    return counts


# ---------------------------------------------------------------------------
# Per-phone synthesis
# ---------------------------------------------------------------------------


def _f0_at(sample_index: int, total: int) -> float:
    """Linear f0 declination from 135 Hz to 95 Hz across the utterance."""
    if total <= 1:
        return F0_START_HZ
    fraction = sample_index / (total - 1)
    return F0_START_HZ + (F0_END_HZ - F0_START_HZ) * fraction


def _locus_before(phones: Sequence[PhoneRecord], idx: int) -> float | None:
    """F2 locus of the consonant directly before ``phones[idx]``, if any."""
    if idx == 0:
        return None
    phone = phones[idx - 1]
    if phone["type"] != "consonant":
        return None
    spec = CONSONANTS.get(phone["id"])
    if spec is None:
        return None
    return F2_LOCUS.get(spec.place)  # glottal (h) is absent -> no ramp


def _locus_after(phones: Sequence[PhoneRecord], idx: int) -> float | None:
    """F2 locus of the consonant directly after ``phones[idx]``, if any."""
    if idx + 1 >= len(phones):
        return None
    phone = phones[idx + 1]
    if phone["type"] != "consonant":
        return None
    spec = CONSONANTS.get(phone["id"])
    if spec is None:
        return None
    return F2_LOCUS.get(spec.place)


def _following_vowel_formants(phones: Sequence[PhoneRecord], idx: int) -> tuple[float, float, float]:
    """Formant targets of the vowel after ``idx`` (schwa fallback /a/)."""
    if idx + 1 < len(phones) and phones[idx + 1]["type"] == "vowel":
        spec = VOWELS[phones[idx + 1]["id"]]
        return (spec.f1, spec.f2, spec.f3)
    fallback = VOWELS["a"]
    return (fallback.f1, fallback.f2, fallback.f3)


def _vowel_segment(spec, n, phones, idx, train, gi, total, jitter):
    """Vowel with diphthong glide and CV/VC locus transitions."""
    prev_locus = _locus_before(phones, idx)
    next_locus = _locus_after(phones, idx)
    lc = min(_CV_RAMP_SAMPLES, n // 2) if prev_locus is not None else 0
    lv = min(_VC_RAMP_SAMPLES, n // 2) if next_locus is not None else 0
    bank = _FormantBank()
    out = [0.0] * n
    glide = spec.glide
    denom = (n - 1) if n > 1 else 1
    for i in range(n):
        if glide is None:
            f1, f2, f3 = spec.f1, spec.f2, spec.f3
        else:
            t = i / denom
            f1 = spec.f1 + (glide[0] - spec.f1) * t
            f2 = spec.f2 + (glide[1] - spec.f2) * t
            f3 = spec.f3 + (glide[2] - spec.f3) * t
        if lc and i < lc:
            g = i / lc
            f1 = F1_ONSET_HZ + (f1 - F1_ONSET_HZ) * g
            f2 = prev_locus + (f2 - prev_locus) * g
        elif lv and i >= n - lv:
            g = (i - (n - lv) + 1) / lv
            f1 += (F1_ONSET_HZ - f1) * g
            f2 += (next_locus - f2) * g
        f0 = _f0_at(gi + i, total) * jitter
        out[i] = bank.process(train.next(f0), (f1, f2, f3))
    return out


def _voiced_segment(formants, n, train, gi, total, jitter, gain, am):
    """Nasal murmur / trill body: fixed formants, optional AM envelope."""
    bank = _FormantBank()
    freqs = tuple(formants)
    out = [0.0] * n
    if am is not None:
        am_hz, depth = am
        for i in range(n):
            f0 = _f0_at(gi + i, total) * jitter
            y = bank.process(train.next(f0), freqs)
            envelope = 1.0 - depth * (0.5 - 0.5 * math.cos(2.0 * math.pi * am_hz * i / SAMPLE_RATE))
            out[i] = gain * y * envelope
    else:
        for i in range(n):
            f0 = _f0_at(gi + i, total) * jitter
            out[i] = gain * bank.process(train.next(f0), freqs)
    return out


def _approximant_segment(spec, n, train, gi, total, jitter):
    """Laterals and approximants (/y/ has a gliding F2)."""
    bank = _FormantBank()
    f1, f2, f3 = spec.formants
    glide_f2 = spec.glide_f2
    denom = (n - 1) if n > 1 else 1
    out = [0.0] * n
    for i in range(n):
        if glide_f2 is not None:
            t = i / denom
            f2 = glide_f2[0] + (glide_f2[1] - glide_f2[0]) * t
        f0 = _f0_at(gi + i, total) * jitter
        out[i] = bank.process(train.next(f0), (f1, f2, f3))
    return out


def _fricative_segment(center_hz, n, lcg, gain, bw):
    """Band-passed LCG noise (sibilants and the affricate frication)."""
    bandpass = _Bandpass(center_hz, bw)
    return [gain * bandpass.process(lcg.next_bipolar()) for _ in range(n)]


def _prevoice_segment(count, freqs, train, gi, total, jitter):
    """Optional 25 ms voicing bar for voiced stops (chosen realization:
    voiced source through the following vowel's formants)."""
    bank = _FormantBank()
    out = [0.0] * count
    for i in range(count):
        f0 = _f0_at(gi + i, total) * jitter
        out[i] = PREVOICE_GAIN * bank.process(train.next(f0), freqs)
    return out


def _aspiration_segment(count, freqs, lcg):
    """60 ms aspiration: noise through the following vowel's F2/F3."""
    r2 = _Resonator(freqs[1], FORMANT_BW[1], FORMANT_GAIN[1])
    r3 = _Resonator(freqs[2], FORMANT_BW[2], FORMANT_GAIN[2])
    out = [0.0] * count
    for i in range(count):
        noise = lcg.next_bipolar()
        out[i] = ASPIRATION_GAIN * (r2.process(noise) + r3.process(noise))
    return out


def _stop_segment(spec, n, phones, idx, lcg, train, gi, total, jitter):
    """Stop: [pre-voicing] + closure + burst [+ aspiration]."""
    freqs = _following_vowel_formants(phones, idx)
    part_ms: list[float] = []
    if spec.voiced:
        part_ms.append(PREVOICE_MS)
    part_ms.extend((CLOSURE_MS, BURST_MS))
    if spec.aspirated:
        part_ms.append(ASPIRATION_MS)
    counts = _alloc(n, part_ms)
    seg: list[float] = []
    pos = 0
    if spec.voiced:
        count = counts[0]
        seg.extend(_prevoice_segment(count, freqs, train, gi + pos, total, jitter))
        pos += count
        counts = counts[1:]
    closure = counts[0]
    seg.extend([0.0] * closure)
    pos += closure
    burst = counts[1]
    bandpass = _Bandpass(spec.burst_hz, BURST_BW_HZ)
    for _ in range(burst):
        seg.append(BURST_GAIN * bandpass.process(lcg.next_bipolar()))
    pos += burst
    if spec.aspirated and counts[2] > 0:
        seg.extend(_aspiration_segment(counts[2], freqs, lcg))
    return seg


def _affricate_segment(spec, n, phones, idx, lcg, train, gi, total, jitter):
    """Affricate: burst + 50 ms frication [+ aspiration]."""
    freqs = _following_vowel_formants(phones, idx)
    part_ms: list[float] = [BURST_MS, AFFRICATE_FRIC_MS]
    if spec.aspirated:
        part_ms.append(ASPIRATION_MS)
    counts = _alloc(n, part_ms)
    seg: list[float] = []
    burst = _Bandpass(spec.burst_hz, BURST_BW_HZ)
    for _ in range(counts[0]):
        seg.append(BURST_GAIN * burst.process(lcg.next_bipolar()))
    seg.extend(_fricative_segment(spec.burst_hz, counts[1], lcg, SIBILANT_GAIN, SIBILANT_BW_HZ))
    if spec.aspirated and counts[2] > 0:
        seg.extend(_aspiration_segment(counts[2], freqs, lcg))
    return seg


def _phone_segment(phone, n, phones, idx, lcg, train, gi, total, jitter):
    """Dispatch one phone record to its segment synthesizer."""
    ptype = phone["type"]
    if ptype == "pause":
        return [0.0] * n
    pid = phone["id"]
    if ptype == "vowel":
        return _vowel_segment(VOWELS[pid], n, phones, idx, train, gi, total, jitter)
    spec = CONSONANTS.get(pid)
    if spec is None:
        raise ValueError(f"unknown consonant phone id {pid!r}")
    manner = spec.manner
    if manner == "stop":
        return _stop_segment(spec, n, phones, idx, lcg, train, gi, total, jitter)
    if manner == "affricate":
        return _affricate_segment(spec, n, phones, idx, lcg, train, gi, total, jitter)
    if manner == "nasal":
        return _voiced_segment(spec.formants, n, train, gi, total, jitter, NASAL_GAIN, None)
    if manner == "trill":
        return _voiced_segment(
            spec.formants, n, train, gi, total, jitter, 1.0, (spec.am_hz, spec.am_depth)
        )
    if manner in ("lateral", "approximant"):
        return _approximant_segment(spec, n, train, gi, total, jitter)
    if manner == "sibilant":
        return _fricative_segment(spec.burst_hz, n, lcg, SIBILANT_GAIN, SIBILANT_BW_HZ)
    if manner == "fricative":  # /h/: broadband noise
        return [BREATH_GAIN * lcg.next_bipolar() for _ in range(n)]
    raise ValueError(f"unhandled consonant manner {manner!r}")


def _apply_fade(segment: list[float]) -> None:
    """12 ms linear fade in/out, clamped to half the segment length."""
    n = len(segment)
    fade = min(_FADE_SAMPLES, n // 2)
    if fade <= 0:
        return
    for i in range(n):
        if i < fade:
            segment[i] *= i / fade
        elif i >= n - fade:
            segment[i] *= (n - i) / fade


def _postprocess(samples: list[float]) -> list[float]:
    """DC removal and peak normalization to 0.85 of full scale."""
    if not samples:
        return samples
    mean = math.fsum(samples) / len(samples)
    if mean != 0.0:
        samples = [s - mean for s in samples]
    peak = 0.0
    for s in samples:
        magnitude = abs(s)
        if magnitude > peak:
            peak = magnitude
    if peak > 1e-9:
        scale = PEAK_TARGET / peak
        samples = [s * scale for s in samples]
    return samples


# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------


def synthesize(phones: Sequence[PhoneRecord], rate: float = 1.0) -> list[float]:
    """Synthesize ``phones`` into mono float samples at 22050 Hz.

    ``rate`` is a duration multiplier clamped to ``[0.5, 1.5]`` (it
    scales every duration, pauses included).  The result is
    peak-normalized to 0.85 and therefore always within ``[-1, 1]``.
    Fully deterministic: the LCG (seed 42) is re-seeded at every call and
    exactly one f0-jitter value is drawn per phone record.
    """
    rate = _clamp_rate(rate)
    counts = [_phone_samples(phone, rate) for phone in phones]
    total = sum(counts)
    if total == 0:
        return []
    lcg = LCG()  # re-seeded for determinism
    train = _ImpulseTrain()
    out: list[float] = []
    gi = 0
    for idx, phone in enumerate(phones):
        n = counts[idx]
        if n:
            jitter = lcg.next_jitter()  # one draw per phone record
            segment = _phone_segment(phone, n, phones, idx, lcg, train, gi, total, jitter)
            if phone["type"] != "pause":
                _apply_fade(segment)
            out.extend(segment)
        gi += n
    return _postprocess(out)
