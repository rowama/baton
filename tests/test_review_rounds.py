"""Review rounds (§9.2; Decision 0244, change 2026-12-review-rounds).

The first round finds everything; from the second on a new finding says where
it came from, checked at intake; the reviewer is given the version it judged
last time. From the third round a finding that was simply missed is late: it
sends nothing back by itself, and the owner sees a serious one before accepting
the work.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from baton import reviews
from baton.versions import findings_json_schema

from projectkit import packet_dir, write_result
from test_groups import write_recipe
from test_reviews import CLEAN, REVIEWED_DESIGN, _project, do, events, instructions, manifest

LINE = "design#1"


def finding(fid: str, severity: str = "high", **extra: Any) -> dict[str, Any]:
    return {"id": fid, "severity": severity, "title": f"problem {fid}", "location": "src/auth.py:2", **extra}


def found(*findings: dict[str, Any]) -> dict[str, Any]:
    return {"findings": list(findings), "coverage": {"complete": True}}


def ev(seq: int, etype: str, **data: Any) -> Any:
    return SimpleNamespace(seq=seq, type=etype, step_path="design", attempt=seq, data=data)


def recorded(*rounds: dict[str, Any]) -> list[Any]:
    """The events of a line's evaluations, ten apart, so a test can put others between them."""
    out: list[Any] = []
    for i, output in enumerate(rounds, start=1):
        out.append(ev(i * 10, "findings_recorded", **reviews.evaluate(out, LINE, output, ["high"])))
    return out


# ---------------------------------------------------------------------------
# Origins (§9.2)
# ---------------------------------------------------------------------------


def test_the_first_round_needs_no_origin():
    assert reviews.origin_problems([], LINE, found(finding("F1"))) == []


def test_a_new_finding_in_a_later_round_needs_an_origin():
    evs = recorded(found(finding("F1")))
    assert reviews.origin_problems(evs, LINE, found(finding("F1"))) == []  # seen before: not new
    [p] = reviews.origin_problems(evs, LINE, found(finding("F2")))
    assert "'F2' is new in round 2" in p and "revision, new_information, missed" in p


@pytest.mark.parametrize(("extra", "needs"), [
    ({"origin": "revision"}, "caused_by"),
    ({"origin": "revision", "caused_by": "F9"}, "caused_by"),
    ({"origin": "revision", "caused_by": "F2"}, "caused_by"),  # itself is not an earlier finding
    ({"origin": "new_information", "answer": "Q9"}, "answer"),
    ({"origin": "new_information", "answer": "Q0"}, "answer"),  # said before the last round
    ({"origin": "missed"}, "shown_by"),
    ({"origin": "missed", "shown_by": "  "}, "shown_by"),
])
def test_an_origin_without_checkable_evidence_is_refused(extra, needs):
    old = ev(5, "human_decision", kind="answers", decision_id="d5", answers=[{"id": "Q0", "answer": "old"}])
    evs = [old, *recorded(found(finding("F1")))]
    [p] = reviews.origin_problems(evs, LINE, found(finding("F2", **extra)))
    assert needs in p


def test_origins_with_evidence_are_accepted_and_recorded():
    evs = recorded(found(finding("F1")))
    evs += [ev(11, "human_decision", kind="answers", decision_id="d11", answers=[{"id": "Q1", "answer": ["a", "b"]}]),
            ev(12, "human_decision", kind="gate", decision_id="d12", note="make it shorter"),
            ev(13, "human_decision", kind="finding", decision_id="d13", note="fine")]
    assert reviews.new_information(evs, 10) == [{"id": "Q1", "text": "a, b"}, {"id": "d12", "text": "make it shorter"}]
    out = found(finding("F2", origin="revision", caused_by="F1"), finding("F3", origin="new_information", answer="Q1"),
                finding("F4", origin="new_information", answer="d12"), finding("F5", origin="missed", shown_by="section 2"))
    assert reviews.origin_problems(evs, LINE, out) == []
    data = reviews.evaluate(evs, LINE, out, ["high"])
    assert data["round"] == 2
    assert {r["id"]: (r["origin"], r.get("caused_by") or r.get("answer") or r.get("shown_by")) for r in data["findings"]} == {
        "F2": ("revision", "F1"), "F3": ("new_information", "Q1"), "F4": ("new_information", "d12"), "F5": ("missed", "section 2")}


