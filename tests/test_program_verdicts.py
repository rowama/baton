"""2026-12-program-verdicts: a program can give a binding verdict on work it checks (§5.9, §9.1; Decisions 0229, 0232, 0234).

Slice 1: the ``program_verdict`` gate is declared on a program step and checked at load against the step's inputs and
report schema; the plan, the published recipe schema and the explorer show what it covers and what it blocks.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest
import yaml
from jsonschema import Draft202012Validator

from baton.data import path as data_path
from baton.models import ProgramVerdictGate
from baton.recipe import RecipeError, build_plan, load_recipe, render_plan

from conftest import ROOT

VERDICT_DEMO = ROOT / "tests" / "fixtures" / "recipes" / "verdict-demo"
INSPECTION = Path("schemas") / "inspection.json"


def _node(data: dict, sid: str) -> dict:
    return next(s for s in data["steps"] if s["id"] == sid)


def _gate(**changes: Any):
    """An edit of the inspect step's verdict gate: a value of ``None`` removes the key."""

    def apply(data: dict, _: Path) -> None:
        g = _node(data, "inspect")["gates"][0]
        for k, v in changes.items():
            if v is None:
                g.pop(k, None)
            else:
                g[k] = v

    return apply


def _schema(edit):
    def apply(_: dict, d: Path) -> None:
        p = d / INSPECTION
        s = json.loads(p.read_text(encoding="utf-8"))
        edit(s)
        p.write_text(json.dumps(s), encoding="utf-8")

    return apply


def _codes(make_recipe, *edits) -> set[str]:
    def apply(data: dict, d: Path) -> None:
        for e in edits:
            e(data, d)

    with pytest.raises(RecipeError) as exc:
        load_recipe(make_recipe(apply, source=VERDICT_DEMO))
    return exc.value.codes()


# -- a declared verdict loads ------------------------------------------------------


def test_a_verdict_gate_loads_on_a_program_step():
    loaded = load_recipe(VERDICT_DEMO)
    gate = next(s for s in loaded.recipe.steps if s.id == "inspect").gates[0]
    assert isinstance(gate, ProgramVerdictGate)
    assert gate.selectors() == {"passed": "passed", "defects": "mismatches", "unresolved": "questions"}
    assert gate.subject == "candidate" and gate.resolve_with == "owner" and gate.waivable is False and not gate.advisory
    assert loaded.warnings == []


def test_a_simple_yes_no_verdict_needs_only_passed(make_recipe):
    loaded = load_recipe(make_recipe(_gate(defects=None, unresolved=None, resolve_with=None), source=VERDICT_DEMO))
    gate = next(s for s in loaded.recipe.steps if s.id == "inspect").gates[0]
    assert gate.selectors() == {"passed": "passed"}


def test_reviewer_resolution_loads_with_requires_and_rubric(make_recipe):
    def rubric(_: dict, d: Path) -> None:
        (d / "prompts" / "settle.md").write_text("Settle each open item.", encoding="utf-8")

    loaded = load_recipe(make_recipe(lambda data, d: (rubric(data, d), _gate(
        resolve_with="reviewer", reviewer_requires={"capabilities": ["structured_output"], "tier": "standard"},
        rubric="prompts/settle.md")(data, d)), source=VERDICT_DEMO))
    gate = next(s for s in loaded.recipe.steps if s.id == "inspect").gates[0]
    assert gate.resolve_with == "reviewer" and gate.rubric == "prompts/settle.md"


def test_the_fields_may_be_required_in_every_alternative(make_recipe):
    def alternatives(s: dict) -> None:
        props = s.pop("properties")
        s.pop("required")
        s["oneOf"] = [{"properties": props, "required": ["passed", "mismatches", "questions"]},
                      {"properties": {**props, "note": {"type": "string"}}, "required": ["passed", "mismatches", "questions", "note"]}]

    load_recipe(make_recipe(_schema(alternatives), source=VERDICT_DEMO))


# -- what the loader refuses -----------------------------------------------------


def _worker_step(data: dict, _: Path) -> None:
    n = _node(data, "inspect")
    n.pop("program")
    n["requires"] = {"capabilities": ["structured_output"], "tier": "standard"}
    n["prompt"] = "prompts/write.md"


