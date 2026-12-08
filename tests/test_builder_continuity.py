"""Change 2026-12-builder-continuity (Decisions 0195, 0203): recipe-builder finds whether a process is terminal, a
feeder or continuing, and designs what each run hands to the next."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import jsonschema
import pytest

from baton import refs
from baton.engine import Api
from baton.project import init
from baton.recipe import load_recipe, validate_recipe
from baton.recipe_check import guessed_choices

from projectkit import make_home, packet_dir, write_result
from runkit import Clock, make_recipe

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "examples" / "recipes" / "recipe-builder"
FIXTURES = ROOT / "tests" / "fixtures" / "recipes"
OBJ = {"type": "object"}


# -- Slice 1: steps.<id>.answers (§5.2; Decision 0203, Q1) ---------------------------


def test_answers_parses_as_a_step_reference():
    r = refs.parse("steps.profile.answers")
    assert (r.kind, r.step) == ("step_answers", "profile")
    with pytest.raises(refs.RefSyntaxError):
        refs.parse("steps.profile.answers.x")


def _codes(root: Path) -> list[str]:
    _loaded, issues = validate_recipe(root)
    return [i.code for i in issues if i.severity == "error"]


def test_answers_names_an_ancestor_step_or_group(tmp_path):
    ok = make_recipe(tmp_path / "ok", [
        {"id": "a", "output_schema": "schemas/o.json"},
        {"id": "c", "depends_on": ["a"], "output_schema": "schemas/o.json",
         "inputs": [{"name": "x", "from": "steps.a.answers", "required": False}]},
    ], schemas={"o.json": OBJ})
    assert _codes(ok) == []  # from inside a group (shape/design reads steps.profile.answers): recipe-builder@15, below
    bad = make_recipe(tmp_path / "bad", [
        {"id": "a", "output_schema": "schemas/o.json"},
        {"id": "c", "output_schema": "schemas/o.json", "inputs": [{"name": "x", "from": "steps.a.answers", "required": False}]},
    ], schemas={"o.json": OBJ})
    assert "ref.not_ancestor" in _codes(bad)


PROFILES = """\
alice:
  adapter: manual
  vendor: acme
  capabilities: [structured_output]
  tier: strong
"""

QUESTION = {"id": "L-CONT-1", "ask": "Is this used once, a starting point for other work, or carried on job after job?",
            "why": "Sets whether each run leaves records the next one builds on",
            "brief": "A one-time report is used and done. A plan other work builds on feeds other processes. A product "
                     "you keep improving carries on: each run leaves records the next one starts from. I recommend "
                     "carried on, because you said every season builds on the last.",
            "best_guess": "continuing",
            "options": [{"id": "terminal", "label": "Used once", "means": "Nothing is handed on, like a one-time report"},
                        {"id": "feeder", "label": "Feeds other work", "means": "Its results start other work, like a plan"},
                        {"id": "continuing", "label": "Carried on", "means": "Each run builds on the last, like a product"}]}


@pytest.mark.slow
def test_a_later_step_hears_the_owners_answer_to_an_earlier_open_question(tmp_path):
    recipe = make_recipe(tmp_path / "toy", [
        {"id": "a", "output_schema": "schemas/o.json"},
        {"id": "b", "depends_on": ["a"], "output_schema": "schemas/o.json",
         "inputs": [{"name": "answers", "from": "steps.a.answers", "required": False}]},
        {"id": "c", "depends_on": ["b"], "output_schema": "schemas/o.json",
         "inputs": [{"name": "answers", "from": "steps.b.answers", "required": False}]},
    ], schemas={"o.json": OBJ})
    root = tmp_path / "proj"
    root.mkdir()
    init(root)
    api = Api.open(root, director_id="alice@host1", home=make_home(tmp_path / "home", PROFILES), clock=Clock())
    api.vendor(recipe)
    run = api.start("toy", {"title": "Continuity"})["run_id"]
    d = api.dispatch(run, "a", "alice")
    write_result(packet_dir(root, run, "a", d["attempt"]), {}, questions_for_human=[QUESTION])
    assert api.submit(run, "a")["outcome"] == "passed"  # nothing waits for an open question
    api.decide(run, "a", "answer", "Carried on, yes: every season builds on the last",
               answers=[{"id": "L-CONT-1", "answer": "continuing", "owner_words": "Carried on, yes"}])
    d = api.dispatch(run, "b", "alice")
    pdir = packet_dir(root, run, "b", d["attempt"])
    got = json.loads((pdir / "inputs" / "answers.json").read_text(encoding="utf-8"))
    assert [(g["step"], g["attempt"], g["id"], g["ask"], g["answer"], g["owner_words"]) for g in got] == [
        ("a", 1, "L-CONT-1", QUESTION["ask"], "continuing", "Carried on, yes")]
    assert got[0]["at"]
    write_result(pdir, {})
    assert api.submit(run, "b")["outcome"] == "passed"
    d = api.dispatch(run, "c", "alice")  # b was asked nothing: not applicable, and the optional input is left out
    manifest = json.loads((packet_dir(root, run, "c", d["attempt"]) / "manifest.json").read_text(encoding="utf-8"))
    assert [n["name"] for n in manifest["not_applicable"]] == ["answers"]


# -- Slice 1: recipe-builder@15 and the frozen @14 ------------------------------------


@pytest.fixture(scope="module")
def loaded():
    return load_recipe(BUILDER)


def test_v15_loads_and_v14_is_kept_as_a_fixture(loaded):
    assert loaded.recipe.ref == "recipe-builder@15" and not loaded.warnings
    v14 = load_recipe(FIXTURES / "recipe-builder-v14")
    assert v14.recipe.ref == "recipe-builder@14"
    assert "continuity" not in (FIXTURES / "recipe-builder-v14" / "schemas" / "profile_out.json").read_text(encoding="utf-8")


def _inputs(loaded, group: str, step: str) -> dict[str, str]:
    g = next(s for s in loaded.recipe.steps if s.id == group)
    return {i.name: i.from_ for i in next(s for s in g.steps if s.id == step).inputs}


def test_design_and_audit_read_the_owners_answers_to_the_profile(loaded):
    assert _inputs(loaded, "shape", "design")["profile_answers"] == "steps.profile.answers"
    assert _inputs(loaded, "shape", "audit")["profile_answers"] == "steps.profile.answers"


# -- Slice 1: continuity in the profile (criterion 1; Decision 0203, Q1) -------------


def _schema() -> dict:
    return json.loads((BUILDER / "schemas" / "profile_out.json").read_text(encoding="utf-8"))


def _profile(approach: str = "standard", software: str = "none", continuity=..., **extra) -> dict:
    out = {
        "ratings": {"approach": {"value": approach, "reason": "r"}, "software": {"value": software, "reason": "r"}},
        "reasons": ["r"], "goal": {"statement": "Tend the garden", "trigger": "t", "end_state": "e", "success_measure": "m"},
        "existing_recipe": None, "rung": {"label": "my garden", "covers": ["my garden"], "next_rung": None},
        "related_parts": [], "build_now": None, "ledger": [],
        "discovery": [{"id": "D1", "question": "q", "timing": "not_needed", "timing_reason": "r", "status": "closed",
                       "target_status": "none"}],
        "guide_choice": {"action": "adopt", "base": "g", "why": "w"} if approach == "quick" else None,
    }
    if continuity is not ...:
        out["continuity"] = continuity
    out.update(extra)
    return out


def _valid(doc: dict) -> bool:
    try:
        jsonschema.validate(doc, _schema())
    except jsonschema.ValidationError:
        return False
    return True


CONT = {"kinds": ["continuing"], "ledger_id": "L-CONT-1", "reason": "Every season builds on the last"}


def _discovery_ok() -> bool:
    """The test profile's discovery record matches the schema (so the cases below test continuity alone)."""
    return _valid(_profile(continuity=CONT))


