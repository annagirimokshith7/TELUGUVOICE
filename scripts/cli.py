#!/usr/bin/env python3
"""TELUGUVOICE command-line synthesizer.

Usage::

    python scripts/cli.py "హలో" hello.wav [--rate 1.0]

Prints the phone sequence, syllable breakdown and total duration, and
(when an output path is given) writes a 16-bit PCM WAV file.  Depends
only on the pure-stdlib engine — no FastAPI required.  Exit codes:
0 on success, 1 on error (e.g. text without pronounceable content).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

# Make the engine importable both from a checkout (no install) and from
# an installed package.
_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from engine import VERSION, roman_syllables, synthesize, to_phones, write_wav  # noqa: E402
from engine.phones import RATE_MAX, RATE_MIN  # noqa: E402
from engine.synth import total_duration_ms  # noqa: E402
from engine.wav import validate_wav  # noqa: E402


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="teluguvoice",
        description="Offline Telugu text-to-speech (G2P + formant synthesis).",
    )
    parser.add_argument("text", help="Telugu text to analyze and synthesize")
    parser.add_argument(
        "output",
        nargs="?",
        default=None,
        help="optional output WAV path (e.g. hello.wav)",
    )
    parser.add_argument(
        "--rate",
        type=float,
        default=1.0,
        help="duration multiplier, clamped to [0.5, 1.5] (default: 1.0)",
    )
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the CLI; return the process exit code."""
    args = _parse_args(argv)
    phones, warnings = to_phones(args.text)
    if all(phone["type"] == "pause" for phone in phones):
        print("error: text must contain pronounceable content", file=sys.stderr)
        return 1

    rate = min(RATE_MAX, max(RATE_MIN, args.rate))
    if rate != args.rate:
        print(f"note: rate {args.rate:g} clamped to {rate:g}", file=sys.stderr)

    syllables = roman_syllables(args.text)
    duration_ms = total_duration_ms(phones, rate=rate)
    phone_line = " ".join(phone["id"] for phone in phones)
    syllable_line = " ".join(syllables) if syllables else "(none)"

    print(f"TELUGUVOICE {VERSION} — offline Telugu TTS")
    print(f"Text: {args.text}")
    print(f"Phones ({len(phones)}): {phone_line}")
    print(f"Syllables ({len(syllables)}): {syllable_line}")
    print(f"Duration: {duration_ms} ms ({duration_ms / 1000.0:.2f} s) at rate {rate:g}")

    for warning in warnings:
        print(f"warning: {warning}", file=sys.stderr)

    if args.output is not None:
        samples = synthesize(phones, rate=rate)
        write_wav(samples, args.output)
        info = validate_wav(Path(args.output).read_bytes())
        print(
            "WAV: {} ({} frames, {} Hz, mono, 16-bit, {:.3f} s)".format(
                args.output, info["frames"], info["sample_rate"], info["duration"]
            )
        )
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
