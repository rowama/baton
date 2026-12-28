"""Change 2026-12-builder-continuity (Decisions 0195, 0203): recipe-builder finds whether a process is terminal, a
feeder or continuing, and designs what each run hands to the next.

That change is superseded by 2026-12-builder-workstreams (Decision 0209), which keeps its design and generation of
records and drops the classification. Its version, recipe-builder@15, is frozen under
``tests/fixtures/recipes/recipe-builder-v15``, and these tests hold that frozen copy, and the runtime's checks that
still read a @15 design or ledger file, to what @15 did. ``tests/test_builder_workstreams.py`` covers @16."""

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
from runkit import Clock, make_recipe, informed

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "recipes"
BUILDER = FIXTURES / "recipe-builder-v15"  # frozen by 2026-12-builder-workstreams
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
(QUESTION,) = informed([QUESTION])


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
    assert loaded.recipe.ref == "recipe-builder@15"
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


# -- Slice 2: the handoff in the design, and the audit (criteria 2-7) ----------------

from baton.recipe_check import handoff_problems  # noqa: E402


def _design_schema() -> dict:
    return json.loads((BUILDER / "schemas" / "design_out.json").read_text(encoding="utf-8"))


STAGE_IDS = ["survey", "plant"]
LOG = {"role": "garden_log", "holds": "What was planted where", "standing": True, "produced_by": "plant",
       "update": "Each planting adds a line", "truth": {"level": "review", "reason": "Next season rests on it"},
       "concurrency": {"strategy": "append", "reason": "A log only grows", "decided_by": "builder"},
       "establish": {"how": "From the first survey", "proportion": "A line per bed, up to a page"}}
PLAN = {"role": "bed_plan", "holds": "Which bed gets what", "standing": False, "produced_by": "survey",
        "update": "Written fresh each run", "truth": {"level": "shape", "reason": "The planter re-checks it on site"}}
CONT_DECISION = {"id": "L-CONT", "statement": "continuing", "kind": "decision", "scope": "class", "status": "confirmed",
                 "basis": "b", "owner_words": "Carried on"}


def _handoff(*records, reads=(), adoption=...) -> dict:
    h = {"records": list(records), "reads": list(reads),
         "adoption": {"needs": "none", "reason": "Baton's adoption is enough"} if adoption is ... else adoption}
    return h


def _part(kinds: list[str], handoff) -> dict:
    """Only the parts of a design this change adds, checked against those parts of the schema."""
    return {"continuity": {"kinds": kinds, "ledger_id": "L-CONT"}, "handoff": handoff}


def _ok(part: dict) -> bool:
    full = _design_schema()
    schema = {"$schema": full.get("$schema"), "type": "object",
              "properties": {k: full["properties"][k] for k in ("continuity", "handoff")},
              "required": ["continuity", "handoff"], "allOf": full["allOf"]}
    try:
        jsonschema.validate(part, schema)
    except jsonschema.ValidationError:
        return False
    return True


def test_a_terminal_design_hands_on_nothing_but_may_read():
    assert _ok(_part(["terminal"], None))
    reads = [{"role": "bed_plan", "from": "planning the beds"}]
    assert _ok(_part(["terminal"], _handoff(reads=reads, adoption=None)))
    assert not _ok(_part(["terminal"], _handoff(PLAN)))
    assert not _ok(_part(["terminal", "continuing"], None))


def test_a_feeder_or_continuing_design_lists_its_records():
    assert not _ok(_part(["feeder"], None))
    assert not _ok(_part(["feeder"], _handoff()))  # at least one record
    assert _ok(_part(["feeder"], _handoff(PLAN, adoption=None)))
    assert _ok(_part(["continuing"], _handoff(LOG)))
    assert _ok(_part(["feeder", "continuing"], _handoff(PLAN, LOG)))


def test_a_continuing_design_hands_on_a_standing_record_with_its_rules():
    assert not _ok(_part(["continuing"], _handoff(PLAN)))  # criterion 7: continuing hands on a standing record
    assert not _ok(_part(["continuing"], _handoff(LOG, adoption=None)))  # adoption is stated
    for key in ("concurrency", "establish"):
        assert not _ok(_part(["continuing"], _handoff({k: v for k, v in LOG.items() if k != key}))), key
    for key in ("produced_by", "update", "truth"):
        assert not _ok(_part(["continuing"], _handoff({k: v for k, v in LOG.items() if k != key}))), key
    assert not _ok(_part(["continuing"], _handoff({**LOG, "truth": {"level": "trust", "reason": "r"}})))
    assert not _ok(_part(["continuing"], _handoff({**LOG, "truth": {"level": "review"}})))  # a reason, always
    owner = {**LOG, "concurrency": {"strategy": "serialize", "reason": "r", "decided_by": "owner"}}
    assert not _ok(_part(["continuing"], _handoff(owner)))  # the owner's choice names its entry
    assert _ok(_part(["continuing"], _handoff({**owner, "concurrency": {**owner["concurrency"], "ledger_id": "L-SER"}})))
    assert _ok(_part(["continuing"], _handoff({**LOG, "skippable_reason": "A season with no planting changes nothing"})))
    reads = [{"role": "Bed Plan", "from": "planning"}]
    assert not _ok(_part(["continuing"], _handoff(LOG, reads=reads)))


