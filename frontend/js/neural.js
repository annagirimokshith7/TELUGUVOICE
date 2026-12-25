/**
 * TELUGUVOICE — neural speech (21 languages) with a graceful fallback chain.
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
 *      The voice is always sent as the full catalog id.
 *   2. Browser voices  speechSynthesis — Edge exposes the Microsoft
 *      "… Online (Natural)" neural voices to web pages.
 *   3. Google Translate TTS — unofficial, 200-char cap, needs the
 *      <meta name="referrer" content="no-referrer"> tag in index.html.
 */

export const LANGUAGES = [
  { id: 'te', label: 'తెలుగు Telugu' },
  { id: 'hi', label: 'हिन्दी Hindi' },
  { id: 'en', label: 'English' },
  { id: 'ta', label: 'தமிழ் Tamil' },
  { id: 'kn', label: 'ಕನ್ನಡ Kannada' },
  { id: 'ml', label: 'മലയാളം Malayalam' },
  { id: 'bn', label: 'বাংলা Bengali' },
  { id: 'mr', label: 'मराठी Marathi' },
  { id: 'gu', label: 'ગુજરાતી Gujarati' },
  { id: 'pa', label: 'ਪੰਜਾਬੀ Punjabi' },
  { id: 'ur', label: 'اردو Urdu' },
  { id: 'es', label: 'Español' },
  { id: 'fr', label: 'Français' },
  { id: 'de', label: 'Deutsch' },
  { id: 'it', label: 'Italiano' },
  { id: 'pt', label: 'Português (BR)' },
  { id: 'ru', label: 'Русский' },
  { id: 'ar', label: 'العربية' },
  { id: 'ja', label: '日本語' },
  { id: 'ko', label: '한국어' },
  { id: 'zh', label: '中文' },
];

export const VOICES = [
  { id: 'shruti', lang: 'te', label: 'శ్రుతి Shruti · female', catalog: 'te-IN-ShrutiNeural' },
  { id: 'mohan', lang: 'te', label: 'మోహన్ Mohan · male', catalog: 'te-IN-MohanNeural' },
  { id: 'swara', lang: 'hi', label: 'Swara · female', catalog: 'hi-IN-SwaraNeural' },
  { id: 'pallavi', lang: 'ta', label: 'Pallavi · female', catalog: 'ta-IN-PallaviNeural' },
  { id: 'sapna', lang: 'kn', label: 'Sapna · female', catalog: 'kn-IN-SapnaNeural' },
  { id: 'sobhana', lang: 'ml', label: 'Sobhana · female', catalog: 'ml-IN-SobhanaNeural' },
  { id: 'tanishaa', lang: 'bn', label: 'Tanishaa · female', catalog: 'bn-IN-TanishaaNeural' },
  { id: 'aarohi', lang: 'mr', label: 'Aarohi · female', catalog: 'mr-IN-AarohiNeural' },
  { id: 'dhwani', lang: 'gu', label: 'Dhwani · female', catalog: 'gu-IN-DhwaniNeural' },
  { id: 'neerja', lang: 'pa', label: 'Neerja · female', catalog: 'pa-IN-NeerjaNeural' },
  { id: 'gul', lang: 'ur', label: 'Gul · female', catalog: 'ur-IN-GulNeural' },
  { id: 'ava', lang: 'en', label: 'Ava · multilingual', catalog: 'en-US-AvaMultilingualNeural' },
  { id: 'elvira', lang: 'es', label: 'Elvira · female', catalog: 'es-ES-ElviraNeural' },
  { id: 'denise', lang: 'fr', label: 'Denise · female', catalog: 'fr-FR-DeniseNeural' },
  { id: 'katja', lang: 'de', label: 'Katja · female', catalog: 'de-DE-KatjaNeural' },
  { id: 'giuseppe', lang: 'it', label: 'Giuseppe · male', catalog: 'it-IT-GiuseppeNeural' },
  { id: 'francisca', lang: 'pt', label: 'Francisca · female', catalog: 'pt-BR-FranciscaNeural' },
  { id: 'svetlana', lang: 'ru', label: 'Svetlana · female', catalog: 'ru-RU-SvetlanaNeural' },
  { id: 'zariyah', lang: 'ar', label: 'Zariyah · female', catalog: 'ar-SA-ZariyahNeural' },
  { id: 'nanami', lang: 'ja', label: 'Nanami · female', catalog: 'ja-JP-NanamiNeural' },
  { id: 'sunhi', lang: 'ko', label: 'Sun-Hi · female', catalog: 'ko-KR-SunHiNeural' },
  { id: 'xiaoxiao', lang: 'zh', label: 'Xiaoxiao · female', catalog: 'zh-CN-XiaoxiaoNeural' },
];

