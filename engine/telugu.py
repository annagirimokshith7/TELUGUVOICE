"""Telugu grapheme-to-phoneme (G2P) conversion for TELUGUVOICE.

Implements the canonical TELUGUVOICE romanisation as a single-pass state
machine over Unicode code points:

* Independent vowels map directly to vowel phones.
* Consonants carry an inherent /a/, suppressed by a following matra
  (vowel sign), virama (U+0C4D), ZWJ (U+200D) or ZWNJ (U+200C).
* Anusvara assimilates to the following consonant (before k/g/ng -> ng,
  before p/b/ph/bh/m -> m, before y -> ny, else -> n; always 60 ms) and
  becomes word-final [m].
* Visarga becomes an 80 ms [h] breath; avagraha becomes a 200 ms pause.
* ASCII and Telugu digits are read out digit-by-digit as words; a 180 ms
  pause is inserted before a digit run preceded by letters.
* Punctuation maps to pauses (space 180 ms; , ; : 300 ms; . ! ? danda
  500 ms; newline 400 ms).  Unknown characters are skipped with a
  warning.  Rare/archaic letters and vowel signs are mapped to the
  nearest phone with a warning.

Output is a list of phone records
``{"id": str, "type": "vowel"|"consonant"|"pause", "ms": int,
"syllable": int | None}`` plus a list of human-readable warnings.
Syllabification: onsets attach to the following vowel, extra cluster
consonants and word-final codas attach to the previous syllable, pauses
carry ``syllable=None``.
"""

from __future__ import annotations

from typing import Literal, TypedDict

from engine.phones import CONSONANTS, DIGIT_WORDS, VOWELS

PhoneType = Literal["vowel", "consonant", "pause"]


class PhoneRecord(TypedDict):
    """A single phone with its base duration (ms) and syllable index."""

    id: str
    type: PhoneType
    ms: int
    syllable: int | None


# ---------------------------------------------------------------------------
# Unicode code point tables
# ---------------------------------------------------------------------------

#: Independent vowels.
_CP_INDEPENDENT: dict[int, str] = {
    0x0C05: "a", 0x0C06: "aa", 0x0C07: "i", 0x0C08: "ii",
    0x0C09: "u", 0x0C0A: "uu", 0x0C0B: "ru",
    0x0C0E: "e", 0x0C0F: "ee", 0x0C10: "ai",
    0x0C12: "o", 0x0C13: "oo", 0x0C14: "au",
}

#: Rare independent vowels mapped to the nearest phone (with a warning).
_CP_RARE_INDEPENDENT: dict[int, str] = {
    0x0C0C: "ru",  # ఌ vocalic L
    0x0C0D: "e",   # unassigned slot (rendered ఍); nearest is ఎ /e/
    0x0C60: "ru",  # ౠ vocalic RR
    0x0C61: "ru",  # ౡ vocalic LL
}

#: Matras (vowel signs).
_CP_MATRA: dict[int, str] = {
    0x0C3E: "aa", 0x0C3F: "i", 0x0C40: "ii",
    0x0C41: "u", 0x0C42: "uu", 0x0C43: "ru",
    0x0C46: "e", 0x0C47: "ee", 0x0C48: "ai",
    0x0C4A: "o", 0x0C4B: "oo", 0x0C4C: "au",
}

#: Rare vowel signs mapped to the nearest matra (with a warning).
_CP_RARE_MATRA: dict[int, str] = {
    0x0C44: "ru",  # vocalic RR vowel sign
    0x0C55: "aa",  # deprecated length mark
    0x0C56: "ai",  # deprecated AI length mark
    0x0C62: "ru",  # vocalic L vowel sign
    0x0C63: "ru",  # vocalic LL vowel sign
}

