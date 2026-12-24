/**
 * TELUGUVOICE — client-side formant synthesizer.
 *
 * Pure, dependency-free ES module: runs identically in Node.js and the browser.
 * Produces 22050 Hz / mono / 16-bit PCM WAV-ready sample buffers.
 *
 * All randomness comes from a seeded LCG (seed 42, reset on every
 * synthesize() call) so output is fully deterministic — no platform
 * nondeterministic entropy sources are used anywhere in this file.
 *
 * Exports:
 *   synthesize(phones, rate = 1.0) -> Float64Array   (int16-scale floats)
 *   encodeWav(samples)             -> ArrayBuffer   (44-byte RIFF header + PCM LE)
 *   SAMPLE_RATE                    -> 22050
 */

export const SAMPLE_RATE = 22050;

/* ------------------------------------------------------------------ */
/* Phone definitions                                                   */
/* ------------------------------------------------------------------ */

/** Vowels: [F1, F2, F3] in Hz, base duration in ms. Diphthongs glide. */
const VOWELS = {
  a:  { f: [700, 1200, 2600], ms: 140 },
  aa: { f: [650, 1150, 2550], ms: 240 },
  i:  { f: [350, 2100, 2900], ms: 130 },
  ii: { f: [320, 2150, 2950], ms: 240 },
  u:  { f: [380, 850, 2400], ms: 130 },
  uu: { f: [340, 800, 2350], ms: 240 },
  ru: { f: [350, 1100, 1900], ms: 200 },
  e:  { f: [480, 1900, 2700], ms: 140 },
  ee: { f: [450, 1900, 2700], ms: 240 },
  o:  { f: [480, 900, 2500], ms: 150 },
  oo: { f: [450, 850, 2450], ms: 250 },
  ai: { from: [700, 1200, 2600], to: [350, 2100, 2900], ms: 260 }, // a -> i
  au: { from: [700, 1200, 2600], to: [380, 850, 2400], ms: 270 },  // a -> u
};

/** Consonants: category, place, voicing, burst frequency, durations. */
const CONS = {
  k:   { cat: 'stop',     place: 'velar',     voiced: false, burst: 2000, ms: 70,  asp: false },
  kh:  { cat: 'stop',     place: 'velar',     voiced: false, burst: 2000, ms: 130, asp: true },
  g:   { cat: 'stop',     place: 'velar',     voiced: true,  burst: 1900, ms: 70,  asp: false },
  gh:  { cat: 'stop',     place: 'velar',     voiced: true,  burst: 1900, ms: 130, asp: true },
  ng:  { cat: 'nasal',    place: 'velar',     voiced: true,  f: [300, 1100, 2300], ms: 90 },
  ch:  { cat: 'affricate', place: 'palatal',  voiced: false, burst: 3500, ms: 90,  asp: false },
  chh: { cat: 'affricate', place: 'palatal',  voiced: false, burst: 3500, ms: 150, asp: true },
  j:   { cat: 'affricate', place: 'palatal',  voiced: true,  burst: 3200, ms: 90,  asp: false },
  jh:  { cat: 'affricate', place: 'palatal',  voiced: true,  burst: 3200, ms: 150, asp: true },
  ny:  { cat: 'nasal',    place: 'palatal',   voiced: true,  f: [280, 2200, 2900], ms: 90 },
  T:   { cat: 'stop',     place: 'retroflex', voiced: false, burst: 1600, ms: 80,  asp: false },
  Th:  { cat: 'stop',     place: 'retroflex', voiced: false, burst: 1600, ms: 140, asp: true },
  D:   { cat: 'stop',     place: 'retroflex', voiced: true,  burst: 1500, ms: 80,  asp: false },
  Dh:  { cat: 'stop',     place: 'retroflex', voiced: true,  burst: 1500, ms: 140, asp: true },
  N:   { cat: 'nasal',    place: 'retroflex', voiced: true,  f: [280, 1000, 2200], ms: 95 },
  t:   { cat: 'stop',     place: 'dental',    voiced: false, burst: 4000, ms: 70,  asp: false },
  th:  { cat: 'stop',     place: 'dental',    voiced: false, burst: 4000, ms: 130, asp: true },
  d:   { cat: 'stop',     place: 'dental',    voiced: true,  burst: 3800, ms: 70,  asp: false },
  dh:  { cat: 'stop',     place: 'dental',    voiced: true,  burst: 3800, ms: 130, asp: true },
  n:   { cat: 'nasal',    place: 'dental',    voiced: true,  f: [300, 1300, 2500], ms: 90 },
  p:   { cat: 'stop',     place: 'labial',    voiced: false, burst: 800, ms: 70,  asp: false },
  ph:  { cat: 'stop',     place: 'labial',    voiced: false, burst: 800, ms: 130, asp: true },
  b:   { cat: 'stop',     place: 'labial',    voiced: true,  burst: 750, ms: 70,  asp: false },
  bh:  { cat: 'stop',     place: 'labial',    voiced: true,  burst: 750, ms: 130, asp: true },
  m:   { cat: 'nasal',    place: 'labial',    voiced: true,  f: [280, 900, 2200], ms: 95 },
  y:   { cat: 'approx',   place: 'palatal',   voiced: true,  ms: 70,  glide: [[300, 320], [280, 2200], [2400, 2600]] },
  r:   { cat: 'trill',    place: 'alveolar',  voiced: true,  ms: 80,  f: [400, 1350, 2400], am: 22 },
  rr:  { cat: 'trill',    place: 'retroflex', voiced: true,  ms: 110, f: [400, 1100, 2100], am: 18 },
  l:   { cat: 'lateral',  place: 'dental',    voiced: true,  ms: 90,  f: [350, 1100, 2400] },
  L:   { cat: 'lateral',  place: 'retroflex', voiced: true,  ms: 110, f: [350, 1000, 2200] },
  v:   { cat: 'approx',   place: 'labial',    voiced: true,  ms: 70,  f: [350, 850, 2400] },
  sh1: { cat: 'sibilant', place: 'palatal',   voiced: false, burst: 4200, ms: 110 },
  sh2: { cat: 'sibilant', place: 'retroflex', voiced: false, burst: 3000, ms: 120 },
  s:   { cat: 'sibilant', place: 'dental',    voiced: false, burst: 5000, ms: 110 },
  h:   { cat: 'fricative', place: 'glottal',  voiced: false, ms: 90 },
};

