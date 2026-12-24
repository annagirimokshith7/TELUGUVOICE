"""Orchestrator integration check: Python vs JavaScript G2P consistency.

Runs both implementations over a battery of texts and asserts the phone
id sequences are identical (the cross-language contract of TELUGUVOICE).
"""
import json
import subprocess
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from engine.telugu import to_phones  # noqa: E402

ROOT = Path(__file__).resolve().parents[1]

TEXTS = [
    "",
    "అ",
    "క",
    "కా",
    "కి",
    "క్క",
    "నా",
    "హలో",
    "తెలుగు",
    "నమస్కారం",
    "ధన్యవాదాలు",
    "మీరు ఎలా ఉన్నారు?",
    "తెలుగు భాష చాలా అందమైనది",
    "1",
    "తెలుగు123",
    "క్ష",
    "???",
    "అంగ",
    "సంపూర్ణ వాక్యం, ఇది రెండో భాగ!",
    "శుభోదయం స్నేహితులారా",
    "123 456",
    "రాక్షసుడు అందరినీ కాపాడుతాడు.",
]

JS = """
import { toPhones } from '../frontend/js/g2p.js';
const texts = JSON.parse(process.argv[2]);
// argv: [node, script, payloadJSON]
const out = texts.map((t) => toPhones(t).phones.map((p) => p.id));
console.log(JSON.stringify(out));
"""


def main() -> int:
    script = ROOT / "scripts" / ".consistency_check.mjs"
    script.write_text(JS)
    try:
        result = subprocess.run(
            ["node", str(script), json.dumps(TEXTS, ensure_ascii=False)],
            capture_output=True,
            text=True,
            check=True,
            cwd=ROOT,
        )
    finally:
        script.unlink(missing_ok=True)

    js_ids = json.loads(result.stdout)
    failures = []
    for text, js_seq in zip(TEXTS, js_ids):
        py_seq = [p["id"] for p in to_phones(text)[0]]
        status = "OK " if py_seq == js_seq else "MISMATCH"
        if py_seq != js_seq:
            failures.append((text, py_seq, js_seq))
        print(f"{status} {text!r}")
        print(f"     py: {py_seq}")
        if status != "OK ":
            print(f"     js: {js_seq}")

    print()
    if failures:
        print(f"FAILED: {len(failures)} mismatches out of {len(TEXTS)}")
        return 1
    print(f"ALL {len(TEXTS)} texts: Python and JS G2P sequences identical.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
