"""Change 2026-12-builder-workstreams (Decisions 0205, 0209): recipe-builder designs the records a process can keep,
supply or read, as a menu of intrinsic and optional records, and asks about the kind of work instead of classifying
the process."""

from __future__ import annotations

import copy
import json
import shutil
from pathlib import Path

import jsonschema
import pytest
import yaml

from baton.recipe import load_recipe
from baton.recipe_check import check as package_check
from baton.recipe_check import handoff_problems

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "examples" / "recipes" / "recipe-builder"
FIXTURES = ROOT / "tests" / "fixtures" / "recipes"


def _text(rel: str) -> str:
    return (BUILDER / rel).read_text(encoding="utf-8")


def _schema(name: str) -> dict:
    return json.loads(_text(f"schemas/{name}.json"))


def _valid(doc: dict, schema: dict) -> bool:
    return not list(jsonschema.Draft202012Validator(schema).iter_errors(doc))


@pytest.fixture(scope="module")
def loaded():
    return load_recipe(BUILDER)


# -- Slice 1: recipe-builder@16 and the frozen @15 ------------------------------------


def test_v16_loads_and_v15_is_kept_as_a_fixture(loaded):
    assert loaded.recipe.ref == "recipe-builder@16" and not loaded.warnings
    v15 = load_recipe(FIXTURES / "recipe-builder-v15")
    assert v15.recipe.ref == "recipe-builder@15"
    assert "continuity" in (FIXTURES / "recipe-builder-v15" / "schemas" / "profile_out.json").read_text(encoding="utf-8")


# -- Slice 1: no classification question (criterion 1; Decision 0209, Q1) -------------


def _profile(**extra) -> dict:
    out = {
        "ratings": {"approach": {"value": "standard", "reason": "r"}, "software": {"value": "none", "reason": "r"}},
        "reasons": ["each season builds on the last one's log"],
        "goal": {"statement": "Tend the garden", "trigger": "t", "end_state": "e", "success_measure": "m"},
        "existing_recipe": None, "rung": {"label": "my garden", "covers": ["my garden"], "next_rung": None},
        "related_parts": [], "build_now": None, "ledger": [], "guide_choice": None,
        "discovery": [{"id": "D1", "question": "q", "timing": "not_needed", "timing_reason": "r", "status": "closed",
                       "target_status": "none"}],
    }
    out.update(extra)
    return out


def test_the_profile_classifies_nothing():
    schema = _schema("profile_out")
    assert _valid(_profile(), schema)
    cont = {"kinds": ["continuing"], "ledger_id": "L-CONT-1", "reason": "r"}
    assert not _valid(_profile(continuity=cont), schema)  # @15's classification is gone
    part = {"name": "Plan the beds", "hands_to": "Planting", "roles": [{"role": "bed_plan", "holds": "Which bed gets what"}]}
    assert _valid(_profile(related_parts=[part]), schema)  # producer and consumer still meet by name (0203 Q4)
    prompt = _text("prompts/profile.md")
    assert "## 6a. Work that carries forward or is exchanged" in prompt
    for phrase in ("Do not ask the owner to classify the process", "say so in a line of `reasons`",
                   "recommend the full process over a\nquick run", "the producer and the consumer meet"):
        assert phrase in prompt, phrase
    for gone in ("`terminal`", "`feeder`", "`continuing`", "`continuity`"):
        assert gone not in prompt, gone


# -- Slice 1: records designed as a menu (criteria 2-4, 6) ---------------------------

LOG = {"role": "garden_log", "holds": "What was planted where", "standing": True, "produced_by": "plant",
       "optional": True, "default": "active", "default_reason": "So next season starts from what grew where",
       "update": "Each planting adds a line", "truth": {"level": "review", "reason": "Next season rests on it"},
       "concurrency": {"strategy": "append", "reason": "A log only grows", "decided_by": "builder"},
       "establish": {"how": "From the first survey", "proportion": "A line per bed, up to a page"}}
