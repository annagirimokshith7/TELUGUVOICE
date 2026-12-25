# GPU setup — RTX 4050 laptop (and any CUDA machine)

TELUGUVOICE v3 auto-detects your GPU: CUDA → MPS → CPU, fp16 on
accelerated devices (see `engine/devices.py`). Nothing below is
mandatory — the builtin engine always works — but this is how you get
near-human voices on your laptop.

## 1. Install PyTorch with CUDA

RTX 4050 is Ada Lovelace (sm_89); any CUDA 12.x build of torch works.

```bash
# pick the latest per https://pytorch.org/get-started/locally/
pip install torch torchaudio --index-url https://download.pytorch.org/whl/cu128
```

Verify:

```bash
python scripts/doctor.py   # gpu.device should say "cuda", dtype "float16"
```

## 2. Install engine extras

```bash
pip install -e ".[gpu,mms]"                     # IndicF5 + MMS engines
pip install -e ".[kokoro]"                      # Kokoro-82M premium tier
pip install -e ".[omnivoice]"                   # OmniVoice 600+ languages
pip install -e ".[dub]"                         # faster-whisper for dubbing
pip install -e ".[translate]"                   # IndicTrans2 deps
pip install git+https://github.com/AI4Bharat/IndicTransToolkit.git
```

Models download automatically from Hugging Face on first use (cached in
`~/.cache/huggingface`):

| Model | Size | VRAM (fp16) | Used for |
| --- | --- | --- | --- |
| `ai4bharat/IndicF5` | ~0.9 GB | ~1 GB | near-human Telugu + 10 Indic languages |
| `k2-fsa/OmniVoice` | ~1–2 GB | ~2 GB | 600+ languages, voice cloning |
| `facebook/mms-tts-tel` (+1 per language) | ~150 MB each | ~0.3 GB | offline neural fallback |
| `hexgrad/Kokoro-82M` | ~160 MB | ~0.3 GB | fast premium en/hi/es/fr/... |
| `ai4bharat/indictrans2-en-indic-1B` | ~2.6 GB | ~2.2 GB (int8 ~1.1) | dubbing translation |
| faster-whisper `small` | ~460 MB | ~0.5 GB (int8 on CPU) | dubbing transcription |

### Gated model note: IndicF5

`ai4bharat/IndicF5` is a **gated** Hugging Face repository. One-time
setup: open <https://huggingface.co/ai4bharat/IndicF5> in a browser,
accept the model terms with a free account, then on your machine:

```bash
pip install -U huggingface_hub
huggingface-cli login          # or: export HF_TOKEN=hf_...
python scripts/cli.py "హలో" hello.wav --engine indicf5
```

Without a token the auto chain transparently falls back to
`mms` → `edge` → `builtin`, so audio is always produced.

## 3. Running on 6 GB VRAM

- Engines load lazily and stay cached; `engine.unload()` on the engine
  classes (or a process restart) frees VRAM between heavy tasks.
- Dubbing chains whisper + IndicTrans2 + TTS: on a 6 GB card prefer
  `--asr-model small` (default) and let translation finish before the
  first TTS call (the pipeline already does this sequentially).
- fp16 is selected automatically on CUDA; CPU runs fp32.
- `GET /api/gpu` reports live VRAM via `engine.devices.describe()`.

## 4. Smoke tests

```bash
python scripts/smoke_neural.py     # real Telugu synthesis through MMS
python scripts/make_samples.py     # neural vs offline A/B files
python scripts/cli.py "హలో" hello.wav --engine indicf5
python scripts/dub.py clip.mp4 --lang te --out dubbed.mp4
```

## 5. Troubleshooting

- **torch.jit errors on transformers 4.x + torch ≥ 2.16**: handled
  automatically by `engine.devices.prepare_torch()` (pass-through shim).
- **CUDA out of memory**: unload engines (`engine.engines.mms.ENGINE.unload()`)
  or use `--engine mms` (smallest footprint).
- **First synthesis is slow**: that is the model download; subsequent
  calls are cached. `HF_HUB_ENABLE_HF_TRANSFER=1` speeds downloads.