def test_a_finding_seen_two_rounds_ago_is_not_new_and_the_reviewer_is_reminded_of_it():
    evs = recorded(found(finding("F1")), found(finding("F2", origin="missed", shown_by="x")))
    assert reviews.origin_problems(evs, LINE, found(finding("F1"))) == []
    prior = reviews.prior_findings(evs, LINE)
    assert prior["round"] == 3
    assert [(f["id"], f["round"]) for f in prior["earlier"]] == [("F1", 1)]


def test_an_evaluation_from_before_rounds_counts_as_one():
    old = ev(10, "findings_recorded", line=LINE, findings=[finding("F1", status="open")], blocking=["F1"], open=["F1"])
    assert reviews.round_of([old], LINE) == 2


def test_the_findings_schema_offers_the_origin_and_does_not_require_it():
    f = findings_json_schema()["$defs"]["Finding"]
    assert {"origin", "caused_by", "answer", "shown_by"} <= set(f["properties"])
    assert not {"origin", "caused_by", "answer", "shown_by"} & set(f["required"])


# ---------------------------------------------------------------------------
# In a run
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_each_round_is_told_its_job_and_given_the_version_reviewed_before(tmp_path):
    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN)], defaults={"max_attempts": 6})
    do(api, root, run, "design", "alice", {"v": 1})
    do(api, root, run, "design~review", "carol", found(finding("F1")))
    first = instructions(root, run, "design~review", 1)
    assert "Report every problem you can find now" in first and "No findings is a good result" in first

    do(api, root, run, "design", "alice", {"v": 2})
    d = api.dispatch(run, "design~review", "carol")
    pdir = packet_dir(root, run, "design~review", d["attempt"])
    prior = manifest(root, run, "design~review", d["attempt"])["prior_findings"]
    assert prior["round"] == 2 and prior["reviewed_before"] == [{"name": "reviewed_output", "path": "previous/reviewed/reviewed_output.json"}]
    assert json.loads((pdir / "previous/reviewed/reviewed_output.json").read_text()) == {"v": 1}
    text = instructions(root, run, "design~review", d["attempt"])
    assert "This is round 2" in text and "check the fixes" in text and "must say where it came from" in text

    # A new finding with no origin is not accepted: the review runs again, the reviewed step does not.
    write_result(pdir, found(finding("F2")))
    out = api.submit(run, "design~review")
    assert out["step_path"] == "design~review" and out["outcome"] == "retry" and "needs an origin" in out["reasons"][0]
    assert api.status(run)["steps"]["design"]["state"] == "verifying"
    assert len(events(api, run, "findings_recorded")) == 1  # it was no round

    out = do(api, root, run, "design~review", "carol", found(finding("F2", origin="missed", shown_by="v 1, line 1")))
    assert out["step_path"] == "design" and out["outcome"] == "retry"
    assert events(api, run, "findings_recorded")[-1].data["findings"][0]["origin"] == "missed"

    do(api, root, run, "design", "alice", {"v": 3})
    out = do(api, root, run, "design~review", "carol", CLEAN)
    n = api.status(run)["steps"]["design~review"]["attempt"]
    text = instructions(root, run, "design~review", n)
    assert "only to confirm" in text and "`F1` (high, last seen in round 1)" in text
    assert api.status(run)["steps"]["design"]["state"] == "passed"


# ---------------------------------------------------------------------------
# Late findings (§9.2)
# ---------------------------------------------------------------------------