/** F2 loci by consonant place (glottal has none). */
const LOCUS = {
  labial: 900,
  dental: 1700,
  retroflex: 1300,
  palatal: 2000,
  velar: 2300,
  alveolar: 1700, // trill/tap place (unspecified in spec; grouped with dental locus)
  glottal: null, // no F2 locus for h
};

/* ------------------------------------------------------------------ */
/* Deterministic LCG (seed 42)                                         */
/* ------------------------------------------------------------------ */

let rngState = 42 >>> 0;

/** x = (1664525 * x + 1013904223) mod 2^32, 32-bit exact. */
function rngNext() {
  rngState = (Math.imul(1664525, rngState) + 1013904223) >>> 0;
  return rngState;
}

/** Uniform white noise sample in [-1, 1). */
function rngNoise() {
  return 2 * (rngNext() / 4294967296) - 1;
}

/* ------------------------------------------------------------------ */
/* Resonator (formant) helpers                                          */
/* ------------------------------------------------------------------ */

/** Bandwidths and output gains for the three parallel formant resonators. */
const BW = [80, 90, 120];
const FGAIN = [1.0, 0.63, 0.40];
const RVAL = [0, 1, 2].map((k) => Math.exp(-Math.PI * BW[k] / SAMPLE_RATE));
const RRVAL = [RVAL[0] * RVAL[0], RVAL[1] * RVAL[1], RVAL[2] * RVAL[2]];

function newBank() {
  return [
    { y1: 0, y2: 0, cf: NaN, a: 0 },
    { y1: 0, y2: 0, cf: NaN, a: 0 },
    { y1: 0, y2: 0, cf: NaN, a: 0 },
  ];
}

/** One resonator step: y[n] = x[n] + 2 r cos(theta) y[n-1] - r^2 y[n-2]. */
function formantTick(bank, k, x, f) {
  const st = bank[k];
  if (f !== st.cf) {
    st.cf = f;
    st.a = 2 * RVAL[k] * Math.cos((2 * Math.PI * f) / SAMPLE_RATE);
  }
  const v = x + st.a * st.y1 - RRVAL[k] * st.y2;
  st.y2 = st.y1;
  st.y1 = v;
  return v;
}

/** Sum of the three parallel resonators (gains 1.0 / 0.63 / 0.40) times `gain`. */
function bankOut(bank, x, f1, f2, f3, gain) {
  const y =
    FGAIN[0] * formantTick(bank, 0, x, f1) +
    FGAIN[1] * formantTick(bank, 1, x, f2) +
    FGAIN[2] * formantTick(bank, 2, x, f3);
  return y * gain;
}