def _design(records, kinds=("continuing",), ledger=(CONT_DECISION,)) -> dict:
    return {"stages": [{"id": i} for i in STAGE_IDS], "ledger": list(ledger),
            "continuity": {"kinds": list(kinds), "ledger_id": "L-CONT"}, "handoff": _handoff(*records)}


def test_the_handoff_check_finds_what_the_schema_cannot():
    assert handoff_problems(_design([LOG, PLAN]), "none") == []
    assert any("names no `decision` entry" in p for p in handoff_problems(_design([LOG], ledger=()), "none"))
    assert any("produced_by 'harvest' is not a stage" in p for p in handoff_problems(_design([{**LOG, "produced_by": "harvest"}])))
    assert any("named twice" in p for p in handoff_problems(_design([LOG, LOG])))
    prog = {**LOG, "truth": {"level": "program", "reason": "every bed named exists"}}
    assert any("software limit is `none`" in p for p in handoff_problems(_design([prog]), "none"))
    assert handoff_problems(_design([prog]), "simple") == []
    owner = {**LOG, "concurrency": {"strategy": "serialize", "reason": "r", "decided_by": "owner", "ledger_id": "L-SER"}}
    assert any("concurrency" in p for p in handoff_problems(_design([owner])))
    ser = {**CONT_DECISION, "id": "L-SER"}
    assert handoff_problems(_design([owner], ledger=(CONT_DECISION, ser))) == []
    assert any("truth.ledger_id" in p for p in handoff_problems(_design([{**LOG, "truth": {**LOG["truth"], "ledger_id": "L-X"}}])))
    assert handoff_problems({"stages": [], "ledger": [CONT_DECISION], "continuity": {"kinds": ["terminal"], "ledger_id": "L-CONT"},
                             "handoff": None}) == []


def test_the_design_is_gated_by_the_handoff_check_and_the_prompt_and_rubric_carry_the_rules(loaded):
    g = next(s for s in loaded.recipe.steps if s.id == "shape")
    design = next(s for s in g.steps if s.id == "design")
    runs = [getattr(gt, "run", None) for gt in design.gates]
    assert "baton recipe check-handoff --result" in runs
    assert runs.index("baton recipe check-handoff --result") == runs.index("baton recipe check-guesses --result") + 1
    prompt = _text("prompts/design.md")
    for phrase in ("## What each run hands to the next", "Updating the\n    records is part of finishing the work",
                   "needs more than shape", "before the run's last owner acceptance", "`rating_signal`",
                   "`decided_by: builder`", "two runs updating it at once", "`proportion`", "`skippable_reason`",
                   "`crosswalk`", "`activity`"):
        assert phrase in prompt, phrase
    rubric = _text("static/readiness.md")
    for n in range(32, 37):
        assert f"| {n} |" in rubric and rubric.split(f"| {n} |")[1].split("\n")[0].rstrip().endswith("| high |"), n


# -- Slice 3: generating the contract (criterion 8) -----------------------------------

import shutil  # noqa: E402

import yaml  # noqa: E402

from baton.recipe_check import check as package_check  # noqa: E402

GARDEN = FIXTURES / "garden-log-v1"  # as recipe-builder@15 wrote it; @16 rewrote garden-log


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


def _problems(tmp_path, recipe_edit=None, handoff_edit=None, require=True) -> list[str]:
    root, ledger = _garden(tmp_path, recipe_edit, handoff_edit)
    return package_check(root, ledger, True, require)


def test_the_generated_recipe_loads_and_matches_its_design():
    _loaded, issues = validate_recipe(GARDEN)
    assert [i.code for i in issues] == []
    assert package_check(GARDEN, GARDEN / "ledger.json", True, True) == []
    v = jsonschema.Draft202012Validator(json.loads((BUILDER / "schemas" / "ledger_file.json").read_text(encoding="utf-8")))
    assert list(v.iter_errors(json.loads((GARDEN / "ledger.json").read_text(encoding="utf-8")))) == []


def _rec(raw: dict) -> dict:
    return raw["handoff"]["records"][0]


def _step(doc: dict, sid: str) -> dict:
    return next(s for s in doc["steps"] if s["id"] == sid)


