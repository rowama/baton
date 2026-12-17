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