PLAN = {"role": "bed_plan", "holds": "Which bed gets what", "standing": False, "produced_by": "survey", "optional": False,
        "update": "Written fresh each run", "truth": {"level": "shape", "reason": "The planter re-checks it on site"}}
SPEC = {"role": "soil_report", "from": "the soil test", "optional": True, "default": "inactive",
        "default_reason": "Only when a lab has tested the soil"}
ADOPT = {"needs": "none", "reason": "Baton's adoption is enough"}


def _handoff(*records, reads=(), adoption=...) -> dict:
    return {"records": list(records), "reads": list(reads), "adoption": ADOPT if adoption is ... else adoption}


def _part_schema() -> dict:
    full = _schema("design_out")
    return {"$schema": full["$schema"], "type": "object", "properties": {"handoff": full["properties"]["handoff"]},
            "required": ["handoff"], "allOf": full["allOf"]}


def _ok(handoff) -> bool:
    return _valid({"handoff": handoff}, _part_schema())


def test_the_design_offers_records_intrinsic_or_optional():
    full = _schema("design_out")
    assert "continuity" not in full["properties"] and "handoff" in full["required"]
    assert _ok(None)  # a design that offers no records
    assert _ok(_handoff(adoption=None))
    assert _ok(_handoff(PLAN, adoption=None))  # an intrinsic record per run
    assert _ok(_handoff(LOG, PLAN))
    assert not _ok(_handoff({k: v for k, v in PLAN.items() if k != "optional"}, adoption=None))  # always marked
    for key in ("default", "default_reason"):
        assert not _ok(_handoff({k: v for k, v in LOG.items() if k != key})), key  # optional: a default and its reason
    assert not _ok(_handoff({**LOG, "default": "on"}))
    assert not _ok(_handoff({**LOG, "default_reason": ""}))
    assert _ok(_handoff(LOG, {**PLAN, "optional": True, "default": "inactive", "default_reason": "r", "requires": ["garden_log"]}))
    assert not _ok(_handoff({**LOG, "requires": ["Garden Log"]}))


def test_a_standing_record_keeps_its_rules_and_reads_say_whether_optional():
    assert not _ok(_handoff(LOG, adoption=None))  # adoption is stated when any record is standing
    for key in ("concurrency", "establish"):
        assert not _ok(_handoff({k: v for k, v in LOG.items() if k != key})), key
    owner = {**LOG, "concurrency": {"strategy": "serialize", "reason": "r", "decided_by": "owner"}}
    assert not _ok(_handoff(owner))
    assert _ok(_handoff(PLAN, reads=[SPEC], adoption=None))
    assert not _ok(_handoff(PLAN, reads=[{k: v for k, v in SPEC.items() if k != "optional"}], adoption=None))
    assert not _ok(_handoff(PLAN, reads=[{k: v for k, v in SPEC.items() if k != "default_reason"}], adoption=None))


def test_a_stage_can_be_done_only_for_records():
    stages = _schema("design_out")["properties"]["stages"]["items"]["properties"]
    v = jsonschema.Draft202012Validator(stages["for"])
    assert v.is_valid(["garden_log"]) and not v.is_valid([]) and not v.is_valid(["Garden Log"])


def _design(records, reads=(), stages=None, ledger=()) -> dict:
    return {"stages": stages or [{"id": "survey"}, {"id": "plant"}], "ledger": list(ledger),
            "handoff": _handoff(*records, reads=reads)}


def _has(problems: list[str], text: str) -> bool:
    return any(text in p for p in problems)


