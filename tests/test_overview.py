"""The project's shape, at the depth the owner wants (change 2026-12-informed-decisions, slice 3; §13.1, §11.6; Decision 0254)."""

from __future__ import annotations

import copy
import json

import pytest

from baton import overview
from baton.packet import EngineError
from projectkit import git
from test_backlog import text_of
from test_conversation import before_7, frame_output, fresh, manual, status
from test_framing_told_first import FIXTURE, _framed, _submit



def _goal(n: int = 4, state: str = "proposed", **changes) -> dict:
    pieces = [{"ref": f"r_1/p{i}", "id": f"p{i}", "label": f"Piece number {i} of them", "description": "Something.", "standing": "proposed"} for i in range(n)]
    points = [{"id": f"d{i}", "what": f"Point {i} is " + "long " * 15 + "text", "why": "Because", "about": [], "parts": [], "status": s}
              for i, s in enumerate(("proposed", "decided", "proposed", "decided_otherwise", "decided", "proposed"))]
    asked = [{"id": f"q{i}", "ask": f"Question {i} about a thing that is " + "very " * 10 + "long?", "why": "", "about": [], "parts": [], "settles": []} for i in range(5)]
    return {"run": "r_1", "goal": "Sell cameras with less paperwork.", "worked_out_yet": True, "state": state, "pieces": pieces, "worked_out": points, "questions": asked, **changes}


def _data(*goals, other=(), waiting=(), n: int = 0) -> dict:
    return {"goals": list(goals), "other_work": list(other), "waiting": list(waiting), "list_open": n}


# -- the summary's limit ----------------------------------------------------------


@pytest.mark.not_slow("renders in process")
def test_twelve_pieces_fit_and_whole_entries_are_left_out_never_cut():
    waiting = [{"request": "x", "title": "Which parts to start", "run": "r_1", "kind": "frame"}]
    data = _data(_goal(12), _goal(3, state="chosen"), other=[{"run": "r_9", "title": "A sign for the van", "standing": "under_way", "worked_out": []}], waiting=waiting, n=7)
    text = overview.summary_text(data)
    assert overview.words(text) <= 150
    assert text.startswith("Goal: Sell cameras with less paperwork.\nI've worked out a proposed breakdown. Nothing is decided or started.\nPieces: Piece number 0 of them (proposed); ")
    assert "Waiting for you: Which parts to start." in text and "Your list has 7 open items." in text
    line = next(x for x in text.splitlines() if x.startswith("Pieces: "))
    shown = line.count("(proposed)")
    assert shown >= 3 and line.endswith(f"; and {12 - shown} more.")
    assert "Only proposed: Point 0 is" in text  # what holds is told, whole
    for kept in (e for e in text.replace("\n", "; ").split("; ") if "Point" in e):
        assert kept.rstrip(".").endswith("text")


@pytest.mark.not_slow("renders in process")
@pytest.mark.parametrize("n", [0, 1, 12, 60])
def test_the_limit_holds_whatever_the_record_says(n):
    long = _goal(n, goal="A goal " + "that goes on " * 60, state="chosen")
    text = overview.summary_text(_data(long, *[_goal(2, state="chosen", goal=f"Goal {i}.") for i in range(9)], n=1,
                                       waiting=[{"request": "x", "title": "Your approval " * 10, "run": "r", "kind": "gate"}] * 30))
    assert overview.words(text) <= 150 and "it is long; ask for the full overview." in text


@pytest.mark.not_slow("renders in process")
def test_a_goal_is_shortened_to_a_whole_sentence_and_one_set_aside_says_so():
    g = _goal(1, state="set_aside", goal="Sell cameras. " + "More about it " * 30)
    text = overview.summary_text(_data(g))
    assert text.startswith("Goal: Sell cameras.\nThis breakdown was set aside.")


@pytest.mark.not_slow("resolves names in process")
def test_a_piece_is_found_by_name_id_or_run_and_two_of_a_name_are_not_guessed():
    a, b, old = _goal(2), _goal(2, state="chosen"), _goal(2, state="set_aside")
    for g, r in ((a, "r_1"), (b, "r_2"), (old, "r_3")):
        for p in g["pieces"]:
            p["ref"] = f"{r}/{p['id']}"
    a["pieces"][0]["run"] = "r_7"
    for name in ("Piece  number 0 of THEM", "p0", "r_1/p0", "r_7"):
        assert overview.find_piece(_data(a, old), name)[1]["ref"] == "r_1/p0"
    assert overview.find_piece(_data(old), "p0")[1]["ref"] == "r_3/p0"  # only when no other is meant
    with pytest.raises(EngineError) as e:
        overview.find_piece(_data(a, b), "p1")
    assert e.value.code == "overview.ambiguous_piece" and "r_1/p1, r_2/p1" in str(e.value)
    with pytest.raises(EngineError) as e:
        overview.find_piece(_data(a), "Painting")
    assert e.value.code == "overview.unknown_piece" and "Piece number 1 of them" in str(e.value)


