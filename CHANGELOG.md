# Changelog

All notable changes to TELUGUVOICE are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-24

Initial public release.

### Added

- Full Telugu grapheme-to-phoneme (G2P) engine: independent vowels, matras
  (vowel signs), inherent "a" insertion, virama conjunct clusters, anusvara
  assimilation, digits-to-words expansion, and punctuation pauses.
- Formant synthesizer: biquad resonator bank, impulse-train source with a
  declination contour, noise sources, CV locus transitions, and a seeded LCG
  for fully deterministic output; renders 16-bit, 22050 Hz mono WAV.
- FastAPI backend with `GET /api/health`, `POST /api/phonemes`,
  `POST /api/tts`, `GET /api/tts`, and `GET /api/samples`; the same server
  also serves the web dashboard at `/`.
- Static web dashboard (plain HTML/CSS/JS ES modules, no build step, no npm
  dependencies) that synthesizes and plays/downloads WAV entirely in-browser
  using the JavaScript port of the engine.
- Command-line interface: `python scripts/cli.py "హలో" hello.wav` with an
  optional `--rate` flag; prints phones, syllables, and duration.
- Test suites: pytest for the Python side (`python -m pytest -q`) and
  node:test for the frontend port
  (`node --test frontend/test/smoke.test.mjs`, zero dependencies),
  including cross-language consistency checks between the Python and
  JavaScript G2P implementations.
- CI/CD via GitHub Actions: continuous integration on every push and pull
  request; automatic GitHub Releases with demo WAV assets and a source
  archive when `VERSION` changes; automatic deployment of the dashboard to
  GitHub Pages.

[1.0.0]: https://github.com/annagirimokshith7/TELUGUVOICE/releases/tag/v1.0.0
