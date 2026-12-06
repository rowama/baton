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
