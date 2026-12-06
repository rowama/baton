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
    for loaded in catalog().values():  # no shipped recipe declares the contract yet
        assert loaded.recipe.continuity is None and loaded.recipe.project_outputs == []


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

    return engine.begin_attempt(ctx, step, "owner", WRITER)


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
