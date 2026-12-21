"""Routing: which profiles may do a step, in what order (§8.4).

``eligible_workers`` is the whole rule; the packet builder re-checks the
requirement part (``requirement_gaps``) before it builds anything (§8.6).

1. Profiles come from the machine, then ``.baton/workers.local.yaml`` (``project.py``).
2. Keep profiles with every required capability, a sufficient tier and the
   numeric minimums (plus ``repo_workspace`` for write steps and
   ``workspace_read`` for read steps).
3. Independence: when the step declares ``independence: {from_step, level}``,
   drop profiles that match the worker of ``from_step``'s current result at
   that level (``same_at``: creators and canonical model identities; an unknown
   identity is never proof of independence, 0076). The worker's identity is
   read from the run's record (``worker_selected``), not from this machine's
   profiles or the known-workers data.
4. Order by ``.baton/preferences.yaml``: ``exclude`` removes, ``prefer.by_step``
   then ``prefer.by_capability`` put named profiles first; the rest follow with
   more of the step's capabilities ``verified`` first (0084), then by name.
   Preferences never add an ineligible profile.
   A capability recorded ``absent`` on this machine counts as missing (step 2).
5. An empty list escalates the step (``no_eligible_worker``; §18 #2: escalate,
   never fail the run). The engine records that.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pydantic import ValidationError

from . import creators
from .data import YamlError, load_yaml
from .models import Independence, Preferences, Requires, Step, WorkerProfile, person_slug
from .vocab import Vocabulary

#: Capability a profile needs for each workspace mode (§8.4 step 2).
WORKSPACE_CAPABILITY = {"read": "workspace_read", "write": "repo_workspace"}
PREFERENCES_FILE = "preferences.yaml"


def needed_capabilities(requires: Requires | None, workspace: str) -> list[str]:
    """The step's required capabilities plus its workspace mode's (§8.4 step 2); none for a program step."""
    if requires is None:
        return []
    needed = list(requires.capabilities)
    ws_cap = WORKSPACE_CAPABILITY.get(workspace)
    if ws_cap and ws_cap not in needed:
        needed.append(ws_cap)
    return needed


def requirement_gaps(requires: Requires | None, workspace: str, profile: WorkerProfile, vocab: Vocabulary) -> list[str]:
    """Why ``profile`` cannot do a step with these requirements; empty when it can.

    A claimed capability whose recorded state is ``absent`` counts as missing (0084).
    ``requires`` is ``None`` for a program step (§5.9): no worker profile can do it.
    """
    if requires is None:
        return ["this step is done by its program, not by a worker (§5.9)"]
    gaps: list[str] = []
    needed = needed_capabilities(requires, workspace)
    missing = [c for c in needed if not profile.claims(c)]
    if missing:
        gaps.append(f"missing capabilities: {', '.join(missing)}")
    for c in needed:
        if profile.claims(c) and profile.capability_state(c) == "absent":
            rec = profile.capability_record(c)
            gaps.append(f"capability {c} is absent here ({rec.describe()}); "
                        f"`baton workers declare --profile <name> --likely {c}` lets it be tried again")
    if requires.tier is not None:
        if profile.tier is None:
            gaps.append(f"needs tier {requires.tier}; profile declares no tier")
        elif vocab.tier_rank(profile.tier) < vocab.tier_rank(requires.tier):
            gaps.append(f"needs tier {requires.tier}; profile is {profile.tier}")
    if requires.min_context_tokens is not None:
        have = profile.context_tokens or 0
        if have < requires.min_context_tokens:
            gaps.append(f"needs context_tokens >= {requires.min_context_tokens}; profile has {have or 'none declared'}")
    return gaps


# ---------------------------------------------------------------------------
# Preferences
# ---------------------------------------------------------------------------


class PreferencesError(Exception):
    pass


def _load_preferences_file(path: Path) -> Preferences:
    if not path.is_file():
        return Preferences()
    try:
        raw = load_yaml(path) or {}
        if "secret:" in str(raw):
            raise PreferencesError(f"{path}: secret: references are not allowed in preferences")
        return Preferences.model_validate(raw)
    except YamlError as e:
        raise PreferencesError(f"{path}: {e}") from e
    except ValidationError as e:
        msgs = "; ".join(f"{'.'.join(map(str, err['loc']))}: {err['msg']}" for err in e.errors())
        raise PreferencesError(f"{path}: {msgs}") from e


def merge_preferences(machine: Preferences, project: Preferences) -> Preferences:
    """The machine's preferences under the project's (Decision 0124).

    A project's ``prefer`` entry replaces the machine's for the same key; ``exclude`` is the union (a project cannot
    lift what the owner turned off for the machine); ``cheapest_first`` is the project's when its file sets it.
    """
    out = Preferences(
        prefer={"by_step": {**machine.prefer.by_step, **project.prefer.by_step},
                "by_capability": {**machine.prefer.by_capability, **project.prefer.by_capability}},
        exclude=sorted(set(machine.exclude) | set(project.exclude)),
        cheapest_first=project.cheapest_first if "cheapest_first" in project.model_fields_set else machine.cheapest_first,
        assessment=machine.assessment,  # machine-level only: trials and shadows spend the machine's budget (0176, item 7)
        self_improvement=machine.self_improvement,  # machine-level only, as assessment
    )
    out._machine_exclude = set(machine.exclude)
    return out


def load_preferences(baton_dir: Path, home: Path | None = None) -> Preferences:
    """``.baton/preferences.yaml`` merged over the machine's ``<home>/preferences.yaml``, or empty preferences when both are absent."""
    project = _load_preferences_file(baton_dir / PREFERENCES_FILE)
    if home is None:
        return project
    return merge_preferences(_load_preferences_file(Path(home) / PREFERENCES_FILE), project)


