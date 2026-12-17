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
