"""Helpers for recipe-builder@25 end to end (change 2026-12-builder-successor): scripted workers and owner, the real checks.

``builder`` (vendor acme) and ``checker`` (vendor globex) are ``command`` profiles running ``fakes/recipe_worker.py``;
the owner's steps are answered by ``BuilderDirector``. Every gate, program and handoff is Baton's own.
"""

from __future__ import annotations

import json
import os
import re
import shutil
import sys
from pathlib import Path
from typing import Any, Callable

from conftest import ROOT
from projectkit import OWNER_PROFILE, Cli, git, make_git_project, make_home, packet_dir, write_result
from realkit import ALL_CAPS, WORKER, Director, cmdline
from runkit import informed

BUILDER = ROOT / "examples" / "recipes" / "recipe-builder"
CLEAN = {"output": {"findings": [], "coverage": {"complete": True, "notes": ""}}}
INPUTS = {"title": "Flower bed", "idea": "I want to plant a flower bed properly"}
SLUG = "flower-bed"
BODY = "recipes"  # the project's one body of work for building recipes (Decision 0245)
NOTE = "Yes, go ahead."
SCHEMA = {"$schema": "https://json-schema.org/draft/2020-12/schema", "type": "object"}

GOAL = {"id": "G1", "statement": "A repeatable way to plant a flower bed", "kind": "goal", "scope": "class", "status": "confirmed",
        "basis": "the owner's words", "owner_words": "I want to plant a flower bed properly"}
BED = {"id": "I1", "statement": "The bed is 3 m by 1 m, in full sun", "kind": "requirement", "scope": "instance", "status": "confirmed",
       "basis": "the owner's words", "owner_words": "it is about three by one metres", "value": "3 m by 1 m, full sun"}
SOIL = {"id": "R1", "statement": "Every bed needs a soil check before planting", "kind": "requirement", "scope": "class",
        "status": "researched", "basis": "common gardening guidance", "source": "a gardening handbook"}
LEDGER = [GOAL, BED]
NONE_NEEDED = {"id": "D1", "question": "Is there an implementation choice that matters?", "target_status": "none", "timing": "not_needed",
               "timing_reason": "Planting a bed has one usual way of being done; nothing to choose between.", "status": "closed"}


ALONE = {"keeps": False, "reason": "Each bed is planted once and stands on its own."}


def finding(title: str, severity: str = "high", **kw: Any) -> dict:
    """A review's result with one finding."""
    f = {"id": "F1", "severity": severity, "title": title, "location": "recipe.yaml", "detail": title, "suggested_fix": "Fix it.", **kw}
    return {"output": {"findings": [f], "coverage": {"complete": True, "notes": ""}}}


# -- The design's stages ---------------------------------------------------------------------------

BY_HAND = {"rules": "partial", "input": "open", "repeatable": "not_required", "result": "certain", "check": "judgment"}
BE_THERE = {"needs": "physical", "reason": "Someone has to be at the bed."}
SURVEY = {"id": "survey", "title": "Survey the site", "done_by": "person", "needs": ["the bed's location"], "hands_on": ["site notes"],
          "owner_decision": None, "on_failure": "escalate", "failure_note": "Ask the owner where the bed goes.",
          "traits": {**BY_HAND, "effect": "none", "basis": "A person looks at the ground; nothing changes yet."},
          "acceptance": {"kind": "judgment", "what": "The notes say where the bed goes and what the light is."}, "person": BE_THERE}
PLANT = {"id": "plant", "title": "Plant the bed", "done_by": "person", "needs": ["site notes"], "hands_on": ["a planted bed"],
         "owner_decision": "Is the bed planted as wanted?", "on_failure": "revise",
         "traits": {**BY_HAND, "effect": "reversible", "basis": "Plants can be moved, with some loss."},
         "acceptance": {"kind": "judgment", "what": "The owner sees the bed planted as the notes say."},
         "delegation": {"risky": False, "reason": "A planting can be redone."}, "person": BE_THERE}