/** Coefficients for a single standalone resonator (noise shaping). */
function resonCoeffs(f, bw) {
  const theta = (2 * Math.PI * f) / SAMPLE_RATE;
  const r = Math.exp((-Math.PI * bw) / SAMPLE_RATE);
  return { a: 2 * r * Math.cos(theta), rr: r * r };
}

function resonTick(st, co, x) {
  const v = x + co.a * st.y1 - co.rr * st.y2;
  st.y2 = st.y1;
  st.y1 = v;
  return v;
}

/* ------------------------------------------------------------------ */
/* Utterance-level state                                                */
/* ------------------------------------------------------------------ */

let uttTotal = 0; // total samples in the current utterance
let vphase = 0;   // continuous voiced-source phase accumulator

/** ms -> sample count (scaled by rate multiplier via rm). */
function msN(ms, rm) {
  return Math.round((ms * rm * SAMPLE_RATE) / 1000);
}

/** Per-phone 12 ms linear fade in/out (scaled by rate). */
function fadeGain(n, D, f) {
  if (f <= 0) return 1;
  let g = 1;
  if (n < f) g *= n / f;
  const tail = D - 1 - n;
  if (tail < f) g *= tail / f;
  return g;
}

function fadeCount(D, rm) {
  return Math.min(msN(12, rm), Math.floor((D - 1) / 2));
}

/**
 * Voiced excitation: unit impulse train.
 * f0 glides linearly 135 Hz -> 95 Hz across the whole utterance,
 * multiplied by the per-phone deterministic jitter (±3%).
 */
function voicedSample(globalN, f0mul) {
  const f0 = (135 + (95 - 135) * (uttTotal > 0 ? globalN / uttTotal : 0)) * f0mul;
  vphase += f0 / SAMPLE_RATE;
  if (vphase >= 1) {
    vphase -= 1;
    return 1.0;
  }
  return 0.0;
}

/* ------------------------------------------------------------------ */
/* Phone renderers                                                      */
/* ------------------------------------------------------------------ */

function renderVowel(out, start, end, phones, i, f0mul, rm) {
  const p = phones[i];
  const spec = VOWELS[p.id] || VOWELS.a;
  const D = end - start;
  const bank = newBank();

  const prevC = i > 0 && phones[i - 1].type === 'consonant' ? CONS[phones[i - 1].id] : null;
  const nextC = i + 1 < phones.length && phones[i + 1].type === 'consonant' ? CONS[phones[i + 1].id] : null;
  const onsetLocus = prevC ? LOCUS[prevC.place] : null; // glottal -> null
  const offsetLocus = nextC ? LOCUS[nextC.place] : null;

  const T50 = 0.05 * rm * SAMPLE_RATE; // CV transition window
  const T40 = 0.04 * rm * SAMPLE_RATE; // VC transition window
  const fadeN = fadeCount(D, rm);

  for (let n = 0; n < D; n++) {
    let f1, f2, f3;
    if (spec.from) {
      // diphthong: linear glide between the endpoint formants
      const t = D > 1 ? n / (D - 1) : 0;
      f1 = spec.from[0] + (spec.to[0] - spec.from[0]) * t;
      f2 = spec.from[1] + (spec.to[1] - spec.from[1]) * t;
      f3 = spec.from[2] + (spec.to[2] - spec.from[2]) * t;
    } else {
      f1 = spec.f[0];
      f2 = spec.f[1];
      f3 = spec.f[2];
    }
    // CV: first 50 ms ramps F2 from the consonant-place locus to target; F1 from 250.
    if (prevC && n < T50) {
      const a = n / T50;
      f1 = 250 + (f1 - 250) * a;
      if (onsetLocus !== null) f2 = onsetLocus + (f2 - onsetLocus) * a;
    }
    // VC: last 40 ms ramps F2 toward the next consonant's locus.
    if (nextC && offsetLocus !== null && n >= D - T40) {
      const b = (n - (D - T40)) / T40;
      f2 = f2 + (offsetLocus - f2) * b;
    }
    const x = voicedSample(start + n, f0mul);
    out[start + n] = bankOut(bank, x, f1, f2, f3, 1.0) * fadeGain(n, D, fadeN);
  }
}

