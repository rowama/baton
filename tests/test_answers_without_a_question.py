"""The owner's answers to a step that asked nothing (§13.1, §7.1; Decisions 0184, 0194).

Change 2026-12-answers-without-a-question, slice 1. In run r_20261119_ee96 (recipe-builder@7) the design guessed six
choices without asking, the audit flagged them (F33), the loop was below its limit and the next design was simply
ready: the owner's seven answers had nowhere to go. ``decide <run> <step|instance> answer`` now records them for a step
whose attempt has not started, each with the question it answers, and they reach that step and its review.
"""

from __future__ import annotations

import pytest

from baton import engine

from runkit import informed, write_result
from test_groups import HIGH, begin, ids, run_step, start_run, store  # noqa: F401 (store is a fixture)
from test_loop_rounds import DOC1, loop_recipe

ANSWERS = [
    {"id": "I-HOLD", "ask": "When a step back to beta is refused, which version comes next?", "answer": "1.2.1-beta.1",
     "owner_words": "1.2.1-beta.1, as I said before."},
    {"id": "F35", "ask": "Who writes the tests first?", "answer": "someone other than the coder",
     "owner_words": "Not the coder. Yes, confirmed."},
]


def _round_one_failed(store, tmp_path):
    """i1 design passes without questions, the audit fails it: i2/design is ready and nothing is pending."""
    ctx = start_run(store, loop_recipe(tmp_path / "r"))
    inst = ids(ctx, "shape")[0]
    base = f"shape/{inst}"
    run_step(ctx, f"{base}/i1/outline", {"o": 1})
    p = begin(ctx, f"{base}/i1/design")
    write_result(p, {"stages": ["S1"]}, artifacts={"design_doc": ("design.md", DOC1)})
    engine.submit(ctx, f"{base}/i1/design")
    run_step(ctx, f"{base}/i1/audit", HIGH)
    assert ctx.log.state().step(f"{base}/i2/design").state == "ready"
    return ctx, base


def _answers_recorded(ctx):
    return [e for e in ctx.log.events() if e.type == "human_decision" and e.data.get("kind") == "answers"]


