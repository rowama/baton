"""Framing accounts for the project's list of ideas and requirements (change 2026-12-backlog, slice 2; §11.6)."""

from __future__ import annotations

import json

import pytest

from projectkit import git, packet_dir
from test_backlog import REL, items, log, text_of
from test_conversation import WORDS, before_7, frame_output, fresh, manual, status
from runkit import informed

ITEMS = ("Take card payments", "It must work without a phone signal", "Ask Dana about the permit", "Loyalty cards, maybe")


def output(**changes) -> dict:
    """A breakdown that accounts for all four items: P2 is a must and in two parts, P3 is unplaced."""
    out = frame_output()
    parts = {p["id"]: p for p in out["parts"]}
    parts["kiosk"]["ideas"] = ["P1", "P2"]
    parts["running"]["ideas"] = ["P2", "P4"]
    out["requirements"] = [{"id": "P2", "why": "you said it must"}]
    out["unplaced"] = [{"id": "P3", "why": "a reminder for you, not a piece of work"}]
    return {**out, **changes}


@pytest.fixture
def listed(tmp_path):
    cli, project = fresh(tmp_path)
    for w in ITEMS:
        cli.run("backlog", "add", w)
    return cli, project


def _start(cli) -> str:
    return cli.run("frame", "--note", WORDS)["framing"]


@pytest.mark.slow
def test_every_open_item_reaches_framing_and_the_owner_sees_where_each_went(listed):
    cli, project = listed
    cli.run("backlog", "add", "An old idea")
    cli.run("backlog", "close", "P5", "dropped", "--note", "No longer.")
    fr = _start(cli)
    d = cli.run("dispatch", fr, "frame", "--worker", "owner")
    got = json.loads((packet_dir(project, fr, "frame", d["attempt"]) / "inputs" / "ideas.json").read_text(encoding="utf-8"))
    assert got == [{"id": f"P{n}", "item": w} for n, w in enumerate(ITEMS, 1)]  # the closed one is left out
    from projectkit import write_result

    write_result(packet_dir(project, fr, "frame", d["attempt"]), output())
    assert cli("submit", fr, "frame", expect=None).payload["outcome"] == "needs_human"
    (pd,) = status(cli, fr)["pending_decisions"]
    nxt = {q["part"]: [i["item"] for i in q.get("ideas", [])] for q in next(o for o in pd["options"] if o["decision"] == "select")["next"]}
    assert nxt == {"setup": [], "kiosk": [ITEMS[0], ITEMS[1]], "signage": [], "running": [ITEMS[1], ITEMS[3]]}
    assert pd["ideas"]["requirements"] == [{"id": "P2", "item": ITEMS[1], "why": "you said it must"}]
    assert [i["id"] for i in pd["ideas"]["unplaced"]] == ["P3"]
    req = cli.run("interaction", pd["request_id"])
    tables = {c["id"]: c["rows"] for c in req["context"] if c["kind"] == "table"}
    assert tables["ideas_covered"][0][1] == f"{ITEMS[0]}\n{ITEMS[1]}" and tables["ideas_unplaced"][0][0] == ITEMS[2]
    assert req["choices"][0]["answer"]["prefill"] == {"items": [], "requirements": ["P2"]}
    shown = text_of(cli, "frame")
    assert "part kiosk: Building the first machine site [project; backyard-project] produces arrangement covers P1, P2" in shown and "in no part: P3" in shown

    sel = cli.run("decide", fr, "frame", "select", "--items", "kiosk", "--note", "The site first. Yes.")
    assert sel["requirements"] == ["P2"] and sel["list"] == {"marked": ["P2"]}
    plan = (project / sel["plan"]).read_text(encoding="utf-8")
    assert f"- **From your list:**\n  - P1: {ITEMS[0]}\n  - P2: {ITEMS[1]} (a requirement)\n" in plan
    assert plan.rstrip().endswith(f"- P3: {ITEMS[2]}. Why: a reminder for you, not a piece of work") and "in none of these parts" in plan
    now = items(cli.run("backlog"))
    assert [i for i, x in now.items() if x.get("kind")] == ["P2"] and {x["status"] for i, x in now.items() if i != "P5"} == {"open"}
    assert [p["label"] for p in now["P2"]["in_part"]] == ["Building the first machine site", "Running the machines day to day"]
    assert now["P1"]["in_part"][0]["run"] == sel["runs"][0]["run"] and "in_part" not in now["P3"]
    assert git(project, "status", "--porcelain").strip() == "" and cli.run("check")["ok"]
    # Starting a part later renders the plan again, with the same items.
    cli.run("start", "--from-plan", "running", expect=None)
    assert f"  - P4: {ITEMS[3]}\n" in (project / sel["plan"]).read_text(encoding="utf-8")


