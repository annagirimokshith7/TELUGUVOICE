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
| TTS endpoints | `Content-Type: audio/wav` (16-bit PCM, 22050 Hz, mono) |
| `rate` parameter | Optional. Default `1.0`. Values are clamped to the range 0.5-1.5 (not rejected). |
| Determinism | The same `text` and `rate` always return identical WAV bytes. |
| Empty or unpronounceable text | HTTP `400` |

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
  "version": "1.0.0"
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

Synthesizes speech and returns WAV audio.

Request body:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `text` | string | yes | Telugu text to speak |
| `rate` | number | no | Speaking rate. Default `1.0`. Clamped to 0.5-1.5. |

```bash
curl -s -X POST http://127.0.0.1:8000/api/tts \
  -H "Content-Type: application/json" \
  -d '{"text": "నమస్కారం", "rate": 0.8}' \
  --output namaskaram.wav
```

Response `200`: binary `audio/wav`, 16-bit PCM, 22050 Hz, mono.

Errors:

- `400` - `text` is empty, missing, or unpronounceable.
  Example body: `{"detail": "text must contain pronounceable content"}`

---

## GET /api/tts

Same behavior as `POST /api/tts`, with parameters in the query string.
Convenient for `<audio src="...">` style use.

Query parameters:

| Field | Type | Required | Description |
| --- | --- | --- | --- |
| `text` | string | yes | Telugu text to speak (URL-encoded) |
| `rate` | number | no | Speaking rate. Default `1.0`. Clamped to 0.5-1.5. |

```bash
curl --get --data-urlencode "text=తెలుగు భాష చాలా అందమైనది" \
  --data-urlencode "rate=0.8" \
  --output telugu-bhasha.wav \
  http://127.0.0.1:8000/api/tts
```

Response `200`: binary `audio/wav`, 16-bit PCM, 22050 Hz, mono.

Errors:

- `400` - `text` is missing, empty, or unpronounceable.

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
| `200` | Success | JSON or `audio/wav` per endpoint |
| `400` | Empty or unpronounceable `text` (phonemes, tts) | `{"detail": "..."}` |
| `422` | Malformed request body (standard FastAPI validation) | `{"detail": [...]}` |

All errors use the FastAPI convention of a JSON object with a `detail`
field; the exact message text is not part of the contract.
