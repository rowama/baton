"""Recipe-builder decides for every process whether it keeps a list for later, and ships the backlog kit when it does
(change 2026-12-backlog, slices 5 and 6; §5.7, §5.9; Decisions 0249, 0250), and keeps one of its own."""

from __future__ import annotations

import copy
import importlib.util
import json
from pathlib import Path

import pytest
import yaml

import builderkit as k
from baton import recipe_check
from baton.recipe import load_recipe
from conftest import ROOT
from projectkit import git
from test_builder_successor_runs import assert_draft_is_ready, build, failures, project_with  # noqa: F401  (a fixture)

KIT = ROOT / "examples" / "kits" / "backlog"
KEEPS = {"keeps": True, "reason": "Next season's bed starts from this one, so what you put off now can go in then."}

UPDATE = {"id": "update_list", "title": "Bring the list for later up to date", "done_by": "ai", "kit": "backlog", "for": ["backlog"],
          "needs": ["site notes", "the list for later"], "hands_on": ["the list for later"], "on_failure": "revise",
          "traits": {**k.BY_HAND, "effect": "reversible", "basis": "It weighs what was done against what was asked; the list is kept in versions."},
          "acceptance": {"kind": "rule", "what": "Only what the job closed, explained or added has changed on the list."},
          "reasoning": {"level": "medium", "reason": "It compares the work with a short list."}}
STAGES = [k.SURVEY, UPDATE, k.PLANT]
RECORD = {"role": "backlog", "holds": "What was put off for later seasons", "standing": True, "optional": True, "default": "active",
          "default_reason": KEEPS["reason"], "produced_by": "update_list", "update": "Marks what was done, says why the rest is open, adds what was put off",
          "truth": {"level": "shape", "reason": "You see the changes before accepting, and choose from the list again"},
          "concurrency": {"strategy": "reconcile", "reason": "Items are independent of each other", "decided_by": "builder"},
          "establish": {"how": "The closing stage starts it", "proportion": "One line for each thing put off"}}
HANDOFF = {"records": [RECORD], "reads": [], "adoption": {"needs": "none", "reason": "There is nothing to map"}}


def designed(**over) -> dict:
    out = copy.deepcopy(k.design(STAGES))
    out["output"].update({"later_list": KEEPS, "handoff": HANDOFF, **over})
    return out


def package(edit: str | None = None) -> dict[str, str]:
    """The flower bed's package with the closing step the kit asks for (``edit``: a kit file changed on the way)."""
    files = k.package([k.SURVEY, k.PLANT])
    doc = yaml.safe_load(files["recipe.yaml"])
    survey, plant = doc["steps"]
    items = {"name": "backlog_items", "from": "run.inputs.backlog_items", "required": False}
    now = {"name": "backlog", "from": "project.backlog", "required": False}
    survey["inputs"] = [now, items]
    plant["depends_on"] = ["survey", "update_list"]
    plant["gates"].append({"type": "human", "prompt": "Is the bed planted as wanted?"})
    doc["steps"].insert(1, {
        "id": "update_list", "title": UPDATE["title"], "depends_on": ["survey"], "for": ["backlog"], "effect": "none",
        "requires": {"capabilities": ["structured_output", "long_form_writing"], "tier": "standard", "reasoning": "medium"},
        "prompt": "static/backlog/prompt.md", "output_schema": "static/backlog/result.schema.json",
        "inputs": [{"name": "guide", "from": "static.backlog/guide.md", "required": True}, now, items,
                   {"name": "survey", "from": "steps.survey.output", "required": True}],
        "artifacts": [{"name": "backlog", "required": False, "media_type": "text/csv", "publish": {"to": "{{ paths.backlog }}/backlog.csv"}}],
        "gates": [{"type": "schema"}, {"type": "script", "run": "baton backlog check --result"}]})
    offered = {"optional": True, "default": "active", "default_reason": KEEPS["reason"]}
    doc["project_inputs"] = [{"role": "backlog", "description": RECORD["holds"], "required": False, **offered}]
    doc["project_outputs"] = [{"role": "backlog", "description": RECORD["holds"], "from": "steps.update_list.artifacts.backlog", "standing": True,
                               "media_type": "text/csv", "concurrency": "reconcile", "format": 1, **offered, "accept": {"at": "plant", "owner_gate": 1}}]
    files["recipe.yaml"] = yaml.safe_dump(doc, sort_keys=False)
    inputs = json.loads(files["schemas/run_inputs.json"])
    inputs["properties"]["backlog_items"] = {"type": "array", "items": {"type": "string"}, "description": "The items of the list this job takes on"}
    files["schemas/run_inputs.json"] = json.dumps(inputs)
    for f in KIT.iterdir():
        files[f"static/backlog/{f.name}"] = f.read_text(encoding="utf-8") + ("\nBe quick.\n" if f.name == edit else "")
    return files


