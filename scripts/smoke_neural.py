#!/usr/bin/env python3
"""Real neural smoke test: synthesize Telugu through the MMS engine.

Downloads facebook/mms-tts-tel (~150 MB) on first run and produces a WAV
through engine.tts.speak() — the same code path users hit on their
machines.  Run from the repo root:  python scripts/smoke_neural.py
"""

from __future__ import annotations

import sys
import time
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from engine import tts as engine_tts  # noqa: E402
from engine.wav import validate_wav  # noqa: E402


def main() -> int:
    out_dir = _ROOT / "samples"
    out_dir.mkdir(exist_ok=True)

    started = time.time()
    result = engine_tts.speak(
        "నమస్కారం, తెలుగువాయిస్ మూడు సంస్కరణకు స్వాగతం. ఇది నిజమైన న్యూరల్ వాణి.",
        language="te",
        engine="mms",
    )
    elapsed = time.time() - started
    target = out_dir / "mms-telugu-smoke.wav"
    target.write_bytes(result.audio)
    info = validate_wav(result.audio)
    print(f"engine={result.engine} voice={result.voice} sr={result.sample_rate}")
    print(f"wav: {info['frames']} frames, {info['duration']:.2f} s, {len(result.audio)} bytes")
    print(f"inference wall time: {elapsed:.1f} s (first run downloads the model)")
    print(f"saved: {target}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
