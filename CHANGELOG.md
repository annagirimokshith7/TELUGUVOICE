# Changelog

All notable changes to TELUGUVOICE are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [3.1.0] - 2026-12-25

Multilingual dashboard: the live site speaks 21 languages.

### Added

- Dashboard language picker with a curated Microsoft neural voice per
  language (21 languages, Telugu-first శ్రుతి & మోహన్), new Hindi and
  English sample chips, and voice options sent as full catalog ids.
- `engine.neural.resolve_voice` accepts full Edge catalog ids
  (`hi-IN-SwaraNeural`, `en-US-AvaMultilingualNeural`, …) and
  multilingual short names in addition to the Telugu pair — the FastAPI
  neural path is multilingual too.
- Live server (`liveserver/`): 22-voice allow-list across 21 locales;
  `/api/engines` lists every voice with its locale; unknown voices fall
  back to the Telugu default.
- Browser fallback chain generalized per language: `speechSynthesis`
  voice picked by locale prefix; Google Translate TTS fallback uses the
  chosen language's locale.

### Changed

- Version bumped to 3.1.0 across the package, live server, and dashboard.

### Verified

- 140 pytest + 25 node tests green; live-server smoke test synthesized
  real Telugu (`te-IN-MohanNeural`) and Hindi (`hi-IN-SwaraNeural`) MP3
  audio through the proxy; `zcode-site check` on the deploy stage ended
  `{"status":"live","httpStatus":200}`.

## [3.0.0] - 2026-12-25

Human-level multilingual TTS, GPU acceleration, and video dubbing.

### Added

- **Multi-engine core** (`engine/tts.py`, `engine/engines/`): one facade
  (`speak`, `speak_to_file`) with auto engine ranking, sentence
  chunking for long texts, and voice/language catalogs
  (`list_languages`, `list_engines`, `list_voices`).
- **AI4Bharat IndicF5 engine** (`indicf5`): near-human TTS for 11 Indic
  languages including Telugu (0.4B params, MIT, 24 kHz), with repo
  prompt voices and reference-audio voice cloning.
- **OmniVoice engine** (`omnivoice`): k2-fsa zero-shot TTS covering
  600+ languages with 3-25 s voice cloning and voice design.
- **Kokoro engine** (`kokoro`): Kokoro-82M premium fast tier
  (en/hi/es/fr/it/pt/ja/zh, Apache-2.0).
- **Meta MMS engine** (`mms`): local VITS checkpoints for 13 wired
  languages (1100+ available upstream), 16 kHz offline neural fallback.
- **Edge engine extended**: keyless Microsoft neural voices now cover
  21+ locales through the language registry (was Telugu-only).
- **GPU manager** (`engine/devices.py`): CUDA/MPS/CPU auto-detection,
  fp16 selection, VRAM reporting, torch-compat shims (torch >= 2.16 /
  transformers 4.x `@torch.jit.script`), cache clearing.
- **Language registry** (`engine/languages.py`): 23 languages with
  native names, scripts and Flores-200 codes for translation.
- **Translation** (`engine/translate.py`): AI4Bharat IndicTrans2 wrapper
  (en-indic / indic-en / indic-indic, 1B models, IndicProcessor).
- **Speech recognition** (`engine/asr.py`): faster-whisper wrapper.
- **Video dubbing pipeline** (`engine/dub.py`, `scripts/dub.py`):
  ffmpeg extract -> whisper ASR -> IndicTrans2 translate -> TTS ->
  time-fit (atempo) -> ducked background mix -> remux; injectable
  ASR/translate/TTS hooks; real-ffmpeg integration test.
- **API v3**: `GET /api/languages`, `GET /api/voices`, `GET /api/catalog`,
  `GET /api/gpu`, `POST /api/speak` (multilingual + cloning), and async
  video dubbing (`POST /api/dub`, `GET /api/dub/{id}`, `.../file`).
- **CLI**: `--language/--engine/--voice/--ref-audio/--ref-text`,
  `--list-languages/--list-engines/--list-voices`, plus `scripts/dub.py`,
  `scripts/doctor.py`, `scripts/smoke_neural.py`, `scripts/make_samples.py`.
- **Docs**: `docs/RESEARCH.md` (model survey with sources), `docs/GPU.md`
  (RTX 4050 setup + VRAM budgeting), `samples/README.md`.
- **Tests**: 37 new tests (languages, devices, registry, facade
  chunking, dub timing + real-ffmpeg dub, v3 API) — suite now 136.

### Changed

- Engine auto-selection: Indic languages prefer IndicF5, others prefer
  OmniVoice; Edge and the offline formant core remain fallbacks.
- `engine/__init__.py` re-exports the v3 facade (`speak`, catalogs,
  `gpu_report`); v1 exports and the formant API are unchanged.

### Notes

- Model weights carry their upstream licenses (IndicF5 MIT; OmniVoice
  code Apache-2.0 / weights CC-BY-NC; Kokoro Apache-2.0; MMS CC-BY-NC).

[3.0.0]: https://github.com/annagirimokshith7/TELUGUVOICE/releases/tag/v3.0.0

## [2.0.0] - 2026-12-24

Neural voices: human-level Telugu speech, zero API keys.

### Added

- Neural engine (`engine/neural.py`): human-sounding Microsoft Telugu
  voices `te-IN-ShrutiNeural` (శ్రుతి, female) and `te-IN-MohanNeural`
  (మోహన్, male) via the keyless Edge Read-Aloud service (optional
  `teluguvoice[neural]` extra). Output is 24 kHz mono MP3.
- Engine selection everywhere: `POST/GET /api/tts` accept `engine`
  (`neural` | `offline` | `auto`) and `voice` (`shruti` | `mohan`);
  `auto` synthesizes neural first and falls back to the offline engine
  automatically. Neural failures return HTTP 503.
- `GET /api/engines` catalogue: available engines and neural voices.
- CLI flags `--engine` and `--voice`: neural MP3 output, with `auto`
  falling back to the offline WAV engine with a note.
- Browser fallback chain (`frontend/js/neural.js`): backend neural
  proxy → Web Speech API Telugu voice (Edge exposes the neural
  "Online (Natural)" voices to pages) → Google Translate TTS streaming
  (200-char cap, enabled by the no-referrer meta tag) → offline formant
  engine. The dashboard defaults to neural with an engine/voice picker,
  renders MP3 waveforms via Web Audio, and switches the download file
  name by format.
- Live server (`liveserver/`): Node.js server (static dashboard +
  `POST /api/tts` neural proxy via `msedge-tts`, no API keys) for
  keyless neural synthesis on static hosting.
- Tests: 21 new Python tests (rate mapping, voice resolution, mocked
  synthesis streams, engine fallback, MP3 responses, 503/400 paths)
  and 9 new node:test cases for the neural client chain. Suites now:
  99 Python, 34 JavaScript.

### Changed

- Default offline WAV behavior of `POST /api/tts` is unchanged and
  byte-compatible (engine defaults to `offline` server-side); the
  dashboard UI now defaults to neural.

[2.0.0]: https://github.com/annagirimokshith7/TELUGUVOICE/releases/tag/v2.0.0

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
