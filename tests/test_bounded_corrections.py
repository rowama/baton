"""Change 2026-12-bounded-corrections: bounded corrections and exact extensions (§5.4, §8.5, §13.8, §14.2).

Slice 1: an owner's grant at a group's round limit allows exactly the rounds it states (Decision 0228). A
recorded grant made under the original rule keeps its full renewal on replay, also when the call that recorded
it ended before the next round started.
"""

from __future__ import annotations

import json
from typing import Any

import pytest

from baton import engine, interactions
from baton.packet import EngineError, view_of

from test_groups import CLEAN, HIGH, ids, ready, run_step, slice_recipe, start_run, store  # noqa: F401 (fixture)


def one_slice(store, tmp_path, max_iterations: int = 3):
    ctx = start_run(store, slice_recipe(tmp_path / "r", max_iterations=max_iterations))
    run_step(ctx, "plan", {"slices": [{"title": "Login"}]})
    return ctx, ids(ctx)[0]


def fail_round(ctx, inst: str, n: int) -> engine.Outcome:
    run_step(ctx, f"slices/{inst}/i{n}/implement", {})
    return run_step(ctx, f"slices/{inst}/i{n}/review", HIGH)[1]


def fail_rounds(ctx, inst: str, first: int, last: int) -> engine.Outcome:
    out = None
    for n in range(first, last + 1):
        out = fail_round(ctx, inst, n)
    assert out is not None
    return out


def limit_entry(ctx) -> dict[str, Any]:
    (p,) = [p for p in engine.pending_decisions(ctx) if p["kind"] == "iteration_limit"]
    return p


def started(ctx, inst: str) -> list[dict[str, Any]]:
    return [e.data for e in ctx.log.events() if e.type == "iteration_started" and e.step_path == f"slices/{inst}"]


# -- one more round means one ----------------------------------------------------------


