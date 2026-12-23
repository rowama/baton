"""The handoff contract (change 2026-12-handoff-contract; Decisions 0195, 0196): what a run hands to the next."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest
import yaml
from jsonschema import Draft202012Validator

from runkit import OBJ, make_recipe

ROLE = {"role": "conventions", "description": "How this product's code is laid out and named", "media_type": "text/markdown",
        "required": False}
OUT = {"role": "conventions", "description": "How this product's code is laid out and named", "from": "steps.record.artifacts.conventions"}


def _steps() -> list[dict]:
    return [
        {"id": "record", "output_schema": "schemas/out.json",
         "inputs": [{"name": "conventions", "from": "project.conventions", "required": False}],
         "artifacts": [{"name": "conventions", "media_type": "text/markdown",
                        "publish": {"to": "{{ paths.docs }}/conventions.md"}},
                       {"name": "notes", "publish": {"to": "{{ paths.docs }}/{{ run.slug }}-notes.md"}},
                       {"name": "draft"}]},
        {"id": "code", "output_schema": "schemas/out.json", "workspace": "write", "depends_on": ["record"]},
        {"id": "loop", "steps": [{"id": "inner", "output_schema": "schemas/out.json",
                                  "artifacts": [{"name": "x"}]}]},
    ]


def _recipe(root: Path, outputs: list[dict] | None = None, steps: list[dict] | None = None, **top) -> Path:
    top.setdefault("continuity", "continuing")
    top.setdefault("project_inputs", [ROLE])
    make_recipe(root, steps if steps is not None else _steps(), schemas={"out.json": OBJ},
                project_outputs=[OUT] if outputs is None else outputs, **top)
    doc = yaml.safe_load((root / "recipe.yaml").read_text(encoding="utf-8"))
    for step in doc["steps"]:  # make_recipe writes every top-level entry as a leaf step; a group has neither key
        if "steps" in step:
            step.pop("requires"), step.pop("prompt")
            for inner in step["steps"]:
                inner.setdefault("requires", {"capabilities": ["structured_output"]})
                inner.setdefault("prompt", f"prompts/{inner['id']}.md")
                (root / inner["prompt"]).write_text(f"Do the {inner['id']} step.\n", encoding="utf-8")
    (root / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return root


def _issues(root: Path) -> tuple[set[str], set[str]]:
    from baton.recipe import validate_recipe

    _, issues = validate_recipe(root)
    return {i.code for i in issues if i.severity == "error"}, {i.code for i in issues if i.severity == "warning"}


@pytest.mark.not_slow("loads a recipe in process")
def test_a_continuing_recipe_declares_standing_and_feeder_roles(tmp_path):
    from baton.recipe import load_recipe

    ws = {"role": "architecture", "description": "The product's architecture as built", "from": "steps.code.workspace",
          "path": "{{ paths.docs }}/architecture.md", "concurrency": "serialize"}
    brief = {"role": "release_brief", "description": "What this release changed, for others", "standing": False,
             "from": "steps.record.artifacts.notes"}
    roles = [ROLE, {**ROLE, "role": "architecture", "description": "The product's architecture as built"}]
    r = load_recipe(_recipe(tmp_path / "r", [OUT, ws, brief], project_inputs=roles)).recipe
    conv, arch, rel = r.project_outputs
    assert r.continuity_kind == "continuing"
    assert [r.is_standing(o) for o in (conv, arch, rel)] == [True, True, False]  # standing by default when continuing (0196 Q5)
    assert [r.output_concurrency(o) for o in (conv, arch)] == ["reconcile", "serialize"]  # reconcile by default (Q4)
    assert arch.from_ == "steps.code.workspace" and arch.path.endswith("architecture.md")  # a coding step's record (Q8)
    assert r.standing_outputs() == [conv, arch]


@pytest.mark.not_slow("loads a recipe in process")
def test_a_feeder_roles_are_standing_only_when_declared(tmp_path):
    from baton.recipe import load_recipe

    r = load_recipe(_recipe(tmp_path / "r", [{**OUT, "from": "steps.record.artifacts.notes"}], continuity="feeder")).recipe
    assert r.continuity_kind == "feeder" and r.standing_outputs() == []  # per run: run.* in its path is fine


@pytest.mark.not_slow("loads a recipe in process")
def test_absent_continuity_is_terminal_and_old_recipes_load_and_hash_as_before(tmp_path):
    from baton.project import catalog
    from baton.recipe import load_recipe

    r = load_recipe(make_recipe(tmp_path / "r", [{"id": "a", "output_schema": "schemas/out.json"}], schemas={"out.json": OBJ})).recipe
    assert r.continuity is None and r.continuity_kind == "terminal" and r.project_outputs == []
    for rid, loaded in catalog().items():  # of the shipped recipes only the recipe builder hands on records (@24)
        assert loaded.recipe.continuity is None and bool(loaded.recipe.project_outputs) == (rid == "recipe-builder"), rid


@pytest.mark.parametrize("outputs, top, code", [
    ([{**OUT, "from": "steps.record.conventions"}], {}, "project_outputs.bad_from"),
    ([{**OUT, "from": "steps.nope.artifacts.conventions"}], {}, "project_outputs.from_unknown"),
    ([{**OUT, "from": "steps.loop.artifacts.x"}], {}, "project_outputs.from_unknown"),
    ([{**OUT, "from": "steps.inner.artifacts.x"}], {}, "project_outputs.from_in_group"),
    ([{**OUT, "from": "steps.record.artifacts.missing"}], {}, "project_outputs.not_published"),
    ([{**OUT, "from": "steps.record.artifacts.draft"}], {}, "project_outputs.not_published"),
    ([{**OUT, "from": "steps.record.artifacts.notes"}], {}, "project_outputs.standing_path_varies"),
    ([{**OUT, "from": "steps.code.workspace", "path": "docs/{{ run.slug }}.md"}], {}, "project_outputs.standing_path_varies"),
    ([{**OUT, "from": "steps.code.workspace"}], {}, "project_outputs.path_required"),
    ([{**OUT, "from": "steps.record.workspace", "path": "docs/c.md"}], {}, "project_outputs.not_workspace"),
    ([{**OUT, "path": "docs/c.md"}], {}, "project_outputs.path_with_artifact"),
    ([{**OUT, "from": "steps.code.workspace", "path": "{{ inputs.x }}/c.md"}], {}, "publish.bad_variable"),
    ([OUT], {"project_inputs": []}, "project_outputs.standing_not_read"),
    ([OUT], {"project_inputs": [{**ROLE, "many": True}]}, "project_outputs.standing_many"),
    ([OUT, OUT], {}, "project_outputs.duplicate_role"),
    ([{**OUT, "standing": False, "concurrency": "append"}], {}, "project_outputs.concurrency_not_standing"),
    ([OUT], {"continuity": "terminal"}, "project_outputs.terminal"),
    ([{**OUT, "description": "The record recipe-builder writes"}], {}, "neutrality.role_names_recipe"),
    ([{**OUT, "role": "policy"}], {}, "project_inputs.reserved_role"),
    ([{**OUT, "concurrency": "merge"}], {}, "recipe.invalid_value"),
    ([OUT], {"continuity": "ongoing"}, "recipe.invalid_value"),
    ([{**OUT, "kind": "doc"}], {}, "recipe.unknown_key"),
])
@pytest.mark.not_slow("loads a recipe in process")
def test_the_loader_refuses_bad_produced_roles(tmp_path, outputs, top, code):
    errors, _ = _issues(_recipe(tmp_path / "r", outputs, **top))
    assert code in errors


@pytest.mark.not_slow("loads a recipe in process")
def test_a_continuing_recipe_without_a_standing_role_is_warned(tmp_path):
    errors, warnings = _issues(_recipe(tmp_path / "r", [{**OUT, "standing": False}]))
    assert not errors and "continuity.no_standing_role" in warnings
    assert "continuity.no_standing_role" not in _issues(_recipe(tmp_path / "s"))[1]


@pytest.mark.not_slow("loads a recipe in process")
def test_when_unbound_names_declared_roles_on_steps_groups_and_gates(tmp_path):
    from baton.recipe import load_recipe

    steps = _steps()
    steps[0]["when_unbound"] = ["conventions"]
    steps[2]["when_unbound"] = ["conventions"]
    steps[1]["gates"] = [{"type": "schema", "when_unbound": ["conventions"]}]
    r = load_recipe(_recipe(tmp_path / "r", steps=steps)).recipe
    assert r.steps[0].when_unbound == ["conventions"] and r.steps[1].gates[0].when_unbound == ["conventions"]

    for i, where in ((0, "step"), (2, "group"), (1, "gate")):
        bad = copy.deepcopy(_steps())
        if where == "gate":
            bad[i]["gates"] = [{"type": "schema", "when_unbound": ["roadmap"]}]
        else:
            bad[i]["when_unbound"] = ["roadmap"]
        assert "when_unbound.unknown_role" in _issues(_recipe(tmp_path / where, steps=bad))[0], where
    empty = _steps()
    empty[0]["when_unbound"] = []
    assert "recipe.invalid_value" in _issues(_recipe(tmp_path / "empty", steps=empty))[0]


@pytest.mark.not_slow("loads a recipe in process")
def test_the_triage_step_takes_no_when_unbound(tmp_path):
    triage = {"id": "triage", "output_schema": "schemas/triage.json", "when_unbound": ["conventions"]}
    root = make_recipe(tmp_path / "r", [triage, {"id": "a", "output_schema": "schemas/out.json", "depends_on": ["triage"]}],
                       schemas={"out.json": OBJ, "triage.json": {"type": "object", "required": ["level"],
                                                                  "properties": {"level": {"type": "string"}}}},
                       project_inputs=[ROLE], complexity={"levels": ["minor", "major"], "triage_step": "triage"})
    assert "when_unbound.on_triage" in _issues(root)[0]


@pytest.mark.not_slow("loads a recipe in process")
def test_catalog_summaries_carry_continuity_and_produced_roles_but_framing_does_not(tmp_path):
    from baton.frame import _summary
    from baton.project import builtin_recipe
    from baton.recipe import load_recipe

    feed = {"role": "release_brief", "description": "What this release changed", "standing": False, "from": "steps.record.artifacts.notes"}
    loaded = load_recipe(_recipe(tmp_path / "r", [OUT, feed]))
    s = _summary(loaded, True, with_scope=True, with_outputs=True)
    assert s["continuity"] == "continuing"
    assert s["project_outputs"] == [
        {"role": "conventions", "description": OUT["description"], "standing": True},
        {"role": "release_brief", "description": "What this release changed", "standing": False},
    ]
    framing = _summary(loaded, True, with_scope=True)  # baton-frame@2's published listing has no place for them (0196)
    assert "continuity" not in framing and "project_outputs" not in framing
    schema = builtin_recipe("baton-frame@2").schemas["schemas/run_inputs.json"]["properties"]["recipes"]
    assert Draft202012Validator(schema).is_valid([framing])
    assert not Draft202012Validator(schema).is_valid([s])


@pytest.mark.not_slow("reads the published schema")
def test_the_published_format_takes_the_new_keys(tmp_path):
    from baton.data import path as data_path

    schema = json.loads((data_path("formats") / "baton-recipe-1.schema.json").read_text(encoding="utf-8"))
    steps = _steps()
    steps[0]["when_unbound"] = ["conventions"]
    raw = yaml.safe_load(_recipe(tmp_path / "r", steps=steps).joinpath("recipe.yaml").read_text(encoding="utf-8"))
    assert not list(Draft202012Validator(schema).iter_errors(raw))
    raw["continuity"] = "sometimes"
    assert list(Draft202012Validator(schema).iter_errors(raw))


# ---------------------------------------------------------------------------
# Slice 2: start, binding and establishing (criteria 3, 4)
# ---------------------------------------------------------------------------

PROJECT = {"paths": {"docs": "docs/out"}}


@pytest.fixture
def store(tmp_path: Path):
    from baton.store import Store
    from runkit import Clock

    with Store(tmp_path / "project", clock=Clock()) as s:
        yield s
REQUIRED_ROLE = {**ROLE, "required": True}  # even a required standing role does not stop the run that establishes it


def _keeper(root: Path, **top) -> Path:
    """survey (only when the record is missing) -> record (reads it, publishes it; a human check only when establishing)."""
    steps = [
        {"id": "survey", "output_schema": "schemas/out.json", "when_unbound": ["conventions"]},
        {"id": "record", "output_schema": "schemas/out.json", "depends_on": ["survey"],
         "inputs": [{"name": "conventions", "from": "project.conventions", "required": True}],
         "artifacts": [{"name": "conventions", "media_type": "text/markdown", "publish": {"to": "{{ paths.docs }}/conventions.md"}}],
         "gates": [{"type": "schema"}, {"type": "human", "prompt": "Is the new record right?", "when_unbound": ["conventions"]}]},
    ]
    top.setdefault("project_inputs", [REQUIRED_ROLE])
    return _recipe(root, [OUT], steps=steps, **top)


def _start(store, root: Path, **kw):
    from baton import engine
    from baton.recipe import load_recipe

    return engine.start(store, load_recipe(root), {}, project=PROJECT, **kw)


def _attest(store, text: str = "# Conventions v1\n", rel: str = "docs/out/conventions.md") -> dict:
    from baton import documents

    f = store.root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    return documents.attest(store, rel, "These are our conventions.")


def _events(ctx, etype: str) -> list:
    return [e for e in ctx.log.events() if e.type == etype]


def _packet(ctx, step: str):
    from baton import engine
    from runkit import WRITER

    coder = WRITER.model_copy(update={"capabilities": [*WRITER.capabilities, "repo_workspace"]})
    return engine.begin_attempt(ctx, step, "owner", coder)


@pytest.mark.not_slow("in-process run over a bare store")
def test_a_first_run_establishes_its_missing_record(store, tmp_path):
    from baton import engine
    from runkit import write_result

    ctx = _start(store, _keeper(tmp_path / "r"))
    started = ctx.record().started
    assert started["roles_unbound"] == ["conventions"] and started["roles_to_establish"] == ["conventions"]
    assert _events(ctx, "project_input_bound") == []
    assert ctx.log.state().step("survey").state == "ready"  # when_unbound: the record is missing
    roles, waiting = engine.project_inputs_status(ctx, ["record"])
    assert roles[0]["to_establish"] is True and roles[0]["bound"] is None and waiting == []

    write_result(_packet(ctx, "survey"), {})
    assert engine.submit(ctx, "survey").outcome == "passed"
    p = _packet(ctx, "record")
    man = json.loads((p.dir / "manifest.json").read_text(encoding="utf-8"))
    assert man["roles_to_establish"] == ["conventions"]
    assert man["not_applicable"] == [{"name": "conventions", "from": "project.conventions",
                                      "reason": "role 'conventions' has no record yet: this run establishes it"}]
    text = (p.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "## Records to establish" in text and "`conventions`" in text
    assert any("Is the new record right?" in c for c in man["exit_criteria"])  # the establishing check applies
    assert "Standing record `conventions` has no version yet: return artifact `conventions` to establish it." in man["exit_criteria"]
    write_result(p, {}, artifacts={"conventions": ("conventions.md", b"# Conventions\n")})
    assert engine.submit(ctx, "record").outcome != "passed"  # held at the owner's check
    assert ctx.log.state().step("record").state == "awaiting_human"


@pytest.mark.not_slow("in-process run over a bare store")
def test_a_later_run_reads_its_own_record_without_asking(store, tmp_path):
    from baton import engine
    from runkit import write_result

    doc = _attest(store)
    ctx = _start(store, _keeper(tmp_path / "r"))
    started = ctx.record().started
    assert started["roles_unbound"] == [] and started["roles_to_establish"] == []
    (bound,) = _events(ctx, "project_input_bound")
    assert bound.actor == "runtime" and bound.data["bound_by"] == "continuity" and "decision_id" not in bound.data
    (d,) = bound.data["documents"]
    assert d["path"] == "docs/out/conventions.md" and d["sha256"] == doc["document"]["accepted_sha256"] and d["version"] == 1
    assert not _events(ctx, "human_decision")  # nobody was asked (Decision 0196, Q1)
    (skip,) = _events(ctx, "step_skipped")
    assert skip.step_path == "survey" and skip.data == {"cause": "when_unbound", "roles": ["conventions"]}
    roles, waiting = engine.project_inputs_status(ctx, ["record"])
    assert roles[0]["bound_by"] == "continuity" and "to_establish" not in roles[0] and "decision_id" not in roles[0]

    p = _packet(ctx, "record")
    man = json.loads((p.dir / "manifest.json").read_text(encoding="utf-8"))
    (inp,) = man["inputs"]
    assert inp["source"]["bound_by"] == "continuity" and "roles_to_establish" not in man
    assert (p.dir / inp["path"]).read_text(encoding="utf-8") == "# Conventions v1\n"
    assert not any("Is the new record right?" in c for c in man["exit_criteria"])
    assert any(c.startswith("Standing record `conventions` is handed to the next run: return artifact `conventions`") and "`unchanged`" in c
               for c in man["exit_criteria"])
    assert "the record this process keeps" in (p.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    write_result(p, {}, artifacts={"conventions": ("conventions.md", b"# Conventions v2\n")})
    assert engine.submit(ctx, "record").outcome == "passed"  # the establishing check is skipped


@pytest.mark.not_slow("in-process run over a bare store")
def test_the_accepted_version_is_bound_not_an_unconfirmed_edit(store, tmp_path):
    from baton import documents

    doc = _attest(store)
    (store.root / "docs/out/conventions.md").write_text("# Edited by hand\n", encoding="utf-8")
    ctx = _start(store, _keeper(tmp_path / "r"))
    (bound,) = _events(ctx, "project_input_bound")
    (d,) = bound.data["documents"]
    assert d["sha256"] == doc["document"]["accepted_sha256"] and d["edited_since_accepted"] is False
    (change,) = documents.upstream_changes(store, ctx.run_id, ctx.log.events())
    assert change["change"] == "edited"  # reported as for any binding (§10.4)


@pytest.mark.not_slow("in-process run over a bare store")
def test_the_owner_binding_at_start_takes_the_place_of_continuity(store, tmp_path):
    from baton import documents
    from baton.recipe import load_recipe

    _attest(store)
    _attest(store, "# Someone else's conventions\n", "elsewhere/conventions.md")
    root = _keeper(tmp_path / "r")
    role, entries = documents.check_binding(store, load_recipe(root).recipe, "conventions", ["elsewhere/conventions.md"])
    ctx = _start(store, root, owner_roles={"conventions"})
    assert _events(ctx, "project_input_bound") == []  # nothing bound by continuity
    documents.record_binding(ctx, role, entries, "Use the other one.")
    started = ctx.record().started
    assert started["roles_unbound"] == [] and started["roles_to_establish"] == []
    (bound,) = _events(ctx, "project_input_bound")
    assert bound.data["documents"][0]["path"] == "elsewhere/conventions.md" and bound.data.get("decision_id")


@pytest.mark.not_slow("in-process run over a bare store")
def test_rebinding_a_record_carried_forward_works_as_today(store, tmp_path):
    from baton import engine

    _attest(store)
    _attest(store, "# Other\n", "elsewhere/conventions.md")
    ctx = _start(store, _keeper(tmp_path / "r"))
    out = engine.bind(ctx, "conventions", ["elsewhere/conventions.md"], "Use the other one.")
    assert out["rebound"] is True and out["stale"] == []
    assert ctx.record().binding("conventions").data["decision_id"] == out["decision_id"]


@pytest.mark.not_slow("in-process run over a bare store")
def test_when_unbound_and_applies_to_must_both_hold(store, tmp_path):
    from baton import engine
    from runkit import write_result

    triage = {"id": "triage", "output_schema": "schemas/triage.json"}
    deep = {"id": "deep", "output_schema": "schemas/out.json", "depends_on": ["triage"], "applies_to": ["major"],
            "when_unbound": ["conventions"]}
    root = make_recipe(tmp_path / "r", [triage, deep],
                       schemas={"out.json": OBJ, "triage.json": {"type": "object", "required": ["level"],
                                                                  "properties": {"level": {"enum": ["minor", "major"]}}}},
                       project_inputs=[ROLE], complexity={"levels": ["minor", "major"], "triage_step": "triage"})
    for level, state in (("minor", "skipped"), ("major", "blocked_on_deps")):
        ctx = _start(store, root, run_id=f"r_20261206_{'a1' if level == 'minor' else 'b2'}00")
        assert ctx.record().started["roles_unbound"] == ["conventions"] and "roles_to_establish" not in ctx.record().started
        write_result(_packet(ctx, "triage"), {"level": level})
        engine.submit(ctx, "triage")
        if level == "major":
            engine.decide(ctx, "triage", "approve", "Major it is.")
            state = "ready"
        assert ctx.log.state().step("deep").state == state, level
        if state == "skipped":
            assert ctx.record().last("step_skipped", "deep").data["cause"] == "complexity"

    _attest(store, "# Conventions\n", "conventions.md")  # not where this terminal recipe looks: still unbound
    ctx = _start(store, root, run_id="r_20261206_c300", owner_roles=set())
    assert ctx.log.state().step("deep").state == "blocked_on_deps"


@pytest.mark.not_slow("in-process run over a bare store")
def test_a_bound_role_skips_when_unbound_at_start_before_any_rating(store, tmp_path):
    from baton import documents
    from baton.recipe import load_recipe

    triage = {"id": "triage", "output_schema": "schemas/triage.json"}
    deep = {"id": "deep", "output_schema": "schemas/out.json", "depends_on": ["triage"], "applies_to": ["major"],
            "when_unbound": ["conventions"]}
    root = make_recipe(tmp_path / "r", [triage, deep],
                       schemas={"out.json": OBJ, "triage.json": {"type": "object", "required": ["level"],
                                                                  "properties": {"level": {"enum": ["minor", "major"]}}}},
                       project_inputs=[ROLE], complexity={"levels": ["minor", "major"], "triage_step": "triage"})
    _attest(store, "# Conventions\n", "conventions.md")
    role, entries = documents.check_binding(store, load_recipe(root).recipe, "conventions", ["conventions.md"])
    ctx = _start(store, root, owner_roles={"conventions"})
    documents.record_binding(ctx, role, entries, "Use our conventions.")
    assert ctx.record().started["roles_unbound"] == []
    assert ctx.log.state().step("deep").state == "skipped"
    assert ctx.record().last("step_skipped", "deep").data["cause"] == "when_unbound"


@pytest.mark.not_slow("in-process run over a bare store")
def test_a_recipe_without_the_contract_records_nothing_new(store, tmp_path):
    ctx = _start(store, make_recipe(tmp_path / "r", [{"id": "a", "output_schema": "schemas/out.json"}], schemas={"out.json": OBJ}))
    started = ctx.record().started
    assert "roles_unbound" not in started and "roles_to_establish" not in started


# ---------------------------------------------------------------------------
# Slice 3: publishing and close (criteria 5, 7, 8; the workspace source of 2)
# ---------------------------------------------------------------------------

RECORD = "docs/out/conventions.md"

from baton import publish  # noqa: E402


def _run(store, root: Path, n: int, **kw):
    return _start(store, root, run_id=f"r_20261206_{n:02d}00", **kw)


def _submit(ctx, step: str, artifacts: dict | None = None, unchanged: list | None = None):
    from baton import engine
    from runkit import write_result

    p = _packet(ctx, step)
    extra = {"unchanged": unchanged} if unchanged is not None else {}
    write_result(p, {}, artifacts=artifacts, **extra)
    return engine.submit(ctx, step)


def _record_text(store) -> str:
    return (store.root / RECORD).read_text(encoding="utf-8")


@pytest.mark.not_slow("in-process runs over a bare store")
def test_three_runs_update_one_standing_record_without_a_publish_conflict(store, tmp_path):
    from baton import documents, engine

    root = _keeper(tmp_path / "r")
    # Run 1 establishes the record.
    one = _run(store, root, 1)
    _submit(one, "survey")
    _submit(one, "record", {"conventions": ("conventions.md", b"# Conventions v1\n")})
    engine.decide(one, "record", "approve", "Yes, that's how we work.")
    assert _record_text(store) == "# Conventions v1\n" and one.log.state().state == "completed"

    # Run 2 reads it without asking and updates it: silent, though another run published the file last (§10.4).
    two = _run(store, root, 2)
    assert _submit(two, "record", {"conventions": ("conventions.md", b"# Conventions v2\n")}).outcome == "passed"
    assert publish.pending(two) == [] and _record_text(store) == "# Conventions v2\n"
    assert two.log.state().state == "completed"

    # Run 3 leaves it as it was, with a reason.
    three = _run(store, root, 3)
    assert _submit(three, "record", unchanged=[{"role": "conventions", "reason": "This job touched no naming."}]).outcome == "passed"
    (same,) = _events(three, "output_unchanged")
    assert same.actor == "worker" and same.data["role"] == "conventions" and same.data["reason"] == "This job touched no naming."
    assert _events(three, "artifact_published") == [] and three.log.state().state == "completed"
    doc = documents.collect(store)[RECORD]
    assert len(doc.versions) == 2 and _record_text(store) == "# Conventions v2\n"
    summary = engine_summary(three)
    assert "## Handed on" in summary and "`conventions`: left unchanged (This job touched no naming.)" in summary


def engine_summary(ctx) -> str:
    from baton.docs import summary

    return summary(ctx)


@pytest.mark.parametrize("artifacts, unchanged, why", [
    (None, None, "return artifact 'conventions' or declare it unchanged"),
    ({"conventions": ("c.md", b"# v2\n")}, [{"role": "conventions", "reason": "r"}], "both returned"),
    (None, [{"role": "roadmap", "reason": "r"}], "does not hand on"),
    (None, [{"role": "conventions", "reason": ""}], "unchanged.0.reason"),
])
@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_producing_step_must_update_or_declare_unchanged(store, tmp_path, artifacts, unchanged, why):
    _attest(store)
    ctx = _run(store, _keeper(tmp_path / "r"), 1)
    assert _submit(ctx, "record", artifacts, unchanged).outcome == "retry"
    (rej,) = _events(ctx, "result_rejected")
    assert any(why in r for r in rej.data["reasons"]), rej.data["reasons"]


@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_record_being_established_cannot_be_unchanged(store, tmp_path):
    ctx = _run(store, _keeper(tmp_path / "r"), 1)
    _submit(ctx, "survey")
    assert _submit(ctx, "record", unchanged=[{"role": "conventions", "reason": "Nothing to say."}]).outcome == "retry"
    (rej,) = _events(ctx, "result_rejected")
    assert any("this run establishes it" in r for r in rej.data["reasons"])


@pytest.mark.not_slow("in-process runs over a bare store")
def test_an_owner_edit_outside_baton_still_asks(store, tmp_path):
    from baton import engine

    _attest(store)
    ctx = _run(store, _keeper(tmp_path / "r"), 1)
    (store.root / RECORD).write_text("# The owner's own edit\n", encoding="utf-8")
    _submit(ctx, "record", {"conventions": ("conventions.md", b"# Conventions v2\n")})
    (conflict,) = publish.pending(ctx)
    assert conflict["kind"] == "publish_conflict" and _record_text(store) == "# The owner's own edit\n"
    assert ctx.log.state().state == "active"


@pytest.mark.not_slow("in-process runs over a bare store")
def test_status_lists_what_the_run_still_owes(store, tmp_path):
    from baton import handoff

    _attest(store)
    ctx = _run(store, _keeper(tmp_path / "r"), 1)
    assert handoff.missing(ctx) == [{"role": "conventions", "step": "record", "state": "ready"}]
    _submit(ctx, "record", unchanged=[{"role": "conventions", "reason": "No change."}])
    assert handoff.missing(ctx) == []


@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_skipped_producer_counts_as_unchanged(store, tmp_path):
    from baton import engine
    from runkit import write_result

    triage = {"id": "triage", "output_schema": "schemas/triage.json"}
    record = {"id": "record", "output_schema": "schemas/out.json", "depends_on": ["triage"], "applies_to": ["major"],
              "artifacts": [{"name": "conventions", "publish": {"to": "{{ paths.docs }}/conventions.md"}}]}
    root = make_recipe(tmp_path / "r", [triage, record],
                       schemas={"out.json": OBJ, "triage.json": {"type": "object", "required": ["level"],
                                                                  "properties": {"level": {"enum": ["minor", "major"]}}}},
                       continuity="continuing", project_inputs=[ROLE], project_outputs=[OUT],
                       complexity={"levels": ["minor", "major"], "triage_step": "triage"})
    _attest(store)
    ctx = _run(store, root, 1)
    write_result(_packet(ctx, "triage"), {"level": "minor"})
    engine.submit(ctx, "triage")
    (same,) = _events(ctx, "output_unchanged")
    assert same.data["reason"] == "skipped" and same.data["step"] == "record" and same.actor == "runtime"
    assert ctx.log.state().state == "completed"


def _coder(root: Path) -> Path:
    """code (workspace: write) hands on the architecture notes it keeps in the tree."""
    out = {"role": "architecture", "description": "The product's architecture as built", "from": "steps.code.workspace",
           "path": "{{ paths.docs }}/architecture.md"}
    role = {"role": "architecture", "description": "The product's architecture as built", "required": False}
    return make_recipe(root, [{"id": "code", "output_schema": "schemas/out.json", "workspace": "write",
                               "inputs": [{"name": "architecture", "from": "project.architecture", "required": False}]}],
                       schemas={"out.json": OBJ}, continuity="continuing", project_inputs=[role], project_outputs=[out])


@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_coding_step_hands_on_the_record_it_commits(store, tmp_path):
    from baton import documents
    from runkit import write_result

    root = _coder(tmp_path / "r")
    arch = store.root / "docs/out/architecture.md"
    one = _run(store, root, 1)
    assert one.record().roles_to_establish() == ["architecture"]
    p = _packet(one, "code")
    arch.parent.mkdir(parents=True, exist_ok=True)
    arch.write_text("# Architecture v1\n", encoding="utf-8")  # the coder writes it in place
    write_result(p, {"commit_sha": "abc123"})
    from baton import engine

    assert engine.submit(one, "code").outcome == "passed"
    (pub,) = _events(one, "artifact_published")
    assert pub.data["source"] == "workspace" and pub.data["role"] == "architecture" and pub.data["commit_sha"] == "abc123"
    assert pub.data["path"] == "docs/out/architecture.md" and one.log.state().state == "completed"
    assert len(documents.collect(store)["docs/out/architecture.md"].versions) == 1
    assert publish.pending(one) == []  # no drift: the tree is the workspace's

    two = _run(store, root, 2)
    assert two.record().binding("architecture").data["bound_by"] == "continuity"
    assert _submit(two, "code").outcome == "retry"  # neither changed nor declared unchanged
    assert any("update docs/out/architecture.md or declare it unchanged" in r
               for r in _events(two, "result_rejected")[0].data["reasons"])
    arch.write_text("# Architecture v2\n", encoding="utf-8")
    assert _submit(two, "code", unchanged=[{"role": "architecture", "reason": "r"}]).outcome == "retry"  # changed, said unchanged
    assert _submit(two, "code").outcome == "passed"
    assert len(documents.collect(store)["docs/out/architecture.md"].versions) == 2 and two.log.state().state == "completed"


# Slice 4: concurrent runs (criteria 6, 9)
# ---------------------------------------------------------------------------


def _strategy(root: Path, concurrency: str) -> Path:
    root = _keeper(root)
    doc = yaml.safe_load((root / "recipe.yaml").read_text(encoding="utf-8"))
    doc["project_outputs"][0]["concurrency"] = concurrency
    (root / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return root


def _manifest(ctx, step: str) -> tuple[dict, str]:
    st = ctx.log.state().step(step)
    pdir = ctx.attempt_dir(step, st.attempt) / "packet"
    return json.loads((pdir / "manifest.json").read_text(encoding="utf-8")), (pdir / "INSTRUCTIONS.md").read_text(encoding="utf-8")


@pytest.mark.not_slow("in-process runs over a bare store")
def test_reconcile_holds_a_stale_update_then_merges_it(store, tmp_path):
    from baton import documents
    from runkit import write_result

    _attest(store, "# Conventions\n- tabs\n")
    root = _keeper(tmp_path / "r")
    a, b = _run(store, root, 1), _run(store, root, 2)  # both start from version 1
    assert _submit(a, "record", {"conventions": ("c.md", b"# Conventions\n- tabs\n- snake_case\n")}).outcome == "passed"

    # b's update was made against version 1: held, not published, and not a publish conflict.
    out = _submit(b, "record", {"conventions": ("c.md", b"# Conventions\n- tabs\n- short names\n")})
    assert out.outcome == "retry" and "moved on" in out.reasons[0]
    (held,) = _events(b, "output_held")
    assert held.data["role"] == "conventions" and held.data["bound_version"] == 1 and held.data["current_version"] == 2
    assert held.data["strategy"] == "reconcile" and held.data["current_run"] == a.run_id
    assert _events(b, "artifact_published") == [] and publish.pending(b) == []
    assert _record_text(store) == "# Conventions\n- tabs\n- snake_case\n"
    ready = [e for e in b.log.events() if e.type == "step_ready" and e.data.get("after") == "output_held"]
    assert ready and ready[0].data["not_counted"] is True

    # The merge attempt gets the newer version beside the one it started from, and is checked again.
    p = _packet(b, "record")
    manifest, text = _manifest(b, "record")
    assert manifest["reconcile"] == [{"role": "conventions", "input": "conventions.latest", "bound_version": 1, "current_version": 2}]
    latest = next(i for i in manifest["inputs"] if i["name"] == "conventions.latest")
    assert latest["from"] == "project.conventions.latest" and latest["source"]["version"] == 2
    assert (p.dir / latest["path"]).read_text(encoding="utf-8") == "# Conventions\n- tabs\n- snake_case\n"
    assert "## Merge required" in text
    write_result(p, {}, artifacts={"conventions": ("c.md", b"# Conventions\n- tabs\n- snake_case\n- short names\n")})
    from baton import engine

    assert engine.submit(b, "record").outcome == "passed"
    assert publish.pending(b) == [] and b.log.state().state == "completed"
    assert _record_text(store) == "# Conventions\n- tabs\n- snake_case\n- short names\n"
    assert len(documents.collect(store)[RECORD].versions) == 3


@pytest.mark.not_slow("in-process runs over a bare store")
def test_an_attested_version_also_holds_a_run_that_did_not_see_it(store, tmp_path):
    _attest(store)
    ctx = _run(store, _keeper(tmp_path / "r"), 1)
    _attest(store, "# Conventions, as the owner now has them\n")
    assert _submit(ctx, "record", {"conventions": ("c.md", b"# Conventions v2\n")}).outcome == "retry"
    assert _events(ctx, "output_held")[0].data["current_version"] == 2


@pytest.mark.not_slow("in-process runs over a bare store")
def test_unchanged_is_never_held(store, tmp_path):
    _attest(store)
    root = _keeper(tmp_path / "r")
    a, b = _run(store, root, 1), _run(store, root, 2)
    _submit(a, "record", {"conventions": ("c.md", b"# Conventions v2\n")})
    assert _submit(b, "record", unchanged=[{"role": "conventions", "reason": "Nothing new."}]).outcome == "passed"
    assert _events(b, "output_held") == [] and b.log.state().state == "completed"


@pytest.mark.not_slow("in-process runs over a bare store")
def test_two_runs_establishing_one_record_merge_rather_than_overwrite(store, tmp_path):
    root = _keeper(tmp_path / "r")
    a, b = _run(store, root, 1), _run(store, root, 2)
    for ctx in (a, b):
        _submit(ctx, "survey")
    from baton import engine

    _submit(a, "record", {"conventions": ("c.md", b"# From run 1\n")})
    engine.decide(a, "record", "approve", "Good.")
    _submit(b, "record", {"conventions": ("c.md", b"# From run 2\n")})
    engine.decide(b, "record", "approve", "Good.")
    (held,) = _events(b, "output_held")
    assert held.data["bound_version"] == 0 and held.data["current_version"] == 1
    assert _record_text(store) == "# From run 1\n"
    _packet(b, "record")
    _, text = _manifest(b, "record")
    assert "no version: it was to establish it" in text


@pytest.mark.not_slow("in-process runs over a bare store")
def test_append_refuses_a_rewrite_and_holds_a_stale_append(store, tmp_path):
    _attest(store, "# Decisions\n- one\n")
    root = _strategy(tmp_path / "r", "append")
    a, b = _run(store, root, 1), _run(store, root, 2)
    out = _submit(a, "record", {"conventions": ("c.md", b"# Decisions (tidied)\n- one\n- two\n")})
    assert out.outcome == "retry" and any("output.append_rewrote" in r for r in out.reasons)
    assert _submit(a, "record", {"conventions": ("c.md", b"# Decisions\n- one\n- two\n")}).outcome == "passed"

    # b appends to version 1: the prefix holds, but the record moved on, so b merges.
    assert _submit(b, "record", {"conventions": ("c.md", b"# Decisions\n- one\n- three\n")}).outcome == "retry"
    assert _events(b, "output_held")[0].data["strategy"] == "append"
    # Its merge must now begin with version 2.
    out = _submit(b, "record", {"conventions": ("c.md", b"# Decisions\n- one\n- three\n")})
    assert out.outcome == "retry" and any("output.append_rewrote" in r for r in out.reasons)
    assert _submit(b, "record", {"conventions": ("c.md", b"# Decisions\n- one\n- two\n- three\n")}).outcome == "passed"
    assert _record_text(store) == "# Decisions\n- one\n- two\n- three\n" and b.log.state().state == "completed"


def _dispatch_leases(store, ctx, step: str = "record"):
    """What `Api._dispatch` asks before it starts a producing step (the project lock taken)."""
    from types import SimpleNamespace

    from baton.engine import Api

    return Api._role_leases(SimpleNamespace(project=SimpleNamespace(baton=store.baton)), ctx, step)


@pytest.mark.not_slow("in-process runs over a bare store")
def test_serialize_queues_the_second_run_until_the_first_closes(store, tmp_path):
    from baton import engine, handoff

    _attest(store)
    root = _strategy(tmp_path / "r", "serialize")
    a, b = _run(store, root, 1), _run(store, root, 2)
    assert _dispatch_leases(store, a) is None
    (lease,) = _events(a, "role_lease_acquired")
    assert lease.data == {"role": "conventions", "path": RECORD}

    # b's producing step waits, recorded once, with no conflict to resolve.
    waits = _dispatch_leases(store, b)
    assert waits["waiting_on_lease"] == [{"role": "conventions", "run": a.run_id, "step": "record", "since": lease.ts}]
    assert "release-lease" in waits["warnings"][0]
    _dispatch_leases(store, b)
    assert len(_events(b, "waiting_on_lease")) == 1 and _events(b, "role_lease_acquired") == []
    assert [(w["step_path"], w["role"], w["holder"]) for w in handoff.waiting(b)] == [("record", "conventions", a.run_id)]

    # a publishes and completes: its lease goes with it.
    assert _submit(a, "record", {"conventions": ("c.md", b"# Conventions v2\n")}).outcome == "passed"
    assert a.log.state().state == "completed"
    assert _events(a, "role_lease_released")[0].data == {"role": "conventions", "cause": "completed"}
    assert handoff.waiting(b) == []

    # b now takes the lease from version 2: its first attempt merges, and nothing is held.
    assert _dispatch_leases(store, b) is None
    (lease_b,) = _events(b, "role_lease_acquired")
    assert lease_b.data["current_version"] == 2
    p = _packet(b, "record")
    manifest, _ = _manifest(b, "record")
    assert manifest["reconcile"][0]["current_version"] == 2
    from runkit import write_result

    write_result(p, {}, artifacts={"conventions": ("c.md", b"# Conventions v3\n")})
    assert engine.submit(b, "record").outcome == "passed"
    assert _events(b, "output_held") == [] and publish.pending(b) == [] and _record_text(store) == "# Conventions v3\n"


@pytest.mark.not_slow("in-process runs over a bare store")
def test_the_owner_releases_a_stuck_lease_and_the_holder_merges(store, tmp_path):
    from baton import engine, handoff
    from baton.packet import EngineError

    _attest(store)
    root = _strategy(tmp_path / "r", "serialize")
    a, b = _run(store, root, 1), _run(store, root, 2)
    _dispatch_leases(store, a)
    assert _dispatch_leases(store, b)["waiting_on_lease"]
    with pytest.raises(EngineError, match="--note"):
        handoff.release_by_owner(a, "conventions", " ")
    with pytest.raises(EngineError, match="holds no lease"):
        handoff.release_by_owner(b, "conventions", "Let it go.")
    out = handoff.release_by_owner(a, "conventions", "Run 1 is parked; let run 2 go.", recorded_by="director")
    (dec,) = [e for e in _events(a, "human_decision") if e.data.get("kind") == "release_lease"]
    assert dec.data["note"] == "Run 1 is parked; let run 2 go." and dec.data["decision_id"] == out["decision_id"]
    assert _events(a, "role_lease_released")[0].data["cause"] == "owner"

    assert _dispatch_leases(store, b) is None
    _submit(b, "record", {"conventions": ("c.md", b"# Conventions from run 2\n")})
    assert b.log.state().state == "completed"
    # a, whose lease was released, merges before it publishes.
    assert _submit(a, "record", {"conventions": ("c.md", b"# Conventions from run 1\n")}).outcome == "retry"
    assert _events(a, "output_held")[0].data["current_run"] == b.run_id
    assert _record_text(store) == "# Conventions from run 2\n"
    engine.abandon_run(a, "Parked for good.")
    assert _events(a, "role_lease_released")[-1].data["cause"] == "owner"  # nothing more to release


@pytest.mark.not_slow("in-process runs over a bare store")
def test_abandoning_a_run_releases_its_leases(store, tmp_path):
    from baton import engine

    _attest(store)
    root = _strategy(tmp_path / "r", "serialize")
    a, b = _run(store, root, 1), _run(store, root, 2)
    _dispatch_leases(store, a)
    engine.abandon_run(a, "Not needed.")
    assert _events(a, "role_lease_released")[0].data["cause"] == "abandoned"
    assert _dispatch_leases(store, b) is None


@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_coding_step_merges_when_its_record_moved_on(store, tmp_path):
    from baton import documents, engine
    from runkit import write_result

    root = _coder(tmp_path / "r")
    arch = store.root / "docs/out/architecture.md"
    arch.parent.mkdir(parents=True, exist_ok=True)
    arch.write_text("# Architecture v1\n", encoding="utf-8")
    documents.attest(store, "docs/out/architecture.md", "Our notes.")
    a, b = _run(store, root, 1), _run(store, root, 2)
    p = _packet(a, "code")
    arch.write_text("# Architecture v2 (run 1)\n", encoding="utf-8")
    write_result(p, {})
    assert engine.submit(a, "code").outcome == "passed"

    # b's coder left the file as run 1 committed it: not b's change, so b says unchanged or updates it.
    assert _submit(b, "code").outcome == "retry"
    assert _events(b, "output_held") == []
    arch.write_text("# Architecture v2 (run 1)\n# plus run 2\n", encoding="utf-8")
    # b changed it, but b saw version 1 only: held, then merged against the committed version 2.
    assert _submit(b, "code").outcome == "retry"
    (held,) = _events(b, "output_held")
    assert held.data["current_version"] == 2 and held.data["path"] == "docs/out/architecture.md"
    p = _packet(b, "code")
    manifest, _ = _manifest(b, "code")
    assert manifest["reconcile"][0]["input"] == "architecture.latest"
    write_result(p, {})
    assert engine.submit(b, "code").outcome == "passed"
    assert len(documents.collect(store)["docs/out/architecture.md"].versions) == 3 and b.log.state().state == "completed"


# Slice 5: visibility, adoption and framing (criteria 10, 11, 12)
# ---------------------------------------------------------------------------


def _standing(store) -> dict:
    from baton import documents

    (doc,) = [d for d in documents.list_documents(store, standing=True) if d["path"] == RECORD]
    return doc["standing"]


@pytest.mark.not_slow("in-process runs over a bare store")
def test_documents_show_each_standing_records_last_writer_and_unchanged_runs(store, tmp_path):
    from baton import documents, engine

    root = _keeper(tmp_path / "r")
    one = _run(store, root, 1)
    _submit(one, "survey")
    _submit(one, "record", {"conventions": ("c.md", b"# v1\n")})
    engine.decide(one, "record", "approve", "Yes.")
    two = _run(store, root, 2)
    _submit(two, "record", {"conventions": ("c.md", b"# v2\n")})
    for n in (3, 4):
        _submit(_run(store, root, n), "record", unchanged=[{"role": "conventions", "reason": "No change."}])
    s = _standing(store)
    assert s["role"] == "conventions" and s["recipe"] == one.recipe.recipe.ref
    assert s["last_run"] == two.run_id and s["unchanged_since"] == 2 and s["held"] == [] and s["lease"] is None
    plain = [d for d in documents.list_documents(store) if d["path"] == RECORD][0]
    assert "standing" not in plain  # only documents() asks for it


@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_held_publication_is_shown_until_it_is_merged(store, tmp_path):
    from baton import handoff

    _attest(store)
    root = _keeper(tmp_path / "r")
    a, b = _run(store, root, 1), _run(store, root, 2)
    _submit(a, "record", {"conventions": ("c.md", b"# v2\n")})
    _submit(b, "record", {"conventions": ("c.md", b"# v2 from b\n")})
    assert _standing(store)["held"] == [{"run": b.run_id, "step": "record"}]
    (h,) = handoff.open_holds(b.log.events())
    assert h["role"] == "conventions" and h["current_version"] == 2 and h["current_run"] == a.run_id
    ((code, where, message),) = handoff.check_warnings(store)
    assert code == "document.handoff_held" and where == RECORD and b.run_id in message
    _submit(b, "record", {"conventions": ("c.md", b"# v2\n# and b\n")})
    assert _standing(store)["held"] == [] and handoff.open_holds(b.log.events()) == [] and handoff.check_warnings(store) == []


@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_lease_and_its_queue_are_shown_with_how_long_each_run_waited(store, tmp_path):
    from baton import handoff

    _attest(store)
    root = _strategy(tmp_path / "r", "serialize")
    a, b = _run(store, root, 1), _run(store, root, 2)
    _dispatch_leases(store, a)
    _dispatch_leases(store, b)
    (waited,) = _events(b, "waiting_on_lease")
    lease = _standing(store)["lease"]
    assert lease == {"run": a.run_id, "since": _events(a, "role_lease_acquired")[0].ts,
                     "queued": [{"run": b.run_id, "waiting_since": waited.ts}]}
    ((code, where, message),) = handoff.check_warnings(store)
    assert code == "document.lease_waiting" and f"baton release-lease {a.run_id} conventions" in message
    handoff.release_by_owner(a, "conventions", "Let b go.")
    assert _standing(store)["lease"] is None and handoff.check_warnings(store) == []


def _feeder(root: Path) -> Path:
    """A business process that hands on a product brief, one per run (a feeder's role, not standing)."""
    out = {"role": "brief", "description": "What to build next", "from": "steps.write.artifacts.brief"}
    return make_recipe(root, [{"id": "write", "output_schema": "schemas/out.json",
                               "artifacts": [{"name": "brief", "publish": {"to": "{{ paths.docs }}/brief-{{ run.slug }}.md"}}]}],
                       schemas={"out.json": OBJ}, continuity="feeder", project_outputs=[out], id="business")


def _consumer(root: Path) -> Path:
    brief = {"role": "brief", "description": "What to build next", "required": False}
    return _recipe(root, project_inputs=[ROLE, brief], id="software")


@pytest.mark.not_slow("in-process runs over a bare store")
def test_framing_hints_which_recipe_produces_an_input_and_binds_nothing(store, tmp_path, monkeypatch):
    from types import SimpleNamespace

    from baton import frame, handoff
    from baton.recipe import load_recipe

    feeder, consumer = load_recipe(_feeder(tmp_path / "f")), load_recipe(_consumer(tmp_path / "c"))
    listing = [frame._summary(x, True, with_scope=True, with_outputs=True) for x in (feeder, consumer)]
    monkeypatch.setattr(frame, "recipe_listing", lambda *a, **k: listing)
    project = SimpleNamespace(store=store, workstream_state=lambda: SimpleNamespace(in_force={}))  # no workstreams

    # No brief yet: the hint names the recipe only. The consumer's own standing record is never hinted.
    (hint,) = handoff.producer_hints(project, consumer)
    assert hint == {"role": "brief", "from": [{"recipe": feeder.recipe.ref}]}

    from baton import engine

    run = engine.start(store, feeder, {}, project=PROJECT, run_id="r_20261206_0900")
    _submit(run, "write", {"brief": ("b.md", b"# Brief\n")})
    (pub,) = _events(run, "artifact_published")
    assert pub.data["role"] == "brief" and pub.data["standing"] is False
    (hint,) = handoff.producer_hints(project, consumer)
    assert hint["from"][0]["latest"] == {"path": pub.data["path"], "version": 1, "run": run.run_id}
    assert handoff.hint_text([hint]) == f"brief could come from business (latest: {pub.data['path']})"
    assert handoff.producer_hints(project, consumer, {"brief"}) == []  # a proposal that binds it needs no hint
    assert handoff.records(store) == {}  # a feeder's one-off brief is not a standing record


def _adoption_project(store, tmp_path):
    from types import SimpleNamespace

    return SimpleNamespace(store=store, root=store.root, config=SimpleNamespace(paths={}, project={}))


@pytest.mark.not_slow("in-process, no adoption run")
def test_adoption_lists_each_missing_record_as_a_gap(store, tmp_path):
    from baton import adopt
    from baton.recipe import load_recipe

    loaded = load_recipe(_keeper(tmp_path / "r"))
    project = _adoption_project(store, tmp_path)
    (gap,) = adopt.missing_records(project, loaded, {"paths": {"docs": "docs/out"}})
    assert gap == {"kind": "missing_record", "role": "conventions", "description": OUT["description"], "path": RECORD,
                   "note": "to be established by the first run", "attest": False, "file_exists": False}
    (store.root / "docs/out").mkdir(parents=True)
    (store.root / RECORD).write_text("# Our conventions\n", encoding="utf-8")
    (gap,) = adopt.missing_records(project, loaded, {"paths": {"docs": "docs/out"}})
    assert gap["file_exists"] and "set attest: true" in gap["note"]
    _attest(store)
    assert adopt.missing_records(project, loaded, {"paths": {"docs": "docs/out"}}) == []
    assert adopt.missing_records(project, load_recipe(_feeder(tmp_path / "f")), {"paths": {"docs": "docs/out"}}) == []


@pytest.mark.not_slow("in-process, no adoption run")
def test_the_baseline_checks_what_the_owner_chose_to_attest(store, tmp_path):
    from types import SimpleNamespace

    from baton import adopt

    project = _adoption_project(store, tmp_path)
    gap = {"kind": "missing_record", "role": "conventions", "path": RECORD, "attest": False}
    adoption = SimpleNamespace(run_id="a_1")

    def problems(**change):
        return adopt.check_baseline(project, adoption, {"adoption": "a_1", "gaps": ["a note", {**gap, **change}]}, {},
                                    {"gaps": [gap]})

    assert problems() == []
    assert any("there is no file at" in p for p in problems(attest=True))
    assert any("true or false" in p for p in problems(attest="yes"))
    assert any("at its proposed path" in p for p in problems(attest=True, path="docs/other.md"))
    (store.root / "docs/out").mkdir(parents=True)
    (store.root / RECORD).write_text("# Our conventions\n", encoding="utf-8")
    assert problems(attest=True) == []


@pytest.mark.not_slow("in-process runs over a bare store")
def test_a_record_attested_by_the_baseline_is_carried_forward_not_established(store, tmp_path):
    import contextlib
    from types import SimpleNamespace

    from baton import documents
    from baton.engine import Api

    root = _keeper(tmp_path / "r")
    run = _run(store, root, 1)
    assert run.record().roles_to_establish() == ["conventions"] and run.record().unbound_roles() == {"conventions"}
    (store.root / "docs/out").mkdir(parents=True)
    (store.root / RECORD).write_text("# Our conventions\n", encoding="utf-8")
    fake = SimpleNamespace(project=SimpleNamespace(store=store), recorder="director", _run_lock=lambda rid: contextlib.nullcontext())
    doc = {"gaps": [{"kind": "missing_record", "role": "conventions", "path": RECORD, "attest": True}]}
    assert Api._baseline_records(fake, doc, {"w": run}, "Those are our conventions.", "d7") == [RECORD]

    attested = [e for e in store.project_log().events() if e.type == "document_attested"]
    assert attested[-1].data["decision_id"] == "d7" and not any(
        e.type == "human_decision" for e in store.project_log().events())  # the baseline's decision covers it
    assert len(documents.collect(store)[RECORD].versions) == 1
    ev = run.record().binding("conventions")
    assert ev.data["bound_by"] == "baseline" and ev.data["decision_id"] == "d7"
    assert run.record().roles_to_establish() == [] and run.record().unbound_roles() == set()
    assert _standing(store)["role"] == "conventions" and _standing(store)["last_run"] is None  # attested, not written by a run