# -- the view, from the first breakdown on ------------------------------------------


@pytest.mark.slow
def test_the_shape_from_nothing_to_pieces_under_way(tmp_path):
    cli, project = fresh(tmp_path)
    cli.run("backlog", "add", "Take card payments")
    assert text_of(cli, "overview").strip() == "Nothing has been worked out yet.\nYour list has 1 open item."
    cli, project, fr, _ = _framed(tmp_path / "b")
    out = cli.run("overview")
    (g,) = out["goals"]
    assert g["state"] == "proposed" and [p["standing"] for p in g["pieces"]] == ["proposed"] * 4 and overview.words(out["text"]) <= 150
    assert "There would be four pieces of work" in out["text"].split("Only proposed: ")[1] and "Decided" not in out["text"]
    one = cli.run("overview", "listing")
    assert one["piece"]["produces"] == "Software, built once" and [d["id"] for d in one["worked_out"]] == ["all-software", "listing-alone", "one-site-first"]
    assert "It will settle itself:\n- Which selling sites let outside software post a listing?" in one["text"]
    assert "Which selling sites should listing cover first? (about Listing) Not answered." in one["text"]
    full = cli.run("overview", "--full")["text"]
    assert all(d["why"] in full for d in FIXTURE["result"]["determinations"]) and "Item records: proposed. Produces: Software, built once." in full

    sel = cli.run("decide", fr, "frame", "select", "--items", "records,listing", "--note", "Records and listing. Yes.")
    out = cli.run("overview")
    standing = {p["id"]: p["standing"] for p in out["goals"][0]["pieces"]}
    assert standing == {"records": "under_way", "listing": "under_way", "capture": "for_later", "accounts": "for_later"}
    assert "Item records (first look under way)" in out["text"] and "Decided: There would be four pieces of work" in out["text"]
    run = next(r["run"] for r in sel["runs"] if r["part"] == "listing")
    assert cli.run("overview", run)["piece"]["position"]["done"] == 0
    cli.run("abandon", run, "--reason", "Not now.", expect=None)
    assert next(p for p in cli.run("overview")["goals"][0]["pieces"] if p["id"] == "listing")["standing"] == "set_aside"


# -- the plan's file while it is proposed -------------------------------------------


def _plans(project) -> list:
    return sorted((project / "docs").glob("*process-plan.md")) if (project / "docs").is_dir() else []