def test_one_more_round_allows_round_four_alone(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    out = fail_rounds(ctx, a, 1, 3)
    assert out.outcome == "iteration_limit" and out.reasons[0] == f"slices/{a} used all 3 rounds allowed"
    p = limit_entry(ctx)
    assert p["rounds"] == {"used": 3, "ceiling": 3, "remaining": 0, "limit": 3, "granted": 0, "extend_max": 3}
    assert [o["decision"] for o in p["options"]] == ["retry", "extend", "abandon"]
    retry = p["options"][0]
    assert retry["label"] == "Give it one more round"
    assert "allows round 4" in retry["effect"] and "ask again before round 5" in retry["effect"]

    out = engine.decide(ctx, f"slices/{a}", "retry", "Try the sliding expiry.")
    assert out.outcome == "next_iteration" and ready(ctx) == [f"slices/{a}/i4/implement"]
    dec = [e for e in ctx.log.events() if e.type == "human_decision"][-1].data
    assert {k: dec[k] for k in ("decision", "grant", "used", "ceiling_before", "ceiling_after", "note")} == {
        "decision": "retry", "grant": 1, "used": 3, "ceiling_before": 3, "ceiling_after": 4, "note": "Try the sliding expiry."}
    assert started(ctx, a)[-1]["ceiling"] == 4 and started(ctx, a)[-1]["after_decision"] is True

    # Round 4 fails: round 5 waits for a new decision.
    out = fail_round(ctx, a, 4)
    assert out.outcome == "iteration_limit" and ready(ctx) == []
    assert not any(p.startswith(f"slices/{a}/i5/") for p in ctx.log.state().steps)
    p = limit_entry(ctx)
    assert p["rounds"] == {"used": 4, "ceiling": 4, "remaining": 0, "limit": 3, "granted": 1, "extend_max": 3}
    assert "allows round 5" in p["options"][0]["effect"]
    info = view_of(ctx)
    from baton import groups

    desc = groups.describe(info, ctx.recipe.recipe.steps[1], "slices")
    assert desc["instances"][0]["rounds"] == {"used": 4, "ceiling": 4, "remaining": 0, "limit": 3, "granted": 1}
    assert groups.summary_line(desc, ctx.recipe.recipe.steps[1]).endswith("Login: round 4 of 4 (3 allowed, 1 more granted)")


def test_an_explicit_extension_of_three_allows_rounds_four_to_six(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    fail_rounds(ctx, a, 1, 3)
    out = engine.decide(ctx, f"slices/{a}", "extend", "Three more, then we talk.", rounds=3)
    assert out.outcome == "next_iteration"
    dec = [e for e in ctx.log.events() if e.type == "human_decision"][-1].data
    assert (dec["grant"], dec["ceiling_before"], dec["ceiling_after"]) == (3, 3, 6)
    assert fail_rounds(ctx, a, 4, 5).outcome == "next_iteration"
    assert fail_round(ctx, a, 6).outcome == "iteration_limit"
    assert limit_entry(ctx)["rounds"]["ceiling"] == 6 and ready(ctx) == []


def test_a_grant_states_its_quantity_within_bounds(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    fail_rounds(ctx, a, 1, 3)
    for decision, rounds in (("extend", None), ("extend", 1), ("extend", 4), ("retry", 2), ("abandon", 1)):
        with pytest.raises(EngineError) as e:
            engine.decide(ctx, f"slices/{a}", decision, "no", rounds=rounds)
        assert e.value.code == "decide.bad_rounds"
    with pytest.raises(EngineError) as e:
        engine.decide(ctx, "plan", "retry", "no", rounds=1)
    assert e.value.code == "decide.bad_rounds"
    assert not [e for e in ctx.log.events() if e.type == "human_decision"]  # nothing recorded


def test_a_group_of_one_round_offers_one_at_a_time(store, tmp_path):
    ctx, a = one_slice(store, tmp_path, max_iterations=1)
    fail_round(ctx, a, 1)
    assert [o["decision"] for o in limit_entry(ctx)["options"]] == ["retry", "abandon"]
    with pytest.raises(EngineError) as e:
        engine.decide(ctx, f"slices/{a}", "extend", "two", rounds=2)
    assert e.value.code == "decide.bad_rounds"


def test_stopping_leaves_the_instance_abandoned_and_grants_nothing(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    fail_rounds(ctx, a, 1, 3)
    out = engine.decide(ctx, f"slices/{a}", "abandon", "Leave it.")
    assert out.outcome == "abandoned" and ready(ctx) == []
    dec = [e for e in ctx.log.events() if e.type == "human_decision"][-1].data
    assert "grant" not in dec and "ceiling_after" not in dec
    assert view_of(ctx).instance_state(ctx.recipe.recipe.steps[1], "slices", a) == "abandoned"


# -- the request states the effect: a changed offer is a new request --------------------------


def test_the_offer_is_a_request_whose_id_includes_its_exact_effect(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    fail_rounds(ctx, a, 1, 3)
    p = limit_entry(ctx)
    req = interactions.build(None, ctx, p)
    assert [c["decision"] for c in req["choices"]] == ["retry", "extend", "abandon"]
    ext = req["choices"][1]["answer"]["schema"]["properties"]["rounds"]
    assert (ext["type"], ext["minimum"], ext["maximum"]) == ("integer", 2, 3)
    # The offer before exact extensions had the same button but a different effect: it is another request.
    old = {**p, "options": [{**o, "effect": "Another set of tries is allowed, with what you said as guidance."} if o["decision"] == "retry" else o
                            for o in p["options"]]}
    assert interactions.request_id(ctx, old) != req["id"]
    engine.decide(ctx, f"slices/{a}", "retry", "One more.")
    fail_round(ctx, a, 4)
    assert interactions.request_id(ctx, limit_entry(ctx)) != req["id"]  # round 5's offer is a new request


# -- replay: the historical @22 grant keeps its effect ---------------------------------------------


def legacy_grant(ctx, inst: str, *, start: bool) -> None:
    """What an engine before exact extensions recorded for "Give it another round" after round 3 (run
    r_20261215_e9b8, events 171 and 172): a decision with no quantity, then round 4 with ``budget_base`` 3."""
    ipath = f"slices/{inst}"
    ctx.log.append("human_decision", actor="human", step_path=ipath,
                   data={"ref": ipath, "kind": "iteration_limit", "iteration": 3, "decision": "retry", "note": "Give it another round"})
    if start:
        ctx.log.append("iteration_started", step_path=ipath,
                       data={"iteration": 4, "from": "implement", "budget_base": 3, "after_decision": True, "note": "Give it another round"})
    engine.refresh(ctx)


def test_a_grant_recorded_before_exact_extensions_replays_rounds_four_to_six(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    fail_rounds(ctx, a, 1, 3)  # event 168: the third round is stopped
    legacy_grant(ctx, a, start=True)  # events 171, 172
    assert ready(ctx) == [f"slices/{a}/i4/implement"]
    assert fail_round(ctx, a, 4).outcome == "next_iteration"  # event 201: round 5 under the same decision
    assert fail_round(ctx, a, 5).outcome == "next_iteration"  # event 231: round 6
    assert started(ctx, a)[-1]["ceiling"] == 6
    assert fail_round(ctx, a, 6).outcome == "iteration_limit"
    p = limit_entry(ctx)
    assert p["rounds"] == {"used": 6, "ceiling": 6, "remaining": 0, "limit": 3, "granted": 3, "extend_max": 3}
    # A new decision on the same run is exact.
    engine.decide(ctx, f"slices/{a}", "retry", "Last one.")
    assert fail_round(ctx, a, 7).outcome == "iteration_limit"
    from baton import docs

    text = docs.summary(ctx)
    assert "owner decided **retry**: a full new allowance, under the rule before exact extensions" in text
    assert "owner decided **retry**: 1 more round after 6 (limit 6 → 7)" in text


def test_an_interrupted_legacy_grant_completes_under_the_old_rule(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    fail_rounds(ctx, a, 1, 3)
    legacy_grant(ctx, a, start=False)  # the log ends between the decision and round 4
    assert engine.pending_decisions(ctx) == [] or all(p["kind"] != "iteration_limit" for p in engine.pending_decisions(ctx))
    last = started(ctx, a)[-1]
    assert (last["iteration"], last["budget_base"], last["ceiling"], last["legacy_grant"]) == (4, 3, 6, True)
    assert last["note"] == "Give it another round" and ready(ctx) == [f"slices/{a}/i4/implement"]
    assert fail_rounds(ctx, a, 4, 5).outcome == "next_iteration"
    assert fail_round(ctx, a, 6).outcome == "iteration_limit"


def test_an_interrupted_exact_grant_completes_with_its_recorded_ceiling(store, tmp_path):
    ctx, a = one_slice(store, tmp_path)
    fail_rounds(ctx, a, 1, 3)
    ipath = f"slices/{a}"
    ctx.log.append("human_decision", actor="human", step_path=ipath,
                   data={"ref": ipath, "kind": "iteration_limit", "iteration": 3, "decision": "retry", "note": "One more.",
                         "grant": 1, "used": 3, "ceiling_before": 3, "ceiling_after": 4})
    engine.refresh(ctx)
    engine.refresh(ctx)  # finishing it twice starts round 4 once
    assert [d["iteration"] for d in started(ctx, a)] == [1, 2, 3, 4] and started(ctx, a)[-1]["ceiling"] == 4
    assert fail_round(ctx, a, 4).outcome == "iteration_limit"


def test_a_new_runtime_writes_the_event_format_an_old_one_refuses(store, tmp_path):
    from baton import versions

    ctx, a = one_slice(store, tmp_path)
    raw = [json.loads(line) for line in (ctx.log.path).read_text(encoding="utf-8").splitlines()]
    assert {r["format"] for r in raw} == {"baton-events/2"}
    assert versions.classify("events", "baton-events/1") == "readable"


# -- through the CLI: the answer carries the quantity; a stale offer is refused ----------------------


@pytest.mark.slow
def test_the_owner_answers_an_extension_and_a_stale_offer_is_refused(tmp_path):
    from projectkit import Cli, git, make_git_project, make_home, packet_dir
    from projectkit import write_result as cli_result

    project = make_git_project(tmp_path / "proj")
    cli = Cli(project, make_home(tmp_path / "home"))
    cli.run("init", str(project))
    cli.run("vendor", str(slice_recipe(tmp_path / "loop", max_iterations=3)))
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Adopt Baton")
    run = cli.run("start", "loop", "--inputs", json.dumps({"title": "Auth"}))["run_id"]

    def step(path: str, output: Any, expect: int = 0) -> dict:
        d = cli.run("dispatch", run, path, "--worker", "owner")
        cli_result(packet_dir(project, run, path, d["attempt"]), output)
        return cli.run("submit", run, path, expect=expect)

    step("plan", {"slices": [{"title": "Login"}]})
    (a,) = [i["id"] for i in cli.run("status", run)["groups"]["slices"]["instances"]]
    for n in (1, 2, 3):
        step(f"slices/{a}/i{n}/implement", {})
        out = step(f"slices/{a}/i{n}/review", HIGH, expect=4 if n == 3 else 0)
    (pd,) = out["pending_decisions"]
    first = pd["request_id"]
    assert pd["rounds"]["used"] == 3 and pd["rounds"]["ceiling"] == 3
    assert cli.run("answer", first, "--choice", "extend", "--note", "Two more.", expect=1)["error"] == "answer.invalid"  # no quantity
    (tmp_path / "ext.json").write_text(json.dumps({"choice": "extend", "values": {"rounds": 2}}), encoding="utf-8")
    out = cli.run("answer", first, "--file", str(tmp_path / "ext.json"), "--note", "Two more, then stop.")
    assert out["outcome"] == "next_iteration" and out["request_id"] == first
    for n in (4, 5):
        step(f"slices/{a}/i{n}/implement", {})
        out = step(f"slices/{a}/i{n}/review", HIGH, expect=4 if n == 5 else 0)
    (pd,) = out["pending_decisions"]
    assert pd["request_id"] != first and pd["rounds"]["ceiling"] == 5
    stale = cli.run("answer", first, "--choice", "retry", "--note", "Again.", expect=1)
    assert stale["error"] == "interaction.stale"
    st = cli.run("status", run, expect=4)
    assert st["groups"]["slices"]["instances"][0]["rounds"] == {"used": 5, "ceiling": 5, "remaining": 0, "limit": 3, "granted": 2}
    out = cli.run("decide", run, f"slices/{a}", "retry", "--note", "One more only.")
    assert out["outcome"] == "next_iteration"
    step(f"slices/{a}/i6/implement", {})
    step(f"slices/{a}/i6/review", CLEAN)
    summary = (project / ".baton" / "runs" / run / "docs" / "SUMMARY.md").read_text(encoding="utf-8")
    assert "owner decided **extend**: 2 more rounds after 3 (limit 3 → 5)" in summary
    assert "owner decided **retry**: 1 more round after 5 (limit 5 → 6)" in summary


# =====================================================================================================
# Slice 2: declare and inspect correction rules (§5.4; Decision 0227)
# =====================================================================================================

import copy  # noqa: E402
from pathlib import Path  # noqa: E402

import yaml  # noqa: E402

from baton import corrections, explore  # noqa: E402
from baton.recipe import RecipeError, build_plan, load_recipe, render_plan  # noqa: E402

_SCHEMA = "https://json-schema.org/draft/2020-12/schema"
_LEVELS = ["minor", "major"]
_SCHEMAS = {
    "obj.json": {"type": "object"},
    "triage.json": {"type": "object", "required": ["level"], "properties": {"level": {"enum": _LEVELS}}},
    "package.json": {"type": "object", "required": ["programs"], "properties": {"programs": {"type": "array", "items": {
        "type": "object", "required": ["title"], "properties": {"id": {"type": "string"}, "title": {"type": "string"}}}}}},
}
FINDINGS = {"type": "findings", "block_on": ["critical", "high"]}


def package_steps() -> list[dict]:
    """triage -> design (loop) -> approve_design -> prepare [major] -> write_package -> programs (foreach) ->
    check_rules -> review_package [major]; approve_examples after programs; notes beside it all."""
    return [
        {"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
        {"id": "design", "depends_on": ["triage"], "repeat_until": "group.steps.audit.gates.passed", "max_iterations": 3, "steps": [
            {"id": "draft"},
            {"id": "audit", "depends_on": ["draft"], "output_schema": "baton:findings", "gates": [FINDINGS]}]},
        {"id": "approve_design", "depends_on": ["design"], "gates": [{"type": "human", "prompt": "Is the design right?"}]},
        {"id": "prepare", "depends_on": ["approve_design"], "applies_to": ["major"]},
        {"id": "write_package", "depends_on": ["prepare"], "output_schema": "schemas/package.json"},
        {"id": "programs", "depends_on": ["write_package"], "foreach": "steps.write_package.output.programs", "steps": [
            {"id": "build", "inputs": [{"name": "program", "from": "item", "required": True}]}]},
        {"id": "check_rules", "depends_on": ["programs"], "output_schema": "baton:findings", "gates": [FINDINGS, {**FINDINGS, "advisory": True}]},
        {"id": "review_package", "depends_on": ["check_rules"], "applies_to": ["major"], "output_schema": "baton:findings", "gates": [FINDINGS]},
        {"id": "approve_examples", "depends_on": ["programs"],
         "inputs": [{"name": "examples", "from": "steps.write_package.output", "required": True}],
         "gates": [{"type": "human", "prompt": "Are these examples right?"}]},
        {"id": "notes", "depends_on": ["triage"]},
    ]


def package_rules() -> list[dict]:
    return [
        {"id": "package_review", "subject": {"step": "write_package"}, "count": "review_round", "limit": 3,
         "routes": [{"when": {"step": "check_rules", "gate": 0, "outcome": "blocking"}, "to": [{"step": "write_package"}]},
                    {"when": {"step": "review_package", "gate": "findings", "outcome": "blocking"}, "to": [{"step": "write_package"}]}],
         "at_limit": ["stop", {"extend": [1, 3]}, {"waive": {"step": "check_rules", "gate": 0}}, {"fresh_guidance": 3}]},
        {"id": "design_send_back", "subject": {"step": "approve_design"}, "count": "owner_send_back", "limit": 3,
         "routes": [{"when": {"step": "approve_design", "gate": "human", "outcome": "rejected"}, "to": [{"group_entry": "design"}]}],
         "at_limit": ["stop", {"extend": [1]}]},
        {"id": "example_cases", "subject": {"group": "programs"}, "count": "rejected_case", "limit": 3,
         "rows": {"input": "examples", "subject_id": "program_id", "case_id": "id"},
         "routes": [{"when": {"step": "approve_examples", "gate": "human", "outcome": "rejected"}, "to": [{"group_entry": "programs"}]}],
         "at_limit": ["stop"]},
    ]


def write_package_recipe(root: Path, rules: list[dict] | None = None, steps: list[dict] | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "prompts").mkdir(exist_ok=True)
    (root / "schemas").mkdir(exist_ok=True)
    for name, schema in _SCHEMAS.items():
        (root / "schemas" / name).write_text(json.dumps({"$schema": _SCHEMA, **schema}), encoding="utf-8")
    steps = steps if steps is not None else package_steps()

    def fill(nodes: list[dict]) -> None:
        for s in nodes:
            if "steps" in s:
                fill(s["steps"])
                continue
            s.setdefault("requires", {"capabilities": ["structured_output"]})
            s.setdefault("prompt", f"prompts/{s['id']}.md")
            s.setdefault("output_schema", "schemas/obj.json")
            (root / s["prompt"]).write_text(f"Do the {s['id']} step.\n", encoding="utf-8")

    fill(steps)
    doc = {"id": "package", "version": 1, "format": "baton-recipe/1", "capabilities_vocab": "baton-capabilities/1",
           "complexity": {"levels": _LEVELS, "triage_step": "triage"}, "steps": steps,
           "corrections": package_rules() if rules is None else rules}
    (root / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return root


def test_a_declared_rule_loads_and_shows_what_it_counts_and_where_work_goes(tmp_path):
    loaded = load_recipe(write_package_recipe(tmp_path / "r"))
    plan = build_plan(loaded)
    rules = {c["id"]: c for c in plan.corrections}
    pr = rules["package_review"]
    assert (pr["count"], pr["subject"], pr["limit"]) == ("review_round", {"step": "write_package"}, 3)
    assert [(c["step"], c["gate"], c["gate_type"], c["outcome"], c["conditional"]) for c in pr["checks"]] == [
        ("check_rules", 0, "findings", "blocking", False), ("review_package", 0, "findings", "blocking", True)]
    assert pr["destinations"] == [{"step": "write_package", "runs_again": ["check_rules", "programs", "write_package"]},
                                  {"step": "write_package", "runs_again": ["check_rules", "programs", "review_package", "write_package"]}]
    assert pr["choices"] == [{"choice": "stop"}, {"choice": "extend", "quantities": [1, 3]},
                             {"choice": "waive", "step": "check_rules", "gate": 0}, {"choice": "fresh_guidance", "rounds": 3}]
    assert rules["design_send_back"]["destinations"] == [{"group_entry": "design", "runs_again": ["approve_design", "design"]}]
    assert rules["example_cases"]["rows"] == {"input": "examples", "subject_id": "program_id", "case_id": "id"}
    text = render_plan(plan)
    assert "Corrections:" in text
    assert ("  package_review: at most 3 rounds of review of one submitted draft of write_package; "
            "check_rules gate 0 (findings) blocking -> write_package; review_package gate 0 (findings) blocking [conditional] -> write_package; "
            "at the limit: stop, extend by 1/3, waive check_rules gate 0, fresh guidance (3 rounds)") in text


def test_the_explorer_shows_the_same_rule_in_plain_words(tmp_path):
    root = write_package_recipe(tmp_path / "r")
    d = explore.open_package(root)
    (pr,) = [c for c in d["corrections"] if c["id"] == "package_review"]
    assert pr["rule"] == corrections.describe(load_recipe(root).recipe)[0]
    assert pr["text"].startswith("At most 3 rounds of review for each draft of")
    assert len(pr["sends"]) == 2 and "goes back to" in pr["sends"][0]["text"] and "(only when that check runs)" in pr["sends"][1]["text"]
    assert pr["at_limit"].startswith("When that is used up, you choose: ")
    js = (Path(__file__).resolve().parents[1] / "ui" / "explore.js").read_text(encoding="utf-8")
    assert "When work goes back" in js and "d.corrections" in js


def _rules_with(change) -> list[dict]:
    rules = copy.deepcopy(package_rules())
    change(rules)
    return rules


def _set(path: list, value):
    def change(rules):
        cur = rules
        for k in path[:-1]:
            cur = cur[k]
        cur[path[-1]] = value
    return change


@pytest.mark.parametrize("change, code", [
    (lambda r: r.append(copy.deepcopy(r[0])), "corrections.duplicate_id"),
    (_set([0, "routes", 0, "when", "step"], "nowhere"), "corrections.unknown_step"),
    (_set([0, "routes", 0, "when", "gate"], "findings"), "corrections.ambiguous_gate"),  # check_rules has two findings gates
    (_set([0, "routes", 0, "when", "gate"], 5), "corrections.unknown_gate"),
    (_set([0, "routes", 0, "when", "outcome"], "defect"), "corrections.outcome_mismatch"),
    (_set([0, "routes", 0, "when", "gate"], 1), "corrections.source_cannot_block"),  # the advisory gate
    (_set([0, "routes", 0, "to"], [{"step": "notes"}]), "corrections.unreachable_destination"),
    (_set([0, "routes", 0, "to"], [{"step": "review_package"}]), "corrections.unreachable_destination"),
    (_set([0, "routes", 0, "to"], [{"step": "draft"}]), "corrections.bad_destination"),
    (_set([0, "routes", 0, "to"], [{"step": "write_package", "group_entry": "design"}]), "corrections.bad_destination"),
    (_set([0, "routes", 0, "to"], [{"group_entry": "programs"}]), "corrections.ambiguous_instance"),
    (_set([1, "subject"], {"group": "design"}), "corrections.subject_unidentifiable"),
    (_set([2, "rows"], None), "corrections.subject_unidentifiable"),
    (_set([2, "rows", "input"], "nothing"), "corrections.rows_unknown_input"),
    (_set([2, "routes", 0, "to"], [{"step": "write_package"}]), "corrections.unbounded"),  # rebuilds the programs
    (_set([0, "subject"], {"step": "approve_design"}), "corrections.skips_charge"),  # writer never runs again
    (_set([0, "subject"], {"step": "notes"}), "corrections.skips_charge"),  # not reviewed by the checks
    (_set([0, "routes", 0, "to"], [{"step": "prepare"}]), "corrections.route_skipped"),  # skipped at minor
    (_set([1, "at_limit"], ["stop", {"waive": {"step": "approve_design", "gate": 0}}]), "corrections.waiver_not_permitted"),
    (_set([0, "at_limit"], [{"extend": [1], "fresh_guidance": 2}]), "corrections.bad_choice"),
    (_set([1, "at_limit"], [{"fresh_guidance": 2}]), "corrections.bad_choice"),
    (_set([0, "at_limit"], [{"waive": {"step": "audit", "gate": 0}}]), "corrections.bad_choice"),  # not one of its checks
    (_set([1, "count"], "review_round"), "corrections.unit_mismatch"),
    (_set([0, "rows"], {"input": "examples", "subject_id": "a", "case_id": "b"}), "corrections.rows_not_used"),
])
def test_a_rule_that_cannot_be_enforced_is_refused_at_load(tmp_path, change, code):
    with pytest.raises(RecipeError) as e:
        load_recipe(write_package_recipe(tmp_path / "r", _rules_with(change)))
    assert code in e.value.codes(), [str(i) for i in e.value.issues]


def test_bounds_and_unknown_fields_are_refused_by_the_format(tmp_path):
    for change in (_set([0, "limit"], 0), _set([0, "at_limit"], []), _set([0, "routes"], []), _set([0, "counts"], "x"),
                   _set([0, "count"], "dispatches")):
        with pytest.raises(RecipeError):
            load_recipe(write_package_recipe(tmp_path / "r", _rules_with(change)))


def test_a_recipe_without_corrections_is_unchanged(tmp_path):
    loaded = load_recipe(write_package_recipe(tmp_path / "r", rules=[]))
    assert build_plan(loaded).corrections == [] and "Corrections:" not in render_plan(build_plan(loaded))
    assert explore.open_package(tmp_path / "r")["corrections"] == []


def test_the_explorer_shows_a_damaged_rule_with_its_problem(tmp_path):
    rules = _rules_with(_set([0, "routes", 1, "when", "step"], "nowhere"))
    d = explore.open_package(write_package_recipe(tmp_path / "r", rules))
    assert not d["runs"] and any(p["code"] == "corrections.unknown_step" for p in d["problems"])
    (pr,) = [c for c in d["corrections"] if c["id"] == "package_review"]
    assert len(pr["sends"]) == 1  # the readable route is still shown


# =====================================================================================================
# Slice 3: return a reviewed draft to its writer (§8.5, §7.1; Decisions 0227, 0235)
# =====================================================================================================

MISSED = {"origin": "missed", "shown_by": "draft 1"}  # for a check that first reports them in a later round (Decision 0244)
BLOCKING = {"findings": [{"id": "F1", "severity": "high", "title": "the rule table is wrong", **MISSED},
                         {"id": "F2", "severity": "high", "title": "an example is missing", **MISSED},
                         {"id": "F3", "severity": "critical", "title": "a program reads the wrong field", **MISSED}],
            "coverage": {"complete": True}}
NOTE = {"findings": [{"id": "N1", "severity": "low", "title": "wording", **MISSED}], "coverage": {"complete": True}}


def writer_steps() -> list[dict]:
    """triage -> write_package -> build (program construction) -> check_rules -> review_package [major]; notes apart."""
    return [
        {"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
        {"id": "write_package", "depends_on": ["triage"]},
        {"id": "build", "depends_on": ["write_package"], "inputs": [{"name": "package", "from": "steps.write_package.output", "required": True}]},
        {"id": "check_rules", "depends_on": ["build"], "output_schema": "baton:findings", "gates": [FINDINGS],
         "inputs": [{"name": "package", "from": "steps.write_package.output", "required": True}]},
        {"id": "review_package", "depends_on": ["check_rules"], "applies_to": ["major"], "output_schema": "baton:findings", "gates": [FINDINGS],
         "inputs": [{"name": "package", "from": "steps.write_package.output", "required": True}]},
        {"id": "notes", "depends_on": ["triage"]},
    ]


def writer_rule(limit: int = 3) -> list[dict]:
    return [{"id": "package_review", "subject": {"step": "write_package"}, "count": "review_round", "limit": limit,
             "routes": [{"when": {"step": "check_rules", "gate": 0, "outcome": "blocking"}, "to": [{"step": "write_package"}]},
                        {"when": {"step": "review_package", "gate": 0, "outcome": "blocking"}, "to": [{"step": "write_package"}]}],
             "at_limit": ["stop", {"extend": [1, 3]}]}]


def writer_run(store, tmp_path, level: str = "major", rules=None):
    root = write_package_recipe(tmp_path / "w", writer_rule() if rules is None else rules, steps=writer_steps())
    ctx = engine.start(store, load_recipe(root), {"title": "Package"}, run_id="r_20261216_bc03")
    run_step(ctx, "triage", {"level": level})
    if level == "major":
        engine.decide(ctx, "triage", "approve", "Yes, major.")
    run_step(ctx, "notes", {})
    return ctx


def draft(ctx, n: int, output: dict | None = None):
    """The writer's draft n, then program construction."""
    p, _ = run_step(ctx, "write_package", output if output is not None else {"draft": n})
    run_step(ctx, "build", {"built": n})
    return p


def corrections_of(ctx, etype: str) -> list[Any]:
    return [e for e in ctx.log.events() if e.type == etype]


def test_a_blocking_late_review_sends_the_draft_back_to_its_writer_with_the_evidence(store, tmp_path):
    ctx = writer_run(store, tmp_path)
    draft(ctx, 1)
    run_step(ctx, "check_rules", CLEAN)
    _, out = run_step(ctx, "review_package", BLOCKING)
    assert out.outcome == "correction" and out.ready == ["write_package"]
    (auth,) = corrections_of(ctx, "correction_authorized")
    assert (auth.data["subject"], auth.data["source"], auth.data["to"], auth.data["outcome"]) == ("write_package", "review_package", "write_package", "blocking")
    assert auth.data["counts"] == {"package_review": {"used": 1, "ceiling": 3, "unit": "review_round"}}
    assert [f["id"] for f in auth.data["findings"]] == ["F1", "F2", "F3"]
    st = ctx.log.state()
    assert st.step("write_package").state == "ready"
    assert {p: st.step(p).state for p in ("build", "check_rules", "review_package", "notes")} == {
        "build": "stale", "check_rules": "stale", "review_package": "stale", "notes": "passed"}  # unrelated work is kept
    review_kept = [e for e in ctx.log.events() if e.type == "step_passed" and e.step_path == "review_package"][-1]
    assert review_kept.data["condition"] == {"gates_passed": False, "gate": 0, "reasons": auth.data["reasons"], "correction": auth.seq}
    p = begin(ctx, "write_package")
    rev = p.manifest["prior_feedback"]["revision"]
    assert rev["reason"].startswith("sent back by review_package (blocking)")
    assert json.loads((p.dir / rev["output"]).read_text()) == {"draft": 1}  # the previous draft to amend
    (ev,) = rev["corrections"]
    assert ev["source"] == "review_package" and [f["id"] for f in ev["findings"]] == ["F1", "F2", "F3"]
    assert ev["counts"]["package_review"]["used"] == 1
    # A check of the replaced draft cannot be confirmed unchanged.
    with pytest.raises(EngineError) as e:
        engine.decide(ctx, "check_rules", "confirm", "it was fine")
    assert e.value.code in ("decide.needs_fresh_check", "decide.stale_not_runnable")


def begin(ctx, path):
    from test_groups import begin as b

    return b(ctx, path)


def blocked_round(ctx, n: int, *, by: str = "review_package") -> engine.Outcome:
    draft(ctx, n)
    if by == "check_rules":
        return run_step(ctx, "check_rules", BLOCKING)[1]
    run_step(ctx, "check_rules", CLEAN)
    return run_step(ctx, "review_package", BLOCKING)[1]


def test_two_checks_of_one_draft_share_its_round(store, tmp_path):
    ctx = writer_run(store, tmp_path)
    draft(ctx, 1)
    out = run_step(ctx, "check_rules", BLOCKING)[1]  # three findings in the first check
    assert out.outcome == "correction"
    assert len(corrections_of(ctx, "correction_authorized")) == 1
    assert blocked_round(ctx, 2).outcome == "correction"  # round 2 found by the later check
    assert [e.data["counts"]["package_review"]["used"] for e in corrections_of(ctx, "correction_authorized")] == [1, 2]


def test_a_clean_third_round_passes_and_a_blocking_third_holds_before_round_four(store, tmp_path):
    ctx = writer_run(store, tmp_path)
    assert blocked_round(ctx, 1).outcome == "correction"
    assert blocked_round(ctx, 2, by="check_rules").outcome == "correction"
    draft(ctx, 3)
    run_step(ctx, "check_rules", CLEAN)
    _, out = run_step(ctx, "review_package", NOTE)
    assert out.outcome == "passed" and out.run_completed  # a clean third draft

    from runkit import Clock
    from baton.store import Store

    ctx2 = writer_run(Store(tmp_path / "p2", clock=Clock()).__enter__(), tmp_path / "second")
    for n in (1, 2):
        assert blocked_round(ctx2, n).outcome == "correction"
    out = blocked_round(ctx2, 3)
    assert out.outcome == "correction_limit" and "3 review rounds used of 3 allowed (package_review)" in out.reasons[0]
    assert ctx2.log.state().step("write_package").state == "passed"  # the writer does not start draft 4
    (held,) = corrections_of(ctx2, "correction_held")
    assert held.data["rules"] == [{"rule": "package_review", "used": 3, "ceiling": 3, "unit": "review_round"}]
    (pd,) = engine.pending_decisions(ctx2)
    assert (pd["kind"], pd["ref"], pd["subject"], pd["to"], pd["rule"]) == ("correction_limit", "review_package", "write_package", "write_package", "package_review")
    assert [o["decision"] for o in pd["options"]] == ["retry", "extend", "stop"] and pd["quantities"] == [1, 3]
    assert "number 4" in pd["options"][0]["effect"] and "before number 5" in pd["options"][0]["effect"]
    assert pd["limits"] == [{"rule": "package_review", "used": 3, "ceiling": 3, "unit": "review_round", "remaining": 0}]
    with pytest.raises(EngineError) as e:  # an ad hoc revision cannot quietly start round 4
        engine.revise(ctx2, "write_package", "just one more")
    assert e.value.code == "revise.correction_limit"
    with pytest.raises(EngineError) as e:
        engine.decide(ctx2, "review_package", "extend", "two", rounds=2)
    assert e.value.code == "decide.bad_rounds"

    # One more: round 4 alone; if it is still blocked, round 5 waits for a new decision.
    out = engine.decide(ctx2, "review_package", "retry", "Fix the rule table, nothing else.")
    assert out.outcome == "correction" and out.ready == ["write_package"]
    grant = [e for e in ctx2.log.events() if e.type == "human_decision"][-1].data["grants"]
    assert grant == [{"rule": "package_review", "subject": "write_package", "grant": 1, "used": 3, "unit": "review_round",
                      "ceiling_before": 3, "ceiling_after": 4}]
    p = begin(ctx2, "write_package")
    assert p.manifest["prior_feedback"]["revision"]["corrections"][0]["owner_note"] == "Fix the rule table, nothing else."
    from runkit import write_result

    write_result(p, {"draft": 4})
    engine.submit(ctx2, "write_package")
    run_step(ctx2, "build", {"built": 4})
    run_step(ctx2, "check_rules", CLEAN)
    _, out = run_step(ctx2, "review_package", BLOCKING)
    assert out.outcome == "correction_limit" and ctx2.log.state().step("write_package").state == "passed"
    assert engine.pending_decisions(ctx2)[0]["limits"][0]["ceiling"] == 4
    out = engine.decide(ctx2, "review_package", "stop", "Stop; I will rethink it.")
    assert out.outcome == "abandoned" and ctx2.log.state().step("review_package").state == "abandoned"


def test_identical_bytes_after_a_return_are_a_new_round(store, tmp_path):
    ctx = writer_run(store, tmp_path, rules=writer_rule(limit=2))
    draft(ctx, 1, {"same": True})
    run_step(ctx, "check_rules", BLOCKING)
    draft(ctx, 2, {"same": True})  # the same bytes, submitted after an authorized correction
    out = run_step(ctx, "check_rules", BLOCKING)[1]
    assert out.outcome == "correction_limit"  # round 2 of 2


def test_a_skipped_review_starts_no_round(store, tmp_path):
    ctx = writer_run(store, tmp_path, level="minor", rules=writer_rule(limit=2))
    assert ctx.log.state().step("review_package").state == "skipped"
    assert blocked_round(ctx, 1, by="check_rules").outcome == "correction"
    draft(ctx, 2)
    _, out = run_step(ctx, "check_rules", CLEAN)
    assert out.outcome == "passed" and out.run_completed
    from baton import corrections as cr

    rule = ctx.recipe.recipe.corrections[0]
    assert len(cr.inspected(ctx.log.events(), rule, "write_package")) == 2


def test_a_retried_review_attempt_on_the_same_draft_spends_no_round(store, tmp_path):
    ctx = writer_run(store, tmp_path, rules=writer_rule(limit=2))
    draft(ctx, 1)
    p = begin(ctx, "check_rules")
    from runkit import write_result

    write_result(p, {"not": "findings"})  # a malformed result: rejected at intake, retried
    out = engine.submit(ctx, "check_rules")
    assert out.outcome in ("retry", "rejected")
    run_step(ctx, "check_rules", BLOCKING)
    assert corrections_of(ctx, "correction_authorized")[0].data["counts"]["package_review"]["used"] == 1


def test_late_evidence_from_work_in_flight_attaches_to_the_open_return(store, tmp_path):
    steps = writer_steps()
    steps[4]["depends_on"] = ["build"]  # review_package beside check_rules: both can be in flight at once
    root = write_package_recipe(tmp_path / "w", writer_rule(), steps=steps)
    ctx = engine.start(store, load_recipe(root), {"title": "Package"}, run_id="r_20261216_bc04")
    run_step(ctx, "triage", {"level": "major"})
    engine.decide(ctx, "triage", "approve", "Yes.")
    draft(ctx, 1)
    from runkit import write_result

    late = begin(ctx, "review_package")  # in flight while the other check blocks
    _, out = run_step(ctx, "check_rules", BLOCKING)
    assert out.outcome == "correction" and out.ready == []
    with pytest.raises(EngineError) as e:
        begin(ctx, "write_package")
    assert e.value.code in ("dispatch.correction_pending", "dispatch.not_ready", "engine.not_ready")
    assert ctx.log.state().step("write_package").state == "passed" and corrections_of(ctx, "correction_applied") == []
    write_result(late, BLOCKING)
    out = engine.submit(ctx, "review_package")
    assert out.outcome == "correction" and out.ready == ["write_package"]
    (auth,) = corrections_of(ctx, "correction_authorized")
    (evid,) = corrections_of(ctx, "correction_evidence")
    assert evid.data["correction"] == auth.seq and evid.data["source"] == "review_package"
    assert corrections_of(ctx, "correction_applied")[0].data["correction"] == auth.seq
    p = begin(ctx, "write_package")
    assert [c["source"] for c in p.manifest["prior_feedback"]["revision"]["corrections"]] == ["check_rules", "review_package"]
    assert auth.data["counts"]["package_review"]["used"] == 1  # one draft, one round


def test_a_recipe_without_rules_keeps_retrying_its_check(store, tmp_path):
    ctx = writer_run(store, tmp_path, rules=[])
    draft(ctx, 1)
    _, out = run_step(ctx, "check_rules", BLOCKING)
    assert out.outcome == "retry" and corrections_of(ctx, "correction_authorized") == []


def test_replay_and_a_rebuilt_cache_agree_with_the_live_view(tmp_path):
    from runkit import Clock
    from baton.store import Store

    with Store(tmp_path / "project", clock=Clock()) as store:
        ctx = writer_run(store, tmp_path)
        for n in (1, 2, 3):
            blocked_round(ctx, n)
        live = engine.pending_decisions(ctx)
        recipe = ctx.recipe
        cache = store.cache_path
    cache.unlink(missing_ok=True)
    with Store(tmp_path / "project", clock=Clock()) as again:  # another Director, a rebuilt cache
        ctx2 = engine.open_run(again, ctx.run_id, recipe)
        assert engine.pending_decisions(ctx2) == live
        out = engine.decide(ctx2, "review_package", "retry", "One more.")
        assert out.outcome == "correction"


@pytest.mark.slow
def test_a_failed_program_verdict_returns_the_package_to_its_writer(tmp_path):
    import shutil

    from projectkit import packet_dir
    from test_program_verdict_runs import VERDICT_DEMO, Run, _fold

    src = tmp_path / "fixture" / "verdict-demo"
    shutil.copytree(VERDICT_DEMO, src)
    data = yaml.safe_load((src / "recipe.yaml").read_text(encoding="utf-8"))
    data["corrections"] = [{"id": "inspection", "subject": {"step": "write"}, "count": "review_round", "limit": 2,
                            "routes": [{"when": {"step": "inspect", "gate": "program_verdict", "outcome": "defect"}, "to": [{"step": "write"}]}],
                            "at_limit": ["stop", {"extend": [1]}]}]
    (src / "recipe.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    r = Run(tmp_path / "run", fixture=src)
    r.up_to_inspect({"rounds": 6})
    out = r.inspect().payload
    assert out["outcome"] == "correction", out
    auth = r.last("correction_authorized")["data"]
    assert (auth["source"], auth["outcome"], auth["to"]) == ("inspect", "defect", "write")
    states = _fold(r)
    assert states["write"] == "ready" and states["inspect"] == "stale" and states.get("release", "blocked_on_deps") == "blocked_on_deps"
    assert states["notes"] == "ready"  # unrelated work goes on
    text = json.dumps({"rounds": 3})
    r.owner("write", None, attempt=2, package=text)
    manifest = json.loads((packet_dir(r.project, r.run, "write", 2) / "manifest.json").read_text(encoding="utf-8"))
    rev = manifest["prior_feedback"]["revision"]
    assert rev["inspections"][0]["defects"][0]["id"] == "round-limit"  # the report and each defect
    assert rev["corrections"][0]["source"] == "inspect" and rev["corrections"][0]["outcome"] == "defect"
    assert r.inspect().payload["outcome"] == "passed"  # a fresh inspection of the replacement
    assert _fold(r)["release"] == "ready"


# =====================================================================================================
# Slice 4: reopen a design group (§8.5, §7.1; Decisions 0227, 0235)
# =====================================================================================================


def design_steps(max_iterations: int = 3, repeat_from: str | None = None) -> list[dict]:
    """triage -> design loop (brief, draft, audit) -> approve_design -> write_package -> programs (foreach) ->
    check_rules -> review_package; summary reads the package beside the checks; notes apart."""
    design: dict[str, Any] = {"id": "design", "depends_on": ["triage"], "repeat_until": "group.steps.audit.gates.passed",
                              "max_iterations": max_iterations, "steps": [
                                  {"id": "brief"},
                                  {"id": "draft", "depends_on": ["brief"]},
                                  {"id": "audit", "depends_on": ["draft"], "output_schema": "baton:findings", "gates": [FINDINGS]}]}
    if repeat_from:
        design["repeat_from"] = repeat_from
    return [
        {"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
        design,
        {"id": "approve_design", "depends_on": ["design"], "gates": [{"type": "human", "prompt": "Is the design right?"}]},
        {"id": "write_package", "depends_on": ["approve_design"], "output_schema": "schemas/package.json"},
        {"id": "programs", "depends_on": ["write_package"], "foreach": "steps.write_package.output.programs", "steps": [
            {"id": "build", "inputs": [{"name": "program", "from": "item", "required": True}]}]},
        {"id": "check_rules", "depends_on": ["programs"], "output_schema": "baton:findings", "gates": [FINDINGS]},
        {"id": "review_package", "depends_on": ["check_rules"], "output_schema": "baton:findings", "gates": [FINDINGS]},
        {"id": "summary", "depends_on": ["write_package"]},
        {"id": "notes", "depends_on": ["triage"]},
    ]


def design_rule(limit: int = 3) -> list[dict]:
    return [{"id": "package_review", "subject": {"step": "write_package"}, "count": "review_round", "limit": limit,
             "routes": [{"when": {"step": "check_rules", "gate": 0, "outcome": "blocking"}, "to": [{"step": "write_package"}]},
                        {"when": {"step": "review_package", "gate": 0, "outcome": "blocking"}, "to": [{"group_entry": "design"}]}],
             "at_limit": ["stop", {"extend": [1, 2]}]}]


PROGRAMS = {"programs": [{"title": "A"}, {"title": "B"}]}


class DesignRun:
    def __init__(self, store, tmp_path, *, max_iterations: int = 3, repeat_from: str | None = None, rules=None, run_id="r_20261217_bc05"):
        root = write_package_recipe(tmp_path / "d", design_rule() if rules is None else rules,
                                    steps=design_steps(max_iterations, repeat_from))
        self.ctx = engine.start(store, load_recipe(root), {"title": "Package"}, run_id=run_id)
        run_step(self.ctx, "triage", {"level": "minor"})
        run_step(self.ctx, "notes", {})

    @property
    def inst(self) -> str:
        from test_groups import ids

        return f"design/{ids(self.ctx, 'design')[0]}"

    def design_round(self, n: int, audit=None, *, first: bool = False) -> engine.Outcome:
        if first or n == 1:
            run_step(self.ctx, f"{self.inst}/i1/brief", {"brief": n})
        p = f"{self.inst}/i{n}"
        if self.ctx.log.state().step(f"{p}/draft").state != "ready" and n > 1:
            p_draft = f"{self.inst}/i1/draft"
        else:
            p_draft = f"{p}/draft"
        run_step(self.ctx, p_draft, {"design": n})
        return run_step(self.ctx, f"{p}/audit", CLEAN if audit is None else audit)[1]

    def approve(self) -> None:
        p = begin(self.ctx, "approve_design")
        from runkit import write_result

        write_result(p, {"ok": True})
        engine.submit(self.ctx, "approve_design")
        engine.decide(self.ctx, "approve_design", "approve", "Yes, that design.")

    def package(self, output=None) -> None:
        from test_groups import ids

        run_step(self.ctx, "write_package", PROGRAMS if output is None else output)
        for i in ids(self.ctx, "programs"):
            path = f"programs/{i}/i1/build"
            if self.ctx.log.state().step(path).state == "ready":
                run_step(self.ctx, path, {"built": i})

    def states(self, *paths: str) -> dict[str, str]:
        return {p: self.ctx.log.state().step(p).state for p in paths}


def test_a_late_review_reopens_the_design_round_and_keeps_unchanged_programs(store, tmp_path):
    d = DesignRun(store, tmp_path)
    ctx = d.ctx
    assert d.design_round(1).outcome == "passed"
    d.approve()
    d.package()
    run_step(ctx, "summary", {})
    run_step(ctx, "check_rules", CLEAN)
    _, out = run_step(ctx, "review_package", BLOCKING)
    assert out.outcome == "correction"
    (auth,) = corrections_of(ctx, "correction_authorized")
    assert (auth.data["to"], auth.data["entry"], auth.data["subject"]) == ("design", True, "write_package")
    assert auth.data["counts"]["group:design"] == {"group": d.inst, "used": 1, "ceiling": 3, "unit": "round"}
    started = [e for e in ctx.log.events() if e.type == "iteration_started" and e.step_path == d.inst][-1]
    assert started.data == {"iteration": 2, "from": "brief", "entry": True, "after": "review_package", "correction": auth.seq, "ceiling": 3}
    from test_groups import ids

    builds = [f"programs/{i}/i1/build" for i in ids(ctx, "programs")]
    assert d.states("approve_design", "write_package", "check_rules", "review_package", "summary", "notes", *builds) == {
        "approve_design": "stale", "write_package": "stale", "check_rules": "stale", "review_package": "stale", "summary": "stale",
        "notes": "passed", **{b: "passed" for b in builds}}  # a program built from an unchanged item is not rebuilt yet
    assert ctx.log.state().step(f"{d.inst}/i2/brief").state == "ready"

    # The returning designer gets the previous design and the late evidence.
    p = begin(ctx, f"{d.inst}/i2/brief")
    pr = p.manifest["prior_feedback"]["previous_round"]
    assert pr["iteration"] == 1 and pr["corrections"][0]["source"] == "review_package"
    assert [f["id"] for f in pr["corrections"][0]["findings"]] == ["F1", "F2", "F3"]
    assert "The check `review_package` (attempt 1) sent this work back (blocking)" in (p.dir / "INSTRUCTIONS.md").read_text()
    from runkit import write_result

    write_result(p, {"brief": 2})
    engine.submit(ctx, f"{d.inst}/i2/brief")
    run_step(ctx, f"{d.inst}/i2/draft", {"design": 2})
    # An ordinary repeat inside the reopened group is the group's own round, not another return.
    assert run_step(ctx, f"{d.inst}/i2/audit", BLOCKING)[1].outcome == "next_iteration"
    for s, out in (("brief", {"brief": 3}), ("draft", {"design": 3})):
        run_step(ctx, f"{d.inst}/i3/{s}", out)
    assert run_step(ctx, f"{d.inst}/i3/audit", CLEAN)[1].outcome == "passed"
    assert len(corrections_of(ctx, "correction_authorized")) == 1 and len(corrections_of(ctx, "correction_applied")) == 1
    stale_writes = [e for e in ctx.log.events() if e.type == "step_stale" and e.step_path == "write_package"]
    assert [e.data["correction"] for e in stale_writes] == [auth.seq]  # the dependents were released once

    # An approval of the superseded design cannot be confirmed: the owner approves the new one.
    with pytest.raises(EngineError) as e:
        engine.decide(ctx, "approve_design", "confirm", "still fine")
    assert e.value.code == "decide.needs_fresh_check"
    d.approve()
    d.package()  # the same programs: kept, not rebuilt
    assert len([e for e in ctx.log.events() if e.type == "group_expanded" and e.step_path == "programs"]) == 1
    assert sum(1 for e in ctx.log.events() if e.type == "step_passed" and e.step_path in builds) == 2  # one build each, ever
    run_step(ctx, "summary", {})
    run_step(ctx, "check_rules", CLEAN)
    _, out = run_step(ctx, "review_package", CLEAN)
    assert out.outcome == "passed" and out.run_completed


def test_steps_before_repeat_from_are_revised_in_place(store, tmp_path):
    d = DesignRun(store, tmp_path, repeat_from="audit")
    ctx = d.ctx
    d.design_round(1)
    d.approve()
    d.package()
    run_step(ctx, "summary", {})
    run_step(ctx, "check_rules", CLEAN)
    run_step(ctx, "review_package", BLOCKING)
    assert d.states(f"{d.inst}/i1/brief", f"{d.inst}/i1/draft") == {f"{d.inst}/i1/brief": "ready", f"{d.inst}/i1/draft": "stale"}
    p = begin(ctx, f"{d.inst}/i1/brief")
    rev = p.manifest["prior_feedback"]["revision"]
    assert rev["corrections"][0]["source"] == "review_package" and json.loads((p.dir / rev["output"]).read_text()) == {"brief": 1}
    from runkit import write_result

    write_result(p, {"brief": 2})
    engine.submit(ctx, f"{d.inst}/i1/brief")
    run_step(ctx, f"{d.inst}/i1/draft", {"design": 2})  # the stale draft runs again once the brief passes
    assert run_step(ctx, f"{d.inst}/i2/audit", CLEAN)[1].outcome == "passed"
    assert view_of(ctx).state("design") == "passed"


def test_reopening_a_group_needs_one_of_its_rounds(store, tmp_path):
    d = DesignRun(store, tmp_path, max_iterations=1)
    ctx = d.ctx
    d.design_round(1)
    d.approve()
    d.package()
    run_step(ctx, "summary", {})
    run_step(ctx, "check_rules", CLEAN)
    _, out = run_step(ctx, "review_package", BLOCKING)
    assert out.outcome == "correction_limit" and "1 round of design used of 1 allowed" in out.reasons[0]
    (held,) = corrections_of(ctx, "correction_held")
    assert held.data["rules"] == [{"rule": "group:design", "group": d.inst, "used": 1, "ceiling": 1, "unit": "round"}]
    (pd,) = engine.pending_decisions(ctx)
    assert pd["kind"] == "correction_limit" and pd["rule"] == "group:design" and pd["quantities"] == [1]
    assert [o["decision"] for o in pd["options"]] == ["retry", "stop"]
    assert pd["options"][0]["label"] == "Give it one more round" and "round 2" in pd["options"][0]["effect"]
    out = engine.decide(ctx, "review_package", "retry", "Rethink the rule table.")
    assert out.outcome == "correction"
    started = [e for e in ctx.log.events() if e.type == "iteration_started" and e.step_path == d.inst][-1]
    assert started.data["iteration"] == 2 and started.data["ceiling"] == 2
    grant = [e for e in ctx.log.events() if e.type == "human_decision"][-1].data["grants"]
    assert grant == [{"rule": "group:design", "group": d.inst, "grant": 1, "used": 1, "unit": "round", "ceiling_before": 1, "ceiling_after": 2}]
    p = begin(ctx, f"{d.inst}/i2/brief")
    assert p.manifest["prior_feedback"]["previous_round"]["corrections"][0]["owner_note"] == "Rethink the rule table."


def test_work_in_flight_settles_before_the_design_is_reopened(store, tmp_path):
    d = DesignRun(store, tmp_path)
    ctx = d.ctx
    d.design_round(1)
    d.approve()
    d.package()
    late = begin(ctx, "summary")  # reads the package being replaced
    run_step(ctx, "check_rules", CLEAN)
    _, out = run_step(ctx, "review_package", BLOCKING)
    assert out.outcome == "correction" and out.ready == []
    assert not any(e.type == "iteration_started" and e.data.get("correction") for e in ctx.log.events())
    assert "waits" in (engine.correction_hold(ctx, f"{d.inst}/i2/brief") or engine.correction_hold(ctx, "approve_design") or "")
    from runkit import write_result

    write_result(late, {})
    engine.submit(ctx, "summary")
    assert any(e.type == "iteration_started" and e.data.get("correction") for e in ctx.log.events())
    assert ctx.log.state().step("summary").state == "stale"


# =====================================================================================================
# Slice 5: per-subject limits and decisions (§8.5, §9.3, §13.8; Decisions 0228, 0231, 0235)
# =====================================================================================================


def approval_steps() -> list[dict]:
    return [
        {"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
        {"id": "design", "depends_on": ["triage"], "repeat_until": "group.steps.audit.gates.passed", "max_iterations": 6, "steps": [
            {"id": "brief"}, {"id": "draft", "depends_on": ["brief"]},
            {"id": "audit", "depends_on": ["draft"], "output_schema": "baton:findings", "gates": [FINDINGS]}]},
        {"id": "approve_design", "depends_on": ["design"], "gates": [{"type": "human", "prompt": "Is the design right?"}]},
        {"id": "write_package", "depends_on": ["approve_design"]},
    ]


def send_back_rule(limit: int = 3) -> list[dict]:
    return [{"id": "design_send_back", "subject": {"step": "approve_design"}, "count": "owner_send_back", "limit": limit,
             "routes": [{"when": {"step": "approve_design", "gate": "human", "outcome": "rejected"}, "to": [{"group_entry": "design"}]}],
             "at_limit": ["stop", {"extend": [1]}]}]


def _design_pass(d: DesignRun, n: int) -> None:
    for s, out in (("brief", {"brief": n}), ("draft", {"design": n})):
        run_step(d.ctx, f"{d.inst}/i{n}/{s}", out)
    assert run_step(d.ctx, f"{d.inst}/i{n}/audit", CLEAN)[1].outcome == "passed"


def _ask_approval(ctx) -> None:
    from runkit import write_result

    p = begin(ctx, "approve_design")
    write_result(p, {"ok": True})
    assert engine.submit(ctx, "approve_design").outcome == "needs_human"


def test_three_promised_send_backs_are_allowed_and_a_fourth_waits(store, tmp_path):
    root = write_package_recipe(tmp_path / "a", send_back_rule(), steps=approval_steps())
    d = DesignRun.__new__(DesignRun)
    d.ctx = ctx = engine.start(store, load_recipe(root), {"title": "Package"}, run_id="r_20261217_bc06")
    run_step(ctx, "triage", {"level": "minor"})
    for n in (1, 2, 3, 4):
        _design_pass(d, n)
        _ask_approval(ctx)
        out = engine.decide(ctx, "approve_design", "reject", f"Not yet ({n}).")
        if n < 4:
            assert out.outcome == "correction", n
            assert ctx.log.state().step(f"{d.inst}/i{n + 1}/brief").state == "ready"
            with pytest.raises(EngineError) as e:
                engine.decide(ctx, "approve_design", "confirm", "fine")  # the rejected approval asks again
            assert e.value.code in ("decide.needs_fresh_check", "decide.stale_not_runnable")
    assert out.outcome == "correction_limit" and "4 send-backs used of 3 allowed" in out.reasons[0]
    (held,) = corrections_of(ctx, "correction_held")
    assert held.data["rules"] == [{"rule": "design_send_back", "used": 4, "ceiling": 3, "unit": "owner_send_back"}]
    assert [a.data["counts"]["design_send_back"]["used"] for a in corrections_of(ctx, "correction_authorized")] == [1, 2, 3]
    out = engine.decide(ctx, "approve_design", "retry", "One more try at the layout.")
    assert out.outcome == "correction" and ctx.log.state().step(f"{d.inst}/i5/brief").state == "ready"


def gate_failure_rule(limit: int = 2) -> list[dict]:
    return [{"id": "rule_failures", "subject": {"step": "write_package"}, "count": "gate_failure", "limit": limit,
             "routes": [{"when": {"step": "check_rules", "gate": 0, "outcome": "blocking"}, "to": [{"step": "write_package"}]}],
             "at_limit": ["stop", {"extend": [1]}]}]


def test_a_named_gate_failure_holds_when_the_count_reaches_its_bound(store, tmp_path):
    ctx = writer_run(store, tmp_path, rules=gate_failure_rule())
    assert blocked_round(ctx, 1, by="check_rules").outcome == "correction"
    out = blocked_round(ctx, 2, by="check_rules")
    assert out.outcome == "correction_limit" and "2 failed checks used of 2 allowed" in out.reasons[0]


def _waive_rule() -> list[dict]:
    rule = writer_rule(limit=1)
    rule[0]["at_limit"] = ["stop", {"waive": {"step": "check_rules", "gate": 0}}, {"fresh_guidance": 3}]
    rule.append(gate_failure_rule(limit=5)[0])
    return rule


def test_a_permitted_waiver_clears_the_held_check_and_grants_nothing(store, tmp_path):
    ctx = writer_run(store, tmp_path, rules=_waive_rule())
    out = blocked_round(ctx, 1, by="check_rules")
    assert out.outcome == "correction_limit"
    (pd,) = engine.pending_decisions(ctx)
    assert [o["decision"] for o in pd["options"]] == ["fresh_guidance", "waive", "stop"]
    assert {x["rule"]: x["remaining"] for x in pd["limits"]} == {"package_review": 0, "rule_failures": 4}  # the other limit stays visible
    out = engine.decide(ctx, "check_rules", "waive", "The table matches the regulator's, ship it.")
    assert out.outcome == "passed" and ctx.log.state().step("review_package").state == "ready"
    assert corrections_of(ctx, "correction_authorized") == []
    from baton import corrections as cr

    rule = ctx.recipe.recipe.corrections[0]
    assert cr.ceiling(ctx.log.events(), rule, "write_package") == 1  # a waiver adds no rounds
    _, out = run_step(ctx, "review_package", BLOCKING)  # the same draft's next check: still no allowance
    assert out.outcome == "correction_limit"


def test_fresh_guidance_replaces_the_remaining_allowance(store, tmp_path):
    rules = writer_rule(limit=3)
    rules[0]["at_limit"] = ["stop", {"fresh_guidance": 3}]
    ctx = writer_run(store, tmp_path, rules=rules)
    for n in (1, 2, 3):
        out = blocked_round(ctx, n)
    assert out.outcome == "correction_limit"
    (pd,) = engine.pending_decisions(ctx)
    opt = next(o for o in pd["options"] if o["decision"] == "fresh_guidance")
    assert "has used 3 and has 0 left" in opt["effect"] and "up to 6 in total" in opt["effect"]
    with pytest.raises(EngineError) as e:
        engine.decide(ctx, "review_package", "fresh_guidance", " ")
    assert e.value.code == "decide.note_required"
    out = engine.decide(ctx, "review_package", "fresh_guidance", "Use the regulator's table as the source.")
    assert out.outcome == "correction"
    (g,) = [e for e in ctx.log.events() if e.type == "human_decision"][-1].data["grants"]
    assert (g["grant"], g["ceiling_before"], g["ceiling_after"], g["fresh_guidance"]) == (3, 3, 6, 3)


def case_steps() -> list[dict]:
    return [
        {"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
        {"id": "write_package", "depends_on": ["triage"], "output_schema": "schemas/package.json"},
        {"id": "programs", "depends_on": ["write_package"], "foreach": "steps.write_package.output.programs", "steps": [
            {"id": "build", "inputs": [{"name": "program", "from": "item", "required": True}]}]},
        {"id": "make_examples", "depends_on": ["programs"]},
        {"id": "approve_examples", "depends_on": ["make_examples"],
         "inputs": [{"name": "examples", "from": "steps.make_examples.output.cases", "required": True}],
         "gates": [{"type": "human", "prompt": "Are these examples right?"}]},
        {"id": "notes", "depends_on": ["triage"]},
    ]


def case_rule(limit: int = 2) -> list[dict]:
    return [{"id": "example_cases", "subject": {"group": "programs"}, "count": "rejected_case", "limit": limit,
             "rows": {"input": "examples", "subject_id": "program_id", "case_id": "id"},
             "routes": [{"when": {"step": "approve_examples", "gate": "human", "outcome": "rejected"}, "to": [{"group_entry": "programs"}]}],
             "at_limit": ["stop", {"extend": [1]}]}]


class CaseRun:
    def __init__(self, store, tmp_path):
        root = write_package_recipe(tmp_path / "c", case_rule(), steps=case_steps())
        self.ctx = engine.start(store, load_recipe(root), {"title": "Package"}, run_id="r_20261217_bc07")
        run_step(self.ctx, "triage", {"level": "minor"})
        run_step(self.ctx, "write_package", PROGRAMS)
        from test_groups import ids

        self.a, self.b = ids(self.ctx, "programs")

    def build(self, *which: str, it: int = 1) -> None:
        for pid in which:
            run_step(self.ctx, f"programs/{pid}/i{it}/build", {"built": pid, "round": it})

    def show(self, cases: list[tuple[str, str]]) -> None:
        from runkit import write_result

        run_step(self.ctx, "make_examples", {"cases": [{"program_id": p, "id": c} for p, c in cases]})
        p = begin(self.ctx, "approve_examples")
        write_result(p, {"ok": True})
        assert engine.submit(self.ctx, "approve_examples").outcome == "needs_human"


def test_rejected_cases_send_each_program_back_within_its_own_limit(store, tmp_path):
    c = CaseRun(store, tmp_path)
    ctx, a, b = c.ctx, c.a, c.b
    c.build(a, b)
    c.show([(a, "a1"), (a, "a2"), (b, "b1")])
    (pd,) = [x for x in engine.pending_decisions(ctx) if x["ref"] == "approve_examples"]
    assert pd["cases"] == [{"program": a, "case": "a1"}, {"program": a, "case": "a2"}, {"program": b, "case": "b1"}]
    # The whole answer is checked before anything is recorded.
    bad = [
        ([{"program": a, "case": "a1", "outcome": "reject"}], "no answer for case"),
        ([{"program": a, "case": "a1", "outcome": "reject"}] * 2 + [{"program": a, "case": "a2", "outcome": "approve"},
                                                                      {"program": b, "case": "b1", "outcome": "approve"}], "answered twice"),
        ([{"program": a, "case": "zz", "outcome": "reject"}, {"program": a, "case": "a1", "outcome": "approve"},
          {"program": a, "case": "a2", "outcome": "approve"}, {"program": b, "case": "b1", "outcome": "approve"}], "was not shown"),
    ]
    before = len(ctx.log.events())
    for answers, says in bad:
        with pytest.raises(EngineError) as e:
            engine.decide(ctx, "approve_examples", "reject", "no", answers=answers)
        assert e.value.code == "decide.bad_cases" and says in str(e.value)
    with pytest.raises(EngineError) as e:
        engine.decide(ctx, "approve_examples", "reject", "no")
    assert e.value.code == "decide.cases_required"
    assert len(ctx.log.events()) == before

    first = [{"program": a, "case": "a1", "outcome": "reject"}, {"program": a, "case": "a2", "outcome": "approve"},
             {"program": b, "case": "b1", "outcome": "approve"}]
    out = engine.decide(ctx, "approve_examples", "reject", "a1 has the wrong total.", answers=first)
    assert out.outcome == "correction"
    assert ctx.log.state().step(f"programs/{a}/i2/build").state == "ready"
    assert ctx.log.state().step(f"programs/{b}/i2/build").state == "blocked_on_deps"  # the approved program is kept
    with pytest.raises(EngineError):  # a second reply to the same request finds it answered
        engine.decide(ctx, "approve_examples", "reject", "a1 again", answers=first)
    p = begin(ctx, f"programs/{a}/i2/build")
    ev = p.manifest["prior_feedback"]["previous_round"]["corrections"][0]
    assert ev["cases"] == [{"program": a, "case": "a1"}]
    from runkit import write_result

    write_result(p, {"built": a, "round": 2})
    engine.submit(ctx, f"programs/{a}/i2/build")

    # Round two, from another set of examples: a's count follows the program, not the case ids.
    c.show([(a, "a7"), (b, "b7")])
    second = [{"program": a, "case": "a7", "outcome": "reject"}, {"program": b, "case": "b7", "outcome": "reject"}]
    out = engine.decide(ctx, "approve_examples", "reject", "Both wrong.", answers=second)
    assert out.outcome == "correction_limit" and f"programs/{a}: 2 rejected cases used of 2 allowed" in out.reasons[0]
    assert ctx.log.state().step(f"programs/{b}/i2/build").state == "ready"  # b is within its limit and goes back now
    assert ctx.log.state().step("approve_examples").state == "escalated"  # the shared approval waits with the held program
    (pd,) = [x for x in engine.pending_decisions(ctx) if x["ref"] == "approve_examples"]
    assert pd["kind"] == "correction_limit" and pd["subject"] == f"programs/{a}"
    out = engine.decide(ctx, "approve_examples", "retry", "One more go at a.")
    assert out.outcome == "correction" and ctx.log.state().step(f"programs/{a}/i3/build").state == "ready"
    assert ctx.log.state().step("approve_examples").state == "stale"


# =====================================================================================================
# Slice 6: recover an interrupted attempt (§8.8; Decisions 0231 Q4, 0235 item 4, 0236)
# =====================================================================================================


def restart_run(store, tmp_path, *, restart: bool = True, rules=None):
    steps = writer_steps()
    if restart:
        steps[1]["restart"] = "once"
    root = write_package_recipe(tmp_path / "r", writer_rule() if rules is None else rules, steps=steps)
    ctx = engine.start(store, load_recipe(root), {"title": "Package"}, run_id="r_20261217_bc08")
    run_step(ctx, "triage", {"level": "major"})
    engine.decide(ctx, "triage", "approve", "Yes, major.")
    return ctx


def interrupt(ctx, tmp_path, *, timed_out: bool = False, code: int | None = 3, tail: bytes = b"Segmentation fault\n", changes=None):
    from baton.supervisor import ChildResult

    p = begin(ctx, "write_package")
    child = ChildResult(None if timed_out else code, 9.0, timed_out, tmp_path / "x.log", tail)
    return p, engine.finish_child(ctx, "write_package", p.attempt, child, workspace_changes=changes)


def test_an_interrupted_attempt_restarts_once_without_spending_an_attempt(store, tmp_path):
    ctx = restart_run(store, tmp_path)
    p, out = interrupt(ctx, tmp_path)
    assert out.outcome == "retry" and ctx.log.state().step("write_package").state == "ready"
    ready = [e for e in ctx.log.events() if e.type == "step_ready" and e.step_path == "write_package"][-1].data
    assert ready["not_counted"] is True and ready["restart"]["origin"] == p.attempt and ready["after"] == "interrupted"
    # A second interruption of the same work goes to the owner, whichever worker or attempt it is.
    p2, out = interrupt(ctx, tmp_path, timed_out=True)
    assert out.outcome == "escalated"
    esc = ctx.record().last("step_escalated", "write_package").data
    assert esc["reason"] == "interrupted_again" and esc["restart"]["origin"] == p.attempt
    assert "after its one automatic restart" in esc["reasons"][0]


def test_a_timeout_restarts_once_then_holds(store, tmp_path):
    ctx = restart_run(store, tmp_path)
    assert interrupt(ctx, tmp_path, timed_out=True)[1].outcome == "retry"
    assert interrupt(ctx, tmp_path, timed_out=True)[1].outcome == "escalated"  # not an ordinary counted retry


@pytest.mark.parametrize("kw, reason", [
    ({"code": 127, "tail": b""}, "platform"),  # the command is missing: a restart cannot fix it
    ({"changes": ["notes.txt"]}, "unknown"),  # the tree changed: repeating is not known to be safe
])
def test_an_interruption_a_restart_cannot_fix_keeps_its_path(store, tmp_path, kw, reason):
    ctx = restart_run(store, tmp_path)
    _, out = interrupt(ctx, tmp_path, **kw)
    assert out.outcome == "escalated" and ctx.record().last("step_escalated", "write_package").data["reason"] == reason
    assert not any((e.data or {}).get("restart") for e in ctx.log.events())


def test_a_step_that_does_not_allow_a_restart_escalates_as_before(store, tmp_path):
    ctx = restart_run(store, tmp_path, restart=False)
    _, out = interrupt(ctx, tmp_path)
    assert out.outcome == "escalated" and ctx.record().last("step_escalated", "write_package").data["reason"] == "unknown"


def test_delivered_results_keep_their_own_paths(store, tmp_path):
    from runkit import write_result

    ctx = restart_run(store, tmp_path)
    p = begin(ctx, "write_package")
    write_result(p, {"draft": 1}, status="failed")  # an explicit failure escalates with the worker's explanation
    assert engine.submit(ctx, "write_package").outcome == "escalated"
    assert ctx.record().last("step_escalated", "write_package").data["reason"] == "worker_failed"
    assert not any((e.data or {}).get("restart") for e in ctx.log.events())


def test_restart_and_correction_budgets_are_independent(store, tmp_path):
    ctx = restart_run(store, tmp_path)
    assert interrupt(ctx, tmp_path)[1].outcome == "retry"  # the first draft's one restart
    draft(ctx, 1)
    run_step(ctx, "check_rules", CLEAN)
    assert run_step(ctx, "review_package", BLOCKING)[1].outcome == "correction"
    # The returned writer's new submission is new work: it may be restarted once on its own.
    assert interrupt(ctx, tmp_path)[1].outcome == "retry"
    assert interrupt(ctx, tmp_path)[1].outcome == "escalated"
    auth = corrections_of(ctx, "correction_authorized")[0]
    assert auth.data["counts"]["package_review"]["used"] == 1  # interruptions spend no review round


# =====================================================================================================
# Slice 7: every entry point and owner view (criteria 6-8)
# =====================================================================================================


def _types(ctx, *names: str) -> list[str]:
    return [e.type for e in ctx.log.events() if e.type in names]


def test_a_return_interrupted_after_its_authorization_is_finished_by_the_next_call(store, tmp_path, monkeypatch):
    ctx = writer_run(store, tmp_path)
    draft(ctx, 1)
    run_step(ctx, "check_rules", CLEAN)
    real = engine.refresh
    monkeypatch.setattr(engine, "refresh", lambda c, *a, **k: (_ for _ in ()).throw(RuntimeError("the call ended")))
    with pytest.raises(RuntimeError):
        run_step(ctx, "review_package", BLOCKING)
    monkeypatch.setattr(engine, "refresh", real)
    assert _types(ctx, "correction_authorized", "correction_applied") == ["correction_authorized"]
    with pytest.raises(EngineError) as e:  # the writer cannot start on the old draft meanwhile
        begin(ctx, "write_package")
    assert e.value.code in ("dispatch.correction_pending", "dispatch.not_ready", "engine.not_ready")
    engine.refresh(ctx)  # any later call (another Director's included) finishes it
    assert _types(ctx, "correction_authorized", "correction_applied") == ["correction_authorized", "correction_applied"]
    assert ctx.log.state().step("write_package").state == "ready"


def test_a_return_interrupted_part_way_writes_each_effect_once(store, tmp_path, monkeypatch):
    ctx = writer_run(store, tmp_path)
    draft(ctx, 1)
    run_step(ctx, "check_rules", CLEAN)
    real = engine._reopen
    calls = {"n": 0}

    def crash_once(*a, **k):
        calls["n"] += 1
        if calls["n"] == 1:
            raise RuntimeError("the call ended between the kept check and the reopened writer")
        return real(*a, **k)

    monkeypatch.setattr(engine, "_reopen", crash_once)
    with pytest.raises(RuntimeError):
        run_step(ctx, "review_package", BLOCKING)
    assert ctx.log.state().step("review_package").state == "passed"  # the check's result was kept before the crash
    engine.refresh(ctx)
    assert _types(ctx, "step_revised").count("step_revised") == 1
    assert len([e for e in ctx.log.events() if e.type == "step_passed" and e.step_path == "review_package"]) == 1
    assert _types(ctx, "correction_applied") == ["correction_applied"] and ctx.log.state().step("write_package").state == "ready"


def test_a_duplicate_completion_changes_no_count(store, tmp_path):
    ctx = writer_run(store, tmp_path)
    draft(ctx, 1)
    run_step(ctx, "check_rules", CLEAN)
    run_step(ctx, "review_package", BLOCKING)
    before = [e.data for e in corrections_of(ctx, "correction_authorized")]
    with pytest.raises(EngineError):
        engine.submit(ctx, "review_package")  # the same completion reported again
    assert [e.data for e in corrections_of(ctx, "correction_authorized")] == before


def test_every_entry_point_refuses_a_fourth_draft_at_the_limit(store, tmp_path):
    ctx = writer_run(store, tmp_path)
    for n in (1, 2, 3):
        blocked_round(ctx, n)
    for attempt in (lambda: begin(ctx, "write_package"),  # direct dispatch
                    lambda: engine.revise(ctx, "write_package", "one more draft"),  # an ad hoc revision
                    lambda: engine.decide(ctx, "write_package", "confirm", "fine"),  # nothing to confirm
                    lambda: engine.decide(ctx, "review_package", "extend", "lots", rounds=9)):  # a quantity not offered
        with pytest.raises(EngineError):
            attempt()
    assert ctx.log.state().step("write_package").state == "passed"
    # Another Director, with a rebuilt view, sees the same hold and the same offer.
    again = engine.open_run(store, ctx.run_id, ctx.recipe)
    assert engine.pending_decisions(again) == engine.pending_decisions(ctx)


QUEUE_PROFILE = """\
owner:
  adapter: manual
  vendor: human
  person: owner
  capabilities: [human_judgment, structured_output, long_form_writing, technical_reasoning, file_write, repo_workspace]
  tier: strong
"""


@pytest.mark.slow
def test_a_queued_dispatch_is_checked_again_when_it_starts(tmp_path):
    from baton.engine import Api
    from baton.project import init
    from projectkit import git, make_git_project, make_home, packet_dir
    from runkit import Clock
    from projectkit import write_result as put

    write = {"workspace": "write", "requires": {"capabilities": ["structured_output", "repo_workspace"]}}
    steps = writer_steps()
    steps[1].update(write)  # write_package changes the working tree
    del steps[2]  # no program construction here
    steps[2]["depends_on"] = ["write_package"]
    steps += [{"id": "tidy", "depends_on": ["triage"], **write}, {"id": "polish", "depends_on": ["write_package"], **write},
              {"id": "summary", "depends_on": ["write_package"]}]
    recipe = write_package_recipe(tmp_path / "queue", writer_rule(), steps=steps)
    root = make_git_project(tmp_path / "proj")
    init(root)
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "baton")
    api = Api.open(root, director_id="alice@host1", home=make_home(tmp_path / "home", QUEUE_PROFILE), clock=Clock())
    api.vendor(str(recipe))
    run = api.start("package", {"title": "Package"})["run_id"]

    def go(step: str, output: Any) -> dict:
        n = api.dispatch(run, step, "owner")["attempt"]
        put(packet_dir(root, run, step, n), output)
        return api.submit(run, step)

    go("triage", {"level": "major"})
    api.decide(run, "triage", "approve", "Yes, major.")
    go("write_package", {"draft": 1})
    go("check_rules", CLEAN)
    tidy = api.dispatch(run, "tidy", "owner")["attempt"]  # holds the working tree
    assert api.dispatch(run, "polish", "owner").get("queued") is True  # waits for the tree
    summary = api.dispatch(run, "summary", "owner")["attempt"]  # reads the draft about to be replaced
    assert go("review_package", BLOCKING)["outcome"] == "correction"
    put(packet_dir(root, run, "tidy", tidy), {})
    api.submit(run, "tidy")  # frees the tree: the queued polish would build on the replaced draft
    dropped = [e for e in _events(root, run, "dispatch_dequeued") if e["step_path"] == "polish"]
    assert dropped and dropped[-1]["data"]["started"] is False and dropped[-1]["data"]["code"] == "dispatch.correction_pending"
    put(packet_dir(root, run, "summary", summary), {})
    api.submit(run, "summary")
    assert [e["type"] for e in _events(root, run, "correction_applied")] == ["correction_applied"]
    assert any(e["step_path"] == "write_package" and e["data"].get("correction") for e in _events(root, run, "step_ready"))


def _events(root, run: str, etype: str) -> list[dict]:
    lines = (root / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["type"] == etype]


@pytest.mark.slow
def test_the_owner_views_agree_and_an_answer_binds_its_offer(tmp_path, monkeypatch):
    import asyncio

    from mcp import Client

    from baton.mcp_server import build_server
    from projectkit import Cli, git, make_git_project, make_home, packet_dir
    from projectkit import write_result as cli_result

    project = make_git_project(tmp_path / "proj")
    cli = Cli(project, make_home(tmp_path / "home"))
    cli.run("init", str(project))
    rules = writer_rule()
    rules[0]["at_limit"] = ["stop", {"extend": [1, 3]}]
    cli.run("vendor", str(write_package_recipe(tmp_path / "pkg", rules, steps=writer_steps())))
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Adopt Baton")
    plan = cli.run("plan", "package")
    assert "package_review" in json.dumps(plan)  # the plan shows the loaded rule
    run = cli.run("start", "package", "--inputs", json.dumps({"title": "Package"}))["run_id"]

    def step(path: str, output: Any, expect: int | None = 0) -> dict:
        d = cli.run("dispatch", run, path, "--worker", "owner", expect=None)
        cli_result(packet_dir(project, run, path, d["attempt"]), output)
        return cli.run("submit", run, path, expect=expect)

    step("triage", {"level": "major"}, expect=None)
    cli.run("decide", run, "triage", "approve", "--note", "Yes, major.", expect=None)
    step("notes", {}, expect=None)
    for n in (1, 2, 3):
        step("write_package", {"draft": n}, expect=None)
        step("build", {"built": n}, expect=None)
        step("check_rules", CLEAN, expect=None)
        out = step("review_package", BLOCKING, expect=None)
    (pd,) = out["pending_decisions"]
    assert pd["kind"] == "correction_limit" and pd["limits"][0] == {"rule": "package_review", "used": 3, "ceiling": 3, "unit": "review_round", "remaining": 0}

    # The same view through MCP, and through the open requests.
    monkeypatch.setenv("BATON_HOME", str(cli.home))

    async def mcp_status():
        async with Client(build_server(project, cli.director)) as c:
            return (await c.call_tool("status", {"run": run})).structured_content

    st = asyncio.run(mcp_status())
    (via_mcp,) = st["pending_decisions"]
    assert {k: via_mcp[k] for k in ("kind", "limits", "options", "request_id", "subject", "to")} == {
        k: pd[k] for k in ("kind", "limits", "options", "request_id", "subject", "to")}
    reqs = cli.run("interactions", "--run", run, expect=None)
    (req,) = [r for r in reqs["requests"] if r["kind"] == "correction_limit"]
    assert req["id"] == pd["request_id"]
    full = cli.run("interaction", pd["request_id"], expect=None)  # the request in full: what was counted, each choice's effect
    (limits,) = [c for c in full["context"] if c["id"] == "limits"]
    assert limits["rows"] == [["package_review", 3, 3, 0]]
    assert {c["decision"] for c in full["choices"]} == {"retry", "extend", "stop"}

    # An answer binds the offer it saw: three more, then a new offer replaces the old one.
    (tmp_path / "ext.json").write_text(json.dumps({"choice": "extend", "values": {"rounds": 2}}), encoding="utf-8")
    assert cli.run("answer", pd["request_id"], "--file", str(tmp_path / "ext.json"), "--note", "Two.", expect=1)["error"] == "answer.invalid"
    (tmp_path / "ext.json").write_text(json.dumps({"choice": "extend", "values": {"rounds": 3}}), encoding="utf-8")
    out = cli.run("answer", pd["request_id"], "--file", str(tmp_path / "ext.json"), "--note", "Three more, then stop.", expect=None)
    assert out["outcome"] == "correction"
    assert cli.run("answer", pd["request_id"], "--choice", "retry", "--note", "Again.", expect=1)["error"] in ("interaction.stale", "interaction.unknown")
    summary = (project / ".baton" / "runs" / run / "docs" / "SUMMARY.md").read_text(encoding="utf-8")
    assert "sent `write_package` back for correction (blocking; package_review: 1 of 3)" in summary
    assert "correction held at its limit: package_review: 3 of 3 used" in summary
    assert "owner decided **extend**: 3 more for package_review (limit 3 → 6)" in summary
    assert '"Three more, then stop."' in summary


def test_the_status_text_names_what_a_held_correction_waits_for():
    from baton.cli import _pending_lines

    entry = {"kind": "correction_limit", "ref": "review_package", "subject": "write_package", "to": "write_package",
             "reasons": ["write_package: 3 review rounds used of 3 allowed (package_review)"],
             "options": [{"decision": "retry", "label": "Allow one more"}, {"decision": "stop", "label": "Stop here"}]}
    (line,) = _pending_lines({"pending_decisions": [entry]})
    assert line.startswith("Owner decision owed on review_package: write_package would go back to write_package, but write_package: 3 review")