def test_a_full_process_records_its_continuity():
    assert _discovery_ok()
    assert not _valid(_profile())  # missing
    assert not _valid(_profile(continuity=None))  # a full process with no existing recipe must say
    assert _valid(_profile(continuity={**CONT, "kinds": ["feeder", "continuing"]}))  # both at once
    assert not _valid(_profile(continuity={**CONT, "kinds": ["terminal", "feeder"]}))  # terminal stands alone
    assert not _valid(_profile(continuity={**CONT, "kinds": []}))
    assert not _valid(_profile(continuity={**CONT, "kinds": ["ongoing"]}))
    assert not _valid(_profile(continuity={k: v for k, v in CONT.items() if k != "ledger_id"}))


def test_a_quick_run_or_an_existing_recipe_has_none():
    assert _valid(_profile("quick", continuity=None))
    assert not _valid(_profile("quick", continuity=CONT))
    existing = {"id": "garden", "version": 2, "why": "covers it"}
    assert _valid(_profile(continuity=None, existing_recipe=existing))


def test_a_split_idea_names_the_roles_each_part_hands_on():
    part = {"name": "Plan the beds", "hands_to": "Planting", "roles": [{"role": "bed_plan", "holds": "Which bed gets what"}]}
    assert _valid(_profile(continuity=CONT, related_parts=[part]))
    bad = copy.deepcopy(part)
    bad["roles"][0]["role"] = "Bed Plan"
    assert not _valid(_profile(continuity=CONT, related_parts=[bad]))


def test_the_design_may_not_rest_on_a_guessed_continuity():
    entry = {"id": "L-CONT-1", "statement": "The process is continuing", "kind": "decision", "scope": "class",
             "status": "inferred", "basis": "every season builds on the last"}
    assert any("L-CONT-1" in p for p in guessed_choices([entry]))
    confirmed = {**entry, "status": "confirmed", "owner_words": "Carried on, yes"}
    assert guessed_choices([confirmed]) == []


def _text(rel: str) -> str:
    return (BUILDER / rel).read_text(encoding="utf-8")


def test_the_prompts_and_patterns_carry_the_continuity_rules():
    profile = _text("prompts/profile.md")
    for phrase in ("## 6a. Used once, feeding others, or carried on", "`terminal` stands alone", "kind `decision`, status `inferred`",
                   "even when it seems\nobvious", "`means`", "can still be `completed`", "`continuity`\nis null", "`roles`"):
        assert phrase in profile, phrase
    assert "`profile_answers`" in _text("prompts/design.md")
    assert "`profile_answers`" in _text("prompts/audit.md")
    patterns = _text("static/patterns.md")
    for phrase in ("## 11. What a run hands to the next", "**Terminal:**", "**Feeder:**", "**Continuing:**",
                   "standing records", "`shape`", "`review`", "`program`",
                   "a record that later work acts on without re-checking needs more than shape",
                   "`reconcile` (the default)", "`serialize`", "`append`", "**Establishing a record.**"):
        assert phrase in patterns, phrase