def generated(edit: str | None = None) -> dict:
    record = {"ledger": k.LEDGER, "discovery": [k.NONE_NEEDED], "handoff": HANDOFF}
    out = k.generated([k.SURVEY, k.PLANT], ledger_file=record)
    out["commit_files"].update({f"recipes/drafts/{k.SLUG}/{p}": t for p, t in package(edit).items()})
    return out


# -- What the package says -------------------------------------------------------------------------


def test_the_builder_carries_an_exact_copy_of_the_kit_and_gives_it_to_the_writer():
    copy_ = k.BUILDER / "static" / "backlog"
    assert {p.name: p.read_bytes() for p in copy_.iterdir()} == {p.name: p.read_bytes() for p in KIT.iterdir()}
    assert recipe_check.kit_problems(k.BUILDER) == []
    writer = next(s for s in load_recipe(k.BUILDER).recipe.steps if s.id == "package_generation")
    given = {i.from_.removeprefix("static.backlog/"): i.name for i in writer.inputs if i.from_.startswith("static.backlog/")}
    prompt = (k.BUILDER / "prompts" / "package_generation.md").read_text(encoding="utf-8")
    assert set(given) == {p.name for p in KIT.iterdir()} and all(f"`{name}`" in prompt for name in given.values())


def test_every_design_says_whether_the_process_keeps_a_list_for_later():
    from jsonschema import Draft202012Validator

    schema = json.loads((k.BUILDER / "schemas" / "design_out.json").read_text(encoding="utf-8"))
    said = Draft202012Validator({**schema, "properties": {"later_list": schema["properties"]["later_list"]}, "required": ["later_list"]})
    assert said.is_valid({"later_list": k.ALONE}) and not said.is_valid({}) and not said.is_valid({"later_list": {"keeps": False}})
    assert Draft202012Validator(schema).is_valid(designed()["output"])

    def read(*p: str) -> str:
        return " ".join(k.BUILDER.joinpath(*p).read_text(encoding="utf-8").split())

    patterns, design = read("static", "patterns.md"), read("prompts", "design.md")
    assert "## 13. A list for later" in patterns and "No stage ranks the items, suggests an order" in patterns
    assert "For every process, decide whether" in design and "do not ask about it separately" in design
    for n in (54, 55, 56):
        assert f"| {n} |" in read("static", "readiness.md")
    assert "54 to 56" in read("prompts", "audit.md")
    assert "**A list for later**" in read("prompts", "design_approval.md") and "**A list for later:**" in read("prompts", "walkthrough.md")


