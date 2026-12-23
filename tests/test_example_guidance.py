"""Change 2026-12-example-guidance (Decision 0200): the owner understands what a program's examples are for, and
can have a spec-by-example expert guide them to examples they sign off."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest
import yaml

from baton import refs
from baton.engine import Api
from baton.example_check import check_examples
from baton.project import init
from baton.recipe import load_recipe, validate_recipe

from projectkit import make_home, packet_dir, write_result
from runkit import Clock, make_recipe

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "examples" / "recipes" / "recipe-builder"
FIXTURES = ROOT / "tests" / "fixtures" / "recipes"
OBJ = {"type": "object"}


# -- Slice 1: steps.<id>.approvals (§5.2) ------------------------------------------


def test_approvals_parses_as_a_step_reference():
    r = refs.parse("steps.profile.approvals")
    assert (r.kind, r.step) == ("step_approvals", "profile")
    with pytest.raises(refs.RefSyntaxError):
        refs.parse("steps.profile.approvals.x")


def _codes(root: Path) -> list[str]:
    _loaded, issues = validate_recipe(root)
    return [i.code for i in issues if i.severity == "error"]


def test_approvals_names_an_ancestor_step_or_group(tmp_path):
    ok = make_recipe(tmp_path / "ok", [
        {"id": "a", "output_schema": "schemas/o.json"},
        {"id": "c", "depends_on": ["a"], "output_schema": "schemas/o.json",
         "inputs": [{"name": "x", "from": "steps.a.approvals", "required": False}]},
    ], schemas={"o.json": OBJ})
    assert _codes(ok) == []  # a group's (steps.shape.approvals) is loaded in recipe-builder@14, below
    bad = make_recipe(tmp_path / "bad", [
        {"id": "a", "output_schema": "schemas/o.json"},
        {"id": "c", "output_schema": "schemas/o.json", "inputs": [{"name": "x", "from": "steps.a.approvals", "required": False}]},
    ], schemas={"o.json": OBJ})
    assert "ref.not_ancestor" in _codes(bad)


PROFILES = """\
alice:
  adapter: manual
  vendor: acme
  capabilities: [structured_output]
  tier: strong
carol:
  adapter: manual
  vendor: zenith
  capabilities: [structured_output]
  tier: strong
dave:
  adapter: manual
  vendor: third
  capabilities: [structured_output]
  tier: strong
