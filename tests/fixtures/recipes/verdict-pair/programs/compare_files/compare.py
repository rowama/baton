"""Compare the files a package must keep unchanged with pinned originals, byte for byte (a test fixture).

The list of unchanged files and the originals ship with this program, so the recipe supplies both; the candidate
carries each file's bytes, base64-encoded, under ``files``.
"""

import argparse
import base64
import json
from pathlib import Path

HERE = Path(__file__).resolve().parent


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    inputs = json.loads(Path(args.input).read_text(encoding="utf-8"))
    files = inputs["candidate"].get("files") or {}
    mismatches = []
    for name in json.loads((HERE / "unchanged.json").read_text(encoding="utf-8")):
        want = (HERE / "originals" / name).read_bytes()
        if name not in files:
            mismatches.append({"id": f"missing:{name}", "description": f"{name} must be kept unchanged but is missing"})
            continue
        got = base64.b64decode(files[name])
        if got != want:
            at = next((i for i, (a, b) in enumerate(zip(got, want)) if a != b), min(len(got), len(want)))
            mismatches.append({"id": f"changed:{name}", "description": f"{name} differs from the pinned original at byte {at}"})
    report = {"passed": not mismatches, "mismatches": mismatches, "questions": []}
    (Path(args.output) / "output.json").write_text(json.dumps(report), encoding="utf-8")


if __name__ == "__main__":
    main()
