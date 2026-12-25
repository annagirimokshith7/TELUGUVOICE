# TELUGUVOICE REST API

## Running the server

```bash
pip install -e ".[test]"
uvicorn backend.main:app --reload
```

Base URL: `http://127.0.0.1:8000`

The same server also serves the web dashboard at the root path (`/`).

CORS is open to all origins (`Access-Control-Allow-Origin: *`), so the
endpoints can be called from any web page or local tool.

## Conventions

| Aspect | Behavior |
| --- | --- |
| JSON endpoints | `Content-Type: application/json` |
| TTS endpoints | `audio/wav` (16-bit PCM, 22050 Hz, mono) for the offline engine; `audio/mpeg` (24 kHz, mono) for the neural engine |
| `engine` parameter | Optional. `offline` (default) \| `neural` \| `auto`. `auto` tries neural first and silently falls back to the offline engine. Unknown values are HTTP 400. |
| `voice` parameter | Optional for the neural engine. `shruti` (female, default) \| `mohan` (male). Ignored by the offline engine. |
| `rate` parameter | Optional. Default `1.0`. Values are clamped to the range 0.5-1.5 (not rejected). |
| Determinism | The offline engine returns identical WAV bytes for the same `text` and `rate`. Neural MP3s are produced by a remote service and are not byte-stable. |
| Empty or unpronounceable text | HTTP `400` |
| Neural service unavailable | HTTP `503` (only when `engine=neural` is requested explicitly) |

---

## GET /api/health

Liveness check. Takes no parameters.

```bash
curl -s http://127.0.0.1:8000/api/health
```

Response `200`:

```json
{
  "status": "ok",
  "service": "teluguvoice",
  "version": "3.1.0"
}
```

---

## GET /api/engines

Lists the synthesis engines and neural voices. The `neural` engine
reports `available: false` when the optional `edge-tts` dependency is
not installed.

```bash
curl -s http://127.0.0.1:8000/api/engines
```

Response `200`:

```json
{
  "engines": [
    { "id": "neural", "label": "Microsoft neural voices (edge-tts)",
      "available": true, "needs_network": true },
    { "id": "offline", "label": "Offline formant synthesizer",
      "available": true, "needs_network": false }
  ],
  "voices": [
    { "id": "shruti", "catalog": "te-IN-ShrutiNeural", "lang": "te-IN" },
    { "id": "mohan", "catalog": "te-IN-MohanNeural", "lang": "te-IN" }
  ]
}
```

---

## POST /api/phonemes

Converts Telugu text into its phone sequence and syllables without
synthesizing audio.

Request body:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `text` | string | yes | Telugu text to analyze |

```bash
curl -s -X POST http://127.0.0.1:8000/api/phonemes \
  -H "Content-Type: application/json" \
  -d '{"text": "హలో"}'
```

Response `200`:

```json
{
  "phones": [
    { "id": "h", "type": "consonant", "ms": 90, "syllable": 0 },
    { "id": "a", "type": "vowel", "ms": 140, "syllable": 0 },
    { "id": "l", "type": "consonant", "ms": 90, "syllable": 1 },
    { "id": "oo", "type": "vowel", "ms": 250, "syllable": 1 }
  ],
  "syllables": ["ha", "loo"],
  "warnings": []
}
```

Each phone is an object with the canonical phone `id`, its `type`
(`vowel` | `consonant` | `pause`), the base duration `ms`, and the
`syllable` index (or `null` for pauses). `syllables` is the syllabified
grouping of the same sequence; `warnings` lists skipped or substituted
characters.

Errors:

- `400` - `text` is empty, missing, or contains no pronounceable content.
  Example body: `{"detail": "text must contain pronounceable content"}`

---

## POST /api/tts

Synthesizes speech and returns audio; the engine picks the format.

Request body:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `text` | string | yes | Telugu text to speak |
| `rate` | number | no | Speaking rate. Default `1.0`. Clamped to 0.5-1.5. |
| `engine` | string | no | `offline` (default) \| `neural` \| `auto` |
| `voice` | string | no | Neural voice: `shruti` (default) \| `mohan` |

```bash
# Offline formant engine (WAV)
curl -s -X POST http://127.0.0.1:8000/api/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "నమస్కారం", "rate": 0.8}' \
  --output namaskaram.wav

# Neural engine (MP3)
curl -s -X POST http://127.0.0.1:8000/api/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "నమస్కారం", "engine": "neural", "voice": "mohan"}' \
  --output namaskaram.mp3
```

Response `200`: binary `audio/wav` (offline) or `audio/mpeg` (neural).

Errors:

- `400` - `text` is empty, missing, or unpronounceable, or `engine` is
  not one of `auto`, `neural`, `offline`.
  Example body: `{"detail": "text must contain pronounceable content"}`
- `503` - `engine` is `neural` and the neural service is unreachable
  (use `engine: "auto"` for silent fallback to the offline WAV engine).

---

## GET /api/tts

Same behavior as `POST /api/tts`, with parameters in the query string.
Convenient for `<audio src="...">` style use.

Query parameters:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `text` | string | yes | Telugu text to speak (URL-encoded) |
| `rate` | number | no | Speaking rate. Default `1.0`. Clamped to 0.5-1.5. |
| `engine` | string | no | `offline` (default) \| `neural` \| `auto` |
| `voice` | string | no | Neural voice: `shruti` (default) \| `mohan` |

```bash
curl --get --data-urlencode "text=తెలుగు భాష చాలా అందమైనది" \
  --data-urlencode "rate=0.8" \
  --output telugu-bhasha.wav \
  http://127.0.0.1:8000/api/tts
```

Response `200`: binary `audio/wav` (offline) or `audio/mpeg` (neural).

Errors:

- `400` - `text` is missing, empty, or unpronounceable, or `engine` is unknown.
- `503` - `engine=neural` and the neural service is unreachable.

---

## GET /api/samples

Returns the demo sample texts used by the dashboard's sample picker. Takes
no parameters.

```bash
curl -s http://127.0.0.1:8000/api/samples
```

Response `200`:

```json
{
  "samples": [
    { "text": "హలో", "roman": "halō", "meaning_en": "Hello" },
    { "text": "నమస్కారం", "roman": "namaskāraṃ", "meaning_en": "Greetings" },
    { "text": "ధన్యవాదాలు", "roman": "dhanyavādālu", "meaning_en": "Thank you" },
    { "text": "మీరు ఎలా ఉన్నారు?", "roman": "mīru elā unnāru?", "meaning_en": "How are you?" },
    { "text": "తెలుగు భాష చాలా అందమైనది", "roman": "telugu bhāṣa chālā andamainadi", "meaning_en": "The Telugu language is very beautiful" }
  ]
}
```

---

## Error summary

| Status | When | Body |
| --- | --- | --- |
| `200` | Success | JSON or `audio/wav` / `audio/mpeg` per endpoint |
| `400` | Empty or unpronounceable `text`; unknown `engine` | `{"detail": "..."}` |
| `422` | Malformed request body (standard FastAPI validation) | `{"detail": [...]}` |
| `503` | `engine=neural` requested explicitly and the service is down | `{"detail": "..."}` |

All errors use the FastAPI convention of a JSON object with a `detail`
field; the exact message text is not part of the contract.