# ---------------------------------------------------------------------------
# Independence
# ---------------------------------------------------------------------------


@dataclass(frozen=True)
class WorkerIdentity:
    """Who produced a result, as recorded at dispatch (``worker_selected``; 0075).

    ``creator`` and ``model_id`` decide independence; ``provider``, ``model``
    (the invocation identifier) and ``adapter`` describe the route. ``None``
    is unknown.
    """

    profile: str
    creator: str | None
    model_id: str | None = None
    provider: str | None = None
    model: str | None = None
    adapter: str | None = None

    @property
    def vendor(self) -> str | None:
        return self.creator


def identity_of(profile_name: str, profile: WorkerProfile) -> WorkerIdentity:
    return WorkerIdentity(profile_name, profile.creator, profile.canonical_model(), profile.provider, profile.model, profile.adapter)


def identity_record(profile_name: str, profile: WorkerProfile) -> dict[str, Any]:
    """The identity and route snapshot recorded with a dispatch (0075).

    The route's price, when it has one, is recorded too (0115), so cost is visible after the fact.

    ``vendor`` is still written (equal to ``creator``) and ``model`` is the
    invocation identifier, so a runtime that knows only those reads it as before.
    """
    ident = identity_of(profile_name, profile)
    out: dict[str, Any] = {"profile": profile_name, "vendor": ident.creator, "creator": ident.creator}
    for key in ("model_id", "provider", "model", "adapter"):
        value = getattr(ident, key)
        if value is not None:
            out[key] = value
    if profile.price:
        out["price"] = {k: v for k, v in profile.price.items() if k in ("input", "output", "free")}
    return out


#: Adapters whose route is a person, a command or a recipe's program: never a subscription.
NOT_SUBSCRIPTION = ("manual", "command", "program", "litellm_api")


def included(profile: WorkerProfile) -> bool:
    """A subscription route the owner already pays for: a harness CLI on its own login (Decision 0181).

    An exhausted quota already excludes the route until it resets (0114), so an eligible one has quota left."""
    return profile.auth.mode == "cli_login" and profile.adapter not in NOT_SUBSCRIPTION


def price_rank(profile: WorkerProfile) -> tuple[int, float]:
    """Cost-aware order (Decision 0181): an included subscription, then free, then priced (input plus output
    per million tokens, cheapest first), then a route with no known price."""
    if included(profile):
        return (0, 0.0)
    pr = profile.price
    if not pr:
        return (3, 0.0)
    if pr.get("free"):
        return (1, 0.0)
    return (2, float(pr.get("input", 0)) + float(pr.get("output", 0)))


def cost_label(profile: WorkerProfile) -> str:
    """What a dispatch to this route costs, in the words the Director gives the owner (Decision 0181)."""
    if included(profile):
        return "included in your subscription"
    if profile.adapter == "manual":
        return "a person's time"
    if not profile.price:
        return "price unknown"
    return price_label(profile.price)


