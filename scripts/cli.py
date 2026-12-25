#!/usr/bin/env python3
"""TELUGUVOICE command-line synthesizer (v3: multilingual, GPU-aware).

Usage::

    # Auto engine: IndicF5 -> OmniVoice -> MMS -> Edge -> builtin
    python scripts/cli.py "నమస్కారం" hello.wav
    python scripts/cli.py --language hi --engine kokoro "नमस्ते दोस्तों" hello.wav
    python scripts/cli.py --engine omnivoice --ref-audio me.wav --ref-text "..." "మీరు ఎలా ఉన్నారు?" me.wav

    # Voice Studio inspection
    python scripts/cli.py --list-languages
    python scripts/cli.py --list-engines
    python scripts/cli.py --list-voices te

Exit codes: 0 on success, 1 on error.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from engine import VERSION, to_phones  # noqa: E402
from engine import tts as engine_tts  # noqa: E402
from engine.wav import validate_wav  # noqa: E402


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="teluguvoice",
        description="Multilingual neural TTS (GPU-accelerated) with an offline fallback.",
    )
    parser.add_argument("text", nargs="?", help="text to synthesize")
    parser.add_argument("output", nargs="?", default=None, help="output audio path")
    parser.add_argument("--language", default="te", help="language code (te/hi/ta/en/...)")
    parser.add_argument(
        "--engine",
        default="auto",
        help="builtin | edge | mms | kokoro | indicf5 | omnivoice | auto (default)",
    )
    parser.add_argument("--voice", default=None, help="voice id within the engine")
    parser.add_argument("--rate", type=float, default=1.0, help="speed multiplier 0.5-1.5")
    parser.add_argument("--ref-audio", default=None, help="5-10 s reference clip for cloning")
    parser.add_argument("--ref-text", default=None, help="transcript of the reference clip")
    parser.add_argument("--strict", action="store_true", help="no engine fallback")
    parser.add_argument("--list-languages", action="store_true", help="print languages and engines")
    parser.add_argument("--list-engines", action="store_true", help="print engine catalogue")
    parser.add_argument("--list-voices", nargs="?", const="te", default=None, metavar="LANG")
    return parser.parse_args(argv)


def _run_lists(args: argparse.Namespace) -> int:
    if args.list_languages:
        print(json.dumps(engine_tts.list_languages(), indent=2, ensure_ascii=False))
        return 0
    if args.list_engines:
        print(json.dumps(engine_tts.list_engines(), indent=2, ensure_ascii=False))
        print(json.dumps(engine_tts.gpu_report(), indent=2, ensure_ascii=False))
        return 0
    if args.list_voices is not None:
        print(json.dumps(engine_tts.list_voices(language=args.list_voices), indent=2, ensure_ascii=False))
        return 0
    return 1


def main(argv: list[str] | None = None) -> int:
    """Run the CLI; return the process exit code."""
    args = _parse_args(argv)
    if args.list_languages or args.list_engines or args.list_voices is not None:
        return _run_lists(args)

    if not args.text or not args.text.strip():
        print("error: text must contain pronounceable content", file=sys.stderr)
        return 1
    if not args.output:
        print("error: an output path is required (e.g. hello.wav)", file=sys.stderr)
        return 1

    phones, _warnings = to_phones(args.text) if args.language.lower().startswith(("te", "tel")) else ([], [])
    if phones and all(phone["type"] == "pause" for phone in phones):
        print("error: text must contain pronounceable content", file=sys.stderr)
        return 1

    print(f"TELUGUVOICE {VERSION} — {args.language} · engine {args.engine}")
    try:
        result = engine_tts.speak(
            args.text,
            language=args.language,
            engine=None if args.engine == "auto" else args.engine,
            voice=args.voice,
            rate=args.rate,
            ref_audio=args.ref_audio,
            ref_text=args.ref_text,
            strict=args.strict,
        )
    except Exception as error:
        print(f"error: synthesis failed: {error}", file=sys.stderr)
        return 1

    target = Path(args.output)
    if target.suffix.lower() != f".{result.extension}":
        target = target.with_suffix(f".{result.extension}")
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(result.audio)
    print(f"Engine: {result.engine} · voice {result.voice} · {result.sample_rate} Hz · {result.fmt}")
    if result.meta.get("chunks"):
        print(f"Chunks: {result.meta['chunks']}")
    if result.fmt == "wav":
        info = validate_wav(result.audio)
        print(
            "WAV: {} ({} frames, {} Hz, mono, 16-bit, {:.3f} s)".format(
                target, info["frames"], info["sample_rate"], info["duration"]
            )
        )
    else:
        print(f"MP3: {target} ({len(result.audio)} bytes)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