#: A stage an AI worker does: it says how hard the model thinks (Decision 0242).
PLAN = {"id": "plan", "title": "Plan where each plant goes", "done_by": "ai", "needs": ["site notes"], "hands_on": ["a planting plan"],
        "on_failure": "revise", "traits": {**BY_HAND, "effect": "none", "basis": "It weighs light and soil."},
        "acceptance": {"kind": "judgment", "what": "The plan suits the site."},
        "reasoning": {"level": "high", "reason": "The planting follows this plan."}}
BY_RULE = {"rules": "complete", "input": "structured", "repeatable": "required", "effect": "none", "result": "certain", "check": "mechanical",
           "basis": "The count follows from the bed's size and the spacing."}
COUNT = {"id": "count", "title": "Work out how many plants", "done_by": "program", "needs": ["site notes"], "hands_on": ["a plant count"],
         "on_failure": "revise", "traits": BY_RULE, "acceptance": {"kind": "rule", "what": "The count matches the examples."}}

#: The owner's beds: what goes in and the count they expect. ``narrow`` is the awkward one.
BEDS = {"three-by-one": ({"length_m": 3, "width_m": 1, "spacing_m": 0.5}, {"plants": 12}),
        "two-by-two": ({"length_m": 2, "width_m": 2, "spacing_m": 0.5}, {"plants": 16}),
        "narrow": ({"length_m": 2, "width_m": 0.3, "spacing_m": 0.5}, {"plants": 0})}
COUNTS = "Works out how many plants fit in a bed from its size and the spacing."
NO_REACH: dict[str, Any] = {"workspace": "none", "network": False, "secrets": []}
SIMPLE_COUNT = {**COUNT, "program": {
    "id": "count_plants", "does": COUNTS, "input": "the bed's length, width and spacing", "output": "the number of plants", "reach": NO_REACH,
    "examples": [{"name": "three-by-one", "input": {"bed": BEDS["three-by-one"][0]}, "expected": BEDS["three-by-one"][1],
                  "says": "A 3 m by 1 m bed at 50 cm spacing takes 12 plants."}]}}
CONTRACT = {"kind": "engineered", "does": COUNTS, "input_schema": {"type": "object"}, "output_schema": {"type": "object"}, "reach": NO_REACH,
            "packages": [], "budget_reason": "One command: the bed in, the count out, nothing kept running."}
ENGINEERED_COUNT = {**COUNT, "program": {
    **{k: v for k, v in SIMPLE_COUNT["program"].items() if k != "examples"}, "kind": "engineered",
    "contract": {k: CONTRACT[k] for k in ("input_schema", "output_schema", "packages", "budget_reason")},
    "in_out": "in: a bed's length, width and spacing; out: how many plants it takes",
    "examples_needed": [{"name": n, "what": f"The {n} bed and its count", "awkward": n == "narrow"} for n in BEDS]}}
COUNT_PY = """import json
import sys
from pathlib import Path

bed = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))["bed"]
if isinstance(bed, dict) and "path" in bed:
    bed = json.loads(Path(bed["path"]).read_text(encoding="utf-8"))
if bed["spacing_m"] <= 0:
    print("count_plants: the spacing must be more than zero", file=sys.stderr)
    sys.exit(1)
plants = int(bed["length_m"] // bed["spacing_m"]) * int(bed["width_m"] // bed["spacing_m"])
(Path(sys.argv[2]) / "output.json").write_text(json.dumps({"plants": plants}), encoding="utf-8")
"""
WRONG_PY = COUNT_PY.replace('int(bed["width_m"] // bed["spacing_m"])', 'int(bed["width_m"] / bed["spacing_m"] + 1)')
assert WRONG_PY != COUNT_PY


# -- The package -----------------------------------------------------------------------------------

_STEP = {
    "survey": "    requires: { capabilities: [human_judgment] }\n    prompt: prompts/survey.md\n",
    "plan": "    requires: { capabilities: [structured_output], tier: strong, reasoning: %(level)s }\n    prompt: prompts/plan.md\n",
    "count": "    program: count_plants\n    workspace: none\n    inputs:\n      - { name: bed, from: run.inputs.bed, required: true }\n",
    "plant": "    requires: { capabilities: [human_judgment] }\n    prompt: prompts/plant.md\n",
}