def test_the_handoff_check_holds_optional_records_together():
    assert handoff_problems(_design([LOG, PLAN], [SPEC]), "none") == []
    assert handoff_problems({"stages": [], "ledger": [], "handoff": None}) == []
    got = handoff_problems(_design([{**PLAN, "default": "active", "default_reason": "r"}]))
    assert _has(got, "handoff record bed_plan: is intrinsic (always kept), so it has no default, default_reason")
    assert _has(handoff_problems(_design([{**LOG, "requires": ["seed_list"]}])), "requires 'seed_list', which is not another optional record")
    assert _has(handoff_problems(_design([{**LOG, "requires": ["bed_plan"]}, PLAN])), "requires 'bed_plan', which is not another optional record")
    assert _has(handoff_problems(_design([{**LOG, "requires": ["garden_log"]}])), "requires 'garden_log', which is not another")
    assert _has(handoff_problems(_design([{**LOG, "requires": ["soil_report"]}], [SPEC])),
                "is kept by default but requires 'soil_report', which is not")
    assert handoff_problems(_design([{**LOG, "default": "inactive", "requires": ["soil_report"]}], [SPEC])) == []
    a = {**LOG, "default": "inactive", "requires": ["bed_plan"]}
    b = {**PLAN, "optional": True, "default": "inactive", "default_reason": "r", "requires": ["garden_log"]}
    assert _has(handoff_problems(_design([a, b])), "require each other in a circle (garden_log -> bed_plan -> garden_log)")
    assert _has(handoff_problems(_design([LOG], [{**SPEC, "role": "garden_log"}])), "named twice")


def test_the_handoff_check_holds_work_done_only_for_a_record():
    for_log = [{"id": "survey"}, {"id": "plant"}, {"id": "keep_log", "for": ["garden_log"]}]
    assert handoff_problems(_design([{**LOG, "produced_by": "keep_log"}, PLAN], stages=for_log)) == []
    assert _has(handoff_problems(_design([LOG, PLAN], stages=[{"id": "survey", "for": ["seeds"]}, {"id": "plant"}])),
                "stage survey: `for` names 'seeds', which is not an optional record")
    assert _has(handoff_problems(_design([LOG, PLAN], stages=[{"id": "survey", "for": ["bed_plan"]}, {"id": "plant"}])),
                "`for` names 'bed_plan', which is not an optional record")
    assert _has(handoff_problems(_design([LOG, {**PLAN, "produced_by": "keep_log"}], stages=for_log)),
                "handoff record bed_plan: is intrinsic, but stage 'keep_log' runs only for garden_log")
    soil = [{"id": "survey"}, {"id": "plant", "for": ["soil_report"]}]
    assert _has(handoff_problems(_design([LOG], [SPEC], stages=soil)), "add 'garden_log' to its `for`, or produce it in shared work")


def test_the_handoff_check_keeps_its_earlier_rules():
    assert _has(handoff_problems(_design([{**LOG, "produced_by": "harvest"}])), "produced_by 'harvest' is not a stage")
    prog = {**LOG, "truth": {"level": "program", "reason": "every bed named exists"}}
    assert _has(handoff_problems(_design([prog]), "none"), "software limit is `none`")
    assert handoff_problems(_design([prog]), "simple") == []
    owner = {**LOG, "concurrency": {"strategy": "serialize", "reason": "r", "decided_by": "owner", "ledger_id": "L-SER"}}
    assert _has(handoff_problems(_design([owner])), "the owner chose its concurrency")
    ser = {"id": "L-SER", "statement": "s", "kind": "decision", "scope": "class", "status": "confirmed", "basis": "b", "owner_words": "w"}
    assert handoff_problems(_design([owner], ledger=[ser])) == []