/** Voiced phone with fixed formants (nasal murmur / laterals). */
function renderSteady(out, start, end, f, f0mul, rm, gain) {
  const D = end - start;
  const bank = newBank();
  const fadeN = fadeCount(D, rm);
  for (let n = 0; n < D; n++) {
    const x = voicedSample(start + n, f0mul);
    out[start + n] = bankOut(bank, x, f[0], f[1], f[2], gain) * fadeGain(n, D, fadeN);
  }
}

/** Approximants (y with gliding formants, v with fixed formants). */
function renderApprox(out, start, end, c, f0mul, rm) {
  const D = end - start;
  const bank = newBank();
  const fadeN = fadeCount(D, rm);
  for (let n = 0; n < D; n++) {
    let f1, f2, f3;
    if (c.glide) {
      const t = D > 1 ? n / (D - 1) : 0;
      f1 = c.glide[0][0] + (c.glide[0][1] - c.glide[0][0]) * t;
      f2 = c.glide[1][0] + (c.glide[1][1] - c.glide[1][0]) * t;
      f3 = c.glide[2][0] + (c.glide[2][1] - c.glide[2][0]) * t;
    } else {
      f1 = c.f[0];
      f2 = c.f[1];
      f3 = c.f[2];
    }
    const x = voicedSample(start + n, f0mul);
    out[start + n] = bankOut(bank, x, f1, f2, f3, 1.0) * fadeGain(n, D, fadeN);
  }
}

/** Trills: voiced + amplitude modulation (r 22 Hz, rr 18 Hz, depth 0.7). */
function renderTrill(out, start, end, c, f0mul, rm) {
  const D = end - start;
  const bank = newBank();
  const fadeN = fadeCount(D, rm);
  const w = (2 * Math.PI * c.am) / SAMPLE_RATE;
  for (let n = 0; n < D; n++) {
    const x = voicedSample(start + n, f0mul);
    const am = 1 - 0.7 * 0.5 * (1 - Math.cos(w * n));
    out[start + n] = bankOut(bank, x, c.f[0], c.f[1], c.f[2], 1.0) * am * fadeGain(n, D, fadeN);
  }
}

/** Sibilants: bandpass fricative noise (burst_hz, BW 1200), gain 0.5. */
function renderSibilant(out, start, end, c, rm) {
  const D = end - start;
  const st = { y1: 0, y2: 0 };
  const co = resonCoeffs(c.burst, 1200);
  const fadeN = fadeCount(D, rm);
  for (let n = 0; n < D; n++) {
    out[start + n] = resonTick(st, co, rngNoise()) * 0.5 * fadeGain(n, D, fadeN);
  }
}

/** h: broadband aspiration noise, gain 0.25. */
function renderH(out, start, end, rm) {
  const D = end - start;
  const fadeN = fadeCount(D, rm);
  for (let n = 0; n < D; n++) {
    out[start + n] = rngNoise() * 0.25 * fadeGain(n, D, fadeN);
  }
}

/** Aspiration noise is shaped through F2/F3 (of the next vowel, or place locus). */
function aspF23(phones, i, c) {
  const next = phones[i + 1];
  if (next && next.type === 'vowel' && VOWELS[next.id]) {
    const v = VOWELS[next.id];
    const f = v.f || v.from;
    return [f[1], f[2]];
  }
  return [LOCUS[c.place] || 1200, 2400];
}

function renderPreVoicing(out, start, pvStart, pvEnd, D, f0mul, fadeN) {
  const bank = newBank();
  for (let n = pvStart; n < pvEnd; n++) {
    const x = voicedSample(start + n, f0mul);
    out[start + n] = bankOut(bank, x, 250, 900, 2200, 0.3) * fadeGain(n, D, fadeN);
  }
}

function renderAspiration(out, start, aspStart, aspEnd, D, f23, fadeN) {
  const s2 = { y1: 0, y2: 0 };
  const s3 = { y1: 0, y2: 0 };
  const co2 = resonCoeffs(f23[0], 90);
  const co3 = resonCoeffs(f23[1], 120);
  for (let n = aspStart; n < aspEnd; n++) {
    const noise = rngNoise();
    const v = (resonTick(s2, co2, noise) * FGAIN[1] + resonTick(s3, co3, noise) * FGAIN[2]) * 0.35;
    out[start + n] = v * fadeGain(n, D, fadeN);
  }
}

/**
 * Stops: closure (silence, optional 25 ms pre-voicing for voiced stops,
 * optional 60 ms aspiration for aspirated stops) + 10 ms silence +
 * 12 ms burst of bandpass noise (burst_hz, BW 1000), gain 0.7.
 */