/** Voices available for one language id ('te', 'hi', …). */
export function voicesFor(lang) {
  const code = String(lang || 'te');
  const found = VOICES.filter((v) => v.lang === code);
  return found.length ? found : voicesFor('te');
}

/**
 * Resolve a voice selector (short id, catalog id, or anything unknown)
 * to a catalog entry; unknown values fall back to the Telugu default.
 */
export function resolveVoice(value) {
  const key = value ? String(value) : '';
  return VOICES.find((v) => v.id === key || v.catalog === key) || VOICES[0];
}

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
 * Pick the best browser voice for a language code ('te', 'hi', …):
 * Edge neural first ("Microsoft … Online (Natural)"), then any exact
 * locale match, then any locale with the language prefix; null when the
 * browser has none.
 */
export function pickBrowserVoice(voices, lang = 'te') {
  const list = Array.isArray(voices) ? voices : [];
  const code = String(lang || 'te').toLowerCase();
  const isMatch = (v) => (v.lang || '').toLowerCase().startsWith(code);
  const neuralVoice = list.find(
    (v) => isMatch(v) && /online \(natural\)/i.test(v.name)
  );
  if (neuralVoice) return neuralVoice;
  return list.find(isMatch) || null;
}

/** Back-compat alias: best Telugu browser voice or null. */
export function pickTeluguVoice(voices) {
  return pickBrowserVoice(voices, 'te');
}

/** Google Translate TTS playback URL (200-char hard cap, `lang` locale). */
export function translateTtsUrl(text, lang = 'te') {
  const clipped = String(text).slice(0, 200);
  const locale = String(lang || 'te');
  return (
    'https://translate.google.com/translate_tts?ie=UTF-8&client=tw-ob&tl=' +
    encodeURIComponent(locale) +
    '&q=' +
    encodeURIComponent(clipped)
  );
}

async function viaBackend(text, catalogVoice, rate, fetchImpl) {
  const response = await fetchImpl('/api/tts', {
    method: 'POST',
    headers: { 'Content-Type': 'application/json' },
    body: JSON.stringify({ text, rate, engine: 'neural', voice: catalogVoice }),
  });
  if (!response.ok) throw new Error('backend said ' + response.status);
  const blob = await response.blob();
  if (!blob.size) throw new Error('backend returned empty audio');
  return {
    kind: 'mp3',
    blob,
    engine: 'neural · ' + catalogVoice + ' (server)',
    voice: catalogVoice,
  };
}

function viaBrowserSpeech(text, lang, rate, windowObj) {
  return new Promise((resolve, reject) => {
    const synth = windowObj.speechSynthesis;
    const Utterance = windowObj.SpeechSynthesisUtterance;
    if (!synth || !Utterance) {
      reject(new Error('speechSynthesis unavailable'));
      return;
    }
    const voice = pickBrowserVoice(synth.getVoices(), lang);
    if (!voice) {
      reject(new Error('no browser voice for ' + lang));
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
  const entry = resolveVoice(opts.voice);
  const rate = opts.rate || 1.0;
  const fetchImpl =
    deps.fetch || ((...args) => fetch(...args));
  const speech =
    deps.speech || (typeof window !== 'undefined' ? window : null);

  try {
    return await viaBackend(text, entry.catalog, rate, fetchImpl);
  } catch {
    /* next stage */
  }

  if (speech) {
    try {
      return await viaBrowserSpeech(text, entry.lang, rate, speech);
    } catch {
      /* next stage */
    }
  }

  return {
    kind: 'url',
    url: translateTtsUrl(text, entry.lang),
    engine: 'Google Translate TTS (' + entry.lang + ')',
    voice: entry.lang,
  };
}
