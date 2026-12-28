"""Answers are kept and used (change 2026-12-informed-decisions, slice 4; §11.6, §13.1, §13.8; Decision 0254)."""

from __future__ import annotations

import json

import pytest

from baton.engine import check_answers, refuse_bare
from baton.packet import EngineError
from baton.questions import bare, is_offered
from test_backlog import log, text_of
from test_conversation import status
from test_framing_told_first import FIXTURE, _framed, _submit

SITES = FIXTURE["result"]["questions_for_human"][0]
YEARS = FIXTURE["result"]["questions_for_human"][2]
OWN = "Whichever site sold the last three lenses"


def _file(tmp_path, *answers) -> str:
    f = tmp_path / "answers.json"
    f.write_text(json.dumps(list(answers)), encoding="utf-8")
    return str(f)


def _ask(cli, fr) -> dict:
    return next(r for r in cli.run("interactions", "--run", fr, expect=None)["requests"] if r["kind"] == "open_questions")


def _events(project, run) -> list[dict]:
    return [json.loads(x) for x in (project / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()]


# -- the owner's words (criterion 14) ----------------------------------------------


@pytest.mark.not_slow("checks answers in process")
@pytest.mark.parametrize("answer, words, short, refused", [
    ("The camera marketplace only", "Yes.", None, False),  # the recommendation: a yes is enough
    ("both", "Yes, both.", None, False),  # an option, by its id
    (OWN, "Yes.", None, True),
    (OWN, "Yes, that's right", None, True),
    (OWN, "Whichever sold the last few lenses", None, False),
    ("eBay", "eBay only", None, True),  # three words or fewer, whatever they are
    ("eBay", "eBay only", True, False),
    (["camera", "both"], "Yes.", None, False),
    (["camera", "eBay"], "Yes.", None, True),
])
def test_a_bare_yes_is_not_the_owners_words_for_an_answer_nobody_offered(answer, words, short, refused):
    assert bare(SITES, answer, words, short) is refused
    row = {"id": "sites", "answer": answer, "owner_words": words, **({"short": short} if short else {})}
    if refused:
        with pytest.raises(EngineError) as e:
            check_answers([SITES], [row], partial=True)
        assert e.value.code == "answers.words_too_short" and "--short" in str(e.value) and "sites" in str(e.value)
    else:
        assert check_answers([SITES], [row], partial=True) == [row]


@pytest.mark.not_slow("checks answers in process")
def test_the_reply_to_the_read_back_is_kept_beside_the_words():
    row = {"id": "years", "answer": "From the start of this tax year", "owner_words": "Since April, for the taxes", "confirmed": "Yes, exactly."}
    assert check_answers([YEARS], [row], partial=True) == [row]
    with pytest.raises(EngineError) as e:
        check_answers([YEARS], [{**row, "confirmed": True}], partial=True)
    assert e.value.code == "answers.invalid"
    assert is_offered(YEARS, "from now  on") and not is_offered({}, "anything")
    refuse_bare([])


@pytest.mark.slow
def test_every_door_holds_the_words_and_the_page_keeps_what_was_typed(tmp_path):
    cli, project, fr, _ = _framed(tmp_path)
    bad = {"id": "sites", "answer": OWN, "owner_words": "Yes."}
    decide = ("decide", fr, "frame", "answer", "--answers", _file(tmp_path, bad), "--note", "Yes.")
    assert cli.run(*decide, expect=1)["error"] == "answers.words_too_short"
    rid = _ask(cli, fr)["id"]
    f = tmp_path / "a.json"
    f.write_text(json.dumps({"values": {"sites": OWN}, "words": {"sites": "Yes."}}), encoding="utf-8")
    for extra in ((), ("--draft",)):
        assert cli.run("answer", rid, "--file", str(f), "--note", "Yes.", *extra, expect=1)["error"] == "answers.words_too_short"
    free = {"id": "van", "ask": "Do you have a van?", "answer": "A small one", "owner_words": "Yes."}
    assert cli.run("decide", fr, "frame", "answer", "--answers", _file(tmp_path, free), "--note", "Yes.", expect=1)["error"] == "answers.words_too_short"

    f.write_text(json.dumps({"values": {"sites": OWN}, "words": {"sites": "Whichever sold the last few lenses"}, "confirmed": {"sites": "Yes, that."}}), encoding="utf-8")
    kept = cli.run("answer", rid, "--file", str(f), "--note", "Yes, that.", "--draft")["draft"]
    assert kept["confirmed"] == {"sites": "Yes, that."} and kept["words"]["sites"] == "Whichever sold the last few lenses"
    cli.run("answer", rid, "--file", str(f), "--note", "Yes, that.", expect=None)
    row = next(e for e in reversed(_events(project, fr)) if e["type"] == "human_decision")["data"]["answers"][0]
    assert row == {"id": "sites", "answer": OWN, "owner_words": "Whichever sold the last few lenses", "confirmed": "Yes, that."}
    assert 'when read back: "Yes, that."' in cli.run("record", fr, "frame")["record"]

    rid = _ask(cli, fr)["id"]  # written by the owner themselves: what they typed is their words
    f.write_text(json.dumps({"values": {"years": "Last April"}}), encoding="utf-8")
    cli.run("answer", rid, "--file", str(f), "--via", "local_page", expect=None)
    row = next(e for e in reversed(_events(project, fr)) if e["type"] == "human_decision")["data"]["answers"][0]
    assert row["owner_words"] == "Last April"


# -- unused answers (criterion 13) --------------------------------------------------


@pytest.mark.slow
def test_choosing_waits_for_the_owners_word_when_an_answer_went_unused(tmp_path):
    cli, project, fr, _ = _framed(tmp_path)
    taken = {"id": "years", "answer": "From now on", "owner_words": "Yes, that."}
    cli.run("decide", fr, "frame", "answer", "--answers", _file(tmp_path, taken), "--note", "Yes, that.", expect=None)
    choose = ("decide", fr, "frame", "select", "--items", "records", "--note", "The records. Yes.")

    def fields() -> dict:
        (pd,) = status(cli, fr)["pending_decisions"]
        return cli.run("interaction", pd["request_id"])["choices"][0]["answer"]["schema"]["properties"]

    assert "without_answers" not in fields()  # agreeing with the recommendation leaves nothing unused
    other = {"id": "sites", "answer": "both", "owner_words": "Both of them, from the start"}
    cli.run("decide", fr, "frame", "answer", "--answers", _file(tmp_path, other), "--note", "Both.", expect=None)
    out = cli.run(*choose, expect=1)
    assert out["error"] == "frame.answers_unused" and SITES["ask"] in out["message"] and "From now on" not in out["message"]
    assert "reject --note" in out["message"] and "--without-answers" in out["message"]
    assert SITES["ask"] in fields()["without_answers"]["description"]
    (f,) = (project / "docs").glob("*process-plan.md")
    assert "## Not used in this breakdown" in f.read_text(encoding="utf-8")

    # The page's way on is the same yes/no; the plan says which answers were left out, also when it is drawn again.
    (pd,) = status(cli, fr)["pending_decisions"]
    a = tmp_path / "choose.json"
    a.write_text(json.dumps({"choice": "select", "values": {"items": ["records"], "without_answers": True}}), encoding="utf-8")
    cli.run("answer", pd["request_id"], "--file", str(a), "--note", "The records, never mind the sites for now.", expect=None)
    dec = next(e for e in _events(project, fr) if e["type"] == "human_decision" and e["data"]["kind"] == "frame")
    assert dec["data"]["without_answers"] == ["sites"]
    for _ in range(2):
        left = f.read_text(encoding="utf-8").split("## Not used in this breakdown")[1]
        assert f"- {SITES['ask']} both" in left and "chose to go on without them" in left
        cli.run("start", "--from-plan", "capture", expect=None)


@pytest.mark.slow
def test_a_breakdown_redone_with_the_answer_has_none_unused(tmp_path):
    cli, project, fr, _ = _framed(tmp_path)
    cli.run("decide", fr, "frame", "answer", "--answers", _file(tmp_path, {"id": "sites", "answer": "both", "owner_words": "Both, from the start"}),
            "--note", "Both.", expect=None)
    cli.run("decide", fr, "frame", "reject", "--note", "Use what I said about the sites.", expect=None)
    _submit(cli, project, fr, questions_for_human=[])
    sel = cli.run("decide", fr, "frame", "select", "--items", "", "--note", "None for now.")
    assert sel["state"] == "completed" and "without_answers" not in next(
        e for e in _events(project, fr) if e["type"] == "human_decision" and e["data"]["kind"] == "frame")["data"]


@pytest.mark.slow
def test_a_draft_of_answers_is_recorded_before_the_choice(tmp_path):
    """Found in the live review: answers kept as a draft, then the pieces chosen, and the answers gone without a word."""
    cli, project, fr, _ = _framed(tmp_path)
    rid = _ask(cli, fr)["id"]
    f = tmp_path / "a.json"
    f.write_text(json.dumps({"values": {"years": "From now on"}}), encoding="utf-8")
    cli.run("answer", rid, "--file", str(f), "--note", "From now on is fine.", "--draft")
    choose = ("decide", fr, "frame", "select", "--items", "", "--note", "None for now.")
    out = cli.run(*choose, expect=1)
    assert out["error"] == "frame.answers_not_recorded" and YEARS["ask"] in out["message"] and rid in out["message"]
    cli.run("answer", rid, "--file", str(f), "--note", "From now on is fine.", expect=None)
    assert cli.run(*choose)["state"] == "completed"


@pytest.mark.slow
def test_corrected_musts_can_be_given_on_the_request(tmp_path):
    """The request's fields beside the parts are fields of their own, so `answer` and the page can give them."""
    cli, project, fr, _ = _framed(tmp_path)
    (pd,) = status(cli, fr)["pending_decisions"]
    spec = cli.run("interaction", pd["request_id"])["choices"][0]["answer"]
    assert set(spec["schema"]["properties"]) == {"items", "requirements"} and "requirements" not in spec["schema"]["properties"]["items"]
    a = tmp_path / "choose.json"
    a.write_text(json.dumps({"choice": "select", "values": {"items": [], "requirements": ["P4"]}}), encoding="utf-8")
    cli.run("answer", pd["request_id"], "--file", str(a), "--note", "Only the one about selling twice is a must.")
    dec = next(e for e in _events(project, fr) if e["type"] == "human_decision" and e["data"]["kind"] == "frame")
    assert dec["data"]["requirements"] == ["P4"]


# -- discussing a question (criteria 15 and 16) ---------------------------------------


@pytest.mark.slow
def test_discussing_a_question_gives_the_facts_records_it_and_leaves_it_open(tmp_path):
    cli, project, fr, _ = _framed(tmp_path)
    rid = _ask(cli, fr)["id"]
    said = "What does it matter? If listing is its own piece, both. My key is sk-ant-api03-" + "a1B2" * 12
    before = len(_events(project, fr))
    out = cli.run("discuss", rid, "--words", said, "--question", "sites")
    assert out["briefing"]["summary"] == FIXTURE["result"]["summary"]
    assert out["question"]["ask"] == SITES["ask"] and out["question"]["detail"] == SITES["brief"] and out["question"]["options"][0]["pros"]
    points = {d["id"]: d for d in out["determinations"]}
    assert points["listing-alone"]["why"] and set(points) == {"four-pieces", "all-software", "listing-alone", "one-site-first"}
    assert {t["id"]: t["status"] for t in out["turns_on"]} == {"all-software": "proposed", "listing-alone": "proposed", "one-site-first": "proposed"}
    assert set(out["ask"]) == {"project", "process"}
    case = [e for e in log(project) if e["type"] == "process_feedback"][-1]["data"]
    assert case["kind"] == "confusing" and case["request"] == rid and case["text"].startswith(SITES["ask"]) and case["run"] == fr
    assert "What does it matter?" in case["owner_words"] and "sk-ant" not in case["owner_words"]
    assert len(_events(project, fr)) == before and _ask(cli, fr)["id"] == rid  # nothing in the run changed

    whole = cli.run("discuss", rid, "--words", "I don't follow any of this.")
    assert [q["id"] for q in whole["questions"]] == ["sites", "sold-twice", "years"] and len(whole["determinations"]) == 4
    assert cli.run("discuss", rid, "--words", "Eh?", "--question", "van", expect=1)["error"] == "discuss.unknown_question"
    assert cli.run("discuss", rid, expect=1)["error"] == "discuss.no_words"
    assert "For the rest: ask_sme project" in text_of(cli, "discuss", rid, "--words", "Hm?", "--question", "sites")

    # The choice itself can be discussed, and so can work the breakdown started.
    (pd,) = status(cli, fr)["pending_decisions"]
    assert cli.run("discuss", pd["request_id"], "--words", "Which is first?")["determinations"]
