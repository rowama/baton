"""An owner's decision to try again may ask for more thinking (§8.5; Decision 0242, item 7).

The decision is recorded with ``reasoning: harder``. The tries it allows run one
level above the last one used; then the step's own level returns. For an
escalated step that step rises. At a round limit it is the steps that redo the
work, and at a correction limit the ones in the place it goes back to, never the
checks that judge it: a stricter judge finds more to object to, and the work is
less likely to settle.

Everything here is read from the run's events, so a restart or another machine
finds the same level. Nothing but the owner's recorded decision raises one.
"""

from __future__ import annotations

import re
from typing import Any

from . import groups, reviews
from .models import FindingsGate, Step
from .reasoning import Raised

HARDER = "harder"
#: The decisions that may ask for it.
DECISIONS = ("retry", "extend")
#: Why a step stopped, where thinking harder could help. The others (no worker, the platform, a setup problem, changed
#: files, an expired wait, a check that found the work wrong) are not a lack of thought by this step.
CAUSES = ("attempts_exhausted", "repeated_failure", "blocked", "worker_failed", "verdict_missing")
#: What ends the tries a decision about one step allowed.
_ENDS = ("step_passed", "step_escalated", "step_revised", "step_stale", "step_skipped", "step_abandoned")

_ROUND = re.compile(r"/i\d+(?=/)")


def _same_step(path: str) -> str:
    """One key for a step across an instance's rounds."""
    return _ROUND.sub("/i*", path)


def is_check(recipe: Any, path: str) -> bool:
    """Whether the step at ``path`` judges work rather than does it: a loop's judge, a review, or a check's step."""
    if reviews.split_review(path) is not None:
        return True
    loc = groups.locate(recipe, path)
    if loc is None or not isinstance(loc.node, Step):
        return True
    return groups.is_judge(loc) or groups.gives_clearance(loc.node) or any(isinstance(g, FindingsGate) for g in loc.node.gates)


def last_level(events: list[Any], path: str, before: int | None = None) -> str | None:
    """The level the step last ran at (in any round), before event ``before``."""
    key = _same_step(path)
    for e in reversed(events):
        if e.type == "dispatched" and e.step_path and (before is None or e.seq < before) and _same_step(e.step_path) == key:
            return (e.data.get("reasoning") or {}).get("passed")
    return None


def _asked(e: Any, *kinds: str) -> bool:
    return e.type == "human_decision" and e.data.get("kind") in kinds and e.data.get("reasoning") == HARDER


def _by_step(events: list[Any], path: str) -> Any | None:
    """The decision that readied this step again, while the tries it allowed last."""
    for e in reversed(events):
        if e.step_path != path:
            continue
        if e.type in _ENDS:
            return None
        if e.type == "human_decision" and e.data.get("decision") in ("retry", "reject"):
            return e if _asked(e, "escalation", "answers") else None
    return None


def _by_round(recipe: Any, events: list[Any], path: str) -> Any | None:
    """The grant at a round limit that allowed the round this path is in."""
    loc = groups.locate(recipe, path)
    if loc is None or is_check(recipe, path):
        return None
    for frame in reversed(loc.frames):
        for e in reversed(events):
            if _asked(e, "iteration_limit") and e.step_path == frame.instance_path \
                    and int(e.data["used"]) < frame.iteration <= int(e.data["ceiling_after"]):
                return e
    return None


def _return_of(events: list[Any], path: str) -> int | None:
    """The authorized return (its event) this path is being redone for."""
    if "/" not in path:
        revised = next((e for e in reversed(events) if e.type == "step_revised" and e.step_path == path), None)
        return revised.data.get("correction") if revised is not None else None
    instance = "/".join(path.split("/")[:2])
    for e in reversed(events):
        if e.type == "iteration_started" and e.step_path == instance:
            if e.data.get("correction") is not None:
                return int(e.data["correction"])
            if e.data.get("after_decision"):
                return None  # the owner allowed this round at the group's own limit
    return None


def _by_correction(recipe: Any, events: list[Any], path: str) -> Any | None:
    """The grant at a correction limit that allowed the return this path is being redone for."""
    from . import corrections as cr

    seq = _return_of(events, path)
    auth = next((e for e in events if e.seq == seq and e.type == "correction_authorized"), None) if seq is not None else None
    if auth is None or auth.data.get("to") != path.split("/", 1)[0] or is_check(recipe, path):
        return None
    rules = {r.id: r for r in recipe.recipe.corrections}
    for e in reversed(events):
        if e.seq > auth.seq or not _asked(e, "correction_limit"):
            continue
        for g in e.data.get("grants") or []:
            count = (auth.data.get("counts") or {}).get(g["rule"])
            if count is None or g.get("subject") not in (None, auth.data.get("subject")):
                continue
            used, cap = int(count["used"]), int(g["ceiling_after"])
            if used < cap if g.get("group") else g["rule"] in rules and cr.permits(rules[g["rule"]], used, cap):
                return e
    return None


def raised(recipe: Any, events: list[Any], path: str) -> Raised | None:
    """What the owner's decision asks of an attempt of ``path`` dispatched now, or ``None``: the step's own level."""
    if not any(e.type == "human_decision" and e.data.get("reasoning") == HARDER for e in events):
        return None
    found = [e for e in (_by_step(events, path), _by_round(recipe, events, path), _by_correction(recipe, events, path)) if e is not None]
    if not found:
        return None
    dec = max(found, key=lambda e: e.seq)
    return Raised(f"d{dec.seq}", last_level(events, path, dec.seq))


def targets(ctx: Any, p: dict[str, Any]) -> list[str]:
    """The steps a pending decision's ``harder`` would raise, as they last ran; empty where thinking is not what failed."""
    kind, events = p.get("kind"), ctx.log.events()
    if kind == "escalation":
        path, n = p["ref"], p.get("attempt")
        timed_out = any(e.type == "step_timed_out" and e.step_path == path and e.attempt == n for e in events)
        return [path] if p.get("reason") in CAUSES and not timed_out else []
    if kind == "iteration_limit":
        where = p["ref"] + "/"
    elif kind == "correction_limit":
        if "/" not in p["to"] and any(s.id == p["to"] and isinstance(s, Step) for s in ctx.recipe.recipe.steps):
            return [] if is_check(ctx.recipe, p["to"]) else [p["to"]]
        where = p["to"] + "/"
    else:
        return []
    ran = {_same_step(e.step_path): e.step_path for e in events if e.type == "dispatched" and (e.step_path or "").startswith(where)}
    return [path for path in ran.values() if not is_check(ctx.recipe, path)]
