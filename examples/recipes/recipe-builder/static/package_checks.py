"""Checks of the draft package that Baton's own commands do not make on their own (script gates).

Usage, from the project's root, inside a gate of this recipe:

    python3 package_checks.py plans  <package>   plan the package at every rating combination it allows
    python3 package_checks.py report <package>   the same, and the step's report must list exactly those combinations
    python3 package_checks.py record <package>   the ledger file equals the approved design's, each AI step asks for the
                                                 reasoning level the design gives it, and nothing changed against the
                                                 previous version that the change list does not name
    python3 package_checks.py later_list         what the design being checked says about a list for later (`later_list`)
                                                 matches its stages and the records it offers
    python3 package_checks.py examples <package> `baton programs examples` for each program on the approved build list
    python3 package_checks.py built <package>    `baton programs test`, every example twice, for each of those programs
    python3 package_checks.py budget <package> <program>
                                                 the program's own budget: each contract package pinned in its lock, and
                                                 at most 600 lines of code unless its contract says why it needs more

The combinations come from the package's own manifest, as `baton plan --json` prints it: the product of
every axis's scale, one {"level": ...} per level, or the one empty combination {} with no ratings.
`report`, `record`, `later_list`, `examples` and `built` read this run's own files, found by BATON_RUN_ID and BATON_STEP_PATH, which Baton
sets for a gate. Standard library only; changes nothing. Exit 0: all good. Exit 1: the problems, one per line.
"""

from __future__ import annotations

import itertools
import json
import os
import re
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

WRITER = "package_generation"
BUILD_LIST = "design_approval"   # the owner's step that confirms which programs this run builds
SIZE_CAP = 600


def stop(problems: list[str]) -> None:
    print("\n".join(problems))
    raise SystemExit(1)


def baton_plan(package: str, args: list[str]) -> tuple[int, str]:
    done = subprocess.run(["baton", "plan", package, *args, "--json"], capture_output=True, text=True, encoding="utf-8")
    return done.returncode, done.stdout or done.stderr


def key(ratings: dict) -> str:
    return json.dumps(ratings, sort_keys=True)


def combinations(package: str) -> list[dict]:
    """Every rating combination the package's manifest allows."""
    code, out = baton_plan(package, [])
    if code != 0:
        stop([f"the package does not load or plan: {out.strip()}"])
    plan = json.loads(out)["plan"]
    axes = plan.get("axes") or []
    if axes:
        names = [a["name"] for a in axes]
        return [dict(zip(names, values)) for values in itertools.product(*(a["scale"] for a in axes))]
    levels = [x["level"] for x in plan.get("levels") or [] if x.get("level")]
    return [{"level": v} for v in levels] or [{}]


def plan_all(package: str) -> list[dict]:
    combos = combinations(package)

    def one(ratings: dict) -> str | None:
        args = ["--level", ratings["level"]] if list(ratings) == ["level"] else \
            [a for axis, value in ratings.items() for a in ("--rating", f"{axis}={value}")]
        code, out = baton_plan(package, args)
        return None if code == 0 else f"{key(ratings)} does not plan (exit {code}): {out.strip()}"

    with ThreadPoolExecutor(max_workers=4) as pool:
        problems = [p for p in pool.map(one, combos) if p]
    if problems:
        stop(problems)
    print(f"planned {len(combos)} rating combination(s): " + ", ".join(key(c) for c in combos))
    return combos


def attempts(step: str) -> list[Path]:
    """This run's attempts at a step that have a result, latest last."""
    base = Path(".baton/runs") / os.environ["BATON_RUN_ID"] / "steps" / step
    found = [p for p in base.glob("attempt-*") if (p / "result" / "result.json").is_file()]
    return sorted(found, key=lambda p: int(p.name.split("-")[1]))


def latest(step: str) -> tuple[Path, dict]:
    """The latest completed attempt at a step, and its output."""
    for folder in reversed(attempts(step)):
        result = json.loads((folder / "result" / "result.json").read_text(encoding="utf-8-sig"))
        if result.get("status") == "completed":
            return folder, result["output"]
    stop([f"this run has no completed result of {step}"])
    raise AssertionError


