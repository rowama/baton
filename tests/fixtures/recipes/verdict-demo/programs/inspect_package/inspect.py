"""Compare a candidate package's rounds with the approved design (a test fixture)."""

import argparse
import json
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--input", required=True)
    ap.add_argument("--output", required=True)
    args = ap.parse_args()
    inputs = json.loads(Path(args.input).read_text(encoding="utf-8"))
    package = json.loads(Path(inputs["candidate"]["path"]).read_text(encoding="utf-8"))
    allowed = inputs["specification"]["rounds"]
    mismatches = []
    if package.get("rounds") != allowed:
        mismatches.append({"id": "round-limit", "description": f"Expected {allowed} rounds, found {package.get('rounds')}",
                           "expected": allowed, "actual": package.get("rounds")})
    questions = [{"id": q, "description": f"Is {q!r} acceptable?"} for q in package.get("open", [])]
    report = {"passed": not mismatches, "mismatches": mismatches, "questions": questions}
    (Path(args.output) / "output.json").write_text(json.dumps(report), encoding="utf-8")


if __name__ == "__main__":
    main()