def package(stages: list[dict], *, version: int = 1, level: str | None = None, recipe_id: str = SLUG, contract: dict | None = None,
            script: str | None = COUNT_PY) -> dict[str, str]:
    """The files of a recipe with one step for each stage, in order. ``level``: another reasoning level than the design's.

    With an engineered ``count``, its contract and scaffold are written, and neither its code nor its examples."""
    text = (f"id: {recipe_id}\nversion: {version}\nformat: baton-recipe/1\ncapabilities_vocab: baton-capabilities/1\n"
            "description: Plant a flower bed.\nscope:\n  covers: [a flower bed]\n  not_for: []\n  varies_by: [size]\nparent: null\n"
            "run_inputs:\n  schema: schemas/run_inputs.json\nsteps:\n")
    files = {"schemas/run_inputs.json": json.dumps({**SCHEMA, "properties": {"bed": {"type": "object"}}})}
    last = None
    for s in stages:
        sid = s["id"]
        text += f"  - id: {sid}\n    title: {s['title']}\n" + (f"    depends_on: [{last}]\n" if last else "")
        text += _STEP[sid] % {"level": level or (s.get("reasoning") or {}).get("level")}
        text += f"    output_schema: schemas/{sid}_out.json\n    gates: [ {{ type: schema }} ]\n"
        files[f"schemas/{sid}_out.json"] = json.dumps(SCHEMA)
        last = sid
        if s["done_by"] != "program":
            files[f"prompts/{sid}.md"] = f"# {s['title']}\n\nDo it as agreed and report what you did.\n"
            continue
        base, engineered = "programs/count_plants", s["program"].get("kind") == "engineered"
        files[f"{base}/program.yaml"] = (
            f"id: count_plants\ndescription: {COUNTS}\nruntime: {{ kind: python, version: \">=3.10\" }}\n"
            "entry: [\"python\", \"{program}/count_plants.py\", \"{input}\", \"{output}\"]\n"
            "dependencies: { lock: requirements.lock }\nreach: { workspace: none, network: false, secrets: [] }\n")
        files[f"{base}/requirements.lock"] = ""
        if engineered:
            files[f"{base}/contract.json"] = json.dumps(contract or CONTRACT)
        else:
            files[f"{base}/count_plants.py"] = script or COUNT_PY
            files[f"{base}/examples/three-by-one/input.json"] = json.dumps({"bed": BEDS["three-by-one"][0]})
            files[f"{base}/examples/three-by-one/expected.json"] = json.dumps(BEDS["three-by-one"][1])
    files["recipe.yaml"] = text
    return files


# -- What each step returns ------------------------------------------------------------------------


def ratings(approach: str, software: str) -> dict:
    return {"approach": {"value": approach, "reason": "how much process it needs"},
            "software": {"value": software, "reason": "the most software it may need"}}


def intake(approach: str = "simple", software: str = "none", ledger: list[dict] | None = None, **over: Any) -> dict:
    quick = {"guide_choice": {"action": "write", "base": None, "why": "No listed guide fits."}} if approach == "quick" else {}
    return {"output": {
        "ratings": ratings(approach, software), "reasons": ["one kind of worker, nothing irreversible"],
        "goal": {"statement": "Plant a flower bed", "trigger": "The owner wants a bed", "end_state": "A planted bed",
                 "success_measure": "Plants are in and watered"},
        "existing_recipe": None, "rung": {"label": "Just flower beds", "covers": ["a flower bed"], "next_rung": "any garden bed"},
        "related_parts": [], "build_now": None, "discovery": [NONE_NEEDED], "ledger": ledger or LEDGER, **quick, **over}}


def confirmed(approach: str = "simple", software: str = "none", **over: Any) -> dict:
    """The owner's first approval."""
    return {"decision": "confirmed", "ratings": ratings(approach, software), "owner_words": NOTE,
            "confirmed": {"goal": "Plant a flower bed", "scope": "Just flower beds", "success_measure": "Plants are in and watered"},
            "answers": [], "several_parts": False, "parts": [], "alternatives": [], "before_design_choices": False, **over}


def research(ledger: list[dict]) -> dict:
    return {"output": {"discovery": [NONE_NEEDED], "ledger": ledger,
                       "sources": [{"title": "A gardening handbook", "url": None, "what_it_supports": "R1"}]}}


