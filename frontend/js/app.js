/**
 * TELUGUVOICE — UI wiring.
 *
 * ES module. Wires the dashboard to the G2P + synthesizer modules:
 *   - sample phrase chips fill the textarea
 *   - rate slider with live label
 *   - Synthesize button (and Ctrl/Cmd+Enter) runs G2P + synthesis
 *   - WAV bytes -> Blob -> object URL for the <audio> element and download
 *   - status line (idle / synthesizing / done + duration + warnings)
 *   - phoneme chips grouped by syllable, color-coded
 *   - waveform canvas (min/max per pixel column, gradient stroke)
 *
 * No alerts anywhere — every outcome lands in the status line.
 */

import { toPhones, romanSyllables } from './g2p.js';
import { synthesize, encodeWav, SAMPLE_RATE } from './synth.js';

const $ = (id) => document.getElementById(id);

const els = {
  text: $('text'),
  charCount: $('charCount'),
  rate: $('rate'),
  rateVal: $('rateVal'),
  synth: $('synth'),
  download: $('download'),
  status: $('status'),
  phones: $('phones'),
  sylCount: $('sylCount'),
  wave: $('wave'),
  audio: $('audio'),
};

const MAX_CHARS = 2000;
const MAX_PHONE_CHIPS = 800;
const WAVE_HEIGHT = 150;

let currentUrl = null; // object URL of the latest WAV (revoked on re-synthesis)

/* ---------------- status ---------------- */

function setStatus(kind, message) {
  els.status.className = 'status ' + kind;
  els.status.textContent = message;
}

/* ---------------- char guard ---------------- */

function updateCharCount() {
  els.charCount.textContent = `${els.text.value.length} / ${MAX_CHARS}`;
}

els.text.addEventListener('input', () => {
  if (els.text.value.length > MAX_CHARS) {
    els.text.value = els.text.value.slice(0, MAX_CHARS);
    setStatus('warn', `Input is limited to ${MAX_CHARS} characters — extra text was trimmed.`);
  }
  updateCharCount();
});

/* ---------------- sample chips ---------------- */

for (const chip of document.querySelectorAll('.chip[data-phrase]')) {
  chip.addEventListener('click', () => {
    els.text.value = chip.dataset.phrase;
    updateCharCount();
    els.text.focus();
  });
}

/* ---------------- rate slider ---------------- */

function updateRateLabel() {
  const v = parseFloat(els.rate.value);
  els.rateVal.textContent = (Number.isFinite(v) ? v : 1).toFixed(2) + '\u00d7';
}

els.rate.addEventListener('input', updateRateLabel);

/* ---------------- keyboard: Ctrl/Cmd + Enter ---------------- */

els.text.addEventListener('keydown', (event) => {
  if ((event.ctrlKey || event.metaKey) && event.key === 'Enter') {
    event.preventDefault();
    runSynthesis();
  }
});

els.synth.addEventListener('click', runSynthesis);

els.download.addEventListener('click', (event) => {
  if (!currentUrl) {
    event.preventDefault();
    setStatus('warn', 'Synthesize some audio first, then download.');
  }
});

/* ---------------- synthesis ---------------- */

function runSynthesis() {
  let text = els.text.value;
  if (text.length > MAX_CHARS) {
    text = text.slice(0, MAX_CHARS);
    els.text.value = text;
    updateCharCount();
  }
  if (!text.trim()) {
    setStatus('warn', 'Please enter some Telugu text first.');
    return;
  }

  setStatus('busy', 'Synthesizing…');

  // Let the "Synthesizing…" status paint before the synchronous DSP work.
  requestAnimationFrame(() => {
    setTimeout(() => {
      try {
        const t0 = performance.now();

        const { phones, warnings } = toPhones(text);
        if (phones.length === 0) {
          setStatus('warn', 'No phonemes found — check that the text contains Telugu characters.');
          return;
        }

        const rate = parseFloat(els.rate.value) || 1.0;
        const samples = synthesize(phones, rate);
        const wavBytes = encodeWav(samples);

        const blob = new Blob([wavBytes], { type: 'audio/wav' });
        if (currentUrl) URL.revokeObjectURL(currentUrl);
        currentUrl = URL.createObjectURL(blob);

        els.audio.src = currentUrl;
        els.audio.load();

        els.download.href = currentUrl;
        els.download.classList.remove('disabled');
        els.download.removeAttribute('aria-disabled');
        els.download.removeAttribute('tabindex');

        drawWaveform(samples);
        renderPhones(phones, text);

        const elapsedMs = Math.round(performance.now() - t0);
        const audioMs = Math.round((samples.length / SAMPLE_RATE) * 1000);
        const warnNote = `${warnings.length} warning${warnings.length === 1 ? '' : 's'}`;
        setStatus(
          warnings.length ? 'warn' : 'ok',
          `Done in ${elapsedMs} ms · ${audioMs} ms audio · ${warnNote}` +
            (warnings.length ? ` — e.g. ${warnings[0]}` : '')
        );
      } catch (err) {
        // eslint-disable-next-line no-console
        console.error(err);
        setStatus('error', 'Synthesis failed: ' + (err && err.message ? err.message : String(err)));
      }
    }, 0);
  });
}

