# TELUGUVOICE Architecture

This document describes how TELUGUVOICE is organized, how the
grapheme-to-phoneme (G2P) engine works, how the formant synthesizer turns
phones into audio, and the cross-language consistency and determinism
guarantees that hold the project together.

## Overview

TELUGUVOICE is a neural-first Telugu text-to-speech system with a
fully-offline fallback. Text flows through one of two engines:

```text
                        +----------------------+
   Telugu text -------> | engine choice        |
                        +----------+-----------+
              neural (default UI) |             offline (server default)
                  +-------------------+      +----------------+
                  | Edge Read-Aloud   |      | G2P engine     |
                  | te-IN-Shruti /    |      | (rule-based)   |
                  | te-IN-Mohan       |      +-------+--------+
                  +---------+---------+              |
                            |                +-------v--------+
                    24 kHz MP3               | formant synth  |
                            |                | (resonator bank|
                  +---------v---------+      |  + CV loci)    |
                  | browser chain:    |      +-------+--------+
                  | speechSynthesis   |
                  | → translate_tts   |    16-bit PCM WAV
                  | → offline engine  |    (22050 Hz, mono)
                  +-------------------+
```

- The **neural** layer (`engine/neural.py`, optional
  `teluguvoice[neural]` extra, and `frontend/js/neural.js` in the
  browser) reaches Microsoft's keyless Edge Read-Aloud service and
  produces 24 kHz MP3. Every failure mode raises
  `NeuralEngineError`, and every caller treats that as a fallback
  signal, never an error screen: the server falls back to the offline
  engine (`engine=auto`), and the browser falls back to Web Speech API
  Telugu voices, then Google Translate TTS, then the offline engine.
