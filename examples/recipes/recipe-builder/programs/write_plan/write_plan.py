"""Write the plan of a piece of work's parts (the recipe builder's write_plan program).

Usage: python write_plan.py <inputs.json> <output folder>

Turns the parts agreed at the first approval into the plan document: each part,
which is built now, what each hands to the next and by what name, the
alternatives offered and what remains. Reads `title`, `owner_words`, `parts`
(each with name, built_now, hands_on as role/holds/to, reads as roles) and
`alternatives` (lines) from the inputs file; writes `output.json` (the number
of parts, the parts built now and the parts remaining) and `plan.md`.
Input it cannot use is reported on stderr, with exit status 1.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path


def fail(reason: str) -> None:
    print(reason, file=sys.stderr)
    raise SystemExit(1)


def text(value: object, what: str) -> str:
    if not isinstance(value, str) or not value.strip():
        fail(f"{what} must be a non-empty text")
    return value.strip()


def check_parts(parts: object) -> list[dict]:
    if not isinstance(parts, list) or not parts:
        fail("parts must be a list with at least one part")
    out = []
    names: set[str] = set()
    for n, p in enumerate(parts, start=1):
        if not isinstance(p, dict):
            fail(f"part {n} must be an object")
        name = text(p.get("name"), f"part {n}'s name")
        if name in names:
            fail(f"part {name!r} appears twice")
        names.add(name)
        if not isinstance(p.get("built_now"), bool):
            fail(f"part {name!r} must say whether it is built now (built_now true or false)")
        hands_on = p.get("hands_on", [])
        reads = p.get("reads", [])
        if not isinstance(hands_on, list) or not isinstance(reads, list):
            fail(f"part {name!r}: hands_on and reads must be lists")
        for h in hands_on:
            if not isinstance(h, dict):
                fail(f"part {name!r}: each hand-on must be an object with role, holds and to")
            for key in ("role", "holds", "to"):
                text(h.get(key), f"part {name!r}: a hand-on's {key}")
        for r in reads:
            text(r, f"part {name!r}: a role it reads")
        out.append({"name": name, "built_now": p["built_now"], "hands_on": hands_on, "reads": reads})
    by_name = {p["name"]: p for p in out}
    for p in out:
        for h in p["hands_on"]:
            to = h["to"].strip()
            role = h["role"].strip()
            if to not in names:
                fail(f"part {p['name']!r} hands {role!r} to {to!r}, which is not one of the parts")
            if role not in {r.strip() for r in by_name[to]["reads"]}:
                fail(f"part {p['name']!r} hands {role!r} to {to!r}, but {to!r} does not read a role named {role!r}; "
                     "the same name must be used at both ends")
    if not any(p["built_now"] for p in out):
        fail("no part is marked as built now")
    return out


def main(argv: list[str]) -> None:
    if len(argv) != 3:
        fail("usage: write_plan.py <inputs.json> <output folder>")
    try:
        inputs = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    except (OSError, ValueError) as e:
        fail(f"the inputs file cannot be read as JSON: {e}")
    if not isinstance(inputs, dict):
        fail("the inputs file must hold one JSON object")
    title = text(inputs.get("title"), "title")
    words = text(inputs.get("owner_words"), "owner_words")
    parts = check_parts(inputs.get("parts"))
    alternatives = inputs.get("alternatives", [])
    if not isinstance(alternatives, list):
        fail("alternatives must be a list of lines")
    alternatives = [text(a, "an alternative") for a in alternatives]

    lines = [f"# Plan: {title}", "", f'In your words: "{words}"', "", "## Parts", ""]
    for n, p in enumerate(parts, start=1):
        lines.append(f"{n}. {p['name']} ({'built now' if p['built_now'] else 'later'})")
        for h in p["hands_on"]:
            lines.append(f"   Hands on to: {h['to'].strip()}, as {h['role'].strip()} ({h['holds'].strip()})")
        if p["reads"]:
            lines.append(f"   Reads: {', '.join(r.strip() for r in p['reads'])}")
    lines += ["", "## Alternatives considered", ""]
    lines += [f"- {a}" for a in alternatives] if alternatives else ["None."]
    remaining = [p["name"] for p in parts if not p["built_now"]]
    lines += ["", "## Remaining work", ""]
    lines += [f"- {r}" for r in remaining] if remaining else ["None."]

    out = Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "plan.md").write_text("\n".join(lines) + "\n", encoding="utf-8", newline="")
    result = {"parts": len(parts), "built_now": [p["name"] for p in parts if p["built_now"]], "remaining": remaining}
    (out / "output.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main(sys.argv)
