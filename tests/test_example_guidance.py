"""Change 2026-12-example-guidance (Decision 0200): the owner understands what a program's examples are for, and
can have a spec-by-example expert guide them to examples they sign off."""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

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


GUIDED = {"source": "guided", "awkward": False, "rulings": ["match.split_payment"],
          "confirmed": {"request": "ir_00000000000000000000", "owner_words": "Yes, a split payment goes oldest first"}}


def test_guided_examples_are_accepted_and_reported_and_count_toward_three(tmp_path):
    pkg = _program(tmp_path, [GUIDED, {**GUIDED, "awkward": True}, {"source": "drafted", "awkward": False}])
    assert _problems(pkg) == []
    [rep] = check_examples(load_recipe(pkg).programs, {})
    assert rep.ok, rep.problems
    assert rep.guided == ["e1", "price-change"] and rep.drafted == ["e2"] and rep.stated == []
    assert rep.as_dict()["guided"] == rep.guided


@pytest.mark.parametrize("about, says", [
    ({**GUIDED, "rulings": []}, "lists `rulings`"),
    ({k: v for k, v in GUIDED.items() if k != "confirmed"}, "carries `confirmed`"),
    ({**GUIDED, "confirmed": {"request": "ir_1", "owner_words": " "}}, "carries `confirmed`"),
    ({"source": "drafted", "awkward": True, "rulings": ["x"]}, "`rulings` belongs to a guided example only"),
])
def test_a_malformed_guided_about_is_refused(tmp_path, about, says):
    problems = _problems(_program(tmp_path, [about]))
    assert any("program.bad_example" in p and says in p for p in problems), problems


# -- Slice 1: recipe-builder@14 frames the ask ------------------------------------------


@pytest.mark.slow
def test_recipe_builder_14_frames_examples_and_keeps_13_as_a_fixture():
    loaded = load_recipe(BUILDER)
    assert loaded.recipe.ref == "recipe-builder@14" and not loaded.warnings
    assert load_recipe(FIXTURES / "recipe-builder-v13").recipe.ref == "recipe-builder@13"
    plan = next(s for s in loaded.recipe.steps if s.id == "example_plan")
    froms = {i.name: i.from_ for i in plan.inputs}
    assert froms["guide"] == "static.examples_guide.md"
    assert froms["profile_approvals"] == "steps.profile.approvals" and froms["design_approvals"] == "steps.shape.approvals"
    guide = (BUILDER / "static" / "examples_guide.md").read_text(encoding="utf-8")
    for point in ("one step of the process", "not a sample of the whole process's work", "One example shows one rule",
                  "What \"awkward\" means", "own past work"):
        assert point in guide, point
    profile = (BUILDER / "prompts" / "profile.md").read_text(encoding="utf-8")
    assert "a program is one step of the process being built, run every time the process runs" in profile
    prompt = (BUILDER / "prompts" / "example_plan.md").read_text(encoding="utf-8")
    assert "profile_approvals" in prompt and "lead with the help" in prompt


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