- The **offline** pipeline has no network access at any stage and is
  implemented twice - in Python and in JavaScript - and the two
  implementations must agree (see
  [Cross-language consistency](#cross-language-consistency)).

## Module map

| Module | Language / tooling | Role |
| --- | --- | --- |
| `engine/` | Python (offline core stdlib-only; `neural.py` uses the optional edge-tts extra) | G2P, formant synthesis, neural layer |
| `backend/` | Python (FastAPI) | REST API (both engines); also serves the web dashboard at `/` |
| `liveserver/` | Node.js (msedge-tts) | Live deployment server: static dashboard + keyless neural proxy |
| `scripts/cli.py` | Python | Command-line interface (`--engine`, `--voice`, `--rate`) |
| `tests/` | Python (pytest) | Engine, backend, and neural-layer tests (99 tests) |
| `frontend/` | HTML/CSS/JS (ES modules, no build step) | Static dashboard; the JavaScript port of the offline engine, the neural client chain, and `frontend/test/` (node:test, 34 tests) |
| `docs/` | Markdown | Architecture, API, and deployment documentation |

## Grapheme-to-phoneme (G2P) engine

The G2P stage converts Unicode Telugu text into a linear sequence of
phones drawn from a single canonical inventory, plus a syllabification of
that sequence. It is a rule-based scanner - no machine learning, no
lookup tables built from corpora.

### Scanning model

The scanner walks the input left to right, one grapheme cluster at a time
(a base character plus any combining marks that follow it, such as matras
or the virama). Conceptually it is a small state machine; the exact code
may merge states, but the behavior is equivalent to the table below.

| State | Input | Action | Next state |
| --- | --- | --- | --- |
| Start | Independent vowel (అ, ఆ, ఇ, ఈ, ఉ, ఊ, ఎ, ఏ, ఐ, ఒ, ఓ, ఔ, ...) | Emit the vowel phone | Start |
| Start | Consonant letter (క ... హ) | Hold the consonant, pending its vowel | Consonant-pending |
| Start | Digit (Telugu ౦-౯ or ASCII 0-9) | Expand to number words and re-scan | Start |
| Start | Punctuation (।, ॥, `.` `,` `;` `:` `!` `?`) | Emit a pause phone | Start |
| Consonant-pending | Matra (ా, ి, ీ, ు, ూ, ె, ే, ై, ొ, ో, ౌ, ...) | Emit consonant + the matra's vowel (the matra overrides the inherent "a") | Start |
| Consonant-pending | Virama (్) | Emit the consonant with no vowel | Virama-pending |
| Consonant-pending | anything else | Emit consonant + inherent "a" | Start |
| Virama-pending | Consonant letter | Hold the consonant - a conjunct cluster is forming | Consonant-pending |
| Virama-pending | anything else | End the cluster; resume normal handling | Start |

### Rule details

- **Independent vowels.** Vowel letters that stand on their own map
  directly to vowel phones, including the length distinction the script
  encodes (for example ఇ vs ఈ).
- **Inherent "a".** A bare Telugu consonant letter represents a syllable
  with the inherent vowel "a". The engine always inserts it. This is a
  documented simplification: no schwa deletion is attempted, even where
  connected speech would drop the vowel, so the output stays faithful to
  the written graphemes.
- **Matras.** Vowel signs attach to a preceding consonant and replace the
  inherent "a" with their own vowel (short or long, plain or diphthongal
  as the script specifies).
- **Virama and conjunct clusters.** The virama (్) suppresses the
  inherent vowel. When a consonant follows a virama-ed consonant, the two
  form a conjunct cluster which is emitted without an intervening vowel,
  so the synthesizer renders the cluster as a single onset.
- **Anusvara assimilation.** The anusvara (ం) is not kept as an
  independent phone; it is assimilated to the following consonant as the
  matching homorganic nasal according to a fixed rule table. Where no
  assimilation rule applies, a default nasal is emitted. This is a
  documented simplification of the sandhi behavior of real Telugu.
- **Digits-to-words.** Telugu digits (౦-౯) and ASCII digits (0-9) are
  expanded into number words before regular G2P applies, so numbers are
  spoken as words rather than skipped or garbled.
- **Punctuation pauses.** The danda (।), double danda (॥), and common
  ASCII punctuation become short pause phones, giving the synthesizer
  explicit phrase boundaries instead of a monotone run-on.

### Cross-language consistency

The Python implementation (`engine/`) and the JavaScript implementation
(frontend) share **one canonical phone inventory** and must produce
**identical phone sequences** for the same input text. This is a hard
contract of the project: the dashboard running in a browser must analyze
and synthesize text exactly like the Python CLI and API do.

Practically this means any change to the inventory or to a G2P rule must
land in both implementations together, and the test suites on both sides
(the pytest suite and the node:test suite in `frontend/test/`) pin this
agreement with consistency tests over shared inputs.

## Formant synthesis

The synthesizer follows the classic source-filter model: an excitation
signal is shaped by resonant filters to produce speech-like audio.

- **Impulse train source with declination contour.** Voiced phones are
  driven by a periodic impulse train approximating the glottal source.
  The fundamental frequency follows a slowly declining declination
  contour over the utterance, which gives the output a natural pitch
  trajectory instead of a flat monotone.
- **Noise sources.** Frication (fricatives, aspiration) uses a noise
  excitation instead of the impulse train.
- **Biquad resonator bank.** The excitation passes through a bank of
  parallel second-order (biquad) resonators tuned to per-phone formant
  targets, shaping the spectral envelope that identifies each phone.
- **CV locus transitions.** Formant targets do not jump abruptly between
  consonant and vowel; they glide from the consonantal locus toward the
  vowel target across the transition, so syllables blend the way real
  articulators do.
- **LCG determinism.** Every source of randomness (noise samples,
  perturbations) is drawn from a seeded linear congruential generator.
  The same text and rate therefore always render bit-identical audio.
  This makes releases reproducible and lets the test suites rely on
  stable output.

## WAV output format

| Property | Value |
| --- | --- |
| Container | RIFF/WAVE (`.wav`) |
| Encoding | PCM, 16-bit, little-endian |
| Sample rate | 22050 Hz |
| Channels | 1 (mono) |

Duration follows from the per-phone durations, pause lengths, and the
`rate` factor (clamped to 0.5-1.5 in the API).

## Where the engine runs

| Surface | Entry point |
| --- | --- |
| CLI | `python scripts/cli.py "హలో" hello.wav` (optional `--rate`) |
| Local API | `uvicorn backend.main:app --reload` -> http://127.0.0.1:8000 |
| Browser dashboard | `frontend/` served over HTTP; synthesis runs client-side in JavaScript |

All three surfaces produce the same WAV format because they run the same
pipeline.