def design(stages: list[dict], ledger: list[dict] | None = None, summary: str = "Survey then plant") -> dict:
    text = (f"# Planting a flower bed\n\n{summary}.\n\nYou walk the site first and note where the bed goes, how long and wide it is and what "
            "light it gets. The bed is then planted from those notes, and you say whether it is what you wanted. If the site is not clear, "
            "you are asked before anything is planted.\n")
    return {"output": {"summary": summary, "stages": stages, "excluded": [], "discovery": [NONE_NEEDED], "ledger": ledger or LEDGER,
                       "handoff": None, "document": text, "later_list": ALONE}, "artifacts": {"design_doc": text}}


def generated(stages: list[dict], ledger: list[dict] | None = None, *, slug: str = SLUG, previous: str | None = None,
              changes: list[dict] | None = None, files: dict[str, str] | None = None, ledger_file: dict | None = None, **pkg: Any) -> dict:
    """package_generation's response. ``files`` replaces or adds package files; ``ledger_file`` replaces the ledger's content."""
    record = json.dumps(ledger_file or {"ledger": ledger or LEDGER, "discovery": [NONE_NEEDED], "handoff": None})
    out = {f"recipes/drafts/{slug}/{k}": v for k, v in {**package(stages, **pkg), **(files or {})}.items()}
    out[f"recipes/ledgers/{slug}.ledger.json"] = record
    programs = [{"program": "count_plants", "title": s["title"]} for s in stages if (s.get("program") or {}).get("kind") == "engineered"]
    return {"commit_files": out, "artifacts": {"ledger": record, "change_list": "# What changed\n\nEverything the design asks for.\n"},
            "output": {"package_path": f"recipes/drafts/{slug}", "ledger_path": f"recipes/ledgers/{slug}.ledger.json",
                       "summary": "A flower-bed process", "engineered_programs": programs, "changes": changes or [], "kept": [], "conflicts": [],
                       "previous_folder": previous, "started_from": previous or "nothing"}}


def final_checks(stages: list[dict], slug: str = SLUG) -> dict:
    return {"output": {"package_path": f"recipes/drafts/{slug}", "combinations": [{}],
                       "plans": [{"ratings": {}, "steps": [s["id"] for s in stages], "exit_code": 0}],
                       "recipe_check": {"exit_code": 0, "output": "ok"}, "programs_test": {"exit_code": 0, "output": "ok"}}}


WALKTHROUGH = {"output": {"summary": "How the bed gets planted", "covers_trace": True},
               "artifacts": {"walkthrough": "# Planting a flower bed\n\nYou survey the site, then plant it.\n"}}


WATER = {"title": "Water stand plan", "idea": "I want a business plan for a water vending stand, just good enough to get started"}
GUIDE = """---
format: baton-guide/1
id: kiosk-plan
version: 1
title: Kiosk business plan
description: A short plan for a small stand or kiosk selling one kind of product.
produces: a kiosk business plan (Markdown, two pages)
---

## Purpose

Decide whether a small stand is worth starting.

## What to produce

The offer, the site, the daily numbers and the first month's steps.

## What good looks like

The daily numbers add up and every figure has its basis.

## What to ask the owner

Where the stand would be and what it would sell.
"""


def guide_written(text: str = GUIDE) -> dict:
    return {"output": {"id": "kiosk-plan", "action": "written", "base": None, "summary": "A two-page plan for a stand", "changes": []},
            "artifacts": {"guide": text}}


NOTHING_LATER = {"output": {"closed": [], "left_open": [], "added": []},  # nothing put off: the first build starts an empty list
                 "artifacts": {"backlog": "id,item,kind,status,about,comment,source,added,closed_by\n"}}


def script(stages: list[dict], approach: str = "simple", software: str = "none", ledger: list[dict] | None = None, slug: str = SLUG,
           **over: Any) -> dict:
    """Every worker's response for a build that goes straight through; ``over`` replaces a step's (``x__review``: a reviewer's)."""
    table = {"intake": intake(approach, software, [e for e in ledger or LEDGER if e["status"] != "researched"]), "research": research(ledger or LEDGER),
             "design": design(stages, ledger), "audit": CLEAN,
             "final_checks": final_checks(stages, slug), "rule_gap_review": CLEAN, "package_review": CLEAN, "walkthrough": WALKTHROUGH,
             "update_list": NOTHING_LATER}
    if "package_generation" not in over:
        table["package_generation"] = generated(stages, ledger, slug=slug)
    return {**table, **{k.replace("__", "~"): v for k, v in over.items()}}


