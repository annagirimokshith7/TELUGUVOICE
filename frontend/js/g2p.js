/**
 * TELUGUVOICE — Telugu Grapheme-to-Phoneme (G2P) module.
 *
 * Pure, dependency-free ES module: runs identically in Node.js and the browser.
 * Mirrors the canonical TELUGUVOICE spec so the sibling Python engine produces
 * the same phone id sequences for identical input.
 *
 * Exports:
 *   toPhones(text)      -> { phones: [{id, type, ms, syllable}], warnings: [] }
 *   romanSyllables(text) -> string[]   (syllable roman strings, e.g. "mas")
 *
 * Phone types: "vowel" | "consonant" | "pause".
 * The pause phone id is always "pau" (durations vary by source punctuation).
 */

/* ------------------------------------------------------------------ */
/* Unicode tables (Telugu block U+0C00–U+0C7F + specials)              */
/* ------------------------------------------------------------------ */

/** Independent vowels. */
const IND_VOWELS = new Map([
  [0x0c05, 'a'],  // అ
  [0x0c06, 'aa'], // ఆ
  [0x0c07, 'i'],  // ఇ
  [0x0c08, 'ii'], // ఈ
  [0x0c09, 'u'],  // ఉ
  [0x0c0a, 'uu'], // ఊ
  [0x0c0b, 'ru'], // ఋ
  [0x0c0e, 'e'],  // ఎ
  [0x0c0f, 'ee'], // ఏ
  [0x0c10, 'ai'], // ఐ
  [0x0c12, 'o'],  // ఒ
  [0x0c13, 'oo'], // ఓ
  [0x0c14, 'au'], // ఔ
]);

/** Vowel signs (matras). Values match the independent-vowel phone ids. */
const MATRAS = new Map([
  [0x0c3e, 'aa'], // ా
  [0x0c3f, 'i'],  // ి
  [0x0c40, 'ii'], // ీ
  [0x0c41, 'u'],  // ు
  [0x0c42, 'uu'], // ూ
  [0x0c43, 'ru'], // ౄ
  [0x0c46, 'e'],  // ె
  [0x0c47, 'ee'], // ే
  [0x0c48, 'ai'], // ై
  [0x0c4a, 'o'],  // ୊
  [0x0c4b, 'oo'], // ୋ
  [0x0c4c, 'au'], // ౌ
]);

/** Consonants. (0x0C29 and 0x0C34 are unassigned/deprecated slots.) */
const CONSONANTS = new Map([
  [0x0c15, 'k'],   [0x0c16, 'kh'],  [0x0c17, 'g'],   [0x0c18, 'gh'],
  [0x0c19, 'ng'],  [0x0c1a, 'ch'],  [0x0c1b, 'chh'], [0x0c1c, 'j'],
  [0x0c1d, 'jh'],  [0x0c1e, 'ny'],  [0x0c1f, 'T'],   [0x0c20, 'Th'],
  [0x0c21, 'D'],   [0x0c22, 'Dh'],  [0x0c23, 'N'],   [0x0c24, 't'],
  [0x0c25, 'th'],  [0x0c26, 'd'],   [0x0c27, 'dh'],  [0x0c28, 'n'],
  [0x0c2a, 'p'],   [0x0c2b, 'ph'],  [0x0c2c, 'b'],   [0x0c2d, 'bh'],
  [0x0c2e, 'm'],   [0x0c2f, 'y'],   [0x0c30, 'r'],   [0x0c31, 'rr'],
  [0x0c32, 'l'],   [0x0c33, 'L'],   [0x0c35, 'v'],   [0x0c36, 'sh1'],
  [0x0c37, 'sh2'], [0x0c38, 's'],   [0x0c39, 'h'],
]);

/* ------------------------------------------------------------------ */
/* Phone durations (ms)                                               */
/* ------------------------------------------------------------------ */

const VOWEL_MS = Object.freeze({
  a: 140, aa: 240, i: 130, ii: 240, u: 130, uu: 240, ru: 200,
  e: 140, ee: 240, o: 150, oo: 250, ai: 260, au: 270,
});

