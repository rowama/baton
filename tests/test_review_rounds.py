"""Review rounds (§9.2; Decision 0244, change 2026-12-review-rounds).

The first round finds everything; from the second on a new finding says where
it came from, checked at intake; the reviewer is given the version it judged
last time.
"""

from __future__ import annotations

import json
from types import SimpleNamespace
from typing import Any

import pytest

from baton import reviews
from baton.versions import findings_json_schema

from projectkit import packet_dir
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
    from projectkit import write_result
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