# -- The project, and the Director -----------------------------------------------------------------


def set_up(cli: Cli) -> None:
    """Add the builder as the owner approved it, with the project's one body of work for it (Decision 0245)."""
    cli.run("vendor", str(BUILDER), "--approved", "--note", NOTE)
    cli.run("workstream", "set", BODY, "--name", "the processes we build", "--recipe", "recipe-builder",
            "--record", "context", "--record", "earlier_plan", "--record", "backlog", "--note", NOTE)


def make_builder_project(tmp_path: Path, monkeypatch: Any, table: dict) -> tuple[Cli, Path, Path]:
    """A committed git project with recipe-builder vendored and its body of work set up; the scripted workers' script file."""
    shim = tmp_path / "shim"
    shim.mkdir()
    if os.name == "nt":
        (shim / "baton.cmd").write_text(f'@"{sys.executable}" -m baton %*\n', encoding="utf-8")
        (shim / "python3.cmd").write_text(f'@"{sys.executable}" %*\n', encoding="utf-8")
    else:
        (shim / "baton").write_text(f'#!/bin/sh\nexec "{sys.executable}" -m baton "$@"\n', encoding="utf-8")
        (shim / "baton").chmod(0o755)
    # Gates run `baton ...`: make it this checkout's runtime, not whatever is installed.
    monkeypatch.setenv("PATH", str(shim) + os.pathsep + os.environ.get("PATH", ""))
    work = tmp_path / "work"
    work.mkdir()
    script_file = work / "script.json"
    script_file.write_text(json.dumps(table), encoding="utf-8")
    line = cmdline([sys.executable, str(WORKER), "{packet}", "{result}", str(script_file), "{workspace}"])
    git_dir = str(Path(shutil.which("git") or "git").parent)
    text = OWNER_PROFILE + "".join(
        f"{name}:\n  adapter: command\n  vendor: {vendor}\n  command: {json.dumps(line)}\n"
        f"  capabilities: {json.dumps([*ALL_CAPS, 'web_access'])}\n  tier: strong\n  context_tokens: 128000\n"
        f"  path: {json.dumps({'prepend': [git_dir]})}\n"
        for name, vendor in (("builder", "acme"), ("checker", "globex")))
    project = make_git_project(tmp_path / "proj")
    (project / "README.md").write_text("# Home\n", encoding="utf-8")
    cli = Cli(project, make_home(tmp_path / "home", text))
    cli.run("init", str(project))
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Toy project with Baton")
    set_up(cli)
    git(project, "add", "-A")
    git(project, "commit", "-q", "--allow-empty", "-m", "Add the recipe builder")
    return cli, project, script_file


def start(cli: Cli, inputs: dict = INPUTS, *args: str) -> str:
    return cli.run("start", "recipe-builder", "--workstream", BODY, "--inputs", json.dumps(inputs), *args)["run_id"]


OWNERS = ("initial_approval", "guide_approval", "design_approval", "examples_supply", "examples_routes", "supplied_approval", "guided_approval",
          "drafted_approval", "examples_approval", "owner_acceptance")
PROGRAMS = ("write_plan", "check_routes", "conformance_check")
CHECKERS = ("audit", "program_build", "final_checks", "rule_gap_review", "package_review")


def last(step_path: str) -> str:
    return step_path.rsplit("/", 1)[-1]


def route(step_path: str) -> str:
    step = last(step_path)
    if step in OWNERS:
        return "owner"
    if step in PROGRAMS:
        return f"program:{step}"
    return "checker" if step in CHECKERS or step.endswith("~review") else "builder"


def plain(path: str) -> str:
    """A step path without its random instance ids: ``shape/x3f/i1/audit`` -> ``shape/i1/audit``."""
    return re.sub(r"/x[0-9a-f]+(?=/)", "", path)


NO_BUILD = {"approved": True, "owner_words": NOTE, "conflicts_settled": [], "obligation_trace_shown": True,
            "build_list": {"programs": [], "kept": [], "supply": []}}
