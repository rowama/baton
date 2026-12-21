"""How hard a step's worker thinks (§5.2, §6.3; Decisions 0240, 0242).

A step may require a level (``requires.reasoning``: ``low``, ``medium``, ``high``
or ``max``); one that names none gets ``medium`` on every kind of worker. How a
level is passed, and which levels a model offers, is researched data (the
known-workers ``reasoning`` blocks, §6.4), so this module knows no CLI. For an
API model it is LiteLLM's shipped model map.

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
class Raised:
    """The owner asked for more thinking on these tries (Decision 0242, item 7; :mod:`baton.harder`)."""

    #: The decision that asked.
    decision: str
    #: The level the step last ran at; ``None``: it ran at none Baton set.
    last: str | None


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
    #: The model name that carries the level, for a CLI with one name per level.
    model: str | None = None
    #: The owner's decision that raised it.
    decision: str | None = None
    why: str | None = None

    def describe(self) -> dict[str, Any]:
        """As recorded in ``dispatched`` and shown by ``eligible``."""
        out: dict[str, Any] = {"asked": self.asked or "default", "passed": self.passed}
        if self.value is not None and self.value != self.passed:
            out["value"] = self.value
        if self.decision is not None:
            out["raised_by"] = self.decision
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


#: Profile ``options`` that set an API model's reasoning themselves.
API_OPTIONS = ("reasoning_effort", "reasoning", "thinking")


def api_levels(profile: WorkerProfile) -> dict[str, str]:
    """Level -> LiteLLM's word for an API model, from its shipped model map; empty when it marks none.

    A model reached through an intermediary is often not in the map under that name, so its identity, then the
    name without the intermediary, are looked up too: it is the same model.
    """
    from .runner_tools import catalog_entry

    if any(k in profile.options for k in ("base_url", "api_base")):
        return {}  # some other service than the one the map describes
    names = [profile.model, profile.model_id, (profile.model or "").partition("/")[2]]
    entry = next((e for e in (catalog_entry(n) for n in names if n and "/" in n) if e), {})
    if not entry.get("supports_reasoning"):
        return {}
    listed = entry.get("reasoning_effort_levels")
    if listed is not None:
        words = [w for w in listed if w in ("low", "medium", "high", "xhigh", "max")]
    else:
        words = [w for w in ("low", "medium", "high") if entry.get(f"supports_{w}_reasoning_effort") is not False]
        words += [w for w in ("xhigh", "max") if entry.get(f"supports_{w}_reasoning_effort")]
    out = {w: w for w in words if w in ("low", "medium", "high")}
    top = next((w for w in ("max", "xhigh") if w in words), None)
    return {**out, "max": top} if top else out


def higher(level: str, than: str) -> bool:
    return REASONING_LEVELS.index(level) > REASONING_LEVELS.index(than)


def _harder(floor: str, last: str, offered: list[str]) -> str:
    """One level above the last one used, and no less than the step's own; the nearest higher one this model offers."""
    up = REASONING_LEVELS[min(REASONING_LEVELS.index(last) + 1, len(REASONING_LEVELS) - 1)]
    got = nearest(floor if higher(floor, up) else up, offered)
    above = [x for x in REASONING_LEVELS if x in offered and higher(x, last)]
    return got if higher(got, last) or not above else above[0]


def _plan(asked: str | None, own: str | None, levels: dict[str, str], how: Any, raised: Raised | None) -> ReasoningPlan:
    want = own or asked or DEFAULT
    if raised is not None:
        last = raised.last or want
        passed = _harder(want, last, list(levels))
        why = f"the owner asked for more thinking ({raised.decision})" + ("" if higher(passed, last) else f"; this model offers none above {passed}")
        return ReasoningPlan(asked, passed, levels[passed], decision=raised.decision, why=why, **how(levels[passed]))
    passed = nearest(want, list(levels))
    why = []
    if own is not None and own != (asked or DEFAULT):
        why.append(f"the worker profile sets {own}")
    if passed != want:
        why.append(f"this model does not offer {want}")
    return ReasoningPlan(asked, passed, levels[passed], why="; ".join(why) or None, **how(levels[passed]))


def plan(profile: WorkerProfile, requires: Requires | None, mode: str, data: "KnownWorkers | None",
         raised: Raised | None = None) -> ReasoningPlan | None:
    """The level ``profile`` runs a step at; ``None`` for a worker that is no model (a person, a command, a program).
    ``raised``: the owner asked for more thinking on this try, which wins over the profile's level."""
    from .adapters import ADAPTERS

    if not getattr(ADAPTERS.get(profile.adapter), "takes_reasoning", False):
        return None
    asked = requires.reasoning if requires is not None else None
    if profile.adapter == "litellm_api":
        if any(k in profile.options for k in API_OPTIONS):
            return ReasoningPlan(asked, why="the worker profile's own options set it")
        levels = api_levels(profile)
        if not levels:
            return ReasoningPlan(asked, why="LiteLLM does not mark this model as one that reasons")
        return _plan(asked, profile.reasoning, levels, lambda w: {"args": ["--reasoning", w]}, raised)
    control, levels = data.reasoning_of(profile.provider or profile.adapter, profile.model) if data is not None else (None, {})
    own = getattr(profile.args, mode, None) if profile.args else None
    if control is not None and own and set_by_args(control, own):
        return ReasoningPlan(asked, why=f"the worker profile's own args.{mode} set it")
    if control is None or not levels:
        return ReasoningPlan(asked, why="this worker has no known way to set it")
    if control.by == "model":
        return _plan(asked, profile.reasoning, levels, lambda w: {"model": w}, raised)
    return _plan(asked, profile.reasoning, levels, lambda w: {"args": [a.replace("{level}", w) for a in control.args], "position": control.position}, raised)