def missed(fid: str, severity: str = "high") -> dict[str, Any]:
    return finding(fid, severity, origin="missed", shown_by="the first version")


def test_a_missed_finding_blocks_in_round_two_and_is_late_from_round_three():
    two = recorded(found(finding("F1")), found(missed("F2")))
    assert two[-1].data["blocking"] == ["F2"] and "late" not in two[-1].data
    evs = recorded(found(finding("F1")), found(finding("F1")), found(missed("F2"), missed("F3", "low")))
    data = evs[-1].data
    assert data["blocking"] == [] and data["open"] == [] and data["late"] == ["F2"]  # only a serious one is for the owner
    assert [r["status"] for r in data["findings"]] == ["late", "late"]
    again = reviews.evaluate(evs, LINE, found(finding("F2")), ["high"])  # still there a round later: still late
    assert again["blocking"] == [] and again["late"] == ["F2"]


def test_damage_from_a_fix_and_new_information_still_block_in_round_three():
    evs = recorded(found(finding("F1")), found(finding("F1")))
    out = found(finding("F2", origin="revision", caused_by="F1"), finding("F3", origin="new_information", answer="Q1"), finding("F1"))
    assert reviews.evaluate(evs, LINE, out, ["high"])["blocking"] == ["F2", "F3", "F1"]


def test_a_late_finding_blocks_once_the_owner_asks_for_the_fix():
    evs = recorded(found(finding("F1")), found(finding("F1")), found(missed("F2")))
    evs.append(ev(31, "human_decision", kind="late_finding", decision="fix", line=LINE, findings=["F2"], decision_id="d31"))
    assert reviews.evaluate(evs, LINE, found(finding("F2")), ["high"])["blocking"] == ["F2"]


def third_round(api, root, run, output, step: str = "design", worker: str = "alice") -> dict:
    """Two blocked rounds, then ``output`` from the third review."""
    for n in (1, 2):
        do(api, root, run, step, worker, {"v": n})
        do(api, root, run, f"{step}~review", "carol", found(finding("F1")))
    do(api, root, run, step, worker, {"v": 3})
    return do(api, root, run, f"{step}~review", "carol", output)


APPROVE = {"id": "approve", "depends_on": ["design"], "output_schema": "schemas/out.json", "gates": [{"type": "human", "prompt": "Is this right?"}]}


@pytest.mark.slow
def test_a_late_critical_problem_stops_and_asks_and_can_be_fixed(tmp_path):
    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN), dict(APPROVE)], defaults={"max_attempts": 3})
    out = third_round(api, root, run, found(missed("F2", "critical")))
    assert out["outcome"] == "escalated" and out["reasons"] == ["late critical finding F2: problem F2 (src/auth.py:2)"]
    [p] = api.status(run)["pending_decisions"]
    assert p["reason"] == "late_finding" and [o["decision"] for o in p["options"]] == ["fix", "accept"]
    assert [f["id"] for f in p["late_findings"]] == ["F2"]
    req = api.interaction(p["request_id"])
    assert req["kind"] == "late_finding" and req["title"] == "A serious problem was found late"
    assert next(c for c in req["context"] if c["id"] == "late_findings")["rows"] == [["critical", "problem F2", "src/auth.py:2"]]

    # All three attempts are used; allowing the fix allows the attempt it takes, without asking twice.
    out = api.decide(run, "design", "fix", "yes, fix that")
    assert out["outcome"] == "retry" and api.status(run)["pending_decisions"] == []
    d = api.dispatch(run, "design", "alice")
    pf = manifest(root, run, "design", d["attempt"])["prior_feedback"]
    assert [f["id"] for f in pf["findings"]] == ["F2"] and any("yes, fix that" in r for r in pf["reasons"])
    write_result(packet_dir(root, run, "design", d["attempt"]), {"v": 4})
    api.submit(run, "design")
    out = do(api, root, run, "design~review", "carol", found(finding("F2", "critical")))
    assert out["reasons"] == ["open critical finding F2: problem F2 (src/auth.py:2)"]  # not fixed: now it blocks