function renderStop(out, start, end, phones, i, c, f0mul, rm) {
  const D = end - start;
  const fadeN = fadeCount(D, rm);
  const burstN = Math.min(msN(12, rm), D);
  const silN = Math.min(msN(10, rm), D - burstN);
  const aspN = c.asp ? Math.min(msN(60, rm), D - burstN - silN) : 0;
  const pvN = c.voiced ? Math.min(msN(25, rm), D - burstN - silN - aspN) : 0;

  const burstStart = D - burstN;
  const silStart = burstStart - silN;
  const aspStart = silStart - aspN;
  const pvStart = aspStart - pvN;

  if (pvN > 0) renderPreVoicing(out, start, pvStart, aspStart, D, f0mul, fadeN);
  if (aspN > 0) renderAspiration(out, start, aspStart, silStart, D, aspF23(phones, i, c), fadeN);
  if (burstN > 0) {
    const st = { y1: 0, y2: 0 };
    const co = resonCoeffs(c.burst, 1000);
    for (let n = burstStart; n < D; n++) {
      out[start + n] = resonTick(st, co, rngNoise()) * 0.7 * fadeGain(n, D, fadeN);
    }
  }
}

/**
 * Affricates: closure + burst (12 ms, BW 1000) + 50 ms fricative noise
 * (BW 1200); aspirated adds 60 ms aspiration, voiced adds pre-voicing.
 */
function renderAffricate(out, start, end, phones, i, c, f0mul, rm) {
  const D = end - start;
  const fadeN = fadeCount(D, rm);
  const fricN = Math.min(msN(50, rm), D);
  const burstN = Math.min(msN(12, rm), D - fricN);
  const aspN = c.asp ? Math.min(msN(60, rm), D - fricN - burstN) : 0;
  const pvN = c.voiced ? Math.min(msN(25, rm), D - fricN - burstN - aspN) : 0;

  const fricStart = D - fricN;
  const burstStart = fricStart - burstN;
  const aspStart = burstStart - aspN;
  const pvStart = aspStart - pvN;

  if (pvN > 0) renderPreVoicing(out, start, pvStart, aspStart, D, f0mul, fadeN);
  if (aspN > 0) renderAspiration(out, start, aspStart, burstStart, D, aspF23(phones, i, c), fadeN);
  if (burstN > 0) {
    const st = { y1: 0, y2: 0 };
    const co = resonCoeffs(c.burst, 1000);
    for (let n = burstStart; n < fricStart; n++) {
      out[start + n] = resonTick(st, co, rngNoise()) * 0.7 * fadeGain(n, D, fadeN);
    }
  }
  if (fricN > 0) {
    const st = { y1: 0, y2: 0 };
    const co = resonCoeffs(c.burst, 1200);
    for (let n = fricStart; n < D; n++) {
      out[start + n] = resonTick(st, co, rngNoise()) * 0.5 * fadeGain(n, D, fadeN);
    }
  }
}

/* ------------------------------------------------------------------ */
/* Phone dispatch                                                      */
/* ------------------------------------------------------------------ */

function renderPhone(out, start, end, phones, i, rate) {
  if (end <= start) return;
  const p = phones[i];
  let type = p.type;
  if (!type) type = p.id === 'pau' ? 'pause' : VOWELS[p.id] ? 'vowel' : 'consonant';

  // Deterministic ±3% per-phone f0 jitter: one LCG draw per phone, in order.
  const jitter = (rngNext() / 4294967296) * 0.06 - 0.03;
  const f0mul = 1 + jitter;
  const rm = 1 / rate;

  if (type === 'pause') return; // silence
  if (type === 'vowel') {
    renderVowel(out, start, end, phones, i, f0mul, rm);
    return;
  }
  const c = CONS[p.id];
  if (!c) return; // unknown id -> silence
  switch (c.cat) {
    case 'nasal': renderSteady(out, start, end, c.f, f0mul, rm, 0.55); break;
    case 'lateral': renderSteady(out, start, end, c.f, f0mul, rm, 1.0); break;
    case 'approx': renderApprox(out, start, end, c, f0mul, rm); break;
    case 'trill': renderTrill(out, start, end, c, f0mul, rm); break;
    case 'sibilant': renderSibilant(out, start, end, c, rm); break;
    case 'fricative': renderH(out, start, end, rm); break;
    case 'stop': renderStop(out, start, end, phones, i, c, f0mul, rm); break;
    case 'affricate': renderAffricate(out, start, end, phones, i, c, f0mul, rm); break;
    default: break;
  }
}

