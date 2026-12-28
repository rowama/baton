"""Open questions: what a worker asked the owner to confirm without stopping (§7.2, §13.8; Decision 0184).

A ``completed`` result may carry ``questions_for_human``: choices it made on a guess. Intake records them on
``result_submitted`` as ``questions``. A step's open questions are those of its latest accepted completed result,
every iteration of its group counting as one step, less those the owner answered for that step anywhere in the run.
Nothing waits for them: they are listed, offered and answered, never a pending decision.
"""

from __future__ import annotations

from typing import Any

from . import groups
from .models import recorded_questions


def step_key(recipe: Any, step_path: str) -> str:
    """``step_path`` with the iteration of each enclosing group replaced by ``i*``: the same step in any round."""
    from .packet import _iteration_free

    loc = groups.locate(recipe, step_path)
    depth = len(loc.frames) if loc is not None else 0
    return _iteration_free(step_path, depth)[0]


def _same(a: Any, b: Any) -> bool:
    return " ".join(str(a).split()).casefold() == " ".join(str(b).split()).casefold()


def is_recommendation(question: dict[str, Any], answer: Any) -> bool:
    """Whether ``answer`` is the question's best guess: its words, or the id of the option it names (Decision 0254, item 10)."""
    guess = question.get("best_guess")
    if not guess:
        return False
    if isinstance(answer, list):
        if len(answer) != 1:
            return False
        answer = answer[0]
    ids = [o.get("id") for o in question.get("options") or [] if _same(o.get("label"), guess)]
    return any(_same(answer, x) for x in [guess, *ids])


#: An answer in the owner's own terms needs more of their words than this to say what they said (Decision 0254, Q7).
BARE_WORDS = 3


def is_offered(question: dict[str, Any], answer: Any) -> bool:
    """Whether ``answer`` is one the question offers: its best guess, or one of its options (each one, for a list)."""
    if isinstance(answer, list):
        return bool(answer) and all(is_offered(question, x) for x in answer)
    offered = [question.get("best_guess"), *(x for o in question.get("options") or [] for x in (o.get("id"), o.get("label")))]
    return any(x and _same(answer, x) for x in offered)


def bare(question: dict[str, Any], answer: Any, owner_words: Any, short: Any = None) -> bool:
    """Whether an answer nobody offered came with too few of the owner's words to say what they said: often only the yes
    to the Director's own restatement. ``short``: the owner did answer in so few."""
    return not short and not is_offered(question, answer) and len(str(owner_words or "").split()) <= BARE_WORDS


def unused_answers(recipe: Any, events: list[Any], step_path: str, attempt: int) -> list[dict[str, Any]]:
    """The owner's answers to the questions of this result that it was not built on: given after it, and other than what
    it recommended (Decision 0254, item 10). ``[{id, ask, answer}]``, the latest answer to each."""
    ev = next((e for e in reversed(events) if e.type == "result_submitted" and e.step_path == step_path and e.attempt == attempt), None)
    if ev is None:
        return []
    asked = {q["id"]: q for q in recorded_questions(ev.data.get("questions") or [])}
    given: dict[str, Any] = {}
    for e in events:
        if e.seq > ev.seq and e.type == "human_decision" and e.data.get("kind") == "answers" and e.step_path == step_path:
            given.update({a["id"]: a["answer"] for a in e.data.get("answers") or [] if a.get("id") in asked})
    return [{"id": i, "ask": asked[i]["ask"], "answer": a} for i, a in given.items() if not is_recommendation(asked[i], a)]


def answered_ids(recipe: Any, events: list[Any]) -> dict[str, set[str]]:
    """Per step key, the ids of every question the owner answered for that step (any iteration, any attempt)."""
    out: dict[str, set[str]] = {}
    for ev in events:
        if ev.type == "human_decision" and ev.data.get("kind") == "answers" and ev.step_path:
            ids = {a.get("id") for a in ev.data.get("answers") or [] if isinstance(a, dict)}
            out.setdefault(step_key(recipe, ev.step_path), set()).update(i for i in ids if isinstance(i, str))
    return out


def open_questions(recipe: Any, events: list[Any]) -> list[dict[str, Any]]:
    """``[{step_path, attempt, seq, questions}]``: each step's open questions, oldest asking step first.

    ``step_path`` and ``attempt`` are the asking result's (the latest accepted completed result of the step, in any
    iteration); ``seq`` is its ``result_submitted``. A result that intake rejected asks nothing.
    """
    rejected = {(ev.step_path, ev.attempt) for ev in events if ev.type == "result_rejected"}
    latest: dict[str, tuple[str, int, int, list[dict[str, Any]]]] = {}
    for ev in events:
        if ev.type != "result_submitted" or ev.data.get("status") != "completed" or not ev.step_path:
            continue
        if (ev.step_path, ev.attempt) in rejected:
            continue
        latest[step_key(recipe, ev.step_path)] = (ev.step_path, ev.attempt, ev.seq, recorded_questions(ev.data.get("questions") or []))
    answered = answered_ids(recipe, events)
    out = []
    for key, (path, attempt, seq, qs) in latest.items():
        left = [q for q in qs if q["id"] not in answered.get(key, set())]
        if left:
            out.append({"step_path": path, "attempt": attempt, "seq": seq, "questions": left})
    return sorted(out, key=lambda o: o["seq"])
