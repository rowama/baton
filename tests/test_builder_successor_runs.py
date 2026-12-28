"""recipe-builder@24 end to end (change 2026-12-builder-successor): scripted workers and owner, the real checks and programs."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baton import recipe_check
from baton.recipe import build_plan, load_recipe

import builderkit as k
from projectkit import git
from realkit import run_events


@pytest.fixture
def project_with(tmp_path, monkeypatch):
    return lambda table: k.make_builder_project(tmp_path, monkeypatch, table)


def failures(project: Path, run: str) -> list[tuple[str, str]]:
    return [(k.plain(e["step_path"]), json.dumps(e["data"])) for e in run_events(project, run) if e["type"] in ("gate_failed", "result_rejected")]


def handed_on(project: Path, run: str) -> dict[str, tuple[str, int]]:
    """Each record this run handed on once accepted: how it was kept, and its version."""
    return {m["role"]: (m["kept"], m["version"]) for e in run_events(project, run) if e["type"] == "records_accepted" for m in e["data"]["members"]}


def assert_draft_is_ready(project: Path, slug: str = k.SLUG) -> None:
    pkg, ledger = project / "recipes" / "drafts" / slug, project / "recipes" / "ledgers" / f"{slug}.ledger.json"
    loaded = load_recipe(pkg)
    assert loaded.recipe.provenance == "scratch" and build_plan(loaded).levels
    assert recipe_check.check(pkg, ledger, require_discovery=True, require_handoff=True) == []
    assert not list((project / "recipes" / "drafts").glob("*.ledger.json"))  # never inside the kept folder (Decision 0246)
    assert not git(project, "status", "--porcelain", "--", "recipes").strip(), "the draft and its ledger are committed"


def build(project_with, table: dict, approach: str = "simple", software: str = "none", **kw):
    cli, project, _ = project_with(table)
    run = k.start(cli)
    person = {"initial_approval": k.confirmed(approach, software), **kw.pop("person", {})}
    return cli, project, run, k.BuilderDirector(cli, project, run, person=person, **kw)


TAIL = ["package_generation", "final_checks", "conformance_check", "rule_gap_review", "walkthrough", "update_list", "owner_acceptance"]
ALL_FIRST = {"recipe_draft": ("changed", 1), "recipe_ledger": ("changed", 1), "backlog": ("changed", 1)}  # the list for later starts empty


@pytest.mark.slow
def test_a_simple_build_hands_on_the_draft_and_its_ledger_once_accepted(project_with):
    cli, project, run, d = build(project_with, k.script([k.SURVEY, k.PLAN, k.PLANT]))
    st = d.drive(until="owner_acceptance")
    assert not handed_on(project, run)  # nothing is handed on before the owner accepts
    st = d.drive()
    assert st["state"] == "completed" and failures(project, run) == []
    assert d.steps == ["intake", "initial_approval", "shape/i1/design", "shape/i1/audit", *TAIL]
    # The goal, the two ratings, keeping the first version, and the three questions at acceptance.
    assert d.owner_decisions == [("initial_approval", "approve")] * 2 + [("owner_acceptance", "approve")] * 4
    assert handed_on(project, run) == ALL_FIRST
    assert_draft_is_ready(project)
    assert run_events(project, run)[0]["data"]["workstream"]["id"] == k.BODY


@pytest.mark.slow
def test_a_quick_request_ends_with_a_guide_and_leaves_the_records_unchanged(project_with):
    """Criterion 3 on the builder itself: nothing is designed, so nothing waits to be accepted."""
    cli, project, _ = project_with({"intake": k.intake("quick"), "guide_write": [k.guide_written(k.GUIDE.partition("## What to ask")[0]), k.guide_written()],
                                    "guide_approval~review": k.CLEAN})
    run = k.start(cli, k.WATER)
    d = k.BuilderDirector(cli, project, run, person={
        "initial_approval": k.confirmed("quick"), "guide_approval": {"output": {"published": True}, "artifacts": {"quick_guide": k.GUIDE}}})
    st = d.drive()
    assert st["state"] == "completed" and st["ratings"] == {"approach": "quick", "software": "none"}
    assert d.steps == ["intake", "initial_approval", "guide_write", "guide_write", "guide_approval", "guide_approval~review"]
    ((step, why),) = failures(project, run)
    assert step == "guide_write" and "missing the section '## What to ask the owner'" in why
    assert (project / "guides" / "water-stand-plan.md").read_text(encoding="utf-8") == k.GUIDE
    unchanged = {e["data"]["role"]: e["data"]["reason"] for e in run_events(project, run) if e["type"] == "output_unchanged"}
    assert unchanged["recipe_draft"] == unchanged["recipe_ledger"] == "skipped" and handed_on(project, run) == {}
    assert not (project / "recipes" / "drafts").exists()


@pytest.mark.slow
def test_a_standard_build_researches_redesigns_and_refuses_a_package_that_differs_from_the_design(project_with):
    ledger = [*k.LEDGER, k.SOIL]
    stages = [k.SURVEY, k.PLAN, k.PLANT]
    extra = {"ledger": [*ledger, {**k.SOIL, "id": "R9"}], "discovery": [k.NONE_NEEDED], "handoff": None}
    cli, project, run, d = build(project_with, k.script(
        stages, "standard", ledger=ledger, audit=[k.finding("Nobody says who waters the bed"), k.CLEAN],
        design=[k.design(stages, ledger, f"Survey then plant, take {n}") for n in (1, 2, 3)],
        package_generation=[k.generated(stages, ledger, ledger_file=extra), k.generated(stages, ledger, level="low"), k.generated(stages, ledger)]),
        "standard", decisions={"design_approval": [("reject", "Say when to water it."), ("approve", k.NOTE)]})
    st = d.drive()
    assert st["state"] == "completed" and st["ratings"]["approach"] == "standard"
    assert d.steps == ["intake", "initial_approval", "research", "shape/i1/design", "shape/i1/audit", "shape/i2/design", "shape/i2/audit", "design_approval",
                       "shape/i3/design", "shape/i3/audit", "design_approval", *["package_generation"] * 3, *TAIL[1:]]
    audit, owner, altered, level = failures(project, run)
    assert audit[0] == "shape/i1/audit" and "Nobody says who waters the bed" in audit[1]
    assert owner[0] == "design_approval" and "Say when to water it." in owner[1]
    assert altered[0] == level[0] == "package_generation"
    assert "the ledger file\'s ledger is not the approved design\'s, copied exactly" in altered[1].replace("\\'", "'")
    assert "plan: reasoning i" in level[1]
    assert handed_on(project, run) == ALL_FIRST
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_a_complex_build_with_a_simple_program_is_reviewed_whole(project_with):
    stages = [k.SURVEY, k.SIMPLE_COUNT, k.PLANT]
    cli, project, run, d = build(project_with, k.script(
        stages, "complex", "simple", package_generation=[k.generated(stages, script=k.WRONG_PY), k.generated(stages)]), "complex", "simple")
    st = d.drive()
    assert st["state"] == "completed" and st["ratings"] == {"approach": "complex", "software": "simple"}
    assert d.steps == ["intake", "initial_approval", "research", "shape/i1/design", "shape/i1/audit", "design_approval", "package_generation",
                       *TAIL[:4], "package_review", *TAIL[4:]]
    ((step, why),) = failures(project, run)  # the draft whose program gives the wrong number never leaves its writer
    assert step == "package_generation" and "expected 12, the program gave 18" in why
    assert handed_on(project, run) == ALL_FIRST
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_a_defect_the_rule_check_finds_goes_back_to_the_writer(project_with):
    stages = [k.SURVEY, k.PLAN, k.PLANT]
    cli, project, run, d = build(project_with, k.script(
        stages, package_generation=[k.generated([k.SURVEY, k.PLANT]), k.generated(stages)], final_checks=k.final_checks(stages)))
    st = d.drive()
    assert d.steps == [*["intake", "initial_approval", "shape/i1/design", "shape/i1/audit"], *TAIL[:3], *TAIL]
    ((step, why),) = failures(project, run)
    assert step == "conformance_check" and "expected a package step for plan" in why
    assert st["state"] == "completed" and handed_on(project, run) == ALL_FIRST


@pytest.mark.slow
def test_each_no_at_acceptance_goes_to_the_stage_that_can_fix_it(project_with):
    stages = [k.SURVEY, k.PLANT]
    A = ("approve", k.NOTE)
    cli, project, run, d = build(project_with, k.script(stages), decisions={"owner_acceptance": [
        A, A, A, ("reject", "Explain the survey better."), A, A, ("reject", "Shorter prompts."), A, ("reject", "Ask me before planting."), A]})
    st = d.drive()
    assert st["state"] == "completed" and handed_on(project, run) == ALL_FIRST
    ends = ["walkthrough", "owner_acceptance"]
    assert d.steps == ["intake", "initial_approval", "shape/i1/design", "shape/i1/audit", *TAIL, *ends, *TAIL, "shape/i2/design", "shape/i2/audit", *TAIL]
    assert [json.loads(why)["reasons"] for _, why in failures(project, run)] == [
        [f"the owner did not approve: {note}"] for note in ("Explain the survey better.", "Shorter prompts.", "Ask me before planting.")]


@pytest.mark.slow
def test_a_second_build_starts_from_the_accepted_draft(project_with):
    stages, two = [k.SURVEY, k.PLANT], [k.SURVEY, k.PLAN, k.PLANT]
    changes = [{"path": p, "change": c, "reason": "The plan stage is new."} for p, c in
               (("recipe.yaml", "changed"), ("prompts/plan.md", "added"), ("schemas/plan_out.json", "added"))]
    second = {"slug": "flower-bed-again", "version": 2, "previous": k.SLUG}
    cli, project, _ = project_with({**k.script(stages), "design": [k.design(stages), k.design(two)], "final_checks": [k.final_checks(stages), k.final_checks(two, second["slug"])],
                                    "package_generation": [k.generated(stages), k.generated(two, changes=changes[:2], **second), k.generated(two, changes=changes, **second)]})
    one = k.start(cli)
    assert k.BuilderDirector(cli, project, one, person={"initial_approval": k.confirmed()}).drive()["state"] == "completed"
    run = k.start(cli, {**k.INPUTS, "title": "Flower bed again"})
    d = k.BuilderDirector(cli, project, run, person={"initial_approval": k.confirmed()})
    assert d.drive()["state"] == "completed"
    ((step, why),) = failures(project, run)
    assert step == "package_generation" and "schemas/plan_out.json: the change list says nothing, the files say added" in why
    assert d.owner_decisions[2:] == [("owner_acceptance", "approve")] * 3  # keeping the first version was asked in the first build only
    assert handed_on(project, run) == {"recipe_draft": ("changed", 2), "recipe_ledger": ("changed", 1)}
    assert (project / "recipes" / "drafts" / k.SLUG / "recipe.yaml").is_file()  # the first build's folder stays beside it
    assert_draft_is_ready(project, second["slug"])


@pytest.mark.slow
def test_two_builds_are_designed_together_and_take_turns_to_write(project_with):
    stages = [k.SURVEY, k.PLANT]
    cli, project, _ = project_with({**k.script(stages), "final_checks": [k.final_checks(stages), k.final_checks(stages, "herb-bed")],
                                    "package_generation": [k.generated(stages), k.generated(stages, slug="herb-bed", recipe_id="herb-bed")]})
    one = k.start(cli)
    first = k.BuilderDirector(cli, project, one, person={"initial_approval": k.confirmed()})
    first.drive(until="final_checks")
    run = k.start(cli, {**k.INPUTS, "title": "Herb bed"})
    d = k.BuilderDirector(cli, project, run, person={"initial_approval": k.confirmed()})
    d.drive(until="package_generation")
    held = cli.run("dispatch", run, "package_generation", "--worker", "builder", "--wait")
    assert [(w["role"], w["run"]) for w in held["waiting_on_lease"]] == [("recipe_draft", one)]
    assert first.drive()["state"] == "completed"  # nothing it wrote was touched by the other build
    d.drive()
    # The first build's list for later was accepted meanwhile, so this one's closing step runs again to merge it.
    assert d.steps == ["intake", "initial_approval", "shape/i1/design", "shape/i1/audit", *TAIL[:-1], "update_list", TAIL[-1]] and failures(project, run) == []
    assert handed_on(project, run) == {"recipe_draft": ("changed", 2), "recipe_ledger": ("changed", 1)}
    for slug in (k.SLUG, "herb-bed"):
        assert_draft_is_ready(project, slug)


def _framed(cli, project, **part) -> tuple[str, dict]:
    from test_conversation import _frame, manual

    fr = _frame(cli, project)
    p = {"id": "process", "label": "A process for planting beds", "description": "A repeatable way to plant a flower bed.", "kind": "project", "produces": "repeatable_process",
         "reasons": ["No listed process covers it"], "proposal": {"recipe": "recipe-builder", "inputs": dict(k.INPUTS)}, **part}
    return fr, manual(cli, project, fr, "frame", {"goal": "Plant flower beds properly.", "parts": [p], "assumptions": []})


@pytest.mark.slow
def test_framing_starts_the_builder_only_in_the_body_of_work_it_keeps_its_drafts_in(tmp_path):
    """The builder keeps its drafts as a bundle, so a framed part without a body of work is a gap, as `start` refuses it."""
    from test_conversation import fresh

    cli, project = fresh(tmp_path)
    fr, out = _framed(cli, project)
    (choice,) = [o for p in out["pending_decisions"] for o in p.get("options") or [] if o["decision"] == "select"]
    assert "can't start yet" in choice["next"][0]["next"] and "belongs to a named body of work" in choice["next"][0]["next"]
    sel = cli.run("decide", fr, "frame", "select", "--items", "process", "--note", "Yes, build that process.")
    assert sel["runs"] == [] and "named body of work" in sel["gaps"][0]["reason"]

    k.set_up(cli)
    fr, _ = _framed(cli, project, workstream=k.BODY)
    sel = cli("decide", fr, "frame", "select", "--items", "process", "--note", "Yes, build that process.", expect=None).payload
    assert [(r["part"], r["recipe"]) for r in sel["runs"]] == [("process", "recipe-builder@25")] and sel["gaps"] == []
    assert run_events(project, sel["runs"][0]["run"])[0]["data"]["workstream"]["id"] == k.BODY


@pytest.mark.slow
def test_one_confirmation_adds_the_builder_and_reaches_its_first_question(tmp_path):
    """Criterion 7: what the Director's skill says to run after the owner's one yes, in a project that never had the builder."""
    import re

    from conftest import ROOT
    from test_conversation import fresh

    skill = (ROOT / "skills" / "baton-director" / "SKILL.md").read_text(encoding="utf-8")
    (rule,) = [ln for ln in skill.splitlines() if ln.startswith("4a. ")]
    said = re.findall(r"`((?:vendor|workstream set|start) recipe[^`]*)`", rule)
    assert [c.split()[0] for c in said] == ["vendor", "workstream", "start"]
    cli, project = fresh(tmp_path)
    asked = cli("vendor", "recipe-builder", "--note", "Add the recipe builder.", expect=4).payload  # the programs need their own yes: hence one question that names them
    assert {f["program"] for f in asked["flags"] if f["code"] == "program"} == set(k.PROGRAMS)
    yes = "Yes, add it and start with my description."
    cli.run("vendor", "recipe-builder", "--approved", "--note", yes)
    cli.run("workstream", "set", "recipes", "--name", "the processes we build", "--recipe", "recipe-builder",
            "--record", "context", "--record", "earlier_plan", "--record", "backlog", "--note", yes)
    for flag in ("--approved", "--record context", "--record earlier_plan", "--record backlog", "--workstream recipes"):
        assert flag in " ".join(said), flag
    run = cli.run("start", "recipe-builder", "--workstream", "recipes", "--inputs", json.dumps(k.INPUTS))["run_id"]
    st = cli.run("status", run)  # exit 0: nothing more is asked of the owner before the builder has read their description
    assert st["pending_decisions"] == [] and st["ready"] == ["intake"]