@pytest.mark.parametrize("edits, code", [
    ([_worker_step], "gate.verdict_needs_program"),
    ([_gate(advisory=True)], "gate.verdict_advisory"),
    ([_gate(subject="package")], "gate.verdict_unknown_subject"),
    ([lambda d, _: _node(d, "inspect")["inputs"][0].update(required=False)], "gate.verdict_optional_subject"),
    ([lambda d, _: _node(d, "inspect")["inputs"].append({"name": "rules", "from": "static.rules.md"}),
      lambda _, p: (p / "static").mkdir() or (p / "static" / "rules.md").write_text("x", encoding="utf-8"),
      _gate(subject="rules")], "gate.verdict_subject_kind"),
    ([_gate(defects="passed")], "gate.verdict_repeated_selector"),
    ([_gate(passed="report.passed")], "gate.verdict_bad_selector"),
    ([_gate(resolve_with=None)], "gate.verdict_needs_resolver"),
    ([_gate(unresolved=None)], "gate.verdict_resolver_without_unresolved"),
    ([_gate(resolve_with="reviewer")], "gate.verdict_reviewer_incomplete"),
    ([_gate(rubric="prompts/write.md")], "gate.verdict_reviewer_settings"),
    ([lambda d, _: _node(d, "inspect").pop("output_schema")], "gate.verdict_needs_schema"),
    ([_schema(lambda s: s["required"].remove("questions"))], "gate.verdict_schema"),
    ([_schema(lambda s: s["properties"]["passed"].update(type="string"))], "gate.verdict_schema"),
    ([_schema(lambda s: s["properties"].update(mismatches={"type": "array", "items": {"type": "string"}}))], "gate.verdict_schema"),
    ([_schema(lambda s: s["$defs"]["item"]["required"].remove("description"))], "gate.verdict_schema"),
    ([_schema(lambda s: s["properties"]["passed"].pop("type"))], "gate.verdict_schema"),
], ids=["worker-step", "advisory", "unknown-subject", "optional-subject", "subject-not-work", "repeated", "nested", "no-resolver",
        "resolver-without-items", "reviewer-incomplete", "reviewer-settings-for-owner", "no-schema", "optional-field", "verdict-not-boolean",
        "items-not-objects", "item-without-description", "type-unknown"])
def test_a_bad_verdict_declaration_is_refused(make_recipe, edits, code):
    assert code in _codes(make_recipe, *edits)


def test_a_field_missing_from_one_alternative_is_refused(make_recipe):
    def alternatives(s: dict) -> None:
        props = s.pop("properties")
        s.pop("required")
        s["oneOf"] = [{"properties": props, "required": ["passed", "mismatches", "questions"]},
                      {"properties": props, "required": ["passed", "mismatches"]}]

    assert "gate.verdict_schema" in _codes(make_recipe, _schema(alternatives))


def test_a_verdict_cannot_read_the_live_workspace(make_recipe):
    def read(data: dict, d: Path) -> None:
        _node(data, "inspect")["workspace"] = "read"
        p = d / "programs" / "inspect_package" / "program.yaml"
        spec = yaml.safe_load(p.read_text(encoding="utf-8"))
        spec["reach"]["workspace"] = "read"
        p.write_text(yaml.safe_dump(spec), encoding="utf-8")

    assert _codes(make_recipe, read) == {"gate.verdict_reads_workspace"}


def test_ordinary_program_output_named_passed_has_no_special_meaning(make_recipe):
    """A program's own ``passed`` field means nothing to Baton unless a gate declares it (criterion 1)."""
    loaded = load_recipe(make_recipe(lambda d, _: _node(d, "inspect").update(gates=[{"type": "schema"}]), source=VERDICT_DEMO))
    assert [g.type for g in next(s for s in loaded.recipe.steps if s.id == "inspect").gates] == ["schema"]


# -- inspection ------------------------------------------------------------------


def test_the_plan_shows_the_subject_and_blocking_effect():
    plan = build_plan(load_recipe(VERDICT_DEMO))
    gate = {s.path: s for s in plan.levels[0].steps}["inspect"].gates[0]
    assert gate.type == "program_verdict" and gate.blocking and gate.included
    assert "input candidate" in gate.note and "settled by the owner" in gate.note and "no exceptions" in gate.note
    assert "program_verdict: blocks dependents" in render_plan(plan)


def test_the_published_schema_accepts_the_gate_and_its_keys():
    schema = json.loads((data_path("formats") / "baton-recipe-1.schema.json").read_text(encoding="utf-8"))
    raw = yaml.safe_load((VERDICT_DEMO / "recipe.yaml").read_text(encoding="utf-8"))
    validator = Draft202012Validator(schema)
    assert not [e.message for e in validator.iter_errors(raw)]
    _node(raw, "inspect")["gates"][0]["verdict"] = "passed"
    assert list(validator.iter_errors(raw))


def test_the_explorer_shows_what_the_verdict_covers_and_blocks():
    from baton.explore import open_package

    pkg = open_package(VERDICT_DEMO)
    step = next(s for s in _steps(pkg) if s.get("id") == "inspect")
    row = next(c for c in step["checks"] if c["type"] == "program_verdict")
    assert row["subject"] == {"input": "candidate", "from": "steps.write.artifacts.package"}
    assert "stops the work that depends on this step" in row["blocks"]
    assert row["exception"].startswith("No exceptions") and row["open_items"].startswith("You settle")
    assert "advisory" not in row


def _steps(pkg: dict) -> list[dict]:
    out: list[dict] = []

    def walk(x: Any) -> None:
        if isinstance(x, dict):
            if "checks" in x and "id" in x:
                out.append(x)
            for v in x.values():
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(pkg)
    return out