def price_label(price: dict[str, Any]) -> str:
    return "free" if price.get("free") else f"{price.get('input')} in / {price.get('output')} out per million tokens"


def route_summary(profile_name: str, profile: WorkerProfile) -> dict[str, Any]:
    """Identity and route as shown in eligibility and diagnostics (§8.4)."""
    return {"profile": profile_name, "adapter": profile.adapter, "vendor": profile.creator, "creator": profile.creator,
            "model_id": profile.canonical_model(), "provider": profile.provider}


def identity_from_record(d: dict[str, Any], profile_key: str = "profile") -> WorkerIdentity:
    """Read a recorded snapshot. An event from before 0075 has only ``vendor``
    and ``model``: its creator is the vendor, its model identity unknown (never
    guessed from the invocation string)."""
    return WorkerIdentity(
        d.get(profile_key, "?"),
        d.get("creator", d.get("vendor")),
        d.get("model_id"),
        d.get("provider"),
        d.get("model"),
        d.get("adapter"),
    )


def same_at(level: str, a: WorkerIdentity, b: WorkerIdentity) -> bool:
    """Whether ``a`` and ``b`` count as the same worker at an independence level (0076).

    Unknown is never proof of independence:

    * ``different_profile``: the same profile.
    * ``different_vendor``: the same profile, the same creator (by its one
      name, ``creators.canonical``), or either creator unknown.
    * ``different_model``: the same profile; both ``model_id``s known and
      equal; or either unknown while the creators are not known to differ.

    Provider, endpoint, account and adapter never count: a route is not a model.
    """
    if a.profile == b.profile:
        return True
    if (a.adapter == "program") != (b.adapter == "program"):
        return False  # a program and a worker are never the same worker (§5.9)
    if level == "different_profile":
        return False
    ca, cb = creators.canonical(a.creator), creators.canonical(b.creator)
    same_creator = ca is None or cb is None or ca == cb
    if level == "different_vendor":
        return same_creator
    if a.model_id is not None and b.model_id is not None:
        return creators.canonical_model(a.model_id) == creators.canonical_model(b.model_id)
    return same_creator


def independence_reason(level: str, from_step: str, mine: WorkerIdentity, other: WorkerIdentity) -> str:
    """Why a profile is not independent of ``from_step``'s worker, with the fix when identity is unknown."""
    text = f"independence: {level} from {from_step} (done by {other.profile}, creator {other.creator or '?'}, model {other.model_id or 'unknown'})"
    if level == "different_model" and mine.profile != other.profile and (mine.model_id is None or other.model_id is None):
        text += "; a model identity is unknown, so the models are not proven different: set model_id on the profile, or waive for one dispatch (§9.3)"
    elif level == "different_vendor" and mine.profile != other.profile and (not mine.creator or not other.creator):
        text += "; a creator is unknown, so not proven different"
    return text


def result_worker(events: list[Any], step_path: str, own: bool) -> WorkerIdentity | None:
    """The worker behind ``step_path``'s current result, from the record.

    For the step itself (``own``) that is its latest attempt; for an ancestor,
    the attempt recorded in its last ``step_passed``.
    """
    attempt = None
    for ev in reversed(events):
        if ev.step_path != step_path:
            continue
        if own and ev.type == "dispatched":
            attempt = ev.attempt
            break
        if not own and ev.type == "step_passed":
            attempt = ev.attempt
            break
    if attempt is None:
        return None
    for ev in reversed(events):
        if ev.type == "worker_selected" and ev.step_path == step_path and ev.attempt == attempt:
            return identity_from_record(ev.data)
    return None


# ---------------------------------------------------------------------------
# Eligibility
# ---------------------------------------------------------------------------


@dataclass
class Eligibility:
    step_path: str
    eligible: list[dict[str, Any]] = field(default_factory=list)  # [{profile, adapter, vendor, reasons}]
    excluded: list[dict[str, Any]] = field(default_factory=list)  # [{profile, reasons}]

    def names(self) -> list[str]:
        return [e["profile"] for e in self.eligible]

    def reasons_for(self, name: str) -> list[str]:
        for e in self.excluded:
            if e["profile"] == name:
                return e["reasons"]
        return []

    def as_dict(self) -> dict[str, Any]:
        return {"step_path": self.step_path, "eligible": self.eligible, "excluded": self.excluded}


