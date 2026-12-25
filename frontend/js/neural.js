/**
 * TELUGUVOICE — neural Telugu speech with a graceful fallback chain.
 *
 * synthesizeNeural(text, opts, deps) resolves to exactly one of
 *   { kind: 'mp3',   blob, engine, voice }   — playable and downloadable
 *   { kind: 'speech', engine, voice }        — spoken by the browser
 *   { kind: 'url',    url,  engine, voice }  — playable via <audio src>
 * and never rejects on service failure — the last stage always yields
 * a playable result.  Callers may still fall back to the offline engine
 * when they want a downloadable waveform instead.
 *
 * Chain (first success wins):
 *   1. Backend proxy   POST /api/tts engine=neural — active when the
 *      dashboard is served by the FastAPI backend or the Node live server.
 *   2. Browser voices  speechSynthesis te-IN — Edge exposes the Microsoft
 *      "Shruti/Mohan Online (Natural)" neural voices to web pages.
 *   3. Google Translate TTS — unofficial, 200-char cap, needs the
 *      <meta name="referrer" content="no-referrer"> tag in index.html.
 */

export const VOICES = [
  { id: 'shruti', label: 'శ్రుతి Shruti · female', catalog: 'te-IN-ShrutiNeural' },
  { id: 'mohan', label: 'మోహన్ Mohan · male', catalog: 'te-IN-MohanNeural' },
];

export const RATE_MIN = 0.5;
export const RATE_MAX = 1.5;

export function clampRate(rate) {
  const value = Number(rate);
  if (!Number.isFinite(value)) return 1.0;
  return Math.min(RATE_MAX, Math.max(RATE_MIN, value));
}

/** Mirror of engine.neural.rate_string: 0.5–1.5 → "+0%" … "-50%" / "+50%". */
export function ratePercent(rate) {
  const pct = Math.round((clampRate(rate) - 1) * 100);
  return (pct >= 0 ? '+' : '') + pct + '%';
}

/**
 * Pick the best Telugu voice from a speechSynthesis voice list:
 * Edge neural first ("Microsoft … Online (Natural)"), then any te-IN,
 * then any te-* voice; null when the browser has none.
 */
export function pickTeluguVoice(voices) {
  const list = Array.isArray(voices) ? voices : [];
  const neuralVoice = list.find(
    (v) => v.lang === 'te-IN' && /online \(natural\)/i.test(v.name)
  );
  if (neuralVoice) return neuralVoice;
  return (
    list.find((v) => v.lang === 'te-IN') ||
    list.find((v) => (v.lang || '').toLowerCase().startsWith('te')) ||
    null
  );
}

/** Google Translate TTS playback URL (200-char hard cap, te locale). */
export function translateTtsUrl(text) {
  const clipped = String(text).slice(0, 200);
  return (
    'https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=te&q=' +
    encodeURIComponent(clipped)
  );
}

async function viaBackend(text, voice, rate, fetchImpl) {
  const response = await fetchImpl('/api/tts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, rate, engine: 'neural', voice }),
  });
  if (!response.ok) throw new Error('backend said ' + response.status);
  const blob = await response.blob();
  if (!blob.size) throw new Error('backend returned empty audio');
  return { kind: 'mp3', blob, engine: 'neural · ' + voice + ' (server)', voice };
}

function viaBrowserSpeech(text, rate, windowObj) {
  return new Promise((resolve, reject) => {
    const synth = windowObj.speechSynthesis;
    const Utterance = windowObj.SpeechSynthesisUtterance;
    if (!synth || !Utterance) {
      reject(new Error('speechSynthesis unavailable'));
      return;
    }
    const voice = pickTeluguVoice(synth.getVoices());
    if (!voice) {
      reject(new Error('no Telugu browser voice'));
      return;
    }
    const utterance = new Utterance(text);
    utterance.voice = voice;
    utterance.lang = voice.lang;
    utterance.rate = clampRate(rate);
    let settled = false;
    utterance.onend = () => {
      if (!settled) {
        settled = true;
        resolve({ kind: 'speech', engine: 'browser · ' + voice.name, voice: voice.lang });
      }
    };
    utterance.onerror = () => {
      if (!settled) {
        settled = true;
        reject(new Error('speech synthesis failed'));
      }
    };
    synth.cancel();
    synth.speak(utterance);
  });
}

/**
 * Run the fallback chain for one phrase.  `deps` is injectable for the
 * test suite ({ fetch, speech }); in the browser the globals are used.
 */
export async function synthesizeNeural(text, opts = {}, deps = {}) {
  const voice = opts.voice || 'shruti';
  const rate = opts.rate || 1.0;
  const fetchImpl =
    deps.fetch || ((...args) => fetch(...args));
  const speech =
    deps.speech || (typeof window !== 'undefined' ? window : null);

  try {
    return await viaBackend(text, voice, rate, fetchImpl);
  } catch {
    /* next stage */
  }

  if (speech) {
    try {
      return await viaBrowserSpeech(text, rate, speech);
    } catch {
      /* next stage */
    }
  }

  return {
    kind: 'url',
    url: translateTtsUrl(text),
    engine: 'Google Translate TTS (te)',
    voice: 'te',
  };
}