/* ---------------- phoneme panel ---------------- */

function makePhoneChip(phone) {
  const el = document.createElement('span');
  el.className = 'phone ' + phone.type;
  el.textContent = phone.id;
  el.title = `${phone.id} · ${phone.type} · ${phone.ms} ms`;
  return el;
}

function renderPhones(phones, text) {
  const host = els.phones;
  host.innerHTML = '';

  let group = null;
  let currentSyllable = null;
  let chipsRendered = 0;
  let truncated = false;

  for (const phone of phones) {
    if (chipsRendered >= MAX_PHONE_CHIPS) {
      truncated = true;
      break;
    }
    if (phone.type === 'pause') {
      host.appendChild(makePhoneChip(phone));
      group = null;
      currentSyllable = null;
      chipsRendered++;
      continue;
    }
    if (group === null || phone.syllable !== currentSyllable) {
      group = document.createElement('span');
      group.className = 'syllable';
      host.appendChild(group);
      currentSyllable = phone.syllable;
    }
    group.appendChild(makePhoneChip(phone));
    chipsRendered++;
  }

  if (truncated) {
    const more = document.createElement('span');
    more.className = 'phones-truncated';
    more.textContent = `… ${phones.length - chipsRendered} more phones not shown`;
    host.appendChild(more);
  }

  const syllables = romanSyllables(text);
  els.sylCount.textContent = syllables.length
    ? `${phones.length} phones · ${syllables.length} syllables`
    : '';
}

/* ---------------- waveform ---------------- */

function drawWaveform(samples) {
  const canvas = els.wave;
  const dpr = window.devicePixelRatio || 1;
  const cssWidth = canvas.clientWidth || 600;
  const w = Math.max(1, Math.round(cssWidth * dpr));
  const h = Math.max(1, Math.round(WAVE_HEIGHT * dpr));
  canvas.width = w;
  canvas.height = h;

  const ctx = canvas.getContext('2d');
  ctx.clearRect(0, 0, w, h);

  const mid = h / 2;

  // faint baseline (also drawn for empty buffers)
  ctx.strokeStyle = 'rgba(148, 163, 184, 0.25)';
  ctx.lineWidth = Math.max(1, dpr);
  ctx.beginPath();
  ctx.moveTo(0, mid);
  ctx.lineTo(w, mid);
  ctx.stroke();

  if (!samples || samples.length === 0) return;

  let peak = 1e-9;
  for (let i = 0; i < samples.length; i++) {
    const a = samples[i] < 0 ? -samples[i] : samples[i];
    if (a > peak) peak = a;
  }
  const amp = (mid - 2 * dpr) / peak;

  const gradient = ctx.createLinearGradient(0, 0, w, 0);
  gradient.addColorStop(0, '#f59e0b');
  gradient.addColorStop(1, '#14b8a6');

  ctx.strokeStyle = gradient;
  ctx.lineWidth = Math.max(1, dpr);
  ctx.beginPath();

  const columns = w;
  const per = samples.length / columns;
  for (let c = 0; c < columns; c++) {
    const start = Math.floor(c * per);
    let end = Math.floor((c + 1) * per);
    if (end <= start) end = start + 1;
    let min = 0;
    let max = 0;
    for (let s = start; s < end && s < samples.length; s++) {
      const v = samples[s];
      if (v < min) min = v;
      if (v > max) max = v;
    }
    const yTop = Math.max(0, mid - max * amp);
    const yBottom = Math.min(h - 1, mid - min * amp);
    ctx.moveTo(c + 0.5, yTop);
    ctx.lineTo(c + 0.5, Math.max(yBottom, yTop));
  }
  ctx.stroke();
}

/* ---------------- init ---------------- */

updateCharCount();
updateRateLabel();
drawWaveform(null);
