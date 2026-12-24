# TELUGUVOICE

Offline-first Telugu text-to-speech: Telugu text in, WAV audio out - no cloud services, no API keys, no cost.

[![CI](https://github.com/annagirimokshith7/TELUGUVOICE/actions/workflows/ci.yml/badge.svg)](https://github.com/annagirimokshith7/TELUGUVOICE/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/annagirimokshith7/TELUGUVOICE)](https://github.com/annagirimokshith7/TELUGUVOICE/releases)
[![License: MIT](https://img.shields.io/github/license/annagirimokshith7/TELUGUVOICE)](LICENSE)
[![Live demo](https://img.shields.io/badge/live-demo-GitHub_Pages-2ea44f)](https://annagirimokshith7.github.io/TELUGUVOICE/)

## What is TELUGUVOICE?

TELUGUVOICE turns Telugu text into speech using a completely offline
pipeline: a rule-based grapheme-to-phoneme (G2P) engine converts the text
into a phone sequence, and a formant synthesizer renders those phones as
16-bit, 22050 Hz mono WAV audio.

The same engine ships twice, on purpose:

- **Python** (stdlib-only) - powers the CLI and the FastAPI backend.
- **JavaScript** (plain ES modules, no build step, no npm dependencies) -
  powers the static web dashboard, so synthesis runs entirely in your
  browser.

There are no paid APIs, no AI cloud services, no API keys, and no model
downloads. TELUGUVOICE is zero-cost by construction: clone the repository
and it works, online or offline.

## Features

- **Full Telugu G2P engine** - independent vowels, matras (vowel signs),
  inherent "a" insertion, virama conjunct clusters, anusvara assimilation,
  digits-to-words expansion, and punctuation pauses.
- **Formant synthesis** - a biquad resonator bank driven by an impulse-train
  source with a declination contour, noise sources for frication, and CV
  locus transitions between consonant and vowel targets.
- **Deterministic output** - all randomness comes from a seeded linear
  congruential generator (LCG), so the same text and rate always render
  bit-identical audio.
- **WAV output everywhere** - 16-bit PCM, 22050 Hz, mono, whether you use
  the CLI, the API, or the browser dashboard.
- **Three interfaces, one engine** - FastAPI local API, command line, and a
  static web dashboard with in-browser playback and download.
- **CI/CD via GitHub Actions** - test suites run on every push, releases
  with demo WAV assets are cut automatically when `VERSION` changes, and
  the dashboard deploys to GitHub Pages.
- **Cross-language consistency** - the Python and JavaScript G2P
  implementations share one canonical phone inventory and are tested to
  produce identical phone sequences.

## Quickstart

### Web dashboard (no install)

Open the deployed dashboard:

https://annagirimokshith7.github.io/TELUGUVOICE/

Type Telugu text, press synthesize, and play or download the WAV - all
inside the browser, no server involved.

To run the dashboard locally from a checkout:

```bash
cd frontend
python -m http.server 8000
```

then open http://localhost:8000. Note: the dashboard uses ES modules, so it
must be served over HTTP - opening `index.html` directly via `file://` will
not work.

### Local API

```bash
git clone https://github.com/annagirimokshith7/TELUGUVOICE.git
cd TELUGUVOICE
pip install -e ".[test]"
uvicorn backend.main:app --reload
```

The API is now at http://127.0.0.1:8000 (the same server also serves the
dashboard at `/`). Try it:

```bash
# Phoneme analysis (phones are objects: id, type, ms, syllable)
curl -s -X POST http://127.0.0.1:8000/api/phonemes \
  -H "Content-Type: application/json" \
  -d '{"text": "హలో"}'
# -> {"phones":[{"id":"h",...},{"id":"a",...},{"id":"l",...},{"id":"oo",...}],
#      "syllables":["ha","loo"],"warnings":[]}

# Synthesize speech to a WAV file (POST)
curl -s -X POST http://127.0.0.1:8000/api/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "నమస్కారం", "rate": 0.8}' \
  --output namaskaram.wav

# Synthesize speech to a WAV file (GET)
curl --get --data-urlencode "text=తెలుగు భాష చాలా అందమైనది" \
  --data-urlencode "rate=0.8" \
  --output telugu-bhasha.wav \
  http://127.0.0.1:8000/api/tts
```

Both `/api/tts` calls return `audio/wav` (16-bit PCM, 22050 Hz, mono). The
`rate` parameter is optional (default 1.0) and clamped to the 0.5-1.5
range. Empty or unpronounceable text returns HTTP 400. See
[docs/API.md](docs/API.md) for the full REST reference.

### CLI

```bash
python scripts/cli.py "హలో" hello.wav
python scripts/cli.py "మీరు ఎలా ఉన్నారు?" meeru-elaa-unnaaru.wav
python scripts/cli.py "ధన్యవాదాలు" dhanyavadalu.wav --rate 0.8
```

The CLI prints the resulting phones, syllables, and audio duration, then
writes the WAV file. Example output:

```text
TELUGUVOICE 1.0.0 — offline Telugu TTS
Text: హలో
Phones (4): h a l oo
Syllables (2): ha loo
Duration: 570 ms (0.57 s) at rate 1
WAV: hello.wav (12567 frames, 22050 Hz, mono, 16-bit, 0.570 s)
```

## Architecture overview

```text
+-------------+     +----------------+     +----------------------+     +------------------------------+
| Telugu text | --> | G2P engine    | --> | formant synthesizer  | --> | WAV audio                     |
|             |     | (rule-based)  |     | (resonator bank,     |     | (16-bit PCM, 22050 Hz, mono) |
|             |     |               |     | impulse + noise      |     |                              |
|             |     |               |     | sources, CV loci)    |     |                              |
+-------------+     +----------------+     +----------------------+     +------------------------------+
```

| Module | Contents |
| --- | --- |
| `engine/` | Pure-Python G2P and synthesis core (stdlib-only) |
| `backend/` | FastAPI application: REST API, also serves the dashboard at `/` |
| `scripts/cli.py` | Command-line interface |
| `tests/` | Python test suite (pytest) |
| `frontend/` | Static dashboard (plain HTML/CSS/JS ES modules) plus `frontend/test/` (node:test) |
| `docs/` | Architecture, API, and deployment documentation |

Full details: [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Tests

Two suites, both dependency-light:

```bash
# Python engine, backend, CLI (requires: pip install -e ".[test]")
python -m pytest -q

# Frontend JavaScript port (requires Node.js 20+, zero npm dependencies)
node --test frontend/test/smoke.test.mjs
```

Both suites run automatically in CI on every push and pull request, across
Python 3.10 and 3.12.

## Releases

Releases are cut automatically when the `VERSION` file changes on `main`.
Each release ships:

- **Demo WAV assets** rendered at build time from the exact release
  commit: `hello.wav`, `namaskaram.wav`, `dhanyavadalu.wav`, and
  `telugu-bhasha.wav`.
- **A source archive** of the release commit:
  `teluguvoice-v{VERSION}-source.zip`.

See https://github.com/annagirimokshith7/TELUGUVOICE/releases.

## Limitations

- **The voice is robotic by design.** TELUGUVOICE uses rule-based formant
  synthesis, not a neural model. There are no neural models on purpose:
  the project's constraints are zero-cost, fully offline operation, and no
  model downloads.
- **G2P is grapheme-faithful with documented simplifications.** The
  inherent "a" is always inserted after a bare consonant, even where
  connected speech would drop it, and anusvara is handled by fixed
  assimilation rules. These simplifications are documented in
  [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md).

## Roadmap

- Optional neural vocoder for higher naturalness, kept optional so the
  zero-cost, offline default stays intact.
- SSML-ish controls for rate and pitch beyond the current `rate`
  parameter.
- More languages sharing the same engine skeleton.
- PWA offline caching for the dashboard.

## License

MIT - see [LICENSE](LICENSE). Copyright (c) 2026 ANNAGIRI MOKSHITH.
