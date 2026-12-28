"""The owner is told what has been worked out before being asked about it (change 2026-12-informed-decisions; Decision 0254).

Slice 1, the situation and the choices travel with the question:

- A packet asks for ``informed`` questions; intake holds each to its reach, its pros and cons and its reasons, with slack on
  the lengths, and holds an older packet only to what it asked for.
- A result's ``summary`` and ``determinations`` are recorded, and required only where the step says so.
- A request that rests on a worker's output carries a ``briefing`` built from the record; one Baton builds has none.
- What was worked out stays proposed until the owner chooses, approves or answers, whichever covers it.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baton import briefing, engine, interactions, labels, models, packet as packet_mod, worker_runner
from baton.models import WorkerProfile
from baton.questions import is_recommendation
from baton.recipe import load_recipe
from baton.store import Store

from conftest import ROOT
from runkit import OBJ, WRITER, Clock, make_recipe, start, write_result

pytestmark = pytest.mark.not_slow("in-process runs and file reads, each under 1 s")

MODEL = WorkerProfile(adapter="command", vendor="acme", command="true", capabilities=["structured_output"], tier="strong")
SUMMARY = "Two pieces: listing and shipping. Listing is a piece of its own."
ALONE = {"id": "listing-alone", "what": "Listing is a piece of its own", "why": "It changes whenever a site changes", "about": ["listing"],
         "change_later": {"how": "costly", "why": "The pieces would be divided again"}}
ONCE = {"id": "built-once", "what": "Each piece is built once", "why": "Nothing repeats", "about": []}
SITES = {"id": "sites", "ask": "Which sites should listing cover first?", "why": "Sets how much is built first", "brief": "It decides what the first version does.",
         "about": ["listing"], "decides": "first_version", "change_later": {"how": "easy", "why": "Another site is added work"},
         "best_guess": "eBay only", "why_recommended": "You described it in detail", "settles": ["listing-alone"],
         "options": [{"id": "ebay", "label": "eBay only", "means": "One site.", "pros": ["Usable soonest"], "cons": ["Other sites by hand"]},
                     {"id": "both", "label": "eBay and Marketplace", "means": "Two sites.", "pros": ["Less typing"], "cons": ["Longer"]}]}


@pytest.fixture
def store(tmp_path: Path):
    with Store(tmp_path / "project", clock=Clock()) as s:
        yield s


def recipe(tmp_path: Path, **work):
    gates = work.pop("gates", [{"type": "schema"}])
    return make_recipe(tmp_path / "toy", [
        {"id": "work", "output_schema": "schemas/out.json", "gates": gates, **work},
        {"id": "after", "depends_on": ["work"], "output_schema": "schemas/out.json", "gates": [{"type": "human", "prompt": "All right?"}]}],
        schemas={"out.json": OBJ})


def submit(ctx, step="work", output=None, **result):
    p = engine.begin_attempt(ctx, step, "owner", WRITER)
    write_result(p, output if output is not None else {}, **result)
    return p, engine.submit(ctx, step)


def problems(*questions, determinations=(ALONE, ONCE), parts=None):
    return models.informed_problems(models.normalize_questions(list(questions)), list(determinations), parts)


# -- what a question carries -------------------------------------------------------


def test_a_question_with_its_reach_and_its_choices_passes():
    assert problems(SITES) == []
    assert problems(SITES, parts=["listing", "shipping"]) == []


@pytest.mark.parametrize("change, says", [
    ({"about": None}, "`about` is required"),
    ({"decides": None}, "`decides` is required"),
    ({"change_later": None}, "`change_later` is required"),
    ({"why_recommended": None}, "`why_recommended` is required"),
    ({"best_guess": "Whatever sells"}, "must be the label of one of its options"),
    ({"options": [], "best_guess": "eBay"}, "`gives_up` is required"),
    ({"settles": ["nothing"]}, "`settles` names nothing"),
    ({"best_guess": None}, "gives it as its `best_guess`"),
    ({"options": [{**SITES["options"][0], "cons": []}, SITES["options"][1]]}, "option ebay needs one to 3 `cons`"),
    ({"options": [{**SITES["options"][0], "pros": ["a"] * 4}, SITES["options"][1]]}, "option ebay needs one to 3 `pros`"),
])
def test_a_question_that_leaves_something_out_is_refused(change, says):
    q = {k: v for k, v in {**SITES, **change}.items() if v is not None}
    assert any(says in p for p in problems(q)), problems(q)


def test_about_names_the_results_own_parts():
    assert problems({**SITES, "about": ["selling"]}, parts=["listing"]) == [
        "questions_for_human sites: `about` names selling; use the ids of your parts (listing), or [] for the whole goal"]


def test_a_little_over_a_limit_is_let_through_and_far_over_is_not():
    def with_pro(n):
        return {**SITES, "options": [{**SITES["options"][0], "pros": [" ".join(["word"] * n)]}, SITES["options"][1]]}

    assert problems(with_pro(22)) == []
    assert problems(with_pro(23)) == ["questions_for_human sites: a `pros` entry of option ebay is 23 words; keep it to 15"]


def test_a_recommendation_given_by_its_options_id_is_read_as_its_label():
    qs = models.normalize_questions([{**SITES, "best_guess": "EBAY"}, {**SITES, "id": "x", "best_guess": "ebay ONLY"}])
    models.name_the_recommended_option(qs)
    assert [q["best_guess"] for q in qs] == ["eBay only", "eBay only"]


def test_determinations_have_unique_ids_and_limits():
    long = {**ONCE, "what": " ".join(["word"] * 40)}
    out = models.determination_problems(" ".join(["word"] * 70), [ALONE, ALONE, long])
    assert out[0] == "summary is 70 words; keep it to 45" and "ids are not unique: listing-alone" in out[1] and "`what` is 40 words" in out[2]
    assert "keep the 12 that matter most" in models.determination_problems(None, [{**ONCE, "id": str(n)} for n in range(13)])[0]


# -- the packet and intake ---------------------------------------------------------


def test_intake_holds_a_question_to_what_its_packet_asked(store, tmp_path, monkeypatch):
    ctx = start(store, recipe(tmp_path), {})
    bare = {k: SITES[k] for k in ("id", "ask", "why", "brief")}
    p, out = submit(ctx, status="blocked", questions_for_human=[bare])
    assert p.manifest["questions"] == "informed" and out.outcome == "retry" and any("`about` is required" in r for r in out.reasons)
    monkeypatch.setattr(packet_mod, "INFORMED", models.LAYERED)  # an attempt dispatched before Decision 0254
    p, out = submit(ctx, status="blocked", questions_for_human=[bare])
    assert p.manifest["questions"] == "layered" and out.outcome == "escalated"
    (pend,) = engine.pending_decisions(ctx)
    req = interactions.build(None, ctx, pend)
    assert req["briefing"] is None and req["hints"]["fields"]["sites"] == {"detail": bare["brief"]}  # none given, and it says so


def test_a_step_that_requires_determinations_is_held_to_them_unless_a_person_does_it(store, tmp_path):
    ctx = start(store, recipe(tmp_path, determinations="required"), {})
    p = engine.begin_attempt(ctx, "work", "acme", MODEL)
    assert p.manifest["determinations"] == "required" and "**Both are required here.**" in (p.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    write_result(p, {}, summary="", determinations=[])
    out = engine.submit(ctx, "work")
    assert out.outcome == "retry" and [r.split(" is required")[0] for r in out.reasons] == ["summary", "determinations"]
    p = engine.begin_attempt(ctx, "work", "owner", WRITER)
    assert "determinations" not in p.manifest


def test_the_api_runner_asks_for_the_same():
    assert worker_runner.QUESTION_SCHEMA["required"] == ["id", "ask", "why", "brief", "about", "decides", "change_later"]
    assert set(models.Question.model_fields) == set(worker_runner.QUESTION_SCHEMA["properties"])
    assert set(models.QuestionOption.model_fields) == set(worker_runner.QUESTION_SCHEMA["properties"]["options"]["items"]["properties"])
    assert set(models.Determination.model_fields) == set(worker_runner.DETERMINATION_SCHEMA["properties"])


# -- the briefing ------------------------------------------------------------------


def _open(ctx):
    from baton.questions import open_questions

    (entry,) = open_questions(ctx.recipe, ctx.log.events())
    return interactions.build_open_questions(ctx, entry)


def test_an_open_question_comes_with_what_it_rests_on_and_its_reach(store, tmp_path):
    ctx = start(store, recipe(tmp_path), {})
    submit(ctx, summary=SUMMARY, determinations=[ALONE, ONCE], questions_for_human=[SITES])
    req = _open(ctx)
    b = req["briefing"]
    assert b["where"] == labels.where("open_questions") and b["summary"] == SUMMARY
    assert [(d["id"], d["status"]) for d in b["worked_out"]] == [("listing-alone", "proposed"), ("built-once", "proposed")]
    assert b["standing"] == {"decided": [], "proposed": [ALONE["what"], ONCE["what"]]}
    h = req["hints"]["fields"]["sites"]
    assert (h["about"], h["decides"], h["change_later"]["how"], h["why_recommended"]) == (["listing"], "first_version", "easy", "You described it in detail")
    assert h["options"][0] == SITES["options"][0]
    text = interactions.answer_template(req)
    assert "# " + SUMMARY in text or SUMMARY in text
    assert "About: listing" in text and "Decides: the first version" in text and "+ Usable soonest" in text and "- Other sites by hand" in text
    import jsonschema

    jsonschema.validate(req, interactions.json_schema())


def test_a_blocked_step_says_what_it_worked_out_before_it_asks(store, tmp_path):
    ctx = start(store, recipe(tmp_path), {})
    submit(ctx, status="blocked", determinations=[ONCE], questions_for_human=[{**SITES, "settles": []}])
    (pend,) = engine.pending_decisions(ctx)
    b = interactions.build(None, ctx, pend)["briefing"]
    assert b["where"] == labels.where("blocked") and b["summary"] == "Each piece is built once."  # no summary given: its first points


def test_a_rejected_results_determinations_are_not_told(store, tmp_path):
    ctx = start(store, recipe(tmp_path), {})
    submit(ctx, summary=SUMMARY, determinations=[ALONE, ALONE])
    assert briefing.determinations(ctx) == [] and "summary" not in ctx.record().last("result_submitted", "work").data


def test_where_things_stand_is_fifteen_words_at_most():
    kinds = {**dict.fromkeys(briefing.KINDS[:4]), "breakdown": 0, "proposals": 0}
    assert all(0 < len(labels.where(k).split()) <= 15 for k in kinds)
    assert models.SUMMARY_WORDS + 15 == 60


# -- proposed or decided (item 12) ---------------------------------------------------


def _statuses(ctx):
    return {d["id"]: d["status"] for d in briefing.determinations(ctx)}


@pytest.mark.parametrize("answer, status", [("eBay only", "decided"), ("ebay", "decided"), ("Any site, by configuration", "decided_otherwise")])
def test_an_answer_decides_what_its_question_settles(store, tmp_path, answer, status):
    ctx = start(store, recipe(tmp_path), {})
    submit(ctx, determinations=[ALONE, ONCE], questions_for_human=[SITES])
    assert _statuses(ctx) == {"listing-alone": "proposed", "built-once": "proposed"}
    engine.decide(ctx, "work", "answer", "That one, yes.", answers=[{"id": "sites", "answer": answer, "owner_words": "That one, please, yes."}])
    assert _statuses(ctx) == {"listing-alone": status, "built-once": "proposed"}


def test_an_approval_decides_what_it_showed_and_a_rejection_nothing(store, tmp_path):
    ctx = start(store, recipe(tmp_path), {})
    submit(ctx, determinations=[ONCE])
    mine = {**ALONE, "about": []}
    submit(ctx, "after", summary="Listing done.", determinations=[mine])
    (pend,) = engine.pending_decisions(ctx)
    b = interactions.build(None, ctx, pend)["briefing"]
    assert b["where"] == labels.where("gate") and [d["id"] for d in b["worked_out"]] == ["built-once", "listing-alone"]  # and what came before
    engine.decide(ctx, "after", "reject", "Not yet, shorten it.")
    assert "shown" not in [e for e in ctx.log.events() if e.type == "human_decision"][-1].data
    submit(ctx, "after", determinations=[mine])
    assert set(_statuses(ctx).values()) == {"proposed"}
    engine.decide(ctx, "after", "approve", "Looks right.")
    assert [x["id"] for x in [e for e in ctx.log.events() if e.type == "human_decision"][-1].data["shown"]] == ["built-once", "listing-alone"]
    assert set(_statuses(ctx).values()) == {"decided"}


def test_the_recommendation_is_known_however_it_is_given():
    assert is_recommendation(SITES, "EBAY  only") and is_recommendation(SITES, "ebay") and is_recommendation(SITES, ["eBay only"])
    assert not is_recommendation(SITES, "eBay and Marketplace") and not is_recommendation(SITES, ["ebay", "both"])
    assert not is_recommendation({"id": "q", "options": []}, "anything")


# -- the skill does not grow (criterion 17) -------------------------------------------


def test_the_directors_skill_is_no_larger_than_before_the_change():
    assert len((ROOT / "skills" / "baton-director" / "SKILL.md").read_bytes()) <= 62134