ACCEPTED = {"accepted": True, "owner_words": NOTE}


class BuilderDirector(Director):
    """The scripted Director for a build. ``person`` maps an owner's step to its result (or a list, one per attempt; the
    last repeats), or to a function of this Director giving it; ``{"output", "artifacts"}`` hands in artifacts too."""

    def __init__(self, cli: Cli, project: Path, run: str, person: dict[str, Any] | None = None,
                 decisions: dict[str, list[tuple[str, str]]] | None = None, route: Callable[[str], str] = route):
        super().__init__(cli, project, run, decisions=decisions, route=route)
        self.owner_steps = {"design_approval": NO_BUILD, "owner_acceptance": ACCEPTED, **(person or {})}
        self.done: dict[str, int] = {}
        self.asked: list[tuple[str, str]] = []

    @property
    def steps(self) -> list[str]:
        return [plain(s) for s, _ in self.dispatches]

    def decide(self, p: dict) -> None:
        if p["kind"] == "escalation" and p.get("reason") == "blocked":  # a worker asks the owner
            self.asked.append((plain(p["ref"]), ",".join(q["id"] for q in p["questions"])))
            f = self.cli.home / "answers.json"
            f.write_text(json.dumps([ANSWER]), encoding="utf-8")
            self.cli.run("decide", self.run, p["ref"], "retry", "--answers", str(f), "--note", "My answer, as I said it.")
            return
        if p["kind"] == "escalation" and p["ref"] == "check_routes":  # a contradictory routing, as the skill says to handle it
            if ("check_routes", p["reason"]) not in self.asked:
                self.asked.append((p["ref"], p["reason"]))
                self.cli.run("revise", self.run, "examples_routes", "--reason", "The routing contradicts itself; settle it again.", expect=None)
                return
            self.cli("decide", self.run, "check_routes", "retry", "--note", "The routing is settled again.", expect=None)
            return
        super().decide(p)

    def _owner(self, step: str) -> None:
        name = last(step)
        answer = self.owner_steps[name]
        n = self.done.get(name, 0)
        self.done[name] = n + 1
        if isinstance(answer, list):
            answer = answer[min(n, len(answer) - 1)]
        if callable(answer):
            answer = answer(self)
        extra: dict[str, Any] = {}
        attempt = self.cli("dispatch", self.run, step, "--worker", "owner", expect=None).payload["attempt"]
        folder = packet_dir(self.project, self.run, step, attempt)
        if set(answer) == {"output", "artifacts"}:
            (folder.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
            for a, text in answer["artifacts"].items():
                (folder.parent / "result" / "artifacts" / f"{a}.md").write_text(text, encoding="utf-8")
            extra["artifacts"] = [{"name": a, "path": f"artifacts/{a}.md"} for a in answer["artifacts"]]
            answer = answer["output"]
        write_result(folder, answer, **extra)
        self.cli("submit", self.run, step, expect=None)

    def drive(self, limit: int = 80, until: str | None = None) -> dict:
        """Move the run on until it ends, the step ``until`` is ready, or a loop has used its rounds."""
        for _ in range(limit):
            st = self.cli("status", self.run, expect=None).payload
            if st["state"] in ("completed", "abandoned"):
                return st
            if st["pending_decisions"]:
                p = st["pending_decisions"][0]
                if p["ref"] == "check_routes" and "examples_routes" in st["ready"]:  # sent back already; the owner settles it now
                    self.dispatches.append(("examples_routes", "owner"))
                    self._owner("examples_routes")
                    continue
                if p["kind"] == "iteration_limit":  # the test decides what the owner does
                    return st
                assert p["kind"] != "escalation" or p.get("reason") == "blocked" or p["ref"] == "check_routes" or last(p["ref"]) in self.decisions, (p, self.steps[-6:])
                self.decide(p)
                continue
            assert st["ready"], st
            step = st["ready"][0]
            if until is not None and last(step) == until:
                return st
            worker = self.route(step)
            self.dispatches.append((step, worker))
            if worker == "owner":
                self._owner(step)
            else:
                self.cli("dispatch", self.run, step, "--worker", worker, "--wait", expect=None)
        raise AssertionError(f"run {self.run} did not finish in {limit} moves: {self.steps[-12:]}, decisions: {self.owner_decisions[-6:]}")


def input_text(project: Path, run: str, step: str, name: str, attempt: int = 1) -> str:
    """The text of one input of a step's packet."""
    folder = packet_dir(project, run, step, attempt)
    found = next(i for i in json.loads((folder / "manifest.json").read_text(encoding="utf-8"))["inputs"] if i["name"] == name)
    return (folder / found["path"]).read_text(encoding="utf-8")


# -- Examples, for an engineered program -----------------------------------------------------------

PROGRAM = "count_plants"
STAGES = [SURVEY, ENGINEERED_COUNT, PLANT]
EXAMPLES = f"recipes/drafts/{SLUG}/programs/{PROGRAM}/examples"
QUESTION = {"id": f"{PROGRAM}.narrow", "ask": "How many plants go in a bed narrower than the spacing?", "why": "The program has to say something for such a bed.",
            "brief": "A bed 30 cm wide with plants 50 cm apart has no room for a full row. It could stay empty, or take one row anyway.",
            "options": [{"id": "none", "label": "None", "means": "A 2 m by 30 cm bed gets no plants."},
                        {"id": "one", "label": "One row", "means": "The same bed gets four plants in a line."}]}
(QUESTION,) = informed([QUESTION])
ANSWER = {"id": QUESTION["id"], "answer": "None", "owner_words": "Too narrow means empty, no squeezing."}
ASKS = {"status": "blocked", "output": {"examples": [], "questions_asked": []}, "questions_for_human": [QUESTION]}


def owner_file(name: str) -> str:
    return f"examples/{PROGRAM}/{name}/bed.json"


def owner_text(name: str) -> str:
    return json.dumps(BEDS[name][0]) + "\n"


def build_list(**cases: int) -> dict:
    """The owner's design approval with the program on the build list; ``cases``: how many from ``supply``, ``guide``, ``draft``."""
    last_source = list(cases)[-1]
    return {**NO_BUILD, "build_list": {
        "programs": [{"program": PROGRAM, "title": COUNT["title"], "sources": {s: {"cases": n, "awkward": s == last_source} for s, n in cases.items()}}],
        "kept": [], "supply": [PROGRAM] if "supply" in cases else []}}


def supply(*names: str, texts: dict[str, str] | None = None) -> Callable[["BuilderDirector"], dict]:
    """The owner gives their own files for these cases: written, attested and bound, as the Director does it."""
    def act(d: "BuilderDirector") -> dict:
        from projectkit import git

        paths = [owner_file(n) for n in names]
        for n in names:
            f = d.project / owner_file(n)
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes((texts or {}).get(n, owner_text(n)).encode("utf-8"))
        git(d.project, "add", "-A", "examples")
        git(d.project, "commit", "-q", "--allow-empty", "-m", "The owner's examples")
        for p in paths:
            d.cli.run("attest", p, "--note", "These are real beds I planted.")
        d.cli.run("bind", d.run, "examples", *paths, "--note", "Use my beds.")
        return {"cases": [{"program": PROGRAM, "name": n, "awkward": n == "narrow", "files": [owner_file(n)], "provenance": "supplied"} for n in names],
                "attested": True, "bound": True, "owner_words": "These are real beds I planted."}
    return act


def routes(sources: dict[str, str], keep: tuple[str, ...] = (), notes: dict[str, str] | None = None, **over: Any) -> dict:
    """The owner's routing: each case's one source."""
    slots = [{"slot": n, "source": s, "awkward": n == "narrow", **({"case": n} if s == "supplied" else {"covers": f"the {n} bed"}),
              **({"keep": True} if n in keep else {}), **({"note": notes[n]} if n in (notes or {}) else {})} for n, s in sources.items()]
    out = {"programs": [{"program": PROGRAM, "slots": slots}], "owner_words": NOTE,
           **{s: [PROGRAM] if s in sources.values() else [] for s in ("guide", "draft")}}
    if out["draft"]:
        out["draft_warning"] = {"warned": True, "owner_words": "I understand; draft them and I'll check each."}
    return {**out, **over}


def written(*names: str, wrong: dict[str, dict] | None = None, rests_on: str = QUESTION["id"]) -> dict:
    """What the examples' writer returns (guided or drafted): one example for each of its slots."""
    return {"output": {"questions_asked": [{"id": QUESTION["id"], "subject": PROGRAM, "ask": QUESTION["ask"]}], "examples": [
        {"subject": PROGRAM, "name": n, "awkward": n == "narrow", "rule": "Plants go on a grid of the spacing", "input": {"bed": BEDS[n][0]},
         "expected": {"values": (wrong or {}).get(n, BEDS[n][1])}, "rests_on": [rests_on],
         "walk_through": {"given": f"the {n} bed", "rule": "your rule", "result": "that many plants"}} for n in names]}}


def placed(sources: dict[str, str], *, wrong: dict[str, dict] | None = None, texts: dict[str, str] | None = None) -> dict:
    """examples_place's response: every case in the program's folder, from its source (supplied, guided or drafted)."""
    files, rows = {}, []
    for n, source in sources.items():
        about: dict[str, Any] = {"source": "owner" if source == "supplied" else source, "awkward": n == "narrow"}
        if source == "supplied":
            files[f"{EXAMPLES}/{n}/inputs/bed.json"] = (texts or {}).get(n, owner_text(n))
            about["from"] = {"inputs/bed.json": owner_file(n)}
        else:
            files[f"{EXAMPLES}/{n}/input.json"] = json.dumps({"bed": BEDS[n][0]})
        if source == "guided":
            about |= {"rests_on": [QUESTION["id"]], "confirmed": {"owner_words": NOTE}}
        files[f"{EXAMPLES}/{n}/expected.json"] = json.dumps((wrong or {}).get(n, BEDS[n][1]))
        files[f"{EXAMPLES}/{n}/about.json"] = json.dumps(about)
        rows.append({"name": n, "source": source, "awkward": n == "narrow", "says": f"The {n} bed.", "slot": n, "approval_ref": "the owner's approval"})
    return {"commit_files": files, "output": {"programs": [{"program": PROGRAM, "examples": rows}], "summary": "Examples placed", "unfilled": [],
                                              "cases": [{"program": PROGRAM, "case": r["name"], "source": r["source"], "slot": r["slot"]} for r in rows]}}


def judged(source: str, *names: str, reject: dict[str, str] | None = None, outcome: str = "correct_here") -> dict:
    """The owner's word on one source's cases."""
    return {"source": source, "owner_words": NOTE, "cases": [
        {"program": PROGRAM, "case": n, **({"outcome": outcome, "note": reject[n]} if n in (reject or {}) else {"outcome": "stands"})} for n in names]}


def set_approved(**rejected: str) -> dict:
    rows = [{"case": c, "note": note, "replace": "another_source"} for c, note in rejected.items()]
    return {"programs": [{"program": PROGRAM, "approved": not rows, "owner_words": NOTE, **({"rejected": rows} if rows else {})}]}


def built(text: str = COUNT_PY, **more: str) -> dict:
    return {"commit_files": {f"recipes/drafts/{SLUG}/programs/{PROGRAM}/{PROGRAM}.py": text, **more},
            "output": {"program": PROGRAM, "examples": [{"name": n, "says": f"The {n} bed."} for n in BEDS], "needs": "Python, nothing else",
                       "touches": "does not open your files and does not use the internet", "summary": "built"}}


CHECKED = {"output": {"reports": [{"program": PROGRAM, "command": "baton programs examples", "passed": True, "report": {"ok": True}}]}}
ALL_TESTED = {"output": {"programs": [{"program": PROGRAM, "command": "baton programs test", "exit_code": 0, "output": "ok", "examples": list(BEDS),
                                       "needs": "Python", "touches": "nothing"}]}}


def engineered(approach: str = "simple", **over: Any) -> dict:
    """Every worker's response for an engineered build whose program and examples go straight through."""
    base = {"program_build": built(), "program_review": CLEAN, "examples_check": CHECKED, "built_programs_check": ALL_TESTED,
            "guided_examples~review": CLEAN, "examples_draft~review": CLEAN}
    return script(STAGES, approach, "engineered", **{**{k.replace("~", "__"): v for k, v in base.items()}, **over})