"""


def _api(tmp_path: Path, steps: list[dict]) -> tuple[Api, Path, str]:
    recipe = make_recipe(tmp_path / "toy", steps, schemas={"o.json": OBJ})
    root = tmp_path / "proj"
    root.mkdir()
    init(root)
    api = Api.open(root, director_id="alice@host1", home=make_home(tmp_path / "home", PROFILES), clock=Clock())
    api.vendor(recipe)
    return api, root, api.start("toy", {"title": "Guidance"})["run_id"]


def _pass(api: Api, root: Path, run: str, step: str, worker: str) -> dict:
    d = api.dispatch(run, step, worker)
    write_result(packet_dir(root, run, step, d["attempt"]), {})
    return api.submit(run, step)


@pytest.mark.slow
def test_a_later_step_hears_the_owners_words_on_an_earlier_approval(tmp_path):
    api, root, run = _api(tmp_path, [
        {"id": "a", "output_schema": "schemas/o.json",
         "gates": [{"type": "schema"}, {"type": "human", "prompt": "Is this right?"}]},
        {"id": "b", "depends_on": ["a"], "output_schema": "schemas/o.json",
         "inputs": [{"name": "notes", "from": "steps.a.approvals", "required": False}]},
        {"id": "c", "depends_on": ["b"], "output_schema": "schemas/o.json",
         "inputs": [{"name": "notes", "from": "steps.b.approvals", "required": False}]},
    ])
    assert _pass(api, root, run, "a", "alice")["outcome"] == "needs_human"
    api.decide(run, "a", "approve", "Yes, but I will need help with the examples")
    d = api.dispatch(run, "b", "alice")
    pdir = packet_dir(root, run, "b", d["attempt"])
    got = json.loads((pdir / "inputs" / "notes.json").read_text(encoding="utf-8"))
    assert [(g["step"], g["gate"], g["prompt"], g["decision"], g["owner_words"]) for g in got] == [
        ("a", 1, "Is this right?", "approve", "Yes, but I will need help with the examples")]
    assert got[0]["at"]
    write_result(pdir, {})
    assert api.submit(run, "b")["outcome"] == "passed"
    d = api.dispatch(run, "c", "alice")  # b had no approval: not applicable, and the optional input is left out
    manifest = json.loads((packet_dir(root, run, "c", d["attempt"]) / "manifest.json").read_text(encoding="utf-8"))
    assert [n["name"] for n in manifest["not_applicable"]] == ["notes"]


# -- Slice 1: independence from several steps (§5.3, §8.4; Decision 0200, item 10) ---


@pytest.mark.slow
def test_independence_may_name_several_steps_and_each_one_counts(tmp_path):
    api, root, run = _api(tmp_path, [
        {"id": "draft", "output_schema": "schemas/o.json"},
        {"id": "check", "depends_on": ["draft"], "output_schema": "schemas/o.json"},
        {"id": "build", "depends_on": ["check"], "output_schema": "schemas/o.json",
         "independence": {"from_step": ["draft", "check"], "level": "different_vendor"}},
    ])
    _pass(api, root, run, "draft", "alice")
    _pass(api, root, run, "check", "carol")
    out = api.eligible(run, "build")
    assert [e["profile"] for e in out["eligible"]] == ["dave"]
    ex = {e["profile"]: e["reasons"] for e in out["excluded"]}
    assert any("from draft (done by alice" in r for r in ex["alice"])
    assert any("from check (done by carol" in r for r in ex["carol"])
    assert "independent of draft and check (different_vendor)" in out["eligible"][0]["reasons"]


def test_independence_list_is_checked_like_one_step(tmp_path):
    base = [{"id": "draft", "output_schema": "schemas/o.json"}, {"id": "other", "output_schema": "schemas/o.json"}]
    bad = make_recipe(tmp_path / "bad", [*base, {"id": "build", "depends_on": ["draft"], "output_schema": "schemas/o.json",
                                                  "independence": {"from_step": ["draft", "other"], "level": "different_vendor"}}],
                      schemas={"o.json": OBJ})
    assert "independence.bad_from_step" in _codes(bad)
    dup = make_recipe(tmp_path / "dup", [*base, {"id": "build", "depends_on": ["draft"], "output_schema": "schemas/o.json",
                                                  "independence": {"from_step": ["draft", "draft"], "level": "different_vendor"}}],
                      schemas={"o.json": OBJ})
    assert _codes(dup)


# -- Slice 1: about.json source: guided (§5.9) ----------------------------------------


RECONCILE = ROOT / "examples" / "recipes" / "spreadsheet-reconcile"
PROGRAM = "programs/csv_diff"
CONTRACT = {"kind": "engineered", "does": "Compares two CSV tables.", "input_schema": OBJ, "output_schema": OBJ,
            "reach": {"workspace": "none", "network": False, "secrets": []}, "packages": [], "budget_reason": "One command."}


def _program(tmp_path: Path, abouts: list[dict]) -> Path:
    """The reconcile recipe with csv_diff made an engineered program, one example per ``about``."""
    root = tmp_path / "pkg"
    shutil.copytree(RECONCILE, root, ignore=shutil.ignore_patterns("__pycache__"))
    (root / PROGRAM / "contract.json").write_text(json.dumps(CONTRACT), encoding="utf-8")
    first = root / PROGRAM / "examples" / "price-change"
    for i in range(1, len(abouts)):
        shutil.copytree(first, root / PROGRAM / "examples" / f"e{i}")
    for name, about in zip(["price-change", *[f"e{i}" for i in range(1, len(abouts))]], abouts):
        (root / PROGRAM / "examples" / name / "about.json").write_text(json.dumps(about), encoding="utf-8")
    return root


def _problems(root: Path) -> list[str]:
    _loaded, issues = validate_recipe(root)
    return [f"{i.code}: {i}" for i in issues if i.severity == "error"]


GUIDED = {"source": "guided", "awkward": False, "rests_on": ["match.split_payment"],
          "confirmed": {"request": "ir_00000000000000000000", "owner_words": "Yes, a split payment goes oldest first"}}


def test_guided_examples_are_accepted_and_reported_and_count_toward_three(tmp_path):
    pkg = _program(tmp_path, [GUIDED, {**GUIDED, "awkward": True}, {"source": "drafted", "awkward": False}])
    assert _problems(pkg) == []
    [rep] = check_examples(load_recipe(pkg).programs, {})
    assert rep.ok, rep.problems
    assert rep.guided == ["e1", "price-change"] and rep.drafted == ["e2"] and rep.stated == []
    assert rep.as_dict()["guided"] == rep.guided


@pytest.mark.parametrize("about, says", [
    ({**GUIDED, "rests_on": []}, "lists `rests_on`"),
    ({k: v for k, v in GUIDED.items() if k != "confirmed"}, "carries `confirmed`"),
    ({**GUIDED, "confirmed": {"request": "ir_1", "owner_words": " "}}, "carries `confirmed`"),
    ({"source": "drafted", "awkward": True, "rests_on": ["x"]}, "`rests_on` belongs to a guided example only"),
])
def test_a_malformed_guided_about_is_refused(tmp_path, about, says):
    problems = _problems(_program(tmp_path, [about]))
    assert any("program.bad_example" in p and says in p for p in problems), problems


# -- Slice 1: recipe-builder@14 frames the ask ------------------------------------------


@pytest.mark.slow
def test_recipe_builder_14_frames_examples_and_keeps_13_as_a_fixture():
    loaded = load_recipe(BUILDER)
    assert loaded.recipe.ref == "recipe-builder@24" and not loaded.warnings
    assert load_recipe(FIXTURES / "recipe-builder-v13").recipe.ref == "recipe-builder@13"
    plan = next(s for s in loaded.recipe.steps if s.id == "design_approval")
    froms = {i.name: i.from_ for i in plan.inputs}
    assert froms["initial_approvals"] == "steps.initial_approval.approvals"  # the owner's request for help is not lost
    for step in ("examples_supply", "examples_routes"):
        inputs = {i.name: i.from_ for i in next(s for s in loaded.recipe.steps if s.id == step).inputs}
        assert inputs["guide"] == "static.spec-by-example/examples_guide.md", step
    guide = (BUILDER / "static" / "spec-by-example" / "examples_guide.md").read_text(encoding="utf-8")
    for point in ("one step of the process", "not a sample of the whole process's work", "One example shows one rule",
                  "What \"awkward\" means", "own past work"):
        assert point in guide, point
    profile = (BUILDER / "prompts" / "intake.md").read_text(encoding="utf-8")
    assert "a program is one step of the process being built, run every time the process runs" in profile
    prompt = (BUILDER / "prompts" / "design_approval.md").read_text(encoding="utf-8")
    assert "initial_approvals" in prompt and "lead with the help" in " ".join(prompt.split())


def test_an_engineered_program_in_the_design_says_what_goes_in_and_out():
    from jsonschema import Draft202012Validator

    schema = json.loads((BUILDER / "schemas" / "design_out.json").read_text(encoding="utf-8"))
    program_schema = _find_program_schema(schema)
    v = Draft202012Validator(program_schema)
    eng = {"id": "match", "does": "matches", "kind": "engineered",
           "contract": {"input_schema": OBJ, "output_schema": OBJ, "packages": [], "budget_reason": "one command"},
           "examples_needed": [{"name": "a", "what": "x", "awkward": True}, {"name": "b", "what": "y", "awkward": False},
                               {"name": "c", "what": "z", "awkward": False}]}
    assert any("in_out" in e.message for e in v.iter_errors(eng))
    assert not [e for e in v.iter_errors({**eng, "in_out": "in: the export; out: each payment matched"}) if "in_out" in e.message]
    readiness = (BUILDER / "static" / "readiness.md").read_text(encoding="utf-8")
    assert "| 30 | An engineered program's `in_out`" in readiness


def _find_program_schema(node):
    if isinstance(node, dict):
        props = node.get("properties")
        if isinstance(props, dict) and "examples_needed" in props and "in_out" in props:
            return node
        for v in node.values():
            found = _find_program_schema(v)
            if found is not None:
                return found
    elif isinstance(node, list):
        for v in node:
            found = _find_program_schema(v)
            if found is not None:
                return found
    return None


def test_the_director_skill_frames_examples_before_asking():
    skill = (ROOT / "skills" / "baton-director" / "SKILL.md").read_text(encoding="utf-8")
    part = skill[skill.index("## Examples for a program the builder builds"):]
    for rule in ("one step of the process being built, run every time the process runs", "(`in_out`)",
                 "first read out the step's `guide`", "`profile_approvals`, `design_approvals`"):
        assert rule in part, rule


# -- Slice 2: only_if (§5.5; Decision 0201) ----------------------------------------------

PERSON = {"capabilities": ["human_judgment"]}


def _only_if_recipe(tmp_path: Path, name: str, source_requires: dict | None = None, only_if: str = "steps.choose.output.items",
                    **maybe: object) -> Path:
    return make_recipe(tmp_path / name, [
        {"id": "choose", "output_schema": "schemas/o.json", "requires": source_requires or PERSON},
        {"id": "maybe", "depends_on": ["choose"], "output_schema": "schemas/o.json", "only_if": only_if, **maybe},
        {"id": "after", "depends_on": ["maybe"], "output_schema": "schemas/o.json"},
    ], schemas={"o.json": OBJ})


def test_only_if_reads_one_owner_answered_output(tmp_path):
    assert _codes(_only_if_recipe(tmp_path, "ok")) == []
    assert "only_if.source_not_owner" in _codes(_only_if_recipe(tmp_path, "worker", {"capabilities": ["structured_output"]}))
    assert "only_if.bad_ref" in _codes(_only_if_recipe(tmp_path, "input", only_if="run.inputs.title"))
    assert "ref.invalid" in _codes(_only_if_recipe(tmp_path, "expr", only_if="steps.choose.output.items and steps.choose.output.x"))
    notanc = make_recipe(tmp_path / "notanc", [
        {"id": "choose", "output_schema": "schemas/o.json", "requires": PERSON},
        {"id": "maybe", "output_schema": "schemas/o.json", "only_if": "steps.choose.output.items"},
    ], schemas={"o.json": OBJ})
    assert "ref.not_ancestor" in _codes(notanc)


def test_the_triage_step_may_be_read_but_never_skipped(tmp_path):
    axes = {"complexity": {"axes": {"size": {"scale": ["small", "large"]}}, "triage_step": "rate"}}
    rated = make_recipe(tmp_path / "rated", [
        {"id": "rate", "output_schema": "schemas/o.json"},
        {"id": "maybe", "depends_on": ["rate"], "output_schema": "schemas/o.json", "only_if": "steps.rate.output.extra"},
    ], schemas={"o.json": OBJ}, **axes)
    assert "only_if.source_not_owner" not in _codes(rated)
    self_skip = make_recipe(tmp_path / "self", [
        {"id": "choose", "output_schema": "schemas/o.json", "requires": PERSON},
        {"id": "rate", "depends_on": ["choose"], "output_schema": "schemas/o.json", "only_if": "steps.choose.output.items"},
    ], schemas={"o.json": OBJ}, **axes)
    assert "only_if.on_triage" in _codes(self_skip)


def test_independence_never_names_a_group(tmp_path):
    bad = make_recipe(tmp_path / "bad", [
        {"id": "g", "repeat_until": "group.steps.b.gates.passed", "max_iterations": 2,
         "steps": [{"id": "b", "output_schema": "schemas/o.json", "prompt": "prompts/b.md",
                    "requires": {"capabilities": ["structured_output"]}}]},
        {"id": "c", "depends_on": ["g"], "output_schema": "schemas/o.json",
         "independence": {"from_step": "g", "level": "different_vendor"}},
    ], schemas={"o.json": OBJ})
    doc = yaml.safe_load((bad / "recipe.yaml").read_text(encoding="utf-8"))
    for key in ("requires", "prompt"):  # make_recipe gives every node a step's keys; a group has neither
        doc["steps"][0].pop(key)
    (bad / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    assert "independence.names_group" in _codes(bad)


@pytest.mark.parametrize("value, runs", [([], False), ([{"program": "match"}], True), (None, False), ("yes", True), (0, False)])
def test_truthy_is_the_whole_test(value, runs):
    from baton.engine import truthy

    assert truthy(value) is runs


ONLY_IF_PROFILES = PROFILES + """\
owner:
  adapter: manual
  vendor: human
  person: owner
  capabilities: [human_judgment, structured_output]
  tier: strong