@pytest.mark.slow
def test_a_late_problem_can_be_accepted_as_a_risk(tmp_path):
    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN), dict(APPROVE)], defaults={"max_attempts": 5})
    third_round(api, root, run, found(missed("F2", "critical")))
    with pytest.raises(Exception, match="must be one of"):
        api.decide(run, "design", "retry", "again")
    api.decide(run, "design", "accept", "we can live with it")
    assert api.status(run)["steps"]["design"]["state"] == "passed"
    [d] = [e.data for e in events(api, run, "finding_dispositioned")]
    assert (d["finding"], d["disposition"], d["by"]) == ("F2", "accepted-risk", "owner")
    do(api, root, run, "approve", "alice", {})
    [p] = api.status(run)["pending_decisions"]
    assert "late_findings" not in p  # already decided


@pytest.mark.slow
def test_a_late_high_problem_is_shown_at_the_next_approval_and_only_there(tmp_path):
    second = {**APPROVE, "id": "sign_off", "depends_on": ["approve"]}
    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN), dict(APPROVE), second], defaults={"max_attempts": 5})
    third_round(api, root, run, found(missed("F2"), missed("F3", "medium")))
    st = api.status(run)
    assert st["steps"]["design"]["state"] == "passed" and st["pending_decisions"] == []
    assert st["findings"][0]["late"] == ["F2", "F3"] and st["findings"][0]["blocking"] == []
    assert "`F2` high **late**" in api.record(run, "design")
    do(api, root, run, "approve", "alice", {})
    [p] = api.status(run)["pending_decisions"]
    assert [(f["id"], f["step_path"], f["shown_by"]) for f in p["late_findings"]] == [("F2", "design", "the first version")]
    assert any(c["id"] == "late_findings" for c in api.interaction(p["request_id"])["context"])
    api.decide(run, "approve", "approve", "fine")
    do(api, root, run, "sign_off", "alice", {})
    assert "late_findings" not in api.status(run)["pending_decisions"][0]


@pytest.mark.slow
def test_a_late_high_problem_with_no_approval_ahead_is_asked_at_once(tmp_path):
    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN)], defaults={"max_attempts": 5})
    assert third_round(api, root, run, found(missed("F2")))["outcome"] == "escalated"
    assert [p["reason"] for p in api.status(run)["pending_decisions"]] == ["late_finding"]


def test_an_approval_counts_as_ahead_only_when_the_run_is_sure_to_reach_it(tmp_path):
    from baton import engine
    from baton.recipe import load_recipe
    from runkit import make_recipe

    human = [{"type": "human", "prompt": "Right?"}]
    steps = [{"id": "choose", "requires": {"capabilities": ["human_judgment"]}},
             {"id": "design", "depends_on": ["choose"], "gates": [{"type": "schema"}, *human]},
             {"id": "sure", "depends_on": ["design"], "gates": human},
             {"id": "later", "depends_on": ["sure"], "gates": human},
             {"id": "maybe", "depends_on": ["choose", "design"], "only_if": "steps.choose.output.items", "gates": human},
             {"id": "advice", "depends_on": ["design"], "gates": [{**human[0], "advisory": True}]},
             {"id": "apart", "depends_on": ["choose"], "gates": human}]
    items = {"type": "object", "required": ["items"], "properties": {"items": {"type": "array", "items": {"type": "string"}}}}
    loaded = load_recipe(make_recipe(tmp_path / "r", [{"output_schema": "schemas/o.json", **s} for s in steps], schemas={"o.json": items}))
    record = SimpleNamespace(ratings=lambda: None, unbound_roles=lambda: None, records_active=lambda: None)
    ctx = SimpleNamespace(recipe=loaded, record=lambda: record)
    assert engine._approvals_ahead(ctx, "design", 0) == {"design", "sure", "later"}
    assert engine._approvals_ahead(ctx, "design", 1) == {"sure", "later"}
    assert engine._approvals_ahead(ctx, "later", 0) == set()


