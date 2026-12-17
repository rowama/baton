"""2026-12-program-verdicts: a program can give a binding verdict on work it checks (§5.9, §9.1; Decisions 0229, 0232, 0234).

Slice 1: the ``program_verdict`` gate is declared on a program step and checked at load against the step's inputs and
report schema; the plan, the published recipe schema and the explorer show what it covers and what it blocks.

Slice 2: the rules that keep execution, report validity and verdict apart. The same cases through real dispatch and
intake are in ``test_program_verdict_runs.py``.

Slice 5: a resolver's conclusions are checked as a whole, and a reviewer resolver gets a runtime-made ``~settle`` step.

Slice 3: what depends on an inspector needs its clearance. The loader refuses a consumer that could run when the
verdict does not apply, and a skipped inspector clears nothing. The hold itself is exercised end to end.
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


# -- slice 2: three answers ------------------------------------------------------

from baton import verdicts  # noqa: E402
from baton.program_runner import EXECUTION_FILE, EXECUTION_FORMAT  # noqa: E402

GATE = ProgramVerdictGate(type="program_verdict", subject="candidate", passed="passed", defects="mismatches", unresolved="questions",
                          resolve_with="owner")
MISMATCH = {"id": "round-limit", "description": "Expected 3 rounds, found 6"}
QUESTION = {"id": "wording", "description": "Does the explanation match the approved wording?"}
RAN = {"format": EXECUTION_FORMAT, "packet_sha256": "p" * 64, "child": {"exit_code": 0, "left_running": []}, "report": {"state": "read"}}
EXITED = {"exit_code": 0, "duration_s": 1.0, "timed_out": False}


def _assess(output, *, evidence=RAN, execution="succeeded", status="completed", problems=()):
    return verdicts.assess(GATE, 0, execution=execution, evidence=evidence, status=status, output=output, intake_problems=list(problems))


@pytest.mark.parametrize("output, answers", [
    ({"passed": False, "mismatches": [MISMATCH], "questions": []}, ("valid", "failed", "blocked")),
    ({"passed": False, "mismatches": [MISMATCH], "questions": [QUESTION]}, ("valid", "failed", "blocked")),
    ({"passed": True, "mismatches": [], "questions": [QUESTION]}, ("valid", "passed", "pending")),
    ({"passed": True, "mismatches": [], "questions": []}, ("valid", "passed", "complete")),
], ids=["mismatch", "mismatch-and-question", "question", "clean"])
def test_a_valid_report_gives_its_verdict_and_clearance(output, answers):
    rec = _assess(output)
    assert (rec["report"], rec["verdict"], rec["clearance"]) == answers
    assert rec["defects"] == output["mismatches"] and rec["unresolved"] == output["questions"]


@pytest.mark.parametrize("output, says", [
    ({"passed": True, "mismatches": [MISMATCH], "questions": []}, "passed is true but mismatches lists 1 defect"),
    ({"passed": False, "mismatches": [], "questions": []}, "passed is false but mismatches lists no defect"),
    ({"passed": False, "mismatches": [MISMATCH, MISMATCH], "questions": []}, "lists 'round-limit' more than once"),
    ({"passed": False, "mismatches": [MISMATCH], "questions": [{**QUESTION, "id": "round-limit"}]}, "both a defect and an open item"),
    ({"passed": False, "mismatches": [{"id": " ", "description": "x"}], "questions": []}, "has no id"),
    ({"passed": "no", "mismatches": [MISMATCH], "questions": []}, "passed must be true or false"),
], ids=["passed-with-defects", "failed-without-defects", "duplicate-id", "shared-id", "blank-id", "not-boolean"])
def test_a_contradictory_report_is_invalid_even_when_its_schema_accepts_it(output, says):
    rec = _assess(output)
    assert (rec["report"], rec["verdict"], rec["clearance"]) == ("invalid", "unknown", "none")
    assert any(says in p for p in rec["problems"])


def test_a_simple_yes_no_verdict_needs_no_defect_list():
    simple = ProgramVerdictGate(type="program_verdict", subject="candidate", passed="ok")
    rec = verdicts.assess(simple, 0, execution="succeeded", evidence=RAN, status="completed", output={"ok": False}, intake_problems=[])
    assert (rec["verdict"], rec["clearance"]) == ("failed", "blocked")


def test_schema_problems_make_the_report_invalid():
    rec = _assess({"passed": True}, problems=["output (root): 'mismatches' is a required property"])
    assert rec["report"] == "invalid" and rec["problems"] == ["output (root): 'mismatches' is a required property"]


@pytest.mark.parametrize("execution", ["failed", "timed_out", "unknown"])
def test_without_a_clean_run_the_report_is_untrusted(execution):
    rec = _assess({"passed": True, "mismatches": [], "questions": []}, execution=execution)
    assert (rec["report"], rec["verdict"], rec["clearance"]) == ("untrusted", "unknown", "none")


@pytest.mark.parametrize("state, report", [("missing", "missing"), ("invalid", "invalid")])
def test_a_report_the_runner_could_not_read(state, report):
    rec = _assess(None, evidence={**RAN, "report": {"state": state, "error": "why"}}, status="failed")
    assert (rec["report"], rec["verdict"], rec["problems"]) == (report, "unknown", ["why"])


@pytest.mark.parametrize("evidence, worker_exit, execution", [
    (RAN, EXITED, "succeeded"),
    ({**RAN, "child": {"exit_code": 2, "left_running": []}}, EXITED, "failed"),
    ({**RAN, "child": {"exit_code": 0, "left_running": ["sleep (pid 7)"]}}, EXITED, "failed"),
    (RAN, {**EXITED, "timed_out": True, "exit_code": None}, "timed_out"),
    (RAN, None, "unknown"),
    (None, EXITED, "unknown"),
    (RAN, {**EXITED, "exit_code": 3}, "unknown"),
], ids=["clean", "program-failed", "left-running", "timed-out", "not-through-the-supervisor", "no-runner-record", "runner-failed"])
def test_execution_comes_from_the_runtime_records(evidence, worker_exit, execution):
    assert verdicts.execution_of(evidence, worker_exit) == execution


def test_the_runner_record_must_be_for_this_packet(tmp_path):
    (tmp_path / EXECUTION_FILE).write_text(json.dumps(RAN), encoding="utf-8")
    assert verdicts.read_execution(tmp_path, "p" * 64) == RAN
    assert verdicts.read_execution(tmp_path, "q" * 64) is None
    (tmp_path / EXECUTION_FILE).write_text("{", encoding="utf-8")
    assert verdicts.read_execution(tmp_path, "p" * 64) is None


def test_the_subject_version_is_the_pinned_packet_entry():
    manifest = {"inputs": [{"name": "candidate", "from": "steps.write.artifacts.package", "kind": "file", "path": "inputs/candidate.json",
                            "sha256": "a" * 64}, {"name": "specification", "from": "steps.design.output", "sha256": "b" * 64}]}
    assert verdicts.subject_version(manifest, "candidate") == [{"from": "steps.write.artifacts.package", "kind": "file", "sha256": "a" * 64}]


def test_the_owner_reads_one_plain_sentence():
    failed = _assess({"passed": False, "mismatches": [{"id": "r", "description": "found six rounds where the approved design allows three"}],
                      "questions": []})
    assert verdicts.describe(failed) == "The check ran and found: found six rounds where the approved design allows three. The work needs correction."
    missing = _assess(None, evidence={**RAN, "report": {"state": "missing"}}, status="failed")
    assert verdicts.describe(missing) == "The check ran but produced no report. The work is waiting for a usable check."


# -- slice 3: clearance for what depends on the inspector ---------------------------


def _levels(data: dict, d: Path) -> None:
    """Rate the work small or large, the design step being the triage step."""
    data["complexity"] = {"levels": ["small", "large"], "triage_step": "design"}
    p = d / "schemas" / "design.json"
    schema = json.loads(p.read_text(encoding="utf-8"))
    schema["required"].append("level")
    schema["properties"]["level"] = {"enum": ["small", "large"]}
    p.write_text(json.dumps(schema), encoding="utf-8")


def _set(sid: str, **values: Any):
    def apply(data: dict, _: Path) -> None:
        _node(data, sid).update(values)

    return apply


@pytest.mark.parametrize("edits", [
    [_levels, _set("inspect", applies_to=["large"]), _set("release", applies_to=["large"])],
    [_levels, _gate(applies_to=["large"]), _set("release", applies_to=["large"])],
], ids=["inspector-conditional", "gate-conditional"])
def test_a_consumer_with_the_inspectors_conditions_loads(make_recipe, edits):
    load_recipe(make_recipe(lambda d, p: [f(d, p) for f in edits], source=VERDICT_DEMO))


@pytest.mark.parametrize("edits, code", [
    ([_levels, _set("inspect", applies_to=["large"])], "gate.verdict_clearance_conditions"),
    ([_levels, _gate(applies_to=["large"])], "gate.verdict_clearance_conditions"),
    ([_levels, _set("inspect", applies_to=["large"]), _set("release", applies_to=["small", "large"])], "gate.verdict_clearance_conditions"),
    ([_levels, _set("inspect", applies_to=["large"]), _gate(applies_to=["large"]), _set("release", applies_to=["large"])],
     "gate.verdict_conditions"),
    ([_set("inspect", wait={"until": "1d", "on_expire": "skip"})], "gate.verdict_skippable"),
], ids=["inspector-conditional", "gate-conditional", "consumer-wider", "both-conditional", "skippable-wait"])
def test_a_consumer_that_could_run_without_the_verdict_is_refused(make_recipe, edits, code):
    assert code in _codes(make_recipe, *edits)


@pytest.mark.not_slow("folds two events")
def test_a_skipped_inspector_clears_nothing():
    from baton.groups import View, gives_clearance
    from baton.state import RunState

    loaded = load_recipe(VERDICT_DEMO)
    nodes = {n.id: n for n in loaded.recipe.steps}
    rs = RunState(run_id="r")
    rs.apply({"type": "run_started", "step_path": None, "attempt": None, "data": {}})
    for sid in ("inspect", "design"):
        rs.apply({"type": "step_skipped", "step_path": sid, "attempt": None, "data": {}})
    view = View(loaded, [], rs, None)
    assert gives_clearance(nodes["inspect"]) and not gives_clearance(nodes["design"])
    assert not view.deps_met(nodes["release"], None)  # depends on the skipped inspector
    assert view.deps_met(nodes["notes"], None)  # a skipped ordinary step still satisfies what depends on it


# -- slice 5: settling open items ------------------------------------------------

OPEN = [{"id": "wording", "description": "Wording?"}, {"id": "tone", "description": "Tone?"}]


def _r(ident, outcome="satisfied", evidence="Matches the approved text"):
    return {"id": ident, "outcome": outcome, "evidence": evidence}


@pytest.mark.parametrize("given, says", [
    ([], "give a conclusion for each open item"),
    (None, "give a conclusion for each open item"),
    ([_r("wording")], "no conclusion for tone"),
    ([_r("wording"), _r("wording"), _r("tone")], "'wording' is answered more than once"),
    ([_r("wording"), _r("tone"), _r("colour")], "'colour' is not one of the open items"),
    ([_r("wording", "maybe"), _r("tone")], "wording: outcome must be satisfied or defect"),
    ([_r("wording", evidence=" "), _r("tone")], "wording: give the evidence"),
], ids=["empty", "none", "missing", "duplicate", "unrequested", "bad-outcome", "no-evidence"])
def test_an_incomplete_or_mismatched_set_settles_nothing(given, says):
    out, problems = verdicts.check_resolutions(OPEN, given)
    assert out == [] and any(says in p for p in problems)


def test_a_complete_set_keeps_every_conclusion():
    out, problems = verdicts.check_resolutions(OPEN, [_r("tone", "defect", "Too casual"), _r("wording")])
    assert problems == [] and [(r["id"], r["outcome"]) for r in out] == [("tone", "defect"), ("wording", "satisfied")]


def test_a_reviewer_resolver_gets_a_settle_step(make_recipe):
    from baton import groups, reviews
    from baton.versions import runtime_schema

    def edits(data: dict, d: Path) -> None:
        (d / "prompts" / "settle.md").write_text("Settle each open item.", encoding="utf-8")
        _gate(resolve_with="reviewer", reviewer_requires={"capabilities": ["structured_output"], "tier": "standard"},
              rubric="prompts/settle.md")(data, d)

    loaded = load_recipe(make_recipe(edits, source=VERDICT_DEMO))
    loc = groups.locate(loaded, "inspect~settle")
    assert loc is not None and reviews.is_settle(loc.node) and loc.node.output_schema == "baton:resolutions"
    assert loc.node.prompt == "prompts/settle.md" and loc.node.requires.capabilities == ["structured_output"]
    assert reviews.review_target(loc.node)[1] == 0
    assert groups.locate(loaded, "inspect~review") is None  # no review gate
    schema = runtime_schema("baton:resolutions")
    assert schema["required"] == ["verdict", "resolutions"] and schema["properties"]["resolutions"]["minItems"] == 1


# -- slice 6: exceptions ------------------------------------------------------------


@pytest.mark.parametrize("waivable", [False, True])
def test_only_a_waivable_verdict_gate_admits_an_exception(make_recipe, waivable):
    from baton import groups, reviews
    from baton.packet import EngineError

    loaded = load_recipe(make_recipe(_gate(waivable=waivable), source=VERDICT_DEMO))
    step = groups.locate(loaded, "inspect").node
    if waivable:
        assert reviews.resolve_gate(step, "program_verdict") == 0
    else:
        with pytest.raises(EngineError) as e:
            reviews.resolve_gate(step, "0")
        assert e.value.code == "waive.not_waivable"