"""


@pytest.mark.slow
def test_a_step_runs_only_if_the_owners_answer_holds_and_is_decided_again_on_revision(tmp_path):
    recipe = _only_if_recipe(tmp_path, "toy")
    root = tmp_path / "proj"
    root.mkdir()
    init(root)
    api = Api.open(root, director_id="alice@host1", home=make_home(tmp_path / "home", ONLY_IF_PROFILES), clock=Clock())
    api.vendor(recipe)
    run = api.start("toy", {"title": "Only if"})["run_id"]
    d = api.dispatch(run, "choose", "owner")
    write_result(packet_dir(root, run, "choose", d["attempt"]), {"items": []})
    assert api.submit(run, "choose")["outcome"] == "passed"
    st = api.status(run)
    assert st["steps"]["maybe"]["state"] == "skipped" and st["steps"]["after"]["state"] == "ready"
    events = [json.loads(line) for line in (root / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    [skipped] = [e for e in events if e["type"] == "step_skipped" and e["step_path"] == "maybe"]
    assert skipped["data"] == {"cause": "only_if", "only_if": "steps.choose.output.items"}
    # The owner changes their answer: maybe is decided again, and now runs.
    api.revise(run, "choose", "The owner wants one guided after all")
    d = api.dispatch(run, "choose", "owner")
    write_result(packet_dir(root, run, "choose", d["attempt"]), {"items": ["match"]})
    assert api.submit(run, "choose")["outcome"] == "passed"
    assert api.status(run)["steps"]["maybe"]["state"] == "ready"
    # It ran; then the owner changes their answer back. The work is not offered again: the answer switches it off.
    d = api.dispatch(run, "maybe", "owner")
    write_result(packet_dir(root, run, "maybe", d["attempt"]), {})
    assert api.submit(run, "maybe")["outcome"] == "passed"
    api.revise(run, "choose", "None guided, on second thoughts")
    assert api.status(run)["steps"]["maybe"]["state"] == "stale"  # not decided before the answer is in
    d = api.dispatch(run, "choose", "owner")
    write_result(packet_dir(root, run, "choose", d["attempt"]), {"items": []})
    assert api.submit(run, "choose")["outcome"] == "passed"
    st = api.status(run)
    assert st["steps"]["maybe"]["state"] == "skipped" and st["steps"]["after"]["state"] == "ready"


def test_plan_shows_only_if(tmp_path):
    from baton.recipe import build_plan, render_plan

    text = render_plan(build_plan(load_recipe(_only_if_recipe(tmp_path, "toy"))))
    assert "only if steps.choose.output.items" in text


# -- Slice 3: the spec-by-example kit and the guided step (§5.7, §5.9) ----------------------

KIT = ROOT / "examples" / "kits" / "spec-by-example"


def test_the_kit_ships_whole_and_recipe_builder_carries_an_exact_copy():
    import hashlib

    manifest = json.loads((KIT / "kit.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "spec-by-example" and set(manifest["files"]) == {
        "prompt.md", "guide.md", "examples_guide.md", "result.schema.json", "review_rubric.md"}
    for rel, sha in manifest["files"].items():
        assert hashlib.sha256((KIT / rel).read_bytes()).hexdigest() == sha, rel
    copy = BUILDER / "static" / "spec-by-example"
    assert sorted(p.name for p in copy.iterdir()) == sorted(p.name for p in KIT.iterdir())
    for f in KIT.iterdir():
        assert (copy / f.name).read_bytes() == f.read_bytes(), f.name
    from baton.recipe_check import kit_problems

    assert kit_problems(BUILDER) == []


def test_recipe_check_refuses_an_edited_missing_or_extra_kit_file(tmp_path):
    from baton.recipe_check import kit_problems

    pkg = tmp_path / "pkg"
    shutil.copytree(KIT, pkg / "static" / "spec-by-example")
    assert kit_problems(pkg) == []
    (pkg / "static" / "spec-by-example" / "guide.md").write_text("A friendlier guide.\n", encoding="utf-8")
    (pkg / "static" / "spec-by-example" / "review_rubric.md").unlink()
    (pkg / "static" / "spec-by-example" / "notes.md").write_text("mine\n", encoding="utf-8")
    problems = kit_problems(pkg)
    assert all(p.startswith("kit.modified: ") for p in problems) and len(problems) == 3
    assert any("guide.md differs from kit spec-by-example@1" in p for p in problems)
    assert any("review_rubric.md of kit spec-by-example@1 is missing" in p for p in problems)
    assert any("notes.md is not part of kit spec-by-example@1" in p for p in problems)


def test_the_kit_result_schema_holds_the_safety_line():
    from jsonschema import Draft202012Validator

    v = Draft202012Validator(json.loads((KIT / "result.schema.json").read_text(encoding="utf-8")))
    ex = {"subject": "match_payments", "name": "split", "awkward": True, "rule": "A split payment pays the oldest first",
          "input_files": {"export.csv": {"copy_of": "examples/match_payments/export.csv"}},
          "expected": {"values": {"matched": 2}}, "rests_on": ["match_payments.split"],
          "walk_through": {"given": "one payment for two invoices", "rule": "oldest first", "result": "both matched"}}
    assert v.is_valid({"examples": [ex], "questions_asked": []})
    assert not v.is_valid({"examples": [{**ex, "rests_on": []}], "questions_asked": []})  # a result resting on none of the owner's answers
    assert not v.is_valid({"examples": [{k: x for k, x in ex.items() if k != "walk_through"}], "questions_asked": []})
    assert not v.is_valid({"examples": [{**ex, "input_files": {"a.csv": {"text": "x", "copy_of": "y"}}}], "questions_asked": []})


def test_every_guided_result_must_rest_on_a_confirmed_answer():
    from baton.example_check import answer_problems

    answers = {"match_payments.split"}
    ok = {"subject": "match_payments", "name": "split", "rests_on": ["match_payments.split"]}
    assert answer_problems([ok], answers) == []
    [none] = answer_problems([{**ok, "rests_on": []}], answers)
    assert "rests on none of the owner's answers" in none
    [unknown] = answer_problems([{**ok, "rests_on": ["match_payments.guess"]}], answers)
    assert "'match_payments.guess' is not an answer the owner confirmed" in unknown


@pytest.mark.slow
def test_programs_examples_proves_guided_examples_against_the_run(tmp_path):
    from baton.example_check import GuidedRecord

    pkg = _program(tmp_path, [GUIDED, {**GUIDED, "awkward": True}, GUIDED])
    words = GUIDED["confirmed"]["owner_words"]
    rec = GuidedRecord({"match.split_payment"}, [{"request": GUIDED["confirmed"]["request"], "owner_words": words}])
    [rep] = check_examples(load_recipe(pkg).programs, {}, guided=rec)
    assert rep.ok, rep.problems
    [rep] = check_examples(load_recipe(pkg).programs, {}, guided=GuidedRecord(set(), rec.approvals))
    assert any("is not an answer the owner confirmed" in p for p in rep.problems)
    [rep] = check_examples(load_recipe(pkg).programs, {}, guided=GuidedRecord(rec.answers, [{"request": None, "owner_words": "Other words"}]))
    assert any("`confirmed` is not an approval the owner gave" in p for p in rep.problems)


@pytest.mark.slow
def test_recipe_builder_runs_the_guided_step_only_if_the_owner_chose_it():
    loaded = load_recipe(BUILDER)
    by_id = {s.id: s for s in loaded.recipe.steps}
    guided = by_id["guided_examples"]
    assert guided.only_if == "steps.examples_routes.output.guide"
    assert guided.prompt == "static/spec-by-example/prompt.md" and guided.output_schema == "static/spec-by-example/result.schema.json"
    gates = [g.type for g in guided.gates]
    assert gates == ["schema", "script", "review", "human"]
    assert guided.gates[1].run == "baton programs check-answers --result"
    assert guided.gates[3].prompt == "Do these examples say what you mean?"
    implement = next(s for s in next(g for g in by_id["build_programs"].steps if g.id == "each_program").steps if s.id == "program_build")
    assert implement.independence.steps == ["examples_place", "guided_examples", "examples_draft"]
    assert "guided_examples" in by_id["examples_place"].depends_on


# -- Slice 4: recipe builder places the kit in recipes it designs ----------------------------


def test_a_design_stage_may_be_built_on_the_kit_only_as_an_ai_stage():
    from jsonschema import Draft202012Validator

    stages = json.loads((BUILDER / "schemas" / "design_out.json").read_text(encoding="utf-8"))["properties"]["stages"]["items"]
    assert stages["properties"]["kit"]["enum"] == ["spec-by-example"]
    v = Draft202012Validator({"$defs": {}, **stages})
    kinds = {e.validator for e in v.iter_errors({"kit": "spec-by-example", "done_by": "person"})}
    assert "const" in kinds  # a kit stage is done by an AI worker
    assert "| 31 | A stage that turns what the owner means into examples or tests" in (BUILDER / "static" / "readiness.md").read_text(encoding="utf-8")
    design = (BUILDER / "prompts" / "design.md").read_text(encoding="utf-8")
    assert "`kit: spec-by-example`" in design
    generate = (BUILDER / "prompts" / "package_generation.md").read_text(encoding="utf-8")
    assert "byte for byte, never retyped or edited" in generate and "baton programs\n   check-answers --result" in generate


def test_a_step_on_the_kit_keeps_its_pattern(tmp_path):
    from baton.recipe_check import kit_problems

    pkg = tmp_path / "pkg"
    shutil.copytree(KIT, pkg / "static" / "spec-by-example")
    (pkg / "recipe.yaml").write_text(
        "steps:\n  - id: cases\n    prompt: static/spec-by-example/prompt.md\n    output_schema: schemas/mine.json\n"
        "    gates: [ { type: schema } ]\n", encoding="utf-8")
    [problem] = kit_problems(pkg)
    assert problem.startswith("kit.step_pattern: step cases uses the spec-by-example kit but lacks ")
    for part in ("output_schema static/spec-by-example/result.schema.json", "`baton programs check-answers --result`",
                 "a review by another model or vendor", "a human gate"):
        assert part in problem, part


# -- Slice 6: the manual -------------------------------------------------------------------


@pytest.mark.not_slow("reads manual files")
def test_the_manual_explains_examples_with_a_worked_program_and_the_spec_expert():
    import yaml

    manual = ROOT / "manual"
    rb = (manual / "recipe-sources" / "recipe-builder.md").read_text(encoding="utf-8")
    assert "{#choosing-examples}" in rb
    section = rb.split("{#engineered-programs}", 1)[1].split("\n## ", 1)[0]
    assert "(#choosing-examples)" in section  # linked from the engineered-programs section
    worked = rb.split("{#choosing-examples}", 1)[1].split("\n## ", 1)[0]
    for folder in ("exact", "no-reference", "split"):
        assert f"examples/match_payments/{folder}/" in worked
    assert "**awkward**" in worked and "(user.get-help-with-examples-and-tests)" in worked
    built = (manual / "recipes" / "recipe-builder.md").read_text(encoding="utf-8")
    assert "{#choosing-examples}" in built  # the generated topic is current
    topic = (manual / "user" / "get-help-with-examples-and-tests.md").read_text(encoding="utf-8")
    assert "Do these examples say what you mean?" in topic and "(recipes.recipe-builder#engineered-programs)" in topic
    anchors = set(yaml.safe_load((manual / "anchors.yaml").read_text(encoding="utf-8"))["published"])
    assert {"recipes.recipe-builder#choosing-examples", "user.get-help-with-examples-and-tests",
            "user.get-help-with-examples-and-tests#being-guided", "user.get-help-with-examples-and-tests#where-you-meet-it"} <= anchors