JUDGE = {"id": "audit", "depends_on": ["draft"], "output_schema": "baton:findings",
         "gates": [{"type": "schema"}, {"type": "findings", "block_on": ["critical", "high"]}]}
LOOP = {"id": "shape", "repeat_until": "group.steps.audit.gates.passed", "repeat_from": "draft", "max_iterations": 3,
        "steps": [{"id": "draft", "output_schema": "schemas/out.json"}, JUDGE]}  # ``write_recipe`` adds what each step needs


@pytest.mark.slow
def test_in_a_loop_a_late_problem_starts_no_round_until_the_owner_allows_it(tmp_path):
    api, root, run = _project(tmp_path, [], recipe=write_recipe(tmp_path / "toy", [LOOP], {"out.json": {"type": "object"}}))
    inst = next(p for p in api.status(run)["ready"]).split("/i1/")[0]
    for n, output in enumerate((found(finding("F1")), found(finding("F1")), found(missed("F2", "critical"))), start=1):
        do(api, root, run, f"{inst}/i{n}/draft", "alice", {"v": n})
        out = do(api, root, run, f"{inst}/i{n}/audit", "carol", output)
    assert out["outcome"] == "escalated"
    [p] = api.status(run)["pending_decisions"]
    assert p["ref"] == f"{inst}/i3/audit" and p["reason"] == "late_finding"
    out = api.decide(run, p["ref"], "fix", "one more then")
    assert f"{inst}/i4/draft" in api.status(run)["ready"] and api.status(run)["pending_decisions"] == []
    assert [e.data["grant"] for e in events(api, run, "human_decision") if e.data["kind"] == "iteration_limit"] == [1]
    do(api, root, run, f"{inst}/i4/draft", "alice", {"v": 4})
    do(api, root, run, f"{inst}/i4/audit", "carol", CLEAN)
    assert api.status(run)["state"] == "completed"


def test_under_a_correction_rule_a_late_problem_is_no_return_until_the_owner_allows_it(tmp_path):
    from test_bounded_corrections import blocked_round, corrections_of, draft, run_step, writer_run

    from baton import engine
    from baton.store import Store
    from runkit import Clock

    with Store(tmp_path / "p", clock=Clock()) as store:
        ctx = writer_run(store, tmp_path / "r")
        for n in (1, 2):
            assert blocked_round(ctx, n).outcome == "correction"
        draft(ctx, 3)
        run_step(ctx, "check_rules", CLEAN)
        _, out = run_step(ctx, "review_package", found(missed("F9", "critical")))
        assert out.outcome == "escalated" and len(corrections_of(ctx, "correction_authorized")) == 2
        out = engine.decide(ctx, "review_package", "fix", "do it")
        assert out.outcome != "correction_limit" and engine.pending_decisions(ctx) == []
        assert ctx.log.state().step("write_package").state == "ready"
        assert [f["id"] for f in corrections_of(ctx, "correction_held")[-1].data["findings"]] == ["F9"]


# ---------------------------------------------------------------------------
# Starting over (§9.2)
# ---------------------------------------------------------------------------


def test_a_review_that_starts_over_is_in_round_one_and_forgets_nothing():
    evs = recorded(found(finding("F1")), found(finding("F1")), found(missed("F2")))
    evs.append(ev(35, "finding_dispositioned", line=LINE, finding="F2", disposition="accepted-risk", decision_id="d35"))
    evs.append(ev(36, "review_restarted", line=LINE, cause="work_changed", rounds=3))
    assert reviews.round_of(evs, LINE) == 1
    prior = reviews.prior_findings(evs, LINE)
    assert prior["round"] == 1 and [f["id"] for f in prior["findings"]] == ["F2"] and [f["id"] for f in prior["earlier"]] == ["F1"]
    out = found(finding("F1"), finding("F2"), finding("F3"))
    assert reviews.origin_problems(evs, LINE, out) == []  # a first round needs no origins
    data = reviews.evaluate(evs, LINE, out, ["high"])
    assert data["round"] == 1 and data["blocking"] == ["F1", "F3"]  # the risk the owner accepted stays accepted
    evs.append(ev(40, "findings_recorded", **data))
    assert reviews.round_of(evs, LINE) == 2 and reviews.origin_problems(evs, LINE, found(finding("F4")))


