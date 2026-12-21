"""How hard a step's worker thinks (§5.2, §6.3; Decisions 0240, 0242).

A step may require a level (``requires.reasoning``: ``low``, ``medium``, ``high``
or ``max``); one that names none gets ``medium`` on every kind of worker. How a
level is passed, and which levels a model offers, is researched data (the
known-workers ``reasoning`` blocks, §6.4), so this module knows no CLI.

A level never decides who may do a step: a model without the level asked for
gets its nearest lower one (or its lowest), and one with no control runs as it
is. A level the owner set in the worker profile wins over the recipe's.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

from .models import REASONING_LEVELS, Requires, WorkerProfile

if TYPE_CHECKING:
    from .known_workers import KnownWorkers, ReasoningControl

DEFAULT = "medium"


@dataclass(frozen=True)
class ReasoningPlan:
    """The level one dispatch gets, and how the adapter passes it."""

    #: The level the step names; ``None``: it names none.
    asked: str | None
    #: The level passed; ``None``: none is (no control, or the profile's own args set it).
    passed: str | None = None
    #: The worker's own word for the level passed (``max`` is ``xhigh`` on some).
    value: str | None = None
    args: list[str] = field(default_factory=list)
    position: str = "with_args"
    why: str | None = None

    def describe(self) -> dict[str, Any]:
        """As recorded in ``dispatched`` and shown by ``eligible``."""
        out: dict[str, Any] = {"asked": self.asked or "default", "passed": self.passed}
        if self.value is not None and self.value != self.passed:
            out["value"] = self.value
        if self.why:
            out["why"] = self.why
        return out


def nearest(level: str, offered: list[str]) -> str:
    """``level`` if offered, else the nearest lower one offered, else the lowest offered."""
    ranked = [x for x in REASONING_LEVELS if x in offered]
    lower = [x for x in ranked if REASONING_LEVELS.index(x) <= REASONING_LEVELS.index(level)]
    return lower[-1] if lower else ranked[0]


def set_by_args(control: "ReasoningControl", args: list[str]) -> bool:
    """Whether a profile's own args already set the level this control would set."""
    for i, template in enumerate(control.args):
        prefix, mark, _ = template.partition("{level}")
        if not mark:
            continue
        if prefix:
            if any(prefix in a for a in args):
                return True
        elif i and any(a == control.args[i - 1] or a.startswith(control.args[i - 1] + "=") for a in args):
            return True
    return False


def plan(profile: WorkerProfile, requires: Requires | None, mode: str, data: "KnownWorkers | None") -> ReasoningPlan | None:
    """The level ``profile`` runs a step at; ``None`` for a worker that is no model (a person, a command, a program)."""
    from .adapters import ADAPTERS

    if not getattr(ADAPTERS.get(profile.adapter), "takes_reasoning", False):
        return None
    asked = requires.reasoning if requires is not None else None
    control, levels = data.reasoning_of(profile.provider or profile.adapter, profile.model) if data is not None else (None, {})
    own = getattr(profile.args, mode, None) if profile.args else None
    if control is not None and own and set_by_args(control, own):
        return ReasoningPlan(asked, why=f"the worker profile's own args.{mode} set it")
    if control is None or not levels:
        return ReasoningPlan(asked, why="this worker has no known way to set it")
    want = profile.reasoning or asked or DEFAULT
    passed = nearest(want, list(levels))
    why = []
    if profile.reasoning is not None and profile.reasoning != (asked or DEFAULT):
        why.append(f"the worker profile sets {profile.reasoning}")
    if passed != want:
        why.append(f"this model does not offer {want}")
    value = levels[passed]
    return ReasoningPlan(asked, passed, value, [a.replace("{level}", value) for a in control.args], control.position, "; ".join(why) or None)