def is_person_step(step: Step) -> bool:
    """A step for a person: one that requires ``human_judgment`` (only a person's profile has it, §5.6)."""
    return step.requires is not None and "human_judgment" in step.requires.capabilities


def eligible_workers(
    step: Step,
    step_path: str,
    profiles: dict[str, WorkerProfile],
    vocab: Vocabulary,
    *,
    events: list[Any] | None = None,
    preferences: Preferences | None = None,
    source_path: str | None = None,
    source_own: bool | None = None,
    sources: dict[str, tuple[str, bool | None]] | None = None,
    independence_waiver: str | None = None,
    person_steps: str | None = None,
    put_back: dict[str, list[str]] | None = None,
) -> Eligibility:
    """The ordered eligible profiles with reasons, and every exclusion with its reasons.

    ``sources`` maps each step of ``independence.from_step`` to ``(step path, own)``: the path of its result (inside a
    group: the sibling in the same instance and iteration) and whether that is the step's own attempt (``None``: when
    it names the step itself). A step it does not map defaults to its id. ``source_path`` and ``source_own`` give the
    same for the first step, for callers naming only one.
    ``person_steps`` is who the project policy says does person steps (``owner`` or a
    name, Decision 0174): a step for a person goes to that person's profile only.
    ``put_back`` maps a profile to the tiers at which its route was put back (``assessment.py``; Decision 0182, item 2):
    for routing it is one tier below the lowest of them until the owner promotes it.
    """
    prefs = preferences or Preferences()
    out = Eligibility(step_path)
    indep: Independence | None = step.independence
    others: list[tuple[str, WorkerIdentity]] = []  # (step it must be independent of, the worker of its result)
    if indep is not None and events is not None:
        for i, from_step in enumerate(indep.steps):
            path, own = (sources or {}).get(from_step, (source_path if i == 0 else None, source_own if i == 0 else None))
            own = from_step == step.id if own is None else own
            worker = result_worker(events, path or (step_path if own else from_step), own)
            if worker is not None:
                others.append((from_step, worker))

    kept: dict[str, dict[str, Any]] = {}
    person_step = is_person_step(step)
    for name in sorted(profiles):
        p = profiles[name]
        if p.builtin_person() and not person_step:
            continue  # Baton's own profile for a person does only the steps for a person, so it is not listed (0174)
        reasons = requirement_gaps(step.requires, step.workspace, p, vocab)
        waived = False
        for from_step, other in others:
            if indep is not None and same_at(indep.level, identity_of(name, p), other):
                if independence_waiver is None:
                    reasons.append(independence_reason(indep.level, from_step, identity_of(name, p), other))
                else:
                    waived = True
        if p.adapter == "program":
            reasons.append("the program adapter runs a recipe's own program steps only (§5.9)")
        back = (put_back or {}).get(name) or []
        if back and step.requires is not None:
            need = step.requires.tier or vocab.tiers[0]
            hit = [t for t in back if vocab.tier_rank(need) >= vocab.tier_rank(t)]
            if hit:
                reasons.append(f"put back at {hit[0]} after failing {hit[0]} steps it was tried on: treated as below {hit[0]} until promoted "
                               f"(`baton workers standing {name} --tier {hit[0]} --promote`)")
        if person_steps and p.adapter == "manual" and person_step and p.person != person_slug(person_steps):
            reasons.append(f"the project policy says {person_steps} does the steps for a person "
                           "(`baton policy set --person-steps` with the owner's words changes it)")
        if name in prefs.exclude:
            reasons.append("turned off for this machine (~/.baton/preferences.yaml; `baton workers prefs --include`)"
                           if prefs.excluded_by_machine(name) else "excluded by preferences.yaml")
        if p.switched_off():
            reasons.append(f"its provider account {p.resource!r} is switched off (`baton workers enable {p.resource}`)")
        if p.quota_until() is not None:
            reasons.append(f"quota exhausted until {p.quota_until().strftime('%Y-%m-%d %H:%M UTC')}")
        if p.busy_until() is not None:
            reasons.append(f"its model was at capacity; tried again from {p.busy_until().strftime('%Y-%m-%d %H:%M UTC')}")
        if reasons:
            out.excluded.append({"profile": name, "reasons": reasons})
            continue
        why = ["meets requirements"]
        caps = {c: p.capability_state(c) for c in needed_capabilities(step.requires, step.workspace)}
        verified = [c for c, st in caps.items() if st == "verified"]
        if verified:
            why.append(f"verified here: {', '.join(verified)}")
        by_runner = [c for c in caps if p.provided_by_runner(c)]
        if by_runner:
            why.append(f"Baton's runner provides: {', '.join(by_runner)}")
        if waived and indep is not None:
            why.append(f"not independent of {indep.named()} ({indep.level}), waived for one dispatch ({independence_waiver})")
        elif others and indep:
            why.append(f"independent of {' and '.join(f for f, _ in others)} ({indep.level})")
        kept[name] = {**route_summary(name, p), "capabilities": caps, "reasons": why}

    ordered: list[str] = []
    for name in prefs.prefer.by_step.get(step_path, prefs.prefer.by_step.get(step.id, [])):
        if name in kept and name not in ordered:
            ordered.append(name)
            kept[name]["reasons"].append(f"preferred for step {step.id}")
    for cap in step.requires.capabilities if step.requires else []:
        for name in prefs.prefer.by_capability.get(cap, []):
            if name in kept and name not in ordered:
                ordered.append(name)
                kept[name]["reasons"].append(f"preferred for {cap}")
    # Among the rest, more of the step's capabilities verified first, then by name (0084).
    rest = [n for n in kept if n not in ordered]

    def verified_first(n: str) -> tuple[int, str]:
        return (-sum(st == "verified" for st in kept[n]["capabilities"].values()), n)

    if prefs.cheapest_first:  # the default: cost first, then as before (0115, 0181)
        ordered += sorted(rest, key=lambda n: (price_rank(profiles[n]), *verified_first(n)))
    else:  # --verified-first: the order before 0181
        ordered += sorted(rest, key=verified_first)
    for n in ordered:
        kept[n]["cost"] = cost_label(profiles[n])
        kept[n]["reasons"].append(f"cost: {kept[n]['cost']}")
    out.eligible = [kept[n] for n in ordered]
    return out