def check_report(combos: list[dict]) -> None:
    _, output = latest(os.environ["BATON_STEP_PATH"])
    want = {key(c) for c in combos}
    problems = []
    listed = {"combinations": [key(c) for c in output["combinations"]], "plans": [key(p["ratings"]) for p in output["plans"]]}
    for name, got in listed.items():
        problems += [f"the report's {name} leaves out {c}" for c in sorted(want - set(got))]
        problems += [f"the report's {name} lists {c}, which the package does not allow" for c in sorted(set(got) - want)]
        problems += [f"the report's {name} lists {c} more than once" for c in sorted({c for c in got if got.count(c) > 1})]
    problems += [f"the report says {key(p['ratings'])} did not plan (exit {p['exit_code']})" for p in output["plans"] if p["exit_code"] != 0]
    if problems:
        stop(problems)
    print("the report lists exactly these combinations")


def build_list() -> list[str]:
    """The programs the owner confirmed for building in this run; none when there was no design approval."""
    if not attempts(BUILD_LIST):
        return []
    return [p["program"] for p in latest(BUILD_LIST)[1]["build_list"]["programs"]]


def each_built(package: str, command: list[str], what: str) -> None:
    """Run one of Baton's program commands for each program on the build list, and no other."""
    programs, problems = build_list(), []
    for name in programs:
        done = subprocess.run(["baton", "programs", command[0], package, "--program", name, *command[1:]],
                              capture_output=True, text=True, encoding="utf-8")
        if done.returncode != 0:
            problems.append(f"{name} (exit {done.returncode}): {(done.stdout + done.stderr).strip()}")
    if problems:
        stop(problems)
    print(f"{what}: " + (", ".join(programs) or "no program is built in this run"))


def check_budget(package: str, program: str) -> None:
    folder = Path(package) / "programs" / program
    contract = json.loads((folder / "contract.json").read_text(encoding="utf-8-sig"))

    def plain(name: str) -> str:
        return re.sub(r"[-_.]+", "-", name).lower()

    lock = (folder / "requirements.lock").read_text(encoding="utf-8-sig")
    pinned = {plain(n) for n in re.findall(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)(?:\[[^\]]*\])?\s*==", lock, re.MULTILINE)}
    problems = [f"the contract names package {p['name']!r}, which is not pinned in requirements.lock"
                for p in contract["packages"] if plain(p["name"]) not in pinned]
    lines = 0
    for path in folder.rglob("*"):
        rel = path.relative_to(folder)
        if not path.is_file() or rel.parts[0] in ("examples", "tests", "__pycache__") or \
                rel.as_posix() in ("program.yaml", "contract.json", "requirements.lock"):
            continue
        try:
            lines += len(path.read_text(encoding="utf-8").splitlines())
        except UnicodeDecodeError:  # a binary file is not code to count
            continue
    if lines > SIZE_CAP and not contract.get("size_reason"):
        problems.append(f"{lines} lines of code, over the {SIZE_CAP}-line limit, and the contract gives no size_reason")
    if problems:
        stop([f"{program}: {p}" for p in problems])
    print(f"{program}: packages pinned, {lines} line(s) of code")


def files_in(root: Path) -> dict[str, bytes]:
    return {p.relative_to(root).as_posix(): p.read_bytes() for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts}


def reasoning_problems(package: str, stages: list[dict]) -> list[str]:
    """Each AI stage's reasoning level (Decision 0242) is the one its step asks for.

    A stage carried by a review gate of another stage's step is left to the reviews: `baton plan` does not print a
    reviewer's level. The rule check reports a stage that has no step.
    """
    code, out = baton_plan(package, [])
    if code != 0:
        return [f"the package does not load or plan: {out.strip()}"]
    steps = {s["path"]: s for s in json.loads(out)["plan"]["levels"][0]["steps"] if s["kind"] == "step"}

    def step_of(stage: dict) -> str | None:
        name = stage.get("package_step") or stage["id"]
        found = [name] if name in steps else [p for p in steps if p.rsplit("/", 1)[-1] == name]
        return found[0] if len(found) == 1 else None

    bound = [step_of(s) for s in stages]
    problems = []
    for stage, path in zip(stages, bound):
        want = (stage.get("reasoning") or {}).get("level")
        if want is None or path is None or (bound.count(path) > 1 and path.rsplit("/", 1)[-1] != stage["id"]):
            continue
        got = (steps[path].get("requires") or {}).get("reasoning")
        if got != want:
            problems.append(f"{path}: reasoning is {got or 'not given'}, the design says {want}")
    return problems


