# TELUGUVOICE research: human-level TTS, multilingual voices, dubbing

Findings from the v3.0.0 research sweep (December 2026). Every claim
carries its source. The decision matrix at the bottom is what the engine
layer actually implements.

## 1. The model you half-remembered: "OmniVoice" is real

**k2-fsa/OmniVoice** — massively multilingual zero-shot TTS:

- **646 languages** (broadest coverage of any zero-shot TTS), zero-shot
  voice cloning from a 3–25 s reference, plus text-described Voice Design.
- Diffusion-language-model architecture; RTF ≈ 0.025 (40× real-time on
  datacenter GPUs); 24 kHz output; fp16 CUDA; also runs on Apple
  Silicon and CPU.
- Install: `pip install omnivoice`; model `k2-fsa/OmniVoice` on HF.
- License: **code Apache-2.0, pretrained weights CC-BY-NC** (personal and
  research use fine; commercial use needs a different model).
- Independent 24-language benchmark cited by the project: 2.85 % WER vs
  ElevenLabs' 10.95 %, speaker similarity 0.830 vs 0.655.

Sources: <https://github.com/k2-fsa/OmniVoice>,
<https://huggingface.co/k2-fsa/OmniVoice>, <https://omnivoice.app>

**Integrated as the `omnivoice` engine** (multilingual flagship + cloning).

## 2. AI4Bharat stack (all verified, all open)

| Model | What it is | Telugu | License | Notes |
| --- | --- | --- | --- | --- |
| **IndicF5** (`ai4bharat/IndicF5`) | Near-human polyglot TTS, 0.4B params, trained on 1417 h (Rasa, IndicTTS, LIMMITS, IndicVoices-R) | Yes (11 Indic languages) | MIT | 24 kHz; takes `ref_audio_path` + `ref_text` → voice continuity/cloning; **gated repo** — free HF account + terms acceptance + `HF_TOKEN` required (auto chain falls back gracefully without it) |
| **Indic Parler-TTS** (`ai4bharat/indic-parler-tts`) | Expressive description-controlled TTS, 23 Indian languages | Yes | Apache-2.0 | 4.2 GB VRAM fp32 / ~0.5 GB INT4; roadmap item in this repo |
| **IndicTrans2** (`ai4bharat/indictrans2-{en-indic,indic-en,indic-indic}-1B`) | Translation across 22 scheduled Indic languages + English | Yes | MIT (checkpoints) | Powers the dubbing translator |
| **IndicVoices / IndicVoices-R** | 23k+ hours spontaneous/read speech datasets | Yes | CC-BY | Training corpus behind IndicF5 |
| **Chitralekha** (`AI4Bharat/Chitralekha`) | Open-source video transcreation platform (ASR + translation + TTS voice-over) | Yes | open source | The architecture our dubbing pipeline re-implements locally |

Sources: <https://huggingface.co/ai4bharat/IndicF5>,
<https://ai4bharat.iitm.ac.in/areas/model/TTS/IndicF5>,
<https://ai4bharat.iitm.ac.in/areas/model/TTS/Indic%20Parler%20TTS>,
<https://github.com/AI4Bharat/IndicTrans2>,
<https://github.com/AI4Bharat/Chitralekha>

**Integrated**: `indicf5` engine (Telugu flagship) + `engine/translate.py`
(IndicTrans2) + `engine/dub.py` (Chitralekha-style pipeline).

## 3. "narco AI" → Narakeet (commercial, closed)

Phonetic match for "narco AI": **Narakeet** — a commercial TTS/video
narration SaaS with Telugu voices (20 free files, then paid plans; API
requires an account). Not adoptable locally; its ease-of-use is what our
CLI + API mirror.

Source: <https://www.narakeet.com/languages/telugu-text-to-speech>

Other candidates checked and ruled out: **Kokoro-82M** (open, but a
model not a SaaS; integrated separately below), Bark, Nari Labs.

## 4. Additional engines integrated

- **Kokoro-82M** (`hexgrad/Kokoro-82M`) — 82M params, Apache-2.0,
  8 languages v1.0 (English, Hindi, Spanish, French, Italian,
  Portuguese, Japanese, Chinese), 54 voices, exceptional quality per
  parameter. Integrated as the fast premium tier (`kokoro` engine) for
  non-Telugu languages. Sources: <https://huggingface.co/hexgrad/Kokoro-82M>,
  <https://github.com/hexgrad/kokoro>
