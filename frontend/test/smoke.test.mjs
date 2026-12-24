/**
 * TELUGUVOICE frontend smoke tests.
 *
 * Run:  cd <repo root> && node --test frontend/test/
 */

import test from 'node:test';
import assert from 'node:assert/strict';
import { readFileSync } from 'node:fs';

import { toPhones, romanSyllables } from '../js/g2p.js';
import { synthesize, encodeWav, SAMPLE_RATE } from '../js/synth.js';

const ids = (text) => toPhones(text).phones.map((p) => p.id);

/* ------------------------------------------------------------------ */
/* Reference G2P cases (must match the sibling Python engine exactly)   */
/* ------------------------------------------------------------------ */

test('reference G2P case 1: "అ" -> [a]', () => {
  assert.deepEqual(ids('అ'), ['a']);
});

test('reference G2P case 2: "క" -> [k, a]', () => {
  assert.deepEqual(ids('క'), ['k', 'a']);
});

test('reference G2P case 3: "కా" -> [k, aa]', () => {
  assert.deepEqual(ids('కా'), ['k', 'aa']);
});

test('reference G2P case 4: "కి" -> [k, i]', () => {
  assert.deepEqual(ids('కి'), ['k', 'i']);
});

test('reference G2P case 5: "క్క" -> [k, k, a]', () => {
  assert.deepEqual(ids('క్క'), ['k', 'k', 'a']);
});

test('reference G2P case 6: "నా" -> [n, aa]', () => {
  assert.deepEqual(ids('నా'), ['n', 'aa']);
});

test('reference G2P case 7: "హలో" -> [h, a, l, oo]', () => {
  assert.deepEqual(ids('హలో'), ['h', 'a', 'l', 'oo']);
});

test('reference G2P case 8: "తెలుగు" -> [t, e, l, u, g, u]', () => {
  assert.deepEqual(ids('తెలుగు'), ['t', 'e', 'l', 'u', 'g', 'u']);
});

test('reference G2P case 9: "నమస్కారం" -> [n,a,m,a,s,k,aa,r,a,m]', () => {
  assert.deepEqual(ids('నమస్కారం'), ['n', 'a', 'm', 'a', 's', 'k', 'aa', 'r', 'a', 'm']);
});

test('reference G2P case 10: "ధన్యవాదాలు"', () => {
  assert.deepEqual(ids('ధన్యవాదాలు'), ['dh', 'a', 'n', 'y', 'a', 'v', 'aa', 'd', 'aa', 'l', 'u']);
});

test('reference G2P case 11: "మీరు ఎలా ఉన్నారు?"', () => {
  assert.deepEqual(ids('మీరు ఎలా ఉన్నారు?'), [
    'm', 'ii', 'r', 'u', 'pau',
    'e', 'l', 'aa',
    'pau',
    'u', 'n', 'n', 'aa', 'r', 'u', 'pau',
  ]);
});

test('reference G2P case 12: "1" -> [o, k, a, t, i]', () => {
  assert.deepEqual(ids('1'), ['o', 'k', 'a', 't', 'i']);
});

test('reference G2P case 13: "తెలుగు123"', () => {
  assert.deepEqual(ids('తెలుగు123'), [
    't', 'e', 'l', 'u', 'g', 'u', 'pau',
    'o', 'k', 'a', 't', 'i',
    'r', 'e', 'n', 'D', 'u',
    'm', 'uu', 'D', 'u',
  ]);
});

test('reference G2P case 14: "క్ష" -> [k, sh2, a]', () => {
  assert.deepEqual(ids('క్ష'), ['k', 'sh2', 'a']);
});

test('reference G2P case 15: "" -> [] and "???" -> [pau, pau, pau]', () => {
  const empty = toPhones('');
  assert.deepEqual(empty.phones.map((p) => p.id), []);
  assert.deepEqual(empty.warnings, []);
  assert.deepEqual(ids('???'), ['pau', 'pau', 'pau']);
});

/* ------------------------------------------------------------------ */
/* Phone object shape and syllabification                              */
/* ------------------------------------------------------------------ */

test('phone objects have {id, type, ms, syllable} shape', () => {
  const { phones } = toPhones('నమస్కారం');
  assert.ok(phones.length > 0);
  for (const p of phones) {
    assert.equal(typeof p.id, 'string');
    assert.ok(p.type === 'vowel' || p.type === 'consonant' || p.type === 'pause');
    assert.equal(typeof p.ms, 'number');
    assert.ok(p.ms > 0);
    assert.ok(p.syllable === null || Number.isInteger(p.syllable));
  }
});