def test_what_the_design_says_must_match_its_stages_and_records(monkeypatch, capsys):
    spec = importlib.util.spec_from_file_location("package_checks", k.BUILDER / "static" / "package_checks.py")
    checks = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(checks)
    monkeypatch.setenv("BATON_STEP_PATH", "shape/i1/design")

    def problems(output: dict) -> str:
        monkeypatch.setattr(checks, "latest", lambda step: (Path("."), output))
        try:
            checks.main(["package_checks.py", "later_list"])
        except SystemExit:
            return capsys.readouterr().out
        capsys.readouterr()
        return ""

    good = designed()["output"]
    assert problems(good) == "" and problems(k.design([k.SURVEY])["output"]) == ""
    says_none = problems({**good, "later_list": k.ALONE})
    assert "but stage update_list is built on the backlog kit" in says_none and "handoff offers a backlog record" in says_none
    bare = problems({**good, "stages": [k.SURVEY], "handoff": None})
    assert "exactly one closing stage has `kit: backlog`, not 0" in bare and "handoff offers no backlog record" in bare
    shared = {k_: v for k_, v in UPDATE.items() if k_ != "for"}
    assert "its `for` is [backlog]" in problems({**good, "stages": [k.SURVEY, shared]})
    off = {**RECORD, "default": "inactive", "produced_by": "survey", "concurrency": {**RECORD["concurrency"], "strategy": "append"}}
    said = problems({**good, "handoff": {**HANDOFF, "records": [off]}})
    assert "not survey" in said and 'default: "active"' in said and "concurrency is reconcile" in said


def test_the_kits_closing_step_starts_the_list_so_nothing_else_has_to(tmp_path):
    for rel, text in package().items():
        (tmp_path / rel).parent.mkdir(parents=True, exist_ok=True)
        (tmp_path / rel).write_text(text, encoding="utf-8")
    raw = {"ledger": k.LEDGER, "discovery": [k.NONE_NEEDED], "handoff": HANDOFF}
    assert recipe_check.package_handoff_problems(raw, tmp_path, require=True) == []
    f = tmp_path / "recipe.yaml"
    f.write_text(f.read_text(encoding="utf-8").replace("static/backlog/prompt.md", "prompts/survey.md"), encoding="utf-8")
    assert "nothing establishes it" in "\n".join(recipe_check.package_handoff_problems(raw, tmp_path, require=True))


# -- Builds, end to end ----------------------------------------------------------------------------


@pytest.mark.slow
def test_a_process_whose_jobs_build_on_each_other_ships_the_kit_unedited(project_with):  # noqa: F811
    unmatched = designed(later_list=k.ALONE)
    cli, project, run, d = build(project_with, k.script(
        STAGES, design=[unmatched, designed()], package_generation=[generated("guide.md"), generated()]))
    assert d.drive()["state"] == "completed"
    (first, why), (second, edited) = failures(project, run)
    assert first == "shape/i1/design" and "keeps no list for later, but stage update_list is built on the backlog kit" in why
    assert second == "package_generation" and "kit.modified: static/backlog/guide.md differs from kit backlog@1" in edited
    draft = project / "recipes" / "drafts" / k.SLUG
    assert {p.name: p.read_bytes() for p in (draft / "static" / "backlog").iterdir()} == {p.name: p.read_bytes() for p in KIT.iterdir()}
    assert load_recipe(draft).recipe.optional_roles() == {"backlog"}
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_a_one_off_process_says_why_it_keeps_none(project_with):  # noqa: F811
    cli, project, run, d = build(project_with, k.script([k.SURVEY, k.PLANT]))
    assert d.drive()["state"] == "completed" and failures(project, run) == []
    said = json.loads(k.input_text(project, run, "package_generation", "shaped"))[-1]["outputs"]["design"]
    assert said["later_list"] == k.ALONE and said["handoff"] is None
    draft = project / "recipes" / "drafts" / k.SLUG
    assert not (draft / "static" / "backlog").exists() and load_recipe(draft).recipe.optional_roles() == set()


# -- The builder's own list (slice 6) ---------------------------------------------------------------


def test_only_something_left_out_can_be_put_off_for_later():
    from jsonschema import Draft202012Validator

    v = Draft202012Validator(json.loads((k.BUILDER / "schemas" / "ledger.json").read_text(encoding="utf-8")))
    entry = {"id": "L1", "statement": "A plan for watering", "kind": "requirement", "scope": "class", "basis": "You said later"}
    assert v.is_valid([{**entry, "status": "excluded", "later": True}]) and v.is_valid([{**entry, "status": "excluded"}])
    assert not v.is_valid([{**entry, "status": "inferred", "later": True}]) and not v.is_valid([{**entry, "status": "excluded", "later": False}])