def test_the_prompt_patterns_and_rubric_carry_the_records(loaded):
    g = next(s for s in loaded.recipe.steps if s.id == "shape")
    design = next(s for s in g.steps if s.id == "design")
    runs = [getattr(gt, "run", None) for gt in design.gates]
    assert runs.index("baton recipe check-handoff --result") == runs.index("baton recipe check-guesses --result") + 1
    prompt = _text("prompts/design.md")
    for phrase in ("## The records the process offers", "What could a later job of this process need to inherit",
                   "What might other work need from this", "What does this work need from elsewhere",
                   "`optional`", "`default_reason`", "A default is a recommendation, never a setting", "`requires`",
                   "a gate of its own on the producing\n    stage", "never a line added to a review",
                   "whose `for` names the record", "An intrinsic record's producer is never a `for` stage",
                   "Ask the owner about a record only where it is a real choice", "one line each: what it holds, why",
                   "`skippable_reason`", "`crosswalk`", "`activity`"):
        assert phrase in prompt, phrase
    for gone in ("`continuity`", "**terminal**", "**feeder**"):
        assert gone not in prompt, gone
    patterns = _text("static/patterns.md")
    for phrase in ("## 11. The records a process offers", "**Records, not kinds of process**", "**Intrinsic or optional.**",
                   "**Work for a record is conditioned on it.**", "a record that later work acts on without re-checking needs more than shape",
                   "`reconcile` (the default)", "**Establishing a record.**"):
        assert phrase in patterns, phrase
    for gone in ("**Terminal:**", "**Feeder:**", "**Continuing:**"):
        assert gone not in patterns, gone
    rubric = _text("static/readiness.md")
    for n in range(32, 38):
        assert rubric.split(f"| {n} |")[1].split("\n")[0].rstrip().endswith("| high |"), n
    assert "checks only that record" in rubric.split("| 37 |")[1].split("\n")[0]
    assert "continuity" not in rubric


# -- Slice 1: the ledger file and the package check read a design with no classification -----


def _garden_without_continuity(tmp_path: Path, record_edit=None, recipe_edit=None) -> tuple[Path, Path]:
    """The garden-log fixture with its recipe-builder@15 `continuity` removed, as @16 writes it."""
    root = tmp_path / "garden-log"
    shutil.copytree(FIXTURES / "garden-log", root)
    doc = yaml.safe_load((root / "recipe.yaml").read_text(encoding="utf-8"))
    del doc["continuity"]
    doc["project_outputs"][0]["standing"] = True
    if recipe_edit:
        recipe_edit(doc)
    (root / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    raw = json.loads((root / "ledger.json").read_text(encoding="utf-8"))
    del raw["continuity"]
    raw["ledger"] = [e for e in raw["ledger"] if e["id"] != "L-CONT"]
    raw["handoff"]["records"][0]["optional"] = False
    if record_edit:
        record_edit(raw["handoff"]["records"][0])
    (root / "ledger.json").write_text(json.dumps(raw), encoding="utf-8")
    return root, root / "ledger.json"


def test_a_ledger_file_with_no_classification_is_checked(tmp_path):
    root, ledger = _garden_without_continuity(tmp_path / "a")
    assert package_check(root, ledger, True, True) == []
    assert _valid(json.loads(ledger.read_text(encoding="utf-8")), _schema("ledger_file"))
    root, ledger = _garden_without_continuity(tmp_path / "b", recipe_edit=lambda d: d.update(continuity="continuing"))
    assert _has(package_check(root, ledger, True, True), "continuity: the recipe declares it, but it follows from the records")
    def unestablished(d):
        d["steps"][0].pop("when_unbound")
        d["steps"][1]["gates"].pop()  # the owner's check of the first log
    root, ledger = _garden_without_continuity(tmp_path / "c", recipe_edit=unestablished)
    assert _has(package_check(root, ledger, True, True), "handoff record garden_log: nothing establishes it")


def test_the_ledger_file_schema_follows_the_design():
    lf, design = _schema("ledger_file"), _schema("design_out")
    assert "continuity" not in lf["properties"]
    assert lf["properties"]["handoff"] == design["properties"]["handoff"]
    gen = _text("prompts/generate.md")
    assert '"handoff": <the design\'s handoff>' in gen and "Write no `continuity`" in gen and "continuity\":" not in gen


def test_older_designs_are_still_checked_as_they_were():
    """A run pinned to recipe-builder@15 runs today's `check-handoff` on a design that classified the process."""
    legacy = copy.deepcopy(_design([{k: v for k, v in LOG.items() if k not in ("optional", "default", "default_reason")}]))
    legacy["continuity"] = {"kinds": ["continuing"], "ledger_id": "L-CONT"}
    assert _has(handoff_problems(legacy), "continuity: ledger_id 'L-CONT' names no `decision` entry")
    legacy["ledger"] = [{"id": "L-CONT", "kind": "decision"}]
    assert handoff_problems(legacy) == []