test('romanSyllables("నమస్కారం") -> ["na","mas","kaa","ram"]', () => {
  assert.deepEqual(romanSyllables('నమస్కారం'), ['na', 'mas', 'kaa', 'ram']);
});

test('pause phones carry null syllable indices', () => {
  const { phones } = toPhones('మీరు ఎలా ఉన్నారు?');
  for (const p of phones) {
    if (p.type === 'pause') assert.equal(p.syllable, null);
  }
});

/* ------------------------------------------------------------------ */
/* Synthesizer                                                          */
/* ------------------------------------------------------------------ */

test('synthesize: sample count matches sum of phone durations (±2 samples)', () => {
  assert.equal(SAMPLE_RATE, 22050);
  const { phones } = toPhones('హలో');
  const totalMs = phones.reduce((s, p) => s + p.ms, 0);
  const expected = Math.ceil((totalMs * 22050) / 1000);
  const samples = synthesize(phones);
  assert.ok(
    Math.abs(samples.length - expected) <= 2,
    `expected ~${expected} samples, got ${samples.length}`
  );
});

test('synthesize: output is non-silent (RMS > 100)', () => {
  const { phones } = toPhones('హలో');
  const samples = synthesize(phones);
  let sum = 0;
  for (let i = 0; i < samples.length; i++) sum += samples[i] * samples[i];
  const rms = Math.sqrt(sum / samples.length);
  assert.ok(rms > 100, `RMS was ${rms}`);
});

test('synthesize: deterministic (two runs are bit-identical)', () => {
  const { phones } = toPhones('హలో');
  const a = synthesize(phones);
  const b = synthesize(phones);
  assert.deepEqual(a, b);
});

test('synthesize: rate multiplier scales duration, stays deterministic', () => {
  const { phones } = toPhones('హలో');
  const totalMs = phones.reduce((s, p) => s + p.ms, 0);
  for (const rate of [0.5, 1.5]) {
    const s = synthesize(phones, rate);
    const expected = Math.ceil(((totalMs / rate) * 22050) / 1000);
    assert.ok(Math.abs(s.length - expected) <= 2, `rate ${rate}: ${s.length} vs ${expected}`);
    assert.deepEqual(s, synthesize(phones, rate));
  }
});

test('synthesize: pause-only input yields silence without normalizing away', () => {
  const samples = synthesize([{ id: 'pau', type: 'pause', ms: 180 }]);
  assert.equal(samples.length, Math.ceil((180 * 22050) / 1000));
  for (let i = 0; i < samples.length; i++) assert.equal(samples[i], 0);
});

/* ------------------------------------------------------------------ */
/* WAV encoding                                                         */
/* ------------------------------------------------------------------ */

test('encodeWav: canonical 44-byte RIFF/WAVE header, PCM 16-bit mono 22050 Hz', () => {
  const { phones } = toPhones('హలో');
  const samples = synthesize(phones);
  const wav = encodeWav(samples);
  const dv = new DataView(wav);
  const ascii = (offset, len) => {
    let s = '';
    for (let k = 0; k < len; k++) s += String.fromCharCode(dv.getUint8(offset + k));
    return s;
  };

  assert.ok(wav instanceof ArrayBuffer);
  assert.equal(wav.byteLength, 44 + samples.length * 2);
  assert.equal(ascii(0, 4), 'RIFF');
  assert.equal(ascii(8, 4), 'WAVE');
  assert.equal(ascii(12, 4), 'fmt ');
  assert.equal(dv.getUint32(4, true), 36 + samples.length * 2);
  assert.equal(dv.getUint16(20, true), 1);          // audio format: PCM
  assert.equal(dv.getUint16(22, true), 1);          // channels: mono
  assert.equal(dv.getUint32(24, true), 22050);       // sample rate
  assert.equal(dv.getUint32(28, true), 44100);       // byte rate
  assert.equal(dv.getUint16(32, true), 2);           // block align
  assert.equal(dv.getUint16(34, true), 16);          // bits per sample
  assert.equal(ascii(36, 4), 'data');
  assert.equal(dv.getUint32(40, true), samples.length * 2); // data chunk size
});

/* ------------------------------------------------------------------ */
/* Determinism hygiene: no platform entropy in the audio sources        */
/* ------------------------------------------------------------------ */

test('g2p.js and synth.js sources contain no platform entropy calls', () => {
  const g2pSrc = readFileSync(new URL('../js/g2p.js', import.meta.url), 'utf8');
  const synthSrc = readFileSync(new URL('../js/synth.js', import.meta.url), 'utf8');
  assert.ok(!g2pSrc.includes('Math.random'), 'g2p.js must not call platform entropy');
  assert.ok(!synthSrc.includes('Math.random'), 'synth.js must not call platform entropy');
});
