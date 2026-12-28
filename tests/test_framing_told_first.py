"""The owner hears the breakdown before its first question (change 2026-12-informed-decisions, slice 2; §11.6; Decision 0254).

``fixtures/resale/framing.json`` is the conversation the change starts from, with fictional details. Every request on its
way to the owner says what has been worked out, and every question its reach and what speaks for and against each choice."""

from __future__ import annotations

import copy
import json

import pytest

from baton import frame, labels, models
from baton.project import builtin_recipe
from conftest import ROOT
from projectkit import packet_dir, write_result
from test_backlog import text_of
from test_conversation import fresh, status

FIXTURE = json.loads((ROOT / "tests" / "fixtures" / "resale" / "framing.json").read_text(encoding="utf-8"))


def _parts() -> dict:
    return copy.deepcopy(FIXTURE["result"]["output"])


def _framed(tmp_path, **changes):
    cli, project = fresh(tmp_path)
    for w in FIXTURE["items"]:
        cli.run("backlog", "add", w)
    fr = cli.run("frame", "--note", FIXTURE["words"])["framing"]
    return cli, project, fr, _submit(cli, project, fr, **changes)


def _submit(cli, project, fr, **changes):
    d = cli.run("dispatch", fr, "frame", "--worker", "owner")
    result = {**copy.deepcopy(FIXTURE["result"]), **changes}
    write_result(packet_dir(project, fr, "frame", d["attempt"]), result.pop("output"), **result)
    return cli("submit", fr, "frame", expect=None).payload


# -- the recipe -------------------------------------------------------------------


@pytest.mark.not_slow("loads built-in recipes in process")
def test_only_the_new_version_must_say_what_it_worked_out():
    assert frame.FRAME_RECIPE == "baton-frame@7"
    new, old = builtin_recipe("baton-frame@7"), builtin_recipe("baton-frame@6")
    assert new.recipe.steps[0].determinations == "required" and old.recipe.steps[0].determinations is None
    items = {v: r.schemas["schemas/frame.json"]["properties"]["parts"]["items"] for v, r in (("new", new), ("old", old))}
    assert "produces" in items["new"]["required"] and not {"produces", "will_settle"} & set(items["old"]["properties"])
    assert all(labels.produces(k) for k in items["new"]["properties"]["produces"]["enum"])


@pytest.mark.not_slow("checks a fixture in process")
def test_the_fixture_is_what_a_worker_may_return():
    r = FIXTURE["result"]
    ids = [p["id"] for p in r["output"]["parts"]]
    assert models.informed_problems(models.normalize_questions(r["questions_for_human"]), r["determinations"], ids) == []
    assert models.determination_problems(r["summary"], r["determinations"]) == [] and frame.proposal_errors(r["output"]) == []


@pytest.mark.not_slow("checks a fixture in process")
def test_a_question_left_to_a_piece_is_in_its_proposal_and_not_asked():
    out, asked = _parts(), FIXTURE["result"]["questions_for_human"]
    assert frame.settle_errors(out, asked) == []
    ask = out["parts"][2]["will_settle"][0]["ask"]
    assert frame.settle_errors(out, [*asked, {"id": "x", "ask": ask.upper()}])[0].startswith("part listing will settle a question that is also asked")
    out["parts"][2]["proposal"] = {"recipe": "x", "inputs": {"title": "Listing", "notes": [{"q": f"First:  {ask}"}]}}  # anywhere in the inputs
    assert frame.settle_errors(out, asked) == []
    out["parts"][2]["proposal"] = {"fit_check": {"idea": "List items for sale."}}
    (miss,) = frame.settle_errors(out, asked)
    assert ask in miss and "word for word" in miss


# -- the conversation -------------------------------------------------------------


@pytest.mark.slow
def test_each_request_on_the_way_says_where_things_stand_and_what_each_choice_costs(tmp_path):
    cli, project, fr, out = _framed(tmp_path)
    assert out["outcome"] == "needs_human", out
    r = FIXTURE["result"]
    reqs = {q["kind"]: cli.run("interaction", q["id"]) for q in cli.run("interactions", "--run", fr, expect=None)["requests"]}
    assert set(reqs) == {"open_questions", "frame"}
    choice, asked = reqs["frame"], reqs["open_questions"]
    assert choice["first"] == [asked["id"]]  # the questions before the choice
    (listed,) = status(cli, fr)["pending_decisions"]  # and where a Director may stop reading
    assert [q.get("first") for q in cli.run("interactions", "--run", fr, expect=None)["requests"] if q["kind"] == "frame"] == [[asked["id"]]]
    assert listed["first"] == [asked["id"]] and listed["before_choosing"].startswith("Not yet:") and listed["request_id"] == choice["id"]
    for req in (choice, asked):
        b = req["briefing"]
        assert b["where"] == "I've worked out a proposed breakdown. Nothing is decided or started." and b["summary"] == r["summary"]
        assert len(f"{b['where']} {b['summary']}".split()) <= 60
        assert {d["status"] for d in b["worked_out"]} == {"proposed"} and b["standing"]["decided"] == []
        assert next(d for d in b["worked_out"] if d["id"] == "listing-alone")["about"] == ["Listing"]
    for q in r["questions_for_human"]:
        h = asked["hints"]["fields"][q["id"]]
        assert h["about"] and set(h["about"]) <= {p["label"] for p in r["output"]["parts"]} and h["decides"] and h["change_later"]
        assert h["why_recommended"] and (h.get("gives_up") or all(o["pros"] and o["cons"] for o in h["options"]))
    tables = {c["id"]: c["rows"] for c in choice["context"] if c["kind"] == "table"}
    assert [x[:2] for x in tables["pieces"]] == [[p["label"], "Software, built once"] for p in r["output"]["parts"]]
    settle = r["output"]["parts"][2]["will_settle"][0]
    assert tables["will_settle"] == [[settle["ask"], "Listing", settle["why"]]]
    nxt = cli("frame", "--note", "x", expect=None).payload["next"]
    assert nxt.index("worked out") < nxt.index("open questions") < nxt.index("let them choose")
    assert "produces software" in text_of(cli, "frame")

    sel = cli.run("decide", fr, "frame", "select", "--items", "records,listing", "--note", "Records and listing. Yes.")
    plan = (project / sel["plan"]).read_text(encoding="utf-8")
    assert plan.count("- **Produces:** Software, built once") == 4
    assert f"- **Will settle itself:**\n  - {settle['ask']} {settle['why']}\n" in plan
    run = next(x["run"] for x in sel["runs"] if x["part"] == "listing")
    d = cli.run("dispatch", run, "describe", "--worker", "owner")
    assert settle["ask"] in "".join(f.read_text(encoding="utf-8") for f in packet_dir(project, run, "describe", d["attempt"]).rglob("*") if f.is_file())


@pytest.mark.slow
def test_a_breakdown_that_loses_a_question_is_sent_back_and_one_with_none_asks_nothing_first(tmp_path):
    lost = _parts()
    lost["parts"][2]["proposal"]["fit_check"]["idea"] = "List each item for sale."
    cli, project, fr, out = _framed(tmp_path, output=lost)
    assert out["outcome"] == "retry" and "does not hold the question it will settle" in " ".join(out["reasons"])
    assert _submit(cli, project, fr, questions_for_human=[])["outcome"] == "needs_human"
    (pd,) = status(cli, fr)["pending_decisions"]
    req = cli.run("interaction", pd["request_id"])
    assert "first" not in req and req["briefing"]["worked_out"] and "open questions" not in cli("frame", "--note", "x", expect=None).payload["next"]