/** Base consonant durations — aspirates include the 60 ms aspiration. */
const CONS_MS = Object.freeze({
  k: 70, kh: 130, g: 70, gh: 130, ng: 90,
  ch: 90, chh: 150, j: 90, jh: 150, ny: 90,
  T: 80, Th: 140, D: 80, Dh: 140, N: 95,
  t: 70, th: 130, d: 70, dh: 130, n: 90,
  p: 70, ph: 130, b: 70, bh: 130, m: 95,
  y: 70, r: 80, rr: 110, l: 90, L: 110, v: 70,
  sh1: 110, sh2: 120, s: 110, h: 90,
});

const PAUSE_DEFAULT_MS = 180;

/** Digit words (same expansion for ASCII 0-9 and Telugu ౦-౯). */
const DIGIT_WORDS = Object.freeze([
  ['s', 'u', 'n', 'n', 'a'],           // 0 sunna
  ['o', 'k', 'a', 't', 'i'],           // 1 okati
  ['r', 'e', 'n', 'D', 'u'],          // 2 rendu
  ['m', 'uu', 'D', 'u'],              // 3 muudu
  ['n', 'aa', 'l', 'u', 'g', 'u'],     // 4 naalugu
  ['ai', 'd', 'u'],                   // 5 aidu
  ['aa', 'r', 'u'],                    // 6 aaru
  ['ee', 'D', 'u'],                    // 7 eedu
  ['e', 'n', 'i', 'm', 'i', 'd', 'i'], // 8 enimidi
  ['t', 'o', 'm', 'm', 'i', 'd', 'i'], // 9 tommidi
]);

/* ------------------------------------------------------------------ */
/* Phone construction helpers                                          */
/* ------------------------------------------------------------------ */

function mkVowel(id) {
  return { id, type: 'vowel', ms: VOWEL_MS[id] || 150, syllable: null };
}

function mkCons(id, ms) {
  return { id, type: 'consonant', ms: ms != null ? ms : (CONS_MS[id] || 70), syllable: null };
}

function mkPause(ms) {
  return { id: 'pau', type: 'pause', ms: ms != null ? ms : PAUSE_DEFAULT_MS, syllable: null };
}

function hex4(cp) {
  return 'U+' + cp.toString(16).toUpperCase().padStart(4, '0');
}

/* ------------------------------------------------------------------ */
/* Character classification helpers                                    */
/* ------------------------------------------------------------------ */

const isAsciiDigit = (cp) => cp >= 0x30 && cp <= 0x39;
const isTeluguDigit = (cp) => cp >= 0x0c66 && cp <= 0x0c6f;
const digitValue = (cp) => (isAsciiDigit(cp) ? cp - 0x30 : cp - 0x0c66);
const isBreak300 = (cp) => cp === 0x2c || cp === 0x3b || cp === 0x3a; // , ; :
const isBreak500 = (cp) =>
  cp === 0x2e || cp === 0x21 || cp === 0x3f || cp === 0x0964 || cp === 0x0965; // . ! ? । ॥
const isCombiningMark = (cp) =>
  MATRAS.has(cp) || cp === 0x0c4d || cp === 0x200d || cp === 0x200c || cp === 0x0c01 || cp === 0x0c02;

/* ------------------------------------------------------------------ */
/* Consonant cluster processing                                        */
/* ------------------------------------------------------------------ */

/**
 * Process one consonant plus its following combining marks.
 * Returns the index of the first char that was not consumed.
 */
function processConsonantCluster(chars, idx, cid, phones, warnings) {
  const n = chars.length;
  let i = idx + 1;
  let matra = null;
  let extraMatras = 0;
  let virama = false;
  let zwnj = false;

  while (i < n) {
    const cp = chars[i].codePointAt(0);
    if (MATRAS.has(cp)) {
      if (matra === null) matra = MATRAS.get(cp);
      else extraMatras++;
      i++;
    } else if (cp === 0x0c4d || cp === 0x200d) { // virama or ZWJ (= virama)
      virama = true;
      i++;
    } else if (cp === 0x200c) { // ZWNJ suppresses the inherent vowel
      zwnj = true;
      i++;
    } else {
      break;
    }
  }

  phones.push(mkCons(cid));
  if (matra !== null) {
    phones.push(mkVowel(matra));
    for (let e = 0; e < extraMatras; e++) {
      warnings.push(`Extra matra after consonant skipped; only the first one applies (near char ${i}).`);
    }
    if (virama) warnings.push(`Virama following a matra ignored (near char ${i}).`);
  } else if (virama || zwnj) {
    // Inherent vowel suppressed: consonant is emitted on its own.
  } else {
    phones.push(mkVowel('a')); // inherent vowel
  }
  return i;
}

