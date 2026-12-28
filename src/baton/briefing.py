"""What has been worked out, told with a question (§7.2, §13.1, §13.8; Decision 0254).

A worker's result may carry a ``summary`` and ``determinations``: what it worked out that shapes the project or a later
question. ``result_submitted`` records them. This module reads them back from the record, says which are still proposals
and which the owner has decided, and builds the ``briefing`` a request carries. Nothing here is stored: a determination's
status is derived from the owner's decisions, and the Director never writes a briefing.
"""

from __future__ import annotations

import json
from typing import Any

from .models import SUMMARY_WORDS
from .questions import is_recommendation, step_key

PROPOSED = "proposed"
DECIDED = "decided"
OTHERWISE = "decided_otherwise"

#: The kinds of request that rest on a worker's output, so carry a ``briefing`` (``None`` when the worker gave nothing).
KINDS = ("open_questions", "blocked", "gate", "triage", "frame")


def results(recipe: Any, events: list[Any]) -> list[Any]:
    """The ``result_submitted`` that stands for each step: its latest accepted completed or blocked result, every
    iteration of its group counting as one step. Oldest first. A redone result replaces what the step worked out before."""
    rejected = {(e.step_path, e.attempt) for e in events if e.type == "result_rejected"}
    latest: dict[str, Any] = {}
    for e in events:
        if e.type == "result_submitted" and e.step_path and e.data.get("status") in ("completed", "blocked") and (e.step_path, e.attempt) not in rejected:
            latest[step_key(recipe, e.step_path)] = e
    return sorted(latest.values(), key=lambda e: e.seq)


def part_labels(ctx: Any, ev: Any) -> dict[str, str]:
    """The labels of the parts a completed proposing result names, by id; empty for any other result."""
    from .frame import proposer

    if ev.step_path != proposer(ctx) or not ev.data.get("output_sha256"):
        return {}
    out = json.loads(ctx.log.cas.read(ev.data["output_sha256"]))
    parts = out.get("parts") if isinstance(out, dict) else None
    return {p["id"]: p.get("label") or p["id"] for p in parts or [] if isinstance(p, dict) and p.get("id")}


def _questions_of(ctx: Any, ev: Any, events: list[Any]) -> list[dict[str, Any]]:
    if ev.data.get("status") == "completed":
        return ev.data.get("questions") or []
    esc = next((e for e in events if e.type == "step_escalated" and e.step_path == ev.step_path and e.attempt == ev.attempt), None)
    return (esc.data.get("questions") or []) if esc is not None else []


def _status(ctx: Any, ev: Any, d: dict[str, Any], events: list[Any]) -> str:
    """Whether the owner has decided one determination (Decision 0254, item 12). The latest act that covers it counts."""
    key = step_key(ctx.recipe, ev.step_path)
    settling = {q["id"]: q for q in _questions_of(ctx, ev, events) if isinstance(q, dict) and d["id"] in (q.get("settles") or [])}
    about = set(d.get("about") or [])
    status = PROPOSED
    for e in events:
        if e.type != "human_decision" or e.seq < ev.seq:
            continue
        x = e.data
        if x.get("kind") == "frame" and e.step_path == ev.step_path and e.attempt == ev.attempt:
            if x.get("items") and about <= set(x["items"]):
                status = DECIDED
        elif x.get("kind") == "gate" and x.get("decision") == "approve":
            if {"step_path": ev.step_path, "attempt": ev.attempt, "id": d["id"]} in (x.get("shown") or []):
                status = DECIDED
        elif x.get("kind") == "answers" and e.step_path and step_key(ctx.recipe, e.step_path) == key:
            for a in x.get("answers") or []:
                if isinstance(a, dict) and a.get("id") in settling:
                    status = DECIDED if is_recommendation(settling[a["id"]], a.get("answer")) else OTHERWISE
    return status


def determinations(ctx: Any) -> list[dict[str, Any]]:
    """Everything worked out in the run that still stands: ``{step_path, attempt, seq, id, what, why, about, parts,
    change_later?, status}``. ``about`` is in the owner's terms (a part by its label); ``parts`` holds the part ids."""
    events = ctx.log.events()
    out = []
    for ev in results(ctx.recipe, events):
        given = ev.data.get("determinations") or []
        labels = part_labels(ctx, ev) if given else {}
        for d in given:
            about = d.get("about") or []
            out.append({"step_path": ev.step_path, "attempt": ev.attempt, "seq": ev.seq, "id": d["id"], "what": d["what"], "why": d["why"],
                        "about": [labels.get(a, a) for a in about], "parts": [a for a in about if a in labels],
                        **({"change_later": d["change_later"]} if d.get("change_later") else {}), "status": _status(ctx, ev, d, events)})
    return out


def _at(ctx: Any, step_path: str, attempt: int | None) -> Any:
    return next((e for e in reversed(ctx.log.events()) if e.type == "result_submitted" and e.step_path == step_path
                 and (attempt is None or e.attempt == attempt)), None)


def _rests_on(ctx: Any, kind: str, step_path: str, attempt: int | None) -> list[dict[str, Any]]:
    """A question or a choice of parts rests on its own step's result; an approval also on what was worked out along the
    way and not yet decided."""
    every = determinations(ctx)
    own = [d for d in every if d["step_path"] == step_path and d["attempt"] == attempt]
    if kind not in ("gate", "triage"):
        return own
    return [d for d in every if d not in own and d["status"] == PROPOSED] + own


def shown(ctx: Any, step_path: str, attempt: int) -> list[dict[str, Any]]:
    """What an approval of this step covers, for its ``human_decision``: the undecided determinations its request shows."""
    return [{k: d[k] for k in ("step_path", "attempt", "id")} for d in _rests_on(ctx, "gate", step_path, attempt) if d["status"] == PROPOSED]


def _where(ctx: Any, kind: str, step_path: str) -> str:
    from . import labels
    from .frame import _is_frame, proposer

    if step_path == proposer(ctx) and kind in ("frame", "open_questions"):
        kind = "breakdown" if _is_frame(ctx) else "proposals"
    return labels.where(kind)


def build(ctx: Any, kind: str, step_path: str, attempt: int | None) -> dict[str, Any] | None:
    """The ``briefing`` of a request about ``step_path``'s result: ``{where, summary, worked_out, standing}``. ``None``
    when nothing was given (work from before Decision 0254, a program), which the Director says."""
    ev = _at(ctx, step_path, attempt)
    if ev is None:
        return None
    worked = _rests_on(ctx, kind, step_path, attempt)
    summary = str(ev.data.get("summary") or "").strip()
    if not summary and not worked:
        return None
    if not summary:  # the first of what was worked out, whole points only
        points: list[str] = []
        for d in worked:
            point = d["what"].rstrip(".") + "."
            if points and len(" ".join([*points, point]).split()) > SUMMARY_WORDS:
                break
            points.append(point)
        summary = " ".join(points)
    said = {s: [d["what"] for d in worked if d["status"] == s] for s in (DECIDED, PROPOSED, OTHERWISE)}
    return {
        "where": _where(ctx, kind, step_path),
        "summary": summary,
        "worked_out": [{k: d[k] for k in ("id", "what", "why", "about", "change_later", "status") if k in d} for d in worked],
        "standing": {k: v for k, v in said.items() if v or k != OTHERWISE},
    }


def names_for(ctx: Any, step_path: str, attempt: int | None) -> dict[str, str]:
    """The part labels a step's questions may refer to in ``about``."""
    ev = _at(ctx, step_path, attempt)
    return part_labels(ctx, ev) if ev is not None else {}