@pytest.mark.slow
def test_the_owner_starts_a_review_over_and_no_limit_changes(tmp_path):
    api, root, run = _project(tmp_path, [], recipe=write_recipe(tmp_path / "toy", [LOOP], {"out.json": {"type": "object"}}))
    inst = api.status(run)["ready"][0].split("/i1/")[0]
    with pytest.raises(Exception, match="nothing to start over"):
        api.restart_review(run, f"{inst}/i1/audit", "work_changed", "again")
    for n in (1, 2):
        do(api, root, run, f"{inst}/i{n}/draft", "alice", {"v": n})
        d = api.dispatch(run, f"{inst}/i{n}/audit", "carol")
        if n == 2:
            with pytest.raises(Exception, match="is running"):
                api.restart_review(run, f"{inst}/i2/audit", "work_changed", "again")
        write_result(packet_dir(root, run, f"{inst}/i{n}/audit", d["attempt"]), found(finding("F1")))
        api.submit(run, f"{inst}/i{n}/audit")
    for cause, note, match in (("because", "x", "cause must be"), ("process_fault", " ", "owner's words")):
        with pytest.raises(Exception, match=match):
            api.restart_review(run, f"{inst}/i2/audit", cause, note)
    api.restart_review(run, f"{inst}/i2/audit", "process_fault", "the audit was missing its inputs; start it again")
    assert events(api, run, "review_restarted")[0].data["rounds"] == 2
    do(api, root, run, f"{inst}/i3/draft", "alice", {"v": 3})
    d = api.dispatch(run, f"{inst}/i3/audit", "carol")
    text = instructions(root, run, f"{inst}/i3/audit", d["attempt"])
    assert "This review starts over" in text and "Report every problem you can find now" in text and "must say where it came from" not in text
    write_result(packet_dir(root, run, f"{inst}/i3/audit", d["attempt"]), found(finding("F7")))
    out = api.submit(run, f"{inst}/i3/audit")
    assert out["outcome"] == "iteration_limit"  # it blocks as in a first round, and the loop's three rounds are still three
    assert "Review started over after round 2: Baton or the recipe was at fault" in api.record(run, f"{inst}/i2/audit")


@pytest.mark.slow
def test_revising_the_work_at_the_owners_request_starts_its_reviews_over(tmp_path):
    build = {**REVIEWED_DESIGN, "id": "build", "depends_on": ["design"], "gates": [{"type": "schema"}, {**REVIEWED_DESIGN["gates"][1], "independence": {"from_step": "build", "level": "different_vendor"}}]}
    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN), build, {"id": "end", "depends_on": ["build"], "output_schema": "schemas/out.json"}])
    for step in ("design", "build"):
        do(api, root, run, step, "alice", {"v": 1})
        do(api, root, run, f"{step}~review", "carol", CLEAN)
    api.revise(run, "design", "I want it to cover payments too")
    assert {e.data["line"]: (e.data["cause"], e.data["rounds"]) for e in events(api, run, "review_restarted")} == {
        "design#1": ("work_changed", 1), "build#1": ("work_changed", 1)}
    do(api, root, run, "design", "alice", {"v": 2})
    out = do(api, root, run, "design~review", "carol", found(finding("F1")))
    assert out["outcome"] == "retry" and events(api, run, "findings_recorded")[-1].data["round"] == 1


# ---------------------------------------------------------------------------
# Counting what was missed (§12.4)
# ---------------------------------------------------------------------------