- **Meta MMS-TTS** (`facebook/mms-tts-tel` + 1100 more) — one VITS
  checkpoint per language, three-line transformers inference, ~75M
  params, 16 kHz. Integrated as `mms`: the lightest offline neural
  engine and the bridge tier before IndicF5 is downloaded.
  Source: <https://huggingface.co/facebook/mms-tts-tel>
- **Microsoft Edge neural voices** (existing v2 `edge` engine) — keyless
  cloud, Telugu `te-IN-ShrutiNeural`/`te-IN-MohanNeural`, now extended to
  21+ locales via the language registry.

## 5. Sarvam AI: API-first, no open TTS weights

Sarvam's speech stack (**Bulbul v3 / v4 Flash**) is API-only: ₹100 free
credits on signup, Bulbul V4 Flash ₹2 per 1000 chars, 11 Indian
languages, 200+ persona voices, 8–48 kHz output. No open TTS weights and
no keyless GitHub path — the "no-account dubbing repo" you remembered is
**Chitralekha** (AI4Bharat) or **SoniTranslate**, not Sarvam. A Sarvam
cloud engine can be added later behind `SARVAM_API_KEY` (roadmap).

Sources: <https://www.sarvam.ai/api-pricing>, <https://docs.sarvam.ai>,
<https://www.sarvam.ai/apis/text-to-speech>

## 6. Video dubbing repos you saw

- **AI4Bharat/Chitralekha** — open-source video transcreation (subtitle
  + translation + voice-over) built on IndicASR/IndicTrans/IndicTTS.
  Matches "no account, directly dubbed a video" (self-hosted).
- **R3gm/SoniTranslate** — Gradio video translator/dubber (Whisper +
  translation + RVC voices). Runs keyless on HF Spaces.

Sources: <https://github.com/AI4Bharat/Chitralekha>,
<https://github.com/R3gm/SoniTranslate>

**Implemented natively** as `engine/dub.py` + `scripts/dub.py` +
`POST /api/dub`: ffmpeg extract → faster-whisper ASR → IndicTrans2 →
TTS → time-fit → ducked mix → remux. Fully local, no accounts.

## 7. Voice Studio-class products

ElevenLabs Studio, Murf, PlayHT and friends are closed SaaS editing
suites (voice picking, cloning, multi-speaker projects). TELUGUVOICE's
equivalent is built in: `--list-languages/--list-engines/--list-voices`
CLI inspection, `GET /api/catalog` + `GET /api/voices` + `POST /api/speak`
for UIs, and `scripts/make_samples.py` for A/B shoots. A hosted-studio UI
is roadmap.

## 8. Why the old voice sounded robotic (and what changed)

The v1/v2 default was a hand-built formant synthesizer — correct phones,
but fixed 135→95 Hz declination, rigid durations, zero prosody learning.
v3 routes through real neural models (IndicF5 / OmniVoice / MMS / Kokoro)
that learned prosody from hundreds of hours of speech; the formant core
stays as the instant offline fallback. `samples/te-offline-robotic.wav`
vs `samples/te-neural-shruti.wav` is the A/B demonstration.

## 9. Decision matrix (what `engine=auto` picks)

| Situation | Winner | Why |
| --- | --- | --- |
| Indic language, torch installed | `indicf5` | Near-human, MIT, Indic-native training data |
| Any language, torch + omnivoice | `omnivoice` | 646 languages + cloning (CC-BY-NC weights) |
| Any language, transformers only | `mms` | 1100+ languages, ~75M params, CPU-friendly |
| Network available, no torch | `edge` | Keyless neural cloud, 21+ locales |
| Nothing above | `builtin` (te only) | Always available, deterministic |

## 10. Roadmap

- Indic Parler-TTS engine (expressive description control).
- Sarvam Bulbul cloud engine behind `SARVAM_API_KEY`.
- OmniVoice voice-design frontend + Bhashini service IDs.
- Web dashboard v3 (language/voice pickers, dubbing job UI).
