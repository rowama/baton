"""Layered questions, Slice 1 (change 2026-11-layered-questions; Decision 0198; §7.1, §7.2, §13.1).

- A packet asks for layered questions (manifest ``questions: layered``) and its instructions say what a brief holds.
- Intake refuses a question without a ``brief``, or an option without ``means``, from such a packet; a packet from
  before asked for none, so its questions pass as they did (item 7).
- Requests built from questions carry the brief, each option's meaning and the recommendation in ``hints.fields``;
  a question without a brief is marked ``detail: null`` (item 2).
- The API runner asks for the same; the three shipped recipes that restated the question shape point to the rules.
"""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baton import engine, interactions, packet as packet_mod, worker_runner
from baton.recipe import load_recipe
from baton.store import Store

from conftest import FIT_CHECK, ROOT
from runkit import WRITER, Clock, start, write_result

pytestmark = pytest.mark.not_slow("in-process runs and file reads, each under 1 s")

BRIEF = ("Decides how many machines to plan for each site. One machine is cheaper to start and easy to add to later; "
         "several cover busy sites but cost more up front. Recommended: one machine per site at first.")
LAYERED_Q = {"id": "site", "ask": "Will each site be one machine, or several?", "why": "Sets how much equipment planning is needed",
             "brief": BRIEF, "best_guess": "One machine",
             "options": [{"id": "one", "label": "One machine", "means": "Plan and buy for one machine per site."},
                         {"id": "several", "label": "Several", "means": "Plan for several machines per site from the start."}]}
PLAIN_Q = {"id": "hours", "ask": "Should machines run around the clock?", "why": "Affects how often someone visits", "priority": "helpful"}


@pytest.fixture
def store(tmp_path: Path):
    with Store(tmp_path / "project", clock=Clock()) as s:
        yield s


def blocked(ctx, questions):
    p = engine.begin_attempt(ctx, "describe", "owner", WRITER)
    write_result(p, None, status="blocked", questions_for_human=questions)
    return p, engine.submit(ctx, "describe")


# -- the packet asks ------------------------------------------------------------


