# TELUGUVOICE

Human-sounding, multilingual, GPU-accelerated text-to-speech — Telugu
first, 600+ languages reachable — with a 100%-offline fallback engine, a
local video-dubbing pipeline, and zero mandatory API keys or accounts.

[![CI](https://github.com/annagirimokshith7/TELUGUVOICE/actions/workflows/ci.yml/badge.svg)](https://github.com/annagirimokshith7/TELUGUVOICE/actions/workflows/ci.yml)
[![Release](https://img.shields.io/github/v/release/annagirimokshith7/TELUGUVOICE)](https://github.com/annagirimokshith7/TELUGUVOICE/releases)
[![License: MIT](https://img.shields.io/github/license/annagirimokshith7/TELUGUVOICE)](LICENSE)
[![Live demo](https://img.shields.io/badge/live-demo-GitHub_Pages-2ea44f)](https://annagirimokshith7.github.io/TELUGUVOICE/)

## What is TELUGUVOICE?

v3 is a multi-engine speech platform. One call — `engine.speak(text,
language=...)` — routes your text to the best available backend and
always produces audio:

| Engine | Quality | Where it runs | Languages | Needs |
| --- | --- | --- | --- | --- |
| `indicf5` — AI4Bharat IndicF5 | Near-human | Local, GPU (RTX 4050-class) | 11 Indic incl. Telugu | torch (+ voice-clone reference) |
| `omnivoice` — k2-fsa OmniVoice | Near-human + cloning | Local, GPU | 600+ | `pip install omnivoice` |
| `kokoro` — Kokoro-82M | Premium, fast | Local, CPU/GPU | en/hi/es/fr/it/pt/ja/zh | `pip install kokoro` |
| `mms` — Meta MMS-TTS | Natural | Local, CPU/GPU | 1100+ (13 wired) | torch + transformers |
| `edge` — Microsoft neural voices | Natural | Cloud, keyless | 21+ wired | `pip install edge-tts` |
| `builtin` — formant synthesizer | Robotic by design | Local, pure stdlib | Telugu | nothing |

Auto mode picks `indicf5` first for Indic languages, `omnivoice` for the
rest, then falls down the table — the builtin engine is the final
fallback, so audio is guaranteed even fully offline.

Research behind these choices (OmniVoice, IndicF5, Sarvam, Narakeet,
Chitralekha, dubbing repos): [docs/RESEARCH.md](docs/RESEARCH.md).

## Quickstart

### Windows — one click (recommended)

Download [TeluguVoice-OneClick.bat](TeluguVoice-OneClick.bat), put it
anywhere (the Desktop is fine) and double-click it. The file does
everything by itself: installs Git and Python if they are missing,
downloads the latest code from this repo into `C:\Users\<you>\TeluguVoice`,
creates a private Python environment, installs the dependencies (with CUDA
PyTorch automatically when an NVIDIA GPU is detected), starts the server
and opens the dashboard at <http://localhost:8000>. Run the same file again
any time — it updates the code from GitHub before starting, so every fix
lands with one double-click. If anything fails, the window stays open and
the log file (`TeluguVoice-last-run.txt` in your user folder) opens in
Notepad — send it back to the assistant and a fix will be pushed to GitHub.

Advanced modes (run from a terminal):
`TeluguVoice-OneClick.bat repair` wipes the Python environment and
reinstalls everything; `TeluguVoice-OneClick.bat core` skips the large
AI model extras for a fast minimal start.

### CLI

```bash
git clone https://github.com/annagirimokshith7/TELUGUVOICE.git
cd TELUGUVOICE
pip install -e ".[neural]"          # keyless cloud voices
python scripts/cli.py "నమస్కారం" hello.wav                 # auto engine
python scripts/cli.py --language hi "नमस्ते दोस्तों" hello.wav
python scripts/cli.py --list-engines                     # voice studio view
python scripts/cli.py --list-voices te
```

### GPU near-human voices (RTX 4050)

```bash
pip install torch --index-url https://download.pytorch.org/whl/cu128
pip install -e ".[gpu,mms]"
python scripts/doctor.py                             # verify CUDA + VRAM
python scripts/cli.py "తెలుగు భాష చాలా అందమైనది" hello.wav --engine indicf5
# clone any voice from a 5-10 s clip:
python scripts/cli.py --engine indicf5 --ref-audio me.wav --ref-text "..." "మీరు ఎలా ఉన్నారు?" me.wav
```

Full setup and VRAM budgeting: [docs/GPU.md](docs/GPU.md).

### Video dubbing ("dub, not Dubai")

```bash
pip install -e ".[gpu,mms,translate,dub]"
pip install git+https://github.com/AI4Bharat/IndicTransToolkit.git
python scripts/dub.py input.mp4 --lang te --out dubbed.mp4
```

Pipeline: ffmpeg extract → faster-whisper ASR → IndicTrans2 translation →
neural TTS → time-fit → ducked background mix → remux. Fully local.

### Local API

```bash
uvicorn backend.main:app --reload
```

```bash
curl -s http://127.0.0.1:8000/api/languages          # language registry
curl -s "http://127.0.0.1:8000/api/voices?language=te"
curl -s -X POST http://127.0.0.1:8000/api/speak \
  -H "Content-Type: application/json" \
  -d '{"text": "నమస్కారం", "language": "te", "engine": "auto"}' \
  --output hello.wav
curl -s -X POST http://127.0.0.1:8000/api/dub -F video=@clip.mp4 -F target_lang=te
```

v1 endpoints (`/api/tts`, `/api/phonemes`, `/api/engines`) are unchanged;
see [docs/API.md](docs/API.md).

### Web dashboard

```bash
cd frontend && python -m http.server 8000    # http://localhost:8000
```

Live deployments: <https://teluguvoice-ecxy.zai-ai.site> ·
<https://annagirimokshith7.github.io/TELUGUVOICE/>

## Architecture

```text
                      +----------------------------+
  text + language --> | engine.tts  (auto router)  |
                      +-------------+--------------+
              Indic |            | non-Indic
   +----------------+-----+   +--+--------------+
   | indicf5 (IndicF5, GPU)|   | omnivoice (GPU)|
   | omnivoice (GPU)       |   | kokoro (local) |
   | mms (VITS, local)     |   | edge (cloud)   |
   | edge (cloud)          |   +----------------+
   | builtin (formant, te) |
   +-----------------------+
        all paths -> 16-bit WAV (or MP3 for edge) -> API/CLI/files
```

| Module | Contents |
| --- | --- |
| `engine/tts.py` | multilingual facade: auto selection, chunking, catalogs |
| `engine/engines/` | builtin, edge, mms, kokoro, indicf5, omnivoice |
| `engine/devices.py` | CUDA/MPS/CPU detection, fp16, VRAM reporting |
| `engine/languages.py` | language registry (23 languages, Flores codes) |
| `engine/translate.py` | IndicTrans2 wrapper (22 Indic languages) |
| `engine/asr.py` | faster-whisper transcription |
| `engine/dub.py` | video dubbing pipeline (ffmpeg-based) |
| `engine/synth.py` + `engine/telugu.py` | deterministic offline Telugu core |
| `backend/` | FastAPI: v1 contract + /api/speak, /api/dub, /api/catalog |
| `scripts/` | cli, dub, doctor, smoke_neural, make_samples |
| `tests/` | 136 tests incl. a real-ffmpeg dub integration test |

## Tests

```bash
python -m pytest -q                      # 136 tests (99 legacy + 37 v3)
node --test frontend/test/smoke.test.mjs # frontend suite
```

Neural-model tests are dependency-gated; the suite is green with or
without torch installed.

## License & model licenses

Code: MIT. Model weights keep their own licenses — IndicF5 MIT, Indic
Parler-TTS Apache-2.0, Kokoro Apache-2.0, MMS CC-BY-NC, OmniVoice code
Apache-2.0 / weights CC-BY-NC. Personal and research use is clear for
every bundled engine; check [docs/RESEARCH.md](docs/RESEARCH.md) before
commercial deployments.

## Roadmap

- Indic Parler-TTS engine (23 languages, expressive control).
- Sarvam Bulbul cloud engine behind `SARVAM_API_KEY`.
- OmniVoice voice-design UI + Bhashini service integration.
- Dashboard v3: language/voice pickers, dubbing job view.