/* ------------------------------------------------------------------ */
/* Anusvara assimilation                                               */
/* ------------------------------------------------------------------ */

/**
 * Resolve ం (anusvara, ఁ treated the same) to a nasal phone id.
 * Word-final -> "m"; before k/g/ng -> "ng"; before p/b/ph/bh/m -> "m";
 * before y -> "ny"; otherwise -> "n".
 */
function resolveAnusvara(chars, from) {
  const n = chars.length;
  let i = from;
  while (i < n) {
    const cp = chars[i].codePointAt(0);
    if (isCombiningMark(cp)) { i++; continue; } // look through marks
    const cid = CONSONANTS.get(cp);
    if (cid) {
      if (cid === 'k' || cid === 'g' || cid === 'ng') return 'ng';
      if (cid === 'p' || cid === 'b' || cid === 'ph' || cid === 'bh' || cid === 'm') return 'm';
      if (cid === 'y') return 'ny';
      return 'n';
    }
    if (IND_VOWELS.has(cp)) return 'n'; // before a vowel
    if (isAsciiDigit(cp) || isTeluguDigit(cp)) return 'm'; // digit run acts like a word boundary
    // whitespace / punctuation / end-of-word material
    return 'm';
  }
  return 'm'; // end of text -> word-final
}

/* ------------------------------------------------------------------ */
/* Syllabification                                                     */
/* ------------------------------------------------------------------ */

/**
 * Assign syllable indices (int, or null for pauses) to every phone.
 * Structure per syllable: onset cluster + vowel + coda.
 *  - word-initial consonants -> onset of the first syllable
 *  - single intervocalic consonant -> onset of the next syllable
 *  - consonant clusters between vowels -> all but the last become the coda
 *    of the previous syllable, the last becomes the next onset
 *  - word-final consonants -> coda of the last syllable
 * Pauses act as segment boundaries.
 */
function assignSyllables(phones) {
  let syllCount = 0;
  let pending = []; // consonant indices since the last vowel / segment start
  let segHasVowel = false;

  const flushSegment = () => {
    if (pending.length > 0) {
      if (segHasVowel) {
        const coda = syllCount - 1;
        for (const idx of pending) phones[idx].syllable = coda;
      } else {
        const s = syllCount++;
        for (const idx of pending) phones[idx].syllable = s; // onset-only syllable
      }
      pending = [];
    }
    segHasVowel = false;
  };

  for (let k = 0; k < phones.length; k++) {
    const p = phones[k];
    if (p.type === 'pause') {
      flushSegment();
      continue;
    }
    if (p.type === 'consonant') {
      pending.push(k);
      continue;
    }
    // vowel
    if (!segHasVowel) {
      for (const idx of pending) phones[idx].syllable = syllCount;
      phones[k].syllable = syllCount;
      syllCount++;
      segHasVowel = true;
    } else {
      if (pending.length >= 2) {
        for (let j = 0; j < pending.length - 1; j++) {
          phones[pending[j]].syllable = syllCount - 1; // coda of previous syllable
        }
        phones[pending[pending.length - 1]].syllable = syllCount; // onset
      } else if (pending.length === 1) {
        phones[pending[0]].syllable = syllCount; // onset
      }
      phones[k].syllable = syllCount;
      syllCount++;
    }
    pending = [];
  }
  flushSegment();
}

/* ------------------------------------------------------------------ */
/* Public API                                                          */
/* ------------------------------------------------------------------ */

/**
 * Convert Telugu (and plain ASCII digits/punctuation) text to phones.
 *
 * @param {string} text
 * @returns {{phones: Array<{id: string, type: string, ms: number, syllable: number|null}>, warnings: string[]}}
 */