def test_a_packet_asks_for_layered_questions_and_says_what_a_brief_holds(store):
    ctx = start(store, FIT_CHECK)
    p = engine.begin_attempt(ctx, "describe", "owner", WRITER)
    assert p.manifest["questions"] == "layered"
    text = (p.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert '"brief"' in text and '"means"' in text
    assert "`brief` is required on every question" in text and "which you recommend and why" in text
    assert "Each option's `means` says" in text


# -- intake ---------------------------------------------------------------------


def test_a_question_without_a_brief_or_an_option_without_means_is_refused(store):
    ctx = start(store, FIT_CHECK)
    no_means = {**LAYERED_Q, "options": [{"id": "one", "label": "One machine"}, LAYERED_Q["options"][1]]}
    _, out = blocked(ctx, [PLAIN_Q, no_means])
    assert out.outcome == "retry"
    assert any("hours: `brief` is required" in r for r in out.reasons)
    assert any("site: options one need `means`" in r for r in out.reasons)


def test_a_layered_question_passes_and_is_recorded_whole(store):
    ctx = start(store, FIT_CHECK)
    _, out = blocked(ctx, [LAYERED_Q])
    assert out.outcome == "escalated"
    (q,) = ctx.record().last("step_escalated", "describe").data["questions"]
    assert q["brief"] == BRIEF and q["options"][0]["means"] == "Plan and buy for one machine per site."


def test_a_packet_from_before_asked_for_no_briefs(store, monkeypatch):
    monkeypatch.setattr(packet_mod, "LAYERED", None)  # builds the packet as the runtime before Decision 0198 did
    ctx = start(store, FIT_CHECK)
    p, out = blocked(ctx, [PLAIN_Q, "Who signs off?"])
    assert not p.manifest.get("questions")
    assert out.outcome == "escalated"
    asks = [q["ask"] for q in ctx.record().last("step_escalated", "describe").data["questions"]]
    assert asks == ["Should machines run around the clock?", "Who signs off?"]


# -- requests carry both levels -------------------------------------------------


def _request(ctx):
    (p,) = [d for d in engine.pending_decisions(ctx) if d.get("kind") in ("escalation", "blocked") or d.get("questions")]
    return interactions.build(None, ctx, p)


def test_a_blocked_steps_request_carries_the_brief_the_meanings_and_the_recommendation(store, monkeypatch):
    monkeypatch.setattr(packet_mod, "LAYERED", None)  # an older packet, so one question may lack its brief
    ctx = start(store, FIT_CHECK)
    blocked(ctx, [LAYERED_Q, PLAIN_Q])
    req = _request(ctx)
    retry = next(c for c in req["choices"] if c["decision"] == "retry")
    field = retry["answer"]["schema"]["properties"]["site"]
    assert field["title"] == LAYERED_Q["ask"] and field["description"] == LAYERED_Q["why"]
    assert "hints" not in retry["answer"]  # field hints live on the request
    site = req["hints"]["fields"]["site"]
    assert site["detail"] == BRIEF and site["recommended"] == "One machine"
    assert site["options"] == [{"id": "one", "label": "One machine", "means": "Plan and buy for one machine per site."},
                               {"id": "several", "label": "Several", "means": "Plan for several machines per site from the start."}]
    assert req["hints"]["fields"]["hours"] == {"detail": None}  # missing, not empty: an expert writes it (item 2)


def test_open_questions_carry_their_briefs_too():
    entry = {"step_path": "describe", "seq": 3, "attempt": 1, "questions": [LAYERED_Q]}
    hints = interactions.question_hints(interactions._single_questions([entry]))
    assert hints["fields"]["site"]["detail"] == BRIEF


def test_a_request_baton_builds_gets_no_detail_marker(store):
    ctx = start(store, FIT_CHECK)
    entry = {"ref": "describe", "step_path": "describe", "kind": "escalation", "reasons": ["repeated_failure"], "prompt": "Stuck",
             "options": [{"decision": "hold", "label": "Hold it", "effect": "Nothing more is done until you say so"}]}
    assert interactions.build(None, ctx, {**entry, "request_id": "ir_x"})["hints"] == {}


def test_recipe_hints_may_give_a_fields_detail():
    schema = {"type": "object", "properties": {"amount": {"type": "number"}}}
    assert interactions.hint_problems({"fields": {"amount": {"detail": "What the amount is for, and why it matters."}}}, schema) == []
    assert interactions.hint_problems({"fields": {"amount": {"detail": ""}}}, schema) == ["fields.amount.detail must be text"]


def test_the_answer_template_shows_the_brief_the_meanings_and_the_recommendation():
    schema, prefill = interactions.questions_schema([LAYERED_Q])
    req = {"id": "ir_x", "title": "Questions", "message": "Two questions", "hints": interactions.question_hints([LAYERED_Q]),
           "choices": [{"decision": "retry", "label": "Answer", "effect": "e", "answer": {"schema": schema, "prefill": prefill}}]}
    text = interactions.answer_template(req)
    assert "# Decides how many machines to plan" in text
    assert "  # - One machine: Plan and buy for one machine per site." in text and "  # Recommended: One machine" in text


# -- the API runner and the shipped recipes --------------------------------------


def test_the_api_runner_asks_for_briefs_and_meanings():
    assert worker_runner.QUESTION_SCHEMA["required"] == ["id", "ask", "why", "brief"]
    assert worker_runner.QUESTION_SCHEMA["properties"]["options"]["items"]["required"] == ["id", "label", "means"]
    for prompt in (worker_runner.SYSTEM, worker_runner.SYSTEM_TOOLS):
        assert '"brief"' in prompt and '"means"' in prompt


FIXTURES = ROOT / "tests" / "fixtures" / "recipes"


@pytest.mark.parametrize("name, prompt, new, old", [
    ("fit-check", "describe.md", "fit-check@6", "fit-check-v5"),
    ("quick-run", "produce.md", "quick-run@2", "quick-run-v1"),
    ("recipe-builder", "design.md", "recipe-builder@13", "recipe-builder-v12"),
])
def test_shipped_recipes_point_to_the_question_rules(name, prompt, new, old):
    root = ROOT / "examples" / "recipes" / name
    assert load_recipe(root).recipe.ref == new
    text = (root / "prompts" / prompt).read_text(encoding="utf-8")
    assert "[{id, label}]" not in text and "`{id, label}`" not in text  # the old shape is no longer restated
    assert "your instructions' result rules" in text and "`brief`" in text
    frozen = load_recipe(FIXTURES / old)
    assert frozen.recipe.ref == f"{name}@{int(new.rsplit('@', 1)[1]) - 1}"


# -- Slice 2: the Director holds questions the owner's way ----------------------


def test_the_director_skill_holds_questions_one_at_a_time_with_their_detail():
    skill = (ROOT / "skills" / "baton-director" / "SKILL.md").read_text(encoding="utf-8")
    hold = skill[skill.index("## Holding questions"):skill.index("## Two perspectives")]
    for rule in ('its place ("3 of 7")', "Never write several briefs and then ask their questions together",
                 "never put several questions in one card unless each carries its own detail",
                 "*Explain more*, *Skip for now* and *Back*", "*more*, *skip*, *back*, *list*, *done*",
                 "offer the page once, in one line", "Never open it unasked", '"Back to question 4 of 7"',
                 "no guess is recorded as theirs", "`detail: null` means the worker gave no brief",
                 "Never write a brief yourself", "`questions: full`", "`questions: terse`"):
        assert rule in hold, rule
    assert "- **Depth:** can the owner get the whole picture of this question without leaving it" in skill


@pytest.mark.parametrize("name, setting", [("communication.md", "full"), ("communication-operator.md", "terse")])
def test_each_communication_default_says_how_questions_come(name, setting):
    text = (ROOT / "defaults" / name).read_text(encoding="utf-8")
    assert f"\nquestions: {setting}\n" in text and "## Questions" in text