@pytest.mark.parametrize("recipe_edit, handoff_edit, expect", [
    (None, lambda r: (r.pop("continuity"), r.pop("handoff")), "must carry the design's `handoff`"),
    (lambda d: d.update(continuity="feeder"), None, "the recipe says 'feeder', the design 'continuing'"),
    (lambda d: d.update(project_outputs=[]), None, "hands on no `project_outputs` role 'garden_log'"),
    (None, lambda r: _rec(r).update(produced_by="survey"), "comes from step 'plant'; the design has stage 'survey'"),
    (lambda d: d["project_outputs"][0].update(standing=False), None, "is one per run in the recipe, standing in the design"),
    (lambda d: d["project_outputs"][0].pop("concurrency"), None, "concurrency is 'reconcile' in the recipe, 'append'"),
    (lambda d: d.update(project_inputs=[]), None, "also a `project_inputs` role"),
    (lambda d: (_step(d, "survey").pop("when_unbound"), _step(d, "plant")["gates"].pop()), None, "nothing establishes it"),
    (None, lambda r: _rec(r)["truth"].update(level="review"), "needs a `review` gate"),
    (None, lambda r: _rec(r)["truth"].update(level="program"), "needs a `script` gate"),
    (lambda d: _step(d, "plant").update(only_if="steps.survey.output.planting"), None, "does not run in every job (only_if)"),
    (lambda d: d["project_outputs"].append({"role": "seed_list", "description": "Seeds", "from": "steps.plant.artifacts.garden_log",
                                            "standing": False}), None, "project_outputs seed_list: the design hands on no such record"),
    (None, lambda r: r["handoff"]["reads"].append({"role": "bed_plan", "from": "planning the beds"}), "no `project_inputs` role 'bed_plan'"),
])
def test_the_package_check_holds_the_recipe_to_the_design(tmp_path, recipe_edit, handoff_edit, expect):
    got = _problems(tmp_path, recipe_edit, handoff_edit)
    assert any(expect in p for p in got), got


def test_a_skippable_producer_passes_with_the_designs_reason_and_old_ledgers_need_no_handoff(tmp_path):
    def skip(d):
        _step(d, "plant")["only_if"] = "steps.survey.output.planting"
    assert _problems(tmp_path / "a", skip, lambda r: _rec(r).update(skippable_reason="A season with no planting changes nothing")) == []
    assert _problems(tmp_path / "b", None, lambda r: (r.pop("continuity"), r.pop("handoff")), require=False) == []


def test_generate_writes_the_contract_and_is_held_to_it(loaded):
    gen = next(s for s in loaded.recipe.steps if s.id == "generate")
    assert any("--require-discovery --require-handoff" in (getattr(g, "run", "") or "") for g in gen.gates)
    prompt = _text("prompts/generate.md")
    for phrase in ('"continuity": <the design\'s continuity>', '"handoff": <the design\'s handoff>',
                   "8. Write what each run hands to the next", "keeping the stage's id as the step's id",
                   "`steps.<id>.workspace` with a `path`", "`when_unbound: [<role>]`", "A `review` truth level is a `review` gate",
                   "`script` gate", "`skippable_reason`", "or to declare it\n     unchanged"):
        assert phrase in prompt, phrase


PROJECT = {"paths": {"docs": "docs/out"}}
LOG_PATH = "docs/out/garden-log.md"


@pytest.fixture
def store(tmp_path: Path):
    from baton.store import Store
    from runkit import Clock

    with Store(tmp_path / "project", clock=Clock()) as s:
        yield s


def _season(store, n: int):
    from baton import engine

    return engine.start(store, load_recipe(GARDEN), {}, project=PROJECT, run_id=f"r_20261207_{n:02d}00")


def _do(ctx, step: str, artifacts=None, unchanged=None):
    from baton import engine
    from runkit import WRITER
    from runkit import write_result as write

    p = engine.begin_attempt(ctx, step, "owner", WRITER)
    write(p, {}, artifacts=artifacts, **({"unchanged": unchanged} if unchanged is not None else {}))
    return engine.submit(ctx, step)


@pytest.mark.not_slow("in-process runs over a bare store")
def test_the_generated_recipe_establishes_its_log_then_hands_it_on_across_three_runs(store):
    from baton import engine, publish

    # A garden with no log: the first run surveys, writes the first log, and the owner checks it.
    one = _season(store, 1)
    assert one.record().started["roles_to_establish"] == ["garden_log"]
    assert _do(one, "survey").outcome == "passed"
    _do(one, "plant", {"garden_log": ("garden-log.md", b"# Garden log\n- Bed 1: roses\n")})
    engine.decide(one, "plant", "approve", "Yes, that's what is growing.")
    assert one.log.state().state == "completed"

    # The next season reads it without asking, skips the survey, and adds to it: no publish conflict.
    two = _season(store, 2)
    assert two.record().started["roles_to_establish"] == []
    assert two.log.state().step("survey").state == "skipped"
    out = _do(two, "plant", {"garden_log": ("garden-log.md", b"# Garden log\n- Bed 1: roses\n- Bed 2: tulips\n")})
    assert out.outcome == "passed" and publish.pending(two) == [] and two.log.state().state == "completed"

    # A season with no planting leaves it unchanged, with a reason.
    three = _season(store, 3)
    assert _do(three, "plant", unchanged=[{"role": "garden_log", "reason": "Nothing was planted this season."}]).outcome == "passed"
    assert three.log.state().state == "completed"
    assert (store.root / LOG_PATH).read_text(encoding="utf-8") == "# Garden log\n- Bed 1: roses\n- Bed 2: tulips\n"
