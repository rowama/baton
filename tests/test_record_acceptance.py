"""Record acceptance (change 2026-12-record-acceptance; Decisions 0230, 0233, 0238): a record handed on only once the
checked version is accepted."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

import pytest
import yaml

from baton.recipe import RecipeError, build_plan, load_recipe, render_plan

_SCHEMA = "https://json-schema.org/draft/2020-12/schema"
_LEVELS = ["minor", "major"]
_SCHEMAS = {
    "obj.json": {"type": "object"},
    "triage.json": {"type": "object", "required": ["level"], "properties": {"level": {"enum": _LEVELS}}},
    "package.json": {"type": "object", "required": ["programs"], "properties": {"programs": {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "string"}}}}}},
}
FINDINGS = {"type": "findings", "block_on": ["critical", "high"]}
WS = {"workspace": "write", "requires": {"capabilities": ["structured_output", "repo_workspace"]}}
ACCEPT = {"at": "accept", "checks": [{"step": "inspect", "gate": 0}], "owner_gate": "human", "together": "draft"}


def builder_steps() -> list[dict]:
    """triage -> generate -> examples [major] -> build_programs (foreach implement) -> inspect -> accept; notes aside."""
    return [
        {"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
        {"id": "generate", "depends_on": ["triage"], "output_schema": "schemas/package.json", **WS},
        {"id": "examples", "depends_on": ["generate"], "applies_to": ["major"], **WS},
        {"id": "build_programs", "depends_on": ["examples"], "foreach": "steps.generate.output.programs", "steps": [
            {"id": "implement", "inputs": [{"name": "program", "from": "item", "required": True}], **WS}]},
        {"id": "inspect", "depends_on": ["build_programs"], "output_schema": "baton:findings",
         "inputs": [{"name": "package", "from": "candidate.package", "required": True},
                    {"name": "ledger", "from": "candidate.ledger", "required": True}],
         "gates": [FINDINGS, {**FINDINGS, "advisory": True}]},
        {"id": "accept", "depends_on": ["inspect"], "gates": [{"type": "human", "prompt": "Use this process?"}]},
        {"id": "notes", "depends_on": ["triage"], "artifacts": [{"name": "log", "publish": {"to": "notes/{{ run.id }}.md"}}]},
    ]


def builder_records() -> tuple[list[dict], list[dict]]:
    inputs = [{"role": "package", "description": "The recipe folder", "bundle": True, "required": False},
              {"role": "ledger", "description": "The requirements ledger", "required": False}]
    outputs = [
        {"role": "package", "description": "The recipe folder", "from": "steps.generate.workspace", "path": "{{ paths.draft }}",
         "bundle": True, "amend_by": ["examples", "implement"], "accept": copy.deepcopy(ACCEPT)},
        {"role": "ledger", "description": "The requirements ledger", "from": "steps.generate.workspace",
         "path": "{{ paths.draft }}.ledger.json", "standing": True, "accept": copy.deepcopy(ACCEPT)},
    ]
    return inputs, outputs


def write_builder(root: Path, change: Callable[[dict], None] | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "prompts").mkdir(exist_ok=True)
    (root / "schemas").mkdir(exist_ok=True)
    for name, schema in _SCHEMAS.items():
        (root / "schemas" / name).write_text(json.dumps({"$schema": _SCHEMA, **schema}), encoding="utf-8")
    inputs, outputs = builder_records()
    doc: dict[str, Any] = {"id": "builder", "version": 1, "format": "baton-recipe/1", "capabilities_vocab": "baton-capabilities/1",
                           "complexity": {"levels": _LEVELS, "triage_step": "triage"}, "steps": builder_steps(),
                           "project_inputs": inputs, "project_outputs": outputs}
    if change is not None:
        change(doc)

    def fill(nodes: list[dict]) -> None:
        for s in nodes:
            if "steps" in s:
                fill(s["steps"])
                continue
            s.setdefault("requires", {"capabilities": ["structured_output"]})
            s.setdefault("prompt", f"prompts/{s['id']}.md")
            s.setdefault("output_schema", "schemas/obj.json")
            (root / s["prompt"]).write_text(f"Do the {s['id']} step.\n", encoding="utf-8")

    fill(doc["steps"])
    (root / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return root


def _step(doc: dict, sid: str) -> dict:
    def walk(nodes: list[dict]) -> dict | None:
        for n in nodes:
            if n["id"] == sid:
                return n
            if "steps" in n and (hit := walk(n["steps"])) is not None:
                return hit
        return None

    found = walk(doc["steps"])
    assert found is not None, sid
    return found


def _out(i: int, **kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        for k, v in kv.items():
            if v is None:
                doc["project_outputs"][i].pop(k, None)
            else:
                doc["project_outputs"][i][k] = v
    return change


def _acc(i: int, **kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        for k, v in kv.items():
            if v is None:
                doc["project_outputs"][i]["accept"].pop(k, None)
            else:
                doc["project_outputs"][i]["accept"][k] = v
    return change


def _both(**kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        _acc(0, **kv)(doc)
        _acc(1, **kv)(doc)
    return change


def _set_step(sid: str, **kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        s = _step(doc, sid)
        for k, v in kv.items():
            if v is None:
                s.pop(k, None)
            else:
                s[k] = v
    return change


def _all(*changes: Callable[[dict], None]) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        for c in changes:
            c(doc)
    return change


def _no_candidate_inputs(sid: str = "inspect", keep: list[dict] | None = None) -> Callable[[dict], None]:
    return _set_step(sid, inputs=keep or [])


# ---------------------------------------------------------------------------
# Slice 1: declare and validate the acceptance point (criteria 1 and 7)
# ---------------------------------------------------------------------------


@pytest.mark.not_slow("loads a recipe in process")
def test_the_builder_declaration_loads_and_plan_shows_where_each_record_is_accepted(tmp_path):
    loaded = load_recipe(write_builder(tmp_path / "r"))
    r = loaded.recipe
    assert [o.role for o in r.deferred_outputs()] == ["package", "ledger"]
    plan = build_plan(loaded)
    pkg, ledger = plan.acceptance
    assert pkg == {"role": "package", "producer": "generate", "amend_by": ["examples", "implement"],
                   "checks": [{"step": "inspect", "gate": 0, "gate_type": "findings"}], "at": "accept", "owner_gate": 0,
                   "together": "draft", "members": ["package", "ledger"], "bundle": True, "text": pkg["text"]}
    assert ledger["members"] == ["package", "ledger"] and ledger["amend_by"] == []
    text = render_plan(plan)
    assert "Handed on once accepted:" in text
    assert ("  package: written by generate, then examples, implement; checked by inspect gate 0 (findings); handed on at accept "
            "with the owner's approval (gate 0), together with ledger") in text


@pytest.mark.not_slow("loads a recipe in process")
def test_an_automatic_handoff_ends_at_its_inspector(tmp_path):
    """No owner gate: the record is accepted once its checks clear, on the inspecting step itself."""
    change = _both(at="inspect", owner_gate=None)
    plan = build_plan(load_recipe(write_builder(tmp_path / "r", change)))
    assert plan.acceptance[0]["at"] == "inspect" and plan.acceptance[0]["owner_gate"] is None
    assert plan.acceptance[0]["text"].endswith("handed on at inspect once its checks pass, together with ledger")


@pytest.mark.not_slow("loads a recipe in process")
def test_a_recipe_without_accept_is_unchanged(tmp_path):
    def immediate(doc: dict) -> None:
        for o in doc["project_outputs"]:
            o.pop("accept"), o.pop("amend_by", None)
        for s in ("inspect",):
            _step(doc, s)["inputs"] = []
    loaded = load_recipe(write_builder(tmp_path / "r", immediate))
    assert loaded.recipe.deferred_outputs() == [] and build_plan(loaded).acceptance == []
    assert "Handed on once accepted:" not in render_plan(build_plan(loaded))


def _drop_owner(doc: dict) -> None:
    _step(doc, "accept")["gates"] = [{"type": "human", "prompt": "Use?", "advisory": True}]


@pytest.mark.parametrize("change, code", [
    # references
    (_both(at="nowhere"), "acceptance.unknown_step"),
    (_both(at="build_programs"), "acceptance.at_not_top_step"),
    (_both(at="implement"), "acceptance.at_not_top_step"),
    (_both(at="generate"), "acceptance.order"),  # not after the producer
    (_both(checks=[{"step": "nowhere", "gate": 0}]), "acceptance.unknown_step"),
    (_both(checks=[{"step": "inspect", "gate": 7}]), "acceptance.unknown_gate"),
    (_both(checks=[{"step": "inspect", "gate": "findings"}]), "acceptance.ambiguous_gate"),  # two findings gates
    (_both(checks=[{"step": "inspect", "gate": 1}]), "acceptance.check_advisory"),
    (_both(owner_gate=3), "acceptance.unknown_gate"),
    (_drop_owner, "acceptance.owner_gate_not_human"),
    (_all(_set_step("accept", gates=[{"type": "schema"}]), _both(owner_gate=0)), "acceptance.owner_gate_not_human"),
    (_both(checks=[], owner_gate=None), "acceptance.nothing_checks"),
    # order: producer, amending writers, final checks, authorization
    (_out(0, amend_by=["examples", "examples"]), "acceptance.amend_duplicate"),
    (_out(0, amend_by=["generate"]), "acceptance.amend_duplicate"),
    (_out(0, amend_by=["ghost"]), "acceptance.unknown_step"),
    (_out(0, amend_by=["notes"]), "acceptance.amend_not_writer"),
    (_all(_set_step("notes", **WS), _out(0, amend_by=["notes"])), "acceptance.order"),  # not after generate
    (_all(_set_step("inspect", depends_on=["examples"]), _set_step("build_programs", depends_on=["examples"])), "acceptance.order"),
    (_all(_set_step("inspect", depends_on=["build_programs"]), _set_step("accept", depends_on=["build_programs"])), "acceptance.order"),
    (_out(0, accept=None), "acceptance.amend_without_accept"),
    (_out(1, amend_by=["examples"]), None),  # a workspace record may name writers
    # the final check reads the saved draft
    (_no_candidate_inputs(), "acceptance.check_not_on_candidate"),
    (_no_candidate_inputs(keep=[{"name": "package", "from": "project.package", "required": True},
                                {"name": "ledger", "from": "candidate.ledger", "required": True}]), "acceptance.check_not_on_candidate"),
    (_no_candidate_inputs(keep=[{"name": "package", "from": "candidate.package", "required": False},
                                {"name": "ledger", "from": "candidate.ledger", "required": True}]), "acceptance.check_not_on_candidate"),
    (_set_step("build_programs", steps=[{"id": "implement", "inputs": [{"name": "program", "from": "item", "required": True},
                                                                       {"name": "pkg", "from": "candidate.package", "required": True}], **WS}]),
     "acceptance.candidate_too_early"),
    (_set_step("notes", inputs=[{"name": "p", "from": "candidate.ledger", "required": True}]), "acceptance.candidate_too_early"),
    (_set_step("notes", inputs=[{"name": "p", "from": "candidate.notes", "required": True}]), "ref.unknown_candidate"),
    # coverage across ratings, owner's answers, missing records and waits
    (_set_step("inspect", applies_to=["major"]), "acceptance.coverage"),  # generate writes at minor too
    (_set_step("accept", applies_to=["major"]), "acceptance.coverage"),
    (_set_step("inspect", gates=[{**FINDINGS, "applies_to": ["major"]}, {**FINDINGS, "advisory": True}]), "acceptance.coverage"),
    (_set_step("inspect", when_unbound=["ledger"]), "acceptance.coverage"),
    # sets accepted together
    (_acc(1, at="inspect", owner_gate=None), "acceptance.together_mismatch"),
    # paths
    (_out(1, path="notes/x.md"), None),
    (_out(1, path="{{ paths.draft }}/ledger.json"), None),  # inside the bundle, but both are deferred
])
@pytest.mark.not_slow("loads a recipe in process")
def test_a_declaration_that_cannot_be_enforced_is_refused_at_load(tmp_path, change, code):
    root = write_builder(tmp_path / "r", change)
    if code is None:
        load_recipe(root)
        return
    with pytest.raises(RecipeError) as e:
        load_recipe(root)
    assert code in e.value.codes(), [str(i) for i in e.value.issues]


@pytest.mark.not_slow("loads a recipe in process")
def test_an_artifact_record_names_no_other_writer_and_a_draft_path_is_its_own(tmp_path):
    def artifact(doc: dict) -> None:
        _step(doc, "generate")["artifacts"] = [{"name": "ledger", "publish": {"to": "notes/ledger.json"}}]
        doc["project_outputs"][1] = {"role": "ledger", "description": "The requirements ledger", "from": "steps.generate.artifacts.ledger",
                                     "standing": True, "amend_by": ["examples"], "accept": copy.deepcopy(ACCEPT)}
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "a", artifact))
    assert "acceptance.amend_not_workspace" in e.value.codes()

    def shared(doc: dict) -> None:
        artifact(doc)
        doc["project_outputs"][1].pop("amend_by")
        _step(doc, "notes")["artifacts"] = [{"name": "log", "publish": {"to": "notes/ledger.json"}}]
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "b", shared))
    assert "acceptance.path_shared" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_a_writer_for_one_record_selection_needs_its_checks_there_too(tmp_path):
    def optional(doc: dict) -> None:
        doc["project_inputs"].append({"role": "manual", "description": "A user manual", "required": False, "optional": True})
        doc["steps"].insert(2, {"id": "manual_pages", "depends_on": ["generate"], "for": ["manual"], **WS})
        _step(doc, "examples")["depends_on"] = ["manual_pages"]
        doc["project_outputs"][0]["amend_by"] = ["manual_pages", "examples", "implement"]
    load_recipe(write_builder(tmp_path / "ok", optional))

    def unchecked(doc: dict) -> None:
        optional(doc)
        _step(doc, "inspect")["for"] = ["manual"]  # skipped whenever the manual is not kept, though generate still writes
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "bad", unchecked))
    assert "acceptance.coverage" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_records_accepted_together_are_kept_together(tmp_path):
    def partial(doc: dict) -> None:
        for e in (*doc["project_inputs"], *doc["project_outputs"]):
            if e["role"] == "ledger":
                e["optional"] = True
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "r", partial))
    assert "acceptance.together_partial" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_a_check_that_can_be_skipped_by_an_owners_answer_or_an_expiring_wait_is_refused(tmp_path):
    def only_if(doc: dict) -> None:
        doc["steps"].insert(1, {"id": "ask", "depends_on": ["triage"], "requires": {"capabilities": ["human_judgment"]},
                                "output_schema": "schemas/obj.json"})
        _step(doc, "generate")["depends_on"] = ["ask"]
        _step(doc, "inspect")["only_if"] = "steps.ask.output.inspect"
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "r", only_if))
    assert "acceptance.coverage" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_the_format_refuses_unknown_fields(tmp_path):
    for change in (_acc(0, by="accept"), _out(0, amend_by="examples"), _acc(0, checks=[{"step": "inspect"}])):
        with pytest.raises(RecipeError):
            load_recipe(write_builder(tmp_path / "r", change))


# -- an older runtime refuses a project that may hold deferred handoff -----------------------------------------------


@pytest.mark.not_slow("reads and writes a lockfile in process")
def test_a_new_runtime_writes_a_lockfile_an_older_one_refuses_at_open(tmp_path, monkeypatch):
    from baton import versions
    from baton.packet import EngineError
    from baton.project import read_lock

    lock = versions.new_lock()
    assert lock["format"] == "baton-lock/2"
    path = tmp_path / "baton.lock"
    path.write_text(versions.dump_lock(lock), encoding="utf-8")
    old = versions.Family("lock", "baton-lock", 1, "lockfile")
    monkeypatch.setitem(versions.FAMILIES, "lock", old)
    with pytest.raises(EngineError) as e:
        read_lock(path)
    assert e.value.code == "format.too_new"


@pytest.mark.not_slow("reads a lockfile in process")
def test_a_version_1_lockfile_is_still_read(tmp_path):
    from baton import versions
    from baton.project import read_lock

    lock = {**versions.new_lock(), "format": "baton-lock/1"}
    path = tmp_path / "baton.lock"
    path.write_text(versions.dump_lock(lock), encoding="utf-8")
    assert read_lock(path)["format"] == "baton-lock/2"