@pytest.mark.parametrize("by_instance", [False, True])
def test_answers_to_a_ready_step_that_asked_nothing_reach_it_and_its_review(store, tmp_path, by_instance):
    ctx, base = _round_one_failed(store, tmp_path)
    ref = base if by_instance else f"{base}/i2/design"
    out = engine.decide(ctx, ref, "answer", "Here are my answers to the seven choices.", answers=ANSWERS)
    assert out.outcome == "recorded" and out.step_path == f"{base}/i2/design"
    (ev,) = _answers_recorded(ctx)
    assert ev.step_path == f"{base}/i2/design" and ev.attempt is None
    assert ev.data["decision"] == "recorded" and ev.data["decision_id"] == f"d{ev.seq}"
    assert ev.data["answers"] == ANSWERS and ev.data["note"] == "Here are my answers to the seven choices."
    assert ctx.log.state().step(f"{base}/i2/design").state == "ready"  # no step's state changes

    p = begin(ctx, f"{base}/i2/design")
    (earlier,) = p.manifest["prior_feedback"]["answers_earlier"]
    assert earlier["step"] == f"{base}/i2/design" and earlier["attempt"] is None and earlier["answers"] == ANSWERS
    text = (p.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "given before its attempt" in text and "attempt None" not in text
    assert "asked: When a step back to beta is refused, which version comes next?: 1.2.1-beta.1" in text

    write_result(p, {"stages": ["S1", "S2"]}, artifacts={"design_doc": ("design.md", DOC1)})
    engine.submit(ctx, f"{base}/i2/design")
    pa = begin(ctx, f"{base}/i2/audit")  # the review does not fail what the owner chose
    assert [a["id"] for e in pa.manifest["prior_feedback"]["answers_earlier"] for a in e["answers"]] == ["I-HOLD", "F35"]
    assert "Who writes the tests first?" in (pa.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")

    # A later round still carries them.
    write_result(pa, HIGH)
    engine.submit(ctx, f"{base}/i2/audit")
    p3 = begin(ctx, f"{base}/i3/design")
    assert any(a["id"] == "F35" for e in p3.manifest["prior_feedback"]["answers_earlier"] for a in e["answers"])


def test_an_answer_without_its_question_is_refused_and_nothing_is_recorded(store, tmp_path):
    ctx, base = _round_one_failed(store, tmp_path)
    before = len(ctx.log.events())
    no_ask = [ANSWERS[0], {k: v for k, v in ANSWERS[1].items() if k != "ask"}]
    with pytest.raises(engine.EngineError) as e:
        engine.decide(ctx, f"{base}/i2/design", "answer", "words", answers=no_ask)
    assert e.value.code == "decide.answer_needs_ask" and str(e.value).startswith("F35: not an open question here (open questions: none)")
    with pytest.raises(engine.EngineError) as e:
        engine.decide(ctx, f"{base}/i2/design", "answer", "words", answers=[{**ANSWERS[0], "owner_words": " "}])
    assert e.value.code == "answers.invalid" and "owner_words is required" in str(e.value)
    with pytest.raises(engine.EngineError) as e:
        engine.decide(ctx, f"{base}/i2/design", "answer", "words", answers=[ANSWERS[0], ANSWERS[0]])
    assert e.value.code == "answers.invalid" and "answered more than once" in str(e.value)
    assert len(ctx.log.events()) == before


def test_answers_to_open_questions_and_free_answers_are_both_recorded(store, tmp_path):
    ctx = start_run(store, loop_recipe(tmp_path / "r"))
    inst = ids(ctx, "shape")[0]
    base = f"shape/{inst}"
    run_step(ctx, f"{base}/i1/outline", {"o": 1})
    p = begin(ctx, f"{base}/i1/design")
    asks = [{"id": "A-VER-1", "ask": "Ask before a major version?", "why": "who decides majors", "best_guess": "yes", "brief": "A short summary of what the answer decides, what each choice means and costs, and the recommendation."}]
    write_result(p, {"stages": ["S1"]}, artifacts={"design_doc": ("design.md", DOC1)}, questions_for_human=informed(asks))
    engine.submit(ctx, f"{base}/i1/design")
    run_step(ctx, f"{base}/i1/audit", HIGH)
    mixed = [{"id": "A-VER-1", "answer": "yes", "owner_words": "Yes, ask me."}, ANSWERS[1]]
    out = engine.decide(ctx, base, "answer", "Both.", answers=mixed)
    assert len(out.reasons) == 2 and out.reasons[0].startswith("1 answer(s) recorded (d") and "for its next attempt" in out.reasons[1]
    recs = _answers_recorded(ctx)
    assert [(e.step_path, e.attempt, [a["id"] for a in e.data["answers"]]) for e in recs] == [
        (f"{base}/i1/design", 1, ["A-VER-1"]), (f"{base}/i2/design", None, ["F35"])]


def test_a_step_in_flight_passed_or_outside_the_round_is_refused(store, tmp_path):
    ctx, base = _round_one_failed(store, tmp_path)
    before = len(ctx.log.events())
    for ref, says in ((f"{base}/i1/design", "is not part of the current iteration"),
                      (f"{base}/i1/outline", "has passed")):
        with pytest.raises(engine.EngineError) as e:
            engine.decide(ctx, ref, "answer", "words", answers=ANSWERS)
        assert e.value.code == "decide.answers_not_now" and says in str(e.value), (ref, str(e.value))
    begin(ctx, f"{base}/i2/design")  # in flight
    for ref in (f"{base}/i2/design", base):
        with pytest.raises(engine.EngineError) as e:
            engine.decide(ctx, ref, "answer", "words", answers=ANSWERS)
        assert e.value.code == "decide.answers_not_now" and "has not started" in str(e.value)
    assert len([e for e in ctx.log.events() if e.type == "human_decision"]) == 0
    assert all(e.type != "human_decision" for e in ctx.log.events()[before:])


def test_a_step_waiting_on_its_dependencies_takes_answers(store, tmp_path):
    ctx, base = _round_one_failed(store, tmp_path)
    out = engine.decide(ctx, f"{base}/i2/audit", "answer", "For the check.", answers=ANSWERS[:1])
    assert out.step_path == f"{base}/i2/audit"
    assert _answers_recorded(ctx)[0].data["answers"] == ANSWERS[:1]


def test_the_director_skill_names_the_route():
    from pathlib import Path

    skill = (Path(__file__).resolve().parents[1] / "skills" / "baton-director" / "SKILL.md").read_text(encoding="utf-8")
    assert "When the owner answers something no question asked" in skill
    assert "`decide <run> <step or loop instance> answer --answers <file>" in skill and "`{id, ask, answer, owner_words}`" in skill
    assert "before you dispatch that step" in skill and "Never record them any other way." in skill
