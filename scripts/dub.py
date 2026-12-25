#!/usr/bin/env python3
"""TELUGUVOICE video dubber — dub any video into Telugu (+22 languages).

Local end-to-end pipeline (no accounts, no API keys):

    video -> ffmpeg extract -> faster-whisper ASR -> IndicTrans2 translate
          -> neural TTS (IndicF5 / OmniVoice / MMS) -> ffmpeg remux

Usage::

    python scripts/dub.py input.mp4 --lang te --out dubbed.mp4
    python scripts/dub.py input.mp4 --lang te --engine indicf5 --ref-audio me.wav --ref-text "..."
    python scripts/dub.py input.mp4 --lang hi --no-background --asr-model medium
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from engine import dub as engine_dub  # noqa: E402


def _parse_args(argv: list[str] | None = None) -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        prog="teluguvoice-dub",
        description="Local video dubbing: transcribe, translate, re-speak, remux.",
    )
    parser.add_argument("video", help="input video path (mp4/mkv/webm...)")
    parser.add_argument("--out", default=None, help="output video path (default <input>.dubbed.mp4)")
    parser.add_argument("--lang", default="te", help="target language code (te/hi/ta/...)")
    parser.add_argument("--source-lang", default=None, help="source language hint (default: auto)")
    parser.add_argument("--engine", default=None, help="TTS engine (default: auto)")
    parser.add_argument("--voice", default=None, help="voice id (engine specific)")
    parser.add_argument("--ref-audio", default=None, help="reference clip for voice cloning")
    parser.add_argument("--ref-text", default=None, help="transcript of the reference clip")
    parser.add_argument("--asr-model", default="small", help="whisper size (tiny/base/small/medium)")
    parser.add_argument("--no-background", action="store_true", help="drop the original audio track")
    parser.add_argument("--background-volume", type=float, default=0.12)
    parser.add_argument("--max-speedup", type=float, default=1.6)
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    """Run the dubbing pipeline; return the process exit code."""
    args = _parse_args(argv)
    video = Path(args.video)
    if not video.exists():
        print(f"error: video not found: {video}", file=sys.stderr)
        return 1
    output = Path(args.out) if args.out else video.with_name(video.stem + ".dubbed.mp4")

    options = engine_dub.DubOptions(
        target_lang=args.lang,
        source_lang=args.source_lang,
        engine=args.engine,
        voice=args.voice,
        ref_audio=args.ref_audio,
        ref_text=args.ref_text,
        keep_background=not args.no_background,
        background_volume=args.background_volume,
        max_speedup=args.max_speedup,
        asr_model=args.asr_model,
    )

    def _progress(stage: str, detail: str = "") -> None:
        print(f"[{stage}] {detail}" if detail else f"[{stage}]", flush=True)

    try:
        report = engine_dub.dub_video(str(video), str(output), options, progress=_progress)
    except engine_dub.DubError as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    print(f"Done: {report.output}")
    print(f"Detected source language: {report.source_lang} -> {report.target_lang}")
    print(f"Segments dubbed: {len(report.segments)} (engine {report.engine})")
    for warning in report.warnings:
        print(f"warning: {warning}", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