def _events(project, run) -> list[dict]:
    return [json.loads(x) for x in (project / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()]


@pytest.mark.slow
def test_the_plan_is_a_file_while_proposed_and_no_work_can_build_on_it(tmp_path):
    cli, project, fr, _ = _framed(tmp_path)
    (f,) = _plans(project)
    rel = f.relative_to(project).as_posix()
    text = f.read_text(encoding="utf-8")
    assert "**Proposed: nothing here is decided or started.**" in text and "- **Status:** proposed" in text and "for later" not in text
    assert "- There would be four pieces of work (proposed). Each one is useful by itself, and only the records have to come first." in text
    assert "## Left open" in text and git(project, "status", "--porcelain").strip() == ""
    st = cli("frame", "--note", "x", expect=None).payload
    assert st["proposed_plan"] == {"path": rel} and f"proposed plan: {rel}" in text_of(cli, "frame")
    assert rel not in [d["path"] for d in cli.run("documents")["documents"]]
    assert cli.run("attest", rel, "--note", "It's fine.", expect=1)["error"] == "attest.proposed_plan"
    assert not [e for e in _events(project, fr) if e["type"] == "artifact_published"]

    # An answer changes the file; a redone breakdown rewrites it.
    ans = tmp_path / "a.json"
    ans.write_text(json.dumps([{"id": "sites", "answer": "The camera marketplace only", "owner_words": "Just that one to begin with."}]), encoding="utf-8")
    cli.run("decide", fr, "frame", "answer", "--answers", str(ans), "--note", "Just that one to begin with.", expect=None)
    text = f.read_text(encoding="utf-8")
    assert "Which selling sites should listing cover first?" not in text and "- Listing would start with one selling site (decided)." in text
    cli.run("decide", fr, "frame", "reject", "--note", "Leave the accounts out.", expect=None)
    out = copy.deepcopy(FIXTURE["result"]["output"])
    out["parts"][3]["label"] = "Money"
    assert _submit(cli, project, fr, output=out)["outcome"] == "needs_human"
    assert "## Money" in f.read_text(encoding="utf-8")

    # The choice publishes over it without asking.
    sel = cli.run("decide", fr, "frame", "select", "--items", "", "--note", "None for now.")
    text = f.read_text(encoding="utf-8")
    assert sel["state"] == "completed" and sel["plan"] == rel and "Proposed: nothing" not in text and "- **Status:** for later" in text
    assert rel in [d["path"] for d in cli.run("documents")["documents"]] and cli.run("check")["ok"]
    cli.run("start", "--from-plan", "records", expect=None)  # drawn again, with nothing lost
    later = f.read_text(encoding="utf-8")
    assert "- **Status:** started (fit-check" in later and later.split("## ")[1] == text.split("## ")[1] and "What was worked out" in later


@pytest.mark.slow
def test_a_plan_set_aside_says_so_and_the_next_breakdown_may_take_its_place(tmp_path):
    cli, project, fr, _ = _framed(tmp_path)
    (f,) = _plans(project)
    cli.run("abandon", fr, "--reason", "Not this year.", expect=None)
    assert "**Set aside: this breakdown was not taken further.**" in f.read_text(encoding="utf-8") and git(project, "status", "--porcelain").strip() == ""
    again = cli.run("frame", "--note", FIXTURE["words"])["framing"]
    _submit(cli, project, again)
    assert "**Proposed: nothing here" in f.read_text(encoding="utf-8") and cli.run("check")["ok"]
    goals = cli.run("overview")["goals"]
    assert [(g["run"], g["state"]) for g in goals] == [(again, "proposed"), (fr, "set_aside")]


@pytest.mark.slow
def test_a_file_the_owner_edited_is_left_alone_until_they_choose(tmp_path):
    cli, project, fr, _ = _framed(tmp_path)
    (f,) = _plans(project)
    f.write_text("My own notes.\n", encoding="utf-8")
    cli.run("decide", fr, "frame", "reject", "--note", "Again.", expect=None)
    _submit(cli, project, fr)
    assert f.read_text(encoding="utf-8") == "My own notes.\n"
    st = cli("frame", "--note", "x", expect=None).payload
    assert "not_written" in st["proposed_plan"] and len(st["pending_decisions"]) == 1  # said, and no question of its own
    sel = cli("decide", fr, "frame", "select", "--items", "", "--note", "None for now.", expect=None).payload
    assert sel["state"] == "active" and any(str(p["ref"]).startswith("publish:") for p in status(cli, fr)["pending_decisions"])


@pytest.mark.slow
def test_a_run_on_an_earlier_version_writes_its_plan_at_the_choice(tmp_path, monkeypatch):
    from baton import frame

    cli, project = fresh(tmp_path)
    monkeypatch.setattr(frame, "FRAME_RECIPE", "baton-frame@6")
    fr = cli.run("frame", "--note", "Sell lemonade.")["framing"]
    assert manual(cli, project, fr, "frame", before_7(frame_output()))["outcome"] == "needs_human" and _plans(project) == []
    g = cli.run("overview")["goals"][0]
    assert g["worked_out"] == [] and [p["standing"] for p in g["pieces"]] == ["proposed"] * 4  # it still has a shape


# -- news -------------------------------------------------------------------------


@pytest.mark.slow
def test_news_is_what_changed_since_the_owner_last_decided(tmp_path):
    cli, project, fr, out = _framed(tmp_path)
    given = FIXTURE["result"]["determinations"]
    assert [n["what"] for n in out["news"]] == [d["what"] for d in given] and out["news"][2]["about"] == ["Listing"]
    assert status(cli, fr)["news"] == out["news"] == cli("board", expect=None).payload["news"]
    cli.run("decide", fr, "frame", "reject", "--note", "Think about the sites again.", expect=None)
    assert "news" not in status(cli, fr)
    changed = copy.deepcopy(given)
    changed[3]["what"] = "Listing would start with two selling sites"
    redone = _submit(cli, project, fr, determinations=[*changed, {"id": "new", "what": "Shipping stays by hand", "why": "You didn't mention it", "about": []}])
    assert [(n["what"], n.get("was")) for n in redone["news"]] == [
        ("Listing would start with two selling sites", "Listing would start with one selling site"), ("Shipping stays by hand", None)]
    cli.run("decide", fr, "frame", "select", "--items", "", "--note", "None for now.")
    assert "news" not in cli.run("board")