#: Consonants (U+0C15..U+0C39 except the rare slots).
_CP_CONSONANT: dict[int, str] = {
    0x0C15: "k", 0x0C16: "kh", 0x0C17: "g", 0x0C18: "gh", 0x0C19: "ng",
    0x0C1A: "ch", 0x0C1B: "chh", 0x0C1C: "j", 0x0C1D: "jh", 0x0C1E: "ny",
    0x0C1F: "T", 0x0C20: "Th", 0x0C21: "D", 0x0C22: "Dh", 0x0C23: "N",
    0x0C24: "t", 0x0C25: "th", 0x0C26: "d", 0x0C27: "dh", 0x0C28: "n",
    0x0C2A: "p", 0x0C2B: "ph", 0x0C2C: "b", 0x0C2D: "bh", 0x0C2E: "m",
    0x0C2F: "y", 0x0C30: "r", 0x0C31: "rr", 0x0C32: "l", 0x0C33: "L",
    0x0C35: "v", 0x0C36: "sh1", 0x0C37: "sh2", 0x0C38: "s", 0x0C39: "h",
}

#: Rare consonants mapped to the nearest phone (with a warning).
_CP_RARE_CONSONANT: dict[int, str] = {
    0x0C34: "L",  # ఴ retroflex lateral LLLA
    0x0C58: "ch",  # ౘ TSA (unvoiced affricate)
    0x0C59: "j",   # ൙ DZA (voiced affricate)
    0x0C5D: "n",   # NAKAARA POLLU (archaic final nasal)
}

_CP_VIRAMA = 0x0C4D
_CP_ZWJ = 0x200D
_CP_ZWNJ = 0x200C
_CP_VISARGA = 0x0C03
_CP_AVAGRAHA = 0x0C3D

#: Anusvara family: anusvara, chandrabindu, combining candrabindu.
_CP_ANUSVARA = (0x0C02, 0x0C01, 0x0C00)

#: Punctuation to pause mapping.  Tab is treated as a space; the carriage
#: return is skipped silently so CRLF does not produce two pauses.
_PUNCT_MS: dict[str, int] = {
    " ": 180, "\t": 180,
    ",": 300, ";": 300, ":": 300,
    ".": 500, "!": 500, "?": 500, "।": 500, "॥": 500,
    "\n": 400,
}

#: Anusvara nasal duration (ms), per specification.
ANUSVARA_MS = 60
#: Visarga breath duration (ms), per specification.
VISARGA_MS = 80
#: Pause inserted before a digit run preceded by letters (ms).
DIGIT_PAUSE_MS = 180
#: Avagraha pause (ms).
AVAGRAHA_MS = 200


# ---------------------------------------------------------------------------
# Character classification helpers
# ---------------------------------------------------------------------------


def _digit_value(ch: str) -> int | None:
    """Numeric value of an ASCII or Telugu digit, else ``None``."""
    if "0" <= ch <= "9":
        return int(ch)
    cp = ord(ch)
    if 0x0C66 <= cp <= 0x0C6F:
        return cp - 0x0C66
    return None


def _classify(ch: str) -> str:
    """Return the G2P class of ``ch``.

    One of ``vowel``, ``matra``, ``consonant``, ``virama``, ``anusvara``,
    ``visarga``, ``avagraha``, ``digit``, ``punct``, ``skip`` (produces
    nothing) or ``unknown``.
    """
    cp = ord(ch)
    if cp in _CP_INDEPENDENT or cp in _CP_RARE_INDEPENDENT:
        return "vowel"
    if cp in _CP_MATRA or cp in _CP_RARE_MATRA:
        return "matra"
    if cp in _CP_CONSONANT or cp in _CP_RARE_CONSONANT:
        return "consonant"
    if cp in (0x0C4D, 0x200D, 0x200C):
        return "virama"
    if cp in _CP_ANUSVARA:
        return "anusvara"
    if cp == 0x0C03:
        return "visarga"
    if cp == 0x0C3D:
        return "avagraha"
    if _digit_value(ch) is not None:
        return "digit"
    if ch in _PUNCT_MS:
        return "punct"
    if ch == "\r":
        return "skip"
    return "unknown"


def _next_significant(text: str, pos: int) -> str | None:
    """First character after ``pos`` that produces speech or a pause.

    Unknown characters (skipped with a warning) are transparent for the
    anusvara assimilation lookahead.
    """
    for j in range(pos + 1, len(text)):
        kind = _classify(text[j])
        if kind in ("unknown", "skip"):
            continue
        return text[j]
    return None


