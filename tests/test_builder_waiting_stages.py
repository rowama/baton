"""Change 2026-12-builder-waiting-stages (Decisions 0218, 0219, 0221): recipe-builder@20 designs stages that wait for
something outside the process, and how the process learns it happened."""

from __future__ import annotations

import copy
import json
import re
from pathlib import Path

import pytest
from test_recipe_builder import AI_STAGE, PERSON, PROGRAM_STAGE, RULES, design_valid

from baton.recipe import load_recipe

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "examples" / "recipes" / "recipe-builder"
V19 = ROOT / "tests" / "fixtures" / "recipes" / "recipe-builder-v19"


def _example(name: str, met: bool, **given) -> dict:
    return {"name": name, "input": {}, "expected": {"met": met}, "says": "What it shows.", **given}


def _program(workspace: str) -> dict:
    return {"id": "look", "does": "Says whether it has happened.", "input": "what the job gave", "output": "whether it has happened",
            "reach": {"workspace": workspace, "network": False, "secrets": []}, "examples": [_example("not-yet", False), _example("done", True)]}


ENGINEERED = {"id": "look", "kind": "engineered", "does": "Reads the permit page.", "input": "the permit number", "output": "its status",
              "reach": {"workspace": "none", "network": True, "secrets": []},
              "in_out": "in: the permit number; out: whether it is settled, and how",
              "contract": {"input_schema": {}, "output_schema": {}, "packages": [], "budget_reason": "One command that reads one page."},
              "examples_needed": [{"name": n, "what": "A saved page and what it means.", "awkward": n == "odd"} for n in ("granted", "pending", "odd")]}

NEEDS = {"date": {"date_from": "the run input start_date"}, "source": {"source": "The council's permit page"},
         "report": {"report": {"place_input": "hoa_answer_file", "holds": "the answer and its date"}}}


def waiting(signal: str, *, program: dict | None = None, **wait) -> dict:
    """A valid waiting stage for ``signal``; a ``wait`` field given as None is left out."""
    default = ENGINEERED if signal == "source" else _program("read" if signal == "report" else "none")
    fields = {"for": "The HOA's answer to the plan", "signal": signal, "lives": "In the HOA's letter", "until": "30d",
              "on_expire": "escalate", **NEEDS[signal], **wait}
    return {**PROGRAM_STAGE, "traits": RULES, "program": copy.deepcopy(program or default),
            "wait": {k: v for k, v in fields.items() if v is not None}}


def read(*parts: str) -> str:
    return " ".join(BUILDER.joinpath(*parts).read_text(encoding="utf-8").split())


def test_v20_loads_and_v19_is_kept_as_a_fixture_without_waits():
    loaded = load_recipe(BUILDER)
    assert loaded.recipe.ref == "recipe-builder@24" and not loaded.warnings
    assert load_recipe(V19).recipe.ref == "recipe-builder@19"
    old = json.loads((V19 / "schemas" / "design_out.json").read_text(encoding="utf-8"))
    assert "wait" not in old["properties"]["stages"]["items"]["properties"]


@pytest.mark.parametrize("signal", ["date", "source", "report"])
def test_a_wait_names_what_its_signal_needs_and_nothing_of_another_signal(signal):
    assert design_valid(waiting(signal)) and design_valid(waiting(signal, every="1d"))
    (field,) = NEEDS[signal]
    assert not design_valid(waiting(signal, **{field: None}))
    other = "date" if signal != "date" else "report"
    assert not design_valid(waiting(signal, **NEEDS[other]))


@pytest.mark.parametrize("field", ["for", "signal", "lives", "until", "on_expire"])
def test_a_wait_says_what_for_where_it_lives_how_long_and_what_then(field):
    stage = waiting("report")
    del stage["wait"][field]
    assert not design_valid(stage)


def test_only_a_program_waits_and_its_check_changes_nothing():
    wait = waiting("report")["wait"]
    assert not design_valid({**PERSON, "wait": wait}) and not design_valid({**AI_STAGE, "wait": wait})
    for trait, value in (("effect", "reversible"), ("repeatable", "not_required"), ("check", "judgment")):
        assert not design_valid({**waiting("report"), "traits": {**RULES, trait: value}})


def test_the_signal_the_programs_kind_and_its_reach_agree():
    assert not design_valid(waiting("date", program=_program("read")))
    assert not design_valid(waiting("report", program=_program("none")))
    assert not design_valid(waiting("source", program=_program("none")))  # a simple check reaches no network (0219, item 3)
    for signal in ("date", "report"):
        assert not design_valid(waiting(signal, program=ENGINEERED))
        online = _program("read" if signal == "report" else "none")
        online["reach"]["network"] = True
        assert not design_valid(waiting(signal, program=online))
    offline = copy.deepcopy(ENGINEERED)
    offline["reach"]["network"] = False
    assert not design_valid(waiting("source", program=offline))


def test_a_simple_check_has_an_example_met_and_one_not_and_may_show_the_project_files_it_finds():
    program = _program("read")
    program["examples"][1]["workspace"] = {"answers/fence.json": '{"answer": "approved"}'}
    assert design_valid(waiting("report", program=program))
    for keep in (0, 1):
        assert not design_valid(waiting("report", program={**program, "examples": [program["examples"][keep]]}))


