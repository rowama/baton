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
BUILDER = ROOT / "tests" / "fixtures" / "recipes" / "recipe-builder-v23"  # frozen by 2026-12-builder-successor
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
    assert loaded.recipe.ref == "recipe-builder@23" and not loaded.warnings  # @20: change 2026-12-builder-waiting-stages
    assert load_recipe(FIXTURES / "recipe-builder-v16").recipe.ref == "recipe-builder@16"
    assert load_recipe(FIXTURES / "recipe-builder-v17").recipe.ref == "recipe-builder@17"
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


# -- Slice 2: generating optional records, and the package check (criteria 4, 5) -------------

GARDEN = FIXTURES / "garden-log"


def _garden(tmp_path: Path, recipe_edit=None, handoff_edit=None) -> tuple[Path, Path]:
    """A copy of the generated garden-log fixture and its ledger file, each edited."""
    root = tmp_path / "garden-log"
    shutil.copytree(GARDEN, root)
    if recipe_edit:
        doc = yaml.safe_load((root / "recipe.yaml").read_text(encoding="utf-8"))
        recipe_edit(doc)
        (root / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    raw = json.loads((root / "ledger.json").read_text(encoding="utf-8"))
    if handoff_edit:
        handoff_edit(raw)
    (root / "ledger.json").write_text(json.dumps(raw), encoding="utf-8")
    return root, root / "ledger.json"


def _step(doc: dict, sid: str) -> dict:
    return next(s for s in doc["steps"] if s["id"] == sid)


def _rec(raw: dict) -> dict:
    return raw["handoff"]["records"][0]


def _both(doc: dict, **kw) -> None:
    """Set keys on the log's project_inputs and project_outputs entries alike."""
    doc["project_inputs"][0].update(kw)
    doc["project_outputs"][0].update(kw)


def test_the_generated_recipe_offers_its_log_and_matches_its_design():
    from baton.recipe import validate_recipe

    loaded, issues = validate_recipe(GARDEN)
    assert [i.code for i in issues] == []
    assert loaded.recipe.continuity is None and loaded.recipe.optional_roles() == {"garden_log"}
    assert package_check(GARDEN, GARDEN / "ledger.json", True, True) == []
    assert _valid(json.loads((GARDEN / "ledger.json").read_text(encoding="utf-8")), _schema("ledger_file"))


@pytest.mark.parametrize("recipe_edit, handoff_edit, expect", [
    (lambda d: d.update(continuity="continuing"), None, "continuity: the recipe declares it, but it follows from the records"),
    (lambda d: _both(d, optional=False, default=None, default_reason=None), None,
     "is intrinsic in the recipe's `project_outputs`, optional in the design"),
    (lambda d: _both(d, default="inactive"), None, "its default is 'inactive' in the recipe, 'active' in the design"),
    (lambda d: d["project_outputs"][0].pop("default_reason"), None, "the recipe gives no `default_reason`"),
    (None, lambda r: _rec(r).update(requires=["soil_report"]), "requires [] in the recipe, ['soil_report'] in the design"),
    (lambda d: _step(d, "keep_log").update({"for": ["soil_report"]}), None,
     "its producer, step 'keep_log', runs only for soil_report; add 'garden_log' to its `for`"),
    (None, lambda r: _rec(r)["truth"].update(level="review"), "needs a `review` gate of its own with `for: [garden_log]`"),
    (lambda d: _step(d, "keep_log")["gates"].append({"type": "review", "rubric": "prompts/keep_log.md"}),
     lambda r: _rec(r)["truth"].update(level="review"), "never a shared review"),
    (None, lambda r: r["handoff"]["reads"].append({"role": "garden_log2", "from": "x", "optional": False}),
     "no `project_inputs` role 'garden_log2'"),
    (lambda d: d["project_inputs"].append({"role": "soil_report", "description": "A lab's soil test", "required": False}),
     lambda r: r["handoff"]["reads"].append({"role": "soil_report", "from": "the soil lab", "optional": True,
                                              "default": "inactive", "default_reason": "Only after a lab test"}),
     "handoff read soil_report: is intrinsic in the recipe's `project_inputs`, optional in the design"),
])
def test_the_package_check_holds_the_records_to_the_design(tmp_path, recipe_edit, handoff_edit, expect):
    root, ledger = _garden(tmp_path, recipe_edit, handoff_edit)
    got = package_check(root, ledger, True, True)
    assert any(expect in p for p in got), got


def test_an_intrinsic_record_is_produced_by_shared_work(tmp_path):
    def intrinsic(d):
        _both(d, optional=False, default=None, default_reason=None)
        for e in (d["project_inputs"][0], d["project_outputs"][0]):
            for k in ("optional", "default", "default_reason"):
                e.pop(k)

    def design(r):
        for k in ("default", "default_reason"):
            _rec(r).pop(k)
        _rec(r)["optional"] = False

    root, ledger = _garden(tmp_path, intrinsic, design)
    got = package_check(root, ledger, True, True)
    assert any("is intrinsic, but its producer, step 'keep_log', runs only for garden_log" in p for p in got), got
    root, ledger = _garden(tmp_path / "ok", lambda d: (intrinsic(d), _step(d, "keep_log").pop("for")), design)
    assert package_check(root, ledger, True, True) == []


def test_a_review_truth_check_of_its_own_passes(tmp_path):
    def own_gate(d):
        _step(d, "keep_log")["gates"].insert(1, {"type": "review", "for": ["garden_log"], "rubric": "prompts/keep_log.md"})
    root, ledger = _garden(tmp_path, own_gate, lambda r: _rec(r)["truth"].update(level="review"))
    assert package_check(root, ledger, True, True) == []


def test_the_ledger_file_schema_follows_the_design():
    lf, design = _schema("ledger_file"), _schema("design_out")
    assert "continuity" not in lf["properties"]
    assert lf["properties"]["handoff"] == design["properties"]["handoff"]
    gen = _text("prompts/generate.md")
    assert '"handoff": <the design\'s handoff>' in gen and "Write no `continuity`" in gen and "continuity\":" not in gen
    for phrase in ("8. Write the records the process offers", "`optional: true`", "`default`, `default_reason` and\n     `requires`",
                   "on both its `project_outputs` and its `project_inputs` entry", "`for: [<role>]`",
                   "a gate of its own", "never a criterion added to a\n     shared review", "An intrinsic record's producer has no `for`",
                   "`when_unbound: [<role>]`", "`skippable_reason`", "keeping the stage's id as the step's id"):
        assert phrase in gen, phrase


def test_older_designs_are_still_checked_as_they_were():
    """A run pinned to recipe-builder@15 runs today's `check-handoff` on a design that classified the process."""
    legacy = copy.deepcopy(_design([{k: v for k, v in LOG.items() if k not in ("optional", "default", "default_reason")}]))
    legacy["continuity"] = {"kinds": ["continuing"], "ledger_id": "L-CONT"}
    assert _has(handoff_problems(legacy), "continuity: ledger_id 'L-CONT' names no `decision` entry")
    legacy["ledger"] = [{"id": "L-CONT", "kind": "decision"}]
    assert handoff_problems(legacy) == []


PROJECT = {"paths": {"docs": "docs/out"}}
LOG_PATH = "docs/out/garden-log.md"
TENDED = {"name": "my own garden", "recipe": "garden-log", "records": ["garden_log"]}


@pytest.fixture
def store(tmp_path: Path):
    from baton.store import Store
    from runkit import Clock

    with Store(tmp_path / "project", clock=Clock()) as s:
        yield s


def _job(store, n: int, workstream=None):
    from baton import engine

    return engine.start(store, load_recipe(GARDEN), {}, project=PROJECT, run_id=f"r_20261210_{n:02d}00", workstream=workstream)


def _do(ctx, step: str, artifacts=None, unchanged=None):
    from baton import engine
    from runkit import WRITER
    from runkit import write_result as write

    p = engine.begin_attempt(ctx, step, "owner", WRITER)
    write(p, {}, artifacts=artifacts, **({"unchanged": unchanged} if unchanged is not None else {}))
    return engine.submit(ctx, step)


@pytest.mark.not_slow("in-process runs over a bare store")
def test_one_recipe_serves_a_one_time_plan_and_a_garden_tended_season_after_season(store):
    """The fixture in two bodies of work: one that keeps the log (three seasons), one that does not (a one-time
    plan: no log owed, its step and its check skipped)."""
    from baton import engine, publish

    # A one-time garden plan: the log is not kept, so its work is skipped and nothing is owed.
    once = _job(store, 1)
    assert once.record().started["records_active"] == []
    assert once.record().started.get("roles_to_establish", []) == []
    assert _do(once, "survey").outcome == "passed" and _do(once, "plant").outcome == "passed"
    assert once.log.state().step("keep_log").state == "skipped"
    skipped = next(e for e in once.log.events() if e.type == "step_skipped" and e.step_path == "keep_log")
    assert skipped.data == {"cause": "record_inactive", "roles": ["garden_log"]}
    assert once.log.state().state == "completed" and not (store.root / LOG_PATH).exists()

    # A garden tended season after season keeps it: the first season establishes it, and the owner checks it.
    one = _job(store, 2, ("tended", TENDED))
    assert one.record().started["records_active"] == ["garden_log"]
    assert one.record().started["roles_to_establish"] == ["garden_log"]
    _do(one, "survey"), _do(one, "plant")
    _do(one, "keep_log", {"garden_log": ("garden-log.md", b"# Garden log\n- Bed 1: roses\n")})
    engine.decide(one, "keep_log", "approve", "Yes, that's what is growing.")
    assert one.log.state().state == "completed"

    # The next season reads it without asking and adds to it, with no publish conflict and no check of a first log.
    two = _job(store, 3, ("tended", TENDED))
    assert two.record().started["roles_to_establish"] == []
    _do(two, "survey"), _do(two, "plant")
    out = _do(two, "keep_log", {"garden_log": ("garden-log.md", b"# Garden log\n- Bed 1: roses\n- Bed 2: tulips\n")})
    assert out.outcome == "passed" and publish.pending(two) == [] and two.log.state().state == "completed"

    # A season with no planting leaves it unchanged, with a reason.
    three = _job(store, 4, ("tended", TENDED))
    _do(three, "survey"), _do(three, "plant")
    assert _do(three, "keep_log", unchanged=[{"role": "garden_log", "reason": "Nothing was planted this season."}]).outcome == "passed"
    assert three.log.state().state == "completed"
    assert (store.root / LOG_PATH).read_text(encoding="utf-8") == "# Garden log\n- Bed 1: roses\n- Bed 2: tulips\n"



# -- Slice 3: the builder's own trial, the event brief (criterion 7) ------------------------

EVENT = FIXTURES / "event-brief"  # the builder generates it in tests/test_recipe_builder_runs.py


BRIEF_PATH = "docs/out/event-brief.md"
SERIES = {"name": "the monthly meet-up", "recipe": "event-brief", "records": ["event_brief"]}
FIRST = b"# Meet-up, 5 March\n\n- Venue: the library hall\n- Access: step-free entrance, hearing loop\n"
SECOND = b"# Meet-up, 2 April\n\n- Venue: the community centre\n- Access: step-free entrance, hearing loop\n"


def _meeting(store, n: int, workstream=None):
    from baton import engine

    return engine.start(store, load_recipe(EVENT), {}, project=PROJECT, run_id=f"r_20261210_{n:02d}10", workstream=workstream)


def _brief(ctx, text: bytes):
    """Gather the facts and write the brief; the owner accepts it. Returns the write_brief packet."""
    from baton import engine
    from runkit import WRITER
    from runkit import write_result as write

    p = engine.begin_attempt(ctx, "gather", "owner", WRITER)
    write(p, {"facts": {"brief": text.decode()}})
    assert engine.submit(ctx, "gather").outcome == "passed"
    p = engine.begin_attempt(ctx, "write_brief", "owner", WRITER)
    write(p, {}, artifacts={"brief": ("brief.md", text)})
    engine.submit(ctx, "write_brief")
    engine.decide(ctx, "write_brief", "approve", "Yes, that's the brief.")
    return p


@pytest.mark.not_slow("in-process runs over a bare store")
def test_the_event_brief_serves_a_one_off_and_a_series(store):
    """The generated recipe, no fork: a one-off's brief is accepted and owes nothing; a series keeps it, and the
    second meeting reads it, changes the venue, keeps the accessibility arrangements, and hands on a new version."""
    from baton import engine, publish

    once = _meeting(store, 1)
    assert once.record().started["records_active"] == []
    _brief(once, FIRST)
    assert once.log.state().step("keep_brief").state == "skipped" and once.log.state().state == "completed"
    assert not (store.root / BRIEF_PATH).exists()

    first = _meeting(store, 2, ("monthly", SERIES))
    assert first.record().started["roles_to_establish"] == ["event_brief"]
    _brief(first, FIRST)
    assert _do(first, "keep_brief", {"event_brief": ("event-brief.md", FIRST)}).outcome == "needs_human"
    engine.decide(first, "keep_brief", "approve", "Yes, keep that one.")
    assert first.log.state().state == "completed"

    second = _meeting(store, 3, ("monthly", SERIES))
    assert second.record().started["roles_to_establish"] == []
    p = _brief(second, SECOND)
    got = [f.read_bytes() for f in (p.dir / "inputs").glob("last_brief*")]
    assert got == [FIRST]  # the second meeting starts from the first's brief
    out = _do(second, "keep_brief", {"event_brief": ("event-brief.md", SECOND)})
    assert out.outcome == "passed" and publish.pending(second) == [] and second.log.state().state == "completed"
    kept = (store.root / BRIEF_PATH).read_bytes()
    assert b"community centre" in kept and b"hearing loop" in kept and b"library hall" not in kept