def _anusvara_nasal(text: str, pos: int) -> str:
    """Nasal realization of anusvara at ``pos`` (assimilation rules)."""
    nxt = _next_significant(text, pos)
    if nxt is None:
        return "m"
    cp = ord(nxt)
    cid = _CP_CONSONANT.get(cp) or _CP_RARE_CONSONANT.get(cp)
    if cid is not None:
        if cid in ("k", "g", "ng"):
            return "ng"
        if cid in ("p", "b", "ph", "bh", "m"):
            return "m"
        if cid == "y":
            return "ny"
        return "n"
    if cp in _CP_INDEPENDENT or cp in _CP_MATRA or cp in _CP_RARE_INDEPENDENT or cp in _CP_RARE_MATRA:
        return "n"  # a vowel follows: generic nasal
    return "m"  # word boundary


# ---------------------------------------------------------------------------
# Core G2P
# ---------------------------------------------------------------------------


def to_phones(text: str) -> tuple[list[PhoneRecord], list[str]]:
    """Convert Telugu ``text`` to phone records and warnings.

    Returns ``(phones, warnings)`` where each phone is a dict with keys
    ``id``, ``type`` ("vowel" | "consonant" | "pause"), ``ms`` (base
    duration) and ``syllable`` (syllable index or ``None``).
    """
    phones: list[PhoneRecord] = []
    warnings: list[str] = []
    pending: str | None = None  # consonant awaiting matra/virama decision
    last_was_matra = False
    word_has_letters = False
    n = len(text)

    def emit_vowel(vid: str) -> None:
        phones.append({"id": vid, "type": "vowel", "ms": VOWELS[vid].ms, "syllable": None})

    def emit_consonant(cid: str) -> None:
        phones.append({"id": cid, "type": "consonant", "ms": CONSONANTS[cid].ms, "syllable": None})

    def emit_pause(ms: int) -> None:
        phones.append({"id": "pau", "type": "pause", "ms": ms, "syllable": None})

    def emit_by_id(pid: str) -> None:
        if pid in VOWELS:
            emit_vowel(pid)
        else:
            emit_consonant(pid)

    def close_pending() -> None:
        """Emit a pending consonant and give it its inherent /a/."""
        nonlocal pending
        if pending is not None:
            emit_consonant(pending)
            emit_vowel("a")
            pending = None

    i = 0
    while i < n:
        ch = text[i]
        cp = ord(ch)
        kind = _classify(ch)

        if kind == "vowel":
            vid = _CP_INDEPENDENT.get(cp) or _CP_RARE_INDEPENDENT[cp]
            if cp in _CP_RARE_INDEPENDENT:
                warnings.append(f"rare vowel {ch!r} (U+{cp:04X}) read as '{vid}'")
            close_pending()
            emit_vowel(vid)
            word_has_letters = True
            last_was_matra = False

        elif kind == "matra":
            vid = _CP_MATRA.get(cp) or _CP_RARE_MATRA[cp]
            if cp in _CP_RARE_MATRA:
                warnings.append(f"rare vowel sign {ch!r} (U+{cp:04X}) read as '{vid}'")
            if pending is not None:
                emit_consonant(pending)
                pending = None
                emit_vowel(vid)
                word_has_letters = True
                last_was_matra = True
            elif last_was_matra:
                warnings.append(f"extra matra {ch!r} (U+{cp:04X}) skipped; first matra applies")
            else:
                warnings.append(f"standalone matra {ch!r} (U+{cp:04X}) read as vowel '{vid}'")
                emit_vowel(vid)
                word_has_letters = True

        elif kind == "consonant":
            cid = _CP_CONSONANT.get(cp) or _CP_RARE_CONSONANT[cp]
            if cp in _CP_RARE_CONSONANT:
                warnings.append(f"rare consonant {ch!r} (U+{cp:04X}) read as '{cid}'")
            close_pending()
            pending = cid
            word_has_letters = True
            last_was_matra = False

        elif kind == "virama":
            if pending is not None:
                emit_consonant(pending)  # cluster: inherent vowel suppressed
                pending = None
            else:
                warnings.append(f"virama-like sign {ch!r} (U+{cp:04X}) without a preceding consonant ignored")
            last_was_matra = False

        elif kind == "anusvara":
            close_pending()
            if cp == 0x0C00:
                warnings.append(f"rare combining candrabindu (U+{cp:04X}) treated as anusvara")
            emit_consonant(_anusvara_nasal(text, i))
            phones[-1]["ms"] = ANUSVARA_MS
            word_has_letters = True
            last_was_matra = False

        elif kind == "visarga":
            close_pending()
            emit_consonant("h")
            phones[-1]["ms"] = VISARGA_MS
            word_has_letters = True
            last_was_matra = False

        elif kind == "avagraha":
            close_pending()
            emit_pause(AVAGRAHA_MS)
            word_has_letters = False
            last_was_matra = False

        elif kind == "digit":
            close_pending()
            if word_has_letters:
                emit_pause(DIGIT_PAUSE_MS)
            j = i
            while j < n and _classify(text[j]) == "digit":
                j += 1
            for k in range(i, j):
                digit = str(_digit_value(text[k]))
                for pid in DIGIT_WORDS[digit]:
                    emit_by_id(pid)
            word_has_letters = True
            last_was_matra = False
            i = j - 1

        elif kind == "punct":
            close_pending()
            emit_pause(_PUNCT_MS[ch])
            word_has_letters = False
            last_was_matra = False

        elif kind == "skip":
            pass  # carriage return: CRLF artefact

        else:  # unknown
            warnings.append(f"ignored unknown character {ch!r} (U+{cp:04X})")

        i += 1

    close_pending()
    _assign_syllables(phones)
    return phones, warnings