def test_misses_are_charged_to_the_round_before_and_a_process_fault_clears_them():
    evs = recorded(found(finding("F1")), found(missed("F2"), missed("F3", "low"), finding("F4", origin="revision", caused_by="F1")))
    evs[0].data.update({"reviewer": "carol", "coverage_notes": "no brief", "partial": True})
    evs[1].data["reviewer"] = "dave"
    got = reviews.misses(evs)
    assert [(m["id"], m["missed_by"], m["would_block"], m["notes"]) for m in got] == [("F2", "carol", True, "no brief"), ("F3", "carol", False, "no brief")]
    changed = [*evs, ev(25, "review_restarted", line=LINE, cause="work_changed")]
    assert len(reviews.misses(changed)) == 2
    assert reviews.misses([*evs, ev(25, "review_restarted", line=LINE, cause="process_fault")]) == []


def cases(api) -> list[dict[str, Any]]:
    return [e.data for e in api.project.store.project_log().events() if e.type == "process_feedback" and e.data["kind"] == "missed_in_review"]


@pytest.mark.slow
def test_repeated_misses_are_counted_and_open_a_case_once(tmp_path):
    from baton import sme

    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN)], defaults={"max_attempts": 6})
    first = {**found(finding("F1")), "coverage": {"complete": False, "notes": "the brief was not in the packet"}}
    for n, output in enumerate((first, found(missed("F2"), missed("F3"), missed("L1", "low"))), start=1):
        do(api, root, run, "design", "alice", {"v": n})
        do(api, root, run, "design~review", "carol", output)
    assert cases(api) == []  # two blocking misses: counted, no pattern yet
    [row] = [r for r in sme.stats(api.project.store)["reviews"].values() if r["evaluations"]]
    assert row["origins"] == {"missed": 3} and row["missed"] == {"total": 3, "blocking": 2}

    do(api, root, run, "design", "alice", {"v": 3})
    do(api, root, run, "design~review", "carol", found(missed("F4")))  # the third, and serious in round 3
    [c] = cases(api)
    assert c["triggers"] == ["late", "repeated"] and c["qualified"] == "toy@1/design" and c["source"] == "detector:missed_in_review"
    assert [m["id"] for m in c["missed"]] == ["F2", "F3", "F4"] and c["coverage_notes"] == ["the brief was not in the packet"]
    api.decide(run, "design", "fix", "fix it")
    do(api, root, run, "design", "alice", {"v": 4})
    do(api, root, run, "design~review", "carol", found(missed("F5")))
    assert len(cases(api)) == 1  # the same pattern in the same run is one case

    # One blocking miss in a second run of the same review is a pattern too.
    other = api.start("toy", {"title": "Another"})["run_id"]
    for n, output in enumerate((found(finding("F1")), found(missed("F2"))), start=1):
        do(api, root, other, "design", "alice", {"v": n})
        do(api, root, other, "design~review", "carol", output)
    assert cases(api)[-1]["run"] == other and cases(api)[-1]["triggers"] == ["two_runs"]


@pytest.mark.slow
def test_what_a_process_fault_caused_is_not_counted(tmp_path):
    from baton import sme

    api, root, run = _project(tmp_path, [dict(REVIEWED_DESIGN)], defaults={"max_attempts": 6})
    for n, output in enumerate((found(finding("F1")), found(missed("F2"), missed("F3"))), start=1):
        do(api, root, run, "design", "alice", {"v": n})
        do(api, root, run, "design~review", "carol", output)
    api.restart_review(run, "design", "process_fault", "the packet was wrong")
    [row] = sme.stats(api.project.store)["reviews"].values()
    assert row["missed"] == {"total": 0, "blocking": 0}
    for n, output in enumerate((found(finding("F1")), found(missed("F6"))), start=3):
        do(api, root, run, "design", "alice", {"v": n})
        do(api, root, run, "design~review", "carol", output)
    assert cases(api) == []  # one since it started over, not three