@pytest.mark.slow
@pytest.mark.parametrize(("change", "says"), [
    ({"unplaced": []}, "in no part and not in unplaced: P3 (Ask Dana about the permit)"),
    ({"unplaced": [{"id": "P3", "why": "x"}, {"id": "P9", "why": "x"}]}, "not on the owner's list: P9"),
    ({"unplaced": [{"id": "P3", "why": "x"}, {"id": "P1", "why": "x"}]}, "both in a part and in unplaced: P1"),
    ({"requirements": []}, "marked as requirements by the owner but not in requirements: P2"),
])
def test_a_breakdown_that_loses_an_item_is_sent_back(listed, change, says):
    cli, project = listed
    cli.run("backlog", "mark", "P2", "--requirement", "yes", "--note", "That one is a must.")
    fr = _start(cli)
    out = manual(cli, project, fr, "frame", output(**change))
    assert out["outcome"] == "retry" and says in " ".join(out["reasons"])
    assert manual(cli, project, fr, "frame", output())["outcome"] == "needs_human"


@pytest.mark.slow
def test_the_owner_corrects_what_is_a_requirement(listed):
    cli, project = listed
    cli.run("backlog", "mark", "P2", "--requirement", "yes", "--note", "A must.")
    fr = _start(cli)
    manual(cli, project, fr, "frame", output())
    bad = ("decide", fr, "frame", "select", "--items", "", "--requirements", "P7", "--note", "x")
    assert cli.run(*bad, expect=1)["error"] == "frame.unknown_item"
    sel = cli.run("decide", fr, "frame", "select", "--items", "", "--requirements", "p1", "--note", "Cards are the must, not the signal. Yes.")
    assert sel["requirements"] == ["P1"] and sel["list"] == {"marked": ["P1"], "unmarked": ["P2"]}
    now = items(cli.run("backlog"))
    assert [i for i, x in now.items() if x.get("kind")] == ["P1"]
    events = [json.loads(x) for x in (project / ".baton" / "runs" / fr / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert next(e for e in events if e["type"] == "human_decision")["data"]["requirements"] == ["P1"]
    assert git(project, "status", "--porcelain").strip() == ""


@pytest.mark.slow
def test_a_selection_stands_when_the_list_cannot_take_the_marks(listed):
    cli, project = listed
    fr = _start(cli)
    manual(cli, project, fr, "frame", output())
    (project / REL).with_name(".~lock.project.csv#").write_text("x", encoding="utf-8")
    sel = cli.run("decide", fr, "frame", "select", "--items", "", "--note", "None for now.")
    (miss,) = sel["list"]["not_marked"]
    assert sel["state"] == "completed" and miss["ids"] == ["P2"] and "baton backlog mark P2 --requirement yes" in miss["next"]


@pytest.mark.slow
def test_framing_asks_first_when_the_list_is_not_settled(listed):
    cli, project = listed
    f = project / REL
    good = f.read_bytes()
    f.write_text(f.read_text(encoding="utf-8-sig").replace("Loyalty cards, maybe", "Loyalty cards"), encoding="utf-8")
    out = cli.run("frame", "--note", WORDS, expect=4)
    assert out["framing"] is None and out["list"]["edited"]["changed"][0]["id"] == "P4" and not list((project / ".baton" / "runs").glob("*"))
    assert "P4 item: Loyalty cards, maybe -> Loyalty cards" in text_of(cli, "frame", "--note", WORDS)
    f.write_bytes(good)
    lock = f.with_name(".~lock.project.csv#")
    lock.write_text("x", encoding="utf-8")
    cli.run("backlog", "add", "One more")
    assert cli.run("frame", "--note", WORDS, expect=4)["list"]["backlog_waiting"][0]["item"] == "One more"
    assert cli.run("frame", "--note", WORDS, "--list-as-accepted")["started"] is True


@pytest.mark.slow
def test_a_run_on_the_earlier_version_finishes_and_no_list_changes_nothing(tmp_path, monkeypatch):
    from baton import frame

    cli, project = fresh(tmp_path)
    cli.run("backlog", "add", "Take card payments")
    monkeypatch.setattr(frame, "FRAME_RECIPE", "baton-frame@4")
    fr = _start(cli)
    monkeypatch.undo()
    assert manual(cli, project, fr, "frame", before_7(frame_output()))["outcome"] == "needs_human"
    (pd,) = status(cli, fr)["pending_decisions"]
    assert "ideas" not in pd
    assert cli.run("decide", fr, "frame", "select", "--items", "", "--requirements", "P1", "--note", "x", expect=1)["error"] == "frame.unknown_item"
    sel = cli.run("decide", fr, "frame", "select", "--items", "", "--note", "None for now.")
    assert sel["state"] == "completed" and "requirements" not in sel
    # On the new version, with every item closed: nothing about a list anywhere.
    cli.run("backlog", "close", "P1", "done", "--note", "Done.")
    fr = cli.run("frame", "--note", "Open a lemonade stand by the pool.")["framing"]  # another goal, so another plan file
    assert manual(cli, project, fr, "frame", output())["outcome"] == "retry"  # ids that were never given
    assert manual(cli, project, fr, "frame", frame_output())["outcome"] == "needs_human"
    sel = cli.run("decide", fr, "frame", "select", "--items", "", "--note", "None for now.")
    assert "requirements" not in sel and "your list" not in (project / sel["plan"]).read_text(encoding="utf-8")
    assert not [e for e in log(project) if e["type"] == "human_decision" and e["data"]["decision"] == "mark"]


def test_the_shipped_recipes_are_loaded_once_and_a_caller_cannot_change_them(monkeypatch):
    from baton import project as project_mod

    monkeypatch.setattr(project_mod, "_CATALOGS", {})
    loads = []
    monkeypatch.setattr(project_mod, "_load_catalog", lambda root: loads.append(root) or {"fit-check": object()})
    project_mod.catalog().clear()
    assert set(project_mod.catalog()) == {"fit-check"} and loads == [project_mod.catalog_dir()]


# -- what is left open (change 2026-12-idea-elicitation, slice 2; Decision 0253) ---


def _gap(qid: str, ask: str, why: str) -> dict:
    return {"id": qid, "ask": ask, "why": why, "brief": f"{ask} {why}"}


GAPS = [
    _gap("offline-cards", "Which gives way when there is no signal: card payments, or working without one?",
         "You said \"Take card payments\" and \"It must work without a phone signal\"; most card payments need one."),
    _gap("loyalty", "What should a loyalty card do?", "\"Loyalty cards, maybe\" could mean a discount or a list of customers."),
    _gap("water", "Where does the water come from?", "The goal depends on it, and nothing on your list mentions it."),
]
GAPS = informed(GAPS)


@pytest.mark.slow
def test_what_the_list_leaves_open_comes_with_the_breakdown_and_an_answer_shapes_the_next_one(listed, tmp_path):
    cli, project = listed
    fr = _start(cli)
    assert manual(cli, project, fr, "frame", output(), questions_for_human=GAPS)["outcome"] == "needs_human"
    st = status(cli, fr)
    (oq,) = st["open_questions"]
    assert [(q["id"], q["why"]) for q in oq["questions"]] == [(g["id"], g["why"]) for g in GAPS]
    asked = {r["kind"]: r for r in cli.run("interactions", "--run", fr, expect=None)["requests"]}
    assert "open_questions" in asked and len(asked) == 2  # beside the choice, which does not wait for them
    f = tmp_path / "answers.json"
    f.write_text(json.dumps([{"id": "water", "answer": "From the town supply.", "owner_words": "The town supply. Yes."}]), encoding="utf-8")
    cli.run("decide", fr, "frame", "answer", "--answers", str(f), "--note", "The town supply. Yes.", expect=None)
    assert [q["id"] for q in status(cli, fr)["open_questions"][0]["questions"]] == ["offline-cards", "loyalty"]
    cli.run("decide", fr, "frame", "reject", "--note", "Do it again with the water settled.", expect=None)
    d = cli.run("dispatch", fr, "frame", "--worker", "owner")
    manifest = (packet_dir(project, fr, "frame", d["attempt"]) / "manifest.json").read_text(encoding="utf-8")
    assert "From the town supply." in manifest


@pytest.mark.slow
def test_the_owner_may_choose_with_questions_left_open_and_the_plan_keeps_them(listed, tmp_path):
    cli, project = listed
    fr = _start(cli)
    manual(cli, project, fr, "frame", output(), questions_for_human=GAPS)
    f = tmp_path / "answers.json"
    f.write_text(json.dumps([{"id": "loyalty", "answer": "A discount.", "owner_words": "Money off for regulars, I think."}]), encoding="utf-8")
    cli.run("decide", fr, "frame", "answer", "--answers", str(f), "--note", "A discount.", expect=None)
    sel = cli.run("decide", fr, "frame", "select", "--items", "", "--without-answers", "--note", "None for now.")
    assert sel["state"] == "completed"
    left = (project / sel["plan"]).read_text(encoding="utf-8").split("## Left open")[1]
    left, unused = left.split("## Not used in this breakdown")
    assert GAPS[0]["ask"] in left and GAPS[2]["ask"] in left and GAPS[1]["ask"] not in left and GAPS[1]["ask"] in unused


@pytest.mark.slow
def test_framing_stops_only_when_it_cannot_divide_the_work(listed):
    cli, project = listed
    fr = _start(cli)
    manual(cli, project, fr, "frame", None, status="blocked", questions_for_human=GAPS[:1])
    (pd,) = status(cli, fr)["pending_decisions"]
    assert pd["reason"] == "blocked" and "open_questions" not in status(cli, fr)