def test_every_wait_ends_and_going_on_without_it_needs_a_reason():
    assert design_valid(waiting("date", on_expire="skip", expire_reason="The order can go in without it."))
    assert not design_valid(waiting("date", on_expire="skip"))
    assert not design_valid(waiting("date", expire_reason="x"))
    for bad in ("0d", "a month", "30", "d"):
        assert not design_valid(waiting("date", until=bad)) and not design_valid(waiting("date", every=bad))


def test_a_reports_place_is_a_run_input_not_a_path():
    assert not design_valid(waiting("report", report={"place_input": "answers/hoa.json", "holds": "the answer"}))


def test_the_patterns_and_the_design_prompt_teach_waits():
    patterns, design = read("static", "patterns.md"), read("prompts", "design.md")
    shape = patterns[patterns.index("## 12. Waiting for the outside world"):]
    for said in ("not a person's stage that relies on someone noticing", "Each job has its own report file", "A refusal is an answer",
                 "Milestones, not tasks", "Dates come from the job", "Every wait ends", "it cannot switch them on or off"):
        assert said in shape, said
    for signal in ("date", "source", "report"):
        assert f"- `{signal}`: " in shape
    assert "the answer, not the answer hoped for" in design and "Never fix a date or a report's path in the process" in design
    assert "For each wait: what the process waits for, how it will learn it happened" in design
    assert "longer than 30 days" in design
    # At a ceiling below the wait's needs (criterion 10; Decision 0219, item 3).
    assert "A wait is one of them: a person then watches for it" in design
    assert "a wait whose information lives in an outside service is a `report`, and the document says so" in design


def test_the_profile_recommends_small_programs_for_a_process_that_mostly_waits():
    """Decision 0221: a wait needs a check, so a ceiling of ``none`` would make every wait a person's to notice."""
    profile = read("prompts", "intake.md")
    assert "or when the process mostly waits for things outside it (an approval, a delivery, a signature, a date)" in profile
    assert "Say that in the reason, and what the process waits for." in profile
    assert "Waiting alone is never a reason for `engineered`." in profile


def test_readiness_audits_waits_and_the_audit_looks_for_them():
    rubric = (BUILDER / "static" / "readiness.md").read_text(encoding="utf-8")
    rows = {int(m[1]): m[2] for m in re.finditer(r"^\| (\d+) \| (.*) \| high \|$", rubric, re.M)}
    for number, said in {41: "relies on someone noticing", 42: "never a path fixed in the process", 43: "no waiting stage for each task",
                         44: "No date a wait depends on is written into the process", 45: "`skip` is used only where",
                         46: "an owner decision follows the wait"}.items():
        assert said in rows[number], number
    assert "40 to 47" in read("prompts", "audit.md")


def test_a_check_others_could_share_is_reported_as_a_kind_of_feedback_a_worker_may_give():
    from baton.sme import WORKER_KINDS

    assert '`{"kind": "waste", "text": ...}`' in read("prompts", "design.md") and "waste" in WORKER_KINDS


# -- what generate writes (Slice 2) -----------------------------------------------------------------------------

HOA = ROOT / "tests" / "fixtures" / "recipes" / "hoa-project"  # a generated recipe in the shape generate.md describes


def test_generate_the_review_and_the_walkthrough_carry_each_wait():
    generate, rubric = read("prompts", "package_generation.md"), read("static", "package_review_rubric.md")
    walkthrough = read("prompts", "walkthrough.md")  # written from the finished package since @24
    for said in ("`wait: { until, every, on_expire }`, copied from the design", "leaves out `met`", "use a new place for each job",
                 "refuses a place outside the project", "never the wait's"):
        assert said in generate, said
    for said in ("**What this process waits for:**", "this computer can also look regularly if they want it to", "longer than 30 days"):
        assert said in walkthrough, said
    assert "A wait in the design that the package lacks" in rubric and "A waiting step whose check can end the wait wrongly" in rubric
    assert "The walkthrough leaves out a wait" in rubric


def test_a_recipe_with_a_report_wait_and_a_date_wait_loads_in_the_shape_generate_writes():
    loaded = load_recipe(HOA)
    assert loaded.warnings == []
    steps = {s.id: s for s in loaded.recipe.steps}
    waits = {i: (s.program, s.workspace, s.wait.until, s.wait.on_expire) for i, s in steps.items() if s.wait}
    assert waits == {"hoa_answer": ("report_answer", "read", "30d", "escalate"), "start_day": ("date_reached", "none", "90d", "escalate")}
    inputs = json.loads((HOA / "schemas" / "run_inputs.json").read_text(encoding="utf-8"))
    assert {"hoa_answer_file", "start_date"} <= set(inputs["required"])
    assert "Use a new place for each job" in inputs["properties"]["hoa_answer_file"]["description"]
    for step in ("hoa_answer", "start_day"):
        schema = json.loads((HOA / "schemas" / f"{step}_out.json").read_text(encoding="utf-8"))
        assert "met" not in schema["properties"]
    assert steps["start_day"].only_if == "steps.go_ahead.output.go"  # the owner's decision, never the wait's finding


@pytest.mark.slow
def test_its_checks_pass_their_examples_met_and_not_met(tmp_path):
    from baton.program_test import run_program_examples

    outcomes = run_program_examples(load_recipe(HOA).programs, tmp_path / "home", require_examples=True, repeat=2)
    assert {o.program: len(o.examples) for o in outcomes} == {"report_answer": 4, "date_reached": 2}
    assert all(o.ok for o in outcomes), [o.as_dict() for o in outcomes]