/* ------------------------------------------------------------------ */
/* Public API                                                          */
/* ------------------------------------------------------------------ */

/**
 * Synthesize a phone sequence into audio samples.
 *
 * The returned Float64Array is in int16 scale (peak normalized to
 * 0.85 * 32767 after DC removal). Total duration is exactly
 * ceil(sum(phone.ms) / rate * SAMPLE_RATE / 1000) samples.
 *
 * @param {Array<{id: string, type?: string, ms: number}>} phones
 * @param {number} rate rate multiplier, clamped to [0.5, 1.5]
 * @returns {Float64Array}
 */
export function synthesize(phones, rate = 1.0) {
  if (!Number.isFinite(rate)) rate = 1.0;
  if (rate < 0.5) rate = 0.5;
  if (rate > 1.5) rate = 1.5;

  // Reset all deterministic state at the start of every synthesis run.
  rngState = 42 >>> 0;
  vphase = 0;
  uttTotal = 0;

  const list = Array.isArray(phones) ? phones : [];
  let totalMs = 0;
  for (let i = 0; i < list.length; i++) {
    const m = Number(list[i] && list[i].ms);
    totalMs += Number.isFinite(m) ? m : 0;
  }
  uttTotal = Math.ceil((totalMs / rate) * SAMPLE_RATE / 1000);
  const out = new Float64Array(uttTotal);
  if (uttTotal === 0 || list.length === 0) return out;

  let start = 0;
  let cum = 0;
  for (let i = 0; i < list.length; i++) {
    const m = Number(list[i] && list[i].ms);
    cum += (Number.isFinite(m) ? m : 0) / rate;
    let end;
    if (i === list.length - 1) {
      end = uttTotal;
    } else {
      end = Math.round((cum * SAMPLE_RATE) / 1000);
      if (end > uttTotal) end = uttTotal;
    }
    if (end < start) end = start;
    renderPhone(out, start, end, list, i, rate);
    start = end;
  }

  // Post-processing: DC removal, then peak normalization to 0.85 of int16.
  let mean = 0;
  for (let k = 0; k < uttTotal; k++) mean += out[k];
  mean /= uttTotal;
  let peak = 0;
  for (let k = 0; k < uttTotal; k++) {
    out[k] -= mean;
    const a = out[k] < 0 ? -out[k] : out[k];
    if (a > peak) peak = a;
  }
  if (peak > 1e-9) {
    const g = (0.85 * 32767) / peak;
    for (let k = 0; k < uttTotal; k++) out[k] *= g;
  }
  return out;
}

/**
 * Encode samples (int16-scale Float64Array / Int16Array / array) as a WAV
 * ArrayBuffer: canonical 44-byte RIFF header, PCM 16-bit LE, mono, 22050 Hz.
 *
 * @param {Float64Array|Int16Array|number[]} samples
 * @returns {ArrayBuffer}
 */
export function encodeWav(samples) {
  const n = samples ? samples.length : 0;
  const buf = new ArrayBuffer(44 + n * 2);
  const dv = new DataView(buf);
  const writeAscii = (offset, s) => {
    for (let k = 0; k < s.length; k++) dv.setUint8(offset + k, s.charCodeAt(k));
  };

  writeAscii(0, 'RIFF');
  dv.setUint32(4, 36 + n * 2, true); // RIFF chunk size
  writeAscii(8, 'WAVE');
  writeAscii(12, 'fmt ');
  dv.setUint32(16, 16, true);        // fmt chunk size
  dv.setUint16(20, 1, true);         // audio format: PCM
  dv.setUint16(22, 1, true);         // channels: mono
  dv.setUint32(24, SAMPLE_RATE, true);
  dv.setUint32(28, SAMPLE_RATE * 2, true); // byte rate: 44100
  dv.setUint16(32, 2, true);         // block align
  dv.setUint16(34, 16, true);        // bits per sample
  writeAscii(36, 'data');
  dv.setUint32(40, n * 2, true);     // data chunk size

  let o = 44;
  for (let k = 0; k < n; k++) {
    let v = samples[k];
    if (!Number.isFinite(v)) v = 0;
    v = Math.round(v);
    if (v > 32767) v = 32767;
    else if (v < -32768) v = -32768;
    dv.setInt16(o, v, true);
    o += 2;
  }
  return buf;
}