@pytest.mark.slow
def test_what_one_build_put_off_is_offered_at_the_next(project_with):  # noqa: F811
    """Criterion 14: two builds of one process. What was put off reaches the second; what was ruled out does not."""
    from datetime import date

    head = "id,item,kind,status,about,comment,source,added,closed_by"
    later = {"id": "L1", "statement": "A plan for watering", "kind": "requirement", "scope": "class", "status": "excluded", "later": True,
             "basis": "You said the watering can come later."}
    never = {"id": "N1", "statement": "A garden pond", "kind": "requirement", "scope": "class", "status": "excluded", "basis": "You said no pond."}

    def answers(script_file: Path, table: dict, rows: list[str], output: dict) -> None:
        update = {"output": {"closed": [], "left_open": [], "added": [], **output}, "artifacts": {"backlog": "\n".join([head, *rows]) + "\n"}}
        script_file.write_text(json.dumps({**table, "update_list": update}), encoding="utf-8")

    stages = [k.SURVEY, k.PLANT]
    first = k.script(stages, ledger=[*k.LEDGER, later, never])
    cli, project, script_file = project_with(first)
    one = k.start(cli)
    d = k.BuilderDirector(cli, project, one, person={"initial_approval": k.confirmed("simple", "none")})
    d.drive(until="update_list")
    off = f"B1,A plan for watering,,open,flower bed,{later['basis']},job {one},{date.today().isoformat()},"
    answers(script_file, first, [off], {"added": [{"item": later["statement"], "about": "flower bed", "why": later["basis"]}]})
    d.drive(until="owner_acceptance")
    seen = json.loads(k.input_text(project, one, "update_list", "shaped"))[-1]["outputs"]["design"]["ledger"]
    assert [e["id"] for e in seen if e.get("later")] == ["L1"] and "N1" in {e["id"] for e in seen}
    assert cli.run("backlog", "--list", k.BODY)["items"] == []  # nothing counts until the owner accepts
    assert d.drive()["state"] == "completed" and failures(project, one) == []
    (item,) = cli.run("backlog", "--list", k.BODY)["items"]
    assert (item["id"], item["item"], item["status"], item["about"]) == ("B1", "A plan for watering", "open", "flower bed")

    assert git(project, "status", "--porcelain", "--", "recipes", "docs").strip() == ""
    slug = "flower-bed-again"
    writes = k.generated(stages, slug=slug, version=2, previous=k.SLUG, changes=[{"path": "recipe.yaml", "change": "changed", "reason": "A new version."}])
    second = k.script(stages, slug=slug, package_generation=writes)
    script_file.write_text(json.dumps(second), encoding="utf-8")
    two = k.start(cli, {**k.INPUTS, "title": "Flower bed again", "backlog_items": ["B1"]})
    d = k.BuilderDirector(cli, project, two, person={"initial_approval": k.confirmed("simple", "none")})
    d.drive(until="update_list")
    (inst,) = {x["id"] for x in cli.run("status", two)["groups"]["shape"]["instances"]}
    for step in ("intake", f"shape/{inst}/i1/design"):
        assert "A plan for watering" in k.input_text(project, two, step, "backlog"), step
        assert json.loads(k.input_text(project, two, step, "backlog_items")) == ["B1"]
    done = off.rstrip(",").replace(",open,", ",done,").replace(later["basis"], f"{later['basis']} The process now waters the bed.")
    answers(script_file, second, [f"{done},{two}"], {"closed": [{"id": "B1", "why": "The process now waters the bed."}]})
    assert d.drive()["state"] == "completed" and failures(project, two) == []
    (item,) = cli.run("backlog", "--list", k.BODY)["items"]
    assert (item["status"], item["closed_by"]) == ("done", two)
