"""Reference G2P tests for TELUGUVOICE.

Cases 1-15 are the canonical reference set shared with the sibling JS
implementation; the phone id sequences must match exactly.
"""

from __future__ import annotations

import pytest

from engine.telugu import roman_syllables, to_phones


def ids(text: str) -> list[str]:
    """Phone id sequence produced for ``text``."""
    return [p["id"] for p in to_phones(text)[0]]


REFERENCE_CASES = [
    ("అ", ["a"]),
    ("క", ["k", "a"]),
    ("కా", ["k", "aa"]),
    ("కి", ["k", "i"]),
    ("క్క", ["k", "k", "a"]),
    ("నా", ["n", "aa"]),
    ("హలో", ["h", "a", "l", "oo"]),
    ("తెలుగు", ["t", "e", "l", "u", "g", "u"]),
    ("నమస్కారం", ["n", "a", "m", "a", "s", "k", "aa", "r", "a", "m"]),
    ("ధన్యవాదాలు", ["dh", "a", "n", "y", "a", "v", "aa", "d", "aa", "l", "u"]),
    (
        "మీరు ఎలా ఉన్నారు?",
        ["m", "ii", "r", "u", "pau", "e", "l", "aa", "pau", "u", "n", "n", "aa", "r", "u", "pau"],
    ),
    ("1", ["o", "k", "a", "t", "i"]),
    (
        "తెలుగు123",
        [
            "t", "e", "l", "u", "g", "u", "pau",
            "o", "k", "a", "t", "i",
            "r", "e", "n", "D", "u",
            "m", "uu", "D", "u",
        ],
    ),
    ("క్ష", ["k", "sh2", "a"]),
]


@pytest.mark.parametrize(("text", "expected"), REFERENCE_CASES)
def test_reference_cases(text: str, expected: list[str]) -> None:
    assert ids(text) == expected


def test_empty_string() -> None:
    phones, warnings = to_phones("")
    assert phones == []
    assert warnings == []


def test_unknown_punctuation_only() -> None:
    """Case 15: '???' maps to three 500 ms pauses, no warnings."""
    phones, warnings = to_phones("???")
    assert [p["id"] for p in phones] == ["pau", "pau", "pau"]
    assert warnings == []
    assert all(p["type"] == "pause" and p["ms"] == 500 and p["syllable"] is None for p in phones)


def test_syllables_of_namaskaram() -> None:
    assert roman_syllables("నమస్కారం") == ["na", "mas", "kaa", "ram"]


def test_syllable_indices_of_namaskaram() -> None:
    phones, _ = to_phones("నమస్కారం")
    # [na][mas][kaa][ram]
    assert [p["syllable"] for p in phones] == [0, 0, 1, 1, 1, 2, 2, 3, 3, 3]


def test_syllables_of_dhanyavadalu() -> None:
    assert roman_syllables("ధన్యవాదాలు") == ["dhan", "ya", "vaa", "daa", "lu"]


def test_word_initial_cluster_is_onset() -> None:
    assert roman_syllables("క్ష") == ["ksh2a"]


def test_anusvara_assimilation() -> None:
    assert ids("అంగ") == ["a", "ng", "g", "a"]  # before k/g/ng -> ng
    assert ids("అంప") == ["a", "m", "p", "a"]  # before p/b/ph/bh/m -> m
    assert ids("అంయ") == ["a", "ny", "y", "a"]  # before y -> ny
    assert ids("అంట") == ["a", "n", "T", "a"]  # else -> n
    phones, _ = to_phones("అంగ")
    assert phones[1]["ms"] == 60  # anusvara nasal is always 60 ms


def test_anusvara_word_final() -> None:
    phones, _ = to_phones("అం")
    assert [p["id"] for p in phones] == ["a", "m"]
    assert phones[1]["ms"] == 60


def test_anusvara_looks_through_unknown_chars() -> None:
    assert ids("అం@గ") == ["a", "ng", "g", "a"]


def test_visarga() -> None:
    phones, _ = to_phones("అః")
    assert [p["id"] for p in phones] == ["a", "h"]
    assert phones[1]["ms"] == 80


def test_avagraha() -> None:
    phones, _ = to_phones("అఽఅ")
    assert [p["id"] for p in phones] == ["a", "pau", "a"]
    assert phones[1]["ms"] == 200


def test_digit_single() -> None:
    assert ids("1") == ["o", "k", "a", "t", "i"]


def test_digit_run_after_letters() -> None:
    assert ids("తెలుగు123") == [
        "t", "e", "l", "u", "g", "u", "pau",
        "o", "k", "a", "t", "i",
        "r", "e", "n", "D", "u",
        "m", "uu", "D", "u",
    ]


def test_digit_run_without_leading_letters() -> None:
    assert ids("12") == ["o", "k", "a", "t", "i", "r", "e", "n", "D", "u"]


def test_telugu_digit() -> None:
    assert ids("౨") == ["r", "e", "n", "D", "u"]  # U+0C68 Telugu digit two


def test_unknown_characters_warn_and_skip() -> None:
    phones, warnings = to_phones("@@@")
    assert phones == []
    assert len(warnings) == 3
    assert all("@" in w for w in warnings)


def test_standalone_matra() -> None:
    phones, warnings = to_phones("ి")
    assert [p["id"] for p in phones] == ["i"]
    assert len(warnings) == 1


def test_extra_matra_skipped() -> None:
    phones, warnings = to_phones("కిీ")
    assert [p["id"] for p in phones] == ["k", "i"]
    assert len(warnings) == 1


def test_rare_vowel_maps_with_warning() -> None:
    phones, warnings = to_phones("ఌ")  # U+0C0C vocalic L
    assert [p["id"] for p in phones] == ["ru"]
    assert len(warnings) == 1


def test_zwnj_suppresses_inherent_vowel() -> None:
    assert ids("క\u200cక") == ["k", "k", "a"]


def test_pause_durations() -> None:
    def pause_ms(char: str) -> int:
        phones, _ = to_phones(f"అ{char}అ")
        return phones[1]["ms"]

    assert pause_ms(" ") == 180
    assert pause_ms(",") == 300
    assert pause_ms(";") == 300
    assert pause_ms(":") == 300
    assert pause_ms(".") == 500
    assert pause_ms("!") == 500
    assert pause_ms("?") == 500
    assert pause_ms("\n") == 400