export function toPhones(text) {
  const phones = [];
  const warnings = [];
  const chars = Array.from(String(text == null ? '' : text));
  const n = chars.length;
  let i = 0;
  // Tracks the kind of the last emitted character for the digit-run pause rule.
  let lastKind = 'none'; // 'letter' | 'digit' | 'other' | 'none'

  while (i < n) {
    const ch = chars[i];
    const cp = ch.codePointAt(0);

    /* --- line breaks and spaces --------------------------------- */
    if (cp === 0x0a) { // \n
      phones.push(mkPause(400));
      lastKind = 'other';
      i++;
      continue;
    }
    if (cp === 0x0d) { // \r or \r\n
      if (i + 1 < n && chars[i + 1].codePointAt(0) === 0x0a) i++;
      phones.push(mkPause(400));
      lastKind = 'other';
      i++;
      continue;
    }
    if (cp === 0x20 || cp === 0x09) { // space / tab
      phones.push(mkPause(180));
      lastKind = 'other';
      i++;
      continue;
    }

    /* --- digits -------------------------------------------------- */
    if (isAsciiDigit(cp) || isTeluguDigit(cp)) {
      if (lastKind === 'letter') phones.push(mkPause(180)); // separator before a digit run
      const word = DIGIT_WORDS[digitValue(cp)];
      for (const id of word) {
        phones.push(VOWEL_MS[id] !== undefined ? mkVowel(id) : mkCons(id));
      }
      lastKind = 'digit';
      i++;
      continue;
    }

    /* --- independent vowels --------------------------------------- */
    const iv = IND_VOWELS.get(cp);
    if (iv !== undefined) {
      phones.push(mkVowel(iv));
      lastKind = 'letter';
      i++;
      continue;
    }

    /* --- consonant clusters ---------------------------------------- */
    const cid = CONSONANTS.get(cp);
    if (cid !== undefined) {
      i = processConsonantCluster(chars, i, cid, phones, warnings);
      lastKind = 'letter';
      continue;
    }

    /* --- standalone matras ----------------------------------------- */
    if (MATRAS.has(cp)) {
      const vid = MATRAS.get(cp);
      warnings.push(`Standalone matra "${ch}" (${hex4(cp)}) treated as independent vowel "${vid}".`);
      phones.push(mkVowel(vid));
      i++;
      let skipped = 0;
      while (i < n && MATRAS.has(chars[i].codePointAt(0))) {
        warnings.push(`Extra matra "${chars[i]}" (${hex4(chars[i].codePointAt(0))}) skipped; only the first applies.`);
        i++;
        skipped++;
      }
      lastKind = 'letter';
      continue;
    }

    /* --- stray virama / joiners ------------------------------------ */
    if (cp === 0x0c4d || cp === 0x200d) {
      warnings.push(`Stray virama "${ch}" (${hex4(cp)}) ignored.`);
      i++;
      continue;
    }
    if (cp === 0x200c) {
      warnings.push(`Stray ZWNJ "${ch}" (${hex4(cp)}) ignored.`);
      i++;
      continue;
    }

    /* --- anusvara / candrabindu ------------------------------------ */
    if (cp === 0x0c02 || cp === 0x0c01) { // ం or ఁ (ఁ treated as ం)
      const nasal = resolveAnusvara(chars, i + 1);
      phones.push(mkCons(nasal, 60));
      lastKind = 'letter';
      i++;
      continue;
    }

    /* --- visarga ---------------------------------------------------- */
    if (cp === 0x0c03) { // ః -> h, 80 ms
      phones.push(mkCons('h', 80));
      lastKind = 'letter';
      i++;
      continue;
    }

    /* --- avagraha --------------------------------------------------- */
    if (cp === 0x0c3d) { // ఽ
      phones.push(mkPause(200));
      lastKind = 'other';
      i++;
      continue;
    }

    /* --- punctuation ------------------------------------------------ */
    if (isBreak300(cp)) {
      phones.push(mkPause(300));
      lastKind = 'other';
      i++;
      continue;
    }
    if (isBreak500(cp)) {
      phones.push(mkPause(500));
      lastKind = 'other';
      i++;
      continue;
    }

    /* --- unknown characters ------------------------------------------ */
    warnings.push(`Unknown character "${ch}" (${hex4(cp)}) at index ${i} skipped.`);
    i++; // skipped; unknown chars do not change the digit-run tracking state
  }

  assignSyllables(phones);
  return { phones, warnings };
}

/**
 * Romanized syllabification of the text.
 * Each syllable string is the concatenation of its phone ids in stream order
 * (onset cluster + vowel + coda), e.g. "నమస్కారం" -> ["na","mas","kaa","ram"].
 *
 * @param {string} text
 * @returns {string[]}
 */
export function romanSyllables(text) {
  const { phones } = toPhones(text);
  const groups = [];
  for (const p of phones) {
    if (p.syllable === null) continue;
    while (groups.length <= p.syllable) groups.push('');
    groups[p.syllable] += p.id;
  }
  return groups;
}
