"""Check the owner's example routing (the recipe builder's check_routes program).

Usage: python check_routes.py <inputs.json> <output folder>

Reads `routes` (the owner's recorded routing: programs[].slots, guide, draft,
draft_warning) and `build_list` (the approved build list: programs[].program).
Every build-list program, and no other, must have at least three slots, at
least one awkward, unique slot names and one source per slot; `guide` and
`draft` must list exactly the programs with such slots; a drafted slot needs
the recorded warning. Writes output.json with the counts per program. Any
problem is reported on stderr, one line each, with exit status 1.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

SOURCES = ("supplied", "guide", "draft")


def main(argv: list[str]) -> None:
    if len(argv) != 3:
        print("usage: check_routes.py <inputs.json> <output folder>", file=sys.stderr)
        raise SystemExit(1)
    try:
        inputs = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        print(f"the inputs file cannot be read as JSON: {e}", file=sys.stderr)
        raise SystemExit(1)
    problems: list[str] = []
    routes = inputs.get("routes") if isinstance(inputs, dict) else None
    build = inputs.get("build_list") if isinstance(inputs, dict) else None
    if not isinstance(routes, dict) or not isinstance(build, dict):
        print("routes and build_list must both be objects", file=sys.stderr)
        raise SystemExit(1)
    wanted = [p.get("program") for p in build.get("programs", []) if isinstance(p, dict)]
    rows = routes.get("programs")
    if not isinstance(rows, list):
        print("routes.programs must be a list", file=sys.stderr)
        raise SystemExit(1)
    seen: dict[str, dict] = {}
    for n, row in enumerate(rows, start=1):
        if not isinstance(row, dict) or not isinstance(row.get("program"), str):
            problems.append(f"routes.programs[{n}] names no program")
            continue
        name = row["program"]
        if name in seen:
            problems.append(f"{name}: routed twice")
            continue
        slots = row.get("slots")
        if not isinstance(slots, list):
            problems.append(f"{name}: slots must be a list")
            continue
        count = {s: 0 for s in SOURCES}
        names: set[str] = set()
        awkward = 0
        for k, slot in enumerate(slots, start=1):
            if not isinstance(slot, dict):
                problems.append(f"{name}: slot {k} is not an object")
                continue
            sid = slot.get("slot")
            if not isinstance(sid, str) or not sid:
                problems.append(f"{name}: slot {k} has no name")
            elif sid in names:
                problems.append(f"{name}: slot {sid!r} appears twice")
            else:
                names.add(sid)
            src = slot.get("source")
            if src not in SOURCES:
                problems.append(f"{name}: slot {sid!r} must have exactly one source ({', '.join(SOURCES)})")
            else:
                count[src] += 1
            if slot.get("awkward") is True:
                awkward += 1
        if len(slots) < 3:
            problems.append(f"{name}: {len(slots)} slot(s); at least three are needed")
        if awkward < 1:
            problems.append(f"{name}: no slot is marked awkward")
        seen[name] = {"program": name, "slots": len(slots), "awkward": awkward,
                      "supplied": count["supplied"], "guide": count["guide"], "draft": count["draft"]}
    for name in wanted:
        if name not in seen:
            problems.append(f"{name}: on the build list but has no routing")
    for name in seen:
        if name not in wanted:
            problems.append(f"{name}: routed but not on the build list")
    for key in ("guide", "draft"):
        listed = routes.get(key)
        if not isinstance(listed, list):
            problems.append(f"routes.{key} must be a list")
            continue
        should = sorted(n for n, c in seen.items() if c[key] > 0)
        if sorted(set(listed)) != should or len(listed) != len(set(listed)):
            problems.append(f"routes.{key} lists {sorted(listed)} but the programs with {key} slots are {should}")
    if any(c["draft"] > 0 for c in seen.values()):
        warning = routes.get("draft_warning")
        if not (isinstance(warning, dict) and warning.get("warned") is True
                and isinstance(warning.get("owner_words"), str) and warning["owner_words"].strip()):
            problems.append("a slot is drafted but the owner's acknowledgement of the warning about drafted cases is not recorded")
    if problems:
        print("\n".join(problems), file=sys.stderr)
        raise SystemExit(1)
    out = Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    result = {"programs": [seen[n] for n in wanted],
              "guide": sorted(n for n, c in seen.items() if c["guide"] > 0),
              "draft": sorted(n for n, c in seen.items() if c["draft"] > 0)}
    (out / "output.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv)