# ---------------------------------------------------------------------------
# Syllabification
# ---------------------------------------------------------------------------


def _assign_syllables(phones: list[PhoneRecord]) -> list[list[str]]:
    """Assign syllable indices in place; return per-syllable phone-id groups.

    A vowel starts a new syllable; the single consonant directly before it
    is its onset.  Extra cluster consonants and word-final consonants
    become codas of the previous syllable.  Pauses and orphan codas (no
    previous syllable) keep ``syllable=None``.
    """
    groups: list[list[str]] = []
    pending: list[int] = []
    last: int | None = None

    for idx, phone in enumerate(phones):
        ptype = phone["type"]
        if ptype == "vowel":
            if not pending:
                onset: list[int] = []
            elif last is None or len(pending) == 1:
                onset = list(pending)  # word-initial cluster, or plain onset
            else:
                for j in pending[:-1]:  # extra cluster consonants -> coda
                    phones[j]["syllable"] = last
                    groups[last].append(phones[j]["id"])
                onset = [pending[-1]]
            new_index = len(groups)
            for j in onset:
                phones[j]["syllable"] = new_index
            phone["syllable"] = new_index
            groups.append([phones[j]["id"] for j in onset] + [phone["id"]])
            last = new_index
            pending = []
        elif ptype == "pause":
            if pending and last is not None:
                for j in pending:
                    phones[j]["syllable"] = last
                    groups[last].append(phones[j]["id"])
            pending = []
            phone["syllable"] = None
        else:
            pending.append(idx)

    if pending and last is not None:  # word-final coda
        for j in pending:
            phones[j]["syllable"] = last
            groups[last].append(phones[j]["id"])

    return groups


def roman_syllables(text: str) -> list[str]:
    """Romanised syllable strings for ``text`` (joined phone ids).

    Example: ``"నమస్కారం"`` -> ``["na", "mas", "kaa", "ram"]``.
    Pauses and orphan codas are excluded.
    """
    phones, _warnings = to_phones(text)
    groups: list[list[str]] = []
    for phone in phones:
        index = phone["syllable"]
        if index is None:
            continue
        while len(groups) <= index:
            groups.append([])
        groups[index].append(phone["id"])
    return ["".join(group) for group in groups]
