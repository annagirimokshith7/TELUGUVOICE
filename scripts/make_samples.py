#!/usr/bin/env python3
"""Generate demo audio samples (neural vs. offline A/B comparison).

Uses whatever engines are available in the current environment:
``edge`` (keyless cloud neural) for Telugu/Hindi/English and ``builtin``
(the offline formant synth) for the robotic A/B reference.  Output goes
to ``samples/`` next to the repo root.
"""

from __future__ import annotations

import sys
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent
if str(_ROOT) not in sys.path:
    sys.path.insert(0, str(_ROOT))

from engine import tts as engine_tts  # noqa: E402

SAMPLES: list[tuple[str, str, str, str]] = [
    # (filename stem, text, language, engine)
    ("te-neural-shruti", "నమస్కారం! తెలుగువాయిస్ మూడు సంస్కరణకు స్వాగతం. ఈ వాణి మానవ స్వరంతో సమానంగా ఉంటుంది.", "te", "edge"),
    ("te-neural-mohan", "మీరు ఎలా ఉన్నారు? ఈ రోజు తెలుగు కథలు చెబుతాను.", "te", "edge"),
    ("hi-neural", "नमस्ते दोस्तों! यह तेलुगुवॉइस का बहुभाषी न्यूरल संस्करण है।", "hi", "edge"),
    ("en-neural", "Hello! This is TeluguVoice version three, speaking English.", "en", "edge"),
    ("te-offline-robotic", "నమస్కారం! తెలుగువాయిస్ మూడు సంస్కరణకు స్వాగతం. ఈ వాణి మానవ స్వరంతో సమానంగా ఉంటుంది.", "te", "builtin"),
]


def main() -> int:
    out_dir = _ROOT / "samples"
    out_dir.mkdir(exist_ok=True)
    for stem, text, language, engine in SAMPLES:
        try:
            result = engine_tts.speak(text, language=language, engine=engine)
        except Exception as error:
            print(f"skip {stem}: {error}")
            continue
        target = out_dir / f"{stem}.{result.extension}"
        target.write_bytes(result.audio)
        print(f"ok {target.name}: engine={result.engine} {result.sample_rate} Hz {len(result.audio)} bytes")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