def check_record(package: str) -> None:
    folder, output = latest(WRITER)
    packet = folder / "packet"
    inputs = {i["name"]: packet / i["path"] for i in json.loads((packet / "manifest.json").read_text(encoding="utf-8"))["inputs"]}
    design = json.loads(inputs["shaped"].read_text(encoding="utf-8"))[-1]["outputs"]["design"]
    ledger = json.loads((Path("recipes/ledgers") / (Path(package).name + ".ledger.json")).read_text(encoding="utf-8-sig"))
    problems = [f"the ledger file's {k} is not the approved design's, copied exactly" for k in ("ledger", "discovery", "handoff")
                if k not in ledger or ledger[k] != design.get(k)]
    problems += [f"the ledger file has {k!r}, which the approved record does not" for k in ledger if k not in ("ledger", "discovery", "handoff")]
    problems += reasoning_problems(package, design["stages"])

    name = output["previous_folder"]
    if name is None:
        print("first build of this process: no previous version to compare")
    elif "recipe_draft" not in inputs or not (inputs["recipe_draft"] / name).is_dir():
        problems.append(f"previous_folder names {name!r}, which is not in the accepted drafts this run was given")
    else:
        old, new = files_in(inputs["recipe_draft"] / name), files_in(Path(package))
        # Programs on the approved build list are rebuilt by later steps, which have their own checks.
        built = tuple(f"programs/{p['program']}/" for p in output["engineered_programs"])
        real = {}
        for path in sorted(old.keys() | new.keys()):
            if old.get(path) != new.get(path):
                real[path] = "added" if path not in old else "removed" if path not in new else "changed"
        said = {c["path"]: c["change"] for c in output["changes"]}
        for path in sorted(real.keys() | said.keys()):
            if path.startswith(built) or real.get(path) == said.get(path):
                continue
            problems.append(f"{path}: the change list says {said.get(path, 'nothing')}, the files say {real.get(path, 'unchanged')}")
        print(f"compared with the previous version {name}: {len(real)} file(s) differ")
    if problems:
        stop(problems)
    print("the ledger file is the approved record, exactly")


def check_later_list() -> None:
    """A design that keeps a list for later has the kit's one closing stage and the `backlog` record; any other has neither."""
    _, design = latest(os.environ["BATON_STEP_PATH"])
    keeps = design["later_list"]["keeps"]
    stages = [s for s in design["stages"] if s.get("kit") == "backlog"]
    records = [r for r in (design.get("handoff") or {}).get("records") or [] if r["role"] == "backlog"]
    problems = []
    if not keeps:
        problems += [f"later_list says this process keeps no list for later, but stage {s['id']} is built on the backlog kit" for s in stages]
        problems += ["later_list says this process keeps no list for later, but handoff offers a backlog record"] if records else []
    else:
        if len(stages) != 1:
            problems.append(f"later_list says this process keeps a list for later: exactly one closing stage has `kit: backlog`, not {len(stages)}")
        problems += [f"stage {s['id']} is built on the backlog kit, so its `for` is [backlog] and nothing else" for s in stages if s.get("for") != ["backlog"]]
        if not records:
            problems.append("later_list says this process keeps a list for later, but handoff offers no backlog record")
        for r in records:
            if len(stages) == 1 and r["produced_by"] != stages[0]["id"]:
                problems.append(f"the backlog record is produced by stage {stages[0]['id']}, the one built on the kit, not {r['produced_by']}")
            want = {"standing": True, "optional": True, "default": "active"}
            problems += [f"the backlog record says {k}: {json.dumps(v)}" for k, v in want.items() if r.get(k) != v]
            if (r.get("concurrency") or {}).get("strategy") != "reconcile":
                problems.append("the backlog record's concurrency is reconcile: closing an item changes an earlier row")
    if problems:
        stop(problems)
    print("the design keeps a list for later" if keeps else "the design keeps no list for later, and says why")


def main(argv: list[str]) -> None:
    command, rest = (argv[1], argv[2:]) if len(argv) > 1 else ("", [])
    if len(rest) != {"plans": 1, "report": 1, "record": 1, "later_list": 0, "examples": 1, "built": 1, "budget": 2}.get(command, -1):
        stop(["usage: package_checks.py plans|report|record|examples|built <package>, later_list, or budget <package> <program>"])
    if command == "record":
        check_record(rest[0])
    elif command == "later_list":
        check_later_list()
    elif command == "examples":
        each_built(rest[0], ["examples", "--run", os.environ["BATON_RUN_ID"]], "examples checked")
    elif command == "built":
        each_built(rest[0], ["test", "--require-examples", "--repeat", "2"], "every example passed twice")
    elif command == "budget":
        check_budget(rest[0], rest[1])
    else:
        combos = plan_all(rest[0])
        if command == "report":
            check_report(combos)


if __name__ == "__main__":
    main(sys.argv)