# ---------------------------------------------------------------------------
# Web steps (§13.4; 2026-11-capability-confidence criterion 10)
# ---------------------------------------------------------------------------

#: What to tell the owner when a step needs the web and no worker here has it.
WEB_ADVICE = (
    "Some steps of this work search the web, and no worker on this machine can. The simplest fix is a subscription "
    "coding assistant: install Claude Code (then run `claude` once and log in) or the Codex CLI (then `codex login`), "
    "and run `baton workers setup`. Baton turns on their web tools for exactly the steps that need them. "
    "An API model whose provider's own web search Baton can use (Anthropic's, billed per search) also does these steps."
)


def person_steps(recipe: Any) -> list[str]:
    """Paths of a recipe's steps for a person (``is_person_step``), groups included (Decision 0174)."""
    from .models import Group

    out: list[str] = []

    def visit(nodes: list[Any], prefix: str) -> None:
        for n in nodes:
            if isinstance(n, Group):
                visit(n.steps, f"{prefix}{n.id}/")
            elif isinstance(n, Step) and is_person_step(n):
                out.append(f"{prefix}{n.id}")

    visit(recipe.steps, "")
    return out


def web_steps(recipe: Any) -> list[str]:
    """Paths of a recipe's steps that require ``web_access``, groups included."""
    from .models import Group

    out: list[str] = []

    def visit(nodes: list[Any], prefix: str) -> None:
        for n in nodes:
            if isinstance(n, Group):
                visit(n.steps, f"{prefix}{n.id}/")
            elif isinstance(n, Step) and n.requires is not None and "web_access" in n.requires.capabilities:
                out.append(f"{prefix}{n.id}")

    visit(recipe.steps, "")
    return out


def web_capable(profiles: dict[str, WorkerProfile]) -> list[str]:
    """Profiles that claim ``web_access`` with any state but ``absent`` (0084)."""
    return sorted(n for n, p in profiles.items() if p.claims("web_access") and p.capability_state("web_access") != "absent")


def web_advice(recipe: Any, profiles: dict[str, WorkerProfile]) -> dict[str, Any] | None:
    """``{steps, advice}`` when ``recipe`` has web steps and no profile here can do the web; else ``None``."""
    steps = web_steps(recipe)
    if not steps or web_capable(profiles):
        return None
    return {"recipe": recipe.ref, "steps": steps, "advice": WEB_ADVICE}
