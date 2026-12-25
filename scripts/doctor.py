#!/usr/bin/env python3
"""TELUGUVOICE doctor — report the GPU / neural environment.

Prints everything needed to debug a local install: python, ffmpeg,
torch/CUDA, VRAM, and which engines are ready to synthesize.  Exits 0
always (it is a report, not a test).
"""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from engine import devices  # noqa: E402
from engine import tts as engine_tts  # noqa: E402


def main() -> int:
    """Print the environment report."""
    report: dict[str, object] = {
        "python": sys.version.split()[0],
        "ffmpeg": shutil.which("ffmpeg"),
        "ffprobe": shutil.which("ffprobe"),
        "gpu": devices.describe(),
        "engines": engine_tts.list_engines(),
    }
    print(json.dumps(report, indent=2, ensure_ascii=False))
    gpu = report["gpu"]
    if not gpu.get("torch_installed"):
        print("hint: install torch for the local neural engines (docs/GPU.md)", file=sys.stderr)
    elif gpu.get("device") == "cpu":
        print("note: no CUDA GPU detected — engines will run on CPU (slower)", file=sys.stderr)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
