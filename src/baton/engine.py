"""The Director API (§13.1), shared by the CLI and (later) the MCP server.

Only this module sequences step events: ``packet.py`` builds packets and
``intake.py`` evaluates results and gates, and the functions here turn their
answers into transitions, one event each (§8.1).

The module-level functions are the core of a step's life over one run
context: ``start`` → ``begin_attempt`` (packet built, attempt dispatched and
running) → the worker writes ``result/`` → ``submit`` (intake and gates) →
``decide`` for owner decisions. ``Api`` wraps them for a whole project:
vendored recipes, profiles and adapters, leases, records and checkpoint
commits, resume and check.

Failure handling: a rejected result, a failed blocking gate, a ``failed``
worker or a rejected human gate sends the step back to ``ready`` while
attempts remain (the next packet carries the reasons as ``prior_feedback``),
and to ``escalated`` once ``max_attempts`` is used. A ``blocked`` result and a
gate that cannot be configured escalate at once.
"""

from __future__ import annotations

import hashlib
import json
import re
import socket
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta, timezone
from pathlib import Path, PurePosixPath
from typing import Any, Callable

from jsonschema import Draft202012Validator

from . import __version__, classify, diag, groups, labels, refs, reviews, tailoring, verdicts, versions
from .intake import rating_signal_problems, read_result, run_script_gate
from .models import FindingsGate, Group, HumanGate, Plan, ProgramVerdictGate, Protect, ReviewGate, SchemaGate, ScriptGate, Step, WorkerProfile, recorded_questions
from .models import role_listing as _role_listing
from .packet import (
    PROTOCOL,
    BuiltPacket,
    EngineError,
    HandoffError,  # noqa: F401 - re-exported for callers
    RunContext,
    build_packet,
    gate_included,
    when_unbound_applies,
    for_applies,
    node_for,
    remove_tree,
    revision_of,
    runner_tools_for,
    view_of,
)
from .recipe import LoadedRecipe, build_plan, load_recipe
from .routing import identity_record, included as route_included
from .redact import redact_text
from .runner_tools import DEFAULT_TOOL_CALLS, SEARCH_KEY_VAR
from .state import SATISFIES_DEPS, IllegalTransition
from .store import Store, StoreError, canonical_json
from .supervisor import ChildResult

__all__ = [
    "Api", "EngineError", "HandoffError", "IntegrityError", "Outcome", "RunContext",
    "abandon_run", "begin_attempt", "bind", "decide", "disposition", "escalate_no_worker", "waive", "finish_child", "open_run", "pending_decisions", "plan",
    "resolve_effort",
    "refresh", "restart_review", "retriage", "revise", "start", "submit",
]


def plan(recipe: str | Path, level: str | None = None, ratings: dict[str, str] | None = None) -> Plan:
    """The step and gate table for a recipe directory: per level, or per axis and for given ratings. Raises ``RecipeError``."""
    return build_plan(load_recipe(recipe), level=level, ratings=ratings)


@dataclass
class Outcome:
    """What happened to a step after ``submit`` or ``decide``."""

    step_path: str
    attempt: int
    outcome: str  # passed | needs_human | needs_review | retry | escalated | abandoned | next_iteration | iteration_limit | revised | recorded | waived | waiver_pending | waiting | skipped
    reasons: list[str] = field(default_factory=list)
    ready: list[str] = field(default_factory=list)  # steps that became ready as a result
    run_completed: bool = False


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


def start(
    store: Store,
    recipe: LoadedRecipe,
    inputs: dict[str, Any],
    *,
    title: str | None = None,
    run_id: str | None = None,
    project: dict[str, Any] | None = None,
    actor: str = "director",
    work_item: dict[str, Any] | None = None,
    owner_roles: set[str] | frozenset[str] = frozenset(),
    workstream: tuple[str, dict[str, Any]] | None = None,
    standing: list[tuple[Any, list[dict[str, Any]], str | None]] | None = None,
    aliases: Any = None,
) -> RunContext:
    """Validate run inputs, open a run pinned to this recipe, and ready its first steps.

    ``work_item`` adds the project-level facts of ``run_started`` (§8.9):
    ``kind``, ``slug``, ``branch``. ``owner_roles``: the roles the owner binds
    as the run starts (recorded by the caller just after), which count as bound.

    ``workstream``: ``(id, entry)``, the named workstream in force the run belongs to; without it the run gets its
    implicit one (Decision 0211). Either way ``run_started.workstream`` pins it, and the run keeps its intrinsic records
    plus the optional ones the workstream selected (§8.6; Decisions 0205, 0208). ``project`` is then already overlaid
    with the workstream's paths. ``standing``: the workstream's own ``bind`` entries, checked or resolved by the caller,
    as ``(role, documents, from)``, bound here (``bound_by: workstream``, with ``from: <workstream>.<role>`` for a
    binding to another workstream's record). ``aliases``: the recipe's role renames (``renames.Aliases``), so a standing
    record an earlier version kept under another name or path carries on (Decision 0213 Q5).

    A continuing recipe's standing roles are bound here, without asking, to their latest accepted version
    (``bound_by: continuity``); those with no record are ``roles_to_establish``. A recipe that is continuing or uses
    ``when_unbound`` records ``roles_unbound``, the roles with no document at the start (§5.5, §8.6; Decision 0196).
    """
    if not isinstance(inputs, dict):
        raise EngineError("run.inputs_invalid", "run inputs must be a JSON object")
    if recipe.recipe.run_inputs is not None:
        schema = recipe.schemas[recipe.recipe.run_inputs.schema_]
        v = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
        errors = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in v.iter_errors(inputs)]
        if errors:
            raise EngineError("run.inputs_invalid", "run inputs do not match the recipe's schema: " + "; ".join(errors))
    blob = canonical_json(inputs).encode("utf-8")
    data = {
        "title": title if title is not None else inputs.get("title"),
        "recipe": recipe.recipe.ref,
        "recipe_sha256": recipe.sha256,
        "runtime": __version__,
        "formats": {"events": versions.current_format("events"), "packet": PROTOCOL, "recipe": recipe.recipe.format},
        "capabilities_vocab": recipe.recipe.capabilities_vocab,
        "max_attempts": recipe.recipe.defaults.max_attempts,
        **({"step_max_attempts": program_attempts} if (program_attempts := program_step_attempts(recipe)) else {}),  # only with program steps
        "inputs_sha256": hashlib.sha256(blob).hexdigest(),
        **(work_item or {}),
    }
    from . import policy

    policy_sha = policy.pin(store)  # the policy this run is under (§13.7; Decision 0143)
    if policy_sha is not None:
        data["policy_sha256"] = policy_sha
    from . import documents

    from . import workstreams

    r = recipe.recipe
    run_id = run_id or store.new_run_id()
    wid, entry = workstream if workstream is not None else ("", None)
    data["workstream"] = workstreams.pin(wid, entry, r, run_id)
    if r.optional_roles():  # the records this run keeps (§5.1, §8.6; Decision 0205): intrinsic, and those its workstream selected
        active = workstreams.active_records(r, entry)
        data["records_active"] = sorted(active)
        r = r.with_records(active)
    pre_bound = set(owner_roles) | {role.role for role, _, _ in standing or []}
    previous = None
    if r.continuing and aliases is not None:
        names = {o.role: aliases.names_of(o.role) for o in r.standing_outputs() if not o.bundle}
        previous = documents.previous_standing(store, data["workstream"]["id"], r.ref, names)
    auto, establish = documents.continuity_bindings(store, r, project or {}, pre_bound, previous)
    if r.continuing or uses_when_unbound(r):
        data["roles_unbound"] = sorted({p.role for p in r.project_inputs} - pre_bound - set(auto))
    if r.continuing:
        data["roles_to_establish"] = establish
    log = store.start_run(data, actor=actor, run_id=run_id)
    log.cas.put(blob)  # the run directory exists only once the run has started
    ctx = RunContext(store, log.run_id, recipe, project or {})
    for role, entries, src in standing or []:
        documents.record_workstream_binding(ctx, role, entries, wid, src)
    for role_name, entry in auto.items():
        role = r.role(role_name)
        assert role is not None  # a standing role is a project_inputs role (§5.3)
        documents.record_continuity_binding(ctx, role, entry)
    refresh(ctx)
    return ctx


def truthy(value: Any) -> bool:
    """``only_if``'s test (Decision 0201): true, a non-zero number, or a non-empty string, list or object."""
    if isinstance(value, bool):
        return value
    if isinstance(value, (int, float)):
        return value != 0
    if isinstance(value, (str, list, dict)):
        return len(value) > 0
    return False


def only_if_holds(ctx: RunContext, raw: str) -> bool:
    """Whether ``only_if``'s value is truthy in this run: the source's accepted output at the path; a skipped source,
    or a path its output lacks, is not (§5.5; Decision 0201)."""
    ref = refs.parse(raw)
    reg = ctx.record().registered(ref.step or "")
    if reg is None or not reg.get("output_sha256"):
        return False
    value: Any = json.loads(ctx.log.cas.read(reg["output_sha256"]))
    for seg in ref.path:
        if isinstance(value, dict) and seg in value:
            value = value[seg]
        elif isinstance(value, list) and seg.isdigit() and int(seg) < len(value):
            value = value[int(seg)]
        else:
            return False
    return truthy(value)


def uses_when_unbound(recipe: Any) -> bool:
    """Whether any step, group or gate of the recipe declares ``when_unbound`` (§5.5)."""
    def walk(nodes: list[Any]) -> bool:
        for n in nodes:
            if n.when_unbound is not None:
                return True
            if isinstance(n, Group):
                if walk(n.steps):
                    return True
            elif any(g.when_unbound is not None for g in n.gates):
                return True
        return False

    return walk(recipe.steps)


def open_run(store: Store, run_id: str, recipe: LoadedRecipe, project: dict[str, Any] | None = None) -> RunContext:
    """A context for an existing run. The recipe must be the exact package the run is pinned to."""
    ctx = RunContext(store, run_id, recipe, project or {})
    started = ctx.record().started
    if started.get("recipe") != recipe.recipe.ref or started.get("recipe_sha256") != recipe.sha256:
        raise EngineError(
            "run.recipe_mismatch",
            f"run {run_id} is pinned to {started.get('recipe')} ({started.get('recipe_sha256')}); "
            f"got {recipe.recipe.ref} ({recipe.sha256})",
        )
    return ctx


def awaiting_baseline(events: list[Any], *, kind: str = "work_item") -> bool:
    """Whether a run waits for its adoption's baseline (§11.1).

    ``work_item``: a run created by adoption (it readies only its triage step
    until then). ``adoption``: the adoption run itself (it completes only then).
    """
    if not events or events[0].type != "run_started":
        return False
    d = events[0].data
    if kind == "adoption" and d.get("kind") != "adoption":
        return False
    if kind == "work_item" and not d.get("adoption"):
        return False
    return not any(e.type == "baseline_established" for e in events)


#: ``importer(path, node, frame) -> step_imported data | None``: a seed for a step about to be readied (§11.4).
Importer = Callable[[str, Step, "groups.Frame | None"], "dict[str, Any] | None"]


def refresh(ctx: RunContext, importer: Importer | None = None) -> list[str]:
    """Move the run forward as far as the record allows; complete it when every top-level node is done.

    Readies every step (top level or inside a group's current iteration) whose
    dependencies are satisfied. ``stale`` steps are left stale: once their
    dependencies pass they are runnable (dispatch re-runs them, or the owner
    confirms them, §8.1);
    expands and re-expands groups; starts instances as ``concurrency`` allows;
    ends iterations judged unmet and starts the next one, or escalates at
    ``max_iterations`` (§8.5). Steps with ``applies_to`` wait until a
    complexity level is set, and are then marked ``skipped`` when it excludes
    them (§5.5). A run created by adoption readies only its triage step until
    its baseline is established; an adoption run completes only then (§11.1).
    ``importer`` turns a step about to be readied into ``step_imported`` (the
    baseline's seeds, §11.4). One event at a time, each from a fresh view.
    """
    log = ctx.log
    if log.state().state != "active":
        return []
    reopened = _finish_corrections(ctx)  # authorized returns whose affected work has settled (§8.5)
    from . import publish

    publish.publish_due(ctx)  # step_passed → publish, before dependents move on (§8.10)
    from . import handoff

    handoff.record_due(ctx)  # what accepted or skipped producing steps hand on (§8.7)
    from . import acceptance

    acceptance.record_candidates(ctx)  # a deferred record's draft, saved before anything reads it (§10.4)
    acceptance.accept_due(ctx)  # a checked set whose accepting step passed is handed on, all or none (§10.4)
    acceptance.finish(ctx)  # what an accepted set still owes on disk after an interruption, and only that
    readied: list[str] = list(reopened)
    events = log.events()
    if importer is None:
        importer = _baseline_importer(ctx, events)
    hold = awaiting_baseline(events)
    nodes = ctx.recipe.recipe.steps
    if hold:
        cx = ctx.recipe.recipe.complexity
        nodes = [n for n in nodes if cx is not None and n.id == cx.triage_step]
    while _advance(ctx, view_of(ctx), nodes, None, readied, importer):
        pass
    from .frame import awaiting_selection

    if hold or awaiting_baseline(events, kind="adoption") or awaiting_selection(ctx, events):
        return readied
    view = view_of(ctx)
    if all(view.node_state(n, n.id, None) in SATISFIES_DEPS for n in ctx.recipe.recipe.steps) and not publish.outstanding(ctx):
        handoff.record_due(ctx)  # a step skipped in this pass hands its records on unchanged
        acceptance.record_candidates(ctx)
        acceptance.accept_due(ctx)
        acceptance.finish(ctx)
        if not handoff.missing(ctx) and not acceptance.unresolved(ctx) and not acceptance.unfinished(ctx):  # handed on (§8.7, §10.4)
            handoff.release_all(ctx, "completed")  # its role leases go with it (§8.9)
            log.append("run_completed")  # a pending publish conflict or drift holds completion (§10.4, §10.5)
    return readied


def _baseline_importer(ctx: RunContext, events: list[Any]) -> Importer | None:
    """Seeds the run's baseline holds, imported as their steps come due (§11.4).

    The seeds are data in ``baseline_established``, so an instance that starts
    later (``concurrency``) still has its finished steps imported, never re-run.
    Only steps with no events of their own, and only in an instance's first
    iteration, are imported.
    """
    ev = next((e for e in events if e.type == "baseline_established" and e.data.get("seeds")), None)
    if ev is None:
        return None
    seeds = {(x["step"], x.get("item")): x["data"] for x in ev.data["seeds"]}

    def imp(path: str, node: Step, frame: groups.Frame | None) -> dict[str, Any] | None:
        if path in ctx.log.state().steps:
            return None
        if frame is None:
            key: tuple[str, int | None] = (node.id, None)
        else:
            if "/" in frame.group_path or frame.iteration != 1:
                return None  # seeds reach one level of groups, first iterations only
            idx = None
            if frame.group.foreach:
                exp = view_of(ctx).expansion(frame.group_path) or {}
                if exp.get("mode") == "foreach":
                    idx = next((i for i, it in enumerate(exp.get("items") or []) if it["id"] == frame.instance), None)
            key = (f"{frame.group.id}/{node.id}", idx)
        data = seeds.get(key)
        return dict(data) if data is not None else None

    return imp


def _advance(
    ctx: RunContext, view: groups.View, nodes: list[Any], frame: groups.Frame | None, readied: list[str], importer: Importer | None = None,
) -> bool:
    """Append the next event this scope calls for; ``True`` if one was appended."""
    unbound = ctx.record().unbound_roles() if any(n.when_unbound is not None for n in nodes) else None
    active = ctx.record().records_active() if any(n.for_ is not None for n in nodes) else None
    for node in nodes:
        path = groups.child_path(frame, node.id)
        if not for_applies(node, active):  # the run's workstream left its records inactive (§5.5; Decision 0205)
            if view.rs.step(path).state == "blocked_on_deps" and (isinstance(node, Step) or view.expansion(path) is None):
                ctx.log.append("step_skipped", step_path=path, data={"cause": "record_inactive", "roles": list(node.for_)})
                return True
            continue
        if not when_unbound_applies(node, unbound):  # decided by the run's start, before any rating (§5.5)
            if view.rs.step(path).state == "blocked_on_deps" and (isinstance(node, Step) or view.expansion(path) is None):
                ctx.log.append("step_skipped", step_path=path, data={"cause": "when_unbound", "roles": list(node.when_unbound)})
                return True
            continue
        if node.applies_to is not None:
            if view.ratings is None:
                continue  # waits for triage (§5.5)
            if not tailoring.applies(node.applies_to, view.ratings):
                if view.rs.step(path).state == "blocked_on_deps" and (isinstance(node, Step) or view.expansion(path) is None):
                    data = {**tailoring.as_data(ctx.recipe.recipe.complexity, view.ratings), "cause": "complexity"}
                    ctx.log.append("step_skipped", step_path=path, data=data)
                    return True
                continue
        if not view.deps_met(node, frame):
            continue
        if node.only_if is not None and not only_if_holds(ctx, node.only_if):  # an owner's answer (§5.5; Decision 0201)
            if _switched_off(view, node, path):
                ctx.log.append("step_skipped", step_path=path, data={"cause": "only_if", "only_if": node.only_if})
                return True
            continue
        if isinstance(node, Step):
            state = view.rs.step(path).state
            if state == "blocked_on_deps":
                seed = importer(path, node, frame) if importer is not None else None
                if seed is not None:
                    waivers = seed.pop("waivers", [])
                    ctx.log.append("step_imported", actor="human", step_path=path, data=seed)
                    for w in waivers:  # proposed by the baseline: a gate passed outside Baton without evidence (§11.4)
                        ctx.log.append("gate_waived", actor="human", step_path=path, data={**w, "scope": "imported"})
                    return True
                ctx.log.append("step_ready", step_path=path, data={})
                readied.append(path)
                return True
        elif _advance_group(ctx, view, node, path, frame, readied, importer):
            return True
    return False


def _switched_off(view: groups.View, node: Any, path: str) -> bool:
    """Whether ``only_if``, decided now, skips the node: one that has not run, or one that ran for an earlier answer of the
    owner's and would run again (stale, ready or escalated). Work in flight is let finish."""
    if isinstance(node, Step):
        return view.rs.step(path).state in ("blocked_on_deps", "stale", "ready", "escalated")
    return view.rs.step(path).state == "blocked_on_deps" and not any(
        s.state in groups.IN_FLIGHT for p, s in view.rs.steps.items() if p.startswith(f"{path}/"))


def _advance_group(
    ctx: RunContext, view: groups.View, group: Group, path: str, outer: groups.Frame | None, readied: list[str], importer: Importer | None = None,
) -> bool:
    log = ctx.log
    if view.needs_expansion(group, path, outer):
        data = view.build_expansion(group, path, outer)
        log.append("group_expanded", step_path=path, data=data)
        if data.get("changed"):
            # Same id, changed item: the instance's accepted work is stale and re-runs (§8.5).
            fresh = view_of(ctx)
            for inst in data["changed"]:
                f = fresh.frame(group, path, inst)
                for p in fresh.effective_paths(f) if f else []:
                    if fresh.rs.step(p).state in ("passed", "imported"):
                        log.append("step_stale", step_path=p, data={"cause": "item_changed", "instance": f"{path}/{inst}"})
        return True
    items = view.live_items(path)
    active = sum(1 for i in items if view.instance_state(group, path, i["id"]) in ("active", "escalated"))
    for item in items:
        ipath = f"{path}/{item['id']}"
        state = view.instance_state(group, path, item["id"])
        if state == "not_started":
            if active < group.concurrency:
                first: dict[str, Any] = {"iteration": 1, "from": group.steps[0].id}
                if group.max_iterations is not None:
                    first["ceiling"] = group.max_iterations
                log.append("iteration_started", step_path=ipath, data=first)
                return True
            continue
        if state in ("abandoned", "superseded", "escalated", "passed"):
            continue
        f = view.frame(group, path, item["id"])
        assert f is not None
        failed = view.judged_failed(f)
        if failed is not None:
            lim = view.limit_for(ipath, failed)
            if lim is not None:
                grant = view.unfinished_grant(ipath, lim)
                if grant is None:
                    continue
                # The owner's grant was recorded but the call ended before the next iteration started: finish it.
                log.append("iteration_started", step_path=ipath, data=_granted_iteration(group, lim, grant))
                return True
            cur = (view.current_iteration(ipath) or (1, 0))[0]
            ceiling = view.ceiling(group, ipath)
            reasons = (failed.data.get("condition") or {}).get("reasons") or []
            if ceiling is not None and cur >= ceiling:
                log.append(
                    "iteration_limit_reached", step_path=ipath,
                    data={"iteration": cur, "max_iterations": group.max_iterations, "ceiling": ceiling, "judged": failed.step_path,
                          "judged_seq": failed.seq, "reasons": reasons},
                )
            else:
                nxt: dict[str, Any] = {"iteration": cur + 1, "from": group.repeat_from or group.steps[0].id, "after": failed.step_path}
                if ceiling is not None:
                    nxt["ceiling"] = ceiling
                log.append("iteration_started", step_path=ipath, data=nxt)
            return True
        if _advance(ctx, view, group.steps, f, readied, importer):
            return True
    return False


def _granted_iteration(group: Group, limit: Any, decision: Any) -> dict[str, Any]:
    """The next iteration an owner's grant at an iteration limit starts (Decision 0228).

    A grant records its resulting ceiling. One recorded before exact extensions has none: it renewed the full
    allowance, so its iteration keeps that rule (``budget_base``) and the ceiling it implies (§14.2).
    """
    cur = int(limit.data["iteration"])
    d = decision.data
    data: dict[str, Any] = {"iteration": cur + 1, "from": group.repeat_from or group.steps[0].id, "after_decision": True,
                            "decision_seq": decision.seq}
    if isinstance(d.get("ceiling_after"), int):
        data["ceiling"] = d["ceiling_after"]
    else:
        data["budget_base"] = cur
        data["ceiling"] = cur + int(group.max_iterations or 0)
        data["legacy_grant"] = True
    if d.get("note"):
        data["note"] = d["note"]
    return data


def _completed(ctx: RunContext) -> bool:
    return ctx.log.state().state == "completed"


# ---------------------------------------------------------------------------
# Tailoring: triage, complexity levels, re-triage (§5.5)
# ---------------------------------------------------------------------------


def _is_triage(ctx: RunContext, step_path: str) -> bool:
    cx = ctx.recipe.recipe.complexity
    return cx is not None and step_path == cx.triage_step


def _triage_output(ctx: RunContext, step_path: str, n: int) -> dict[str, Any]:
    sha = _registered(ctx, step_path, n).get("output_sha256")
    out = json.loads(ctx.log.cas.read(sha)) if sha else {}
    return out if isinstance(out, dict) else {}


def pending_retriage(events: list[Any]) -> Any:
    """The open ``retriage_requested`` event, if a re-triage waits to be applied or rejected."""
    req = None
    for e in events:
        if e.type == "retriage_requested":
            req = e
        elif req is not None and (e.type == "retriage_applied" or (e.type == "step_passed" and e.data.get("retriage_rejected"))):
            req = None
    return req


def _reasons_of(out: dict[str, Any]) -> list[str]:
    r = out.get("reasons")
    if isinstance(r, list):
        return [str(x) for x in r]
    return [str(r)] if isinstance(r, str) and r else []


def _rated(cx: Any, ratings: dict[str, str], reasons: Any = None) -> str:
    """``discovery low (one known fix); assurance high (touches authorization)``, for the owner's prompt."""
    return "; ".join(f"{a} {v}" + (f" ({reasons[a]})" if isinstance(reasons, dict) and reasons.get(a) else "") for a, v in ratings.items())


def _floor_sha(ctx: RunContext, step_path: str, n: int, req: Any) -> str | None:
    """The policy whose floors apply to this triage result (§5.5; Decisions 0143, 0151): the one the owner's
    gate was opened under, else the current one for a re-triage, else the one pinned at the run's start."""
    from . import policy

    gate = next((e for e in reversed(ctx.record().attempt_events(step_path, n))
                 if e.type == "human_gate_opened" and e.data.get("gate") == "triage" and "policy_sha256" in e.data), None)
    if gate is not None:
        return gate.data["policy_sha256"]
    if req is not None:
        return policy.pin(ctx.store)
    return ctx.record().started.get("policy_sha256")


def _floored(ctx: RunContext, step_path: str, n: int, req: Any, ratings: dict[str, str]) -> tuple[dict[str, str], list[dict[str, Any]], str | None]:
    """The worker's ratings raised to the project's floors, what was raised, and the policy's hash."""
    from . import policy

    sha = _floor_sha(ctx, step_path, n, req)
    raised, applied = policy.floored(ctx.store, sha, ctx.recipe.recipe.id, ctx.recipe.recipe.complexity, ratings)
    return raised or ratings, applied, sha


def _triage_gate(ctx: RunContext, step_path: str, n: int) -> Outcome | None:
    """The implicit approval of a triage result (§5.5, §18 #8); ``None`` when none is needed (or it passed)."""
    if not _is_triage(ctx, step_path):
        return None
    log = ctx.log
    events = log.events()
    record = ctx.record()
    if any(e.type == "gate_passed" and e.data.get("gate") == "triage" for e in record.attempt_events(step_path, n)):
        return None
    if awaiting_baseline(events):
        return None  # the baseline approves the level (§11.5)
    cx = ctx.recipe.recipe.complexity
    assert cx is not None
    out = _triage_output(ctx, step_path, n)
    ratings, reasons = tailoring.from_output(cx, out)
    req = pending_retriage(events)
    if req is None and record.ratings() is not None:
        return None
    from . import policy

    ratings, applied, policy_sha = _floored(ctx, step_path, n, req, ratings)
    if req is None and tailoring.auto_approves(cx, ratings):
        return None  # a raised rating is above the lowest, so it never gets here
    raised = (" " + policy.floor_note(applied)) if applied else ""
    if not tailoring.is_multi(cx):
        level = ratings[tailoring.LEVEL_AXIS]
        why = _reasons_of(out)
        because = f" because: {'; '.join(why)}" if why else ""
        if req is not None:
            prev = req.data.get("previous_level")
            prompt = (f"Re-triage ({req.data.get('reason')}): apply level {level!r} instead of {prev!r}{because}?{raised} "
                      f"Approve applies it to steps not yet started; reject keeps {prev!r}.")
        elif applied:
            prompt = (f"Triage rated this work {applied[0]['rated']!r} (levels: {', '.join(cx.levels)}){because}.{raised} "
                      f"Approve level {level!r}? (Reject: triage is tried again with your note.)")
        else:
            prompt = f"Triage rated this work {level!r} (levels: {', '.join(cx.levels)}){because}. Approve this level? (Reject: triage is tried again with your note.)"
    elif req is not None:
        prev = req.data.get("previous_ratings") or {}
        changed = {a: v for a, v in ratings.items() if prev.get(a) != v}
        kept = {a: v for a, v in ratings.items() if prev.get(a) == v}
        change = "; ".join(f"{a} from {prev.get(a)} to {v}" + (f" ({reasons[a]})" if reasons.get(a) else "") for a, v in changed.items())
        asked = f" of {', '.join(req.data['axes'])}" if req.data.get("axes") else ""
        prompt = (f"Re-triage{asked} ({req.data.get('reason')}): " + (f"change {change}" if changed else "keep every rating")
                  + (f"; keep {_rated(cx, kept)}" if changed and kept else "")
                  + f"?{raised} Approve applies the ratings to steps not yet started; reject keeps the current ratings.")
    else:
        prompt = (f"Triage rated this work: {_rated(cx, ratings, reasons)}.{raised} Approve these ratings? "
                  "(Reject: triage is tried again with your note.)")
    data = {"gate": "triage", "type": "triage", "implicit": True, "advisory": False, "prompt": prompt, "ref": step_path,
            **tailoring.as_data(cx, ratings)}
    if policy_sha is not None:
        data["policy_sha256"] = policy_sha
    if applied:
        data["floors_applied"] = applied
    if req is not None:
        data["retriage"] = True
    log.append("human_gate_opened", step_path=step_path, attempt=n, data=data)
    return Outcome(step_path, n, "needs_human", [prompt])


def _apply_triage(ctx: RunContext, step_path: str, n: int) -> None:
    """After the triage step passed: set the ratings, or apply a re-triage (§5.5)."""
    if not _is_triage(ctx, step_path):
        return
    events = ctx.log.events()
    if awaiting_baseline(events):
        return
    cx = ctx.recipe.recipe.complexity
    out = _triage_output(ctx, step_path, n)
    ratings, reasons = tailoring.from_output(cx, out)
    approved = next((e for e in ctx.record().attempt_events(step_path, n) if e.type == "human_decision" and e.data.get("gate") == "triage"), None)
    req = pending_retriage(events)
    if req is None and ctx.record().ratings() is not None:
        return
    ratings, applied, policy_sha = _floored(ctx, step_path, n, req, ratings)
    floors = {**({"policy_sha256": policy_sha} if policy_sha is not None else {}), **({"floors_applied": applied} if applied else {})}
    if req is not None:
        _apply_retriage(ctx, ratings, req, approved.seq if approved else None, reasons if tailoring.is_multi(cx) else None, floors)
        return
    data: dict[str, Any] = {**tailoring.as_data(cx, ratings), "approval": "owner" if approved else "auto", **floors}
    if approved is not None:
        data["decision_seq"] = approved.seq
    if tailoring.is_multi(cx):
        data["reasons"] = reasons
    elif _reasons_of(out):
        data["reasons"] = _reasons_of(out)
    ctx.log.append("complexity_set", step_path=step_path, data=data)


def _not_started(st: Any) -> bool:
    return st.state == "blocked_on_deps" or (st.state == "ready" and st.attempt == 0)


def _apply_retriage(ctx: RunContext, level: dict[str, str], req: Any, decision_seq: int | None, reasons: Any = None,
                    floors: dict[str, Any] | None = None) -> None:
    """Re-evaluate every step that has not started at the new ratings; flag accepted steps they would treat differently."""
    log = ctx.log
    cx = ctx.recipe.recipe.complexity
    old = ctx.record().ratings()
    view = view_of(ctx)
    rs = view.rs
    skip: list[str] = []
    unskip: list[str] = []
    pre: list[str] = []

    unbound, active = ctx.record().unbound_roles(), ctx.record().records_active()

    def included(node: Any, lv: dict[str, str] | None) -> bool:
        return when_unbound_applies(node, unbound) and for_applies(node, active) and tailoring.applies(node.applies_to, lv)

    def walk(nodes: list[Any], frame: groups.Frame | None) -> None:
        for node in nodes:
            path = groups.child_path(frame, node.id)
            if frame is not None and path in seen:
                continue  # a step before repeat_from, judged in its first iteration
            seen.add(path)
            st = rs.step(path)
            new_in = included(node, level)
            if st.state == "skipped":
                last = ctx.record().last("step_skipped", path)
                if new_in and not (last is not None and last.data.get("cause") == "wait_expired"):
                    unskip.append(path)  # a step the owner went on without after its wait stays skipped
                continue
            if isinstance(node, Step):
                if not new_in and _not_started(st):
                    skip.append(path)
                elif st.state in ("passed", "imported"):
                    differs = any(gate_included(g, old, unbound, active) != gate_included(g, level, unbound, active) for g in node.gates)
                    if not new_in or differs:
                        pre.append(path)
                continue
            if view.expansion(path) is None:
                if not new_in and st.state == "blocked_on_deps":
                    skip.append(path)
                continue
            for item in view.live_items(path):
                f = view.frame(node, path, item["id"])
                if f is not None and view.instance_state(node, path, item["id"]) not in ("abandoned", "superseded"):
                    walk(node.steps, f)

    seen: set[str] = set()
    walk(ctx.recipe.recipe.steps, None)
    if tailoring.is_multi(cx):
        rated: dict[str, Any] = {"ratings": level, "previous_ratings": old,
                                 "axes": {a: {"previous": (old or {}).get(a), "rating": v} for a, v in level.items()},
                                 "reasons": reasons}
    else:
        rated = {"level": level[tailoring.LEVEL_AXIS], "previous_level": (old or {}).get(tailoring.LEVEL_AXIS)}
    log.append(
        "retriage_applied", step_path=req.step_path,
        data={**rated, "reason": req.data.get("reason"), "decision_seq": decision_seq,
              "skipped": skip, "unskipped": unskip, "pre_retriage": pre, **(floors or {})},
    )
    for p in skip:
        log.append("step_skipped", step_path=p, data={**tailoring.as_data(cx, level), "cause": "retriage"})
    for p in unskip:
        log.append("step_unskipped", step_path=p, data={**tailoring.as_data(cx, level), "cause": "retriage"})


def retriage(ctx: RunContext, reason: str, *, axes: list[str] | None = None, actor: str = "director") -> Outcome:
    """Rerun triage behind the owner's approval (§5.5): the new ratings apply only to work not yet started.

    ``axes`` names the axes to reassess (recorded and given to the worker); the
    triage step still rates every axis, and any change waits on the owner.
    """
    tpath, st = _retriage_check(ctx, reason, axes)
    cx = ctx.recipe.recipe.complexity
    log = ctx.log
    level = ctx.record().ratings()
    assert level is not None
    prev = {"previous_ratings": tailoring.ordered(cx, level)} if tailoring.is_multi(cx) else {"previous_level": level[tailoring.LEVEL_AXIS]}
    which = {"axes": list(axes)} if axes else {}
    log.append("retriage_requested", actor=actor, step_path=tpath, data={"reason": reason, **prev, **which})
    log.append("step_revised", actor=actor, step_path=tpath, data={"reason": reason, "retriage": True, **which})
    log.append("step_ready", step_path=tpath, data={"revision": True, "retriage": True})
    return Outcome(tpath, st.attempt, "retriage_requested", [reason], [tpath])


def _retriage_check(ctx: RunContext, reason: str, axes: list[str] | None) -> tuple[str, Any]:
    """Refuse a re-triage that cannot start now; ``(triage step, its state)`` when it can."""
    if not reason.strip():
        raise EngineError("retriage.reason_required", "re-triage needs a reason")
    cx = ctx.recipe.recipe.complexity
    if cx is None:
        raise EngineError("retriage.no_levels", f"{ctx.recipe.recipe.ref} declares no complexity levels")
    unknown = [a for a in axes or [] if a not in tailoring.scales(cx)]
    if unknown:
        raise EngineError("retriage.unknown_axis", f"unknown axis {', '.join(unknown)}; axes: {', '.join(tailoring.scales(cx))}")
    log = ctx.log
    events = log.events()
    if awaiting_baseline(events):
        raise EngineError("retriage.awaiting_baseline", "this run's level is set by its adoption baseline; change it there")
    record = ctx.record()
    level = record.ratings()
    if level is None:
        raise EngineError("retriage.no_level", "triage has not set a level yet; finish triage first")
    if pending_retriage(events) is not None:
        raise EngineError("retriage.pending", "a re-triage is already waiting to be decided")
    rs = log.state()
    busy = sorted(p for p, st in rs.steps.items() if st.state in groups.IN_FLIGHT)
    if busy:
        raise EngineError("retriage.in_flight", f"cannot re-triage while work is in flight: {', '.join(busy)}")
    tpath = cx.triage_step
    st = rs.step(tpath)
    if st.state not in ("passed", "imported"):
        raise EngineError("retriage.triage_not_accepted", f"{tpath} is {st.state}; re-triage needs an accepted triage result")
    return tpath, st


def _decide_triage(ctx: RunContext, step: Step, ref: str, n: int, decision: str, note: str) -> Outcome:
    """The owner's answer at the implicit triage gate (§5.5)."""
    log = ctx.log
    opened = ctx.record().last("human_gate_opened", ref, n)
    rated = {k: opened.data[k] for k in ("level", "ratings") if opened and k in opened.data} or {"level": None}
    base: dict[str, Any] = {"gate": "triage", "type": "triage", "implicit": True, **rated}
    if decision == "approve":
        log.append("gate_passed", step_path=ref, attempt=n, data={**base, "approved": True})
        return _run_gates(ctx, step, ref, n, len(step.gates))
    what = "ratings" if "ratings" in base else "level"
    reasons = [f"the owner did not approve the {what}: {note}" if note else f"the owner did not approve the {what}"]
    log.append("gate_failed", step_path=ref, attempt=n, data={**base, "reasons": reasons})
    req = pending_retriage(log.events())
    if req is None:
        return _failed(ctx, ref, n, reasons)
    rev = revision_of(ctx.record(), ref)
    assert rev is not None
    revised, previous = rev
    decision_ev = ctx.record().last("human_decision", ref, n)
    data = {k: v for k, v in previous.data.items() if k not in ("confirmed", "retriage_rejected")}
    data["retriage_rejected"] = {"decision_seq": decision_ev.seq if decision_ev else None, "previous_seq": previous.seq, "requested_seq": req.seq}
    log.append("step_passed", step_path=ref, attempt=n, data=data)
    ready = refresh(ctx)
    return Outcome(ref, n, "retriage_rejected", reasons, ready, _completed(ctx))


# ---------------------------------------------------------------------------
# Attempts
# ---------------------------------------------------------------------------


def begin_attempt(
    ctx: RunContext,
    step_path: str,
    profile_name: str,
    profile: WorkerProfile,
    *,
    deadline: str | None = None,
    actor: str = "director",
    dispatch_id: str | None = None,
    adapter: str | None = None,
    guidance: str | None = None,
    preflight: Callable[[BuiltPacket], list[str]] | None = None,
    dispatch_data: dict[str, Any] | None = None,
    effort: str | None = None,
    excluded: list[dict[str, Any]] | None = None,
    selected_extra: dict[str, Any] | None = None,
) -> BuiltPacket:
    """Build the packet for the step's next attempt and mark the attempt dispatched and running.

    ``preflight`` may refuse the built packet for this worker (e.g. inputs too
    large for an API model, §18 #1); the packet is then removed. Raises
    ``HandoffError`` or ``EngineError`` with nothing written.
    """
    from . import file_locks

    lock_refs, locked_why = file_locks.dispatch_problem(ctx.log.events(), ctx.store.root)
    if locked_why:  # a change to approved files made outside any step: the owner decides before work goes on (§9.4)
        raise EngineError("dispatch.locked_files_changed", f"{step_path} cannot start: {locked_why}")
    _bundle_dispatch_problem(ctx, step_path)
    waits = correction_hold(ctx, step_path)
    if waits:  # an authorized return is not applied yet: the work would use what is about to be replaced (§8.5)
        raise EngineError("dispatch.correction_pending", waits)
    built = build_packet(ctx, step_path, profile_name, profile, deadline=deadline, guidance=guidance, effort=effort)
    if preflight is not None:
        problems = preflight(built)
        if problems:
            remove_tree(built.dir.parent)
            raise EngineError("dispatch.worker_cannot_take_packet", f"{profile_name} cannot take {step_path}: " + "; ".join(problems))
    log, n = ctx.log, built.attempt
    if log.state().step(step_path).state == "stale":
        log.append("step_ready", step_path=step_path, data={"rerun": True})  # a runnable stale step re-runs (§8.1)
    node = node_for(ctx.recipe, step_path)
    dispatch_data = dict(dispatch_data or {})
    if isinstance(node, Step) and node.protect is not None and "protected" not in dispatch_data:
        # Protected paths are hashed before the worker starts and compared at intake (§9.4).
        dispatch_data["protected"] = reviews.protected_snapshot(ctx.store.root, node.protect_paths())
    if lock_refs and "locks" not in dispatch_data:
        dispatch_data["locks"] = lock_refs  # the approved sets this attempt is bound by, checked at its intake (§9.4)
    if isinstance(node, Step) and node.workspace == "write" and "bundles" not in dispatch_data:
        guarded = _guarded_bundles(ctx, step_path)  # bundles this attempt may not change, as they are now (§8.9, B5)
        if guarded:
            dispatch_data["bundles"] = guarded
    if reviews.is_reviewer(node) or (isinstance(node, Step) and node.workspace == "write"):
        head = reviews.repo_head(ctx.store.root)
        if head:
            dispatch_data["head"] = head  # the reviewed commit (§9.2: rejections cite it); a write step's start, for late defects (§12.4)
    selected = identity_record(profile_name, profile)  # identity and route, for independence (§8.4, 0075)
    selected["included"] = route_included(profile)  # a subscription the owner already pays for, for stats (§12.4, 0187)
    if excluded is not None:
        selected["excluded"] = excluded  # the profiles routing left out, with reasons: every dispatch, not only a failed one (§8.4)
    if selected_extra:
        selected.update(selected_extra)  # a trial: the candidate is recorded as any worker is, with its fallback (0075, 0179)
    log.append("worker_selected", actor=actor, step_path=step_path, attempt=n, data=selected)
    pb = {"packet_sha256": built.sha256, "profile": profile_name, "worker_profile_sha256": built.manifest["worker_profile_sha256"]}
    if guidance:
        pb["guidance"] = guidance
    from . import acceptance

    drafts = acceptance.checked_drafts(built.manifest.get("inputs") or [])
    if drafts:
        pb["candidates"] = drafts  # the drafts a check examined, the evidence acceptance relies on (§10.4)
    log.append("packet_built", step_path=step_path, attempt=n, data=pb)
    disp: dict[str, Any] = {"profile": profile_name, "packet_sha256": built.sha256}
    if dispatch_id:
        disp["dispatch_id"] = dispatch_id
    if adapter:
        disp["adapter"] = adapter
    disp.update(dispatch_data)
    log.append("dispatched", actor=actor, step_path=step_path, attempt=n, data=disp)
    log.append("step_running", step_path=step_path, attempt=n)
    return built


def _granted_paths(ctx: RunContext) -> set[str]:
    """The bundle directories this run holds a write grant on."""
    from . import bundles
    from .handoff import held_leases

    return {bundles.norm(ev.data.get("path") or "") for ev in held_leases(ctx.log.events()).values() if ev.data.get("grant")}


def _bundle_dispatch_problem(ctx: RunContext, step_path: str) -> None:
    """B4: a write step does not start while a bundle it does not hold holds edits no grant covers (made by hand, or by a
    writer since revoked); the owner decides them first (``bundle:<id>``)."""
    from . import bundles

    node = node_for(ctx.recipe, step_path)
    if not (isinstance(node, Step) and node.workspace == "write"):
        return
    mine = _granted_paths(ctx)
    for b in bundles.register(ctx.store).values():
        if bundles.norm(b.path) in mine or not b.versions:
            continue
        edited = bundles.drift(ctx.store.root, b)
        if edited and bundles.holder(ctx.store, b) is None and bundles.restore_pending(ctx.store, b) is None:
            raise EngineError("dispatch.bundle_edited", f"{step_path} cannot start: " + bundles.edited_message(b, edited))


def _guarded_bundles(ctx: RunContext, step_path: str) -> dict[str, dict[str, str | None]]:
    """``{bundle id: its edits since acceptance, as blobs}`` for every bundle this run holds no grant on: what intake
    compares, so a change this attempt makes to one is caught (§9, the implicit ``bundle`` gate)."""
    from . import bundles

    mine = _granted_paths(ctx)
    return {b.id: bundles.drift(ctx.store.root, b) for b in bundles.register(ctx.store).values()
            if b.versions and bundles.norm(b.path) not in mine}


def _reasked(ctx: RunContext, step_path: str, n: int, questions: list[Any]) -> None:
    """The re-asked detector (§12.4; change 2026-11-self-improvement, D5; Decision 0181): a question whose id the owner
    already answered for this step in this run opens a ``reasked`` case, with the answer and the asking as evidence."""
    from . import sme
    from .locks import project_lock

    events = ctx.log.events()
    asking = events[-1]  # the result_submitted or step_escalated just appended
    recipe = ctx.recipe.recipe.ref
    q = sme.qualified(recipe, step_path)
    answered: dict[str, int] = {}
    for e in events:
        if e.type == "human_decision" and e.data.get("kind") == "answers":
            path = e.step_path or e.data.get("ref")
            if path and sme._key(recipe, path) == q:
                for a in e.data.get("answers") or []:
                    if isinstance(a, dict) and isinstance(a.get("id"), str):
                        answered[a["id"]] = e.seq
    again = [x for x in questions if isinstance(x, dict) and x.get("id") in answered]
    if not again:
        return
    with project_lock(ctx.store.baton):
        log = ctx.store.project_log()
        for x in again:
            log.append("process_feedback", data={
                "kind": "reasked", "source": "detector:reasked", "run": ctx.run_id, "step_path": step_path, "attempt": n,
                "qualified": q, "question": x["id"],
                "text": redact_text(f"asked again after the owner answered it: {x.get('ask') or x['id']}")[:2000],
                "evidence": [str(answered[x["id"]]), str(asking.seq)]})


#: Blocking misses by one review in one run that open a case (§12.4; Decision 0244).
MISSES_IN_A_RUN = 3


def _review_name(recipe: str, line: str) -> str:
    """A review across runs: its line with instances and iterations dropped."""
    from . import sme

    base, gate = line.split("#")
    return f"{sme.qualified(recipe, base)}#{gate}"


def _missed_in_review(ctx: RunContext, step_path: str, n: int, line: str) -> None:
    """The missed-in-review detector (§12.4; Decision 0244): the evaluation just recorded reports what an earlier round
    missed. A case opens when that is a pattern (three blocking misses in the run, or any in two runs of the same review)
    or serious and late; each trigger once per run and review, with what was missed and what the earlier round said it
    could not judge. It changes nothing in the run."""
    from .locks import project_lock

    recipe = ctx.recipe.recipe.ref
    review = _review_name(recipe, line)
    here = reviews.misses(ctx.log.events())
    latest = reviews.latest_evaluation(ctx.log.events(), line)
    mine = [m for m in here if _review_name(recipe, m["line"]) == review and m.get("would_block")]
    if latest is None or not any(m["seq"] == latest.seq for m in mine):
        return
    why = {}
    if any(m["serious_late"] for m in mine):
        why["late"] = "a serious problem was missed until round 3 or later"
    if len(mine) >= MISSES_IN_A_RUN:
        why["repeated"] = f"{len(mine)} blocking problems were missed in this run"
    with project_lock(ctx.store.baton):
        log = ctx.store.project_log()
        cases = [e.data for e in log.events() if e.type == "process_feedback" and e.data.get("kind") == "missed_in_review" and e.data.get("review") == review]
        if "two_runs" not in {t for c in cases if c.get("run") == ctx.run_id for t in c.get("triggers") or []}:
            for rid in ctx.store.run_ids():
                events = ctx.store.run(rid).events() if rid != ctx.run_id else []
                if events and events[0].data.get("recipe") == recipe and any(
                        m.get("would_block") and _review_name(recipe, m["line"]) == review for m in reviews.misses(events)):
                    why["two_runs"] = f"the same review also missed a blocking problem in run {rid}"
                    break
        opened = {t for c in cases if c.get("run") == ctx.run_id for t in c.get("triggers") or []}
        new = {t: text for t, text in why.items() if t not in opened}
        if not new:
            return
        titles = "; ".join(f"{m['id']} ({m.get('severity')}, round {m['round']}): {m.get('title')}" for m in mine)
        log.append("process_feedback", data={
            "kind": "missed_in_review", "source": "detector:missed_in_review", "run": ctx.run_id, "step_path": step_path, "attempt": n,
            "qualified": review.split("#")[0], "review": review, "triggers": sorted(new),
            "text": redact_text(f"{'; '.join(new.values())}. Missed: {titles}")[:2000],
            "missed": [{k: m[k] for k in ("id", "severity", "round", "shown_by", "missed_by", "partial") if k in m} for m in mine],
            "coverage_notes": [redact_text(x)[:1000] for x in dict.fromkeys(m["notes"] for m in mine if m["notes"])],
            "evidence": [str(m["seq"]) for m in mine]})


def _step(ctx: RunContext, step_path: str) -> Step:
    node = node_for(ctx.recipe, step_path)
    if not isinstance(node, Step):
        raise EngineError("engine.unknown_step", f"{step_path} is not a runnable step of {ctx.recipe.recipe.ref}")
    return node


def _tool_calls_record(adir: Path) -> dict[str, Any]:
    """``tool_calls`` (the count, ``finish`` not counted) and the hash of ``tool_calls.jsonl``, when Baton's runner offered tools."""
    f = adir / "tool_calls.jsonl"
    if not f.is_file():
        return {}
    data = f.read_bytes()
    rows = [json.loads(line) for line in data.decode("utf-8").splitlines() if line.strip()]
    out = {"tool_calls": sum(1 for r in rows if r.get("tool") != "finish"), "tool_calls_sha256": hashlib.sha256(data).hexdigest()}
    searches = sum(1 for r in rows if r.get("tool") == "search")
    if searches:
        out["searches"] = searches  # a provider may bill each one (Decision 0168, item 9)
    return out


def submit(
    ctx: RunContext, step_path: str, *, actor: str = "runtime", workspace_changes: list[str] | None = None,
    worker_exit: dict[str, Any] | None = None,
) -> Outcome:
    """Run intake on the step's running attempt: read ``result/``, then run its gates in order.

    ``workspace_changes`` (from the runtime's tree check on ``read`` / ``none``
    steps) fails the implicit ``workspace`` gate and escalates the step,
    whatever the result says: the tree is the owner's to inspect or revert.
    """
    step = _step(ctx, step_path)
    log = ctx.log
    current = log.state().step(step_path)
    if current.state not in ("running", "waiting"):
        raise EngineError("engine.not_running", f"{step_path} is {current.state}; only a running or waiting attempt can be submitted")
    n = current.attempt
    record = ctx.record()
    built = record.last("packet_built", step_path, n)
    if built is None:  # pragma: no cover - begin_attempt always records it
        raise EngineError("engine.no_packet", f"{step_path} attempt {n} has no recorded packet")
    adir = ctx.attempt_dir(step_path, n)
    sub = read_result(ctx, step, adir / "result", adir / "packet", built.data["packet_sha256"])
    claims: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    verdicts_ = _assess_verdicts(ctx, step, step_path, n, worker_exit=worker_exit, status=sub.status, output=sub.output, problems=sub.problems)
    for rec in verdicts_:
        if rec["execution"] == "succeeded" and rec["report"] != "valid":
            sub.problems += [p for p in rec["problems"] if p not in sub.problems]  # the report problem, retried or escalated as one
        elif rec["execution"] == "unknown" and sub.status == "completed":
            why = "there is no runtime record that the program ran for this attempt, so its report is not trusted"
            if why not in sub.problems:
                sub.problems.append(why)
    if sub.status == "completed" and not sub.problems and reviews.is_settle(step):
        sub.problems += _settle_problems(ctx, step_path, sub.output)  # the whole set, or the hold stays (§9.1)
    if sub.status == "completed" and not sub.problems and reviews.is_reviewer(step):
        sub.problems += _origin_problems(ctx, step, step_path, adir / "packet", sub.output)
    if sub.status == "completed" and not sub.problems:
        loc = groups.locate(ctx.recipe, step_path)
        assert loc is not None
        sub.problems += view_of(ctx).foreach_id_problems(loc, sub.output)
        from . import handoff

        sub.problems += handoff.intake_problems(ctx, step, step_path, sub.artifacts, sub.unchanged)  # §7.2, §8.7
        if sub.dispositions:
            claims, dropped = _worker_dispositions(ctx, loc, sub.dispositions)

    log.append(
        "result_submitted",
        actor=actor,
        step_path=step_path,
        attempt=n,
        data={"result_sha256": sub.result_sha256, "status": sub.status, **sub.registered(), **_tool_calls_record(adir),
              **({"worker_exit": worker_exit} if worker_exit else {}),
              **({"dispositions_dropped": dropped} if dropped else {}),
              # A completed result's questions ask the owner to confirm its guesses; nothing waits for them (Decision 0184).
              **({"questions": sub.questions} if sub.status == "completed" and sub.questions and not sub.problems else {}),
              # What it worked out, for the owner's briefing (§7.2; Decision 0254); a rejected result says nothing.
              **({k: v for k, v in (("summary", sub.summary), ("determinations", sub.determinations)) if v}
                 if sub.status != "failed" and not sub.problems else {})},
    )
    _record_verdicts(ctx, step_path, n, verdicts_)
    _record_worker_feedback(ctx, step_path, n, actor, sub.process_feedback)
    if sub.status == "completed" and sub.questions and not sub.problems:
        _reasked(ctx, step_path, n, sub.questions)
    if sub.rating_signal is not None and not rating_signal_problems(ctx, sub.rating_signal):
        rating = (ctx.record().ratings() or {}).get(sub.rating_signal["axis"])
        log.append("rating_signal_recorded", actor=actor, step_path=step_path, attempt=n, data={**sub.rating_signal, "rating": rating})
    log.append("verification_started", step_path=step_path, attempt=n)
    if workspace_changes:
        return _workspace_modified(ctx, step_path, n, workspace_changes)
    if sub.problems:
        log.append("result_rejected", step_path=step_path, attempt=n,
                   data={"reasons": sub.problems, **({"output_schema": sub.output_schema} if sub.output_schema else {})})
        return _failed(ctx, step_path, n, sub.problems)
    if sub.status == "blocked":
        reasons = ["the worker needs answers from the owner"]
        log.append(
            "step_escalated",
            step_path=step_path,
            attempt=n,
            data={"reason": "blocked", "questions": sub.questions, "notes": sub.notes},
        )
        _reasked(ctx, step_path, n, sub.questions)
        return Outcome(step_path, n, "escalated", reasons)
    if sub.status == "failed":
        reasons = [f"the worker reported failure: {sub.notes}" if sub.notes else "the worker reported failure"]
        log.append("result_rejected", step_path=step_path, attempt=n, data={"reasons": reasons, "worker_status": "failed"})
        if _trial(ctx, step_path, n) is not None:
            return _failed(ctx, step_path, n, reasons)  # a candidate that gave up: its fallback does the step (0179)
        log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "worker_failed", "reasons": reasons})
        return Outcome(step_path, n, "escalated", reasons)
    for c in claims:
        log.append("finding_dispositioned", actor=actor, step_path=c.pop("step_path"), data=c)
    log.append(
        "gate_passed",
        step_path=step_path,
        attempt=n,
        data={"gate": "provenance", "type": "provenance", "implicit": True, "artifacts": sorted(sub.artifacts),
              **({"output_schema": sub.output_schema} if sub.output_schema else {})},
    )
    if step.protect is not None:
        held = _protected_gate(ctx, step, step_path, n)
        if held is not None:
            return held
    return _after_protected(ctx, step, step_path, n)


def _assess_verdicts(
    ctx: RunContext, step: Step, step_path: str, n: int, *, worker_exit: dict[str, Any] | None, status: str | None, output: Any,
    problems: list[str],
) -> list[dict[str, Any]]:
    """The three answers for each verdict gate that applies to this attempt (§8.10; Decision 0229), with what it inspected.

    Execution comes from the supervisor's record of the runner and the runner's ``execution.json``, checked against this
    attempt's packet; a result submitted any other way has no trusted execution.
    """

    record = ctx.record()
    level, unbound, active = record.ratings(), record.unbound_roles(), record.records_active()
    gates = [(i, g) for i, g in verdicts.verdict_gates(step) if gate_included(g, level, unbound, active)]
    if not gates:
        return []
    adir = ctx.attempt_dir(step_path, n)
    built = record.last("packet_built", step_path, n)
    packet_sha = built.data["packet_sha256"] if built is not None else ""
    evidence = verdicts.read_execution(adir / "result", packet_sha)
    execution = verdicts.execution_of(evidence, worker_exit)
    try:
        manifest = json.loads((adir / "packet" / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):  # expected: a packet intake has already found missing or unreadable; no version is known
        manifest = {}
    program = _last_data(ctx.log.events(), "dispatched", step_path, n).get("program") or {}
    out = []
    for i, g in gates:
        rec = verdicts.assess(g, i, execution=execution, evidence=evidence, status=status, output=output, intake_problems=list(problems))
        rec["subject"] = {"input": g.subject, "version": verdicts.subject_version(manifest, g.subject)}
        rec["packet_sha256"] = packet_sha
        rec["program"] = {k: program[k] for k in ("id", "sha256", "lock_sha256") if k in program}
        out.append(rec)
    return out


def _record_verdicts(ctx: RunContext, step_path: str, n: int, recs: list[dict[str, Any]]) -> None:
    """``verdict_recorded`` for each, bound to the attempt's submission (its output hash, when it has one)."""
    if not recs:
        return
    sub = ctx.record().last("result_submitted", step_path, n)
    out_sha = sub.data.get("output_sha256") if sub is not None else None
    for rec in recs:
        ctx.log.append("verdict_recorded", step_path=step_path, attempt=n,
                       data={**rec, **({"output_sha256": out_sha} if out_sha else {}), **({"result_seq": sub.seq} if sub is not None else {})})


def _after_protected(ctx: RunContext, step: Step, step_path: str, n: int) -> Outcome:
    """The implicit ``locked`` and ``bundle`` gates, then the declared gates."""
    held = _locked_gate(ctx, step_path, n)
    if held is not None:
        return held
    held = _bundle_gate(ctx, step_path, n)
    if held is not None:
        return held
    return _after_record_format(ctx, step, step_path, n)


def _after_record_format(ctx: RunContext, step: Step, step_path: str, n: int) -> Outcome:
    """The implicit ``record_format`` gate, then the declared gates."""
    held = _record_format_gate(ctx, step_path, n)
    if held is not None:
        return held
    return _run_gates(ctx, step, step_path, n, 0)


def _record_format_gate(ctx: RunContext, step_path: str, n: int) -> Outcome | None:
    """The implicit ``record_format`` gate (§9.1; Decision 0213 Q6, 0214 U5): a run on an older version of its recipe
    cannot publish a standing record or bundle whose latest accepted version is in a newer format. The step escalates
    with its result kept; the owner abandons the run or waives the gate with their words, which publishes it."""
    from . import bundles, documents
    from .handoff import _declared, _step_of, role_target

    if "/" in step_path:  # records come from top-level steps (§5.1)
        return None
    r = ctx.recipe.recipe
    produced = [o for o in r.standing_outputs() if _step_of(o) == step_path]
    if not produced:
        return None
    events = ctx.log.events()
    if any(e.type == "gate_waived" and e.step_path == step_path and e.data.get("gate") == "record_format"
           and e.data.get("attempt") == n for e in events):
        return None
    unchanged = {u.get("role") for u in _declared(ctx, events, step_path, n)}
    docs, reg = None, None
    reasons, hits = [], []
    for o in produced:
        if o.role in unchanged:
            continue
        rel = role_target(ctx, o)
        if rel is None:
            continue
        if o.bundle:
            reg = bundles.register(ctx.store) if reg is None else reg
            b = bundles.by_path(reg, rel)
            latest = ((b.accepted or {}).get("format") or 1) if b is not None and b.accepted else None
            version = len(b.versions) if b is not None else None
        else:
            docs = documents.collect(ctx.store) if docs is None else docs
            doc = docs.get(rel)
            latest = (doc.latest.format or 1) if doc is not None else None
            version = len(doc.versions) if doc is not None else None
        if latest is not None and o.format_version < latest:
            hits.append({"role": o.role, "run_format": o.format_version, "latest_format": latest, "latest_version": version})
            reasons.append(f"{step_path} would replace {o.role} ({rel}, version {version}, format {latest}) with format "
                           f"{o.format_version}: this run started on {r.ref}, an older version of its process; the owner "
                           "abandons the run, or waives the record_format gate to publish it anyway")
    if not hits:
        return None
    base = {"gate": "record_format", "type": "record_format", "implicit": True}
    for h in hits:
        ctx.log.append("record_format_older", step_path=step_path, attempt=n, data=h)
    ctx.log.append("gate_failed", step_path=step_path, attempt=n, data={**base, "records": [h["role"] for h in hits], "reasons": reasons})
    ctx.log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "record_format_older", "reasons": reasons})
    return Outcome(step_path, n, "escalated", reasons)


def revoked_return(ctx: RunContext, step_path: str, n: int) -> dict[str, Any] | None:
    """A result or exit of an attempt whose write grant the owner revoked (criterion 9, §15.2): refused
    (``bundle.grant_revoked``). Its edits to the bundle, as they are now, are kept under ``<its recovery ref>-returned``;
    nothing is accepted and nothing is put back (a successor may be writing). Edits it committed are found by the next
    dispatch as a change outside any grant (B4). None when the attempt was not revoked."""
    from . import bundles

    events = ctx.log.events()
    rev = next((e for e in events if e.type == "attempt_revoked" and e.step_path == step_path and e.attempt == n), None)
    if rev is None:
        return None
    granted = next((e for e in events if e.type == "grant_revoked" and e.data.get("decision_id") == rev.data.get("decision_id")), None)
    b = bundles.register(ctx.store).get(rev.data.get("bundle"))
    base = (granted.data.get("recovery_ref") if granted else None) or f"{bundles.RECOVERY_PREFIX}/{ctx.run_id}/{n}"
    rref, commit = f"{base}-returned", None
    if b is not None and not any(e.type == "bundle_recovered" and e.data.get("ref") == rref for e in events):
        commit = bundles.save_recovery(ctx.store.root, rref, b, f"baton: {ctx.run_id} {step_path} attempt {n} returned after its grant was revoked")
        ctx.log.append("bundle_recovered", step_path=step_path, attempt=n, data={
            "bundle": b.id, "ref": rref, "commit": commit, "files": list(bundles.drift(ctx.store.root, b)), "base_tree": b.accepted["tree"],
            "cause": "grant_revoked", "decision_id": rev.data.get("decision_id"), "restored": []})
    message = (f"{step_path} attempt {n} of run {ctx.run_id} came back after the owner revoked its write grant on {rev.data.get('bundle')} "
               f"({rev.data.get('decision_id')}); nothing of it is accepted" + (f", and its edits are kept under {rref}" if commit else ""))
    return {"code": "bundle.grant_revoked", "message": message, "ref": rref if commit else None}


def _bundle_gate(ctx: RunContext, step_path: str, n: int) -> Outcome | None:
    """The implicit ``bundle`` gate (§9.1; B5): an attempt that changed a bundle it holds no write grant on escalates.
    Its change is preserved under ``refs/baton/recovery/<run>/<attempt>`` and the bundle put back as it was at dispatch,
    so the steward is not blocked by a mistake that is not its own."""
    from . import bundles

    guarded = _last_data(ctx.log.events(), "dispatched", step_path, n).get("bundles")
    if not guarded:
        return None
    reg = bundles.register(ctx.store)
    hits = []
    for bid, before in sorted(guarded.items()):
        b = reg.get(bid)
        if b is None:
            continue
        now = bundles.drift(ctx.store.root, b)
        changed = sorted(p for p in set(before) | set(now) if before.get(p) != now.get(p))
        if changed:
            hits.append((b, before, changed))
    base = {"gate": "bundle", "type": "bundle", "implicit": True}
    if not hits:
        ctx.log.append("gate_passed", step_path=step_path, attempt=n, data=base)
        return None
    reasons = []
    for b, before, changed in hits:
        ref = f"{bundles.RECOVERY_PREFIX}/{ctx.run_id}/{n}" + (f"-{b.id}" if len(hits) > 1 else "")
        commit = bundles.save_recovery(ctx.store.root, ref, b, f"baton: {ctx.run_id} {step_path} attempt {n} changed bundle {b.id} without a grant")
        ctx.log.append("bundle_path_modified", step_path=step_path, attempt=n, data={"bundle": b.id, "path": b.path, "changed": changed})
        restored = bundles.restore(ctx.store.root, b, before)
        ctx.log.append("bundle_recovered", step_path=step_path, attempt=n, data={
            "bundle": b.id, "ref": ref, "commit": commit, "files": changed, "base_tree": b.accepted["tree"] if b.accepted else None,
            "cause": "no_grant", "restored": restored})
        shown = ", ".join(changed[:10]) + (f" and {len(changed) - 10} more" if len(changed) > 10 else "")
        reasons.append(f"{step_path} changed bundle {b.id} ({b.path}/), which this run holds no write grant on: {shown}; the change is "
                       f"kept under {ref} and the bundle was put back as it was")
    ctx.log.append("gate_failed", step_path=step_path, attempt=n, data={**base, "changed": [p for _, _, c in hits for p in c], "reasons": reasons})
    ctx.log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "bundle_modified", "reasons": reasons})
    return Outcome(step_path, n, "escalated", reasons)


def _locked_gate(ctx: RunContext, step_path: str, n: int) -> Outcome | None:
    """The implicit ``locked`` gate (§9.4; Decision 0173): ``None`` to go on.

    The approved sets this attempt was bound by at dispatch are compared with
    the files now. A difference records ``locked_path_modified``. ``fail`` (any
    changed lock declaring it): the gate fails. ``warn``: the step waits on the
    owner; approving keeps the change and records the set again. No waiver
    covers it: only the owner changes an approved set.
    """
    from . import file_locks

    log = ctx.log
    bound = _last_data(log.events(), "dispatched", step_path, n).get("locks")
    if not bound:
        return None
    current = file_locks.live(log.events())
    changed = []
    for r in bound:
        lk = current.get(r["key"])
        if lk is None:
            continue  # released since dispatch
        diff = file_locks.differences(ctx.store.root, lk)
        if diff:
            changed.append({"ref": lk.ref, "step_path": lk.step_path, "gate": lk.gate, "mode": lk.mode, "changed": diff})
    base = {"gate": "locked", "type": "locked", "implicit": True}
    if not changed:
        log.append("gate_passed", step_path=step_path, attempt=n, data=base)
        return None
    mode = "fail" if any(c["mode"] == "fail" for c in changed) else "warn"
    log.append("locked_path_modified", step_path=step_path, attempt=n, data={"locks": changed, "mode": mode})
    flat = [x for c in changed for x in c["changed"]]
    shown = ", ".join(flat[:20]) + (f" and {len(flat) - 20} more" if len(flat) > 20 else "")
    where = ", ".join(sorted({c["step_path"] for c in changed}))
    reasons = [f"files approved at {where} were modified: {shown}"]
    if mode == "fail":
        log.append("gate_failed", step_path=step_path, attempt=n, data={**base, "locks": changed, "reasons": reasons})
        return _gate_failed(ctx, step_path, n, "locked", reasons)
    prompt = f"{step_path} changed files you approved at {where}: {shown}. Keep the change (reject: the attempt fails and the step is retried)?"
    log.append("human_gate_opened", step_path=step_path, attempt=n, data={**base, "advisory": False, "prompt": prompt, "ref": step_path, "locks": changed})
    return Outcome(step_path, n, "needs_human", [prompt])


def _record_worker_feedback(ctx: RunContext, step_path: str, n: int, actor: str, items: list[Any]) -> None:
    """A worker's ``process_feedback`` (§7.2) goes to the project log, keyed by qualified step id (§12.4)."""
    if not items:
        return
    from . import sme
    from .locks import project_lock
    from .redact import redact_text

    with project_lock(ctx.store.baton):
        plog = ctx.store.project_log()
        for it in items:
            d = it if isinstance(it, dict) else {"text": str(it)}
            kind = d.get("kind") if d.get("kind") in sme.WORKER_KINDS else "friction"
            text = redact_text(str(d.get("text") or json.dumps(d, sort_keys=True)))[:2000]
            plog.append("process_feedback", actor=actor, data={
                "kind": kind, "text": text, "run": ctx.run_id, "step_path": step_path, "attempt": n,
                "qualified": sme.qualified(ctx.recipe.recipe.ref, step_path), "source": "worker",
            })


def _protected_gate(ctx: RunContext, step: Step, step_path: str, n: int) -> Outcome | None:
    """The implicit ``protected`` gate (§9.4): ``None`` to go on with the declared gates.

    Protected files are hashed when the attempt is dispatched and again now. A
    change records ``protected_path_modified``. ``fail``: the gate fails.
    ``warn``: the step waits on the owner like a human gate (approve keeps the
    change; reject fails the gate). A pending waiver lets one change through.
    """
    log = ctx.log
    before = _last_data(log.events(), "dispatched", step_path, n).get("protected")
    if before is None:
        return None
    changed = reviews.protected_changes(before, reviews.protected_snapshot(ctx.store.root, step.protect_paths()))
    base = {"gate": "protected", "type": "protected", "implicit": True}
    if not changed:
        log.append("gate_passed", step_path=step_path, attempt=n, data=base)
        return None
    mode = step.protect.on_violation if isinstance(step.protect, Protect) else "warn"
    log.append("protected_path_modified", step_path=step_path, attempt=n, data={"changed": changed, "mode": mode})
    shown = ", ".join(changed[:20]) + (f" and {len(changed) - 20} more" if len(changed) > 20 else "")
    reasons = [f"protected paths were modified: {shown}"]
    w = reviews.pending_waiver(log.events(), step_path, "protected")
    if w is not None:
        log.append("gate_passed", step_path=step_path, attempt=n, data={**base, "changed": changed, "waived": True, "waiver_seq": w.seq, "waived_reasons": reasons})
        return None
    if mode == "fail":
        log.append("gate_failed", step_path=step_path, attempt=n, data={**base, "changed": changed, "reasons": reasons})
        return _gate_failed(ctx, step_path, n, "protected", reasons)
    prompt = f"{step_path} modified protected paths: {shown}. Approve keeping the change (reject: the attempt fails and the step is retried)?"
    log.append("human_gate_opened", step_path=step_path, attempt=n, data={**base, "advisory": False, "prompt": prompt, "ref": step_path, "changed": changed})
    return Outcome(step_path, n, "needs_human", [prompt])


def _worker_dispositions(ctx: RunContext, loc: groups.Located, items: list[Any]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Check a worker's ``dispositions`` (§9.2, §18 #12): ``(events to record, claims dropped)``.

    A worker may mark ``fixed`` or ``rejected``, with evidence, only findings it
    was shown: those of its own review and findings gates, and those of the
    judges of an enclosing loop. Its claims are provisional until a review
    confirms them. A claim that fails its check is dropped, with its reasons,
    and the result goes on (Decision 0183): a claim never closes a finding by
    itself, so a bad one costs nothing but the claim.
    """
    events = ctx.log.events()
    lines = _visible_lines(loc)
    out: list[dict[str, Any]] = []
    dropped: list[dict[str, Any]] = []
    for k, d in enumerate(items):
        where = f"dispositions[{k}]"
        claim = {"index": k, "step": d.step, "finding": d.finding, "disposition": d.disposition, "evidence": d.evidence}
        cands = [ln for ln in lines if _line_matches(ctx, ln, d.step)]
        hits = []
        for ln in cands:
            ev = reviews.latest_evaluation(events, ln)
            if ev is not None and any(f["id"] == d.finding for f in ev.data.get("findings") or []):
                hits.append((ln, ev))
        if not hits:
            dropped.append({**claim, "reasons": [f"{where}: no finding {d.finding!r} of {d.step!r} was shown to this step"]})
            continue
        if len(hits) > 1:
            dropped.append({**claim, "reasons": [f"{where}: finding {d.finding!r} of {d.step!r} is ambiguous ({', '.join(h[0] for h in hits)}); give the step path"]})
            continue
        ln, ev = hits[0]
        bad = reviews.check_evidence(ctx.store.root, d.disposition, d.evidence, reviewed_commit=ev.data.get("reviewed_commit"))
        if bad:
            dropped.append({**claim, "reasons": [f"{where} ({d.disposition} {d.finding}): {b}" for b in bad]})
            continue
        out.append({
            "step_path": ev.step_path, "line": ln, "finding": d.finding, "evaluation_seq": ev.seq, "disposition": d.disposition,
            "evidence": d.evidence, "by": "worker", "provisional": True,
        })
    return out, dropped


def _origin_problems(ctx: RunContext, step: Step, step_path: str, packet_dir: Path, output: Any) -> list[str]:
    """New findings of a later review round that do not say where they came from (§9.2; Decision 0244). A packet from
    before rounds told the reviewer nothing about them, so its result is judged without."""
    manifest = json.loads((packet_dir / "manifest.json").read_text(encoding="utf-8"))  # intake has just verified the packet
    if "round" not in (manifest.get("prior_findings") or {}):
        return []
    loc = groups.locate(ctx.recipe, step_path)
    line = reviews.reviewer_line(ctx.recipe, step, loc) if loc is not None else None
    return reviews.origin_problems(ctx.log.events(), line, output) if line is not None else []


def _visible_lines(loc: groups.Located) -> list[str]:
    """Findings lines a step at ``loc`` was shown: its own gates', and its enclosing loops' judges'."""
    node = loc.node
    lines = [reviews.line_of(loc, i) for i, g in enumerate(node.gates) if isinstance(g, (FindingsGate, ReviewGate))]
    for f in loc.frames:
        if not f.group.repeat_until:
            continue
        for j in groups.judges(f.group):
            judge = next((c for c in f.group.steps if c.id == j), None)
            if isinstance(judge, Step):
                lines += [f"{f.instance_path}/{j}#{i}" for i, g in enumerate(judge.gates) if isinstance(g, (FindingsGate, ReviewGate))]
    return lines


def _line_matches(ctx: RunContext, line: str, spec: str) -> bool:
    """Whether a step named as an id or a step path recorded findings on ``line``."""
    base = line.split("#", 1)[0]
    if spec == base or spec == base.rsplit("/", 1)[-1]:
        return True
    loc = groups.locate(ctx.recipe, spec)
    return loc is not None and isinstance(loc.node, Step) and reviews.line_of(loc, int(line.rsplit("#", 1)[1])) == line


def _gate_result(ctx: RunContext, step_path: str, n: int, gate: int | str, passed: bool, data: dict[str, Any], advisory: bool) -> bool:
    """Record a gate's outcome, applying a pending waiver (§9.3); ``True`` when it counts as passed.

    A waiver covers the next evaluation of the gate whatever its outcome: a
    failure is recorded as ``gate_passed`` with ``waived`` (and the reasons it
    would have failed for), a pass with ``waiver_unused``.
    """
    log = ctx.log
    w = None if advisory else reviews.pending_waiver(log.events(), step_path, gate)
    if w is None:
        log.append("gate_passed" if passed else "gate_failed", step_path=step_path, attempt=n, data=data)
        return passed
    if passed:
        log.append("gate_passed", step_path=step_path, attempt=n, data={**data, "waiver_seq": w.seq, "waiver_unused": True})
    else:
        body = {k: v for k, v in data.items() if k != "reasons"}
        log.append("gate_passed", step_path=step_path, attempt=n, data={**body, "waived": True, "waiver_seq": w.seq, "waived_reasons": data.get("reasons") or []})
    return True


def _run_gates(ctx: RunContext, step: Step, step_path: str, n: int, start: int) -> Outcome:
    log = ctx.log
    record = ctx.record()
    level, unbound, active = record.ratings(), record.unbound_roles(), record.records_active()
    for i, gate in enumerate(step.gates):
        if i < start or not gate_included(gate, level, unbound, active):
            continue
        base = {"gate": i, "type": gate.type, "advisory": gate.advisory}
        if isinstance(gate, SchemaGate):
            log.append("gate_passed", step_path=step_path, attempt=n, data=base)  # validated at intake
        elif isinstance(gate, ScriptGate):
            res = run_script_gate(ctx, gate, step_path)
            data = {**base, **res.data, "reasons": res.reasons}
            if res.passed or gate.advisory:
                log.append("gate_passed" if res.passed else "gate_failed", step_path=step_path, attempt=n, data=data)
                continue
            if res.configuration_error:
                log.append("gate_failed", step_path=step_path, attempt=n, data=data)
                log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "configuration", "reasons": res.reasons})
                return Outcome(step_path, n, "escalated", res.reasons)
            cls = None
            if not res.data.get("timed_out"):
                sha = res.data.get("output_sha256")
                cls = classify.classify_gate(res.data.get("exit_code"), ctx.log.cas.read(sha) if sha else b"")
            if cls is not None and cls["class"] != "subject":
                # The gate command could not run here: the platform's problem, not the step's (§8.8).
                log.append("gate_failed", step_path=step_path, attempt=n, data=data)
                log.append("failure_classified", step_path=step_path, attempt=n, data={**cls, "gate": i})
                reasons = [f"{cls['class']} failure ({cls['code']}) running gate {i}: {cls['message']}", *res.reasons]
                log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": cls["class"], "code": cls["code"], "reasons": reasons})
                return Outcome(step_path, n, "escalated", reasons)
            if _gate_result(ctx, step_path, n, i, False, data, False):
                continue
            return _gate_failed(ctx, step_path, n, i, res.reasons)
        elif isinstance(gate, FindingsGate):
            loc = groups.locate(ctx.recipe, step_path)
            assert loc is not None
            sha = _registered(ctx, step_path, n).get("output_sha256")
            output = json.loads(ctx.log.cas.read(sha)) if sha else {}
            out = _evaluate(ctx, step_path, n, reviews.line_of(loc, i), gate, output if isinstance(output, dict) else {}, i,
                            _last_data(log.events(), "dispatched", step_path, n).get("head"))
            if out is None:
                continue
            return out
        elif isinstance(gate, ReviewGate):
            return _open_review(ctx, step, step_path, n, i)
        elif isinstance(gate, ProgramVerdictGate):
            out = _verdict_gate(ctx, step, step_path, n, i, base)
            if out is None:
                continue
            return out
        elif isinstance(gate, HumanGate):
            from . import acceptance

            accepts = acceptance.opening(ctx, step_path, i)  # the exact drafts this approval hands on (§10.4; Decision 0238)
            log.append("human_gate_opened", step_path=step_path, attempt=n, data={**base, "prompt": gate.prompt, "ref": step_path,
                                                                                   **({"accepts": accepts} if accepts else {})})
            return Outcome(step_path, n, "needs_human", [gate.prompt])
        else:  # pragma: no cover - every gate type is handled above
            raise EngineError("engine.unsupported_gate", f"unknown gate type {gate.type}")
    held = _triage_gate(ctx, step_path, n)
    if held is not None:
        return held
    from .frame import open_select_gate

    held = open_select_gate(ctx, step_path, n)
    if held is not None:
        return held
    data = _registered(ctx, step_path, n)
    held = _output_held(ctx, step_path, n, data.get("artifacts") or {})
    if held is not None:
        return held
    changed = _committed_files(ctx, step, step_path, n)
    if changed:
        data["changed_files"] = changed
    loc = groups.locate(ctx.recipe, step_path)
    if loc is not None and groups.is_judge(loc):
        data["condition"] = {"gates_passed": True}
    log.append("step_passed", step_path=step_path, attempt=n, data=data)
    _apply_triage(ctx, step_path, n)
    if reviews.review_target(step) is not None:
        return _review_finished(ctx, step, step_path, n)
    ready = refresh(ctx)
    return Outcome(step_path, n, "passed", [], ready, _completed(ctx))


def _evaluate(
    ctx: RunContext, step_path: str, n: int, line: str, gate: FindingsGate | ReviewGate, output: dict[str, Any], i: int,
    reviewed_commit: str | None, extra: dict[str, Any] | None = None,
) -> Outcome | None:
    """Record one evaluation of a findings line and the gate's outcome; ``None`` to go on with later gates.

    A finding is open unless the owner accepted it as a risk at the previous
    evaluation and it is reported again (§9.2). The gate fails when an open
    finding has a ``block_on`` severity. ``coverage.complete: false`` marks
    the evaluation partial.
    """
    log = ctx.log
    data = reviews.evaluate(log.events(), line, output, gate.block_on)
    data["gate"] = i
    if reviewed_commit:
        data["reviewed_commit"] = reviewed_commit
    data.update(extra or {})
    log.append("findings_recorded", step_path=step_path, attempt=n, data=data)
    _missed_in_review(ctx, step_path, n, line)
    reasons = reviews.blocking_reasons(data)
    ask = _late_to_ask(ctx, step_path, i, data) if not data["blocking"] and not gate.advisory else []
    if ask and reviews.pending_waiver(log.events(), step_path, i) is None:
        # Missed until now and serious: nothing goes back by itself, and nothing goes on unseen (§9.2; Decision 0244).
        why = reviews.late_reasons(ask)
        log.append("step_escalated", step_path=step_path, attempt=n,
                   data={"reason": "late_finding", "line": line, "gate": i, "findings": ask, "reasons": why})
        return Outcome(step_path, n, "escalated", why)
    gdata = {"gate": i, "type": gate.type, "advisory": gate.advisory, "blocking": data["blocking"], "partial": data["partial"], "reasons": reasons}
    if _gate_result(ctx, step_path, n, i, not data["blocking"], gdata, gate.advisory) or gate.advisory:
        return None
    return _gate_failed(ctx, step_path, n, i, reasons)


def _late_to_ask(ctx: RunContext, step_path: str, gate: int, data: dict[str, Any]) -> list[dict[str, Any]]:
    """The late findings of an evaluation the owner is asked about at once: each critical one, and each high one when
    no approval lies ahead that would show it (§9.2; Decision 0244)."""
    late = [f for f in data["findings"] if f["id"] in (data.get("late") or [])]
    if not late or (all(f["severity"] != "critical" for f in late) and _approvals_ahead(ctx, step_path, gate)):
        return []
    return late


def _node_key(loc: groups.Located) -> str:
    """A step's place in the recipe: its path without instances and iterations."""
    return "/".join([*(f.group.id for f in loc.frames), loc.node.id])


def _approvals_ahead(ctx: RunContext, step_path: str, gate: int) -> set[str]:
    """Where the owner approves work that rests on ``step_path`` after its gate ``gate``, as places in the recipe: a
    later gate of the step, or a step that depends on it. One that may yet be skipped is not counted on."""
    from .packet import for_applies

    loc = groups.locate(ctx.recipe, step_path)
    assert loc is not None and isinstance(loc.node, Step)
    record = ctx.record()
    level, unbound, active = record.ratings(), record.unbound_roles(), record.records_active()

    def asks(node: Step, start: int = 0) -> bool:
        return any(isinstance(g, HumanGate) and not g.advisory and i >= start and gate_included(g, level, unbound, active)
                   for i, g in enumerate(node.gates))

    def sure(node: Any) -> bool:
        return getattr(node, "only_if", None) is None and when_unbound_applies(node, unbound) and for_applies(node, active) \
            and tailoring.applies(node.applies_to, level)

    def collect(node: Any, prefix: str) -> set[str]:
        if not sure(node):
            return set()
        key = f"{prefix}{node.id}"
        if isinstance(node, Group):
            return set().union(*(collect(c, key + "/") for c in node.steps)) if node.steps else set()
        return {key} if asks(node) else set()

    out = {_node_key(loc)} if asks(loc.node, gate + 1) else set()
    ids = [*(f.group.id for f in loc.frames), loc.node.id]
    chain = [(ctx.recipe.recipe.steps, ids[0], "")]  # each level of the recipe: its nodes, the one the step is in, its place
    chain += [(f.group.steps, ids[j], "/".join(ids[:j]) + "/") for j, f in enumerate(loc.frames, start=1)]
    for steps, start_id, prefix in chain:
        reached = {start_id}
        grew = True
        while grew:
            more = {n.id for n in steps if n.id not in reached and reached & set(n.depends_on)}
            reached |= more
            grew = bool(more)
        for n in steps:
            if n.id in reached - {start_id}:
                out |= collect(n, prefix)
    return out


def _late_shown(ctx: RunContext, path: str, opened: Any) -> list[dict[str, Any]]:
    """The late serious findings an approval at ``path`` shows: those of reviews it rests on, still open to the owner,
    that no approval since has shown (§9.2; Decision 0244)."""
    here = groups.locate(ctx.recipe, path)
    events = ctx.log.events()
    latest = {e.data.get("line"): e for e in events if e.type == "findings_recorded"}
    out: list[dict[str, Any]] = []
    for ev in latest.values():
        late = [f for f in reviews.effective(events, ev) if f["id"] in (ev.data.get("late") or []) and f.get("status") == "late"]
        loc = groups.locate(ctx.recipe, ev.step_path) if late else None
        if loc is None or here is None or opened is None or ev.seq > opened.seq:
            continue
        if loc.frames and here.frames and here.frames[0].group.id == loc.frames[0].group.id and here.frames[0].instance_path != loc.frames[0].instance_path:
            continue  # another item's work
        ahead = _approvals_ahead(ctx, ev.step_path, int(ev.data.get("gate") or 0))
        if _node_key(here) not in ahead:
            continue
        seen = any(e.type == "human_decision" and e.data.get("kind") == "gate" and e.data.get("decision") == "approve" and ev.seq < e.seq < opened.seq
                   and (at := groups.locate(ctx.recipe, e.step_path)) is not None and _node_key(at) in ahead for e in events)
        if not seen:
            out += [{"step_path": ev.step_path, **{k: f[k] for k in ("id", "severity", "title", "location", "shown_by") if f.get(k)}} for f in late]
    return out


def _decide_late(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    """The owner's answer about problems a review missed until a late round (§9.2; Decision 0244).

    ``fix``: the check fails with them, so the work goes back as for any blocking finding, with the one more round
    that takes when a limit is used up. ``accept``: each is accepted as a risk and the work goes on.
    """
    log = ctx.log
    n = log.state().step(ref).attempt
    held = ctx.record().last("step_escalated", ref, n).data
    line, gi, found = held["line"], int(held["gate"]), list(held["findings"])
    decision_id = f"d{log.state().last_seq + 1}"
    log.append("human_decision", actor=actor, step_path=ref, attempt=n,
               data={"ref": ref, "kind": "late_finding", "decision": decision, "note": note, "decision_id": decision_id, "line": line,
                     "findings": [f["id"] for f in found], **extra})
    step = _step(ctx, ref)
    base = {"gate": gi, "type": step.gates[gi].type, "advisory": False, "after_decision": decision_id}
    if decision == "accept":
        ev = reviews.latest_evaluation(log.events(), line)
        for f in found:
            log.append("finding_dispositioned", actor=actor, step_path=ref,
                       data={"line": line, "finding": f["id"], "evaluation_seq": ev.seq, "disposition": "accepted-risk", "decision_id": decision_id, "by": "owner"})
        log.append("verification_started", step_path=ref, attempt=n, data={"after_decision": decision_id})
        log.append("gate_passed", step_path=ref, attempt=n, data={**base, "blocking": [], "accepted_risk": [f["id"] for f in found]})
        return _run_gates(ctx, step, ref, n, gi + 1)
    reasons = [*reviews.late_reasons(found), "the owner asked for " + ("it" if len(found) == 1 else "them") + " to be fixed" + (f": {note}" if note else "")]
    log.append("verification_started", step_path=ref, attempt=n, data={"after_decision": decision_id})
    log.append("gate_failed", step_path=ref, attempt=n, data={**base, "blocking": [f["id"] for f in found], "reasons": reasons})
    out = _gate_failed(ctx, ref, n, gi, reasons)
    # The owner has just allowed the round this takes, so a used-up limit does not ask for it again.
    if out.outcome == "iteration_limit":
        loc = groups.locate(ctx.recipe, ref)
        assert loc is not None and loc.frame is not None
        return _decide_iteration_limit(ctx, loc.frame.instance_path, "retry", note, actor, extra)
    if out.outcome == "correction_limit":
        rule_held = _held_correction(ctx, ref)
        if rule_held is not None and 1 in _correction_offer(ctx, rule_held)[1]:
            return _decide_correction_limit(ctx, ref, "retry", note, actor, extra, None)
    if out.outcome == "escalated":
        return _decide_escalation(ctx, ref, "retry", note, actor, extra)
    return out


def verdict_reasons(rec: dict[str, Any]) -> list[str]:
    """What a held verdict says, for the owner and the next packet: the sentence, then each defect and open item."""

    return [verdicts.describe(rec), *(f"defect {d['id']}: {d['description']}" for d in rec.get("defects") or []),
            *(f"open item {u['id']}: {u['description']}" for u in rec.get("unresolved") or [])]


def _verdict_gate(ctx: RunContext, step: Step, step_path: str, n: int, i: int, base: dict[str, Any]) -> Outcome | None:
    """A ``program_verdict`` gate (§9.1; Decisions 0229, 0232, 0234); ``None`` to go on with later gates.

    It reads this attempt's own ``verdict_recorded`` for the gate, never an earlier attempt's: a replacement version
    starts with no clearance. Complete clearance passes. A failed verdict is a completed inspection, never a reason to
    run the inspector again: the result and its evidence are kept and the step is held, so work that depends on it
    stays blocked. A judge's failed verdict ends its iteration (Decision 0026). With no declared correction route the
    held result is escalated for the owner, as are items left for a decision.
    """
    log = ctx.log
    rec = next((e for e in reversed(ctx.record().attempt_events(step_path, n))
                if e.type == "verdict_recorded" and (e.data or {}).get("gate") == i), None)
    if rec is None or rec.data.get("report") != "valid":
        reasons = [f"gate {i}: no usable verdict was recorded for attempt {n}"]
        log.append("gate_failed", step_path=step_path, attempt=n, data={**base, "reasons": reasons})
        log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "verdict_missing", "reasons": reasons})
        return Outcome(step_path, n, "escalated", reasons)
    d = rec.data
    data = {**base, "verdict_seq": rec.seq, "verdict": d["verdict"], "clearance": d["clearance"]}
    if d["clearance"] == "complete":
        log.append("gate_passed", step_path=step_path, attempt=n, data=data)
        return None
    if d["verdict"] == "passed":  # the examined items passed; the open ones go to the designated resolver (Decision 0232, Q5)
        return _open_resolution(ctx, step, step_path, n, i, rec)
    reasons = verdict_reasons(d)
    log.append("gate_failed", step_path=step_path, attempt=n, data={**data, "reasons": reasons})
    loc = groups.locate(ctx.recipe, step_path)
    if d["verdict"] == "failed" and loc is not None and groups.is_judge(loc):
        return _gate_failed(ctx, step_path, n, i, reasons)  # the iteration's work is not done; its result is kept (0026)
    if d["verdict"] == "failed":
        sent = _correct(ctx, step_path, n, i, reasons)  # a declared correction takes the defects back to the work (§9.1)
        if sent is not None:
            return sent
    held = {"reason": "verdict_failed" if d["verdict"] == "failed" else "verdict_open_items", "reasons": reasons, "gate": i,
            "verdict_seq": rec.seq, "defects": [x["id"] for x in d.get("defects") or []], "unresolved": [x["id"] for x in d.get("unresolved") or []]}
    log.append("step_escalated", step_path=step_path, attempt=n, data=held)
    return Outcome(step_path, n, "escalated", reasons)


def _open_resolution(ctx: RunContext, step: Step, step_path: str, n: int, i: int, rec: Any,
                     items: list[dict[str, Any]] | None = None) -> Outcome:
    """Hold the inspector in verification while its open items are settled (§9.1): the owner answers each in one
    structured decision, or a reviewer does in the gate's ``~settle`` step. The request names the held verdict."""
    gate = step.gates[i]
    assert isinstance(gate, ProgramVerdictGate)
    items = rec.data.get("unresolved") or [] if items is None else items
    if gate.resolve_with == "owner":
        n_items = len(items)
        prompt = (f"The check found no problem, but {n_items} item{'s' if n_items != 1 else ''} need{'s' if n_items == 1 else ''} your "
                  "decision: for each, is it satisfied, or is it a problem the work must fix?")
        ctx.log.append("human_gate_opened", step_path=step_path, attempt=n,
                       data={"gate": i, "type": "program_verdict", "prompt": prompt, "verdict_seq": rec.seq, "items": items, "ref": step_path})
        return Outcome(step_path, n, "needs_human", [prompt, *(f"open item {x['id']}: {x['description']}" for x in items)])
    spath = reviews.settle_path(step_path, step, i)
    st = ctx.log.state().step(spath).state
    if st in ("passed", "imported"):
        ctx.log.append("step_stale", step_path=spath, data={"cause": "new_attempt", "review_of": step_path})
    elif st not in ("blocked_on_deps", "stale", "escalated"):
        raise EngineError("engine.review_busy", f"{spath} is {st}; it cannot settle the open items of {step_path} attempt {n}")
    ctx.log.append("step_ready", step_path=spath, data={"review_of": step_path, "attempt": n, "gate": i, "verdict_seq": rec.seq, "items": items})
    return Outcome(step_path, n, "needs_review", [f"{spath} is ready: dispatch a reviewer to settle the open items "
                                                  f"(see `baton eligible {ctx.run_id} {spath}`)"], [spath])


def _apply_resolutions(
    ctx: RunContext, step: Step, step_path: str, n: int, i: int, verdict_seq: int, resolutions: list[dict[str, Any]], *, by: str,
    actor: str = "runtime", source: dict[str, Any],
) -> Outcome:
    """Record each conclusion on the held verdict (``verdict_resolved``), then decide the gate: every item satisfied
    clears it; a confirmed defect blocks it as a defect the program found would (Decision 0234, item 2)."""
    log = ctx.log
    defects = [r for r in resolutions if r["outcome"] == "defect"]
    ev = log.append("verdict_resolved", actor=actor, step_path=step_path, attempt=n,
                    data={"gate": i, "verdict_seq": verdict_seq, "by": by, "resolutions": resolutions, **source})
    base = {"gate": i, "type": "program_verdict", "advisory": False, "verdict_seq": verdict_seq, "resolution_seq": ev.seq}
    if not defects:
        # The rest of a verdict the owner made an exception to: the gate passes under that exception.
        waived = next((e for e in reversed(log.events()) if e.type == "gate_waived" and e.step_path == step_path
                       and e.data.get("verdict_seq") == verdict_seq), None)
        extra = ({"verdict": "failed", "waived": True, "decision_id": waived.data["decision_id"], "covers": waived.data.get("covers") or []}
                 if waived is not None else {"verdict": "passed", "clearance": "complete"})
        log.append("gate_passed", step_path=step_path, attempt=n, data={**base, **extra})
        return _run_gates(ctx, step, step_path, n, i + 1)
    who = "the owner" if by == "owner" else "the reviewer"
    reasons = [f"The check found no problem, but {who} found {len(defects)} that the work must fix.",
               *(f"defect {r['id']} ({who}): {r['evidence']}" for r in defects)]
    log.append("gate_failed", step_path=step_path, attempt=n, data={**base, "verdict": "failed", "clearance": "blocked", "reasons": reasons})
    loc = groups.locate(ctx.recipe, step_path)
    if loc is not None and groups.is_judge(loc):
        return _gate_failed(ctx, step_path, n, i, reasons)
    sent = _correct(ctx, step_path, n, i, reasons)
    if sent is not None:
        return sent
    log.append("step_escalated", step_path=step_path, attempt=n,
               data={"reason": "verdict_failed", "reasons": reasons, "gate": i, "verdict_seq": verdict_seq, "resolution_seq": ev.seq,
                     "defects": [r["id"] for r in defects], "unresolved": [], "confirmed_by": by})
    return Outcome(step_path, n, "escalated", reasons)


def _settle_request(ctx: RunContext, spath: str) -> tuple[str, int, int, int] | None:
    """``(inspector path, attempt, gate, verdict seq)`` a ``~settle`` step was readied for."""
    ev = next((e for e in reversed(ctx.log.events()) if e.type == "step_ready" and e.step_path == spath and "verdict_seq" in e.data), None)
    if ev is None:
        return None
    return ev.data["review_of"], int(ev.data["attempt"]), int(ev.data["gate"]), int(ev.data["verdict_seq"])


def _settle_problems(ctx: RunContext, spath: str, output: Any) -> list[str]:
    """Why a reviewer's conclusions cannot settle the held verdict: another verdict, or not one conclusion per item."""

    req = _settle_request(ctx, spath)
    if req is None:
        return [f"{spath} was not readied to settle a verdict"]
    if not isinstance(output, dict) or output.get("verdict") != req[3]:
        return [f"verdict must be {req[3]}, the held verdict this review settles"]
    return verdicts.check_resolutions(_settle_items(ctx, spath), output.get("resolutions"))[1]


def _settle_items(ctx: RunContext, spath: str) -> list[dict[str, Any]]:
    """The items a ``~settle`` step was readied to settle."""
    ev = next((e for e in reversed(ctx.log.events()) if e.type == "step_ready" and e.step_path == spath and "verdict_seq" in e.data), None)
    if ev is None:
        return []
    if "items" in ev.data:
        return ev.data["items"] or []
    rec = next((e for e in ctx.log.events() if e.seq == ev.data["verdict_seq"]), None)
    return (rec.data.get("unresolved") if rec else []) or []


def _open_review(ctx: RunContext, step: Step, step_path: str, n: int, i: int) -> Outcome:
    """A ``review`` gate (§9.1): the step waits in ``verifying`` while its review step is done.

    The review path (``<step_path>~review``) becomes ready; the Director picks
    a reviewer from ``eligible`` and dispatches it. A review left from an
    earlier attempt is marked stale first, so each attempt gets its own review.
    """
    log = ctx.log
    rpath = reviews.review_path(step_path, step, i)
    st = log.state().step(rpath).state
    if st in ("passed", "imported"):
        log.append("step_stale", step_path=rpath, data={"cause": "new_attempt", "review_of": step_path})
    elif st not in ("blocked_on_deps", "stale", "escalated"):
        raise EngineError("engine.review_busy", f"{rpath} is {st}; it cannot start a review of {step_path} attempt {n}")
    log.append("step_ready", step_path=rpath, data={"review_of": step_path, "attempt": n, "gate": i})
    return Outcome(step_path, n, "needs_review", [f"{rpath} is ready: dispatch a reviewer (see `baton eligible {ctx.run_id} {rpath}`)"], [rpath])


def _review_request(ctx: RunContext, rpath: str) -> tuple[str, int, int] | None:
    """``(step path, attempt, gate)`` the review at ``rpath`` was readied for."""
    ev = ctx.record().last("step_ready", rpath)
    while ev is not None and "review_of" not in ev.data:
        prior = [e for e in ctx.log.events() if e.type == "step_ready" and e.step_path == rpath and e.seq < ev.seq]
        ev = prior[-1] if prior else None
    if ev is None:
        return None
    return ev.data["review_of"], int(ev.data["attempt"]), int(ev.data["gate"])


def _review_finished(ctx: RunContext, review: Step, rpath: str, rn: int) -> Outcome:
    """The review step passed: its findings decide the reviewed step's gate, then that step goes on."""
    req = _review_request(ctx, rpath)
    target = reviews.review_target(review)
    assert target is not None
    parent, gi = target
    if req is None:  # pragma: no cover - a review is only readied by _open_review
        return Outcome(rpath, rn, "passed")
    ppath, pn, _ = req
    st = ctx.log.state().step(ppath)
    if st.state != "verifying" or st.attempt != pn:
        return Outcome(rpath, rn, "passed", [f"{ppath} attempt {pn} is no longer waiting for this review"])
    passed = ctx.record().last("step_passed", rpath, rn)
    output = json.loads(ctx.log.cas.read(passed.data["output_sha256"])) if passed and passed.data.get("output_sha256") else {}
    if isinstance(parent.gates[gi], ProgramVerdictGate):  # a reviewer settled a verdict's open items (§9.1)
        sreq = _settle_request(ctx, rpath)
        assert sreq is not None and isinstance(output, dict)  # intake checked the conclusions against the request
        events = ctx.log.events()
        return _apply_resolutions(ctx, parent, ppath, pn, gi, sreq[3], output["resolutions"], by="reviewer",
                                  source={"review": rpath, "review_attempt": rn, "reviewer": _last_data(events, "dispatched", rpath, rn).get("profile")})
    loc = groups.locate(ctx.recipe, ppath)
    assert loc is not None
    gate = parent.gates[gi]
    assert isinstance(gate, ReviewGate)
    events = ctx.log.events()
    reviewer = _last_data(events, "dispatched", rpath, rn).get("profile")
    out = _evaluate(
        ctx, ppath, pn, reviews.line_of(loc, gi), gate, output if isinstance(output, dict) else {}, gi,
        _last_data(events, "dispatched", rpath, rn).get("head"), {"review": rpath, "review_attempt": rn, "reviewer": reviewer},
    )
    if out is None:
        return _run_gates(ctx, parent, ppath, pn, gi + 1)
    return out


#: At most this many changed files are recorded with a write step's pass.
CHANGED_FILES_MAX = 500


def _committed_files(ctx: RunContext, step: Step, step_path: str, n: int) -> list[str]:
    """The files a write step's attempt committed (from its dispatch head to HEAD, Baton's own records left out), for
    counting defects found late against it (§12.4; Decision 0188, item 8). Write steps hold the workspace one at a time
    (§8.9), so the commits between are its own."""
    if step.workspace != "write":
        return []
    head = _last_data(ctx.log.events(), "dispatched", step_path, n).get("head")
    if not head:
        return []
    from . import gitops

    try:
        out = gitops.git(ctx.store.root, "diff", "--name-only", f"{head}..HEAD", check=False).stdout.splitlines()
    except gitops.GitError:  # expected: git is not usable here; nothing is counted
        return []
    own = ctx.store.baton.name + "/"
    return sorted(f for f in out if f and not f.startswith(own))[:CHANGED_FILES_MAX]


def _registered(ctx: RunContext, step_path: str, n: int) -> dict[str, Any]:
    submitted = ctx.record().last("result_submitted", step_path, n)
    return {k: submitted.data.get(k) for k in ("output_sha256", "artifacts")}


def _gate_failed(ctx: RunContext, step_path: str, n: int, gate: int | str, reasons: list[str]) -> Outcome:
    """A declared blocking gate failed: retry the step, or, for an iteration's judge, end the iteration.

    A judge (a step named in its group's ``repeat_until``) did its work; its
    gate says the iteration's work is not done. Its result is kept and the
    next iteration starts (or the instance escalates at ``max_iterations``).
    """
    loc = groups.locate(ctx.recipe, step_path)
    if loc is None or not groups.is_judge(loc):
        sent = _correct(ctx, step_path, n, gate, reasons)
        return sent if sent is not None else _failed(ctx, step_path, n, reasons)
    assert loc.frame is not None
    data = {**_registered(ctx, step_path, n), "condition": {"gates_passed": False, "gate": gate, "reasons": reasons}}
    ctx.log.append("step_passed", step_path=step_path, attempt=n, data=data)
    ready = refresh(ctx)
    ipath = loc.frame.instance_path
    limit = ctx.record().last("iteration_limit_reached", ipath)
    if limit is not None and limit.data.get("judged") == step_path and limit.data.get("judged_seq") == ctx.record().last("step_passed", step_path, n).seq:
        used = limit.data.get("ceiling") or limit.data["max_iterations"]
        return Outcome(step_path, n, "iteration_limit", [f"{ipath} used {_all_rounds(used)} allowed", *reasons], ready, _completed(ctx))
    return Outcome(step_path, n, "next_iteration", reasons, ready, _completed(ctx))


# ---------------------------------------------------------------------------
# Bounded corrections (§8.5; Decisions 0227, 0228, 0231, 0235)
# ---------------------------------------------------------------------------


def _correct(ctx: RunContext, step_path: str, n: int, gate: int | str, reasons: list[str]) -> Outcome | None:
    """A declared correction for this blocking outcome, or ``None`` when no rule sends it back.

    The outcome is substantive evidence about the subject's current submission: it is recorded against that
    submission, and either the return is authorized (``correction_authorized``: one per subject and submission, so a
    second check reporting on the same draft adds its evidence and no round) or a limit holds it
    (``correction_held``). Either way the source escalates (``correction_pending`` or ``correction_limit``) with its
    result kept; ``_finish_corrections`` keeps that result and reopens the destination once no affected work is in
    flight. A source with no rule keeps its existing behavior.
    """
    from . import corrections as cr
    from .models import CORRECTION_OUTCOMES

    recipe = ctx.recipe.recipe
    if not recipe.corrections or not isinstance(gate, int) or "/" in step_path:
        return None
    step = next((s for s in recipe.steps if s.id == step_path), None)
    if not isinstance(step, Step) or gate >= len(step.gates):
        return None
    outcome = CORRECTION_OUTCOMES.get(step.gates[gate].type)
    tops = {n.id: n for n in recipe.steps}
    matched = [(r, rt) for r, rt in cr.rules_for(recipe, step_path, gate, outcome or "")
               if isinstance(tops.get(r.subject.step or ""), Step) and len(rt.to) == 1 and _entry_of(ctx, rt.to[0]) is not None]
    if not matched:
        return None
    subject, dest = matched[0][0].subject.step, _entry_of(ctx, matched[0][1].to[0])
    matched = [(r, rt) for r, rt in matched if r.subject.step == subject and _entry_of(ctx, rt.to[0]) == dest]
    log = ctx.log
    events = log.events()
    cause = next(e.seq for e in reversed(events) if e.type == "gate_failed" and e.step_path == step_path and e.attempt == n)
    found = next((e for e in reversed(events) if e.type == "findings_recorded" and e.step_path == step_path and e.attempt == n
                  and e.data.get("gate") == gate), None)
    findings = [f for f in (found.data.get("findings") or []) if f.get("status") == "late" or (f.get("status") == "open" and f.get("id") in (found.data.get("blocking") or []))] \
        if found is not None else []
    submission = cr.accepted_seq(events, subject)
    base = {"cause": cause, "source": step_path, "attempt": n, "gate": gate, "outcome": outcome, "reasons": reasons}
    if findings:
        base["findings"] = findings
    prior = cr.open_authorization(events, subject, submission)
    if prior is not None and prior.seq in {e.seq for e in cr.unapplied(events)}:
        log.append("correction_evidence", step_path=step_path, data={"correction": prior.seq, **base})
        log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "correction_pending", "correction": prior.seq, "reasons": reasons})
        ready = refresh(ctx)
        return Outcome(step_path, n, "correction", reasons, ready, _completed(ctx))
    counts, exhausted = _correction_limits(ctx, [r for r, _ in matched], subject, submission, cause, dest)
    common = {**base, "subject": subject, "submission": submission, "to": dest}
    if dest in tops and isinstance(tops[dest], Group):
        common["entry"] = True
    if exhausted:
        held = log.append("correction_held", step_path=step_path,
                          data={**common, "rules": exhausted, "permitted": [{"rule": k, **v} for k, v in counts.items() if k not in {x["rule"] for x in exhausted}]})
        why = [f"{subject}: {_limit_phrase(x)}" for x in exhausted]
        log.append("step_escalated", step_path=step_path, attempt=n,
                   data={"reason": "correction_limit", "correction_held": held.seq, "reasons": [*why, *reasons]})
        return Outcome(step_path, n, "correction_limit", [*why, *reasons], [], _completed(ctx))
    auth = log.append("correction_authorized", step_path=step_path, data={**common, "rules": list(counts), "counts": counts})
    log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "correction_pending", "correction": auth.seq, "reasons": reasons})
    ready = refresh(ctx)
    return Outcome(step_path, n, "correction", reasons, ready, _completed(ctx))


def _entry_of(ctx: RunContext, to: Any) -> str | None:
    """The top-level node a destination reopens: a top-level step, or a top-level group with one instance (its
    ``group_entry``), else ``None`` (a ``foreach`` group's instances are reached per item)."""
    for n in ctx.recipe.recipe.steps:
        if to.step is not None and n.id == to.step and isinstance(n, Step):
            return n.id
        if to.group_entry is not None and n.id == to.group_entry and isinstance(n, Group) and not n.foreach:
            return n.id
    return None


def _entry_rounds(ctx: RunContext, dest: str) -> dict[str, Any] | None:
    """The rounds limit of a group a correction would reopen: reopening it starts one more of its rounds, so it needs
    a round within the instance's ceiling as well as the rule's permission (Decision 0235)."""
    node = next((n for n in ctx.recipe.recipe.steps if n.id == dest), None)
    if not isinstance(node, Group) or node.max_iterations is None:
        return None
    view = view_of(ctx)
    items = view.live_items(dest)
    if len(items) != 1:
        return None
    ipath = f"{dest}/{items[0]['id']}"
    cur = view.current_iteration(ipath)
    ceiling = view.ceiling(node, ipath)
    if cur is None or ceiling is None:
        return None
    return {"rule": f"group:{dest}", "group": ipath, "used": cur[0], "ceiling": ceiling, "unit": "round"}


def _correction_limits(ctx: RunContext, rules: list[Any], subject: str, submission: int | None, cause: int | None,
                       dest: str) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """``(counts, exhausted)``: each rule's use and ceiling for this subject, plus the rounds of a group the return
    would reopen. All must permit (multiple limits are conjunctive); the exhausted ones are listed in that order."""
    from . import corrections as cr

    events = ctx.log.events()
    counts: dict[str, Any] = {}
    exhausted = []
    for rule in rules:
        cap = cr.ceiling(events, rule, subject)
        u = cr.used(events, rule, subject, submission, cause)
        counts[rule.id] = {"used": u, "ceiling": cap, "unit": rule.count}
        if not cr.permits(rule, u, cap):
            exhausted.append({"rule": rule.id, **counts[rule.id]})
    rounds = _entry_rounds(ctx, dest)
    if rounds is not None:
        counts[rounds["rule"]] = {k: v for k, v in rounds.items() if k != "rule"}
        if rounds["used"] >= rounds["ceiling"]:
            exhausted.append(rounds)
    return counts, exhausted


def _is_correction_source(ctx: RunContext, step_path: str) -> bool:
    return any(rt.when.step == step_path for r in ctx.recipe.recipe.corrections for rt in r.routes)


def _limit_phrase(x: dict[str, Any]) -> str:
    if x.get("group"):
        return f"{x['used']} round{'s' if x['used'] != 1 else ''} of {x['rule'].split(':', 1)[1]} used of {x['ceiling']} allowed"
    unit = {"review_round": "review round", "gate_failure": "failed check", "owner_send_back": "send-back", "rejected_case": "rejected case"}[x["unit"]]
    return f"{x['used']} {unit}{'s' if x['used'] != 1 else ''} used of {x['ceiling']} allowed ({x['rule']})"


def _affected(ctx: RunContext, dest: str) -> set[str]:
    return {dest} | {n.id for n in _top_dependents(ctx, dest)}


def _finish_corrections(ctx: RunContext) -> list[str]:
    """Apply each authorized return whose affected work has settled (§8.5): keep every held source's result as a
    failed check, reopen the destination with the evidence, and stale what depended on the replaced work. Resumable:
    each effect is checked before it is written, and ``correction_applied`` closes the authorization."""
    from . import corrections as cr

    log = ctx.log
    reopened: list[str] = []
    for auth in cr.unapplied(log.events()):
        dest = auth.data["to"]
        affected = _affected(ctx, dest)
        rs = log.state()
        if any(s.state in groups.IN_FLIGHT and p.split("/", 1)[0] in affected for p, s in rs.steps.items()):
            continue  # in-flight work settles first; its late evidence attaches to this authorization
        linked = [auth] + [e for e in log.events() if e.type == "correction_evidence" and e.data.get("correction") == auth.seq]
        sources = []
        for ev in linked:
            path, n = ev.data["source"], int(ev.data["attempt"])
            if _open_holds(ctx, path):
                continue  # another subject of the same answer is held: the approval waits with it (Decision 0235, item 2)
            sources.append(path)
            st = log.state().step(path)
            if st.state == "escalated" and st.attempt == n:
                log.append("verification_started", step_path=path, attempt=n, data={"after_correction": auth.seq})
                log.append("step_passed", step_path=path, attempt=n,
                           data={**_registered(ctx, path, n), "condition": {"gates_passed": False, "gate": ev.data["gate"],
                                                                           "reasons": ev.data.get("reasons") or [], "correction": auth.seq}})
        dest_node = next((n for n in ctx.recipe.recipe.steps if n.id == dest), None)
        if isinstance(dest_node, Group) and dest_node.foreach:
            ipath = auth.data.get("instance") or ""
            cur = next((e.seq for e in reversed(log.events()) if e.type == "iteration_started" and e.step_path == ipath), None)
            if cur is not None and cur == auth.data.get("submission"):
                _reenter(ctx, dest_node, auth, ipath)
        elif isinstance(dest_node, Group):
            if _subject_unchanged(log.events(), auth):
                _reenter(ctx, dest_node, auth)
        elif log.state().step(dest).state in ("passed", "imported") and (
                cr.accepted_seq(log.events(), dest) == auth.data.get("submission") if dest == auth.data["subject"] else _subject_unchanged(log.events(), auth)):
            first = (auth.data.get("reasons") or [""])[0]
            reason = f"sent back by {auth.data['source']} ({auth.data['outcome']})" + (f": {first}" if first else "")
            _reopen(ctx, dest, reason, "runtime", _top_dependents(ctx, dest), {"correction": auth.seq})
            reopened.append(dest)
        for path in sources:
            if log.state().step(path).state in ("passed", "imported"):
                log.append("step_stale", step_path=path, data={"cause": "correction", "revised": dest, "correction": auth.seq})
        log.append("correction_applied", step_path=auth.step_path, data={"correction": auth.seq})
    return reopened


def _subject_unchanged(events: list[Any], auth: Any) -> bool:
    """Whether the subject is still on the submission the return replaces: nothing accepted or revised it since, apart
    from the kept result of a source that is its own subject (an approval counted on itself)."""
    subject = auth.data["subject"]
    for e in events:
        if e.seq <= auth.seq or e.step_path != subject:
            continue
        if e.type == "step_revised" or (e.type in ("step_passed", "step_imported") and (e.data.get("condition") or {}).get("correction") != auth.seq):
            return False
    return True


def _reenter(ctx: RunContext, group: Group, auth: Any, ipath: str | None = None) -> None:
    """Reopen a passed single-instance group at its entry for a declared correction (§8.5): one more round of the
    instance, linked to the authorization, whose steps start from their previous round's result with the evidence.
    Steps before ``repeat_from`` keep their ``i1`` paths and are revised in place (the first of them readied, the rest
    stale until it passes), and the work that depended on the group is stale. Earlier rounds stay as evidence."""
    log = ctx.log
    view = view_of(ctx)
    if ipath is None:  # a group with one instance
        items = view.live_items(group.id)
        if len(items) != 1:
            return
        ipath = f"{group.id}/{items[0]['id']}"
    if view.instance_state(group, group.id, ipath.rsplit("/", 1)[1]) != "passed":
        return
    cur = (view.current_iteration(ipath) or (1, 0))[0]
    data: dict[str, Any] = {"iteration": cur + 1, "from": group.steps[0].id, "entry": True, "after": auth.data["source"], "correction": auth.seq}
    ceiling = view.ceiling(group, ipath)
    if ceiling is not None:
        data["ceiling"] = ceiling
    log.append("iteration_started", step_path=ipath, data=data)
    first = (auth.data.get("reasons") or [""])[0]
    reason = f"sent back by {auth.data['source']} ({auth.data['outcome']})" + (f": {first}" if first else "")
    once = [c for c in group.steps if c.id not in groups.iterated_ids(group)]
    once_ids = {c.id for c in once}
    for c in once:
        p = f"{ipath}/i1/{c.id}"
        if not isinstance(c, Step) or log.state().step(p).state not in ("passed", "imported"):
            continue
        if set(c.depends_on) & once_ids:
            log.append("step_stale", step_path=p, data={"cause": "correction", "revised": group.id, "correction": auth.seq})
        else:
            log.append("step_revised", actor="runtime", step_path=p, attempt=None, data={"reason": reason, "correction": auth.seq})
            log.append("step_ready", step_path=p, data={"revision": True, "correction": auth.seq})
    _stale_dependents(ctx, group.id, _top_dependents(ctx, group.id), {"correction": auth.seq})


def correction_hold(ctx: RunContext, path: str) -> str | None:
    """Why dispatch of ``path`` waits on an authorized return whose effects are not done, else ``None``."""
    from . import corrections as cr

    top = path.split("/", 1)[0].split("~", 1)[0]
    for auth in cr.unapplied(ctx.log.events()):
        if top in _affected(ctx, auth.data["to"]):
            return (f"{path} waits: {auth.data['source']} sent {auth.data['to']} back for correction, which starts once the work "
                    "still in progress on it ends")
    return None


def _exhausted_correction(ctx: RunContext, step_path: str) -> str | None:
    """A revision of ``step_path`` the owner has not authorized at a held correction limit (Decision 0231, Q2)."""
    for path, st in ctx.log.state().steps.items():
        if st.state != "escalated":
            continue
        esc = ctx.record().last("step_escalated", path)
        if esc is None or esc.data.get("reason") != "correction_limit":
            continue
        held = next((e for e in reversed(ctx.log.events()) if e.type == "correction_held" and e.seq == esc.data.get("correction_held")), None)
        if held is not None and held.data.get("subject") == step_path:
            return (f"{step_path} has used its corrections ({'; '.join(_limit_phrase(x) for x in held.data.get('rules') or [])}): "
                    f"the owner decides at {path} whether to allow more")
    return None


def _workspace_reasons(step_path: str, changes: list[str]) -> list[str]:
    shown = ", ".join(changes[:20]) + (f" and {len(changes) - 20} more" if len(changes) > 20 else "")
    return [f"{step_path} may not change the working tree, but it changed: {shown}"]


def _workspace_modified(ctx: RunContext, step_path: str, n: int, changes: list[str]) -> Outcome:
    """The implicit ``workspace`` gate failed: escalate (never reverted, never retried on a changed tree)."""
    reasons = _workspace_reasons(step_path, changes)
    ctx.log.append(
        "gate_failed", step_path=step_path, attempt=n,
        data={"gate": "workspace", "type": "workspace", "implicit": True, "changed": changes, "reasons": reasons},
    )
    ctx.log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "workspace_modified", "changed": changes, "reasons": reasons})
    return Outcome(step_path, n, "escalated", reasons)


def scratch_copy(root: Path, dest: Path) -> None:
    """A scratch copy of the project for a shadow attempt and its gates (Decision 0179, item 6): project files only, without
    git's store or Baton's runs and caches. It protects the project's files; it cannot stop a command reaching outside."""
    import shutil

    root = Path(root).resolve()

    def ignore(folder: str, names: list[str]) -> set[str]:
        here = Path(folder).resolve()
        if here == root:
            return {n for n in names if n == ".git"}
        if here == root / ".baton":
            return {n for n in names if n in ("runs", "cache")}
        return set()

    shutil.copytree(root, dest, symlinks=True, ignore=ignore)


def standing_notice(profile: str, change: dict[str, Any]) -> str:
    """What the Director tells the owner when a model's standing changes (Decision 0182, item 2)."""
    tier, after = change["tier"], change["after"]
    if after == "put_back":
        return (f"{profile} failed too many of the {tier} steps it was tried on, so Baton now treats it as below {tier} until you "
                f"promote it (the setup page, or `baton workers standing {profile} --tier {tier} --promote`).")
    if after == "proven":
        return f"{profile} has done well on the {tier} steps it was tried on: it is now proven at {tier} and no longer tried."
    return f"{profile} is again tried as a candidate at {tier}."


def _trial(ctx: RunContext, step_path: str, n: int) -> dict[str, Any] | None:
    """The trial data of attempt ``n`` (``worker_selected`` with ``trial``), or ``None`` for an ordinary attempt."""
    ev = ctx.record().last("worker_selected", step_path, n)
    return dict(ev.data) if ev is not None and ev.data.get("trial") else None


def _trial_failed(ctx: RunContext, step_path: str, n: int, trial: dict[str, Any], reasons: list[str], *, counts: bool) -> Outcome:
    """A trial did not pass: record it and ready the step for the fallback, the attempt not counted (Decision 0179, items 1 and 3)."""
    log = ctx.log
    log.append("trial_failed", step_path=step_path, attempt=n,
               data={"profile": trial.get("profile"), "fallback": trial.get("fallback"), "counts": counts, "reasons": reasons[:10]})
    log.append("step_ready", step_path=step_path, data={"retry_of": n, "not_counted": True, "after": "trial_failed", "fallback": trial.get("fallback")})
    message = (f"{step_path} was tried on {trial.get('profile')}, a cheaper model, and its result did not pass; dispatch "
               f"{trial.get('fallback')} to do it again (the try is not counted against the step's attempts)")
    return Outcome(step_path, n, "retry", [message, *reasons])


_VOLATILE = (re.compile(r"attempt-\d+"), re.compile(r"\b[0-9a-f]{7,}\b"), re.compile(r"\d+"), re.compile(r"\s+"))


def _normalized_reason(reason: str) -> str:
    """A failure reason with what changes between attempts taken out: attempt numbers, SHAs, numbers, spacing."""
    r = reason.lower()
    for pat, rep in zip(_VOLATILE, ("attempt-#", "#", "#", " ")):
        r = pat.sub(rep, r)
    return r.strip()


def _failure_signature(ctx: RunContext, step_path: str, n: int) -> tuple[Any, ...] | None:
    """What attempt ``n`` failed on (change 2026-11-self-improvement, D3): the rejection or the blocking gate failure,
    and its normalized reasons. ``None`` when it was not one, or when the owner decided it (a human gate, triage,
    selection, a protected change in warn mode): the owner is already in the loop. ``None`` too for a review or
    findings gate: a reviewer judging a new round is not a fixed check."""
    events = ctx.record().attempt_events(step_path, n)
    if any(e.type == "human_decision" for e in events):
        return None
    last = next((e for e in reversed(events) if e.type == "result_rejected" or (e.type == "gate_failed" and not (e.data or {}).get("advisory"))), None)
    if last is None:
        return None
    d = last.data or {}
    if last.type == "gate_failed" and d.get("type") in ("review", "findings"):
        return None  # a reviewer's judgment of new work, bounded by the loop's own rounds (§9.1), not a fixed check
    gate = d.get("gate") if last.type == "gate_failed" else None
    return (last.type, gate, frozenset(_normalized_reason(str(r)) for r in d.get("reasons") or []))


def _attempt_spend(ctx: RunContext, step_path: str, upto: int) -> dict[str, Any]:
    """What a step's attempts 1..``upto`` cost, as ``stats`` counts it (§12.4): priced, included or unknown, never estimated."""
    from .sme import _usage

    out: dict[str, Any] = {"usd": 0.0, "attempts_priced": 0, "attempts_included": 0, "attempts_unknown": 0}
    rec = ctx.record()
    for k in range(1, upto + 1):
        sel = rec.last("worker_selected", step_path, k)
        if sel is None:
            continue
        u = _usage(ctx.run_dir, step_path, k)
        usd = u.get("cost_usd") if u else None
        if isinstance(usd, (int, float)) and not isinstance(usd, bool):
            out["usd"] += float(usd)
            out["attempts_priced"] += 1
        elif (sel.data or {}).get("included") is True:
            out["attempts_included"] += 1
        else:
            out["attempts_unknown"] += 1
    out["usd"] = round(out["usd"], 6)
    return out


def _repeated_failure(ctx: RunContext, step_path: str, n: int) -> Outcome | None:
    """The circuit breaker (§8.8; Decision 0188, item 2): the same failure on two consecutive counted attempts
    escalates instead of retrying, with the spend so far, and records a ``repeated_failure`` case."""
    from . import sme

    events = ctx.log.events()
    ready = next((e for e in reversed(events) if e.type == "step_ready" and e.step_path == step_path), None)
    prev = (ready.data or {}).get("retry_of") if ready is not None else None
    if not isinstance(prev, int) or (ready.data or {}).get("not_counted") or _trial(ctx, step_path, prev) is not None:
        return None
    now, before = _failure_signature(ctx, step_path, n), _failure_signature(ctx, step_path, prev)
    if now is None or now != before:
        return None
    last = next(e for e in reversed(ctx.record().attempt_events(step_path, n)) if e.type in ("result_rejected", "gate_failed"))
    reasons = [str(r) for r in (last.data or {}).get("reasons") or []]
    spend = _attempt_spend(ctx, step_path, n)
    message = f"the same failure on attempts {prev} and {n}; trying again would fail the same way"
    esc = ctx.log.append("step_escalated", step_path=step_path, attempt=n, data={
        "reason": "repeated_failure", "reasons": [message, *reasons], "attempts": [prev, n], "spend": spend,
        "failure": {"event": now[0], "gate": now[1]}})
    from .locks import project_lock

    with project_lock(ctx.store.baton):
        ctx.store.project_log().append("process_feedback", data={
            "kind": "repeated_failure", "text": redact_text("; ".join(reasons))[:2000] or message, "run": ctx.run_id,
            "step_path": step_path, "attempt": n, "qualified": sme.qualified(ctx.recipe.recipe.ref, step_path),
            "source": "detector:repeated_failure", "evidence": [str(last.seq), str(esc.seq)]})
    return Outcome(step_path, n, "escalated", [message, *reasons])


def _output_held(ctx: RunContext, step_path: str, n: int, artifacts: dict[str, Any]) -> Outcome | None:
    """No lost update (§8.9; criterion 6): a standing record this attempt updates moved on past what the run saw, so
    its acceptance is held and the step gets a merge attempt with the newer version, not counted against its budget."""
    if not ctx.recipe.recipe.project_outputs:
        return None
    from . import handoff

    found = handoff.holds(ctx, step_path, artifacts)
    if not found:
        return None
    for h in found:
        ctx.log.append("output_held", step_path=step_path, attempt=n, data=h)
    reasons = [handoff.hold_message(h) for h in found]
    ctx.log.append("step_ready", step_path=step_path, data={"retry_of": n, "not_counted": True, "after": "output_held",
                                                            "roles": [h["role"] for h in found]})
    return Outcome(step_path, n, "retry", reasons)


def _failed(ctx: RunContext, step_path: str, n: int, reasons: list[str]) -> Outcome:
    """Back to ``ready`` for another attempt, or ``escalated`` when the budget is used.

    A trial attempt goes back to ``ready`` for its fallback without spending the budget; a trial that ran out of time
    is not evidence about the model (Decision 0179).
    """
    trial = _trial(ctx, step_path, n)
    if trial is not None:
        timed_out = ctx.record().last("step_timed_out", step_path, n) is not None
        return _trial_failed(ctx, step_path, n, trial, reasons, counts=not timed_out)
    repeated = _repeated_failure(ctx, step_path, n)
    if repeated is not None:
        return repeated
    try:
        ctx.log.append("step_ready", step_path=step_path, data={"retry_of": n})
        return Outcome(step_path, n, "retry", reasons)
    except IllegalTransition as e:
        if e.code != "state.attempts_exhausted":
            raise
    ctx.log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "attempts_exhausted", "reasons": reasons})
    return Outcome(step_path, n, "escalated", reasons)


def _resources_call(fn: Callable[[], Any]) -> Any:
    """Machine resource files are configuration: their problems are refusals, not bugs."""
    from .known_workers import KnownWorkersError
    from .resources import ResourcesError

    try:
        return fn()
    except (ResourcesError, KnownWorkersError) as e:
        raise EngineError("configuration.resources", str(e)) from e


def observe_capability(project: Any, profile: str, capability: str, state: str, evidence: str, *, run_id: str | None,
                       step_path: str | None, attempt: int | None, harness_version: str | None = None) -> dict[str, Any] | None:
    """Record what a real dispatch showed about a capability (0084, 0085).

    A change of state is written to the machine's capability states and, with
    the attempt that produced it, to the project log (``capability_observed``,
    §8.2). A re-observation of the same state records nothing. Returns the
    event's data, or ``None`` when nothing changed.
    """
    from . import capability_states as cs
    from .sme import project_append

    before, after = cs.record(project.home, profile, capability, state, by="observed", evidence=evidence, run=run_id,
                              step_path=step_path, attempt=attempt, harness_version=harness_version)
    if before == after:
        return None
    data = {"profile": profile, "capability": capability, "state": state, "previous": before.state, "evidence": redact_text(evidence),
            "run": run_id, "step_path": step_path, "attempt": attempt}
    if harness_version:
        data["harness_version"] = harness_version
    project_append(project, "capability_observed", data)
    return data


_VERSIONS: dict[tuple[str, float, int], str | None] = {}


def harness_version(exe: str, adapter: Any, env: dict[str, str]) -> str | None:
    """``<exe> --version``, parsed; cached per executable file (path, mtime, size), so an upgrade is seen (0086)."""
    import os
    import subprocess

    try:
        st = os.stat(exe)
    except OSError as e:
        diag.note("harness.version_stat_failed", "engine:harness_version", error=f"{type(e).__name__}: {e}", exe=str(exe))
        return None
    key = (exe, st.st_mtime, st.st_size)
    if key not in _VERSIONS:
        try:
            out = subprocess.run(adapter.version_argv(exe), env=env, capture_output=True, text=True, timeout=30, check=False)
            _VERSIONS[key] = adapter.parse_version(out.stdout or out.stderr)
        except (OSError, subprocess.SubprocessError) as e:
            diag.note("harness.version_probe_failed", "engine:harness_version", error=f"{type(e).__name__}: {e}", exe=str(exe))
            _VERSIONS[key] = None
    return _VERSIONS[key]


def observe_schema_gate(project: Any, ctx: RunContext, step_path: str, attempt: int) -> dict[str, Any] | None:
    """Count the attempt's schema-gate result against its profile's ``structured_output`` (0087).

    Three failures in a row on one profile, counted machine-wide, record it
    ``absent`` (with ``capability_observed``); a pass resets the count. Nothing
    is counted for a profile that does not claim it, or an attempt whose output
    schema was not checked.
    """
    from . import capability_states as cs
    from .sme import project_append

    mine = [e for e in ctx.log.events() if e.step_path == step_path and e.attempt == attempt]
    verdict = next((e.data["output_schema"] for e in reversed(mine)
                    if e.type in ("result_rejected", "gate_passed") and e.data.get("output_schema")), None)
    profile = _last_data(ctx.log.events(), "dispatched", step_path, attempt).get("profile")
    if verdict is None or profile is None:
        return None
    found = project.profiles().get(profile)
    if found is None or "structured_output" not in found.capabilities:
        return None
    before, after = cs.schema_gate(project.home, profile, verdict == "passed", run=ctx.run_id, step_path=step_path, attempt=attempt)
    if before.state == after.state:
        return None
    data = {"profile": profile, "capability": "structured_output", "state": after.state, "previous": before.state,
            "evidence": after.evidence, "run": ctx.run_id, "step_path": step_path, "attempt": attempt}
    project_append(project, "capability_observed", data)
    return data


def classify_exit(child: ChildResult, signals: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    """Failure class for a worker that exited without a result (§8.8; rules in ``classify.py``)."""
    return classify.classify_exit(child.exit_code, child.tail, signals)


#: Interruptions a step with ``restart: once`` is restarted after (§8.8; Decision 0236): a worker that stopped with no
#: result for no reason Baton can name, was killed (often for memory), or ran out of time. A platform failure that needs
#: a fix, a configuration problem, a dead supervisor, a changed working tree and every delivered result keep their path.
RESTARTABLE = {("unknown", None), ("platform", "killed"), ("platform", "out_of_memory"), ("subject", "timeout")}


def _occurrence_key(ctx: RunContext, step_path: str, n: int) -> str | None:
    """The interrupted work's identity: its step path and the hashes of its pinned packet inputs (Decision 0235, item 4).
    A retry, another worker or another Director runs the same occurrence; new inputs are new work."""
    try:
        manifest = json.loads((ctx.attempt_dir(step_path, n) / "packet" / "manifest.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):  # expected: no packet to compare, so the restart cannot be shown safe
        return None
    pinned = [[i.get("name"), i.get("sha256")] for i in manifest.get("inputs") or []]
    # a revision (a declared correction's included) asks for a new submission: new work, even from identical inputs
    revisions = [e.seq for e in ctx.log.events() if e.type == "step_revised" and e.step_path == step_path]
    return hashlib.sha256(json.dumps([step_path, pinned, revisions]).encode("utf-8")).hexdigest()


def _restart(ctx: RunContext, step_path: str, n: int, cls: dict[str, Any]) -> Outcome | None:
    """One automatic restart of an interrupted attempt, where the step allows it (§8.8; Decisions 0231 Q4, 0235, 0236).

    The worker has stopped (the supervisor saw it exit, or stopped it at its time limit) and left no result; the
    caller has checked the working tree is unchanged. The step is readied without spending an attempt, recording the
    occurrence it restarts. A second interruption of the same occurrence escalates to the owner (``interrupted_again``),
    timeouts included. ``None`` when no restart applies and the ordinary path goes on.
    """
    node = groups.locate(ctx.recipe, step_path)
    if node is None or not isinstance(node.node, Step) or node.node.restart != "once":
        return None
    if (cls.get("class"), cls.get("code")) not in RESTARTABLE and (cls.get("class"), None) not in RESTARTABLE:
        return None
    key = _occurrence_key(ctx, step_path, n)
    if key is None:
        return None
    log = ctx.log
    earlier = next((e for e in log.events() if e.type == "step_ready" and e.step_path == step_path
                    and (e.data.get("restart") or {}).get("occurrence") == key), None)
    message = f"{cls.get('class')} failure ({cls.get('code')}): {cls.get('message')}"
    if earlier is not None:
        origin = earlier.data["restart"]["origin"]
        reasons = [f"{step_path} was interrupted again (attempt {n}) after its one automatic restart (attempt {origin} was the first): "
                   f"{message}"]
        log.append("step_escalated", step_path=step_path, attempt=n, data={
            "reason": "interrupted_again", "code": cls.get("code"), "restart": {"origin": origin, "occurrence": key}, "reasons": reasons})
        return Outcome(step_path, n, "escalated", reasons)
    log.append("step_ready", step_path=step_path, data={"retry_of": n, "not_counted": True, "after": "interrupted",
                                                        "restart": {"origin": n, "occurrence": key, "code": cls.get("code")}})
    return Outcome(step_path, n, "retry", [f"{message}; restarted once, without spending an attempt"])


def finish_child(
    ctx: RunContext,
    step_path: str,
    n: int,
    child: ChildResult,
    *,
    actor: str = "runtime",
    signals: list[dict[str, Any]] | None = None,
    workspace_changes: list[str] | None = None,
) -> Outcome:
    """Take in an attached worker's ending: intake when it wrote a result, else classify.

    Over the time limit: ``step_timed_out``, then retry or escalate like a failed
    gate. Exited without ``result.json``: ``attempt_orphaned``, classified, and
    escalated with its class (platform failures wait for a fix, §8.8).
    """
    log = ctx.log
    if child.timed_out or not (ctx.attempt_dir(step_path, n) / "result" / "result.json").is_file():
        node = groups.locate(ctx.recipe, step_path)
        if node is not None and isinstance(node.node, Step):
            # No report to take in: record that the check gave no verdict, and why (§8.10).
            _record_verdicts(ctx, step_path, n, _assess_verdicts(ctx, node.node, step_path, n, worker_exit=child.as_dict(), status=None,
                                                                 output=None, problems=[]))
    if child.timed_out:
        log.append("step_timed_out", step_path=step_path, attempt=n, data=child.as_dict())
        if workspace_changes:
            reasons = _workspace_reasons(step_path, workspace_changes)
            log.append("step_escalated", step_path=step_path, attempt=n, data={"reason": "workspace_modified", "changed": workspace_changes, "reasons": reasons})
            return Outcome(step_path, n, "escalated", reasons)
        cls = classify.timed_out(child.duration_s)
        log.append("failure_classified", step_path=step_path, attempt=n, data=cls)
        restarted = _restart(ctx, step_path, n, cls)
        if restarted is not None:
            return restarted
        return _failed(ctx, step_path, n, [cls["message"]])
    if (ctx.attempt_dir(step_path, n) / "result" / "result.json").is_file():
        return submit(ctx, step_path, actor=actor, workspace_changes=workspace_changes, worker_exit=child.as_dict())
    cls = classify_exit(child, signals)
    log.append("attempt_orphaned", step_path=step_path, attempt=n, data=child.as_dict())
    log.append("failure_classified", step_path=step_path, attempt=n, data=cls)
    reasons = [f"{cls['class']} failure ({cls['code']}): {cls['message']}"]
    trial = _trial(ctx, step_path, n)
    if trial is not None and not workspace_changes:
        return _trial_failed(ctx, step_path, n, trial, reasons, counts=False)  # not evidence about the model (0179)
    if not workspace_changes:
        restarted = _restart(ctx, step_path, n, cls)
        if restarted is not None:
            return restarted
    esc: dict[str, Any] = {"reason": cls["class"], "code": cls["code"], "reasons": reasons}
    if workspace_changes:
        reasons += _workspace_reasons(step_path, workspace_changes)
        esc["changed"] = workspace_changes
    log.append("step_escalated", step_path=step_path, attempt=n, data=esc)
    return Outcome(step_path, n, "escalated", reasons)


# -- waiting steps (§8.7; Decisions 0154 item 5, 0165) --------------------------


def check_not_met(ctx: RunContext, step_path: str, n: int, result_dir: Path | None = None) -> bool:
    """Whether a waiting step's check reported its condition not met (``not_met.json``, no ``result.json``)."""
    from .program_runner import NOT_MET_FILE

    r = result_dir or ctx.attempt_dir(step_path, n) / "result"
    return (r / NOT_MET_FILE).is_file() and not (r / "result.json").is_file()


def check_met(ctx: RunContext, step_path: str, n: int) -> bool:
    """Whether a waiting step's first check, at dispatch, reported its condition met (a completed ``result.json``)."""
    try:
        res = json.loads((ctx.attempt_dir(step_path, n) / "result" / "result.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):  # expected: no result, or one intake will reject with its reason
        return False
    return isinstance(res, dict) and res.get("status") == "completed" and getattr(_step(ctx, step_path), "wait", None) is not None


def start_wait(ctx: RunContext, step_path: str, n: int, waits_config: Any, *, actor: str = "runtime",
               workspace_changes: list[str] | None = None) -> Outcome:
    """The first check found the condition not met: the step waits, with its deadline, and no process stays (criterion 2).

    The wait is the step's ``until``, cut to the project's ``waits.max`` (Decision 0165, item 5).
    With ``workspace_changes`` the check's answer was thrown away, whichever it was (Decision 0220).
    """
    from .models import duration_seconds
    from .supervisor import fmt
    from .waits import first_check_text

    step = _step(ctx, step_path)
    w = step.wait
    if w is None:  # pragma: no cover - only a waiting step's check reports not met
        raise EngineError("engine.not_waiting", f"{step_path} does not wait")
    asked = duration_seconds(w.until)
    limit = waits_config.max_seconds()
    until_s = min(asked, limit)
    deadline = fmt(ctx.log.clock() + timedelta(seconds=until_s))
    data: dict[str, Any] = {"until": w.until, "deadline": deadline, "program": step.program, "on_expire": w.on_expire}
    if w.every:
        data["every"] = w.every
    if asked > limit:
        data["cut_to"] = str(waits_config.max)  # the project's longest wait (the owner is told at start)
    if workspace_changes:
        data["changed"] = workspace_changes
    ctx.log.append("wait_started", actor=actor, step_path=step_path, attempt=n, data=data)
    return Outcome(step_path, n, "waiting", [f"{step_path} waits until {deadline}: {first_check_text(data)}"])


def expire_wait(ctx: RunContext, step_path: str, n: int) -> Outcome:
    """The deadline passed: the wait stops and the owner decides (criterion 7). Nothing waits forever."""
    started = ctx.record().last("wait_started", step_path, n)
    data = started.data if started else {}
    ctx.log.append("wait_expired", step_path=step_path, attempt=n, data={"deadline": data.get("deadline")})
    skip = data.get("on_expire") == "skip"
    reasons = [f"{step_path} waited until {data.get('deadline')} and its condition was not met"
               + ("; the recipe allows going on without it" if skip else "")]
    ctx.log.append("step_escalated", step_path=step_path, attempt=n,
                   data={"reason": "wait_expired", "on_expire": data.get("on_expire", "escalate"), "reasons": reasons})
    return Outcome(step_path, n, "escalated", reasons)


def checks_failed(ctx: RunContext, step_path: str, n: int, failures: int, last: str, changes: list[str] | None = None) -> Outcome:
    """The check failed too many times in a row: a broken check must not look like a quiet market (Decision 0165, item 2).

    A check that saw the project's files change (``changes``, the last one's) counts as failed (Decision 0220).
    """
    reasons = [f"the check of {step_path} failed {failures} times in a row; the last time: {last}"]
    ctx.log.append("step_escalated", step_path=step_path, attempt=n,
                   data={"reason": "workspace_modified" if changes else "wait_check_failed", "failures": failures,
                         **({"changed": changes} if changes else {}), "reasons": reasons})
    return Outcome(step_path, n, "escalated", reasons)


def _level_passed(dispatched: dict[str, Any]) -> dict[str, Any]:
    """The reasoning level an attempt ran at, for the track record (§6.4; Decision 0242, item 4)."""
    passed = (dispatched.get("reasoning") or {}).get("passed")
    return {"reasoning": passed} if passed else {}


def adapter_argv(adapter: Any, profile: WorkerProfile, built: Any, workspace: Path | None, mode: str, tools: Any, level: Any) -> list[str] | None:
    """The adapter's command for a built packet, with the tool and reasoning plans only where the adapter takes them."""
    plans = {k: v for k, v in (("tools", tools), ("reasoning", level)) if v is not None}
    return adapter.command(profile, built.dir, built.result_dir, workspace, mode, **plans)


def resolve_effort(ctx: RunContext, node: Any, config: Any, step_path: str | None = None) -> tuple[str, str]:
    """The step's effort (``S`` | ``M`` | ``L``) and where it came from (§8.7).

    ``effort`` on the step; else ``effort_from`` resolved from the record; else
    (or when that does not resolve to a known effort) ``effort.default`` from
    ``project.yaml`` (§18 #9: M).
    """
    from .models import EFFORTS
    from .packet import _NotApplicable, _resolve, _Unresolvable

    if getattr(node, "effort", None):
        return node.effort, "step"
    ref = getattr(node, "effort_from", None)
    if ref:
        try:
            loc = groups.locate(ctx.recipe, step_path or node.id)
            value = _resolve(ctx, ctx.record(), "effort", ref, loc).inline
        except (_Unresolvable, _NotApplicable, EngineError) as e:
            return config.default, f"default ({ref} did not resolve: {e})"
        if value in EFFORTS:
            return value, "effort_from"
        return config.default, f"default ({ref} is {value!r}, not one of {', '.join(EFFORTS)})"
    if getattr(node, "program", None):
        return "S", "program default"  # a program step's default effort (Decision 0156, item 8)
    return config.default, "default"


def _leaf_steps(nodes: list[Any]) -> list[Step]:
    out: list[Step] = []
    for n in nodes:
        out += _leaf_steps(n.steps) if isinstance(n, Group) else [n]
    return out


def program_step_attempts(loaded: Any) -> dict[str, int]:
    """Attempts per program step id: one unless the step raises it (Decision 0156, item 4)."""
    out: dict[str, int] = {}

    def visit(nodes: list[Any]) -> None:
        for n in nodes:
            if isinstance(n, Group):
                visit(n.steps)
            elif n.program is not None:
                out[n.id] = n.max_attempts or 1

    visit(loaded.recipe.steps)
    return out


def program_profile(program: Any, env: Any, *, wait: bool = False) -> WorkerProfile:
    """The profile a program step runs under (§6.3 ``program``): a clean environment with only the secrets the program names."""
    from .adapters.program import PROFILE_PREFIX  # noqa: F401  (the name is ``program:<id>``)
    from .models import ProfileAuth

    secrets_ = program.spec.reach.secrets
    auth = ProfileAuth(mode="api_key", env={n: f"secret:{n}" for n in secrets_}) if secrets_ else ProfileAuth(mode="none")
    return WorkerProfile(
        adapter="program", creator="program", env_mode="clean", auth=auth,
        options={"program": program.id, "program_dir": str(program.root), "bin_dir": str(env.bin_dir), "entry": list(program.spec.entry),
                 **({"wait": True} if wait else {})},
    )


def program_routing(loaded: Any, node: Step, step_path: str, home: Path) -> Any:
    """A program step's eligibility: its program, the one executor, when it is ready here (§5.9; criteria 3, 6).

    Not ready, it is the one exclusion, with what to install or set; dispatch then refuses.
    """
    from . import program_env
    from .adapters.program import PROFILE_PREFIX
    from .routing import Eligibility

    out = Eligibility(step_path)
    name = f"{PROFILE_PREFIX}{node.program}"
    ready = program_env.readiness(loaded.programs[node.program], home)
    if not ready.ready:
        out.excluded.append({"profile": name, "reasons": ready.reasons})
        return out
    reasons = ["the step's own program, shipped with the recipe: no routing"] + ([ready.note] if ready.note else [])
    out.eligible.append({"profile": name, "adapter": "program", "program": node.program, "vendor": "program", "creator": "program", "reasons": reasons})
    return out


def programs_not_ready(loaded: Any, home: Path) -> list[dict[str, Any]]:
    """Each program of a recipe that is not ready on this machine, with the steps that use it and why (criterion 6)."""
    from . import program_env

    steps: dict[str, list[str]] = {}

    def visit(nodes: list[Any], prefix: str) -> None:
        for n in nodes:
            if isinstance(n, Group):
                visit(n.steps, f"{prefix}{n.id}/")
            elif n.program is not None:
                steps.setdefault(n.program, []).append(f"{prefix}{n.id}")

    visit(loaded.recipe.steps, "")
    out = []
    for tid, used_by in sorted(steps.items()):
        r = program_env.readiness(loaded.programs[tid], home)
        if not r.ready:
            out.append({"recipe": loaded.recipe.ref, "program": tid, "steps": used_by, "reasons": r.reasons})
    return out


def escalate_no_worker(ctx: RunContext, step_path: str, excluded: list[dict[str, Any]], *, actor: str = "runtime",
                       attempt: int | None = None) -> Outcome:
    """A ready step with no eligible worker escalates (§8.4; §18 #2: never fails the run).

    ``attempt``: the attempt whose ending left no worker (``capability_absent``, 0086), so its result says so.
    """
    reasons = [f"{e['profile']}: {'; '.join(e['reasons'])}" for e in excluded] or ["no worker profiles on this machine"]
    ctx.log.append("step_escalated", actor=actor, step_path=step_path, attempt=attempt, data={"reason": "no_eligible_worker", "reasons": reasons})
    return Outcome(step_path, ctx.log.state().step(step_path).attempt, "escalated", reasons)


# ---------------------------------------------------------------------------
# Owner decisions
# ---------------------------------------------------------------------------

GATE_DECISIONS = ("approve", "reject")
ESCALATION_DECISIONS = ("retry", "abandon")
#: At a group's round limit: exactly one more round, the number of rounds the owner states, or stop (Decision 0228).
#: A serious problem a review missed until a late round (§9.2; Decision 0244).
LATE_FINDING_DECISIONS = ("fix", "accept")
ITERATION_LIMIT_DECISIONS = ("retry", "extend", "abandon")


def _rounds_at_limit(view: groups.View, group: Group, ipath: str, lim: Any) -> dict[str, Any]:
    """Lifetime use and the current ceiling of an instance held at its limit, in rounds (Decision 0228)."""
    used = int(lim.data["iteration"])
    ceiling = view.ceiling(group, ipath) or used
    limit = int(group.max_iterations or ceiling)
    return {"used": used, "ceiling": ceiling, "remaining": max(ceiling - used, 0), "limit": limit, "granted": ceiling - limit,
            "extend_max": limit}


def _all_rounds(n: Any) -> str:
    """"all 3 rounds", "its 1 round"."""
    return f"its {n} round" if n == 1 else f"all {n} rounds"


def iteration_limit_options(group: Group, rounds: dict[str, Any]) -> list[dict[str, Any]]:
    """The owner's choices at a round limit, each with its exact effect: the numbers are part of what is asked, so a
    changed offer has a new request id (Decision 0228)."""
    used = rounds["used"]
    values = {"next": used + 1, "after": used + 2, "max": rounds["extend_max"]}
    decisions = [d for d in ITERATION_LIMIT_DECISIONS if d != "extend" or rounds["extend_max"] >= 2]
    return labels.options("iteration_limit", decisions, values=values)
#: An expired wait: wait another period, go on without it (only where the step declares on_expire: skip), or stop (Decision 0165, item 9).
WAIT_EXPIRED_DECISIONS = ("retry", "skip", "abandon")


def _escalation_decisions(ctx: RunContext, path: str) -> tuple[str, ...]:
    """The decisions an escalated step takes: ``skip`` only after an expired wait whose step allows it."""
    esc = ctx.record().last("step_escalated", path)
    if esc is not None and esc.data.get("reason") == "wait_expired" and esc.data.get("on_expire") == "skip":
        return WAIT_EXPIRED_DECISIONS
    if esc is not None and esc.data.get("reason") == "late_finding":
        return LATE_FINDING_DECISIONS
    return ESCALATION_DECISIONS


def _gate_options(ctx: RunContext, path: str, gate: Any) -> list[dict[str, Any]]:
    """A human gate's options with labels: the implicit triage, protected and framing gates, or a recipe's gate."""
    if gate in ("triage", "protected", "locked"):
        return labels.options(gate, GATE_DECISIONS)
    if gate == "select":
        from .frame import FRAME_DECISIONS

        return labels.options("frame", FRAME_DECISIONS)
    over: dict[str, str] = {}
    if isinstance(gate, int):
        try:
            g = _step(ctx, path).gates[gate]
            if getattr(g, "labels", None) is not None:
                over = g.labels.model_dump(exclude_none=True)
        except (EngineError, IndexError):  # expected: no label override: the defaults apply
            pass
    return labels.options("gate", GATE_DECISIONS, over)


def pending_decisions(ctx: RunContext) -> list[dict[str, Any]]:
    """Decisions owed by the owner, each with the ``ref`` to pass to ``decide``.

    ``gate``: a step awaiting a human gate (``approve`` | ``reject``).
    ``escalation``: an escalated step (``retry`` with a fresh attempt budget | ``abandon``).
    """
    out = []
    record = ctx.record()
    view = view_of(ctx)
    for path, st in sorted(ctx.log.state().steps.items()):
        if st.state in ("awaiting_human", "escalated") and "/" in path and view.live_reason(path, dispatch=False):
            continue  # inside a superseded or abandoned instance, or an earlier iteration
        if st.state == "escalated" and reviews.split_review(path):
            req = _review_request(ctx, path)
            if req is None or ctx.log.state().step(req[0]).state != "verifying" or ctx.log.state().step(req[0]).attempt != req[1]:
                continue  # its step has moved on; the next attempt readies the review again
        if st.state == "awaiting_human" and (opened := record.last("human_gate_opened", path, st.attempt)) is not None \
                and opened.data.get("type") == "program_verdict":
            out.append({"ref": path, "step_path": path, "attempt": st.attempt, "kind": "verdict_items", "prompt": opened.data["prompt"],
                        "verdict_seq": opened.data["verdict_seq"], "items": opened.data.get("items") or [],
                        **{"check": c for c in verdicts.checks(record.events, path) if c["verdict_seq"] == opened.data["verdict_seq"]},
                        "options": [labels.option("verdict_items", "resolve",
                                                  command=f"baton decide {ctx.run_id} {path} resolve --answers '<json>' --note \"<your words>\"")]})
        elif st.state == "awaiting_human":
            from . import acceptance, backlog

            opened = record.last("human_gate_opened", path, st.attempt)
            out.append(
                {
                    "ref": path, "step_path": path, "attempt": st.attempt, "kind": "gate",
                    "prompt": opened.data["prompt"] if opened else "",
                    "options": _gate_options(ctx, path, opened.data.get("gate") if opened else None),
                    **({"accepts": opened.data["accepts"]} if opened is not None and opened.data.get("accepts") else {}),
                    **({"handing_on": [v["text"] for v in acceptance.view(ctx) if v["at"] == path]}
                       if opened is not None and opened.data.get("accepts") else {}),
                    **({"list_update": upd} if (upd := backlog.update_shown(ctx, path, bool(opened and opened.data.get("accepts")))) else {}),
                    **_cases_shown(ctx, path, st.attempt),
                    **({"late_findings": late} if (late := _late_shown(ctx, path, opened)) else {}),
                }
            )
        elif st.state == "escalated":
            esc = record.last("step_escalated", path)
            d = esc.data if esc else {}
            if d.get("reason") == "correction_pending":
                continue  # an authorized return waits for work in progress, not for the owner (§8.5)
            if d.get("reason") == "correction_limit":
                if _held_correction(ctx, path) is not None:
                    out.append(_correction_limit_entry(ctx, path, st.attempt, d))
                continue
            entry = {
                "ref": path, "step_path": path, "attempt": st.attempt, "kind": "escalation",
                "reason": d.get("reason"), "reasons": d.get("reasons") or [],
                "questions": recorded_questions(d.get("questions")),
                "options": labels.options("blocked" if d.get("reason") == "blocked" else d["reason"] if d.get("reason") in ("wait_expired", "late_finding") else "escalation",
                                          _escalation_decisions(ctx, path)),
            }
            if d.get("reason") == "late_finding":
                entry["late_findings"] = [{"step_path": path, **f} for f in d.get("findings") or []]
            if str(d.get("reason") or "").startswith("verdict_"):
                found = [c for c in verdicts.checks(record.events, path) if c["gate"] == d.get("gate")]
                if found:
                    entry["check"] = found[0]  # what the check found, for the owner (§13.8)
            if d.get("reason") in ("platform", "unknown"):
                from .sme import incident_for

                inc = incident_for(ctx.store.project_log().events(), ctx.run_id, path, st.attempt)
                if inc is not None and inc["status"] == "open":
                    entry["incident"] = inc["id"]  # the step waits on the incident (§8.8)
            out.append(entry)
    if awaiting_baseline(ctx.log.events(), kind="adoption"):
        from .adopt import baseline_path

        bp = baseline_path(ctx.store.baton, ctx.run_id)
        if bp.is_file():
            out.append({
                "ref": "baseline", "step_path": None, "kind": "baseline", "path": bp.relative_to(ctx.store.root).as_posix(),
                "prompt": f"Review the adoption baseline ({bp.relative_to(ctx.store.root).as_posix()}), edit it if needed, then establish it",
                "options": [labels.option("baseline", "establish", command=f"baton establish-baseline {ctx.run_id} --note \"<your words>\"")],
            })
    for ipath, lim in view.pending_limits():
        d = lim.data
        hit = groups.locate_instance(ctx.recipe, ipath)
        assert hit is not None and isinstance(hit[0].node, Group)
        group = hit[0].node
        rounds = _rounds_at_limit(view, group, ipath, lim)
        out.append(
            {
                "ref": ipath, "step_path": ipath, "kind": "iteration_limit", "iteration": d.get("iteration"),
                "max_iterations": d.get("max_iterations"), "reason": "iteration_limit", "rounds": rounds,
                "reasons": [f"{ipath} used {_all_rounds(rounds['ceiling'])} allowed without meeting its exit condition", *(d.get("reasons") or [])],
                "options": iteration_limit_options(group, rounds),
            }
        )
    out += skip_notices(ctx)
    out += rating_signals(ctx)
    if ctx.log.state().state == "active":
        from . import publish

        out += publish.pending(ctx)
        from . import acceptance, file_locks

        out += acceptance.pending(ctx)

        out += file_locks.pending(ctx)
        out += _bundle_pending(ctx)
    return out


def decide(
    ctx: RunContext, ref: str, decision: str, note: str = "", *, actor: str = "human", recorded_by: str | None = None,
    path: str | None = None, answers: Any = None, partial: bool = False, rounds: int | None = None, harder: bool = False,
) -> Outcome:
    """Record the owner's decision, verbatim, then continue the step.

    ``harder``: with ``retry`` or ``extend``, the tries it allows think one level harder (:mod:`baton.harder`).

    ``ref`` is the step path of a step awaiting a human gate or escalated.
    Gate: ``approve`` passes the gate and runs any later gates; ``reject``
    fails it, and the note becomes the next attempt's feedback. Escalation:
    ``retry`` readies the step with a fresh attempt budget (the note is the
    owner's answer, carried as the next attempt's feedback); ``abandon``
    abandons the step.
    """
    log = ctx.log
    extra = {"recorded_by": recorded_by} if recorded_by else {}
    if harder:
        from .harder import DECISIONS, HARDER

        if decision not in DECISIONS:
            raise EngineError("decide.bad_harder", f"--harder goes with retry or extend, got {decision!r}")
        extra["reasoning"] = HARDER
    if ref.startswith("skip:"):
        return _decide_skip_notice(ctx, ref, decision, note, actor, extra)
    if ref.startswith("rating:"):
        return _decide_rating_signal(ctx, ref, decision, note, actor, extra)
    if ref.startswith(("publish:", "drift:")):
        return _decide_deliverable(ctx, ref, decision, note, actor, extra, path)
    if ref.startswith("accept:"):  # a file in the way of an accepted draft (§10.4; Decision 0238 Q5)
        from . import acceptance

        res = acceptance.decide(ctx, ref, decision, note, actor, extra, path)
        ready = refresh(ctx)
        sp = acceptance.set_at(ctx.recipe.recipe, ref.removeprefix("accept:")) or ref
        return Outcome(sp, ctx.log.state().step(sp).attempt, "recorded", [f"{decision}: {res['path']}"], ready, _completed(ctx))
    if ref.startswith("lock:"):
        if path is not None:
            raise EngineError("decide.bad_decision", "--path is only for a publish conflict (alternate)")
        return _decide_locked_change(ctx, ref, decision, note, actor, extra)
    if ref.startswith("bundle:"):
        if path is not None:
            raise EngineError("decide.bad_decision", "--path is only for a publish conflict (alternate)")
        return _decide_bundle_edited(ctx, ref, decision, note, actor, extra)
    if path is not None:
        raise EngineError("decide.bad_decision", "--path is only for a publish conflict (alternate)")
    if rounds is not None and groups.locate_instance(ctx.recipe, ref) is None and _held_correction(ctx, ref) is None:
        raise EngineError("decide.bad_rounds", "--rounds is only for a repeated piece of work at its round limit (retry or extend)")
    held = log.state().step(ref)
    if held.state == "awaiting_human":
        opened_v = ctx.record().last("human_gate_opened", ref, held.attempt)
        if opened_v is not None and opened_v.data.get("type") == "program_verdict":
            return _decide_verdict_items(ctx, ref, decision, note, actor, extra, answers, opened_v)
    if held.state == "awaiting_human" and decision in GATE_DECISIONS and (answers is not None or decision == "reject"):
        case_rule = _case_rule(ctx, ref)
        if case_rule is not None:
            return _decide_cases(ctx, ref, decision, note, actor, extra, answers, *case_rule)
    if decision == "answer":
        return _decide_open_answers(ctx, ref, note, actor, extra, answers, partial)
    if answers is not None or partial:
        if _blocked_escalation(ctx, ref) is not None:
            return _decide_answers(ctx, ref, decision, note, actor, extra, answers, partial)
        return _decide_with_open_answers(ctx, ref, decision, note, actor, recorded_by, path, answers, partial, harder)
    if "#" in ref:
        return _decide_finding(ctx, ref, decision, note, actor, extra)
    if log.state().step(ref).state == "escalated" and _held_correction(ctx, ref) is not None:
        return _decide_correction_limit(ctx, ref, decision, note, actor, extra, rounds)
    if groups.locate_instance(ctx.recipe, ref) is not None:
        return _decide_iteration_limit(ctx, ref, decision, note, actor, extra, rounds)
    current = log.state().step(ref)
    if current.state == "escalated":
        return _decide_escalation(ctx, ref, decision, note, actor, extra)
    if current.state == "stale":
        return _decide_stale(ctx, ref, decision, note, actor, extra)
    opened_gate = None
    if current.state == "awaiting_human":
        o = ctx.record().last("human_gate_opened", ref, current.attempt)
        opened_gate = o.data.get("gate") if o else None
    if opened_gate == "select" and decision != "reject":
        raise EngineError("decide.bad_decision", f"{ref} waits on the owner's selection: decide select --items <ids>, or reject")
    if decision not in GATE_DECISIONS:
        raise EngineError("decide.bad_decision", f"decision must be one of {GATE_DECISIONS}, got {decision!r}")
    if current.state != "awaiting_human":
        raise EngineError("decide.nothing_pending", f"{ref} has no open owner decision (it is {current.state})")
    step = _step(ctx, ref)
    n = current.attempt
    opened = ctx.record().last("human_gate_opened", ref, n)
    gate_index = opened.data["gate"]
    log.append(
        "human_decision",
        actor=actor,
        step_path=ref,
        attempt=n,
        data={"ref": ref, "kind": "gate", "gate": gate_index, "decision": decision, "note": note, **_shown(ctx, ref, n, decision), **extra},
    )
    if gate_index == "triage":  # the implicit approval of a triage result (§5.5)
        return _decide_triage(ctx, step, ref, n, decision, note)
    if gate_index == "select":  # a proposing step's implicit selection (§11.6); select itself goes through frame.select
        from .frame import reject_reasons

        reasons = reject_reasons(ctx, note)
        log.append("gate_failed", step_path=ref, attempt=n, data={"gate": "select", "type": "select", "implicit": True, "reasons": reasons})
        return _failed(ctx, ref, n, reasons)
    if gate_index == "protected":  # the implicit protected gate in warn mode (§9.4)
        base: dict[str, Any] = {"gate": "protected", "type": "protected", "implicit": True}
        if decision == "approve":
            log.append("gate_passed", step_path=ref, attempt=n, data={**base, "approved": True})
            return _after_protected(ctx, step, ref, n)
        reasons = [f"the owner did not accept the change to protected paths: {note}" if note else "the owner did not accept the change to protected paths"]
        log.append("gate_failed", step_path=ref, attempt=n, data={**base, "reasons": reasons})
        return _gate_failed(ctx, ref, n, "protected", reasons)
    if gate_index == "locked":  # the implicit locked gate in warn mode (§9.4; Decision 0173)
        return _decide_locked_gate(ctx, step, ref, n, decision, note, opened)
    base = {"gate": gate_index, "type": "human", "advisory": step.gates[gate_index].advisory}
    if decision == "approve":
        log.append("gate_passed", step_path=ref, attempt=n, data=base)
        g = step.gates[gate_index]
        if isinstance(g, HumanGate) and g.locks is not None:  # the owner's approval locks the set (§9.4; Decision 0173)
            from . import file_locks

            dec = ctx.record().last("human_decision", ref, n)
            file_locks.record(log, ctx.store.root, key=file_locks.key_of(ctx.recipe.recipe.ref, ref, gate_index), step_path=ref,
                              gate=gate_index, globs=g.lock_globs(), mode=g.lock_mode(), cause="approved", attempt=n,
                              decision_id=f"d{dec.seq}" if dec else None)
        return _run_gates(ctx, step, ref, n, gate_index + 1)
    reasons = [f"the owner did not approve: {note}" if note else "the owner did not approve"]
    log.append("gate_failed", step_path=ref, attempt=n, data={**base, "reasons": reasons})
    if step.gates[gate_index].advisory:
        return _run_gates(ctx, step, ref, n, gate_index + 1)
    return _gate_failed(ctx, ref, n, gate_index, reasons)


def _case_rule(ctx: RunContext, ref: str) -> tuple[Any, Any] | None:
    """``(rule, route)`` when the approval ``ref`` is waiting on is counted per rejected case (§8.5)."""
    from . import corrections as cr

    if "/" in ref:
        return None
    st = ctx.log.state().step(ref)
    opened = ctx.record().last("human_gate_opened", ref, st.attempt)
    if opened is None or not isinstance(opened.data.get("gate"), int):
        return None
    for rule, route in cr.rules_for(ctx.recipe.recipe, ref, int(opened.data["gate"]), "rejected"):
        if rule.count == "rejected_case" and rule.rows is not None and rule.subject.group:
            return rule, route
    return None


def _cases_shown(ctx: RunContext, path: str, attempt: int) -> dict[str, Any]:
    """``{cases}`` for an approval counted per rejected case: what it was shown, to answer one by one (§13.8)."""
    from . import corrections as cr

    hit = _case_rule(ctx, path)
    if hit is None:
        return {}
    try:
        return {"cases": cr.expected_cases(ctx.attempt_dir(path, attempt) / "packet", hit[0])}
    except (OSError, ValueError):  # expected: the packet was pruned or never written; decide names the problem when answered
        return {}


def _decide_cases(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any], answers: Any,
                  rule: Any, route: Any) -> Outcome:
    """The owner's answer on each case an approval showed (§8.5; Decision 0235, item 2).

    ``answers`` is ``[{program, case, outcome: approve | reject}]``, one per case in the approval's pinned rows; the
    whole answer is checked, then recorded as one decision. With no rejected case it approves; otherwise each program
    with rejected cases goes back on its own, within its own limit.
    """
    from . import corrections as cr

    n = ctx.log.state().step(ref).attempt
    expected = cr.expected_cases(ctx.attempt_dir(ref, n) / "packet", rule)
    if answers is None:
        raise EngineError("decide.cases_required", f"{ref} is answered case by case: --answers '[{{\"program\", \"case\", \"outcome\": "
                                                   f"\"approve\"|\"reject\"}}]' with one row for each of {len(expected)} cases")
    live = {i["id"] for i in view_of(ctx).live_items(rule.subject.group)}
    rows, problems = cr.check_cases(expected, answers, live)
    if problems:
        raise EngineError("decide.bad_cases", "; ".join(problems))
    rejected = [r for r in rows if r["outcome"] == "reject"]
    if decision == "approve" and rejected:
        raise EngineError("decide.bad_cases", f"{len(rejected)} case(s) are rejected: decide reject with this answer")
    if decision == "reject" and not rejected:
        raise EngineError("decide.bad_cases", "no case is rejected: decide approve with this answer")
    step = _step(ctx, ref)
    g = int(ctx.record().last("human_gate_opened", ref, n).data["gate"])
    log = ctx.log
    log.append("human_decision", actor=actor, step_path=ref, attempt=n,
               data={"ref": ref, "kind": "gate", "gate": g, "decision": decision, "note": note, "cases": rows,
                     **_shown(ctx, ref, n, decision), **extra})
    base = {"gate": g, "type": "human", "advisory": step.gates[g].advisory}
    if decision == "approve":
        log.append("gate_passed", step_path=ref, attempt=n, data=base)
        return _run_gates(ctx, step, ref, n, g + 1)
    named = ", ".join(f"{r['program']}/{r['case']}" for r in rejected)
    reasons = [f"the owner rejected {len(rejected)} case{'s' if len(rejected) != 1 else ''} ({named})" + (f": {note}" if note else "")]
    failed = log.append("gate_failed", step_path=ref, attempt=n, data={**base, "reasons": reasons, "cases": rejected})
    return _correct_cases(ctx, ref, n, g, reasons, rejected, rule, failed.seq)


def _correct_cases(ctx: RunContext, ref: str, n: int, gate: int, reasons: list[str], rejected: list[dict[str, str]], rule: Any,
                   cause: int) -> Outcome:
    """Send each program with rejected cases back to its own instance, within its own limit (Decision 0235, item 2):
    a program within its limit goes back now; one past it holds, with the approval, for the owner. Every rejected row
    is recorded, even past the limit."""
    from . import corrections as cr

    group = rule.subject.group
    rules = [r for r, _ in cr.rules_for(ctx.recipe.recipe, ref, gate, "rejected") if r.count == "rejected_case" and r.subject.group == group]
    log = ctx.log
    by_program: dict[str, list[dict[str, str]]] = {}
    for r in rejected:
        by_program.setdefault(r["program"], []).append({"program": r["program"], "case": r["case"]})
    first_auth = first_held = None
    for pid, rows in by_program.items():
        subject = f"{group}/{pid}"
        events = log.events()
        submission = next((e.seq for e in reversed(events) if e.type == "iteration_started" and e.step_path == subject), None)
        counts: dict[str, Any] = {}
        exhausted = []
        for r in rules:
            cap = cr.ceiling(events, r, subject)
            u = cr.used(events, r, subject, submission, cause, rows=len(rows))
            counts[r.id] = {"used": u, "ceiling": cap, "unit": r.count}
            if not cr.permits(r, u, cap):
                exhausted.append({"rule": r.id, **counts[r.id]})
        common = {"cause": cause, "source": ref, "attempt": n, "gate": gate, "outcome": "rejected", "reasons": reasons, "subject": subject,
                  "submission": submission, "to": group, "entry": True, "instance": subject, "cases": rows}
        if exhausted:
            held = log.append("correction_held", step_path=ref, data={**common, "rules": exhausted, "permitted": [
                {"rule": k, **v} for k, v in counts.items() if k not in {x["rule"] for x in exhausted}]})
            first_held = first_held or held
        else:
            auth = log.append("correction_authorized", step_path=ref, data={**common, "rules": list(counts), "counts": counts})
            first_auth = first_auth or auth
    if first_held is not None:
        why = [f"{e.data['subject']}: {_limit_phrase(x)}" for e in log.events() if e.type == "correction_held" and e.seq >= first_held.seq
               and e.step_path == ref for x in e.data["rules"]]
        log.append("step_escalated", step_path=ref, attempt=n, data={"reason": "correction_limit", "correction_held": first_held.seq,
                                                                    "reasons": [*why, *reasons]})
        ready = refresh(ctx)  # the programs within their limits go back now
        return Outcome(ref, n, "correction_limit", [*why, *reasons], ready, _completed(ctx))
    assert first_auth is not None
    log.append("step_escalated", step_path=ref, attempt=n, data={"reason": "correction_pending", "correction": first_auth.seq, "reasons": reasons})
    ready = refresh(ctx)
    return Outcome(ref, n, "correction", reasons, ready, _completed(ctx))


def _decide_verdict_items(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any], answers: Any,
                          opened: Any) -> Outcome:
    """The owner's conclusion on each item a program verdict left open (§9.1; Decision 0232, Q5).

    ``answers`` is ``{verdict, items: [{id, outcome, evidence}]}``: ``verdict`` the sequence of the held verdict the
    request named, so an answer to an earlier request cannot settle a newer one; one conclusion per open item, the
    whole set checked before anything is recorded.
    """

    if decision != "resolve":
        raise EngineError("decide.bad_decision", f"{ref} waits on the owner's conclusion on each open item: decide resolve --answers "
                                                 "'{\"verdict\": <seq>, \"items\": [{\"id\", \"outcome\": \"satisfied\"|\"defect\", \"evidence\"}]}'")
    seq = opened.data["verdict_seq"]
    if not isinstance(answers, dict) or answers.get("verdict") != seq:
        raise EngineError("decide.stale", f"this answer is not for the held verdict: give \"verdict\": {seq} with the answers")
    resolutions, problems = verdicts.check_resolutions(opened.data.get("items") or [], answers.get("items"))
    if problems:
        raise EngineError("decide.bad_resolution", "; ".join(problems))
    n = ctx.log.state().step(ref).attempt
    dec = ctx.log.append("human_decision", actor=actor, step_path=ref, attempt=n,
                         data={"ref": ref, "kind": "verdict_items", "gate": opened.data["gate"], "decision": decision, "verdict_seq": seq,
                               "items": resolutions, "note": note, **extra})
    return _apply_resolutions(ctx, _step(ctx, ref), ref, n, int(opened.data["gate"]), seq, resolutions, by="owner", actor=actor,
                              source={"decision_seq": dec.seq})


def _decide_deliverable(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any], path: str | None) -> Outcome:
    """A publish conflict (overwrite | keep | alternate) or drift (leave), §10.4, §10.5."""
    from . import publish

    if ref.startswith("publish:"):
        res = publish.decide_conflict(ctx, ref, decision, note, actor, extra, path)
    else:
        if path is not None:
            raise EngineError("decide.bad_decision", "--path is only for a publish conflict (alternate)")
        res = publish.decide_drift(ctx, ref, decision, note, actor, extra)
    sp = ref.split(":", 1)[1].rsplit(".", 1)[0]
    ready = refresh(ctx)
    return Outcome(sp, ctx.log.state().step(sp).attempt, "recorded", [f"{decision}: {res.get('path') or ''}".rstrip(": ")], ready, _completed(ctx))


RATING_DECISIONS = ("retriage", "dismiss")


def rating_signals(ctx: RunContext) -> list[dict[str, Any]]:
    """Workers' signals that a rating looks wrong, one pending decision per axis (§5.5; Decision 0147 #3).

    A signal counts until the owner decides ``rating:<axis>`` or the ratings
    are set again; one that suggests the current rating is not shown. It blocks
    no step and does not hold completion.
    """
    if ctx.log.state().state != "active":
        return []
    cx = ctx.recipe.recipe.complexity
    ratings = ctx.record().ratings()
    if cx is None or ratings is None:
        return []
    open_: dict[str, list[Any]] = {}
    for e in ctx.log.events():
        if e.type == "rating_signal_recorded":
            open_.setdefault(e.data.get("axis"), []).append(e)
        elif e.type in ("complexity_set", "retriage_applied"):
            open_.clear()
        elif e.type == "human_decision" and e.data.get("kind") == "rating_signal":
            open_.pop(str(e.data.get("ref", "")).split(":", 1)[-1], None)
    out = []
    for axis in tailoring.scales(cx):
        sigs = [e for e in open_.get(axis, []) if e.data.get("suggested") != ratings.get(axis)]
        if not sigs:
            continue
        name = "the size" if axis == tailoring.LEVEL_AXIS else f"the {axis} rating"
        why = "; ".join(f"{e.step_path} suggests {e.data.get('suggested')}: {e.data.get('reason')}" for e in sigs)
        out.append({
            "ref": f"rating:{axis}", "step_path": None, "kind": "rating_signal", "axis": axis, "rating": ratings.get(axis),
            "signals": [{"step_path": e.step_path, "attempt": e.attempt, "suggested": e.data.get("suggested"), "reason": e.data.get("reason"),
                         "seq": e.seq}
                        for e in sigs],
            "prompt": f"The work may need {name} changed from {ratings.get(axis)} ({why}). Re-assess it, or keep it as it is?",
            "options": labels.options("rating_signal", RATING_DECISIONS),
        })
    return out


def _decide_rating_signal(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    """``retriage`` starts a re-triage of the axis with the workers' reasons; ``dismiss`` keeps the rating."""
    if decision not in RATING_DECISIONS:
        raise EngineError("decide.bad_decision", f"{ref} is a rating signal; decision must be one of {RATING_DECISIONS}, got {decision!r}")
    pending = next((p for p in rating_signals(ctx) if p["ref"] == ref), None)
    if pending is None:
        raise EngineError("decide.nothing_pending", f"{ref} is not a pending rating signal of run {ctx.run_id}")
    axis = pending["axis"]
    reason = "; ".join(f"{s['step_path']} suggests {axis} {s['suggested']}: {s['reason']}" for s in pending["signals"])
    if note:
        reason += f" (the owner: {note})"
    if decision == "retriage":
        _retriage_check(ctx, reason, [axis])  # refuse before recording anything
    ctx.log.append("human_decision", actor=actor, data={"ref": ref, "kind": "rating_signal", "decision": decision, "note": note,
                                                        "axis": axis, "signals": len(pending["signals"]), **extra})
    if decision == "retriage":
        return retriage(ctx, reason, axes=[axis], actor=actor)
    return Outcome(ref, 0, "recorded", [f"dismissed: {axis} stays {pending['rating']}"], refresh(ctx), _completed(ctx))


FINDING_DECISIONS = ("accept-risk",)
SKIP_DECISIONS = ("acknowledge",)


def skip_notices(ctx: RunContext) -> list[dict[str, Any]]:
    """Reports of a blocking gate or approval skipped outside Baton (§12.4) not yet acknowledged by the owner."""
    acked = {e.data.get("ref") for e in ctx.log.events() if e.type == "human_decision" and e.data.get("kind") == "skip_notice"}
    plog = ctx.store.project_log().events()
    texts = {e.seq: e.data for e in plog if e.type == "process_feedback"}
    out = []
    for e in plog:
        if e.type == "step_skip_recorded" and e.data.get("run") == ctx.run_id and e.data.get("surfaced") and f"skip:{e.seq}" not in acked:
            fb = texts.get(e.data.get("feedback_seq"), {})
            gate = e.data.get("gate")
            what = f"gate {gate} of {e.data.get('step_path')}" if gate is not None else f"step {e.data.get('step_path')}"
            out.append({
                "ref": f"skip:{e.seq}", "step_path": e.data.get("step_path"), "kind": "skip_notice",
                "prompt": f"Reported: {what} was skipped outside Baton: {fb.get('text', '')}"
                          + (" (the owner was told at the time)" if e.data.get("informed_owner") else ""),
                "options": labels.options("skip_notice", SKIP_DECISIONS),
            })
    return out


def _gate_index(step: Step, spec: str) -> int:
    """A declared gate named by index, or by type when the step declares exactly one of it."""
    s = str(spec).strip()
    if s.isdigit() and int(s) < len(step.gates):
        return int(s)
    hits = [i for i, g in enumerate(step.gates) if g.type == s]
    if len(hits) != 1:
        raise EngineError("feedback.unknown_gate", f"{step.id} has no single gate {s!r}; name it by index (0-{len(step.gates) - 1}) or a type it declares once")
    return hits[0]


def _decide_skip_notice(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    if decision not in SKIP_DECISIONS:
        raise EngineError("decide.bad_decision", f"{ref} is a skip notice; decision must be one of {SKIP_DECISIONS}, got {decision!r}")
    notice = next((n for n in skip_notices(ctx) if n["ref"] == ref), None)
    if notice is None:
        raise EngineError("decide.nothing_pending", f"{ref} is not a pending skip notice of run {ctx.run_id}")
    ctx.log.append("human_decision", actor=actor, data={"ref": ref, "kind": "skip_notice", "decision": "acknowledge", "note": note,
                                                         "step_path": notice["step_path"], **extra})
    return Outcome(notice["step_path"] or ref, 0, "recorded", [f"{ref} acknowledged"])
STALE_DECISIONS = ("confirm",)


def stale_runnable(ctx: RunContext, path: str, view: groups.View | None = None) -> str | None:
    """Why a ``stale`` step cannot be re-run or confirmed yet, or ``None`` when it is runnable (§8.1)."""
    view = view or view_of(ctx)
    if view.rs.step(path).state != "stale":
        return f"{path} is {view.rs.step(path).state}, not stale"
    loc = groups.locate(ctx.recipe, path)
    if loc is None:
        return f"{path} is not a step of {ctx.recipe.recipe.ref}"
    why = view.live_reason(path)
    if why:
        return why
    if not view.deps_met(loc.node, loc.frame):
        unmet = [d for d in loc.node.depends_on if view.state(groups.child_path(loc.frame, d)) not in SATISFIES_DEPS]
        return f"its dependencies are not satisfied again yet: {', '.join(unmet)}"
    return None


def _decide_stale(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    """The owner confirms a stale step unchanged: its earlier accepted result stands (§8.1, §8.9)."""
    if decision not in STALE_DECISIONS:
        raise EngineError("decide.bad_decision", f"{ref} is stale; the owner may {STALE_DECISIONS[0]!r} it unchanged (or dispatch it to re-run), got {decision!r}")
    why = stale_runnable(ctx, ref)
    if why:
        raise EngineError("decide.stale_not_runnable", f"{ref} cannot be confirmed yet: {why}")
    log = ctx.log
    n = log.state().step(ref).attempt
    prev = next(e for e in reversed(log.events()) if e.step_path == ref and e.type in ("step_passed", "step_imported"))
    stale_ev = next(e for e in reversed(log.events()) if e.step_path == ref and e.type == "step_stale")
    node = groups.locate(ctx.recipe, ref)
    certifies = node is not None and isinstance(node.node, Step) and any(g.type in ("human", "findings", "review", "program_verdict") for g in node.node.gates)
    if (prev.data.get("condition") or {}).get("correction") or (stale_ev.data.get("cause") == "correction" and (_is_correction_source(ctx, ref) or certifies)):
        # A check or approval that held or certified the replaced work must look at the replacement (§8.5).
        raise EngineError("decide.needs_fresh_check", f"{ref} checked the work that was sent back for correction; it must check the replacement: dispatch it")
    hd = log.append(
        "human_decision", actor=actor, step_path=ref, attempt=None,
        data={"ref": ref, "kind": "stale", "decision": decision, "note": note, **extra},
    )
    data = {k: v for k, v in prev.data.items() if k != "confirmed"}
    data["confirmed"] = {"decision_seq": hd.seq, "previous_seq": prev.seq}
    log.append("step_passed", step_path=ref, attempt=n or None, data=data)
    ready = refresh(ctx)
    return Outcome(ref, n, "confirmed", [note] if note else [], ready, _completed(ctx))


def _finding_ref(ctx: RunContext, step_path: str, finding: str) -> tuple[Any, dict[str, Any]]:
    """``(findings_recorded event, finding)`` for a finding recorded on ``step_path`` (``F1`` or ``<gate>:F1``).

    Only the latest evaluation of a line can be dispositioned: a later review
    has superseded an earlier one.
    """
    gate = None
    fid = finding
    if ":" in finding and finding.split(":", 1)[0].isdigit():
        g, fid = finding.split(":", 1)
        gate = int(g)
    events = ctx.log.events()
    evs = [e for e in events if e.type == "findings_recorded" and e.step_path == step_path and (gate is None or e.data.get("gate") == gate)
           and any(f["id"] == fid for f in e.data.get("findings") or [])]
    if not evs:
        raise EngineError("disposition.unknown_finding", f"no finding {fid!r} was recorded on {step_path}" + (f" by gate {gate}" if gate is not None else ""))
    lines = {e.data["line"] for e in evs}
    if len(lines) > 1:
        raise EngineError("disposition.ambiguous_finding", f"{fid!r} was recorded on {step_path} by several gates; name it as <gate>:{fid}")
    ev = evs[-1]
    latest = reviews.latest_evaluation(events, ev.data["line"])
    if latest is not None and latest.seq != ev.seq:
        raise EngineError("disposition.superseded", f"finding {fid!r} of {step_path} was reviewed again since (at {latest.step_path}); disposition the latest review's findings")
    return ev, next(f for f in ev.data["findings"] if f["id"] == fid)


def _decide_finding(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    """The owner accepts a finding as a risk (``<step_path>#<finding>``, decision ``accept-risk``, §9.2)."""
    step_path, finding = ref.split("#", 1)
    if decision not in FINDING_DECISIONS:
        raise EngineError("decide.bad_decision", f"{ref} is a finding; decision must be one of {FINDING_DECISIONS}, got {decision!r}")
    ev, f = _finding_ref(ctx, step_path, finding)
    log = ctx.log
    decision_id = f"d{log.state().last_seq + 1}"
    log.append(
        "human_decision", actor=actor, step_path=step_path,
        data={"ref": ref, "kind": "finding", "decision": "accepted-risk", "note": note, "decision_id": decision_id, "finding": f["id"], **extra},
    )
    log.append(
        "finding_dispositioned", actor=actor, step_path=step_path,
        data={"line": ev.data["line"], "finding": f["id"], "evaluation_seq": ev.seq, "disposition": "accepted-risk", "decision_id": decision_id, "by": "owner"},
    )
    return Outcome(step_path, ev.attempt or 0, "recorded", [f"{f['id']} accepted as a risk ({decision_id})"])


def disposition(
    ctx: RunContext, step_path: str, finding: str, value: str, evidence: str | None = None, *, actor: str = "director"
) -> Outcome:
    """Record a disposition of a finding (§9.2): the Director relaying evidence, or an owner decision.

    ``fixed`` needs a commit or ``file:line``; ``rejected`` a ``file:line`` at the
    reviewed commit or a test reference; ``accepted-risk`` the id of the owner's
    decision accepting that finding (``decide <step>#<finding> accept-risk``).
    A disposition takes effect at the next evaluation of the finding's line:
    the next review re-reporting a ``fixed`` or ``rejected`` finding reopens it.
    """
    if value not in reviews.DISPOSITIONS:
        raise EngineError("disposition.bad_value", f"disposition must be one of {reviews.DISPOSITIONS}, got {value!r}")
    ev, f = _finding_ref(ctx, step_path, finding)
    data: dict[str, Any] = {"line": ev.data["line"], "finding": f["id"], "evaluation_seq": ev.seq, "disposition": value}
    if value == "accepted-risk":
        dec = ctx.record().decision((evidence or "").strip())
        if dec is None or dec.data.get("kind") != "finding" or dec.step_path != step_path or dec.data.get("finding") != f["id"]:
            raise EngineError(
                "disposition.needs_owner_decision",
                f"accepted-risk needs the owner's decision on this finding: record it with `baton decide {ctx.run_id} '{step_path}#{f['id']}' accept-risk --note \"<the owner's words>\"`",
            )
        data.update(decision_id=dec.data["decision_id"], by="owner")
    else:
        bad = reviews.check_evidence(ctx.store.root, value, evidence, reviewed_commit=ev.data.get("reviewed_commit"))
        if bad:
            raise EngineError("disposition.bad_evidence", f"{value} {f['id']} refused: " + "; ".join(bad))
        data.update(evidence=evidence, by="director", provisional=False)
    ctx.log.append("finding_dispositioned", actor=actor, step_path=step_path, data=data)
    return Outcome(step_path, ev.attempt or 0, "recorded", [f"{f['id']} {value}"])


def waive(ctx: RunContext, step_path: str, gate: str, reason: str, *, actor: str = "human", recorded_by: str | None = None,
          occurrence: int | None = None) -> Outcome:
    """Waive one occurrence of a gate on one step (§9.3); the reason is the owner's decision, verbatim.

    Covers the failed occurrence the step still holds (an escalated step whose
    last attempt failed this gate: the step goes on with its later gates; a
    judge at its iteration limit: the iteration goes on as if the judge had
    passed), else the next occurrence (a pending waiver, consumed by the next
    evaluation of the gate, or for ``independence`` by the next dispatch).
    """
    if not reason.strip():
        raise EngineError("waive.reason_required", "a waiver needs the owner's reason")
    loc = groups.locate(ctx.recipe, step_path)
    if loc is None or not isinstance(loc.node, Step):
        raise EngineError("engine.unknown_step", f"{step_path} is not a step of {ctx.recipe.recipe.ref}")
    step = loc.node
    g = reviews.resolve_gate(step, gate)
    if isinstance(g, int) and isinstance(step.gates[g], ProgramVerdictGate):
        return _waive_verdict(ctx, step, step_path, g, reason, occurrence, actor=actor, recorded_by=recorded_by)
    if occurrence is not None:
        raise EngineError("waive.bad_occurrence", "--occurrence names a held check's verdict; this gate has none")
    log = ctx.log
    rs = log.state()
    st = rs.step(step_path)
    record = ctx.record()
    held = None
    if g != "independence" and st.state == "escalated":
        esc = record.last("step_escalated", step_path, st.attempt)
        failed = [e for e in record.attempt_events(step_path, st.attempt) if e.type == "gate_failed" and not e.data.get("advisory")]
        if esc is not None and esc.data.get("reason") in ("attempts_exhausted", "repeated_failure") and failed and failed[-1].data.get("gate") == g:
            held = "escalated"
        elif esc is not None and esc.data.get("reason") == "record_format_older" and g == "record_format":
            held = "escalated"
    elif g != "independence" and st.state == "passed" and groups.is_judge(loc):
        cond = groups.View(ctx.recipe, log.events(), rs, log.cas).condition(step_path) or {}
        lim = None
        if cond.get("gates_passed") is False and cond.get("gate") == g:
            assert loc.frame is not None
            f = loc.frame
            lim = view_of(ctx).pending_limit(f.group, f.group_path, f.instance)
        if lim is not None and lim.data.get("judged") == step_path:
            level = record.ratings()
            later = [i for i, x in enumerate(step.gates) if isinstance(g, int) and i > g and gate_included(x, level, record.unbound_roles(), record.records_active())
                     and not x.advisory and not isinstance(x, SchemaGate)]
            if later:
                raise EngineError("waive.later_gates", f"gates {later} of {step_path} never ran after gate {g} failed; decide {f.instance_path} retry instead")
            held = "judge"
    if held is None and reviews.pending_waiver(log.events(), step_path, g) is not None:
        raise EngineError("waive.already_pending", f"{step_path} already has a pending waiver of gate {g}")
    decision_id = f"d{rs.last_seq + 1}"
    log.append(
        "human_decision", actor=actor, step_path=step_path,
        data={"ref": step_path, "kind": "waiver", "gate": g, "decision": "waive", "note": reason, "decision_id": decision_id, **({"recorded_by": recorded_by} if recorded_by else {})},
    )
    base = {"gate": g, "reason": reason, "decision_id": decision_id}
    if held == "escalated":
        n = st.attempt
        log.append("gate_waived", actor=actor, step_path=step_path, data={**base, "scope": "held", "attempt": n})
        log.append("verification_started", step_path=step_path, attempt=n, data={"after_waiver": decision_id})
        if g == "protected":
            return _after_protected(ctx, step, step_path, n)
        if g == "record_format":
            return _after_record_format(ctx, step, step_path, n)
        assert isinstance(g, int)
        return _run_gates(ctx, step, step_path, n, g + 1)
    if held == "judge":
        judged = ctx.record().last("step_passed", step_path)
        log.append("gate_waived", actor=actor, step_path=step_path, data={**base, "scope": "held", "attempt": st.attempt, "judged_seq": judged.seq})
        ready = refresh(ctx)
        return Outcome(step_path, st.attempt, "waived", [reason], ready, _completed(ctx))
    log.append("gate_waived", actor=actor, step_path=step_path, data={**base, "scope": "next"})
    return Outcome(step_path, st.attempt, "waiver_pending", [f"the next {g if isinstance(g, str) else f'evaluation of gate {g}'} of {step_path} is waived"])


def _waive_verdict(ctx: RunContext, step: Step, step_path: str, g: int, reason: str, occurrence: int | None, *, actor: str,
                   recorded_by: str | None) -> Outcome:
    """An owner's exception to one held program verdict (§9.3; Decisions 0036, 0232 Q6).

    Only the failed verdict the step holds, named by its sequence so a late answer cannot cover a newer failure; never
    in advance, never a missing report. It covers the defects known on that result (the program's and any a resolver
    confirmed) and nothing found later. Items still open get their own conclusions before the step goes on.
    """
    if occurrence is None:
        raise EngineError("waive.occurrence_required", f"name the held check: --occurrence <the verdict's seq> (see `baton status {ctx.run_id}`)")
    log = ctx.log
    st = log.state().step(step_path)
    esc = ctx.record().last("step_escalated", step_path, st.attempt) if st.state == "escalated" else None
    held = esc.data if esc is not None else {}
    if held.get("reason") != "verdict_failed" or held.get("gate") != g:
        why = "has no usable verdict to make an exception to" if held.get("reason") == "verdict_missing" else "holds no failed verdict at this gate"
        raise EngineError("waive.not_held", f"{step_path} {why}; an exception covers one held result, never one in advance")
    if held.get("verdict_seq") != occurrence:
        raise EngineError("waive.stale", f"{step_path} now holds verdict {held.get('verdict_seq')}, not {occurrence}: show the owner the current result")
    rec = next(e for e in log.events() if e.seq == occurrence)
    settled = {r["id"] for e in log.events() if e.type == "verdict_resolved" and e.data.get("verdict_seq") == occurrence
               for r in e.data.get("resolutions") or []}
    remaining = [u for u in rec.data.get("unresolved") or [] if u["id"] not in settled]
    n = st.attempt
    decision_id = f"d{log.state().last_seq + 1}"
    log.append("human_decision", actor=actor, step_path=step_path,
               data={"ref": step_path, "kind": "waiver", "gate": g, "decision": "waive", "note": reason, "decision_id": decision_id,
                     "verdict_seq": occurrence, **({"recorded_by": recorded_by} if recorded_by else {})})
    covers = list(held.get("defects") or [])
    evidence = {"verdict_seq": occurrence, **({"resolution_seq": held["resolution_seq"]} if held.get("resolution_seq") else {})}
    log.append("gate_waived", actor=actor, step_path=step_path,
               data={"gate": g, "reason": reason, "decision_id": decision_id, "scope": "held", "attempt": n, "covers": covers, **evidence})
    log.append("verification_started", step_path=step_path, attempt=n, data={"after_waiver": decision_id})
    if remaining:
        return _open_resolution(ctx, step, step_path, n, g, rec, items=remaining)
    log.append("gate_passed", step_path=step_path, attempt=n,
               data={"gate": g, "type": "program_verdict", "advisory": False, "verdict": "failed", "waived": True, "decision_id": decision_id,
                     "covers": covers, **evidence})
    return _run_gates(ctx, step, step_path, n, g + 1)


def _open_holds(ctx: RunContext, path: str) -> list[Any]:
    """The held corrections of ``path``'s current occurrence the owner has not decided, in order: one per subject (an
    answer on several programs can hold several). A hold is decided by the owner's decision on it, or replaced when the
    same subject and outcome is authorized or held again."""
    st = ctx.log.state().step(path)
    esc = ctx.record().last("step_escalated", path)
    if st.state != "escalated" or esc is None or esc.data.get("reason") != "correction_limit":
        return []
    start = esc.data.get("correction_held") or 0
    events = ctx.log.events()
    decided = {e.data.get("held") for e in events if e.type == "human_decision" and e.data.get("kind") == "correction_limit"}
    out = []
    for h in (e for e in events if e.type == "correction_held" and e.step_path == path and e.seq >= start):
        if h.seq in decided:
            continue
        if any(e.seq > h.seq and e.type in ("correction_held", "correction_authorized") and e.step_path == path
               and e.data.get("subject") == h.data.get("subject") and e.data.get("cause") == h.data.get("cause") for e in events):
            continue
        out.append(h)
    return out


def _held_correction(ctx: RunContext, path: str) -> Any:
    holds = _open_holds(ctx, path)
    return holds[0] if holds else None


def _correction_rule(ctx: RunContext, rule_id: str) -> Any:
    return next(r for r in ctx.recipe.recipe.corrections if r.id == rule_id)


def _correction_offer(ctx: RunContext, held: Any) -> tuple[Any, list[int], bool]:
    """``(rule, extension quantities, stop allowed)`` for the first exhausted rule of a hold: one limit at a time. A
    group's rounds offer what its own round limit offers: one more, up to its ``max_iterations`` at once, or stop."""
    first = held.data["rules"][0]
    if first.get("group"):
        import types

        gid = first["rule"].split(":", 1)[1]
        node = next(n for n in ctx.recipe.recipe.steps if n.id == gid)
        return types.SimpleNamespace(id=first["rule"], count="round"), list(range(1, (node.max_iterations or 1) + 1)), True
    rule = _correction_rule(ctx, first["rule"])
    quantities: list[int] = []
    stop = False
    for c in rule.at_limit:
        if c == "stop":
            stop = True
        elif c.extend is not None:
            quantities += [q for q in c.extend if q not in quantities]
    return rule, sorted(quantities), stop


def _correction_more(ctx: RunContext, held: Any) -> tuple[bool, int | None]:
    """``(waiver offered, fresh-guidance allowance)`` of the hold's first exhausted rule: a waiver only of the held
    check itself (§9.3), fresh guidance only for a review-round rule that declares it (Decision 0235, item 3)."""
    from . import corrections as cr

    first = held.data["rules"][0]
    if first.get("group"):
        return False, None
    rule = _correction_rule(ctx, first["rule"])
    src = groups.locate(ctx.recipe, held.data["source"])
    waive = fresh = None
    for c in rule.at_limit:
        if c == "stop":
            continue
        if c.waive is not None and src is not None and isinstance(src.node, Step) and c.waive.step == held.data["source"] \
                and cr.resolve_gate(src.node, c.waive.gate)[0] == held.data["gate"]:
            waive = True
        if c.fresh_guidance is not None and rule.count == "review_round":
            fresh = c.fresh_guidance
    return bool(waive), fresh


def _correction_limit_entry(ctx: RunContext, path: str, attempt: int, d: dict[str, Any]) -> dict[str, Any]:
    """The owner's decision at a held correction (§13.8): what stopped, the subject, what was counted against which
    limit, and each permitted choice with its exact effect (Decision 0228)."""
    held = _held_correction(ctx, path)
    assert held is not None
    hd = held.data
    rule, quantities, stop = _correction_offer(ctx, held)
    first = hd["rules"][0]
    decisions = []
    if 1 in quantities:
        decisions.append("retry")
    if any(q > 1 for q in quantities):
        decisions.append("extend")
    waive, fresh = _correction_more(ctx, held)
    if fresh:
        decisions.append("fresh_guidance")
    if waive:
        decisions.append("waive")
    if stop:
        decisions.append("stop")
    values = {"next": first["used"] + 1, "after": first["used"] + 2, "subject": hd["subject"], "to": hd["to"],
              "max": max(quantities) if quantities else 0, "used": first["used"], "left": max(first["ceiling"] - first["used"], 0),
              "fresh": fresh or 0, "total": first["used"] + (fresh or 0), "check": hd["source"]}
    reasons = [f"{hd['subject']}: {_limit_phrase(x)}" for x in hd["rules"]] + list(hd.get("reasons") or [])
    entry = {
        "ref": path, "step_path": path, "attempt": attempt, "kind": "correction_limit", "reason": "correction_limit",
        "held_seq": held.seq, "subject": hd["subject"], "to": hd["to"], "check": {"step": hd["source"], "gate": hd["gate"], "outcome": hd["outcome"]},
        "limits": [{**x, "remaining": max(x["ceiling"] - x["used"], 0)} for x in hd["rules"]] + [
            {**x, "remaining": max(x["ceiling"] - x["used"], 0)} for x in hd.get("permitted") or []],
        "rule": rule.id, "quantities": quantities, "reasons": reasons, **({"fresh_guidance": fresh} if fresh else {}),
        "options": labels.options("correction_rounds" if first.get("group") else "correction_limit", decisions, values=values),
    }
    if hd.get("findings"):
        entry["findings"] = hd["findings"]
    return entry


def _decide_correction_limit(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any],
                             rounds: int | None) -> Outcome:
    """The owner's answer at a held correction (§8.5; Decisions 0228, 0235).

    ``retry`` grants exactly one more on the held rule, ``extend --rounds n`` one of the rule's declared quantities,
    ``stop`` abandons the held check. A grant raises that rule's ceiling for that subject by its quantity alone and is
    recorded with the counts before and after; the return then proceeds only if every rule that applies permits it,
    else the next exhausted rule holds it.
    """
    from . import corrections as cr

    held = _held_correction(ctx, ref)
    if held is None:
        raise EngineError("decide.nothing_pending", f"{ref} has no open owner decision")
    rule, quantities, stop = _correction_offer(ctx, held)
    hd = held.data
    n = ctx.log.state().step(ref).attempt
    waive_ok, fresh = _correction_more(ctx, held)
    if decision == "waive":
        if not waive_ok:
            raise EngineError("decide.bad_decision", f"{rule.id} does not offer waiving {hd['source']} here")
        return _waive_held_correction(ctx, ref, n, held, note, actor, extra)
    if decision == "fresh_guidance":
        if not fresh:
            raise EngineError("decide.bad_decision", f"{rule.id} does not offer a fresh allowance for new guidance")
        if rounds is not None:
            raise EngineError("decide.bad_rounds", f"fresh guidance allows the {fresh} rounds the process declares; --rounds is for extend")
        if not note.strip():
            raise EngineError("decide.note_required", "fresh guidance needs the owner's new instructions in --note")
    if decision == "stop":
        if not stop:
            raise EngineError("decide.bad_decision", f"{rule.id} does not offer stopping")
        if rounds is not None:
            raise EngineError("decide.bad_rounds", "--rounds is only for retry or extend")
        ctx.log.append("human_decision", actor=actor, step_path=ref,
                       data={"ref": ref, "kind": "correction_limit", "decision": "stop", "held": held.seq, "note": note, **extra})
        ctx.log.append("step_abandoned", step_path=ref, data={"reason": "correction_limit", "held": held.seq})
        return Outcome(ref, n, "abandoned", [note] if note else [], [], _completed(ctx))
    if decision == "retry":
        if rounds not in (None, 1):
            raise EngineError("decide.bad_rounds", f"retry gives exactly one more; for {rounds}, decide extend --rounds {rounds}")
        grant = 1
    elif decision == "extend":
        grant = rounds if isinstance(rounds, int) and not isinstance(rounds, bool) else 0
    elif decision == "fresh_guidance":
        grant = 0  # set below: the remaining allowance is replaced by the declared one
    else:
        raise EngineError("decide.bad_decision", f"{ref} is held at a correction limit; decision must be one its pending decision offers (retry, extend, fresh_guidance, waive or stop), got {decision!r}")
    if decision != "fresh_guidance" and (grant not in quantities or (decision == "extend" and grant == 1)):
        allowed = [q for q in quantities if q > 1] if decision == "extend" else quantities
        raise EngineError("decide.bad_rounds", f"{rule.id} allows {', '.join(map(str, allowed)) or 'no'} more here, got {rounds!r}")
    first = hd["rules"][0]
    events = ctx.log.events()
    if first.get("group"):
        before = first["ceiling"]
        scope = {"rule": first["rule"], "group": first["group"]}
    else:
        before = cr.ceiling(events, rule, hd["subject"])
        scope = {"rule": rule.id, "subject": hd["subject"]}
    if decision == "fresh_guidance":  # "three from here": the ceiling becomes the rounds used plus the declared allowance
        grant = first["used"] + int(fresh or 0) - before
        scope["fresh_guidance"] = fresh
    dec = ctx.log.append("human_decision", actor=actor, step_path=ref, data={
        "ref": ref, "kind": "correction_limit", "decision": decision, "held": held.seq, "note": note, **extra,
        "grants": [{**scope, "grant": grant, "used": first["used"], "unit": first["unit"],
                    "ceiling_before": before, "ceiling_after": before + grant}]})
    ids = [x["rule"] for x in hd["rules"]] + [x["rule"] for x in hd.get("permitted") or []]
    counts, exhausted = _correction_limits(ctx, [_correction_rule(ctx, rid) for rid in ids if not rid.startswith("group:")],
                                           hd["subject"], hd.get("submission"), hd["cause"], hd["to"])
    common = {k: hd[k] for k in ("cause", "source", "attempt", "gate", "outcome", "reasons", "subject", "submission", "to", "entry", "instance", "cases")
              if k in hd}
    if hd.get("findings"):
        common["findings"] = hd["findings"]
    if exhausted:  # another limit still holds the return: it is asked separately (Decision 0228)
        ctx.log.append("correction_held", step_path=ref, data={**common, "rules": exhausted, "decision": dec.seq,
                                                              "permitted": [{"rule": k, **v} for k, v in counts.items() if k not in {x["rule"] for x in exhausted}]})
        return Outcome(ref, n, "correction_limit", [f"{hd['subject']}: {_limit_phrase(x)}" for x in exhausted], [], _completed(ctx))
    ctx.log.append("correction_authorized", step_path=ref, data={**common, "rules": list(counts), "counts": counts, "decision": dec.seq,
                                                                "note": note})
    ready = refresh(ctx)
    return Outcome(ref, n, "correction", [note] if note else [], ready, _completed(ctx))


def _waive_held_correction(ctx: RunContext, ref: str, n: int, held: Any, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    """The owner's waiver of the check a correction limit holds (§9.3; Decision 0228): it covers that one held outcome,
    so the check goes on with its later gates and the work is not sent back. It adds no rounds and changes no limit."""
    if not note.strip():
        raise EngineError("waive.reason_required", "a waiver needs the owner's reason")
    log = ctx.log
    hd = held.data
    g = int(hd["gate"])
    step = _step(ctx, ref)
    decision_id = f"d{log.state().last_seq + 1}"
    log.append("human_decision", actor=actor, step_path=ref,
               data={"ref": ref, "kind": "correction_limit", "decision": "waive", "held": held.seq, "note": note, **extra})
    log.append("human_decision", actor=actor, step_path=ref,
               data={"ref": ref, "kind": "waiver", "gate": g, "decision": "waive", "note": note, "decision_id": decision_id, **extra})
    log.append("gate_waived", actor=actor, step_path=ref, data={"gate": g, "reason": note, "decision_id": decision_id, "scope": "held",
                                                                "attempt": n, "correction_held": held.seq})
    log.append("verification_started", step_path=ref, attempt=n, data={"after_waiver": decision_id})
    if isinstance(step.gates[g], ProgramVerdictGate):
        log.append("gate_passed", step_path=ref, attempt=n, data={"gate": g, "type": "program_verdict", "advisory": False, "verdict": "failed",
                                                                  "waived": True, "decision_id": decision_id})
    return _run_gates(ctx, step, ref, n, g + 1)


def _decide_iteration_limit(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any],
                            rounds: int | None = None) -> Outcome:
    """The owner's answer to an instance at its round limit (§8.5; Decision 0228).

    ``retry``: exactly one more round. ``extend`` with ``rounds``: that many more, from 2 to the group's
    ``max_iterations``. Either raises the instance's ceiling by the grant alone, records the quantity, the rounds used
    and the ceilings before and after with the owner's words, and starts the next iteration at ``repeat_from`` (the
    note reaches it with the open findings). ``abandon``: the instance is abandoned and the group cannot pass.
    """
    if decision not in ITERATION_LIMIT_DECISIONS:
        raise EngineError("decide.bad_decision", f"{ref} reached its round limit; decision must be one of {ITERATION_LIMIT_DECISIONS}, got {decision!r}")
    hit = groups.locate_instance(ctx.recipe, ref)
    assert hit is not None
    loc, inst = hit
    assert isinstance(loc.node, Group)
    view = view_of(ctx)
    lim = view.pending_limit(loc.node, loc.path, inst)
    if lim is None:
        raise EngineError("decide.nothing_pending", f"{ref} has no open owner decision")
    at = _rounds_at_limit(view, loc.node, ref, lim)
    grant: int | None = None
    if decision == "retry":
        if rounds not in (None, 1):
            raise EngineError("decide.bad_rounds", f"retry gives exactly one more round; for {rounds}, decide extend --rounds {rounds}")
        grant = 1
    elif decision == "extend":
        if not isinstance(rounds, int) or isinstance(rounds, bool) or not 2 <= rounds <= at["extend_max"]:
            raise EngineError("decide.bad_rounds", f"extend needs --rounds from 2 to {at['extend_max']}, got {rounds!r}"
                              if at["extend_max"] >= 2 else f"{ref} allows one more round at a time: decide retry")
        grant = rounds
    elif rounds is not None:
        raise EngineError("decide.bad_rounds", "--rounds is only for retry or extend")
    cur = int(lim.data["iteration"])
    data: dict[str, Any] = {"ref": ref, "kind": "iteration_limit", "iteration": cur, "decision": decision, "note": note, **extra}
    if grant is not None:
        data.update({"grant": grant, "used": cur, "ceiling_before": at["ceiling"], "ceiling_after": at["ceiling"] + grant})
    dec = ctx.log.append("human_decision", actor=actor, step_path=ref, data=data)
    if grant is not None:
        ctx.log.append("iteration_started", step_path=ref, data=_granted_iteration(loc.node, lim, dec))
    ready = refresh(ctx)
    return Outcome(ref, cur, "abandoned" if decision == "abandon" else "next_iteration", [note] if note else [], ready, _completed(ctx))


def _decide_locked_gate(ctx: RunContext, step: Step, ref: str, n: int, decision: str, note: str, opened: Any) -> Outcome:
    """The owner's answer at the implicit locked gate: approve keeps the change and records each set again."""
    from . import file_locks

    log = ctx.log
    base: dict[str, Any] = {"gate": "locked", "type": "locked", "implicit": True}
    if decision == "approve":
        dec = ctx.record().last("human_decision", ref, n)
        current = {lk.ref: lk for lk in file_locks.live(log.events()).values()}
        for c in opened.data.get("locks") or []:
            lk = current.get(c["ref"])
            if lk is not None:
                file_locks.record(log, ctx.store.root, key=lk.key, step_path=lk.step_path, gate=lk.gate, globs=lk.globs, mode=lk.mode,
                                  decision_id=f"d{dec.seq}" if dec else None, cause="change_approved", base=lk,
                                  accept=file_locks.changed_paths(c["changed"]))
        log.append("gate_passed", step_path=ref, attempt=n, data={**base, "approved": True})
        return _run_gates(ctx, step, ref, n, 0)
    reasons = [f"the owner did not accept the change to approved files: {note}" if note else "the owner did not accept the change to approved files"]
    log.append("gate_failed", step_path=ref, attempt=n, data={**base, "reasons": reasons})
    return _gate_failed(ctx, ref, n, "locked", reasons)


def _writes(recipe: Any) -> bool:
    """Whether a recipe has a ``workspace: write`` step anywhere."""
    def any_write(nodes: list[Any]) -> bool:
        return any((isinstance(n, Step) and n.workspace == "write") or (not isinstance(n, Step) and any_write(getattr(n, "steps", [])))
                   for n in nodes)

    return any_write(recipe.steps)


def _bundle_pending(ctx: RunContext) -> list[dict[str, Any]]:
    """B4: a ``bundle_edited`` decision for each bundle changed with no write grant covering it, shown on every active run
    that writes the workspace (whose next write step waits for it)."""
    from . import bundles, labels

    if ctx.log.state().state != "active" or not _writes(ctx.recipe.recipe):
        return []
    out = []
    for b in sorted(bundles.register(ctx.store).values(), key=lambda x: x.id):
        if not b.versions:
            continue
        edited = bundles.drift(ctx.store.root, b)
        if not edited or bundles.holder(ctx.store, b) is not None or bundles.restore_pending(ctx.store, b) is not None:
            continue
        shown = ", ".join(list(edited)[:20]) + (f" and {len(edited) - 20} more" if len(edited) > 20 else "")
        out.append({
            "ref": f"bundle:{b.id}", "step_path": None, "kind": "bundle_edited", "reason": "bundle_edited", "bundle": b.id,
            "changed": list(edited), "reasons": [f"bundle {b.id} ({b.path}/) was changed with no write grant covering it: {shown}"],
            "prompt": f"The files kept together in {b.path}/ were changed outside the work since version {len(b.versions)} was approved "
                      f"({shown}). Keep the changes as its next version, or set them aside? (Work that writes waits until then.)",
            "options": labels.options("bundle_edited", ("accept", "set_aside")),
        })
    return out


def _decide_bundle_edited(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    """``bundle:<id> accept | set_aside`` (B4): edits found in a bundle with no write grant covering them. ``accept``
    commits them and records them as the bundle's next version (``bundle_accepted {source: owner}``); ``set_aside``
    preserves them under a recovery ref and puts the bundle back as accepted. Recorded in this run, with the owner's words."""
    from . import bundles, gitops
    from .locks import project_lock

    log = ctx.log
    b = bundles.register(ctx.store).get(ref.removeprefix("bundle:"))
    if b is None:
        raise EngineError("decide.nothing_pending", f"{ref} is not a bundle of this project")
    if decision not in ("accept", "set_aside"):
        raise EngineError("decide.bad_decision", f"decision must be accept or set_aside, got {decision!r}")
    root = ctx.store.root
    edited = bundles.drift(root, b)
    if not edited:
        raise EngineError("decide.nothing_pending", f"{ref}: the bundle holds its accepted version")
    if bundles.holder(ctx.store, b) is not None:
        raise EngineError("decide.nothing_pending", f"{ref}: a run holds its write grant; the edits are that run's work in progress")
    decision_id = f"d{log.state().last_seq + 1}"
    log.append("human_decision", actor=actor, data={"ref": ref, "kind": "bundle_edited", "decision": decision, "note": note,
                                                    "decision_id": decision_id, "bundle": b.id, "changed": list(edited), **extra})
    if decision == "set_aside":
        n = sum(1 for k in bundles.recovery_refs(root) if k.startswith(f"{bundles.RECOVERY_PREFIX}/outside/{b.id}/")) + 1
        rref = f"{bundles.RECOVERY_PREFIX}/outside/{b.id}/{n}"
        commit = bundles.save_recovery(root, rref, b, f"baton: edits to bundle {b.id} set aside by the owner ({decision_id})")
        restored = bundles.restore(root, b)
        log.append("bundle_recovered", data={"bundle": b.id, "ref": rref, "commit": commit, "files": list(edited),
                                             "base_tree": b.accepted["tree"], "cause": "set_aside", "decision_id": decision_id,
                                             "restored": restored})
        return Outcome(ref, None, "recorded", [f"set aside under {rref}: {', '.join(edited)}"], refresh(ctx), _completed(ctx))
    with project_lock(ctx.store.baton):
        top = gitops.toplevel(root)
        rel = (root / b.path).resolve().relative_to(top).as_posix()
        gitops.commit(top, [rel], f"baton: owner's edits to bundle {b.id}", [f"decision {decision_id} in {ctx.run_id}: {note}"])
    head = bundles.head(root)
    tree = bundles.tree_at(root, head, b.path)
    version = len(b.versions) + 1
    from .handoff import format_of

    out_role = next((o for o in ctx.recipe.recipe.project_outputs if o.role == b.role), None)
    log.append("bundle_accepted", data={"bundle": b.id, "role": b.role, "path": b.path, "version": version, "tree": tree, "commit": head,
                                        "base_tree": b.accepted["tree"], "source": "owner", "decision_id": decision_id,
                                        **format_of(out_role)})
    bundles.write_ref(root, bundles.ref_name(b.id, version), head)
    return Outcome(ref, None, "recorded", [f"accepted as version {version}: {', '.join(edited)}"], refresh(ctx), _completed(ctx))


def _decide_locked_change(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    """``lock:<step>#<gate> accept``: a change to approved files made outside any step is kept; the set is recorded again."""
    from . import file_locks

    log = ctx.log
    lk = file_locks.find(log.events(), ref)
    if lk is None:
        raise EngineError("decide.nothing_pending", f"{ref} is not a live approved set of this run")
    if decision != "accept":
        raise EngineError("decide.bad_decision", f"decision must be accept (or restore the files), got {decision!r}")
    diff = file_locks.differences(ctx.store.root, lk)
    if not diff:
        raise EngineError("decide.nothing_pending", f"{ref}: the approved files are unchanged")
    if lk.key in file_locks.in_flight_keys(ctx):
        raise EngineError("decide.nothing_pending", f"{ref}: an attempt in flight changed these files; its own check decides")
    decision_id = f"d{log.state().last_seq + 1}"
    log.append("human_decision", actor=actor, step_path=lk.step_path, data={
        "ref": ref, "kind": "locked_change", "decision": "accept", "note": note, "decision_id": decision_id, "changed": diff, **extra})
    file_locks.record(log, ctx.store.root, key=lk.key, step_path=lk.step_path, gate=lk.gate, globs=lk.globs, mode=lk.mode,
                      decision_id=decision_id, cause="change_accepted", base=lk, accept=file_locks.changed_paths(diff))
    ready = refresh(ctx)
    return Outcome(lk.step_path, None, "recorded", [f"accept: {', '.join(diff)}"], ready, _completed(ctx))


def revise(ctx: RunContext, step_path: str, reason: str, *, actor: str = "director") -> Outcome:
    """Correct an earlier step of this run (§8.9); the owner's approval is the director skill's rule.

    The step's accepted result becomes ``superseded`` and the step is ready for
    a new attempt whose packet holds the previous result and the reason. Every
    accepted dependent in this run becomes ``stale`` (re-run once its
    dependencies pass again), except the instances of a group whose ``foreach``
    source is the revised step: re-expansion judges those item by item. Other
    runs are never touched. Refused while a dependent attempt is in flight.
    """
    if not reason.strip():
        raise EngineError("revise.reason_required", "revising a step needs a reason")
    loc = groups.locate(ctx.recipe, step_path)
    if loc is None or not isinstance(loc.node, Step):
        raise EngineError("engine.unknown_step", f"{step_path} is not a step of {ctx.recipe.recipe.ref}")
    if _is_triage(ctx, step_path):
        raise EngineError("revise.triage", f"{step_path} is the triage step; change the level with `retriage` instead")
    if loc.frames:
        raise EngineError("revise.inside_group", f"{step_path} is inside a group; revising steps inside groups is not supported yet (revise the group's source or an earlier step)")
    log = ctx.log
    rs = log.state()
    st = rs.step(step_path)
    if st.state not in ("passed", "imported"):
        raise EngineError("revise.not_accepted", f"{step_path} is {st.state}; only an accepted (passed or imported) step can be revised")
    dependents = _top_dependents(ctx, step_path)
    dep_ids = {n.id for n in dependents}
    busy = sorted(p for p, s in rs.steps.items() if s.state in groups.IN_FLIGHT and p.split("/", 1)[0] in dep_ids)
    if busy:
        raise EngineError("revise.in_flight", f"cannot revise {step_path} while dependent work is in flight: {', '.join(busy)}")
    held = _exhausted_correction(ctx, step_path)
    if held is not None:
        raise EngineError("revise.correction_limit", held)
    _reopen(ctx, step_path, reason, actor, dependents, {})
    for line, ev in _reviewed_lines(ctx, {step_path, *dep_ids}).items():  # the owner changed the work (§9.2; Decision 0244)
        log.append("review_restarted", actor=actor, step_path=ev.step_path,
                   data={"line": line, "cause": "work_changed", "rounds": reviews.round_of(log.events(), line) - 1, "revised": step_path})
    return Outcome(step_path, st.attempt, "revised", [reason], [step_path], False)


def _reviewed_lines(ctx: RunContext, tops: set[str]) -> dict[str, Any]:
    """The review lines under the top-level nodes ``tops`` that have begun their rounds, each with its last evaluation."""
    events = ctx.log.events()
    latest = {e.data["line"]: e for e in events if e.type == "findings_recorded" and e.step_path and e.step_path.split("/", 1)[0] in tops}
    return {line: e for line, e in latest.items() if reviews.round_of(events, line) > 1}


#: Why a review starts over (§9.2; Decision 0244).
RESTART_CAUSES = ("work_changed", "process_fault")


def restart_review(ctx: RunContext, step_path: str, cause: str, note: str, *, actor: str = "director") -> Outcome:
    """Start the review of a step over, at the owner's word: its next evaluation is a full first round (§9.2; Decision
    0244). ``step_path`` is the reviewed step, or the step whose own output is the findings; in a loop, in any round.

    ``process_fault`` says Baton or the recipe caused the trouble, so what the review missed so far is not counted.
    No limit changes: a round it takes beyond a limit is the owner's to allow as usual.
    """
    if cause not in RESTART_CAUSES:
        raise EngineError("review.bad_cause", f"cause must be one of {RESTART_CAUSES}, got {cause!r}")
    if not note.strip():
        raise EngineError("review.note_required", "starting a review over needs the owner's words")
    split = reviews.split_review(step_path)
    path = split[0] if split is not None else step_path
    loc = groups.locate(ctx.recipe, path)
    if loc is None or not isinstance(loc.node, Step):
        raise EngineError("engine.unknown_step", f"{step_path} is not a step of {ctx.recipe.recipe.ref}")
    log = ctx.log
    events = log.events()
    own = {reviews.line_of(loc, i) for i, g in enumerate(loc.node.gates) if isinstance(g, (FindingsGate, ReviewGate))}
    begun = {line: ev for line in sorted(own) if (ev := reviews.latest_evaluation(events, line)) is not None and reviews.round_of(events, line) > 1}
    if not begun:
        raise EngineError("review.not_begun", f"no review of {path} has finished a round since it last started; there is nothing to start over")
    rs = log.state()
    busy = sorted(p for p, s in rs.steps.items() if s.state in groups.IN_FLIGHT - {"verifying", "awaiting_human"}
                  and (at := groups.locate(ctx.recipe, (reviews.split_review(p) or (p,))[0])) is not None and _node_key(at) == _node_key(loc)
                  and (reviews.split_review(p) is not None or reviews.is_reviewer(loc.node)))
    if busy:
        raise EngineError("review.in_flight", f"the review {', '.join(busy)} is running and was told its round; start over when it is done")
    decision_id = f"d{rs.last_seq + 1}"
    log.append("human_decision", actor=actor, step_path=path,
               data={"ref": path, "kind": "review_restart", "decision": cause, "note": note, "decision_id": decision_id})
    for line, ev in begun.items():
        log.append("review_restarted", actor=actor, step_path=ev.step_path,
                   data={"line": line, "cause": cause, "rounds": reviews.round_of(events, line) - 1, "decision_id": decision_id})
    return Outcome(path, rs.step(path).attempt, "recorded", [f"the next review of {path} starts over as a first review ({decision_id})"])


def _top_dependents(ctx: RunContext, step_id: str) -> list[Any]:
    top = ctx.recipe.recipe.steps
    dependents: list[Any] = []
    frontier = {step_id}
    while frontier:
        nxt = {n.id for n in top if n not in dependents and frontier & set(n.depends_on)}
        dependents += [n for n in top if n.id in nxt]
        frontier = nxt
    return dependents


def _reopen(ctx: RunContext, step_path: str, reason: str, actor: str, dependents: list[Any], extra: dict[str, Any]) -> None:
    """A revision's effects (§8.9): the step's accepted result superseded, the step ready for a new attempt, and every
    accepted dependent stale. ``extra`` links them to what caused them (a correction's ``correction`` seq)."""
    log = ctx.log
    log.append("step_revised", actor=actor, step_path=step_path, attempt=None, data={"reason": reason, **extra})
    log.append("step_ready", step_path=step_path, data={"revision": True, **extra})
    _stale_dependents(ctx, step_path, dependents, extra)
    for p in _skipped_by_only_if(ctx, step_path):  # decided again once the source passes (Decision 0201, item 4)
        log.append("step_unskipped", step_path=p, data={"cause": "only_if_source_revised", "revised": step_path})


def _stale_dependents(ctx: RunContext, changed: str, dependents: list[Any], extra: dict[str, Any]) -> None:
    """Mark every accepted step that depends on ``changed`` stale (§8.9). A ``foreach`` group fed by the changed work
    is left to re-expansion, item by item (§8.5). For a declared correction that also holds when the group's source is
    itself among the dependents that will run again: a kept item is reused, and only its steps that read changed work
    directly are stale (Decision 0227)."""
    log = ctx.log
    view = view_of(ctx)
    tops = {n.id for n in dependents} | {changed}
    stale: list[str] = []
    for node in dependents:
        if isinstance(node, Step):
            stale.append(node.id)
            continue
        src = refs.parse(node.foreach) if node.foreach else None
        if src is not None and src.kind == "step_output" and src.step == changed:
            continue  # re-expansion decides, item by item (§8.5)
        reuse = bool(extra.get("correction")) and src is not None and src.kind == "step_output" and src.step in tops
        for item in view.live_items(node.id):
            f = view.frame(node, node.id, item["id"])
            for p in view.effective_paths(f) if f else []:
                if reuse:
                    loc = groups.locate(ctx.recipe, p)
                    reads = {i.from_.split(".")[1] for i in loc.node.inputs if i.from_.startswith("steps.")} \
                        if loc is not None and isinstance(loc.node, Step) else set()
                    if not reads & tops:
                        continue
                stale.append(p)
    for p in stale:
        if view.rs.step(p).state in ("passed", "imported"):
            log.append("step_stale", step_path=p, data={"cause": "correction" if extra.get("correction") else "revised", "revised": changed, **extra})


def _skipped_by_only_if(ctx: RunContext, source: str) -> list[str]:
    """Paths of nodes now skipped because their ``only_if`` read ``source``."""
    rs = ctx.log.state()
    out = []
    for ev in ctx.log.events():
        if ev.type == "step_skipped" and (ev.data or {}).get("cause") == "only_if" and ev.step_path not in out:
            ref = refs.parse(ev.data.get("only_if") or "")
            if ref.step == source and rs.step(ev.step_path or "").state == "skipped":
                out.append(ev.step_path)
    return out



def check_answers(questions: list[dict[str, Any]], answers: Any, partial: bool) -> list[dict[str, Any]]:
    """The owner's confirmed answers to a ``blocked`` step's questions (§13.8), checked; raises ``EngineError``.

    Each answer is ``{id, answer, owner_words}``: ``answer`` the confirmed restatement (a string, or a list
    of strings for a multi-select question), ``owner_words`` what the owner said for it, including the
    confirmation. Every id must name one of the step's last questions, once; every ``needed`` question
    must be answered unless ``partial``.
    """
    if not isinstance(answers, list):
        raise EngineError("answers.invalid", "answers must be a JSON list of {id, answer, owner_words}")
    known = {q["id"]: q for q in questions}
    problems: list[str] = []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    too_short: list[str] = []
    for n, a in enumerate(answers, start=1):
        if not isinstance(a, dict):
            problems.append(f"answer {n} is not an object {{id, answer, owner_words}}")
            continue
        extra_keys = sorted(set(a) - {"id", "answer", "owner_words", "confirmed", "short"})
        if extra_keys:
            problems.append(f"answer {n}: unknown keys {', '.join(extra_keys)}")
        qid = a.get("id")
        if not isinstance(qid, str) or qid not in known:
            problems.append(f"answer {n}: {qid!r} is not one of the step's questions ({', '.join(known) or 'none'})")
            continue
        if qid in seen:
            problems.append(f"answer {n}: question {qid} is answered more than once")
            continue
        seen.add(qid)
        ans = a.get("answer")
        ok = (isinstance(ans, str) and ans.strip()) or (
            isinstance(ans, list) and ans and all(isinstance(x, str) and x.strip() for x in ans))
        if not ok:
            problems.append(f"answer {n} ({qid}): answer must be a non-empty string (or list of strings)")
        words = a.get("owner_words")
        if not isinstance(words, str) or not words.strip():
            problems.append(f"answer {n} ({qid}): owner_words is required: quote what the owner said")
        elif ok and _bare(known[qid], a):
            too_short.append(qid)
        out.append({"id": qid, "answer": ans, "owner_words": words, **_reply(a, problems, f"answer {n} ({qid})")})
    missing = [q["id"] for q in questions if q.get("priority", "needed") == "needed" and q["id"] not in seen]
    if missing and not partial:
        problems.append(f"needed questions not answered: {', '.join(missing)} (pass --partial to record a deliberately partial set)")
    if problems:
        raise EngineError("answers.invalid", "; ".join(problems))
    refuse_bare(too_short)
    return out


def _bare(question: dict[str, Any], a: dict[str, Any]) -> bool:
    from .questions import bare

    return bare(question, a.get("answer"), a.get("owner_words"), a.get("short"))


def _reply(a: dict[str, Any], problems: list[str], where: str) -> dict[str, Any]:
    """An answer's optional ``confirmed`` (the owner's reply to the read-back) and ``short``, checked."""
    if a.get("confirmed") is not None and not isinstance(a["confirmed"], str):
        problems.append(f"{where}: confirmed is the owner's reply to your read-back, as text")
    if a.get("short") not in (None, True, False):
        problems.append(f"{where}: short is true or false")
    return {**({"confirmed": a["confirmed"]} if a.get("confirmed") else {}), **({"short": True} if a.get("short") else {})}


def refuse_bare(ids: list[str]) -> None:
    """Refuse answers in the owner's own terms that came with only a yes (§13.8; Decision 0254, criterion 14)."""
    if ids:
        raise EngineError("answers.words_too_short",
                          f"{', '.join(ids)}: this answer is not one the question offered, and the owner's words given for it are only a few. Quote what "
                          "they said that led to it (`owner_words`, or `words` per field), and put their reply to your read-back in `confirmed`. "
                          "If they really did answer in so few words, pass --short")


def _shown(ctx: RunContext, ref: str, n: int, decision: str) -> dict[str, Any]:
    """``shown``: what was worked out that an approval's request showed, so the approval decides it (Decision 0254, item 12)."""
    from . import briefing

    seen = briefing.shown(ctx, ref, n) if decision == "approve" else []
    return {"shown": seen} if seen else {}


def _blocked_escalation(ctx: RunContext, ref: str) -> Any:
    """The ``step_escalated`` a blocked step waits on, or ``None``."""
    st = ctx.log.state().step(ref) if ref in ctx.log.state().steps else None
    if st is None or st.state != "escalated":
        return None
    esc = ctx.record().last("step_escalated", ref)
    return esc if esc is not None and esc.data.get("reason") == "blocked" else None


def _open_in_scope(ctx: RunContext, ref: str) -> list[dict[str, Any]]:
    """The open questions (Decision 0184) of the steps at or under ``ref``: a step, or a group instance at its limit."""
    from .questions import open_questions

    return [o for o in open_questions(ctx.recipe, ctx.log.events()) if o["step_path"] == ref or o["step_path"].startswith(ref + "/")]


def _check_open_answers(entries: list[dict[str, Any]], answers: Any, ref: str) -> list[tuple[dict[str, Any], list[dict[str, Any]]]]:
    """Answers to open questions, each matched to the one asking step that asks its id; raises ``EngineError``.

    Checked as a blocked step's answers are (an object per answer, ``owner_words`` required), except that a partial
    set is always allowed: nothing waits for open questions. An id two asking steps both ask is refused."""
    if not isinstance(answers, list):
        raise EngineError("answers.invalid", "answers must be a JSON list of {id, answer, owner_words}")
    if not entries:
        raise EngineError("decide.nothing_pending", f"{ref} is not waiting on answers and has no open questions")
    by_id: dict[str, list[dict[str, Any]]] = {}
    for o in entries:
        for q in o["questions"]:
            by_id.setdefault(q["id"], []).append(o)
    problems: list[str] = []
    groups_: dict[int, list[dict[str, Any]]] = {}
    for n, a in enumerate(answers, start=1):
        qid = a.get("id") if isinstance(a, dict) else None
        hits = by_id.get(qid, []) if isinstance(qid, str) else []
        if len(hits) > 1:
            problems.append(f"answer {n}: {qid} is asked by {', '.join(o['step_path'] for o in hits)}: answer it one step at a time "
                            f"(decide <run> <step> answer)")
        elif not hits:
            known = ", ".join(sorted(by_id)) or "none"
            problems.append(f"answer {n}: {qid!r} is not one of the open questions here ({known})")
        else:
            groups_.setdefault(id(hits[0]), []).append(a)
    if problems:
        raise EngineError("answers.invalid", "; ".join(problems))
    out = []
    for o in entries:
        mine = groups_.get(id(o))
        if mine:
            out.append((o, check_answers(o["questions"], mine, partial=True)))
    return out


def _record_open_answers(ctx: RunContext, checked: list[tuple[dict[str, Any], list[dict[str, Any]]]], note: str, actor: str,
                         extra: dict[str, Any], decision: str) -> list[str]:
    """One ``human_decision {kind: answers}`` per asking step, against its asking attempt; returns the decision ids."""
    ids = []
    for o, answers in checked:
        decision_id = f"d{ctx.log.state().last_seq + 1}"
        ctx.log.append("human_decision", actor=actor, step_path=o["step_path"], attempt=o["attempt"],
                       data={"ref": o["step_path"], "kind": "answers", "decision": decision, "answers": answers, "note": note,
                             "decision_id": decision_id, "open": True, **extra})
        ids.append(decision_id)
    return ids


def _decide_open_answers(ctx: RunContext, ref: str, note: str, actor: str, extra: dict[str, Any], answers: Any,
                         partial: bool) -> Outcome:
    """``decide <run> <ref> answer --answers <file>``: the owner's answers (Decisions 0184, 0194).

    Answers whose id an open question at ``ref`` asks (``ref`` the asking step, or an instance: its steps) settle that
    question, as before. Every other answer is a free answer to a question nobody asked: it carries ``ask`` (the
    question in words the owner confirmed) and goes to the step ``ref`` names, or, for a loop instance, to the step
    its current round runs next; that step must not have started its attempt. Any time the run is active; changes no
    step's state. Everything is checked before anything is recorded."""
    if answers is None:
        raise EngineError("decide.bad_decision", "answer goes with --answers <file>")
    if not note.strip():
        raise EngineError("decide.note_required", "--note is required: the owner's words")
    if not isinstance(answers, list):
        raise EngineError("answers.invalid", "answers must be a JSON list of {id, answer, owner_words}, plus ask for a question nobody asked")
    instance = groups.locate_instance(ctx.recipe, ref) is not None
    entries = [o for o in _open_in_scope(ctx, ref) if instance or o["step_path"] == ref]
    asked = {q["id"] for o in entries for q in o["questions"]}
    to_open = [a for a in answers if isinstance(a, dict) and a.get("id") in asked]
    free = [a for a in answers if not (isinstance(a, dict) and a.get("id") in asked)]
    checked = _check_open_answers(entries, to_open, ref) if to_open else []
    free_checked = _check_free_answers(free, asked) if free else []
    target = _free_answer_target(ctx, ref) if free else None
    ids = _record_open_answers(ctx, checked, note, actor, extra, "answer") if checked else []
    reasons = []
    if checked:
        reasons.append(f"{sum(len(a) for _o, a in checked)} answer(s) recorded ({', '.join(ids)})")
    if target is not None:
        decision_id = f"d{ctx.log.state().last_seq + 1}"
        ctx.log.append("human_decision", actor=actor, step_path=target, attempt=None,
                       data={"ref": target, "kind": "answers", "decision": "recorded", "answers": free_checked, "note": note,
                             "decision_id": decision_id, **extra})
        ids.append(decision_id)
        reasons.append(f"{len(free_checked)} answer(s) recorded for {target}, for its next attempt and its review ({decision_id})")
    return Outcome(target or ref, entries[0]["attempt"] if checked else 0, "recorded", reasons)


#: Step states that can still take free answers: the attempt has not started (Decision 0194, Q1).
FREE_ANSWER_STATES = ("blocked_on_deps", "ready")


def _free_answer_target(ctx: RunContext, ref: str) -> str:
    """The step free answers go to: ``ref`` itself, or for a loop instance the first step of its current round that has
    not passed; raises ``decide.answers_not_now`` when that step has started or passed, or is not in the current round."""
    view = view_of(ctx)
    hit = groups.locate_instance(ctx.recipe, ref)
    if hit is not None:
        loc, inst = hit
        assert isinstance(loc.node, Group)
        frame = view.frame(loc.node, loc.path, inst)
        if frame is None:
            raise EngineError("decide.answers_not_now", f"{ref} has not started; answer its first step once it is ready")
        ids = groups.iterated_ids(loc.node) if frame.iteration > 1 else [c.id for c in loc.node.steps]
        path = next((groups.child_path(frame, i) for i in ids
                     if ctx.log.state().step(groups.child_path(frame, i)).state not in SATISFIES_DEPS), None)
        if path is None:
            raise EngineError("decide.answers_not_now", f"every step of {ref}'s current round has passed; revise the work to change it")
        ref = path
    loc = groups.locate(ctx.recipe, ref)
    if loc is None or not isinstance(loc.node, Step):
        raise EngineError("engine.unknown_step", f"{ref} is not a step of {ctx.recipe.recipe.ref}")
    if loc.frames:
        why = view.live_reason(ref, dispatch=False)
        if why:
            raise EngineError("decide.answers_not_now", f"{ref}: {why}")
    st = ctx.log.state().step(ref).state
    if st in ("passed", "imported"):
        raise EngineError("decide.answers_not_now", f"{ref} has passed: answers can no longer reach it; revise it to change it (revise <run> {ref})")
    if st not in FREE_ANSWER_STATES:
        raise EngineError("decide.answers_not_now", f"{ref} is {st}: answers can only be given to a step whose attempt has not started")
    return ref


def _check_free_answers(free: list[Any], asked: set[str]) -> list[dict[str, Any]]:
    """Answers to questions nobody asked, each ``{id, ask, answer, owner_words}``; raises ``EngineError`` (Decision 0194, Q2)."""
    problems: list[str] = []
    no_ask: list[str] = []
    too_short: list[str] = []
    out: list[dict[str, Any]] = []
    seen: set[str] = set()
    for n, a in enumerate(free, start=1):
        if not isinstance(a, dict):
            problems.append(f"answer {n} is not an object {{id, ask, answer, owner_words}}")
            continue
        extra_keys = sorted(set(a) - {"id", "ask", "answer", "owner_words", "confirmed", "short"})
        if extra_keys:
            problems.append(f"answer {n}: unknown keys {', '.join(extra_keys)}")
        qid = a.get("id")
        if not isinstance(qid, str) or not qid.strip():
            problems.append(f"answer {n}: id must be a non-empty string")
            continue
        if qid in seen:
            problems.append(f"answer {n}: {qid} is answered more than once")
            continue
        seen.add(qid)
        if not isinstance(a.get("ask"), str) or not a["ask"].strip():
            no_ask.append(qid)
        ans = a.get("answer")
        if not ((isinstance(ans, str) and ans.strip()) or (isinstance(ans, list) and ans and all(isinstance(x, str) and x.strip() for x in ans))):
            problems.append(f"answer {n} ({qid}): answer must be a non-empty string (or list of strings)")
        words = a.get("owner_words")
        if not isinstance(words, str) or not words.strip():
            problems.append(f"answer {n} ({qid}): owner_words is required: quote what the owner said")
        elif _bare({}, a):
            too_short.append(qid)
        out.append({"id": qid, "ask": a.get("ask"), "answer": ans, "owner_words": words, **_reply(a, problems, f"answer {n} ({qid})")})
    if no_ask:
        known = ", ".join(sorted(asked)) or "none"
        raise EngineError("decide.answer_needs_ask",
                          f"{', '.join(no_ask)}: not an open question here (open questions: {known}); an answer to a question nobody asked "
                          "carries `ask`, the question as the owner confirmed it")
    if problems:
        raise EngineError("answers.invalid", "; ".join(problems))
    refuse_bare(too_short)
    return out


def _decide_with_open_answers(ctx: RunContext, ref: str, decision: str, note: str, actor: str, recorded_by: str | None,
                              path: str | None, answers: Any, partial: bool, harder: bool = False) -> Outcome:
    """A retry (an iteration limit, an escalation that is not blocked) or a gate's reject, with the owner's answers to
    the open questions of the steps at or under ``ref`` (Decision 0184): the decision, then one answers record per
    asking step. The answers are checked before anything is recorded."""
    if partial:
        raise EngineError("decide.bad_decision", "--partial is only for a blocked step's questions; answers to open questions may always be partial")
    if decision not in ("retry", "reject"):
        raise EngineError("decide.bad_decision", f"answers go with retry or reject, got {decision!r}")
    checked = _check_open_answers(_open_in_scope(ctx, ref), answers, ref)
    outcome = decide(ctx, ref, decision, note, actor=actor, recorded_by=recorded_by, path=path, harder=harder)
    extra = {"recorded_by": recorded_by} if recorded_by else {}
    ids = _record_open_answers(ctx, checked, note, actor, extra, decision)
    n = sum(len(a) for _o, a in checked)
    return replace(outcome, reasons=[*outcome.reasons, f"{n} answer(s) to open questions recorded ({', '.join(ids)})"])


def _decide_answers(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any],
                    answers: Any, partial: bool) -> Outcome:
    """``decide <run> <step> retry --answers <file>``: the owner's confirmed answers to a blocked step (§13.8)."""
    from .models import recorded_questions

    if answers is None:
        raise EngineError("decide.bad_decision", "--partial goes with --answers")
    if decision != "retry":
        raise EngineError("decide.bad_decision", f"answers go with retry, got {decision!r}")
    log = ctx.log
    st = log.state().step(ref)
    esc = ctx.record().last("step_escalated", ref) if st.state == "escalated" else None
    if esc is None or esc.data.get("reason") != "blocked":
        raise EngineError("decide.nothing_pending", f"{ref} is not waiting on answers to its questions (it is {st.state})")
    if not note.strip():
        raise EngineError("decide.note_required", "--note is required: the owner's words")
    checked = check_answers(recorded_questions(esc.data.get("questions")), answers, partial)
    n = st.attempt
    decision_id = f"d{log.state().last_seq + 1}"
    sub = ctx.record().last("result_submitted", ref, n)
    blocked_output = sub.data.get("blocked_output_sha256") if sub is not None else None  # what the answers accept (Decision 0181, item 3)
    log.append(
        "human_decision", actor=actor, step_path=ref, attempt=n,
        data={"ref": ref, "kind": "answers", "decision": "retry", "answers": checked, "note": note, "decision_id": decision_id,
              **({"output_sha256": blocked_output} if blocked_output else {}),
              **({"partial": True} if partial else {}), **extra},
    )
    log.append("step_ready", step_path=ref, data={"after_decision": True})
    return Outcome(ref, n, "retry", [f"{len(checked)} answer(s) recorded ({decision_id})"])


def _decide_escalation(ctx: RunContext, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any]) -> Outcome:
    allowed = _escalation_decisions(ctx, ref)
    if decision not in allowed:
        raise EngineError("decide.bad_decision", f"{ref} is escalated; decision must be one of {allowed}, got {decision!r}")
    if decision in LATE_FINDING_DECISIONS:
        return _decide_late(ctx, ref, decision, note, actor, extra)
    log = ctx.log
    n = log.state().step(ref).attempt
    log.append(
        "human_decision",
        actor=actor,
        step_path=ref,
        attempt=n or None,  # escalated before any attempt (no eligible worker)
        data={"ref": ref, "kind": "escalation", "decision": decision, "note": note, **extra},
    )
    if decision == "retry":
        log.append("step_ready", step_path=ref, data={"after_decision": True})
        return Outcome(ref, n, "retry", [note] if note else [])
    if decision == "skip":
        # Going on without an optional wait: skipped satisfies what depends on it (Decision 0165, item 9).
        log.append("step_skipped", step_path=ref, data={"cause": "wait_expired"})
        return Outcome(ref, n, "skipped", [note] if note else [], refresh(ctx), _completed(ctx))
    req = _review_request(ctx, ref) if reviews.split_review(ref) else None
    if req is not None and log.state().step(req[0]).state == "verifying" and log.state().step(req[0]).attempt == req[1]:
        # Abandoning a review fails the reviewed step's gate; the review stays escalated
        # (it is readied again by the step's next attempt).
        ppath, pn, gi = req
        reasons = [f"the owner abandoned the review {ref}" + (f": {note}" if note else "")]
        node = _step(ctx, ppath)
        log.append("gate_failed", step_path=ppath, attempt=pn, data={"gate": gi, "type": "review", "advisory": node.gates[gi].advisory, "reasons": reasons})
        if node.gates[gi].advisory:
            return _run_gates(ctx, node, ppath, pn, gi + 1)
        return _gate_failed(ctx, ppath, pn, gi, reasons)
    log.append("step_abandoned", step_path=ref, data={"note": note})
    return Outcome(ref, n, "abandoned", [note] if note else [])


def _baseline_floors(ctx: RunContext, level: str | dict[str, str]) -> dict[str, Any]:
    """``policy_sha256`` and ``floors_applied`` for a baseline's ``complexity_set`` (Decision 0153): the triage's
    ratings that the policy raised and that the baseline keeps at the floor."""
    from .adopt import baseline_floors, triage_level, triage_ratings

    sha = ctx.record().started.get("policy_sha256")
    if sha is None:
        return {}
    rated = (triage_ratings(ctx) if isinstance(level, dict) else triage_level(ctx))[0]
    _, applied = baseline_floors(ctx, rated)
    final = level if isinstance(level, dict) else {tailoring.LEVEL_AXIS: level}
    applied = [a for a in applied if final.get(a["axis"]) == a["floor"]]
    return {"policy_sha256": sha, **({"floors_applied": applied} if applied else {})}


def apply_baseline(ctx: RunContext, item: dict[str, Any], *, adoption: str, decision_id: str) -> Outcome:
    """Apply one work item of an established baseline to its run (§11.5).

    Records ``baseline_established`` (with the seeds, stored in this run's CAS),
    ``complexity_set`` at the baseline's level, then lets ``refresh`` skip,
    import and ready steps in dependency order. ``create: false`` abandons the run.
    """
    from .adopt import _project_file

    log = ctx.log
    if not awaiting_baseline(log.events()):
        raise EngineError("baseline.applied", f"run {ctx.run_id} has no pending baseline")
    if not item.get("create", True):
        log.append("baseline_established", actor="human", data={"adoption": adoption, "decision_id": decision_id, "create": False})
        log.append("run_abandoned", actor="human", data={"reason": f"left out by the adoption baseline ({adoption}, {decision_id})"})
        return Outcome("", 0, "abandoned")
    cas = log.cas
    root = ctx.store.root
    attested = {"adoption": adoption, "decision_id": decision_id}
    waivers: dict[tuple[str, Any], list[dict[str, Any]]] = {}
    for w in item.get("waivers") or []:
        waivers.setdefault((w["step"], w.get("item")), []).append({"gate": w["gate"], "reason": w["reason"], "decision_id": decision_id})
    seeds = []
    for e in item.get("seeds") or []:
        if not e.get("import"):
            continue
        node = node_for(ctx.recipe, e["step"].split("/", 1)[0])
        if isinstance(node, Group):
            node = next(n for n in node.steps if n.id == e["step"].split("/", 1)[1])
        data: dict[str, Any] = {"output_sha256": cas.put(canonical_json(e.get("output")).encode("utf-8")) if "output" in e else None, "artifacts": {}}
        for name, a in sorted((e.get("artifacts") or {}).items()):
            p = _project_file(root, a["path"])
            assert p is not None  # checked by check_baseline
            decl = next((x for x in node.artifacts if x.name == name), None)
            entry = {"sha256": cas.put_file(p), "filename": PurePosixPath(a["path"]).name, "source": a["path"]}
            if decl is not None and decl.media_type:
                entry["media_type"] = decl.media_type
            data["artifacts"][name] = entry
        evidence = []
        for x in e.get("evidence") or []:
            p = _project_file(root, x["path"])
            evidence.append({"path": x["path"], "sha256": cas.put_file(p) if p is not None else x["sha256"]})
        data.update(evidence=evidence, gates=e.get("gates") or [], attested=attested)
        wv = waivers.get((e["step"], e.get("item")))
        if wv:
            data["waivers"] = wv
        seeds.append({"step": e["step"], **({"item": e["item"]} if e.get("item") is not None else {}), "data": data})
    cx = ctx.recipe.recipe.complexity
    if tailoring.is_multi(cx):  # the baseline's ratings (§11.5)
        ratings = tailoring.ordered(cx, item.get("ratings")) if isinstance(item.get("ratings"), dict) else None
        log.append("baseline_established", actor="human", data={"adoption": adoption, "decision_id": decision_id, "ratings": ratings, "seeds": seeds})
        if ratings is not None:
            cs: dict[str, Any] = {"ratings": ratings, "approval": "baseline", "decision_id": decision_id, **_baseline_floors(ctx, ratings)}
            if isinstance(item.get("rating_reasons"), dict):
                cs["reasons"] = dict(item["rating_reasons"])
            log.append("complexity_set", step_path=cx.triage_step, data=cs)
        return Outcome("", 0, "baseline_established", [], refresh(ctx), _completed(ctx))
    level = item.get("level")
    log.append("baseline_established", actor="human", data={"adoption": adoption, "decision_id": decision_id, "level": level, "seeds": seeds})
    if level is not None:
        cs = {"level": level, "approval": "baseline", "decision_id": decision_id, **_baseline_floors(ctx, level)}
        if item.get("level_reasons"):
            cs["reasons"] = list(item["level_reasons"])
        log.append("complexity_set", step_path=cx.triage_step if cx else None, data=cs)
    ready = refresh(ctx)
    return Outcome("", 0, "baseline_established", [], ready, _completed(ctx))


def bind(ctx: RunContext, role: str, paths: list[str], note: str, *, actor: str = "human", recorded_by: str | None = None) -> dict[str, Any]:
    """Bind a role this run's recipe declares to project documents, with the owner's words (§8.6; Decision 0142).

    The owner's approval is the Director skill's rule, as for ``waive``. The
    living file is bound as it is now (0146). Other runs are never touched.
    """
    from . import documents

    if not (note or "").strip():
        raise EngineError("bind.note_required", "binding a document is the owner's decision; give their words with --note")
    r, entries = documents.check_binding(ctx.store, ctx.recipe.recipe, role, paths, ctx.record().records_active())
    previous = ctx.record().binding(role)
    stale = _rebind_stale(ctx, role) if previous is not None else []
    out = documents.record_binding(ctx, r, entries, note, actor=actor, recorded_by=recorded_by)
    for p in stale:
        ctx.log.append("step_stale", step_path=p, data={"cause": "rebound", "role": role, "decision_id": out["decision_id"]})
    return {**out, "rebound": previous is not None, "stale": stale}


def _uses_role(node: Any, role: str) -> bool:
    if not isinstance(node, Step):
        return False
    for inp in node.inputs:
        ref = refs.parse(inp.from_)
        if ref.kind == "project" and ref.name == role:
            return True
    return False


def reach(ctx: RunContext, uses: Callable[[Any], bool], *, accepted_only: bool) -> Callable[[str], bool]:
    """Whether a step path is one ``uses`` says reads something, or comes after one: at the top level, and inside the same
    group instance. ``accepted_only`` follows the steps after accepted readers only (a reader not accepted yet will
    read what is there when it runs)."""
    rs = ctx.log.state()
    readers = [(p, loc) for p in rs.steps if (loc := groups.locate(ctx.recipe, p)) is not None and uses(loc.node)]
    from_ = [(p, loc) for p, loc in readers if not accepted_only or rs.step(p).state in ("passed", "imported")]
    dependents: set[str] = set()
    frontier = {p.split("/", 1)[0] for p, _ in from_}
    while frontier:
        nxt = {n.id for n in ctx.recipe.recipe.steps if n.id not in dependents and frontier & set(n.depends_on)}
        dependents |= nxt
        frontier = nxt
    within: dict[str, set[str]] = {}  # instance path -> ids that depend, inside the group, on a reader there
    for _, loc in from_:
        f = loc.frame
        if f is None:
            continue
        ids = {loc.node.id}
        changed = True
        while changed:
            more = {n.id for n in f.group.steps if n.id not in ids and ids & set(n.depends_on)}
            changed = bool(more)
            ids |= more
        within.setdefault(f.instance_path, set()).update(ids)

    def affected(p: str) -> bool:
        loc = groups.locate(ctx.recipe, p)
        if loc is None:
            return False
        if uses(loc.node) or p.split("/", 1)[0] in dependents:
            return True
        return loc.frame is not None and loc.node.id in within.get(loc.frame.instance_path, set())

    return affected


def reads_stale(ctx: RunContext, uses: Callable[[Any], bool], what: str) -> list[str]:
    """The accepted steps that become stale when ``what`` they read is replaced: the readers and their accepted dependents,
    as ``revise`` stales its dependents, group instances included. Refused while any of them is in flight, and when the
    accepted triage step read it (its level is changed with ``retriage``, after which it can be replaced)."""
    rs = ctx.log.state()
    view = view_of(ctx)
    cx = ctx.recipe.recipe.complexity
    if cx is not None and rs.step(cx.triage_step).state in ("passed", "imported") and uses(node_for(ctx.recipe, cx.triage_step)):
        raise EngineError("bind.triage", f"{cx.triage_step}, the triage step, used {what}; to change it, re-triage first "
                                         "(`retriage`), then repeat this while triage is ready to run again")
    affected = reach(ctx, uses, accepted_only=True)
    hit = sorted(p for p in rs.steps if affected(p))
    busy = [p for p in hit if rs.step(p).state in groups.IN_FLIGHT]
    if busy:
        raise EngineError("bind.in_flight", f"cannot change {what} while work that uses it is in flight: {', '.join(busy)}; repeat this once it has finished")
    return [p for p in hit if rs.step(p).state in ("passed", "imported") and view.live_reason(p, dispatch=False) is None]


def _rebind_stale(ctx: RunContext, role: str) -> list[str]:
    """The accepted steps a rebinding makes stale (§8.9)."""
    return reads_stale(ctx, lambda node: _uses_role(node, role), role)


def project_inputs_status(ctx: RunContext, ready: list[str]) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(each declared role with its binding, ready steps waiting on an unbound required role), for ``status``.
    A continuing run's own standing record says ``bound_by: continuity``; one it establishes, ``to_establish: true``
    (§8.6), and no step waits on it."""
    record = ctx.record()
    establish = set(record.roles_to_establish())
    roles = []
    active = record.records_active()
    for r in ctx.recipe.recipe.project_inputs:
        ev = record.binding(r.role)
        roles.append({"role": r.role, "description": r.description, "required": r.required, "many": r.many,
                      **({"active": False} if r.optional and active is not None and r.role not in active else {}),
                      **({"media_type": r.media_type} if r.media_type else {}),
                      **({"bundle": True} if r.bundle else {}), **({"file": r.file} if r.file else {}),
                      "bound": ([{k: d.get(k) for k in ("path", "sha256", "version", "kind", "edited_since_accepted")} for d in ev.data.get("documents") or []]
                                if ev and not ev.data.get("bundle") else [ev.data["bundle"]] if ev else None),
                      **({"decision_id": ev.data.get("decision_id")} if ev and ev.data.get("decision_id") else {}),
                      **({"bound_by": ev.data["bound_by"]} if ev and ev.data.get("bound_by") else {}),
                      **({"from": ev.data["from"]} if ev and ev.data.get("from") else {}),
                      **({"to_establish": True} if ev is None and r.role in establish else {})})
    waiting = []
    for p in ready:
        node = node_for(ctx.recipe, p)
        if not isinstance(node, Step):
            continue
        for inp in node.inputs:
            ref = refs.parse(inp.from_)
            if ref.kind != "project" or not inp.required:
                continue
            role = ctx.recipe.recipe.role(ref.name or "")
            if role is not None and role.required and record.binding(role.role) is None and role.role not in establish \
                    and not (role.optional and active is not None and role.role not in active):
                waiting.append({"step_path": p, "role": role.role, "description": role.description})
    return roles, waiting


def abandon_run(ctx: RunContext, reason: str, *, actor: str = "director") -> list[str]:
    """End the run without completing it (§13.1 ``abandon``); the paths of drafts put back as accepted."""
    if not reason.strip():
        raise EngineError("abandon.reason_required", "abandoning a run needs a reason")
    from . import acceptance, handoff

    restored: list[str] = []
    if ctx.recipe.recipe.deferred_outputs():  # a draft in progress is saved and its path put back where safe (§10.4)
        restored = [p for r in acceptance.release(ctx, "abandoned") for p in r["restored"]]
    handoff.release_all(ctx, "abandoned")
    ctx.log.append("run_abandoned", actor=actor, data={"reason": reason})
    return restored


# ---------------------------------------------------------------------------
# The Director API over a project (§13.1): what the CLI and MCP server call
# ---------------------------------------------------------------------------

#: Events after which the run's record is committed (§10.1). ``lease_released``
#: is included so a handoff travels through git.
CHECKPOINT_TRIGGERS = (
    "human_decision", "step_passed", "step_escalated", "iteration_limit_reached", "run_completed", "run_abandoned", "lease_released",
    "framing_started_later", "process_plan_proposed", "wait_started",
)


class Api:
    """One Director's view of one project. Every method returns plain JSON-able data.

    Mutating calls hold the run's lease (``locks.py``), then regenerate the
    run's records (``docs.py``) and, if a checkpoint event happened, commit
    them (``gitops.py``). ``needs_owner`` in a payload means the run now waits
    on an owner decision (CLI exit code 4).
    """

    def __init__(self, project: Any, director: Any):
        self.project = project
        self.director = director
        self._sched: dict[str, Any] | None = None  # whether a scheduler checks waiting steps, looked up once (§8.7)
        #: While the owner's own answer is recorded (a renderer other than conversation): its ``via`` (Decision 0171, item 7).
        self._owner_via: str | None = None

    @property
    def recorder(self) -> str:
        """Who records an owner decision: the Director, or the owner themselves through a renderer (Decision 0171, item 7)."""
        return "owner" if self._owner_via is not None else self.director.actor

    def _hold(self, ctx: RunContext) -> Any:
        """The run's leases, held for this call: claimed or renewed, or refused when held elsewhere. The owner's own answer
        neither needs nor touches a Director's lease; the run lock still orders it (Decision 0171, item 7)."""
        leases = self._leases(ctx)
        if self._owner_via is None:
            leases.ensure()
        return leases

    @classmethod
    def open(
        cls,
        root: str | Path | None = None,
        *,
        director_id: str | None = None,
        harness: str | None = None,
        home: str | Path | None = None,
        clock: Any = None,
    ) -> Api:
        from .locks import Director
        from .project import Project
        from .store import utc_now

        return cls(Project.open(root, home=home, clock=clock or utc_now), Director.current(director_id, harness))

    @staticmethod
    def init(root: str | Path, *, agents_md: bool = True, bare: bool = False) -> dict[str, Any]:
        from .project import init

        return init(root, agents_md=agents_md, bare=bare)

    def close(self) -> None:
        self.project.store.close()

    # -- helpers ------------------------------------------------------------

    def _leases(self, ctx: RunContext) -> Any:
        from .locks import Leases

        return Leases(ctx.log, self.director, self.project.branch(), self.project.config.leases.minutes)

    def _pending(self, ctx: RunContext) -> list[dict[str, Any]]:
        """``pending_decisions`` with each one's ``request_id`` (Decision 0170) and the options' ``next`` where the record
        decides it (Decision 0071)."""
        from .frame import annotate_next

        from . import item_changes
        from .interactions import stamp

        found = pending_decisions(ctx) + item_changes.pending(self.project, ctx)
        return self._offer_harder(ctx, annotate_next(self, ctx, stamp(ctx, found)))

    def _offer_harder(self, ctx: RunContext, pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
        """Mark each choice to try again that can also ask for more thinking (Decision 0242, item 7): only where that could
        help and an eligible worker can go higher. Not part of a request's id: the choice itself is the same without it."""
        from . import harder

        for p in pending:
            again = [o for o in p.get("options") or [] if o["decision"] in harder.DECISIONS]
            if again and any(self._can_think_harder(ctx, path) for path in harder.targets(ctx, p)):
                offer = labels.option("reasoning", harder.HARDER)
                for o in again:
                    o["harder"] = {k: offer[k] for k in ("label", "effect")}
        return pending

    def _can_think_harder(self, ctx: RunContext, path: str) -> bool:
        from . import harder, reasoning

        try:
            node = node_for(ctx.recipe, path)
            result, _w = self._routing(ctx, path)
        except EngineError:  # expected: no route can be worked out now (a broken preferences file); routing itself says so
            return False
        requires = getattr(node, "requires", None)
        last = harder.last_level(ctx.log.events(), path)
        data, profiles = self._known_workers(), self.project.profiles()
        for e in result.eligible:
            if e["profile"] not in profiles:
                continue
            prof, mode = profiles[e["profile"]], getattr(node, "workspace", "none")
            own = reasoning.plan(prof, requires, mode, data)
            up = reasoning.plan(prof, requires, mode, data, reasoning.Raised("", last))
            if own is not None and up is not None and own.passed and up.passed and reasoning.higher(up.passed, last or own.passed):
                return True
        return False

    def _ctx(self, run_id: str) -> RunContext:
        return self.project.context(run_id)

    def _mutate(self, run_id: str, body: Any, *, allow_closed: bool = False, extra: list[Path] | None = None) -> dict[str, Any]:
        """Hold the lease, run ``body(ctx) -> dict``, then write records and checkpoint.

        ``extra``: further paths (filled in by ``body``) the checkpoint commits with this run's.
        """
        with self._run_lock(run_id):
            ctx = self._ctx(run_id)
            if not allow_closed and ctx.log.state().state != "active":
                raise EngineError("run.closed", f"run {run_id} is {ctx.log.state().state}")
            leases = self._hold(ctx)
            before = ctx.log.state().last_seq
            out = body(ctx) or {}
            self._after(ctx, leases, before, out, extra)
            return out

    def _run_lock(self, run_id: str) -> Any:
        from .locks import run_lock

        return run_lock(self.project.baton, run_id)

    def _after(self, ctx: RunContext, leases: Any, before: int, out: dict[str, Any], extra: list[Path] | None = None) -> None:
        from . import docs, publish

        if ctx.log.state().state == "active":
            publish.record_drift(ctx)  # drift is recorded by mutating calls only (§10.5)
            refresh(ctx)  # a conflict or drift the owner settled on disk no longer holds the run
        if ctx.log.state().state in ("completed", "abandoned") and leases.current() is not None:
            leases.release(actor="runtime")
        self._open_incidents(ctx, [e for e in ctx.log.events() if e.seq > before])
        notices = self._learn(ctx, [e for e in ctx.log.events() if e.seq > before])
        if notices:
            out.setdefault("notices", []).extend(notices)
        done = next((e for e in ctx.log.events() if e.seq > before and e.type == "run_completed"), None)
        if done is not None:
            self._off_baseline(ctx, done.seq)
        from .frame import propose_plan

        extra = [*(extra or []), *self._waiting_items(ctx, before, out), *propose_plan(self, ctx)]
        paths = list(extra) + publish.deliverable_paths(ctx) + self._adoption_progress(ctx) + self._project_paths()
        docs.write_records(ctx)
        new = [e for e in ctx.log.events() if e.seq > before]
        cp = self._checkpoint(ctx, new, paths)
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        pending = self._pending(ctx)
        out["pending_decisions"] = pending
        out["needs_owner"] = bool(pending)
        out.update(self._news(ctx.run_id))

    def _news(self, run_id: str | None = None) -> dict[str, Any]:
        """``news``, when something was worked out since the owner last decided anything (§13.1; Decision 0254)."""
        from . import overview

        found = overview.news(self, run_id)
        return {"news": found} if found else {}

    def overview(self, piece: str | None = None, full: bool = False) -> dict[str, Any]:
        """The project's shape: a summary of at most 150 words, one piece of work, or everything (§13.1). Read-only."""
        from . import overview

        return overview.overview(self, piece, full)

    def _waiting_items(self, ctx: RunContext, before: int, out: dict[str, Any]) -> list[Path]:
        """Once a draft is handed on or its job ends, write the additions that waited for a list it held (Decision 0252)."""
        if not any(e.seq > before and e.type in ("records_accepted", "output_unchanged", "draft_released", "run_completed", "run_abandoned")
                   for e in ctx.log.events()):
            return []
        from .locks import project_lock

        with project_lock(self.project.baton):
            wrote = self._lists().write_all_waiting()
        if wrote:
            out["backlog_written"] = [{"list": w["list"], "ids": w["written"]} for w in wrote]
        return [self.project.root / w["path"] for w in wrote]

    def _off_baseline(self, ctx: RunContext, completed_seq: int) -> None:
        """The off-baseline detector (§12.4; change 2026-11-self-improvement, D5): a completed run's steps against the
        recipe's ``baselines.json``, with this machine's ``self_improvement`` thresholds. One case per step and measure."""
        from . import baselines
        from .locks import project_lock

        try:
            base = baselines.load(ctx.recipe.root)
        except baselines.BaselineError as e:
            diag.note("baselines.unreadable", "engine:Api._off_baseline", error=str(e), recipe=ctx.recipe.recipe.ref)
            return
        if base is None:
            return
        from .routing import PreferencesError, load_preferences

        try:
            settings = load_preferences(self.project.baton, self.project.home).self_improvement
        except PreferencesError as e:  # expected: a broken preferences file is doctor's to report; the defaults apply
            diag.note("baselines.preferences_unreadable", "engine:Api._off_baseline", error=str(e))
            from .models import SelfImprovementSettings

            settings = SelfImprovementSettings()
        found = baselines.off_baseline(ctx.log.events(), ctx.run_dir, base, settings.factor, settings.min_samples)
        if not found:
            return
        with project_lock(self.project.baton):
            log = self.project.store.project_log()
            for c in found:
                log.append("process_feedback", data={
                    "kind": "off_baseline", "source": "detector:off_baseline", "run": ctx.run_id, "step_path": c["step"],
                    "qualified": f"{ctx.recipe.recipe.ref}/{c['step']}",
                    "text": f"{c['measure']} {c['value']:g} against a median of {c['median']:g} ({c['samples']} samples, factor {c['factor']:g})",
                    "measure": c["measure"], "value": c["value"], "median": c["median"], "samples": c["samples"],
                    "factor": c["factor"], "guards": c["guards"], "evidence": [str(completed_seq)]})

    def _checkpoint(self, ctx: RunContext, new: list[Any], extra: list[Path] | None = None) -> Any:
        from . import docs, gitops

        triggers = [e for e in new if e.type in CHECKPOINT_TRIGGERS]
        if not triggers:
            return None
        if not self.project.config.checkpoints.commit:
            return gitops.Checkpoint(False, reason="checkpoint commits are off in project.yaml")
        from .locks import project_lock

        # Under the project lock: another run's checkpoint cannot stage its files
        # between this preflight and this commit (§8.9).
        with project_lock(self.project.baton):
            pf = gitops.preflight(self.project.root, [ctx.run_dir, *(extra or [])])
            if isinstance(pf, str):
                return gitops.Checkpoint(False, reason=pf)
            top, rels = pf
            subject, body = _checkpoint_message(ctx, triggers, new)
            ctx.log.append("checkpoint_committed", data={"triggers": [e.type for e in triggers], "through_seq": triggers[-1].seq, "subject": subject})
            docs.write_records(ctx)
            if gitops.lfs_available(top):
                gitops.lfs_attributes(ctx.run_dir, int(self.project.config.lfs.threshold_mb * 1024 * 1024))
            try:
                sha = gitops.commit(top, rels, subject, body)
            except gitops.GitError as e:
                return gitops.Checkpoint(False, subject=subject, reason=str(e))
        return gitops.Checkpoint(sha is not None, sha, subject, None if sha else "nothing to commit")

    # -- recipes ------------------------------------------------------------

    def vendor(self, src: str | Path, *, approved: bool = False, note: str | None = None) -> dict[str, Any]:
        """Vendor a recipe package. A version that changes a kept step id's signature or reuses a retired
        id (§5.8) returns ``needs_owner`` with its flags; the owner's approval is the same call with
        ``approved`` and their words, recorded as ``human_decision {kind: vendor}`` and in the lock entry."""
        from . import sme
        from .locks import project_lock
        from .project import vendor

        shipped = self._shipped_by_name(src)
        if shipped is not None:  # a recipe shipped with Baton, named by id: the owner's words are its approval (Decision 0157)
            if not (note or "").strip():
                raise EngineError("vendor.note", f"vendoring {src} from the recipes shipped with Baton is the owner's decision: "
                                                 "give their words with --note, recorded verbatim")
            out = vendor(self.project, shipped)
            if out["changed"] and not out["needs_owner"]:
                with project_lock(self.project.baton):
                    decision_id = f"d{len(self.project.store.project_log().events()) + 1}"
                sme.project_append(self.project, "human_decision", {"kind": "vendor", "recipe": out["recipe"], "decision": "approve",
                                                                    "note": note, "decision_id": decision_id, "shipped": True}, actor="human")
                out["decision_id"] = decision_id
                cp = self._project_checkpoint(f"vendored {out['recipe']} (shipped with Baton)",
                                              [self.project.recipes_dir / out["recipe"], self.project.baton / "baton.lock"])
                if cp is not None:
                    out["checkpoint"] = cp.as_dict()
                return out
            if not out["needs_owner"] or not approved:
                return out
            src = shipped
        else:
            out = vendor(self.project, src)
        if not out["needs_owner"] or not approved:
            return out
        if not (note or "").strip():
            raise EngineError("vendor.note", "an approval needs the owner's words (--note), recorded verbatim")
        with project_lock(self.project.baton):
            decision_id = f"d{len(self.project.store.project_log().events()) + 1}"
        from .obligations import changes_summary

        obl = out.get("obligations") or {}
        adopting = [{"workstream": w["workstream"], "from": w["from"], "to": w["to"], "changes": changes_summary(w)}
                    for w in obl.get("workstreams", []) if w["needs_decision"]]
        sme.project_append(self.project, "human_decision", {"kind": "vendor", "recipe": out["recipe"], "decision": "approve",
                                                            "note": note, "decision_id": decision_id, "flags": out["flags"],
                                                            **({"adopting": adopting} if adopting else {})}, actor="human")
        out = vendor(self.project, src, decision={"decision_id": decision_id, "note": note})
        out["decision_id"] = decision_id
        extra = self._record_adoption((out.get("obligations") or {}).get("workstreams", []), decision_id)
        cp = self._project_checkpoint(f"vendoring {out['recipe']} approved", extra=extra)
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    def _record_adoption(self, items: list[dict[str, Any]], decision_id: str, *, rewrite: bool = True) -> list[Path]:
        """Record that bodies of work adopted a recipe version under the owner's decision (§14.2; criterion 5):
        ``recipe_adopted`` for each whose obligations changed, and, with ``rewrite``, a named one's entry rewritten for
        renamed records and records made optional (``workstream_set`` under the same decision, Q5). The files to commit."""
        from . import obligations, sme, workstreams
        from .locks import project_lock
        from .project import PROJECT_FILE

        if not items:
            return []
        st = self.project.workstream_state()
        block = {k: dict(v) for k, v in st.in_force.items()}
        changed = False
        for item in items:
            if not item["needs_decision"]:
                continue
            sme.project_append(self.project, "recipe_adopted", actor="human", data={
                "recipe": item["to"].split("@", 1)[0], "from": item["from"], "to": item["to"], "workstream": item["workstream"],
                "decision_id": decision_id, "changes": obligations.changes_summary(item)})
            wid = item["workstream"]
            if rewrite and wid in block:
                frm, to = self.project.recipe(item["from"]).recipe, self.project.recipe(item["to"]).recipe
                new = obligations.adopted_entry(block[wid], frm, to, self.project.role_aliases(to.id))
                if new != block[wid]:
                    block[wid] = new
                    changed = True
        if not changed:
            return []
        before = st.in_force
        after = dict(sorted(block.items()))
        path = self.project.baton / PROJECT_FILE
        with project_lock(self.project.baton):
            workstreams.write(path, after)
            sha = self.project.store.project_cas.put(canonical_json(after).encode("utf-8"))
            changes = workstreams.differences(before, after)
            self.project.store.project_log().append("workstream_set", actor="human", data={
                "workstream": None, "before": before, "after": after, "sha256": sha, "decision_id": decision_id,
                "changes": changes, "adopted": True})
        self.project.reload_config()
        return [path]

    def _shipped_by_name(self, src: str | Path) -> Path | None:
        """The package of a shipped recipe ``src`` names by id (``project-review``, ``id@<version>``), when no such path exists."""
        import re

        from .project import catalog

        text = str(src)
        if Path(text).exists() or not re.fullmatch(r"[a-z][a-z0-9-]*(@[0-9]+)?", text):
            return None
        rid, _, ver = text.partition("@")
        loaded = catalog().get(rid)
        if loaded is None or (ver and int(ver) != loaded.recipe.version):
            raise EngineError("vendor.unknown_recipe", f"no recipe package at {text!r}, and no recipe {text!r} is shipped with Baton "
                                                       f"(shipped: {', '.join(sorted(catalog()))})")
        return loaded.root

    # -- versioning (§14) -----------------------------------------------------

    def _commit_paths(self, subject: str, paths: list[Path]) -> Any:
        """One commit of exactly ``paths`` (outside any run's checkpoint), under the project lock."""
        from . import gitops
        from .locks import project_lock

        if not self.project.config.checkpoints.commit:
            return gitops.Checkpoint(False, reason="checkpoint commits are off in project.yaml")
        with project_lock(self.project.baton):
            pf = gitops.preflight(self.project.root, [p for p in paths if p.exists()])
            if isinstance(pf, str):
                return gitops.Checkpoint(False, reason=pf)
            top, rels = pf
            try:
                sha = gitops.commit(top, rels, subject, [])
            except gitops.GitError as e:
                return gitops.Checkpoint(False, subject=subject, reason=str(e))
        return gitops.Checkpoint(sha is not None, sha, subject, None if sha else "nothing to commit")

    def upgrade(self, to: str | None = None) -> dict[str, Any]:
        """Pin this runtime in baton.lock and re-vendor the skills, in one commit (§14.3).

        ``to`` must be this runtime's version: the launcher runs ``upgrade --to <v>`` under ``<v>``.
        """
        from .project import LOCK_FILE, SKILLS, SKILLS_DIR

        out = versions.upgrade_lock(self.project, to)
        if out["changed"]:
            paths = [self.project.baton / LOCK_FILE] + [self.project.root / SKILLS_DIR / n / "SKILL.md" for n in SKILLS]
            cp = self._commit_paths(f"baton(project): upgrade runtime {out['previous']} -> {out['runtime']}", paths)
            out["checkpoint"] = cp.as_dict()
        return out

    def migrate(self, *, dry_run: bool = False) -> dict[str, Any]:
        """Bring stored files below the readable window to the current formats (§14.2).

        Explicit and previewable: ``dry_run`` reports the plan and writes nothing. Never rewrites
        an event; recorded as ``migrated``; committed on its own (``baton(migrate): …``).
        """
        from .locks import project_lock
        from .supervisor import running_dir

        plan = versions.migration_plan(self.project)
        out: dict[str, Any] = {"dry_run": dry_run, **plan, "migrated": False}
        if plan["problems"]:
            raise EngineError("migrate.unreadable", "migration cannot help: " + "; ".join(plan["problems"]))
        if dry_run or not plan["items"]:
            if not plan["items"]:
                out["message"] = "nothing to migrate: every stored file is readable by this runtime"
            return out
        rd = running_dir(self.project.baton)
        if rd.is_dir() and any(rd.glob("*.json")):
            raise EngineError("migrate.in_flight", "workers are running; migrate once they finish (`baton board` shows them)")
        with project_lock(self.project.baton):
            paths = versions.apply_migration(self.project, plan)
        summary = ", ".join(sorted({i["family"] for i in plan["items"]}))
        cp = self._commit_paths(f"baton(migrate): {len(plan['items'])} file(s) to current formats ({summary})", paths)
        out.update(migrated=True, checkpoint=cp.as_dict())
        return out

    def recipes(self) -> dict[str, Any]:
        """The vendored recipes; ``governs`` lists the kinds of work the project policy gives a recipe (§13.7), and
        ``governing`` the policy's kinds of work whose recipe is not vendored (it is in the catalog)."""
        governing = self.project.policy_state().in_force["governing"]
        governs: dict[str, list[str]] = {}
        for g in governing:
            governs.setdefault(g["recipe"], []).append(g["work"])
        out = []
        ids: set[str] = set()
        shipped: Any = None  # the catalog, loaded once for every vendored recipe's retirement
        for ref in self.project.vendored():
            entry = {"recipe": ref, "sha256": self.project.lock()["recipes"][ref]["sha256"]}
            rid = ref.split("@", 1)[0]
            ids.add(rid)
            if governs.get(rid):
                entry["governs"] = governs[rid]
            try:
                loaded = self.project.recipe(ref)
                entry["description"] = loaded.recipe.description
                from .project import catalog, retirement

                if shipped is None:
                    shipped = catalog()
                ret = retirement(self.project, rid, shipped)
                if ret is not None:
                    entry["retired"] = ret
                if loaded.recipe.project_inputs:
                    entry["project_inputs"] = [_role_listing(p) for p in loaded.recipe.project_inputs]
                entry["ok"] = True
            except EngineError as e:
                entry.update(ok=False, error=str(e), code=e.code)
            out.append(entry)
        result: dict[str, Any] = {"recipes": out}
        elsewhere = [g for g in governing if g["recipe"] not in ids]
        if elsewhere:
            result["governing"] = elsewhere
        return result

    def plan(self, recipe: str, level: str | None = None, ratings: dict[str, str] | None = None) -> Plan:
        """Plan for a vendored recipe ref, or a recipe directory."""
        if Path(recipe).is_dir():
            return plan(recipe, level, ratings)
        return build_plan(self.project.recipe(recipe), level=level, ratings=ratings)

    # -- runs ---------------------------------------------------------------

    def start(self, recipe: str | None, inputs: dict[str, Any] | None = None, *, title: str | None = None, run_id: str | None = None,
              from_plan: str | None = None, bind: dict[str, list[str]] | None = None, note: str | None = None,
              workstream: str | None = None, list_as_accepted: bool = False) -> dict[str, Any]:
        """Start a run. ``workstream``: the body of work it belongs to (§8.6; Decision 0208), whose recipe version,
        records, paths and standing bindings it starts under; without one it gets its implicit one (Decision 0211).
        An input ``backlog_items`` names the items of its list the job takes on; an unconfirmed edit of one asks first
        (``needs_owner``), and ``list_as_accepted`` is the owner's choice to start on the list without it."""
        if from_plan is not None:
            if bind or workstream:
                raise EngineError("start.from_plan_alone", "--from-plan starts the part's recorded proposal; bind its documents with `bind` once it has started")
            return self._start_from_plan(from_plan, recipe, inputs, title, note or "")
        from .locks import project_lock

        with project_lock(self.project.baton):  # every input of one start from one view of the records (§8.6; Decision 0238)
            return self._start(recipe, inputs, title=title, run_id=run_id, bind=bind, note=note, workstream=workstream,
                               list_as_accepted=list_as_accepted)

    def _start(self, recipe: str | None, inputs: dict[str, Any] | None, *, title: str | None, run_id: str | None,
               bind: dict[str, list[str]] | None, note: str | None, workstream: str | None, list_as_accepted: bool = False) -> dict[str, Any]:
        entry = self._workstream_entry(workstream, recipe) if workstream is not None else None
        if entry is not None:
            recipe = entry["recipe"]
        if not recipe:
            raise EngineError("start.no_recipe", "start needs a recipe, --workstream <id>, or --from-plan <part>")
        inputs = inputs if inputs is not None else {}
        loaded = self.project.recipe(recipe)
        from . import workstreams

        variables = self.project.variables()
        variables["paths"] = workstreams.paths_for(variables["paths"], entry)
        active = workstreams.active_records(loaded.recipe, entry)
        self._check_start_paths(workstream, entry, loaded)
        self._check_start_bundles(workstream, entry, loaded)
        self._check_documents_inside(workstream, entry, loaded, inputs or {}, title)
        from . import backlog

        inputs, unsettled = backlog.job_items(self.project, workstream, entry, loaded, inputs)
        if unsettled.get("touches") and not list_as_accepted:
            return {"run_id": None, "started": False, "needs_owner": True, "list": unsettled,
                    "next": ("the owner edited an item this job takes on: say what differs and ask once whether to use it "
                             f"(`baton backlog accept --list {workstream}`), or to start on the list as last accepted (`--list-as-accepted`)")}
        limit = self.project.config.limits.active_runs
        if limit is not None:
            active = [r for r in self.project.store.run_ids() if self.project.store.run(r).state().state == "active"]
            if len(active) >= limit:
                raise EngineError("limits.active_runs", f"{len(active)} runs are active and project.yaml limits.active_runs is {limit}; finish or abandon one first ({', '.join(active)})")
        from . import publish

        missing = publish.missing_path_keys(loaded.recipe, variables["paths"])
        if missing:
            raise EngineError("configuration.publish_path", f"{loaded.recipe.ref} publishes to paths.{', paths.'.join(missing)}, which project.yaml does not map; add them under paths:")
        from . import documents

        checked = []
        if bind:  # checked before the run starts, so a refused binding starts nothing
            if not (note or "").strip():
                raise EngineError("bind.note_required", "binding a document is the owner's decision; give their words with --note")
            for role, paths in bind.items():
                checked.append(documents.check_binding(self.project.store, loaded.recipe, role, list(paths), active))
        standing: list[tuple[Any, list[dict[str, Any]], str | None]] = []
        for role, b in ((entry or {}).get("bind") or {}).items():  # the workstream's own bindings; the owner's --bind wins
            if "documents" in b and role not in (bind or {}):
                try:
                    standing.append((*documents.check_binding(self.project.store, loaded.recipe, role, list(b["documents"]), active), None))
                except EngineError as e:
                    raise EngineError(e.code, f"{entry['name']} binds {role} to {', '.join(b['documents'])}, which can't be bound now: {e}; "
                                              "change the body of work's binding (`workstream set`), or bind another document with --bind") from e
        if entry is not None:
            standing += self._bound_from(entry, bind, loaded)
        title = title if title is not None else (inputs.get("title") if isinstance(inputs, dict) else None)
        work_item = {
            "kind": inputs.get("kind") if isinstance(inputs, dict) else None,
            "slug": self.project.render_slug(inputs if isinstance(inputs, dict) else {}, title),
            "branch": self.project.branch(),
        }
        ctx = start(
            self.project.store, loaded, inputs, title=title, run_id=run_id, project=variables,
            actor=self.director.actor, work_item=work_item, owner_roles={r.role for r, _ in checked},
            workstream=(workstream, entry) if workstream is not None and entry is not None else None, standing=standing,
            aliases=self.project.role_aliases(loaded.recipe.id),
        )
        leases = self._leases(ctx)
        leases.ensure()
        out: dict[str, Any] = {"run_id": ctx.run_id}
        if checked:
            out["bound"] = [documents.record_binding(ctx, r, entries, note or "", recorded_by=self.director.actor) for r, entries in checked]
        self._after(ctx, leases, 0, out)
        out.update(self.status(ctx.run_id))
        self._add_web_advice(out, loaded.recipe)
        self._add_people_question(out, loaded.recipe)
        self._add_wait_advice(out, loaded)
        from .project import retired_text, retirement

        if unsettled:
            out.setdefault("warnings", []).append(f"{entry['name'] if entry else 'the work'}'s list has changes the owner has not confirmed; "
                                                  "this job started on the list as last accepted")
        ret = retirement(self.project, loaded.recipe.id)
        if ret is not None:  # a pinned retired recipe still runs; the Director is told what replaces it (§5.3)
            out["retired"] = ret
            out.setdefault("warnings", []).append(retired_text(loaded.recipe.id, ret))
        if loaded.programs:  # warn, never refuse: a step the run's rating skips never blocks anything (Decision 0156, item 5)
            pending = programs_not_ready(loaded, self.project.home)
            if pending:
                out["programs_not_ready"] = pending
                out.setdefault("warnings", []).extend(
                    f"program {t['program']} (for {', '.join(t['steps'])}) is not ready on this machine: {'; '.join(t['reasons'])}" for t in pending)
        return out

    def _run_workstream(self, run_id: str, started: dict[str, Any]) -> dict[str, Any]:
        """The workstream a run belongs to now (``{id, implicit, name?}``), after any naming (Decision 0211)."""
        from . import workstreams

        return workstreams.of_run(started, run_id, workstreams.named_runs(self.project.workstream_state().changes))

    def _bound_from(self, entry: dict[str, Any], bind: dict[str, list[str]] | None, loaded: Any) -> list[tuple[Any, list[dict[str, Any]], str]]:
        """The workstream's standing bindings ``from: <workstream>.<role>`` (Decision 0208, Q5): each bound to the latest
        accepted version that workstream's runs handed on, unless the owner binds the role with ``--bind``. A role whose
        producer has handed nothing on yet is left unbound, and ``status`` names the producer."""
        from . import documents
        from .handoff import latest_of, published_by_workstream

        wanted = [(role, b["from"]) for role, b in (entry.get("bind") or {}).items() if "from" in b and role not in (bind or {})]
        if not wanted:
            return []
        latest = published_by_workstream(self.project.store)
        docs = documents.collect(self.project.store)
        out = []
        for role, src in wanted:
            wid, _, out_role = src.partition(".")
            lt = latest_of(latest, wid, self._output_names(wid, out_role, src)[1])
            r = loaded.recipe.role(role)
            if lt and lt.get("bundle") and r is not None and r.bundle:  # that workstream's bundle at its latest version (§8.6)
                from . import bundles

                b = bundles.register(self.project.store).get(lt["bundle"])
                if b is not None and b.versions:
                    out.append((r, [{"bundle": bundles.pin(b, None, r.file, self.project.root)}], src))
                continue
            doc = docs.get(lt["path"]) if lt else None
            content = documents.accepted_bytes(self.project.store, doc.latest) if doc is not None else None
            r = loaded.recipe.role(role)
            if doc is None or content is None or r is None:
                continue
            out.append((r, [{"info": documents.describe(doc, self.project.root), "content": content}], src))
        return out

    def _output_names(self, wid: str, out_role: str, where: str) -> tuple[str, set[str]]:
        """The names a workstream's output role was published under: its current name, through the producer recipe's
        renames, and every earlier one (§5.1; Decision 0213 Q5): ``(current name, names)``. ``role.ambiguous_rename``
        when it cannot be told."""
        entry = self.project.workstream_state().in_force.get(wid)
        if entry is None:
            return out_role, {out_role}
        aliases = self.project.role_aliases(entry["recipe"].split("@", 1)[0])
        latest = aliases.require(out_role, where)
        try:  # the name the version the producer follows uses: it may be pinned before the rename
            cur = aliases.in_version(out_role, [o.role for o in self.project.recipe(entry["recipe"]).recipe.project_outputs]) or latest
        except EngineError:  # expected: its recipe is not vendored; the newest name stands, and `check` reports the recipe
            cur = latest
        return cur, aliases.names_of(latest)

    def _workstream_entry(self, workstream: str, recipe: str | None) -> dict[str, Any]:
        """The named workstream in force (the recorded one, never an unconfirmed hand edit), or ``EngineError``."""
        st = self.project.workstream_state()
        entry = st.in_force.get(workstream)
        if entry is None:
            known = ", ".join(f"{w} ({e['name']})" for w, e in st.in_force.items()) or "none"
            raise EngineError("workstream.unknown", f"there is no body of work {workstream!r} (recorded: {known}); "
                                                    "the owner sets one with `workstream set`")
        if recipe and recipe not in (entry["recipe"], entry["recipe"].split("@", 1)[0]):
            raise EngineError("workstream.recipe_mismatch", f"{entry['name']} ({workstream}) uses {entry['recipe']}, not {recipe}; "
                                                            "give no recipe, or change the body of work (`workstream set --recipe`)")
        return entry

    def _check_start_paths(self, workstream: str | None, entry: dict[str, Any] | None, loaded: Any) -> None:
        """``workstream.path_shared`` at start (criterion 7): the run's standing records must not resolve the path of
        another workstream's. An implicit workstream is checked against the named ones."""
        st = self.project.workstream_state()
        if not st.in_force:
            return
        wid = workstream or ""
        own = self._workstream_standing_paths({wid: entry} if entry is not None else {})(wid, loaded)
        if not own:
            return
        standing_paths = self._workstream_standing_paths(st.in_force)
        for other, e in st.in_force.items():
            if other == wid:
                continue
            try:
                theirs = standing_paths(other, self.project.recipe(e["recipe"]))
            except EngineError:  # expected: a workstream whose recipe is gone; `workstreams` and `check` report it
                continue
            for role, path in own.items():
                if path in theirs.values():
                    this = f"{entry['name']} ({wid})" if entry is not None else "this work, started without a body of work,"
                    hint = (f"start it in {e['name']} (`--workstream {other}`), or " if entry is None and e["recipe"].split("@", 1)[0] == loaded.recipe.id
                            else "")
                    raise EngineError("workstream.path_shared", f"{this} would keep its {role} at {path}, where {e['name']} ({other}) keeps "
                                                                f"its record; {hint}give one of them its own paths (`workstream set --path`)")

    def _bundle_targets(self, value: dict[str, Any]) -> list[tuple[str, str, str, str | None]]:
        """``(workstream, name, role, path)`` of each active bundle record of the workstreams in ``value``."""
        from . import documents, workstreams

        out = []
        for wid, e in value.items():
            try:
                loaded = self.project.recipe(e["recipe"])
            except EngineError:  # expected: a workstream whose recipe is gone; `workstreams` and `check` report it
                continue
            r = loaded.recipe.with_records(workstreams.active_records(loaded.recipe, e))
            variables = {"paths": workstreams.paths_for(self.project.config.paths, e), "project": self.project.config.project}
            for o in r.bundle_outputs():
                out.append((wid, e["name"], o.role, documents.standing_path(r, o, variables, self.project.root)))
        return out

    def _bundle_problems(self, value: dict[str, Any]) -> list[str]:
        """B1 for a workstream configuration: each bundle a directory below the root, none overlapping another."""
        from . import bundles

        reg = bundles.register(self.project.store)
        targets = self._bundle_targets(value)
        out = []
        for i, (wid, name, role, path) in enumerate(targets):
            why = bundles.path_problem(path)
            if why:
                out.append(f"{name} ({wid}) would keep its {role} at {path or '.'}: {why} (bundle.path)")
                continue
            other = bundles.overlapping(reg, path)
            if other is not None:
                out.append(f"{name} ({wid}) would keep its {role} at {path}, which overlaps the bundle {other.id} at {other.path} (bundle.overlap)")
            for ow, oname, orole, opath in targets[:i]:
                if opath and ow != wid and bundles.norm(opath) != bundles.norm(path) and bundles.overlaps(opath, path):
                    out.append(f"{name} ({wid}) would keep its {role} at {path}, which overlaps the {orole} of {oname} ({ow}) at {opath} (bundle.overlap)")
        return out

    def _check_documents_inside(self, workstream: str | None, entry: dict[str, Any] | None, loaded: Any, inputs: dict[str, Any],
                                title: str | None) -> None:
        """Criterion 5 (Decision 0207, item 4): a document inside a bundle has no producer of its own. A run whose records or
        published artifacts would land inside a bundle (one established, or one a workstream in force keeps) is refused."""
        import jinja2

        from . import bundles, documents, workstreams
        from .publish import check_target, with_defaults

        dirs = {b.path: b.id for b in bundles.register(self.project.store).values()}
        for wid, name, role, path in self._bundle_targets(self.project.workstream_state().in_force):
            if path:
                dirs.setdefault(path, f"{role} of {name}")
        if not dirs:
            return
        r = loaded.recipe.with_records(workstreams.active_records(loaded.recipe, entry))
        variables = {"paths": workstreams.paths_for(self.project.config.paths, entry), "project": self.project.config.project}
        targets: list[tuple[str, str]] = []
        for o in r.project_outputs:
            if not o.bundle and (p := documents.standing_path(r, o, variables, self.project.root)):
                targets.append((f"record {o.role}", p))
        env = jinja2.Environment(undefined=jinja2.StrictUndefined, autoescape=False)
        run = {"id": "run", "slug": self.project.render_slug(inputs, title), "title": title, "kind": inputs.get("kind"), "inputs": inputs}

        def visit(nodes: list[Any]) -> None:
            for n in nodes:
                for a in getattr(n, "artifacts", []) or []:
                    if a.publish is None:
                        continue
                    try:
                        text = env.from_string(a.publish.to).render(paths=with_defaults(variables["paths"]), project=variables["project"] or {}, run=run)
                        targets.append((f"{n.id}.{a.name}", check_target(self.project.root, text)))
                    except Exception:  # expected: unrenderable before the run starts; the publish check names it
                        continue
                visit(getattr(n, "steps", []) or [])

        visit(r.steps)
        for what, p in targets:
            for d, bid in dirs.items():
                if bundles.inside(p, d):
                    raise EngineError("bundle.document_inside", f"{loaded.recipe.ref} would write {what} at {p}, inside the bundle {bid} "
                                                                f"({d}/); a file in a bundle is changed only as part of the bundle, by its "
                                                                "steward. Give it another path (`workstream set --path`), or read the file "
                                                                "from the bundle (`file:`)")

    def _check_start_bundles(self, workstream: str | None, entry: dict[str, Any] | None, loaded: Any) -> None:
        """A run that keeps a bundle (Decision 0212): only in a named workstream (B2), at a directory below the root that
        overlaps no other bundle (B1)."""
        from . import workstreams

        r = loaded.recipe.with_records(workstreams.active_records(loaded.recipe, entry))
        if not r.bundle_outputs():
            return
        if entry is None or workstream is None:
            roles = ", ".join(o.role for o in r.bundle_outputs())
            raise EngineError("bundle.needs_workstream", f"{loaded.recipe.ref} keeps {roles} as a set of files accepted together, which "
                                                         "belongs to a named body of work; name one (`workstream set <id> --name ... "
                                                         "--recipe ...`) and start the work in it (`--workstream <id>`)")
        from . import bundles, documents

        reg = bundles.register(self.project.store)
        variables = {"paths": workstreams.paths_for(self.project.config.paths, entry), "project": self.project.config.project}
        for o in r.bundle_outputs():  # criterion 4: only the steward's runs write a bundle
            target = documents.standing_path(r, o, variables, self.project.root)
            b = bundles.by_path(reg, target) if target else None
            if b is not None and bundles.steward(self.project.store, b) != workstream:
                raise EngineError("bundle.not_steward", f"{entry['name']} ({workstream}) would write the bundle {b.id} ({b.path}/), which "
                                                        f"{bundles.steward(self.project.store, b)} keeps; only its steward's runs write it. The "
                                                        "owner may hand it over (`handover`), or this work can read it instead")
        found = self._bundle_problems({workstream: entry, **{w: e for w, e in self.project.workstream_state().in_force.items() if w != workstream}})
        mine = [f for f in found if f"({workstream})" in f]
        if mine:
            code = "bundle.path" if "(bundle.path)" in mine[0] else "bundle.overlap"
            raise EngineError(code, mine[0].removesuffix(f" ({code})") + "; give it a directory of its own (`workstream set --path`)")

    def bind(self, run_id: str, role: str, paths: list[str], note: str) -> dict[str, Any]:
        """Bind a role of the run's recipe to project documents (owner-approved, their words in ``note``). A role's
        earlier name binds the role it became (§5.1; Decision 0213 Q5), and the result says so (``was``)."""
        was = None
        try:
            ref = str(self.project.store.run(run_id).first_data().get("recipe") or "")
            known = self.project.recipe(ref).recipe.role(role) is not None
        except (EngineError, StoreError):  # expected: the run's own check below names an unknown run or recipe
            known = True
        if not known:
            cur = self.project.role_aliases(ref.split("@", 1)[0]).require(role, f"binding {role!r}")
            if cur != role:
                was, role = role, cur
        from .locks import project_lock

        def locked(ctx: RunContext) -> dict[str, Any]:
            with project_lock(self.project.baton):  # one view of the project's records (§8.6; Decision 0238)
                return bind(ctx, role, paths, note, recorded_by=self.director.actor)

        out = self._mutate(run_id, locked)
        if was is not None:
            out["was"] = was
        return out

    def _add_people_question(self, out: dict[str, Any], recipe: Any) -> None:
        """A recipe with steps for a person, and the policy does not say who does them yet: the Director asks once (Decision 0174)."""
        from .routing import person_steps

        steps = person_steps(recipe)
        if not steps or self._person_steps() is not None:
            return
        out["people"] = {
            "steps": steps,
            "default": "owner",
            "ask": "Some parts of this work are for a person. Will you be the one doing them?",
            "next": "on yes (the default): `policy set --person-steps owner --note \"<owner's words>\"`; if someone else will: "
                    "`policy set --person-steps \"<their name>\" --note \"<owner's words>\"`. It is kept for the project; "
                    "the owner keeps every decision either way",
        }

    def _add_web_advice(self, out: dict[str, Any], recipe: Any) -> None:
        """A recipe the owner is about to run has web steps no worker here can do: say how to get one (§13.4)."""
        from .routing import web_advice

        try:
            adv = web_advice(recipe, self.project.profiles())
        except EngineError:  # expected: advice is optional; a recipe that does not load is reported elsewhere
            return
        if adv is not None:
            out["web_advice"] = adv

    def _start_from_plan(self, ref: str, recipe: str | None, inputs: dict[str, Any] | None, title: str | None, note: str = "") -> dict[str, Any]:
        """``start --from-plan <part>``: a part of a process plan, started as its framing run recorded it (§11.6; Decision 0066)."""
        from . import frame as framing

        if recipe or inputs or title:
            raise EngineError("start.from_plan_alone", "--from-plan starts the part's recorded proposal; give no recipe, --inputs or --title with it")
        paths: list[Path] = [self.project.baton / "baton.lock"]
        ctx, res = framing.start_from_plan(self, ref, paths, note)
        fctx = self._ctx(res["framing"])
        fr_before = next(e.seq for e in reversed(fctx.log.events()) if e.type == "framing_started_later") - 1
        leases = self._leases(ctx)
        leases.ensure()
        out: dict[str, Any] = {"run_id": ctx.run_id, "from_plan": res}
        self._after(ctx, leases, 0, out, paths)  # publishes the plan, or holds this run on its conflict (Decision 0072)
        self._add_web_advice(out, ctx.recipe.recipe)
        self._add_people_question(out, ctx.recipe.recipe)
        # One checkpoint holds the framing run's record, the new run, the plan and anything vendored.
        from . import docs

        docs.write_records(fctx)
        plan_file = self.project.root / res["plan"]
        extra = [p for p in paths if p != plan_file] + [ctx.run_dir] + ([plan_file] if plan_file.is_file() else [])
        cp = self._checkpoint(fctx, [e for e in fctx.log.events() if e.seq > fr_before], extra)
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        out.update(self.status(ctx.run_id))
        return out

    def board(self, *, needs_me: bool = False) -> dict[str, Any]:
        """Every non-terminal run (§8.9): position, running and queued work, pending decisions, lease holder.

        ``needs_me`` keeps only runs with a pending owner decision.
        """
        from . import locks

        runs: list[dict[str, Any]] = []
        for rid in self.project.store.run_ids():
            try:
                st = self.status(rid, with_news=False)  # the board's own `news` covers every run
            except (EngineError, StoreError) as e:
                runs.append({"run_id": rid, "error": str(e), "code": getattr(e, "code", "store.error")})
                continue
            if st["state"] != "active" or (needs_me and not st["needs_owner"]):
                continue
            runs.append({
                "run_id": rid, "title": st["title"], "recipe": st["recipe"], "level": st["level"],
                **({"workstream": st["workstream"]} if "workstream" in st else {}),
                **({"ratings": st["ratings"]} if "ratings" in st else {}),
                "position": _position(st), "groups": {g: i["summary"] for g, i in st["groups"].items()},
                "ready": st["ready"], "stale": [s["step_path"] for s in st["stale"]],
                "running": [{k: r.get(k) for k in ("step_path", "attempt", "profile", "dispatch_id", "deadline")}
                            | ({"alive": r["liveness"].get("supervisor_alive"), "overdue": r["liveness"].get("overdue")} if r.get("liveness") else {})
                            for r in st["running"]],
                "queued": st["queued"], "pending_decisions": st["pending_decisions"], "needs_owner": st["needs_owner"],
                "lease": st["lease"],
                **({"waiting": [{k: w.get(k) for k in ("step_path", "waits_for", "deadline", "last_checked", "failed_checks")} for w in st["waiting"]]}
                   if st.get("waiting") else {}),
                **({"waiting_on_binding": st["waiting_on_binding"]} if st.get("waiting_on_binding") else {}),
                **({"waiting_on_item": st["waiting_on_item"]} if st.get("waiting_on_item") else {}),
                **({"waiting_on_lease": st["waiting_on_lease"]} if st.get("waiting_on_lease") else {}),
                **({"grants": [{k: g[k] for k in ("bundle", "holder", "since", "last_activity", "writer", "stalled")} for g in st["grants"]]}
                   if st.get("grants") else {}),
                **({"output_held": st["output_held"]} if st.get("output_held") else {}),
                # a standing record whose producer is done but handed nothing on holds completion (§8.7)
                **({"handoff_missing": stuck} if (stuck := [m for m in st.get("handoff_missing") or []
                                                            if m["state"] in ("passed", "imported", "skipped")]) else {}),
                **({"open_questions": st["open_questions"]} if st.get("open_questions") else {}),
                **({"upstream_changes": st["upstream_changes"]} if st.get("upstream_changes") else {}),
                **({"policy_outdated": True} if st.get("policy_outdated") else {}),
            })
        holder = locks.workspace_holder(self.project.baton)
        ws = {"holder": {k: holder.get(k) for k in ("run_id", "step_path", "dispatch_id", "attempt") if k in holder} if holder else None,
              "queued": len(locks.read_queue(self.project.baton))}
        from .backlog import shown_waiting
        from .sme import incidents

        open_inc = [{k: i.get(k) for k in ("id", "run", "step_path", "attempt", "class", "code", "message")}
                    for i in incidents(self.project.store.project_log().events()).values() if i["status"] == "open"]
        any_waiting = any(r.get("waiting") for r in runs)
        return {"runs": runs, "workspace": ws, "incidents": open_inc, "needs_owner": any(r.get("needs_owner") for r in runs),
                **({"waits_notice": self._schedule_state()["notice"]} if any_waiting and self._schedule_state()["notice"] else {}),
                **self._news(), **shown_waiting(self.project.store), **self._policy_notice()}

    def status(self, run_id: str, *, with_news: bool = True) -> dict[str, Any]:
        from . import gitops, locks, supervisor

        ctx = self._ctx(run_id)
        events = ctx.log.events()
        rs = ctx.log.state()
        started = events[0].data
        view = view_of(ctx)
        steps: dict[str, Any] = {}
        group_info: dict[str, Any] = {}
        for node in ctx.recipe.recipe.steps:
            if isinstance(node, Group):
                info = groups.describe(view, node, node.id)
                group_info[node.id] = {**info, "summary": groups.summary_line(info, node)}
                steps[node.id] = {"state": info["state"], "group": True}
            else:
                st = rs.step(node.id)
                steps[node.id] = {"state": st.state, "attempt": st.attempt}
                if verdicts.verdict_gates(node):
                    found = verdicts.checks(events, node.id)
                    if found:
                        steps[node.id]["checks"] = found  # the three answers, per verdict gate (§13.1)
                    for gi in reviews.settle_gate_indices(node):
                        spath = reviews.settle_path(node.id, node, gi)
                        if spath in rs.steps:
                            steps[spath] = {"state": rs.steps[spath].state, "attempt": rs.steps[spath].attempt, "review_of": node.id}
                for gi in reviews.review_gate_indices(node):
                    rpath = reviews.review_path(node.id, node, gi)
                    if rpath in rs.steps:
                        steps[rpath] = {"state": rs.steps[rpath].state, "attempt": rs.steps[rpath].attempt, "review_of": node.id}
        latest: dict[str, Any] = {}
        for e in events:
            if e.type == "findings_recorded":
                latest[e.data.get("line")] = e
        findings = []
        for ln, e in sorted(latest.items(), key=lambda kv: kv[1].seq):
            now_open = [f["id"] for f in reviews.effective(events, e) if f.get("status") == "open"]
            entry = {"line": ln, "step_path": e.step_path, "attempt": e.attempt, "open": now_open,
                     "blocking": [i for i in e.data.get("blocking") or [] if i in now_open], "partial": bool(e.data.get("partial"))}
            late = [f["id"] for f in reviews.effective(events, e) if f.get("status") == "late"]
            if late:
                entry["late"] = late  # missed until a late round: on record, sending nothing back (§9.2)
            if now_open or late or entry["partial"]:
                findings.append(entry)
        def deps_now(p: str) -> bool:
            # A ready step whose dependencies are no longer met (a re-triage brought an
            # upstream step back, or one is being re-triaged) waits; dispatch refuses it.
            loc = groups.locate(ctx.recipe, p)
            return loc is None or view.deps_met(loc.node, loc.frame)

        ready = [p for p, st in sorted(rs.steps.items(), key=lambda kv: kv[1].last_seq)
                 if (st.state == "ready" and view.live_reason(p) is None and deps_now(p)) or (st.state == "stale" and stale_runnable(ctx, p, view) is None)]
        stale = []
        for p, st in sorted(rs.steps.items()):
            if st.state == "stale" and (view.live_reason(p, dispatch=False) is None):
                ev = ctx.record().last("step_stale", p)
                why = stale_runnable(ctx, p, view)
                stale.append({"step_path": p, "cause": ev.data.get("cause") if ev else None, "revised": ev.data.get("revised") if ev else None,
                              "runnable": why is None, **({"waiting": why} if why else {"options": ["dispatch (re-run)", "decide confirm"]})})
        running = []
        for path, st in sorted(rs.steps.items()):
            if st.state in ("dispatched", "running"):
                disp = _last_data(events, "dispatched", path, st.attempt)
                adir = ctx.attempt_dir(path, st.attempt)
                item = {
                    "step_path": path, "attempt": st.attempt,
                    "profile": disp.get("profile"), "adapter": disp.get("adapter"), "dispatch_id": disp.get("dispatch_id"),
                    "packet": str(adir / "packet"), "result": str(adir / "result"), "deadline": disp.get("deadline"),
                }
                if disp.get("adapter") != "manual" and disp.get("dispatch_id"):
                    item["liveness"] = supervisor.liveness(self.project.baton, disp["dispatch_id"]).as_dict()
                if disp.get("adapter") == "manual":
                    item["request_id"] = self._person_request_id(ctx, path, st.attempt)  # a person's step is a request (Decision 0170)
                running.append(item)
        from . import waits

        waiting_steps = waits.describe(ctx, self.project.baton)  # not `waiting`: that name holds steps waiting on a binding below
        lease = locks.current(events)
        now = ctx.log.clock()
        lease_info = None
        if lease is not None:
            lease_info = {
                "director_id": lease.director_id, "harness": lease.harness, "host": lease.host, "branch": lease.branch,
                "expires_at": lease.expires_at, "expired": lease.expired(now),
                "yours": lease.held_by(self.director, self.project.branch()),
            }
        pending = self._pending(ctx)
        from . import publish

        drifted = {(x["step_path"], x["artifact"]): x for x in publish.drift(events, self.project.root)}
        deliverables = []
        for (sp, art), t in sorted(publish.tracked(events).items()):
            if t.path is None:
                continue
            x = drifted.get((sp, art))
            deliverables.append({"step_path": sp, "artifact": art, "path": t.path, "sha256": t.expected,
                                 "revisions": len(t.revisions), **({"drift": {"current_sha256": x["current_sha256"]}} if x else {})})
        project_inputs: dict[str, Any] = {}
        if ctx.recipe.recipe.project_inputs:  # only for a recipe that declares roles, so other status output is unchanged
            from . import documents

            roles, waiting = project_inputs_status(ctx, ready)
            if waiting:  # another process hands on a role of that name: a hint to propose, never a binding (Decision 0196, Q10)
                from .handoff import producer_hints

                own = self._run_workstream(run_id, events[0].data)
                hints = {h["role"]: h["from"] for h in producer_hints(self.project, ctx.recipe, {w["role"] for w in roles if w.get("bound")},
                                                                     workstream=own["id"], active=ctx.record().records_active())}
                waiting = [{**w, **({"producers": hints[w["role"]]} if w["role"] in hints else {})} for w in waiting]
            project_inputs = {"project_inputs": roles, "waiting_on_binding": waiting,
                              "upstream_changes": documents.upstream_changes(self.project.store, run_id, events)}
            if ctx.recipe.recipe.continuing:  # what the run still owes the next (§8.7)
                from . import handoff

                active = ctx.log.state().state == "active"
                project_inputs["handoff_missing"] = handoff.missing(ctx) if active else []
                if active and (w := handoff.waiting(ctx)):  # a producing step behind another run's role lease (§8.9)
                    project_inputs["waiting_on_lease"] = w
                if active and (holds := handoff.open_holds(events)):  # updates held to merge another run's newer version (§8.9)
                    project_inputs["output_held"] = holds
                if active and (held := handoff.held_leases(events)):
                    project_inputs["role_leases"] = [{"role": r, "step": e.step_path, "since": e.ts} for r, e in sorted(held.items())]
                    if any(e.data.get("grant") for e in held.values()) and (grants := self._grants_of(run_id)):
                        project_inputs["grants"] = grants  # the bundles this run writes, and whether its writer stalled (§8.9)
        from . import file_locks

        lock_rows = file_locks.status(events, self.project.root)
        from . import acceptance

        drafts = acceptance.view(ctx) if ctx.recipe.recipe.deferred_outputs() else []
        from . import item_changes

        on_item = item_changes.waiting(ctx, item_changes.changes(self.project, ctx)) if any(p["kind"] == "backlog_item" for p in pending) else []
        return {
            "run_id": run_id,
            **project_inputs,
            **({"waiting_on_item": on_item} if on_item else {}),  # steps held by an unanswered change of an item (§8.9)
            **({"drafts": drafts} if drafts else {}),  # records handed on only once accepted (§10.4; Decision 0238)
            **({"locks": lock_rows} if lock_rows else {}),  # only when a gate locked files, so other status output is unchanged
            "deliverables": deliverables,
            "drift": [x for x in drifted.values()],
            "possibly_stale": publish.possibly_stale_flags(events),
            "title": started.get("title"),
            "recipe": started.get("recipe"),
            "state": rs.state,
            "level": ctx.record().level(),
            **({"ratings": tailoring.ordered(ctx.recipe.recipe.complexity, ctx.record().ratings())}
               if tailoring.is_multi(ctx.recipe.recipe.complexity) else {}),
            "steps": steps,
            "groups": group_info,
            "findings": findings,
            "ready": ready,
            "stale": stale,
            "running": running,
            "waiting": waiting_steps,
            **({"waits_notice": self._schedule_state()["notice"]} if waiting_steps and self._schedule_state()["notice"] else {}),
            "queued": self._queued_for(run_id),
            "pending_decisions": pending,
            "needs_owner": bool(pending),
            **(self._news(run_id) if with_news else {}),
            **({"open_questions": oq} if (oq := self._open_questions(ctx)) else {}),  # only when any, so other status output is unchanged
            "lease": lease_info,
            **({"adoption": started["adoption"], "awaiting_baseline": awaiting_baseline(events)} if started.get("adoption") else {}),
            "last_checkpoint": gitops.last_checkpoint(self.project.root, run_id),
            "last_seq": rs.last_seq,
            **self._policy_notice(),
            **self._policy_outdated(events),
            **self._workstream_of(run_id, started),
        }

    def _workstream_of(self, run_id: str, started: dict[str, Any]) -> dict[str, Any]:
        """``workstream {id, name}`` for a run of a named workstream (criterion 9), after any naming; nothing for an
        implicit one, which is never shown (Decision 0211), so other status output is unchanged."""
        own = self._run_workstream(run_id, started)
        return {} if own["implicit"] else {"workstream": {"id": own["id"], "name": own.get("name")}}

    def _open_questions(self, ctx: RunContext) -> list[dict[str, Any]]:
        """The run's open questions (Decision 0184): ``[{step_path, attempt, questions}]``, only while it is active."""
        from .questions import open_questions

        if ctx.log.state().state != "active":
            return []
        from .interactions import open_questions_id

        return [{"step_path": o["step_path"], "attempt": o["attempt"], "request_id": open_questions_id(ctx, o), "questions": o["questions"]}
                for o in open_questions(ctx.recipe, ctx.log.events())]

    def _policy_outdated(self, events: list[Any]) -> dict[str, Any]:
        """``policy_outdated`` when the run is under an earlier policy than the one in force (§13.7; Decision 0151)."""
        from . import policy

        pinned = policy.pinned(events)
        if pinned is None:
            return {}
        current = self.project.policy_state().sha256
        if pinned == current:
            return {}
        return {"policy_outdated": {"pinned": pinned, "current": current,
                                    "message": "this work started under an earlier project policy; a re-triage applies the current one"}}

    def _policy_notice(self) -> dict[str, Any]:
        """``policy`` for ``status`` and ``board`` only while the owner has a policy to confirm (0151, 0153)."""
        notice = self.project.policy_state().notice()
        ws = self.project.workstream_state().notice()  # a hand edit of the workstreams waits on the owner too (Decision 0208, Q1)
        return {**({"policy": notice} if notice is not None else {}), **({"workstreams": ws} if ws is not None else {})}

    def _routing(self, ctx: RunContext, step_path: str) -> Any:
        from .routing import PreferencesError, eligible_workers, load_preferences

        node = node_for(ctx.recipe, step_path)
        if not isinstance(node, Step):
            raise EngineError("engine.unknown_step", f"{step_path} is not a runnable step of {ctx.recipe.recipe.ref}")
        if node.program is not None:
            return program_routing(ctx.recipe, node, step_path, self.project.home), None
        try:
            prefs = load_preferences(self.project.baton, self.project.home)
        except PreferencesError as e:
            raise EngineError("configuration.preferences", str(e)) from e
        loc = groups.locate(ctx.recipe, step_path)
        sources: dict[str, tuple[str, bool | None]] = {}  # each step it must be independent of: (its step path, own?)
        if node.independence is not None and loc is not None:
            split = reviews.split_review(step_path)
            parent = reviews.review_target(node)
            for from_step in node.independence.steps:  # one or several (Decision 0200, item 10)
                if split is not None and parent is not None and from_step == parent[0].id:
                    sources[from_step] = (split[0], True)  # the reviewed step's attempt under review
                elif from_step == node.id:
                    sources[from_step] = (step_path, None)
                elif loc.frame is not None and from_step not in {c.id for c in loc.frame.group.steps}:
                    sources[from_step] = (from_step, None)  # a top-level ancestor of the enclosing group (Decision 0164)
                else:
                    sources[from_step] = (groups.child_path(loc.frame, from_step), None)
        events = ctx.log.events()
        waiver = reviews.pending_waiver(events, step_path, "independence") if node.independence is not None else None
        return eligible_workers(
            node, step_path, self._current_profiles(), ctx.recipe.vocab, events=events, preferences=prefs, sources=sources,
            independence_waiver=waiver.data.get("decision_id") if waiver is not None else None,
            person_steps=self._person_steps(), put_back=self._put_back(ctx.recipe.vocab.tiers),
        ), waiver

    # -- what Baton learns about models (§6.4; Decisions 0176, 0179, 0182) --------

    def _assessment_settings(self) -> Any:
        from . import prefs
        from .models import AssessmentSettings
        from .routing import PreferencesError

        try:
            return prefs.load(self.project.home).assessment
        except PreferencesError as e:  # expected: routing refuses the file itself, which says so; trials stay off
            diag.note("assessment.settings_unreadable", "engine:Api._assessment_settings", error=str(e))
            return AssessmentSettings()

    def _track_models(self) -> dict[str, Any]:
        from . import assessment

        try:
            return assessment.load_models(self.project.home)
        except assessment.AssessmentError as e:  # expected: an unreadable record gives no standing; `workers status` says so
            diag.note("assessment.record_invalid", "engine:Api._track_models", error=str(e))
            return {}

    def _put_back(self, tiers: list[str]) -> dict[str, list[str]]:
        """Profiles whose route was put back, with the tiers (Decision 0182, item 2)."""
        from . import assessment

        models = self._track_models()
        if not models:
            return {}
        settings = self._assessment_settings()
        out = {}
        for name, p in self._current_profiles().items():
            back = assessment.put_back_tiers(models, p, settings, tiers)
            if back:
                out[name] = back
        return out

    def _choose_trial(self, ctx: RunContext, node: Any, step_path: str, worker: str, routing: Any, dispatch_id: str) -> dict[str, Any] | None:
        """A candidate to try this step on in place of ``worker``, its estimate reserved; ``None`` for an ordinary dispatch (0179)."""
        from . import assessment
        from .routing import cost_label

        settings = self._assessment_settings()
        if not settings.trials or not isinstance(node, Step):
            return None
        events = ctx.log.events()
        already = any(e.type == "worker_selected" and e.step_path == step_path and (e.data or {}).get("trial") for e in events)
        profiles = self._current_profiles()
        home = self.project.home
        try:
            avail = assessment.available(home, settings)
        except assessment.AssessmentError as e:  # expected: an unreadable spend file reserves nothing, so no paid trial
            diag.note("assessment.spend_invalid", "engine:Api._choose_trial", error=str(e))
            avail = 0.0
        name, _why = assessment.trial_candidate(node, step_path, worker, routing.names(), profiles, settings, self._track_models(),
                                                available_usd=avail, already_tried=already, level=ctx.record().ratings())
        if name is None:
            return None
        p = profiles[name]
        est = assessment.estimate_usd(p) or 0.0
        if not assessment.reserve(home, dispatch_id, est, settings, kind="trial", profile=name, run=ctx.run_id, step_path=step_path):
            return None  # another dispatch took what was left
        cost = cost_label(p)
        message = (f"{step_path} is being tried on {name} ({cost}), a cheaper model than {worker}, to learn whether it does this kind "
                   f"of step well. If its result fails a check, {worker} does the step again, and the try does not count against "
                   "the step's attempts.")
        return {"profile": name, "_profile": p, "tier": assessment.tier_of(node.requires), "estimate_usd": est, "cost": cost, "message": message}

    # -- shadow attempts (§8.7; Decisions 0176 items 4 and 6, 0179 items 4-6, 0182 item 1) ----------

    def _plan_shadow(self, ctx: RunContext, node: Any, step_path: str, primary: str, routing: Any, *, effort: str,
                     deadline: str) -> dict[str, Any] | None:
        """A candidate to shadow this strong step, its estimate reserved and its own packet built (before the primary's
        attempt is recorded, while the step is ready); ``None`` for no shadow. Never raises: a shadow never stops a dispatch."""
        import secrets

        from . import assessment

        settings = self._assessment_settings()
        if not settings.shadows or not isinstance(node, Step):
            return None
        sid = None
        try:
            events = ctx.log.events()
            already = any(e.type == "shadow_dispatched" and e.step_path == step_path for e in events)
            profiles = self._current_profiles()
            home = self.project.home
            name, _why = assessment.shadow_candidate(node, step_path, primary, routing.names(), profiles, settings, self._track_models(),
                                                     available_usd=assessment.available(home, settings), already=already,
                                                     level=ctx.record().ratings())
            if name is None:
                return None
            p = profiles[name]
            est = assessment.estimate_usd(p) or 0.0
            sid = f"s_{secrets.token_hex(4)}"
            if not assessment.reserve(home, sid, est, settings, kind="shadow", profile=name, run=ctx.run_id, step_path=step_path):
                return None
            sdir = home / "shadows" / ctx.run_id / sid
            built = build_packet(ctx, step_path, name, p, deadline=deadline, effort=effort, into=sdir)
            return {"id": sid, "profile": name, "_profile": p, "estimate_usd": est, "dir": sdir, "built": built, "effort": effort, "deadline": deadline}
        except Exception as e:  # noqa: BLE001 - a shadow is optional: whatever stops it, the primary dispatch goes on
            diag.note("assessment.shadow_not_planned", "engine:Api._plan_shadow", error=f"{type(e).__name__}: {e}", step_path=step_path)
            if sid is not None:
                self._drop_shadow({"id": sid, "dir": self.project.home / "shadows" / ctx.run_id / sid})
            return None

    def _drop_shadow(self, shadow: dict[str, Any] | None) -> None:
        if shadow is None:
            return
        from . import assessment

        try:
            assessment.release(self.project.home, shadow["id"])
        except assessment.AssessmentError as e:  # expected: an unreadable spend file; nothing was reserved to release
            diag.note("assessment.spend_invalid", "engine:Api._drop_shadow", error=str(e))
        remove_tree(Path(shadow["dir"]))

    def _launch_shadow(self, ctx: RunContext, shadow: dict[str, Any] | None, node: Any, mode: str, step_path: str, primary: Any,
                       out: dict[str, Any]) -> None:
        """Start the shadow attempt beside the primary: its own dispatch id, packet, scratch workspace and supervisor.
        Recorded as ``shadow_dispatched``; its end as ``shadow_result``. A failure here leaves the primary as it is."""
        if shadow is None:
            return
        from . import adapters, supervisor
        from .packet import task_digest
        from .profiles import build_env

        sid, name, prof, sdir, built = shadow["id"], shadow["profile"], shadow["_profile"], Path(shadow["dir"]), shadow["built"]
        n = primary.attempt
        try:
            adp = adapters.get(prof.adapter)
            workspace = None
            if mode == "read":
                workspace = sdir / "workspace"
                scratch_copy(self.project.root, workspace)
            env = build_env(prof, home=self.project.home, packet_dir=built.dir, result_dir=built.result_dir, workspace=workspace,
                            config_home_var=adp.config_home_var, resolve=adp.needs_executable)
            tools = self._tool_plan(prof, node.requires, mode)
            level = self._reasoning_plan(prof, node.requires, mode, ctx, step_path)
            argv = adapter_argv(adp, prof, built, workspace, mode, tools, level)
            if argv is None:
                raise EngineError("assessment.shadow_manual", f"{name} has no process to run")
            if env.resolved is not None:
                argv = [env.resolved.executable, *argv[1:]]
            log_path = self.project.home / "logs" / ctx.run_id / step_path / f"attempt-{n}.shadow-{sid}.log"
            offered = runner_tools_for(prof, node)
            if offered:
                argv += ["--transcript", str(log_path.with_suffix(".transcript.json"))]
                if "search" in offered and prof.search_via() not in (None, "provider"):
                    argv += self._declared_search_env(env)
            data = {"shadow_id": sid, **identity_record(name, prof), "packet_sha256": built.sha256, "task_sha256": task_digest(built.manifest),
                    "primary_task_sha256": task_digest(primary.manifest), "estimate_usd": shadow["estimate_usd"], "deadline": shadow["deadline"],
                    **({"reasoning": level.describe()} if level is not None else {})}
            ctx.log.append("shadow_dispatched", actor="runtime", step_path=step_path, attempt=n, data=data)
            band_s = self.project.config.effort.seconds(shadow["effort"])
            spec = {
                "root": str(self.project.root), "home": str(self.project.home), "director": self.director.id,
                "run_id": ctx.run_id, "step_path": step_path, "attempt": n, "dispatch_id": sid,
                "worker": name, "adapter": adp.name, "argv": argv, "env": env.env, "secret_names": env.secrets,
                "cwd": str(workspace or sdir), "log_path": str(log_path), "deadline": shadow["deadline"], "band_s": band_s,
                "effort": shadow["effort"], "extend_once": False, "check_tree": False,
                "shadow": {"id": sid, "dir": str(sdir), "packet_sha256": built.sha256},
            }
            proc = supervisor.spawn(spec, log_path.with_suffix(".supervisor.log"))
            if supervisor.await_start(self.project.baton, sid, proc) is None:
                raise EngineError("assessment.shadow_not_started", "its supervisor did not start")
            out["shadow"] = {"candidate": name, "shadow_id": sid}
        except Exception as e:  # noqa: BLE001 - a shadow never stops or changes the primary dispatch
            diag.note("assessment.shadow_not_started", "engine:Api._launch_shadow", error=f"{type(e).__name__}: {e}", step_path=step_path)
            if any(ev.type == "shadow_dispatched" and (ev.data or {}).get("shadow_id") == sid for ev in ctx.log.events()):
                ctx.log.append("shadow_result", actor="runtime", step_path=step_path, attempt=n,
                               data={"shadow_id": sid, "profile": name, "model_id": prof.model_id, "passed": False, "counted": False,
                                     "reasons": [f"the shadow attempt did not start: {redact_text(str(e))}"]})
            self._drop_shadow(shadow)

    def shadow_complete(self, spec: dict[str, Any], child: ChildResult) -> dict[str, Any] | None:
        """The supervisor's end of a shadow attempt: grade it by the step's schema and script gates, in a scratch copy, and
        record ``shadow_result``. It is never the step's result, never feeds a later step and spends no attempt."""
        from . import assessment

        sh = spec["shadow"]
        sid, sdir = sh["id"], Path(sh["dir"])
        run_id, path, n = spec["run_id"], spec["step_path"], spec["attempt"]
        with self._run_lock(run_id):
            ctx = self._ctx(run_id)
            events = ctx.log.events()
            if any(e.type == "shadow_result" and (e.data or {}).get("shadow_id") == sid for e in events):
                return None
            disp = next((e for e in events if e.type == "shadow_dispatched" and (e.data or {}).get("shadow_id") == sid), None)
            node = node_for(ctx.recipe, path)
            if disp is None or not isinstance(node, Step):
                return None
            before = ctx.log.state().last_seq
            grade = self._grade_shadow(ctx, node, path, sdir, sh["packet_sha256"], child)
            cost = assessment.usage_cost(sdir)
            try:
                assessment.reconcile(self.project.home, sid, cost)
            except assessment.AssessmentError as e:  # expected: an unreadable spend file; the estimate stands
                diag.note("assessment.spend_invalid", "engine:Api.shadow_complete", error=str(e))
            data = {"shadow_id": sid, "profile": disp.data.get("profile"), "model_id": disp.data.get("model_id"), **grade,
                    "seconds": child.duration_s, **({"cost_usd": cost} if cost is not None else {})}
            ctx.log.append("shadow_result", actor=f"worker:{disp.data.get('profile')}", step_path=path, attempt=n, data=data)
            self._finish_records(ctx, before, {})
        remove_tree(sdir)
        return data

    def _grade_shadow(self, ctx: RunContext, node: Step, path: str, sdir: Path, packet_sha: str, child: ChildResult) -> dict[str, Any]:
        """``{passed, counted, reasons, gates}``: the shadow's own schema and blocking script gates (0176 item 4, 0179 item 6)."""
        if child.timed_out:
            return {"passed": False, "counted": False, "reasons": ["it did not finish in time"], "gates": []}
        rdir = sdir / "result"
        if not (rdir / "result.json").is_file():
            return {"passed": False, "counted": False, "reasons": ["it ended without a result"], "gates": []}
        sub = read_result(ctx, node, rdir, sdir / "packet", packet_sha)
        if sub.status == "blocked" and not sub.problems:
            return {"passed": False, "counted": False, "reasons": ["it asked the owner a question"], "gates": []}
        problems = list(sub.problems)
        if sub.status == "failed" and not problems:
            problems.append(f"it reported failure: {sub.notes}" if sub.notes else "it reported failure")
        gates = [{"gate": "schema", "passed": not sub.problems}]
        if not problems:
            record = ctx.record()
            level, unbound, active = record.ratings(), record.unbound_roles(), record.records_active()
            scratch = sdir / "gates"
            for i, g in enumerate(node.gates):
                if not isinstance(g, ScriptGate) or g.advisory or not gate_included(g, level, unbound, active):
                    continue
                if not scratch.exists():
                    scratch_copy(self.project.root, scratch)
                res = run_script_gate(ctx, g, path, root=scratch)
                infra = res.configuration_error
                if not res.passed and not res.data.get("timed_out") and not infra:
                    sha = res.data.get("output_sha256")
                    cls = classify.classify_gate(res.data.get("exit_code"), ctx.log.cas.read(sha) if sha else b"")
                    infra = cls is not None and cls["class"] != "subject"
                gates.append({"gate": i, "type": "script", "passed": res.passed, "reasons": res.reasons[:3]})
                if infra:
                    return {"passed": False, "counted": False, "reasons": ["a gate could not run here", *res.reasons[:3]], "gates": gates}
                if not res.passed:
                    problems += res.reasons[:3]
                    break
        return {"passed": not problems, "counted": True, "reasons": problems[:10], "gates": gates}

    def _record_shadow(self, ctx: RunContext, path: str, n: int, events: list[Any], settings: Any) -> list[str]:
        """Write a shadow's evidence once it and its primary have both ended (0182, item 1); notices when standing changed."""
        from . import assessment

        res = next((e for e in events if e.type == "shadow_result" and e.step_path == path and e.attempt == n), None)
        disp = next((e for e in events if e.type == "shadow_dispatched" and e.step_path == path and e.attempt == n), None)
        if res is None or disp is None:
            return []
        mine = [e for e in events if e.step_path == path and e.attempt == n]
        failed_gates = any(e.type == "result_rejected" or (e.type == "gate_failed" and not (e.data or {}).get("advisory")
                           and (e.data or {}).get("type") in ("schema", "script", "provenance")) for e in mine)
        ended = failed_gates or ctx.log.state().step(path).attempt > n or any(
            e.type in ("step_passed", "step_escalated", "attempt_orphaned", "step_timed_out", "human_gate_opened", "trial_failed") for e in mine) \
            or any(e.type == "step_ready" and (e.data or {}).get("review_of") == path and (e.data or {}).get("attempt") == n for e in events)
        if not ended:
            return []  # graded when the primary ends too, so the order cannot change the grade
        passed, counted = assessment.shadow_outcome(res.data, failed_gates)
        name = disp.data.get("profile")
        p = self._current_profiles().get(name)
        if p is None or assessment.route_key(p) is None or p.model_id != disp.data.get("model_id"):
            return []  # the profile now names another model: its evidence is not this one's (0179, item 5)
        node = node_for(ctx.recipe, path)
        from .routing import needed_capabilities

        outcome = {"id": f"{ctx.run_id}:{path}:{n}:shadow", "kind": "shadow", "tier": "strong", "passed": passed, "counted": counted,
                   "capabilities": needed_capabilities(node.requires, node.workspace) if isinstance(node, Step) else [],
                   "run": ctx.run_id, "step_path": path, "attempt": n, **({"cost_usd": res.data["cost_usd"]} if "cost_usd" in res.data else {}),
                   **_level_passed(disp.data)}
        if not counted and res.data.get("passed") is False and res.data.get("counted", True):
            outcome["reasons"] = ["the primary failed the same gates"]
        try:
            change = assessment.record_outcome(self.project.home, name, p, outcome, settings=settings)
        except assessment.AssessmentError as e:  # expected: an unreadable record; nothing else depends on it
            diag.note("assessment.record_invalid", "engine:Api._record_shadow", error=str(e))
            return []
        if change is None:
            return []
        ctx.log.append("model_standing_changed", step_path=path, data={"profile": name, "model_id": p.model_id, **change})
        return [standing_notice(name, change)]

    def _learn(self, ctx: RunContext, new: list[Any]) -> list[str]:
        """Add what the new events show to the track record; reconcile trial reservations. Returns notices for the owner.

        Repeated intake records once (outcome ids). Platform and configuration failures are not evidence (0179).
        """
        from . import assessment

        ends = ("step_passed", "trial_failed", "gate_failed", "result_rejected", "step_escalated", "attempt_orphaned", "step_timed_out",
                "shadow_result", "human_gate_opened")
        touched = {(e.step_path, e.attempt) for e in new if e.type in ends and e.step_path and e.attempt}
        touched |= {(e.data["review_of"], e.data["attempt"]) for e in new
                    if e.type == "step_ready" and (e.data or {}).get("review_of") and (e.data or {}).get("attempt")}
        if not touched:
            return []
        touched = sorted(touched)
        events = ctx.log.events()
        settings = self._assessment_settings()
        profiles = None
        notices: list[str] = []
        for path, n in touched:
            notices += self._record_shadow(ctx, path, n, events, settings)
            sel = next((e for e in reversed(events) if e.type == "worker_selected" and e.step_path == path and e.attempt == n), None)
            if sel is None:
                continue
            mine = [e for e in events if e.step_path == path and e.attempt == n]
            types = {e.type for e in mine}
            disp = _last_data(events, "dispatched", path, n)
            trial = bool(sel.data.get("trial"))
            if trial and types & {"step_passed", "trial_failed", "step_escalated", "attempt_orphaned"}:
                try:
                    assessment.reconcile(self.project.home, disp.get("dispatch_id") or "", assessment.usage_cost(ctx.attempt_dir(path, n)))
                except assessment.AssessmentError as e:  # expected: an unreadable spend file; the estimate stands
                    diag.note("assessment.spend_invalid", "engine:Api._learn", error=str(e))
            infra = any(e.type == "failure_classified" and (e.data or {}).get("class") != "subject" for e in mine)
            passed: bool | None = None
            counted = True
            if "step_passed" in types:
                passed = True
            elif trial and "trial_failed" in types:
                tf = next(e for e in mine if e.type == "trial_failed")
                passed, counted = False, bool(tf.data.get("counts", True))
            elif not trial and not infra and any(e.type in ("result_rejected",) or (e.type == "gate_failed" and not (e.data or {}).get("advisory")) for e in mine):
                passed = False
            elif trial and not infra and any(e.type == "gate_failed" and (e.data or {}).get("type") == "workspace" for e in mine):
                passed = False
            if passed is None:
                continue
            if profiles is None:
                profiles = self._current_profiles()
            name = sel.data.get("profile")
            p = profiles.get(name)
            node = node_for(ctx.recipe, path)
            if p is None or not isinstance(node, Step) or node.requires is None:
                continue
            from .routing import needed_capabilities

            kind = "trial" if trial else "step"
            outcome = {"id": f"{ctx.run_id}:{path}:{n}:{kind}", "kind": kind, "tier": assessment.tier_of(node.requires), "passed": passed,
                       "counted": counted, "capabilities": needed_capabilities(node.requires, node.workspace),
                       "run": ctx.run_id, "step_path": path, "attempt": n, **_level_passed(disp)}
            cost = assessment.usage_cost(ctx.attempt_dir(path, n))
            if cost is not None:
                outcome["cost_usd"] = cost
            try:
                change = assessment.record_outcome(self.project.home, name, p, outcome, settings=settings, harness_version=disp.get("harness_version"))
            except assessment.AssessmentError as e:  # expected: an unreadable record; the step's own outcome is unaffected
                diag.note("assessment.record_invalid", "engine:Api._learn", error=str(e))
                continue
            if change is None:
                continue
            ctx.log.append("model_standing_changed", step_path=path, data={"profile": name, "model_id": p.model_id, **change})
            notices.append(standing_notice(name, change))
        return notices

    def _person_steps(self) -> str | None:
        """Who the policy in force says does person steps (Decision 0174), or ``None`` when not yet asked."""
        from . import policy

        try:
            return policy.person_steps(self.project.policy_state().in_force)
        except EngineError:  # expected: no project configuration; nobody is named
            return None

    def eligible(self, run_id: str, step_path: str) -> dict[str, Any]:
        """Ordered eligible profiles with reasons, and every exclusion (§8.4).

        A ready step with none escalates (``no_eligible_worker``); the owner's
        ``decide <step> retry`` readies it again once a worker exists.
        """
        ctx = self._ctx(run_id)
        result, _w = self._routing(ctx, step_path)
        node = node_for(ctx.recipe, step_path)
        self._show_reasoning(result.eligible, getattr(node, "requires", None), getattr(node, "workspace", "none"), ctx, step_path)
        wake = self._step_wake(ctx, step_path, result.eligible)
        out: dict[str, Any] = {"run_id": run_id, **result.as_dict(), "wake": wake}
        if result.eligible or ctx.log.state().step(step_path).state != "ready":
            out["escalated"] = False
            return out

        def body(c: RunContext) -> dict[str, Any]:
            escalate_no_worker(c, step_path, result.excluded, actor=self.director.actor)
            return {"run_id": run_id, **result.as_dict(), "wake": wake, "escalated": True}

        return self._mutate(run_id, body)

    def _step_wake(self, ctx: RunContext, step_path: str, eligible: list[dict[str, Any]]) -> dict[str, Any]:
        """Would anything wake the Director when this step ends waiting on the owner (§8.7, decision 0059)?

        No notice when every eligible worker is a person (decision 0060): the
        Director hands the result in with ``submit``, so nothing ends unseen.
        """
        from . import supervisor

        cfg = self.project.config.effort
        seconds = None
        if not eligible or any(e.get("adapter") != "manual" for e in eligible):
            effort, _src = resolve_effort(ctx, node_for(ctx.recipe, step_path), cfg, step_path)
            seconds = cfg.seconds(effort)
        return supervisor.wake_info(self.project, seconds, cfg.extend_once, director=self.director.id)

    def dispatch(self, run_id: str, step_path: str, worker: str, *, guidance: str | None = None, wait: bool = False) -> dict[str, Any]:
        """Build the packet and hand it to the worker's adapter (§8.7).

        The worker must be in the step's eligible set (§8.4). Manual workers
        then ``submit``. Process workers (API models, harness CLIs, commands)
        run under a detached supervisor: this call returns once the worker has
        started, with the dispatch id and deadline; the supervisor runs intake
        when it ends. ``wait=True`` then blocks until that is recorded.

        A write-mode step needs the workspace lock (§8.9): while another
        dispatch holds the working tree, or others are already waiting, the
        request is queued (``queued: true``, with the holder and position) and
        started later by whatever releases the lock.
        """
        out = self._dispatch(run_id, step_path, worker, guidance=guidance, wait=wait)
        if out.get("queued"):
            for r in self.start_queued():  # the tree may be free with entries ahead of this one
                if r["queue_id"] == out["queue_id"]:
                    out["started_from_queue"] = r
        return out

    def _dispatch(
        self, run_id: str, step_path: str, worker: str, *, guidance: str | None = None, wait: bool = False,
        queue_entry: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        import secrets

        from . import adapters, locks, supervisor
        from .profiles import SetupError, build_env

        ctx0 = self._ctx(run_id)
        node0 = node_for(ctx0.recipe, step_path)
        program_info: dict[str, Any] | None = None
        if isinstance(node0, Step) and node0.program is not None:
            # A program step's one executor is its program (§5.9): no machine profile, no routing.
            from .adapters.program import PROFILE_PREFIX

            own = f"{PROFILE_PREFIX}{node0.program}"
            if worker != own:
                raise EngineError("routing.ineligible", f"{step_path} is done by its program: dispatch it to {own} (see `baton eligible {run_id} {step_path}`)")
            # Not ready here: building the environment says why, as a platform failure with an incident (Decision 0159, item 3);
            # a missing secret is refused as configuration when the environment is constructed.
            routing, waiver = self._routing(ctx0, step_path)
            routing.excluded = []
            profile, program_info = self._program_profile(ctx0, node0, step_path, worker)
        else:
            profiles = self.project.profiles()
            if worker not in profiles:
                raise EngineError("configuration.unknown_profile", f"no worker profile {worker!r} on this machine (known: {', '.join(sorted(profiles)) or 'none'})")
            profile = profiles[worker]
            if profile.isolation != "none":
                raise EngineError("configuration.isolation_unsupported", f"{worker}: isolation {profile.isolation!r} is not supported by this runtime yet; use none")
            routing, waiver = self._routing(ctx0, step_path)
            if worker not in routing.names():
                why = "; ".join(routing.reasons_for(worker)) or "not eligible"
                raise EngineError("routing.ineligible", f"{worker} is not eligible for {step_path}: {why} (see `baton eligible {run_id} {step_path}`)")
        adapter = adapters.get(profile.adapter)

        def body(ctx: RunContext) -> dict[str, Any]:
            dispatch_id = f"d_{secrets.token_hex(4)}"
            n_next = ctx.log.state().step(step_path).attempt + 1
            node = node_for(ctx.recipe, step_path)
            mode = getattr(node, "workspace", "none")
            from . import item_changes

            for w in item_changes.waiting(ctx, item_changes.changes(self.project, ctx)):
                if w["step_path"] == step_path:
                    raise EngineError("item.waiting", f"{step_path} waits: the owner changed {', '.join(w['items'])} after this work began on it; "
                                                      f"ask whether to use the change (`baton decide {run_id} {w['items'][0]} use|keep`)")
            waiting = self._role_leases(ctx, step_path)
            if waiting:
                return waiting
            from . import acceptance, locks

            if ctx.recipe.recipe.deferred_outputs():
                with locks.project_lock(self.project.baton):  # before the writer can change it (§8.9; Decision 0238 Q4)
                    acceptance.protect(ctx, step_path, n_next)
            if mode != "write":
                return _start(ctx, dispatch_id, n_next, node, mode, False)
            st = ctx.log.state().step(step_path)
            view = view_of(ctx)
            why = (view.live_reason(step_path) if st.state == "ready" else
                   stale_runnable(ctx, step_path, view) if st.state == "stale" else f"{step_path} is {st.state}, not ready")
            if why:
                raise EngineError("packet.not_ready", why)
            baton = self.project.baton
            with locks.project_lock(baton):
                holder = locks.workspace_holder(baton)
                queue = locks.read_queue(baton)
                if queue_entry is None and (holder is not None or queue):
                    return self._enqueue(ctx, step_path, worker, guidance, holder, queue)
                if holder is not None and not (queue_entry is not None and holder.get("reserved") == queue_entry["queue_id"]):
                    raise EngineError("workspace.busy", f"the working tree is held by {_holder_text(holder)}")
                locks.take_workspace(baton, {
                    "dispatch_id": dispatch_id, "run_id": ctx.run_id, "step_path": step_path, "attempt": n_next,
                    "manual": adapter.name == "manual", "director": self.director.id, "since": supervisor.fmt(ctx.log.clock()),
                })
            try:
                out = _start(ctx, dispatch_id, n_next, node, mode, True)
            except BaseException:
                with locks.project_lock(baton):
                    locks.release_workspace(baton, dispatch_id=dispatch_id)
                raise
            if out.get("outcome") == "escalated":  # the supervisor never came up
                with locks.project_lock(baton):
                    locks.release_workspace(baton, dispatch_id=dispatch_id)
            elif out.get("supervisor_pid"):
                with locks.project_lock(baton):
                    locks.update_workspace(baton, "dispatch_id", dispatch_id, supervisor_pid=out["supervisor_pid"])
            return out

        def _start(ctx: RunContext, dispatch_id: str, n_next: int, node: Any, mode: str, locked: bool) -> dict[str, Any]:
            wkr, prof, adp = worker, profile, adapter
            trial = self._choose_trial(ctx, node, step_path, worker, routing, dispatch_id) if program_info is None else None
            if trial is not None:  # tried on a cheaper model; the Director's choice is the fallback (Decision 0179, item 1)
                wkr, prof = trial["profile"], trial["_profile"]
                adp = adapters.get(prof.adapter)
            adir = ctx.attempt_dir(step_path, n_next)
            workspace = self.project.root if mode != "none" else None
            env = None
            try:
                adp.check_profile(prof)
                if adp.name != "manual":
                    env = build_env(
                        prof, home=self.project.home, packet_dir=adir / "packet", result_dir=adir / "result",
                        workspace=workspace, config_home_var=adp.config_home_var, resolve=adp.needs_executable,
                    )
            except SetupError as e:
                if e.failure_class == "platform":
                    # Nothing was dispatched; the step stays ready and the incident says why (§12.3).
                    inc = self._open_incident({"run": ctx.run_id, "step_path": step_path, "attempt": None, "class": "platform",
                                               "code": e.code.split(".")[-1], "message": redact_text(str(e)), "worker": wkr})
                    raise EngineError(e.code, f"{e} (platform incident {inc} opened)") from e
                raise EngineError(e.code, str(e)) from e
            if env is not None:
                self._observed_fact(wkr, env.resolved)
            effort, effort_source = resolve_effort(ctx, node, self.project.config.effort, step_path)
            band_s = self.project.config.effort.seconds(effort)
            deadline = supervisor.fmt(ctx.log.clock() + timedelta(seconds=band_s))
            extra: dict[str, Any] = {"auth_mode": prof.auth.mode, "workspace_mode": mode, "effort": effort, "deadline": deadline}
            if waiver is not None:
                # One waiver covers one dispatch (§9.3), whichever worker is chosen.
                extra.update(waiver_seq=waiver.seq, independence_waived=waiver.data.get("decision_id"))
            if effort_source != "step":
                extra["effort_source"] = effort_source
            if env is not None:
                extra["env"] = env.describe()
            if program_info is not None:
                extra["program"] = program_info  # what ran: program, lock, runtime, environment (criterion 7)
            tools = self._tool_plan(prof, getattr(node, "requires", None), mode)
            if tools is not None:
                extra["tools"] = tools.describe()
                version = self._harness_version(prof, env)
                if version:
                    extra["harness_version"] = version
            level = self._reasoning_plan(prof, getattr(node, "requires", None), mode, ctx, step_path)
            if level is not None:
                extra["reasoning"] = level.describe()
            offered = runner_tools_for(prof, node)
            search_argv: list[str] = []
            if offered:
                extra["tools"] = {"runner": offered, "limit": getattr(node, "tool_calls", None) or DEFAULT_TOOL_CALLS,
                                  **({"search": prof.search_via()} if "search" in offered else {})}
                if "search" in offered and prof.search_via() not in (None, "provider") and env is not None:
                    search_argv = self._declared_search_env(env)
                    extra["env"] = env.describe()
            shadow = None
            if trial is None and program_info is None:
                shadow = self._plan_shadow(ctx, node, step_path, wkr, routing, effort=effort, deadline=deadline)
            trial_data = None
            if trial is not None:
                trial_data = {"trial": True, "fallback": worker, "tier": trial["tier"], "estimate_usd": trial["estimate_usd"]}
                extra["trial"] = {"fallback": worker, "tier": trial["tier"], "estimate_usd": trial["estimate_usd"], "reservation": dispatch_id}
            try:
                built = begin_attempt(
                    ctx, step_path, wkr, prof, actor=self.director.actor, dispatch_id=dispatch_id, adapter=adp.name,
                    guidance=guidance, preflight=lambda b: adp.preflight(prof, b.dir), dispatch_data=extra,
                    deadline=deadline, effort=effort, excluded=[{"profile": x["profile"], "reasons": list(x["reasons"])} for x in routing.excluded],
                    selected_extra=trial_data,
                )
            except BaseException:
                if trial is not None:
                    from . import assessment

                    assessment.release(self.project.home, dispatch_id)
                self._drop_shadow(shadow)
                raise
            if queue_entry is not None:
                ctx.log.append("dispatch_dequeued", step_path=step_path, data={"queue_id": queue_entry["queue_id"], "started": True, "dispatch_id": dispatch_id})
            out: dict[str, Any] = {
                "run_id": ctx.run_id, "step_path": step_path, "attempt": built.attempt, "dispatch_id": dispatch_id,
                "worker": wkr, "adapter": adp.name, "packet_sha256": built.sha256,
                "packet": str(built.dir), "result": str(built.result_dir),
                "effort": effort, "deadline": deadline,
                "handoff": adp.handoff(prof, built.dir, built.result_dir),
                "warnings": [],
            }
            if locked:
                out["workspace_lock"] = True
            if trial is not None:
                out["trial"] = {"candidate": wkr, "fallback": worker, "cost": trial["cost"], "message": trial["message"]}
            argv = adapter_argv(adp, prof, built, workspace, mode, tools, level)
            if argv is None or env is None:
                self._launch_shadow(ctx, shadow, node, mode, step_path, built, out)
                return out  # a person does the work (no supervisor, no timeout); the Director submits
            if env.resolved is not None:
                argv = [env.resolved.executable, *argv[1:]]
            log_path = self.project.home / "logs" / ctx.run_id / step_path / f"attempt-{built.attempt}.log"
            if offered:
                # The tool loop's messages stay on this machine, beside the attempt's log: they hold whole files.
                argv += ["--transcript", str(log_path.with_suffix(".transcript.json")), *search_argv]
            # read / none steps may not change the tree; CLI flags cannot confine
            # writes to result/, so the runtime compares before and after (§6.3).
            # The runtime's own run and project records are excluded: they change
            # while the worker runs.
            check_tree = getattr(adp, "touches_files", False) and mode != "write"
            rel_baton = self.project.baton.resolve().relative_to(self.project.root.resolve()).as_posix()
            spec = {
                "root": str(self.project.root), "home": str(self.project.home), "director": self.director.id,
                "run_id": ctx.run_id, "step_path": step_path, "attempt": built.attempt, "dispatch_id": dispatch_id,
                "worker": wkr, "adapter": adp.name, "argv": argv, "env": env.env, "secret_names": env.secrets,
                "cwd": str(workspace or built.dir.parent), "log_path": str(log_path),
                "deadline": deadline, "band_s": band_s, "effort": effort, "extend_once": self.project.config.effort.extend_once,
                "check_tree": check_tree, "exclude": [f"{rel_baton}/runs", f"{rel_baton}/project"],
            }
            proc = supervisor.spawn(spec, log_path.with_suffix(".supervisor.log"))
            marker = supervisor.await_start(self.project.baton, dispatch_id, proc)
            if marker is None:
                # The supervisor never came up: nothing is running this attempt.
                ctx.log.append("attempt_orphaned", step_path=step_path, attempt=built.attempt, data={"supervisor": "did not start"})
                cls = {"class": "platform", "code": "supervisor_failed", "message": f"the supervisor did not start (see {log_path.with_suffix('.supervisor.log')})"}
                ctx.log.append("failure_classified", step_path=step_path, attempt=built.attempt, data=cls)
                reasons = [f"platform failure (supervisor_failed): {cls['message']}"]
                ctx.log.append("step_escalated", step_path=step_path, attempt=built.attempt, data={"reason": "platform", "code": "supervisor_failed", "reasons": reasons})
                out.update(_outcome_dict(Outcome(step_path, built.attempt, "escalated", reasons)))
                self._drop_shadow(shadow)
                return out
            out["supervisor_pid"] = marker.get("supervisor_pid")
            out["worker_pid"] = marker.get("worker_pid")
            out["log"] = str(log_path)
            if supervisor.wake_path(self.project, self.director.id) is None:
                out["warnings"].append(
                    f"{supervisor.NO_WAKE_WARNING}; check with `baton status {ctx.run_id}` or `baton wait {ctx.run_id}`"
                )
            self._launch_shadow(ctx, shadow, node, mode, step_path, built, out)
            return out

        out = self._mutate(run_id, body)
        if out.get("queued"):
            if adapter.name != "manual" and supervisor.wake_path(self.project, self.director.id) is None:
                out.setdefault("warnings", []).append(f"{supervisor.NO_WAKE_WARNING}; check with `baton status {run_id}`")
            return out
        if wait and "outcome" not in out and out.get("supervisor_pid"):
            waited = self.wait(run_id, out["dispatch_id"])
            res = waited["results"][0] if waited["results"] else {}
            for k in ("outcome", "reasons", "ready", "run_completed", "pending_decisions", "needs_owner", "worker_exit"):
                if k in res or k in waited:
                    out[k] = res.get(k, waited.get(k))
        return out

    def _program_profile(self, ctx: RunContext, node: Step, step_path: str, worker: str) -> tuple[WorkerProfile, dict[str, Any]]:
        """The in-memory profile that runs a program step, its environment built first (Decision 0159, item 3).

        A missing uv or Python, or a failed build, is a platform failure:
        nothing is dispatched, the step stays ready, and an incident says why.
        """
        from . import program_env

        program = ctx.recipe.programs[node.program]  # type: ignore[index]
        try:
            env = program_env.ensure(program, self.project.home)
        except program_env.ProgramSetupError as e:
            inc = self._open_incident({"run": ctx.run_id, "step_path": step_path, "attempt": None, "class": "platform",
                                       "code": e.code.split(".")[-1], "message": redact_text(str(e)), "worker": worker})
            raise EngineError(e.code, f"{e} (platform incident {inc} opened)") from e
        return program_profile(program, env, wait=node.wait is not None), {
            "id": program.id, "sha256": program.sha256, "lock_sha256": program.lock_sha256,
            "runtime": program.spec.runtime.model_dump(exclude_none=True), **env.describe(),
            "reach": program.spec.reach.model_dump(),
        }

    # -- role leases (§8.9; serialize) ---------------------------------------

    def _role_leases(self, ctx: RunContext, step_path: str) -> dict[str, Any] | None:
        """Take the role leases a producing step needs; ``None`` to go on, else the answer for a step that waits."""
        from . import handoff, locks

        if not ctx.recipe.recipe.project_outputs or not (handoff.lease_roles(ctx.recipe.recipe, step_path) or handoff.grant_roles(ctx, step_path)):
            return None
        if ctx.log.state().step(step_path).state not in ("ready", "stale"):
            return None  # building the packet says why it cannot start
        with locks.project_lock(self.project.baton):
            blocked = handoff.acquire(ctx, step_path)
        if not blocked:
            return None
        text = "; ".join(f"run {b['run']} holds the lease on {b['role']!r} (step {b['step']})" for b in blocked)
        return {"run_id": ctx.run_id, "step_path": step_path, "waiting_on_lease": blocked,
                "warnings": [f"{step_path} waits: {text}. Dispatch it again when that run finishes, or the owner releases the lease "
                             f"(`baton release-lease <run> <role> --note ...`)."]}

    def release_lease(self, run_id: str, role: str, note: str) -> dict[str, Any]:
        """The owner releases a run's role lease (§8.9; Decision 0196, Q11). That run reconciles before it publishes."""
        from . import handoff

        def body(ctx: RunContext) -> dict[str, Any]:
            return handoff.release_by_owner(ctx, role, note, recorded_by=self.director.actor)

        return self._mutate(run_id, body)

    # -- the workspace queue (§8.9) -----------------------------------------

    def _enqueue(self, ctx: RunContext, step_path: str, worker: str, guidance: str | None, holder: dict[str, Any] | None, queue: list[dict[str, Any]]) -> dict[str, Any]:
        """Queue a write-mode dispatch behind the workspace holder (called under the project lock)."""
        import secrets

        from . import locks, supervisor

        if any(e.get("run_id") == ctx.run_id and e.get("step_path") == step_path for e in queue):
            raise EngineError("dispatch.already_queued", f"{step_path} of run {ctx.run_id} is already queued for the working tree (withdraw it with `baton cancel {ctx.run_id} {step_path}`)")
        entry = {
            "queue_id": f"q_{secrets.token_hex(4)}", "run_id": ctx.run_id, "step_path": step_path, "worker": worker,
            "director_id": self.director.id, "harness": self.director.harness, "queued_at": supervisor.fmt(ctx.log.clock()),
        }
        if guidance:
            entry["guidance"] = guidance
        queue.append(entry)
        locks.write_queue(self.project.baton, queue)
        held = {k: holder.get(k) for k in ("run_id", "step_path", "dispatch_id")} if holder and not holder.get("reserved") else None
        data: dict[str, Any] = {"queue_id": entry["queue_id"], "worker": worker, "position": len(queue), "holder": held}
        if guidance:
            data["guidance"] = guidance
        ctx.log.append("dispatch_queued", actor=self.director.actor, step_path=step_path, data=data)
        return {
            "run_id": ctx.run_id, "step_path": step_path, "queued": True, "queue_id": entry["queue_id"], "worker": worker,
            "position": len(queue), "holder": held, "warnings": [],
        }

    def start_queued(self) -> list[dict[str, Any]]:
        """Start queued write-mode dispatches while the working tree is free (§8.9).

        Called by whatever releases the workspace lock (the supervisor after
        intake, ``submit``, reconciliation, abandoning a run) and by a dispatch
        that queued. Each entry starts as the Director who queued it, with its
        packet built now; one that can no longer start is dropped, recorded and
        reported through the hooks (outcome ``not_started``).
        """
        from . import locks
        from .locks import Director

        baton = self.project.baton
        results: list[dict[str, Any]] = []
        while True:
            with locks.project_lock(baton):
                if locks.workspace_holder(baton) is not None:
                    break
                queue = locks.read_queue(baton)
                if not queue:
                    break
                entry = queue.pop(0)
                locks.write_queue(baton, queue)
                locks.take_workspace(baton, {"reserved": entry["queue_id"], "run_id": entry["run_id"], "step_path": entry["step_path"]})
            base = {"queue_id": entry["queue_id"], "run_id": entry["run_id"], "step_path": entry["step_path"]}
            api = Api(self.project, Director(entry.get("director_id") or self.director.id, entry.get("harness") or "cli", socket.gethostname()))
            try:
                out = api._dispatch(entry["run_id"], entry["step_path"], entry["worker"], guidance=entry.get("guidance"), queue_entry=entry)
                results.append({**base, "started": True, "dispatch_id": out.get("dispatch_id"), "outcome": out.get("outcome")})
            except (EngineError, HandoffError) as e:
                with locks.project_lock(baton):
                    locks.release_workspace(baton, reserved=entry["queue_id"])
                reason = str(e)
                self._drop_queued(entry, reason, getattr(e, "code", "handoff.missing_inputs"))
                results.append({**base, "started": False, "reason": reason})
        return results

    def _drop_queued(self, entry: dict[str, Any], reason: str, code: str, *, actor: str = "runtime", fire: bool = True) -> None:
        """Record that a queued dispatch will not start, and wake the Director."""
        from . import docs

        run_id, step_path = entry["run_id"], entry["step_path"]
        try:
            with self._run_lock(run_id):
                ctx = self._ctx(run_id)
                ctx.log.append("dispatch_dequeued", actor=actor, step_path=step_path,
                               data={"queue_id": entry["queue_id"], "started": False, "reason": reason, "code": code})
                docs.write_records(ctx)
        except (EngineError, StoreError) as e:
            diag.note("queue.dequeue_run_unreadable", "engine:Api._drop_queued", error=f"{type(e).__name__}: {e}", run=run_id, step_path=step_path)
            return  # the run is gone or unreadable: nothing to record it in
        if fire:
            self._fire_and_record(ctx, step_path, ctx.log.state().step(step_path).attempt or None, entry["queue_id"], outcome="not_started")  # type: ignore[arg-type]

    def _queued_for(self, run_id: str) -> list[dict[str, Any]]:
        from . import locks

        queue = locks.read_queue(self.project.baton)
        return [
            {"step_path": e["step_path"], "queue_id": e["queue_id"], "worker": e.get("worker"), "position": i + 1, "queued_at": e.get("queued_at")}
            for i, e in enumerate(queue) if e.get("run_id") == run_id
        ]

    def _release_workspace(self, *, dispatch_id: str | None = None, run_id: str | None = None) -> bool:
        from . import locks

        with locks.project_lock(self.project.baton):
            return locks.release_workspace(self.project.baton, dispatch_id=dispatch_id, run_id=run_id)

    def cancel(self, run_id: str, step_path: str) -> dict[str, Any]:
        """Withdraw a queued write-mode dispatch (§8.9)."""
        from . import locks

        def body(ctx: RunContext) -> dict[str, Any]:
            baton = self.project.baton
            with locks.project_lock(baton):
                queue = locks.read_queue(baton)
                entry = next((e for e in queue if e.get("run_id") == run_id and e.get("step_path") == step_path), None)
                if entry is None:
                    raise EngineError("cancel.not_queued", f"{step_path} of run {run_id} is not queued")
                locks.write_queue(baton, [e for e in queue if e is not entry])
            ctx.log.append("dispatch_dequeued", actor=self.director.actor, step_path=step_path,
                           data={"queue_id": entry["queue_id"], "started": False, "reason": "withdrawn by the Director", "code": "cancelled"})
            return {"run_id": run_id, "step_path": step_path, "queue_id": entry["queue_id"], "cancelled": True}

        return self._mutate(run_id, body, allow_closed=True)

    def _drop_run_entries(self, run_id: str, reason: str) -> None:
        """Remove a run's queued dispatches and its hold on the working tree (the run ended)."""
        from . import locks

        baton = self.project.baton
        with locks.project_lock(baton):
            queue = locks.read_queue(baton)
            mine = [e for e in queue if e.get("run_id") == run_id]
            if mine:
                locks.write_queue(baton, [e for e in queue if e.get("run_id") != run_id])
            locks.release_workspace(baton, run_id=run_id)
        for e in mine:
            self._drop_queued(e, reason, "run_ended", fire=False)

    # -- async: wait, reconcile, completion (§8.7) --------------------------

    def _process_attempts(self, ctx: RunContext, dispatch_id: str | None = None) -> list[tuple[str, int, dict[str, Any]]]:
        """``(step_path, attempt, dispatched data)`` for running attempts of process workers."""
        out = []
        events = ctx.log.events()
        for path, st in sorted(ctx.log.state().steps.items()):
            if st.state not in ("dispatched", "running"):
                continue
            d = _last_data(events, "dispatched", path, st.attempt)
            if d.get("adapter") == "manual" or not d.get("dispatch_id"):
                continue
            if dispatch_id is None or d["dispatch_id"] == dispatch_id:
                out.append((path, st.attempt, d))
        return out

    def wait(self, run_id: str, dispatch_id: str | None = None, timeout: float | None = None) -> dict[str, Any]:
        """Block until the dispatch (default: every running process attempt of the run) is recorded.

        Reconciles dead supervisors on the way (§10.3 step 3). Returns each
        attempt's outcome as recorded; ``timed_out`` when ``timeout`` passed first.
        """
        import time as _time

        from . import supervisor

        ctx = self._ctx(run_id)
        events = ctx.log.events()
        targets: list[tuple[str, int, str]] = []
        if dispatch_id is not None:
            for ev in events:
                if ev.type == "dispatched" and ev.data.get("dispatch_id") == dispatch_id:
                    targets.append((ev.step_path, ev.attempt, dispatch_id))
            if not targets:
                raise EngineError("wait.unknown_dispatch", f"run {run_id} has no dispatch {dispatch_id}")
        else:
            targets = [(p, n, d["dispatch_id"]) for p, n, d in self._process_attempts(ctx)]
        end = None if timeout is None else _time.monotonic() + timeout
        manual = []
        for path, n, did in targets:
            if _last_data(events, "dispatched", path, n).get("adapter") == "manual":
                manual.append(did)
        while True:
            self.reconcile(run_id)
            ctx = self._ctx(run_id)
            rs = ctx.log.state()
            pending = [
                (p, n, d) for p, n, d in targets
                if d not in manual and ((rs.step(p).state in ("dispatched", "running") and rs.step(p).attempt == n)
                                        or supervisor.read_marker(self.project.baton, d) is not None)
            ]
            if not pending or (end is not None and _time.monotonic() >= end):
                break
            _time.sleep(0.1)
        results = [self._attempt_result(ctx, p, n) | {"dispatch_id": d} for p, n, d in targets]
        pend = self._pending(ctx)
        return {
            "run_id": run_id, "results": results, "timed_out": bool(pending), "waiting_for_submit": manual,
            "pending_decisions": pend, "needs_owner": bool(pend), **self._news(run_id),
        }

    def _attempt_result(self, ctx: RunContext, step_path: str, n: int) -> dict[str, Any]:
        """What happened to one attempt, from the record."""
        record = ctx.record()
        st = ctx.log.state().step(step_path)
        mine = [e for e in ctx.log.events() if e.step_path == step_path and e.attempt == n]
        types = [e.type for e in mine]
        reasons: list[str] = []
        for e in mine:
            if e.type == "result_rejected" or (e.type == "gate_failed" and not e.data.get("advisory")):
                reasons += e.data.get("reasons") or []
            elif e.type == "step_escalated":
                reasons += [r for r in e.data.get("reasons") or [] if r not in reasons]
            elif e.type == "failure_classified" and not any(e.data.get("message", "") in r for r in reasons):
                reasons.append(f"{e.data.get('class')} failure ({e.data.get('code')}): {e.data.get('message')}")
        if st.attempt == n and st.state in ("dispatched", "running"):
            outcome = "running"
        elif st.attempt == n and st.state == "waiting":
            outcome = "waiting"
            from .waits import first_check_text

            started = record.last("wait_started", step_path, n)
            reasons = [f"{step_path} waits until {started.data.get('deadline')}: {first_check_text(started.data)}"] if started else []
        elif "step_passed" in types:
            outcome = _passed_outcome(ctx, next(e for e in reversed(mine) if e.type == "step_passed"))
        elif st.attempt == n and st.state == "verifying" and any(e.type == "step_ready" and e.data.get("review_of") == step_path and e.data.get("attempt") == n for e in ctx.log.events()):
            outcome = "needs_review"
            reasons = [f"{e.step_path} is ready for a reviewer" for e in ctx.log.events() if e.type == "step_ready" and e.data.get("review_of") == step_path and e.data.get("attempt") == n][-1:]
        elif st.attempt == n and st.state == "awaiting_human":
            outcome = "needs_human"
            opened = record.last("human_gate_opened", step_path, n)
            reasons = [opened.data.get("prompt", "")] if opened else []
        elif "step_escalated" in types:
            outcome = "escalated"
        elif "step_abandoned" in types or st.state == "abandoned":
            outcome = "abandoned"
        else:
            outcome = "retry"
        exit_ev = next((e for e in reversed(mine) if e.type in ("attempt_orphaned", "step_timed_out")), None)
        sub = next((e for e in reversed(mine) if e.type == "result_submitted" and "worker_exit" in e.data), None)
        out = {
            "step_path": step_path, "attempt": n, "outcome": outcome, "reasons": reasons,
            "ready": [p for p, s in ctx.log.state().steps.items() if s.state == "ready"],
            "run_completed": _completed(ctx),
        }
        if exit_ev is not None:
            out["worker_exit"] = exit_ev.data
        elif sub is not None:
            out["worker_exit"] = sub.data["worker_exit"]
        log = _last_data(ctx.log.events(), "dispatched", step_path, n)
        if log.get("adapter") not in (None, "manual") and "worker_exit" in out:
            out["worker_exit"] = {**out["worker_exit"], "log": str(self.project.home / "logs" / ctx.run_id / step_path / f"attempt-{n}.log")}
        return out

    #: How long past its (possibly extended) deadline an attempt whose marker cannot be read is left running:
    #: by then a live supervisor has stopped its worker and recorded the outcome (§8.7).
    UNREADABLE_GRACE = timedelta(minutes=5)

    def _unreadable_too_long(self, ctx: RunContext, path: str, n: int, d: dict[str, Any]) -> bool:
        """Whether an unreadable marker has outlived the attempt's deadline (the last ``deadline_extended``, else the
        dispatch's) by the grace: a supervisor that is alive would have finished by then, so it is judged as absent."""
        ext = _last_data(ctx.log.events(), "deadline_extended", path, n)
        deadline = ext.get("deadline") or d.get("deadline")
        if not deadline:
            return False
        from . import supervisor

        return ctx.log.clock() > supervisor.parse(deadline) + self.UNREADABLE_GRACE

    def reconcile(self, run_id: str) -> list[dict[str, Any]]:
        """Apply the running-marker table (§8.7) to the run's in-flight process attempts.

        Marker present and supervisor alive → left running (``overdue`` past the
        deadline). Supervisor dead with a result written → intake now. Dead with
        no result → ``attempt_orphaned``, classified ``platform`` /
        ``supervisor_died``, escalated. No marker for a running attempt is
        treated as a dead supervisor. A marker whose attempt is already recorded
        is removed. Hooks fire for every outcome recorded here.
        """
        from . import supervisor

        actions: list[dict[str, Any]] = []
        with self._run_lock(run_id):
            ctx = self._ctx(run_id)
            live = {d["dispatch_id"] for _p, _n, d in self._process_attempts(ctx)}
            for m in supervisor.markers(self.project.baton):
                if m.get("run_id") == run_id and m.get("dispatch_id") not in live and m.get("host") == socket.gethostname():
                    if not supervisor.pid_alive(m.get("supervisor_pid")):
                        supervisor.remove_marker(self.project.baton, m["dispatch_id"])
            if ctx.log.state().state != "active":
                self._release_finished_holder(ctx)
                return actions
            for path, n, d in self._process_attempts(ctx):
                did = d["dispatch_id"]
                lv = supervisor.liveness(self.project.baton, did)
                if lv.elsewhere:
                    actions.append({"step_path": path, "attempt": n, "dispatch_id": did, "action": "running_elsewhere", "host": lv.marker.get("host")})
                    continue
                if lv.supervisor_alive:
                    actions.append({"step_path": path, "attempt": n, "dispatch_id": did, "action": "running", "overdue": lv.overdue, "deadline": lv.marker.get("deadline")})
                    continue
                if lv.unreadable and not self._unreadable_too_long(ctx, path, n, d):
                    # There but not readable now: not judged on that; the next reconcile looks again (§8.7).
                    actions.append({"step_path": path, "attempt": n, "dispatch_id": did, "action": "running", "unreadable": True})
                    continue
                if lv.worker_alive:
                    supervisor.kill_tree_pid(lv.marker["worker_pid"])  # unsupervised: stop it before judging
                has_result = (ctx.attempt_dir(path, n) / "result" / "result.json").is_file()
                changes = self._reconcile_tree(did, d)
                before = ctx.log.state().last_seq
                first = self._first_check(ctx, path, n, changes, worker=str(d.get("profile")))
                if first is not None:
                    outcome = first
                    action = "wait_started"
                elif has_result:
                    outcome = submit(ctx, path, actor=f"worker:{d.get('profile')}", workspace_changes=changes)
                    action = "intake"
                else:
                    cls = classify.supervisor_died()
                    data: dict[str, Any] = {"supervisor": "dead", "marker": lv.marker is not None}
                    ctx.log.append("attempt_orphaned", step_path=path, attempt=n, data=data)
                    ctx.log.append("failure_classified", step_path=path, attempt=n, data=cls)
                    reasons = [f"platform failure (supervisor_died): {cls['message']}"]
                    esc: dict[str, Any] = {"reason": "platform", "code": "supervisor_died", "reasons": reasons}
                    if changes:
                        reasons += _workspace_reasons(path, changes)
                        esc["changed"] = changes
                    ctx.log.append("step_escalated", step_path=path, attempt=n, data=esc)
                    outcome = Outcome(path, n, "escalated", reasons)
                    action = "orphaned"
                actions.append({"step_path": path, "attempt": n, "dispatch_id": did, "action": action, "outcome": outcome.outcome})
                self._finish_records(ctx, before, {})
                self._release_workspace(dispatch_id=did)
                self._fire_and_record(ctx, path, n, did)
                supervisor.remove_marker(self.project.baton, did)
            self._release_finished_holder(ctx)
        self.start_queued()
        return actions

    # -- waiting steps (§8.7; Decisions 0154 item 5, 0165) --------------------

    def waits_check(self, run_id: str | None = None) -> dict[str, Any]:
        """Check every waiting step once (of one run, or the project) and exit (criterion 4).

        Past its deadline a step stops waiting and the owner decides. Otherwise its
        check runs in the foreground: met, the result is taken in, gated, recorded
        and the hooks fire, as the supervisor would; not met, only the last-checked
        time is kept; failed, or run while the project's files changed (Decision
        0220), the failure is counted and the third in a row escalates. Two checks
        never overlap: a second one returns ``busy``.
        """
        from . import waits

        with waits.check_lock(self.project.baton) as taken:
            if not taken:
                return {"busy": True, "checked": []}
            ids = [run_id] if run_id is not None else self.project.store.run_ids()
            checked: list[dict[str, Any]] = []
            for rid in ids:
                ctx = self._ctx(rid)
                if ctx.log.state().state != "active":
                    continue
                for path, st in sorted(ctx.log.state().steps.items()):
                    if st.state == "waiting":
                        checked.append(self._check_wait(rid, path, st.attempt))
            self.start_queued()
            return {"busy": False, "checked": checked}

    def _first_check(self, ctx: RunContext, path: str, n: int, changes: list[str], *, worker: str) -> Outcome | None:
        """Start the wait after a waiting step's first check, made at dispatch; None when there is no wait to start.

        Not met, the step waits. When the project's files changed while the check
        ran, its answer is thrown away, met or not, and counts as the first failed
        check (Decision 0220). A check that failed is an ordinary program failure (§8.8).
        """
        from . import supervisor, waits

        if not check_not_met(ctx, path, n) and not (changes and check_met(ctx, path, n)):
            return None
        if changes:
            result = ctx.attempt_dir(path, n) / "result"
            remove_tree(result)  # so `submit` never takes in the answer that was thrown away
            result.mkdir()
        outcome = start_wait(ctx, path, n, self.project.config.waits, actor=f"worker:{worker}", workspace_changes=changes)
        if changes:
            self._count_failed_check(ctx.run_id, path, n, supervisor.fmt(ctx.log.clock()), waits.files_changed(changes))
        return outcome

    def _count_failed_check(self, run_id: str, path: str, n: int, stamp: str, reason: str) -> int:
        """Count a check that gave no usable answer, outside the log (§8.8); returns how many there are in a row."""
        from . import waits

        baton = self.project.baton
        failures = int(waits.entry(baton, run_id, path, n).get("failures") or 0) + 1
        waits.update(baton, run_id, path, n, last_checked=stamp, failures=failures, last_failure=reason)
        diag.note("waits.check_failed", "engine:Api._count_failed_check", run=run_id, step_path=path, attempt=n, failures=failures, reason=reason)
        return failures

    def _check_wait(self, run_id: str, path: str, n: int) -> dict[str, Any]:
        from . import supervisor, waits

        ctx = self._ctx(run_id)
        started = ctx.record().last("wait_started", path, n)
        deadline = started.data.get("deadline") if started else None
        base: dict[str, Any] = {"run_id": run_id, "step_path": path, "attempt": n, "deadline": deadline}
        if deadline is None or ctx.log.clock() >= supervisor.parse(deadline):
            return base | self._end_wait(run_id, path, n, "expired", lambda c: expire_wait(c, path, n))
        tmp, child, failure, changes = self._run_check(ctx, path, n)
        worker = _last_data(ctx.log.events(), "dispatched", path, n).get("profile") or "program"
        baton = self.project.baton
        with self._run_lock(run_id):
            ctx = self._ctx(run_id)
            st = ctx.log.state().step(path)
            if ctx.log.state().state != "active" or st.state != "waiting" or st.attempt != n:
                remove_tree(tmp)
                return base | {"result": "moved_on", "state": st.state}  # handed in or decided meanwhile
            stamp = supervisor.fmt(ctx.log.clock())
            if changes:
                failure = waits.files_changed(changes, failure)  # its answer is not used, met or not (Decision 0220)
            met = failure is None and (tmp / "result.json").is_file()
            if failure is None and not met:
                remove_tree(tmp)
                waits.update(baton, run_id, path, n, last_checked=stamp, failures=0)
                diag.note("waits.not_met", "engine:Api._check_wait", run=run_id, step_path=path, attempt=n)  # routine: diagnostics only
                return base | {"result": "not_met", "last_checked": stamp}
            if failure is not None:
                remove_tree(tmp)
                failures = self._count_failed_check(run_id, path, n, stamp, failure)
                if failures < waits.FAILED_CHECKS_LIMIT:
                    return base | {"result": "check_failed", "failures": failures, "reasons": [failure]}

        def body(c: RunContext) -> Outcome:
            if not met:
                return checks_failed(c, path, n, waits.FAILED_CHECKS_LIMIT, str(failure), changes)
            c.log.append("wait_met", actor=f"worker:{worker}", step_path=path, attempt=n, data={"checked": supervisor.fmt(c.log.clock())})
            result = c.attempt_dir(path, n) / "result"
            remove_tree(result)
            tmp.rename(result)
            return submit(c, path, actor=f"worker:{worker}", worker_exit=child.as_dict() if child else None)

        return base | self._end_wait(run_id, path, n, "met" if met else "escalated", body)

    def _run_check(self, ctx: RunContext, path: str, n: int) -> tuple[Path, ChildResult | None, str | None, list[str]]:
        """Run a waiting step's check in the foreground, its step's effort band as its limit (§6.3).

        Returns the folder it wrote into, the child, why the check failed (None when it
        reported met or not met) and any change it made to the working tree.
        """
        from . import adapters, gitops, supervisor, program_env
        from .profiles import SetupError, build_env

        node = _step(ctx, path)
        disp = _last_data(ctx.log.events(), "dispatched", path, n)
        adir = ctx.attempt_dir(path, n)
        tmp = adir / "check"
        remove_tree(tmp)
        tmp.mkdir(parents=True)
        workspace = self.project.root if node.workspace != "none" else None
        try:
            program = ctx.recipe.programs[node.program]  # type: ignore[index]
            profile = program_profile(program, program_env.ensure(program, self.project.home), wait=True)
            env = build_env(profile, home=self.project.home, packet_dir=adir / "packet", result_dir=tmp, workspace=workspace,
                            config_home_var=None, resolve=False)
        except (program_env.ProgramSetupError, SetupError) as e:
            return tmp, None, f"the check could not start: {redact_text(str(e))}", []
        adapter = adapters.get("program")
        argv = adapter.command(profile, adir / "packet", tmp, workspace, node.workspace)
        assert argv is not None
        rel_baton = self.project.baton.resolve().relative_to(self.project.root.resolve()).as_posix()
        exclude = [f"{rel_baton}/runs", f"{rel_baton}/project"]
        before = gitops.tree_snapshot(self.project.root, exclude)
        band_s = self.project.config.effort.seconds(disp.get("effort") or "S")
        log_path = self.project.home / "logs" / ctx.run_id / path / f"attempt-{n}.check.log"
        child = supervisor.run_child(argv, env=env.env, cwd=adir, log_path=log_path, timeout_s=band_s)
        changes = gitops.tree_changes(before, gitops.tree_snapshot(self.project.root, exclude), self.project.root) if before is not None else []
        if child.timed_out:
            return tmp, child, f"the check ran over its time limit ({supervisor.duration_text(band_s)})", changes
        if (tmp / "result.json").is_file():
            try:
                res = json.loads((tmp / "result.json").read_text(encoding="utf-8"))
            except (OSError, ValueError) as e:
                return tmp, child, f"the check wrote an unreadable result ({type(e).__name__})", changes
            if res.get("status") != "completed":
                return tmp, child, str(res.get("notes") or "the check reported failure"), changes
            return tmp, child, None, changes
        if check_not_met(ctx, path, n, tmp):
            return tmp, child, None, changes
        cls = classify_exit(child, getattr(adapter, "failure_signals", None))
        return tmp, child, f"{cls['class']} failure ({cls['code']}): {cls['message']}", changes

    def _end_wait(self, run_id: str, path: str, n: int, result: str, body: Callable[[RunContext], Outcome]) -> dict[str, Any]:
        """Record how a wait ended under the run's lock, then records, incidents, checkpoint and hooks (as ``complete``)."""
        from . import docs, waits

        with self._run_lock(run_id):
            ctx = self._ctx(run_id)
            st = ctx.log.state().step(path)
            if ctx.log.state().state != "active" or st.state != "waiting" or st.attempt != n:
                return {"result": "moved_on", "state": st.state}
            before = ctx.log.state().last_seq
            outcome = body(ctx)
            if result == "met":
                observe_schema_gate(self.project, ctx, path, n)
            self._open_incidents(ctx, [e for e in ctx.log.events() if e.seq > before])
            docs.write_records(ctx)
        waits.forget(self.project.baton, run_id, path, n)
        did = _last_data(ctx.log.events(), "dispatched", path, n).get("dispatch_id") or ""
        self._fire_and_record(ctx, path, n, did, before=before)
        return {"result": result, **_outcome_dict(outcome)}

    def waits_schedule(self, *, install: bool = False, remove: bool = False) -> dict[str, Any]:
        """The scheduler entry that would run ``waits check`` here; installed or removed only when asked (criterion 6)."""
        from . import waits

        system = waits.platform_name()
        if remove:
            out = waits.remove(self.project.root, system)
            self._sched = None
            return {**out, "scheduled": self._schedule_state()["scheduled"]}
        seconds = waits.interval_seconds(self._wait_everies())
        out = waits.install(self.project.root, self.project.home, seconds, system) if install else waits.plan(self.project.root, self.project.home, seconds, system)
        self._sched = None
        state = self._schedule_state()
        return {**out, "installed": out.get("installed", False) if install else None, "scheduled": state["scheduled"], "current": state["installed"],
                "waiting": len(self._waiting_steps()), **({"notice": state["notice"]} if state["notice"] and not install else {})}

    def _schedule_state(self) -> dict[str, Any]:
        """Whether a scheduler entry checks waiting steps here (one look per call of the API, §8.7)."""
        from . import waits

        cached = self._sched
        if cached is None:
            system = waits.platform_name()
            state = waits.installed(self.project.root, system)
            cached = self._sched = {"platform": system, "installed": state, "scheduled": waits.is_scheduled(state, system),
                                    "notice": waits.notice(state, system)}
        return cached

    def _waiting_steps(self) -> list[dict[str, Any]]:
        """Every waiting step of every active run, with its run id."""
        from . import waits

        out = []
        for rid in self.project.store.run_ids():
            try:
                ctx = self._ctx(rid)
            except (EngineError, StoreError):  # expected: a broken run is reported by status and board
                continue
            if ctx.log.state().state == "active":
                out += [{"run_id": rid, **w} for w in waits.describe(ctx, self.project.baton)]
        return out

    def _wait_everies(self) -> list[str | None]:
        """``every`` of each waiting step; with none waiting, of every waiting step the vendored recipes declare."""
        waiting = self._waiting_steps()
        if waiting:
            return [w.get("every") for w in waiting]
        out: list[str | None] = []
        for ref in self.project.vendored():
            try:
                loaded = self.project.recipe(ref)
            except EngineError:  # expected: a recipe that does not load is reported by check
                continue
            out += [st.wait.every for st in _leaf_steps(loaded.recipe.steps) if st.wait is not None]
        return out

    def _add_wait_advice(self, out: dict[str, Any], loaded: Any) -> None:
        """A recipe with waiting steps: each wait's length (cut to waits.max, told now) and whether anything checks them here."""
        from .models import duration_seconds

        waits_cfg = self.project.config.waits
        steps = [st for st in _leaf_steps(loaded.recipe.steps) if st.wait is not None]
        if not steps:
            return
        items = []
        for st in steps:
            item: dict[str, Any] = {"step": st.id, "until": st.wait.until, "on_expire": st.wait.on_expire}
            if duration_seconds(st.wait.until) > waits_cfg.max_seconds():
                item["cut_to"] = str(waits_cfg.max)
                out.setdefault("warnings", []).append(
                    f"{st.id} may wait up to {st.wait.until}, longer than this project allows; it will wait at most {waits_cfg.max} (waits.max in project.yaml)")
            items.append(item)
        sched = self._schedule_state()
        out["waits"] = {"steps": items, "scheduled": sched["scheduled"], **({"notice": sched["notice"]} if sched["notice"] else {})}

    def _release_finished_holder(self, ctx: RunContext) -> None:
        """Release this run's hold on the working tree if its attempt is no longer in flight (e.g. a crashed ``submit``)."""
        from . import locks

        with locks.project_lock(self.project.baton):
            h = locks.workspace_holder(self.project.baton)
            if h is None or h.get("run_id") != ctx.run_id or h.get("reserved"):
                return
            st = ctx.log.state().step(h.get("step_path", ""))
            if ctx.log.state().state != "active" or st.attempt != h.get("attempt") or st.state not in ("dispatched", "running", "submitted", "verifying"):
                locks.release_workspace(self.project.baton, dispatch_id=h.get("dispatch_id"))

    def _reconcile_tree(self, dispatch_id: str, dispatched: dict[str, Any]) -> list[str]:
        from . import gitops, supervisor

        p = supervisor.tree_path(self.project.baton, dispatch_id)
        if dispatched.get("workspace_mode") == "write" or not p.is_file():
            return []
        try:
            raw = json.loads(p.read_text(encoding="utf-8"))
        except (OSError, ValueError) as e:
            diag.note("tool_evidence.tree_unreadable", "engine:Api._reconcile_tree", error=f"{type(e).__name__}: {e}", dispatch_id=dispatch_id)
            return []
        rel_baton = self.project.baton.resolve().relative_to(self.project.root.resolve()).as_posix()
        after = gitops.tree_snapshot(self.project.root, [f"{rel_baton}/runs", f"{rel_baton}/project"])
        return gitops.tree_changes(gitops.TreeSnapshot(raw.get("head"), raw.get("files") or {}), after, self.project.root)

    def _finish_records(self, ctx: RunContext, before: int, out: dict[str, Any]) -> None:
        """Records, lease release on completion and the checkpoint, without requiring the lease (runtime work)."""
        self._after(ctx, self._leases(ctx), before, out)

    def complete(
        self, run_id: str, step_path: str, attempt: int, dispatch_id: str, *, child: ChildResult,
        workspace_changes: list[str], adapter: str, worker: str,
    ) -> dict[str, Any] | None:
        """The supervisor's end of a dispatch: intake, records, checkpoint, hooks (§8.7).

        Returns None when the attempt was already recorded (e.g. reconciled by
        a Director who judged this supervisor dead).
        """
        from . import adapters, docs

        with self._run_lock(run_id):
            ctx = self._ctx(run_id)
            st = ctx.log.state().step(step_path)
            if ctx.log.state().state != "active" or st.state not in ("dispatched", "running") or st.attempt != attempt:
                # Someone recorded this attempt first (a reconcile that judged this supervisor dead, an abandon, a revoked
                # grant): say so, since a result written here is not taken in (§8.7, §8.9).
                if ctx.log.state().state == "active":
                    revoked_return(ctx, step_path, attempt)  # its edits kept, nothing accepted (bundle_recovered {cause: grant_revoked})
                diag.note("supervisor.late_completion", "engine:complete", run=run_id, step_path=step_path, attempt=attempt,
                          dispatch_id=dispatch_id, run_state=ctx.log.state().state, step_state=st.state, step_attempt=st.attempt,
                          result_written=(ctx.attempt_dir(step_path, attempt) / "result" / "result.json").is_file(),
                          exit_code=child.exit_code)
                return None
            before = ctx.log.state().last_seq
            signals = getattr(adapters.get(adapter), "failure_signals", None)
            denied = self._observe_tools(ctx, step_path, attempt, worker, child)
            no_result = not denied and not child.timed_out and not (ctx.attempt_dir(step_path, attempt) / "result" / "result.json").is_file()
            code = classify_exit(child, signals).get("code") if no_result else None
            if denied and not child.timed_out:
                outcome = self._capability_absent(ctx, step_path, attempt, child, denied, workspace_changes)
            elif code in ("quota_exhausted", "at_capacity"):
                outcome = self._route_unavailable(ctx, step_path, attempt, child, worker, workspace_changes, code)
            elif not child.timed_out and (first := self._first_check(ctx, step_path, attempt, workspace_changes, worker=worker)) is not None:
                outcome = first
            else:
                outcome = finish_child(ctx, step_path, attempt, child, actor=f"worker:{worker}", signals=signals, workspace_changes=workspace_changes)
                self._flag_rejected(ctx, step_path, attempt, worker)
            out = _outcome_dict(outcome)
            observe_schema_gate(self.project, ctx, step_path, attempt)
            # Before the hooks, so on_platform_failure can hand the incident to the platform expert (§12.3).
            self._open_incidents(ctx, [e for e in ctx.log.events() if e.seq > before])
            docs.write_records(ctx)  # so BATON_RECORD is current when the hooks run
        self._release_workspace(dispatch_id=dispatch_id)
        self._fire_and_record(ctx, step_path, attempt, dispatch_id, before=before)
        self.start_queued()
        return out

    def _observe_tools(self, ctx: RunContext, step_path: str, attempt: int, worker: str, child: ChildResult) -> list[str]:
        """Record what the event stream shows about the tools turned on for this attempt (0085).

        A successful call records ``verified``; a denial records ``absent``. A step
        that did not use a tool records nothing. Returns the denied capabilities.
        """
        from .tool_evidence import scan

        dispatched = _last_data(ctx.log.events(), "dispatched", step_path, attempt)
        on = (dispatched.get("tools") or {}).get("on") or []
        if not on:
            return []
        profiles = self.project.profiles()
        profile = profiles.get(worker)
        data = self._known_workers()
        if profile is None or data is None:
            return []
        tool_map = data.tool_map(profile.provider or profile.adapter)
        try:
            text = Path(child.log_path).read_text(encoding="utf-8", errors="replace")
        except OSError as e:
            diag.note("tool_evidence.log_unreadable", "engine:Api._observe_tools", error=f"{type(e).__name__}: {e}", log=str(child.log_path))
            return []
        denied = []
        for cap in on:
            t = tool_map.get(cap)
            if t is None:
                continue
            verdict, evidence = scan(text, t.evidence)
            if verdict is None:
                continue
            state = "verified" if verdict == "used" else "absent"
            observe_capability(self.project, worker, cap, state, evidence, run_id=ctx.run_id, step_path=step_path, attempt=attempt,
                               harness_version=dispatched.get("harness_version"))
            if state == "absent":
                denied.append(cap)
        return denied

    def _capability_absent(self, ctx: RunContext, step_path: str, attempt: int, child: ChildResult, denied: list[str],
                           workspace_changes: list[str] | None) -> Outcome:
        """The worker lacked a tool the step needs: discard the attempt, re-route without spending it (0086).

        With no eligible worker left, the step escalates at once (``no_eligible_worker``).
        """
        log = ctx.log
        message = f"the worker could not use {', '.join(denied)}; another worker is chosen and the attempt is not counted"
        log.append("attempt_orphaned", step_path=step_path, attempt=attempt, data={**child.as_dict(), "discarded": "capability_absent"})
        log.append("failure_classified", step_path=step_path, attempt=attempt,
                   data={"class": "platform", "code": "capability_absent", "message": message, "capabilities": denied})
        if workspace_changes:
            reasons = _workspace_reasons(step_path, workspace_changes)
            log.append("step_escalated", step_path=step_path, attempt=attempt, data={"reason": "workspace_modified", "changed": workspace_changes, "reasons": reasons})
            return Outcome(step_path, attempt, "escalated", reasons)
        log.append("step_ready", step_path=step_path, data={"retry_of": attempt, "not_counted": True, "after": "capability_absent"})
        routing, _w = self._routing(ctx, step_path)
        if not routing.eligible:
            return escalate_no_worker(ctx, step_path, routing.excluded, attempt=attempt)
        return Outcome(step_path, attempt, "retry", [message])

    def _route_unavailable(self, ctx: RunContext, step_path: str, attempt: int, child: ChildResult, worker: str,
                           workspace_changes: list[str] | None, code: str) -> Outcome:
        """The worker's route is out of quota (0114) or its model at capacity (0243): leave it out until the reset, or for
        a while, and re-route without spending the attempt."""
        from . import quota

        until = quota.record(self.project.home, worker, key=quota.QUOTA if code == "quota_exhausted" else quota.CAPACITY)
        log = ctx.log
        why = "has used up its quota" if code == "quota_exhausted" else "is left out: its model is at capacity"
        message = f"{worker} {why} (until {until.strftime('%Y-%m-%d %H:%M UTC')}); another worker is chosen and the attempt is not counted"
        log.append("attempt_orphaned", step_path=step_path, attempt=attempt, data={**child.as_dict(), "discarded": code})
        log.append("failure_classified", step_path=step_path, attempt=attempt,
                   data={"class": "platform", "code": code, "message": message, "profile": worker, "resets": until.isoformat()})
        if workspace_changes:
            reasons = _workspace_reasons(step_path, workspace_changes)
            log.append("step_escalated", step_path=step_path, attempt=attempt, data={"reason": "workspace_modified", "changed": workspace_changes, "reasons": reasons})
            return Outcome(step_path, attempt, "escalated", reasons)
        log.append("step_ready", step_path=step_path, data={"retry_of": attempt, "not_counted": True, "after": code})
        routing, _w = self._routing(ctx, step_path)
        if not routing.eligible:
            return escalate_no_worker(ctx, step_path, routing.excluded, attempt=attempt)
        return Outcome(step_path, attempt, "retry", [message])

    def _flag_rejected(self, ctx: RunContext, step_path: str, attempt: int, worker: str) -> None:
        """A harness that rejected a tool flag: those capabilities are absent until the data or the CLI changes (0085).

        The classification is ``platform``, so the usual incident opens and the platform SME is consulted on it.
        """
        cls = _last_data(ctx.log.events(), "failure_classified", step_path, attempt)
        if cls.get("code") != "harness_flag_rejected":
            return
        dispatched = _last_data(ctx.log.events(), "dispatched", step_path, attempt)
        profile, data = self.project.profiles().get(worker), self._known_workers()
        control = data.reasoning_of(profile.provider or profile.adapter, profile.model)[0] if data is not None and profile is not None else None
        if control is not None and re.search(rf"(?<![\w-]){re.escape(control.flag)}(?![\w-])", cls.get("message") or ""):
            return  # it refused the reasoning level's flag, which says nothing about its tools
        for cap in (dispatched.get("tools") or {}).get("on") or []:
            observe_capability(self.project, worker, cap, "absent", f"the CLI rejected its flag: {cls.get('message', '')}"[:300],
                               run_id=ctx.run_id, step_path=step_path, attempt=attempt, harness_version=dispatched.get("harness_version"))

    def overdue(self, run_id: str, step_path: str, attempt: int, dispatch_id: str, previous: str, deadline: str, effort: str | None) -> None:
        """An overdue worker got one more band: record it and fire the hook with outcome ``overdue``."""
        with self._run_lock(run_id):
            ctx = self._ctx(run_id)
            st = ctx.log.state().step(step_path)
            if st.state != "running" or st.attempt != attempt:
                return
            before = ctx.log.state().last_seq
            ctx.log.append(
                "deadline_extended", step_path=step_path, attempt=attempt,
                data={"dispatch_id": dispatch_id, "previous_deadline": previous, "deadline": deadline, "band": effort},
            )
        self._fire_and_record(ctx, step_path, attempt, dispatch_id, before=before, outcome="overdue")

    def _hook_info(self, ctx: RunContext, step_path: str, n: int, dispatch_id: str, outcome: str | None) -> dict[str, Any]:
        mine = [e for e in ctx.log.events() if e.step_path == step_path and e.attempt == n]
        types = {e.type for e in mine}
        cls_ev = next((e for e in reversed(mine) if e.type == "failure_classified"), None)
        esc = next((e for e in reversed(mine) if e.type == "step_escalated"), None)
        st = ctx.log.state().step(step_path)
        state = st.state if st.attempt == n else "ready"
        passed_ev = next((e for e in reversed(mine) if e.type == "step_passed"), None)
        judged = _passed_outcome(ctx, passed_ev) if passed_ev is not None else None
        if outcome is None:
            if state == "waiting":
                outcome = "waiting"  # the check found nothing yet; the step waits with no process (§8.7)
            elif esc is not None and esc.data.get("reason") == "wait_expired":
                outcome = "needs_human"
            elif esc is not None and esc.data.get("reason") == "wait_check_failed":
                outcome = "failed"
            elif judged == "iteration_limit":
                outcome = "needs_human"
            elif judged in ("next_iteration", "correction"):
                outcome = "gate_failed"
            elif "step_passed" in types:
                outcome = "passed"
            elif "step_timed_out" in types:
                outcome = "timed_out"
            elif "attempt_orphaned" in types:
                outcome = "failed"
            elif state == "verifying" and any(e.type == "step_ready" and e.data.get("review_of") == step_path and e.data.get("attempt") == n for e in ctx.log.events()):
                outcome = "needs_review"  # the Director dispatches a reviewer (§9.1)
            elif state == "awaiting_human" or (esc is not None and esc.data.get("reason") == "blocked"):
                outcome = "needs_human"
            elif esc is not None and esc.data.get("reason") in ("platform", "configuration", "unknown"):
                outcome = "failed"
            else:
                outcome = "gate_failed"
        record = ctx.run_dir / "docs" / f"{step_path}.md"
        from .sme import incident_for

        inc = incident_for(self.project.store.project_log().events(), ctx.run_id, step_path, n) if cls_ev is not None else None
        return {
            "incident": inc["id"] if inc else None,
            "run_id": ctx.run_id, "step_path": step_path, "attempt": n, "dispatch_id": dispatch_id, "outcome": outcome,
            "classification": cls_ev.data.get("class") if cls_ev is not None else None,
            "step_state": state,
            "needs_owner": (state in ("awaiting_human", "escalated") or judged == "iteration_limit" or self._review_needs_owner(ctx, step_path)) and outcome != "overdue",
            "record": str(record),
            "director": self._holder(ctx),
        }

    def _holder(self, ctx: RunContext) -> str:
        """The Director holding the run (its lease's last holder), else the caller: whose wake endpoint fires (§8.7)."""
        from .locks import current

        lease = current(ctx.log.events())
        return lease.director_id if lease is not None else self.director.id

    @staticmethod
    def _review_needs_owner(ctx: RunContext, step_path: str) -> bool:
        """After a review: whether the reviewed step now waits on the owner."""
        if reviews.split_review(step_path) is None:
            return False
        req = _review_request(ctx, step_path)
        return req is not None and ctx.log.state().step(req[0]).state in ("awaiting_human", "escalated")

    def _fire_and_record(self, ctx: RunContext, step_path: str, n: int, dispatch_id: str, *, before: int | None = None, outcome: str | None = None) -> None:
        """Fire hooks outside the run lock, then record them, write records and checkpoint."""
        from . import supervisor

        info = self._hook_info(ctx, step_path, n, dispatch_id, outcome)
        fired = supervisor.fire_hooks(self.project, info)
        with self._run_lock(ctx.run_id):
            ctx = self._ctx(ctx.run_id)
            start = ctx.log.state().last_seq if before is None else before
            for data in fired:
                ctx.log.append(
                    "completion_hook_fired" if data.get("ok") else "completion_hook_failed",
                    step_path=step_path, attempt=n, data=data,
                )
            if before is not None or fired:
                self._finish_records(ctx, start, {})

    # -- harness tools (§6.3, 0085) -----------------------------------------

    def _known_workers(self) -> Any:
        """The shipped known-workers data, or ``None`` when it cannot be read (a dispatch never fails for it)."""
        from . import known_workers, vocab

        try:
            return known_workers.load(vocab.load(vocab.DEFAULT))
        except known_workers.KnownWorkersError as e:
            diag.note("known_workers.load_failed", "engine:Api._known_workers", error=f"{type(e).__name__}: {e}")
            return None

    def _declared_search_env(self, env: Any) -> list[str]:
        """Put the declared search service's key in the child's environment (redacted like any secret); its argv.

        The provider and address go on the command line, not in the packet: they are this machine's, not the run's.
        """
        from . import resources
        from .profiles import SetupError, resolve_value

        backend = resources.declared_search(self.project.home)
        if backend is None:
            return []
        if backend.credential:
            try:
                env.env[SEARCH_KEY_VAR] = resolve_value(backend.credential, self.project.home)
            except SetupError as e:
                raise EngineError(e.code, f"the declared search service's credential: {e}") from e
            if SEARCH_KEY_VAR not in env.secrets:
                env.secrets.append(SEARCH_KEY_VAR)
        return ["--search-provider", backend.provider, *(["--search-base-url", backend.base_url] if backend.base_url else [])]

    def _tool_plan(self, profile: WorkerProfile, requires: Any, mode: str) -> Any:
        """The tool args a harness dispatch gets: on for the step's required tooling, off for the rest (0085)."""
        from . import adapters
        from .adapters.harness import plan_tools
        from .routing import needed_capabilities

        if not getattr(adapters.get(profile.adapter), "uses_tool_map", False):
            return None
        data = self._known_workers()
        tool_map = data.tool_map(profile.provider or profile.adapter) if data is not None else {}
        needed = needed_capabilities(requires, mode) if requires is not None else []
        return plan_tools(tool_map, needed, list(profile.capabilities))

    def _reasoning_plan(self, profile: WorkerProfile, requires: Any, mode: str, ctx: RunContext | None = None, path: str = "") -> Any:
        """How hard this worker thinks on this step, and the args that say so (§6.3; Decision 0242)."""
        from . import harder, reasoning

        raised = harder.raised(ctx.recipe, ctx.log.events(), path) if ctx is not None else None
        return reasoning.plan(profile, requires, mode, self._known_workers(), raised)

    def _show_reasoning(self, eligible: list[dict[str, Any]], requires: Any, mode: str, ctx: RunContext | None = None, path: str = "") -> None:
        """Add the level each eligible worker would get. It changes neither who is eligible nor their order."""
        from . import harder, reasoning

        if not eligible:
            return
        data, profiles = self._known_workers(), self.project.profiles()
        raised = harder.raised(ctx.recipe, ctx.log.events(), path) if ctx is not None else None
        for e in eligible:
            level = reasoning.plan(profiles[e["profile"]], requires, mode, data, raised) if e["profile"] in profiles else None
            if level is not None:
                e["reasoning"] = level.describe()

    def _current_profiles(self) -> dict[str, WorkerProfile]:
        """Profiles with their capability states, after resetting states seen under an older harness version (0086)."""
        from . import adapters
        from . import capability_states as cs
        from .profiles import SetupError, build_env

        profiles = self.project.profiles()
        changed = False
        for name, p in profiles.items():
            recs = [p.capability_record(c) for c in p.capabilities]
            versions = {r.harness_version for r in recs if r is not None and r.harness_version and r.by in ("observed", "probe")}
            if not versions:
                continue
            adapter = adapters.ADAPTERS.get(p.adapter)
            try:
                env = build_env(p, home=self.project.home, config_home_var=getattr(adapter, "config_home_var", None), resolve=True)
            except SetupError as e:
                diag.note("capability.version_check_skipped", "engine:Api._current_profiles", error=f"{type(e).__name__}: {e}", reason='setup_error', profile=name)
                continue
            current = self._harness_version(p, env)
            if current and versions - {current} and cs.reset_on_version(self.project.home, name, current):
                changed = True
        return self.project.profiles() if changed else profiles

    def _harness_version(self, profile: WorkerProfile, env: Any) -> str | None:
        """The harness CLI's version (``--version``, cached per executable file), or ``None``."""
        from . import adapters

        adapter = adapters.get(profile.adapter)
        exe = env.resolved.executable if env is not None and env.resolved is not None else None
        if exe is None or not hasattr(adapter, "version_argv"):
            return None
        return harness_version(exe, adapter, env.env)

    def doctor(self, profile: str | None = None, *, run_noop: bool = True) -> dict[str, Any]:
        from .doctor import doctor

        out = doctor(self.project, profile, run_noop=run_noop, director=self.director.id)
        if profile is None and "blocked" not in out:
            waiting = self._waiting_steps()
            if waiting:
                sched = self._schedule_state()
                note = sched["notice"]
                if note:
                    where = ", ".join(f"{w['step_path']} of {w['run_id']}" for w in waiting)
                    out.setdefault("warnings", []).append(f"{len(waiting)} step(s) waiting ({where}): {note}")
                out["waits"] = {"waiting": waiting, "scheduled": sched["scheduled"], "platform": sched["platform"],
                                **({"notice": note} if note else {})}
            from . import bundles

            stalled = [g for b in bundles.register(self.project.store).values() if (g := self._grant_block(b)) and g["stalled"]]
            if stalled:  # B8: shown, never acted on without the owner
                out["grants_stalled"] = stalled
                for g in stalled:
                    h = g["holder"]
                    out.setdefault("warnings", []).append(
                        f"the write grant on bundle {g['bundle']} looks stalled: run {h['run']} holds it, its writer is {g['writer']}, last "
                        f"active {g['last_activity']}, {len(g['edits_since_accepted'])} file(s) edited since version {g['version']}. "
                        f"The owner decides: `grant {g['bundle']} resume|recover|revoke --note ...`")
            waiting = bundles.recoveries(self.project.store)
            if waiting:
                out["recovery_pending"] = waiting
                out.setdefault("warnings", []).append(f"{len(waiting)} set(s) of recovered edits wait for the owner ({', '.join(r['ref'] for r in waiting)}): "
                                                      "`recovery <ref> discard|restore --note ...`")
            u = bundles.unpushed(self.project.root)  # B7: Baton never pushes; it says when the remote lacks a bundle version
            if u is not None:
                out["bundle_refs_unpushed"] = u
                out.setdefault("warnings", []).append(bundles.unpushed_message(u))
        return out

    def diag(self, since: str | int | None = None, code: str | None = None, run: str | None = None, records: bool = False,
             limit: int = 200) -> dict[str, Any]:
        """What Baton has been working around: counts per code with their baseline, unusual first (§8.3, Decision 0094).

        Machine-local and read-only apart from the daily maintenance. ``records`` adds the raw records, newest last.
        """
        diag.maintain_once()
        out = diag.summary(since=since, code=code, run=run)
        out["worker_logs"] = diag.worker_logs(self.project.home)
        if records:
            out["records"] = diag.records(since=since, code=code, run=run, limit=limit)
        return out

    # -- the worker resource manager (§6.4, 0077): machine scope ------------

    def help(self, topic: str | None = None, search: str | None = None) -> dict[str, Any]:
        """The manual (§13.10), read-only: the topics, a search, or one topic or section. A Director answers "how do I..." from it."""
        from . import manual

        try:
            return manual.help_payload(topic, search)
        except manual.NoTopic as e:
            raise EngineError("help.no_topic", str(e)) from e

    def ui(self, detach: bool = True, idle_timeout: float | None = None, request: str | None = None) -> dict[str, Any]:
        """The optional local page (§13.9): start it detached, or find the running one, never restarting it. Returns the
        setup page's ``url`` and this project's ``requests_url``; with ``request``, ``url`` is that open request's page."""
        from . import ui as ui_mod

        if request is not None:
            self.interaction(request)  # a request that is not open is refused before any page is started
        try:
            out = ui_mod.start_detached(self.project.home, idle_timeout=idle_timeout or ui_mod.DEFAULT_IDLE, restart=False)  # the Director always sets a timeout
        except RuntimeError as e:
            raise EngineError("ui.not_started", str(e)) from e
        name = ui_mod.register_project(self.project.home, self.project.root)
        out = {**out, "project": name, "requests_url": ui_mod.request_url(out["url"], name)}
        if request is not None:
            out["url"] = ui_mod.request_url(out["url"], name, request)
        return out

    def workers_status(self) -> dict[str, Any]:
        from . import resources

        return _resources_call(lambda: resources.status(self.project.home))

    def workers_setup(self, verify: list[str] | None = None) -> dict[str, Any]:
        from . import resources

        return _resources_call(lambda: resources.setup(self.project.home, verify=verify))

    def workers_declare(self, name: str | None = None, *, profile: str | None = None, likely: list[str] | None = None,
                        absent: list[str] | None = None, search: str | None = None, **fields: Any) -> dict[str, Any]:
        """Declare a resource (``name``), reset capability states on a ``profile`` (0084), or declare the ``search`` service (0168)."""
        from . import resources

        if search is not None:
            if name is not None or profile is not None:
                raise EngineError("usage.declare", "declare the search service on its own")
            keep = {k: fields.get(k) for k in ("credential", "base_url", "note")}
            return _resources_call(lambda: resources.declare_search(self.project.home, search, remove=bool(fields.get("remove")), **keep))

        if profile is not None:
            claimed = None
            try:
                found = self.project.profiles().get(profile)
            except EngineError:  # expected: an unknown profile is the same as no profile: the claim is left out
                found = None
            if found is not None:
                claimed = list(found.capabilities)
            if name is not None or any(v not in (None, False) for v in fields.values()):
                raise EngineError("usage.declare", "declare either a resource (name) or capability states on a profile, not both in one call")
            return _resources_call(lambda: resources.declare_capabilities(self.project.home, profile, likely=likely, absent=absent, claimed=claimed))
        return _resources_call(lambda: resources.declare(self.project.home, name, **fields))

    def retry(self, run_id: str, step_path: str, worker: str | None = None, guidance: str | None = None, *, wait: bool = False) -> dict[str, Any]:
        """A new attempt of a step whose previous attempt was not accepted. Guidance is additive only."""
        ctx = self._ctx(run_id)
        st = ctx.log.state().step(step_path)
        if st.state == "escalated":
            raise EngineError("retry.escalated", f"{step_path} is escalated; record the owner's decision first (decide {step_path} retry)")
        if st.state != "ready" or st.attempt == 0:
            raise EngineError("retry.not_retryable", f"{step_path} is {st.state} with {st.attempt} attempts; retry needs a ready step with a previous attempt")
        if worker is None:
            worker = _last_data(ctx.log.events(), "dispatched", step_path, st.attempt).get("profile")
        return self.dispatch(run_id, step_path, worker, guidance=guidance, wait=wait)

    def submit(self, run_id: str, step_path: str, result_dir: str | Path | None = None) -> dict[str, Any]:
        """Run intake on a running attempt. ``result_dir`` is copied into the attempt's ``result/`` first."""
        import shutil

        def body(ctx: RunContext) -> dict[str, Any]:
            from . import waits
            from .program_runner import NOT_MET_FILE

            st = ctx.log.state().step(step_path)
            if st.state not in ("running", "waiting") and st.attempt and (refused := revoked_return(ctx, step_path, st.attempt)) is not None:
                return {"run_id": ctx.run_id, "step_path": step_path, "attempt": st.attempt, "outcome": "refused", "reasons": [refused["message"]],
                        "ready": [p for p, s in ctx.log.state().steps.items() if s.state == "ready"], "run_completed": False, **refused}
            if st.state not in ("running", "waiting"):
                raise EngineError("engine.not_running", f"{step_path} is {st.state}; only a running or waiting attempt can be submitted")
            target = ctx.attempt_dir(step_path, st.attempt) / "result"
            if st.state == "waiting":
                # Something outside hands in the result of a waiting step (Decision 0165, item 3): the met check's place.
                src = Path(result_dir) if result_dir is not None else target
                if not (src / "result.json").is_file():
                    raise EngineError("submit.no_result", f"{step_path} is waiting; hand in its result with --result <folder holding result.json>")
                (target / NOT_MET_FILE).unlink(missing_ok=True)
                waits.forget(self.project.baton, ctx.run_id, step_path, st.attempt)
            if result_dir is not None and Path(result_dir).resolve() != target.resolve():
                src = Path(result_dir)
                if not (src / "result.json").is_file():
                    raise EngineError("submit.no_result", f"{src} has no result.json")
                if (target / "result.json").exists():
                    raise EngineError("submit.result_exists", f"{target} already holds a result")
                shutil.copytree(src, target, dirs_exist_ok=True)
            target.mkdir(parents=True, exist_ok=True)
            disp = _last_data(ctx.log.events(), "dispatched", step_path, st.attempt)
            profile = disp.get("profile")
            outcome = submit(ctx, step_path, actor=f"worker:{profile}" if profile else "worker")
            observe_schema_gate(self.project, ctx, step_path, st.attempt)
            if disp.get("dispatch_id"):
                self._release_workspace(dispatch_id=disp["dispatch_id"])  # a manual write step held the tree until now
            return {"run_id": ctx.run_id, **_outcome_dict(outcome)}

        out = self._mutate(run_id, body)
        self.start_queued()
        return out

    def decide(self, run_id: str, ref: str, decision: str, note: str = "", *, path: str | None = None,
               answers: Any = None, partial: bool = False, items: list[str] | None = None, rounds: int | None = None,
               harder: bool = False, requirements: list[str] | None = None, short: bool = False,
               without_answers: bool = False) -> dict[str, Any]:
        """Record the owner's decision verbatim (gates, escalations, findings, stale steps, notices, deliverables,
        a blocked step's confirmed answers, a framing selection). ``harder``: the owner asked for more thinking on the
        tries this allows; refused where the pending decision does not offer it. ``short``: the owner did answer in a few
        words. ``without_answers``: the owner said to choose without the answers a breakdown was not built on."""

        extra: list[Path] = []
        if short and isinstance(answers, list):
            answers = [{**a, "short": True} if isinstance(a, dict) and "answer" in a else a for a in answers]

        def body(ctx: RunContext) -> dict[str, Any]:
            if items is not None or decision == "select":
                from . import frame as framing

                return {"run_id": ctx.run_id, **framing.select(self, ctx, ref, decision, note, items, extra, requirements, without_answers)}
            if requirements is not None:
                raise EngineError("decide.bad_decision", "--requirements goes with the select decision of a breakdown")
            if without_answers:
                raise EngineError("decide.bad_decision", "--without-answers goes with the select decision")
            if ref.startswith("item:"):  # an item changed after this work began on it (§8.9; Decision 0252)
                from . import item_changes
                from .locks import project_lock

                with project_lock(self.project.baton):
                    return {"run_id": ctx.run_id, **item_changes.decide(self.project, ctx, ref, decision, note, self.recorder)}
            if harder and not any(p.get("ref") == ref and any(o["decision"] == decision and o.get("harder") for o in p.get("options") or [])
                                  for p in self._pending(ctx)):
                raise EngineError("decide.harder_not_offered", f"{ref} does not offer more thinking with {decision}: it is offered where the owner "
                                  "decides to try again, more thinking could help, and an available worker can go higher")
            outcome = decide(ctx, ref, decision, note, actor="human", recorded_by=self.recorder, path=path,
                             answers=answers, partial=partial, rounds=rounds, harder=harder)
            return {"run_id": ctx.run_id, **_outcome_dict(outcome)}

        return self._mutate(run_id, body, extra=extra)

    # -- interaction requests (Decisions 0169, 0170) -------------------------

    def _open_requests(self, run_id: str | None = None) -> list[tuple[str, dict[str, Any], dict[str, Any] | None]]:
        """``(run id, request, pending decision or None)`` for every open request: one run's, or every active run's.

        A pending decision's request, or a person's step's (which is no pending decision: it is work being done).
        """
        from . import interactions as ia

        out: list[tuple[str, dict[str, Any], dict[str, Any] | None]] = []
        for rid in [run_id] if run_id else self.project.store.run_ids():
            try:
                ctx = self._ctx(rid)
                if ctx.log.state().state != "active":
                    continue
                out += [(rid, ia.build(self, ctx, p), p) for p in self._pending(ctx)]
                out += [(rid, ia.build_person_step(ctx, path, n, seq), None) for path, n, seq in ia.person_steps(ctx)]
                from .questions import open_questions

                out += [(rid, ia.build_open_questions(ctx, o), {"kind": "open_questions", "ref": o["step_path"], "seq": o["seq"]})
                        for o in open_questions(ctx.recipe, ctx.log.events())]
            except (EngineError, StoreError, OSError, ValueError):
                if run_id:
                    raise
        return out

    def _person_request_id(self, ctx: RunContext, path: str, n: int) -> str | None:
        from . import interactions as ia

        hit = next(((p, a, seq) for p, a, seq in ia.person_steps(ctx) if p == path and a == n), None)
        try:
            return ia.build_person_step(ctx, *hit)["id"] if hit else None
        except (OSError, ValueError):  # expected: a packet that cannot be read has no request to give
            return None

    def interactions(self, run_id: str | None = None) -> dict[str, Any]:
        """The open interaction requests, of one run or of every active run (§13.1), each with when it was ``opened``."""
        from . import interactions as ia

        reqs = [{**ia.summary(req), "opened": self._opened_at(rid, req, p)} for rid, req, p in self._open_requests(run_id)]
        # Open questions are offered, never waited on (Decision 0184): they do not need the owner.
        return {"format": ia.FORMAT, "requests": reqs, "needs_owner": any(r.get("kind") != "open_questions" for r in reqs)}

    def _opened_at(self, rid: str, req: dict[str, Any], p: dict[str, Any] | None) -> str | None:
        """When a request was opened or last changed: its opening event's time, else its step's last event's, else the run's."""
        from . import interactions as ia

        ctx = self._ctx(rid)
        evs = ctx.log.events()
        if p is not None:
            seq = ia._opened_seq(ctx, p)
        else:
            seq = next((s for path, n, s in ia.person_steps(ctx) if path == req["ref"] and n == req.get("attempt")), None)
        hit = next((e for e in evs if e.seq == seq), None) if seq is not None else None
        if hit is None:
            step = req.get("step_path") or req["ref"]
            hit = next((e for e in reversed(evs) if e.step_path == step), None)
        hit = hit or (evs[-1] if evs else None)
        return hit.ts if hit is not None else None

    def _find_request(self, request_id: str, run_id: str | None = None) -> tuple[str, dict[str, Any], dict[str, Any] | None]:
        open_ = self._open_requests(run_id)
        hit = next((o for o in open_ if o[1]["id"] == request_id), None)
        if hit is None:
            listed = ", ".join(f"{req['id']} ({rid} {req['ref']})" for rid, req, _ in open_) or "none"
            raise EngineError("interaction.stale",
                              f"request {request_id} is not open: it was answered, is no longer pending, or what it asks has changed. "
                              f"Open requests: {listed}")
        return hit

    def interaction(self, request_id: str, item: str | None = None, run_id: str | None = None) -> dict[str, Any]:
        """One open request in full (``baton-interaction/1``), or with ``item`` one of its context items' material."""
        from . import interactions as ia

        rid, req, _ = self._find_request(request_id, run_id)
        if item is not None:
            return ia.fetch(self._ctx(rid), req, item)
        draft = ia.draft_for(self._ctx(rid).run_dir, req)
        return {**req, "draft": draft} if draft else req

    def draft(self, request_id: str, answer: dict[str, Any], note: str = "", *, via: str | None = None,
              run_id: str | None = None, clear: list[str] | None = None) -> dict[str, Any]:
        """Keep confirmed answers on an open request without deciding it (``answer --draft``; Decision 0198, item 4).
        Merged into the request's draft, less the fields in ``clear``, checked with nothing required; records no
        decision and no event."""
        from . import interactions as ia
        from .supervisor import fmt

        ans = ia.parse_answer(answer)
        via = via or ans.get("via") or ia.DEFAULT_VIA
        if ans.get("artifacts") or ans.get("partial") or ans.get("harder"):
            raise EngineError("answer.invalid", "a draft keeps values only: files, partial and harder are for the answer itself")
        rid, req, _ = self._find_request(request_id, run_id)
        ctx = self._ctx(rid)
        if ans.get("values"):  # the same rule as when it is recorded, while the owner is still there to ask
            refuse_bare(ia.bare_answers(req, ia.answer_rows(req, ans, ia.words_for(note, via), via)))
        with self._run_lock(rid):
            draft = ia.save_draft(ctx.run_dir, req, ans, note, via, fmt(ctx.log.clock()), clear)
        return {"run_id": rid, "request_id": request_id, "draft": draft}

    def discuss(self, request_id: str, words: str, question: str | None = None, *, run_id: str | None = None) -> dict[str, Any]:
        """What the Director needs when the owner discusses a request instead of answering it, and the record that they
        did (§13.1, §13.8; Decision 0254). Changes nothing in the run: the request stays open under the same id."""
        from . import interactions as ia

        if not words.strip():
            raise EngineError("discuss.no_words", "--words is required: what the owner said, verbatim")
        rid, req, _ = self._find_request(request_id, run_id)
        out = ia.discussion(self, self._ctx(rid), req, question)
        fb = self.feedback("confusing", out.pop("shown"), rid, req.get("step_path"), owner_words=words, request=request_id)
        return {"run_id": rid, "request_id": request_id, **out, "recorded": fb["seq"], **({"checkpoint": fb["checkpoint"]} if "checkpoint" in fb else {})}

    def answer(self, request_id: str, answer: dict[str, Any], note: str = "", *, via: str | None = None,
               run_id: str | None = None) -> dict[str, Any]:
        """Answer an open request: checked against it, then recorded as ``decide`` or ``submit`` (or the command its
        choice names) would record it, with ``request_id`` and ``via`` (§13.1; Decision 0170)."""
        from . import interactions as ia

        ans = ia.parse_answer(answer)
        via = via or ans.get("via") or ia.DEFAULT_VIA
        if via != ia.DEFAULT_VIA and self._owner_via is None:  # the owner's own answer, outside the Director's conversation
            self._owner_via = via
            try:
                return self.answer(request_id, answer, note, via=via, run_id=run_id)
            finally:
                self._owner_via = None
        rid, req, p = self._find_request(request_id, run_id)
        out = self._answer(rid, req, p, ans, note, via, request_id)
        # What was answered leaves the drafts; what is still unanswered carries over (Decision 0198, item 4).
        ia.clear_drafts(self._ctx(rid).run_dir, req["ref"], set(ans.get("values") or {}) if ans.get("values") else None)
        return out

    def _answer(self, rid: str, req: dict[str, Any], p: dict[str, Any] | None, ans: dict[str, Any], note: str, via: str,
                request_id: str) -> dict[str, Any]:
        from . import interactions as ia

        values = ans.get("values") or {}
        partial = bool(ans.get("partial"))
        harder = bool(ans.get("harder"))
        if harder and not next((c.get("harder") for c in req["choices"] if c["decision"] == ans.get("choice")), None):
            raise EngineError("answer.invalid", "harder is only for a choice that offers it")
        if req["kind"] == "open_questions":  # answers to one step's open questions (Decision 0184)
            if ans.get("choice") not in (None, "answer"):
                raise EngineError("answer.invalid", f"choice must be one of ['answer'], got {ans.get('choice')!r}")
            if ans.get("artifacts"):
                raise EngineError("answer.invalid", "files are only for a person's step")
            ia.check_values(req["choices"][0]["answer"]["schema"], values)
            if not values:
                raise EngineError("answer.invalid", "no answers given: fill in at least one of the questions")
            words = ia.words_for(note, via)
            answers = ia.answer_rows(req, ans, words, via)
            with ia.answering(request_id, via):
                out = self.decide(rid, req["ref"], "answer", words, answers=answers)
            return {**out, "request_id": request_id, "via": via}
        if p is None:  # a person's step: the values are its output, the files its artifacts
            if ans.get("choice") is not None:
                raise EngineError("answer.invalid", "a person's step takes values and files, not a choice")
            if partial:
                raise EngineError("answer.invalid", "partial is only for a blocked step's questions")
            ia.check_values(req["answer"]["schema"], values)
            words = ia.words_for(note, via)
            per = ans.get("words") or {}
            if per:  # what the person said for a field is kept with their words, in the result's notes
                words += "".join(f"\n{k}: {v}" for k, v in per.items())
            import tempfile

            manifest = json.loads((self._ctx(rid).attempt_dir(req["ref"], req["attempt"]) / "packet" / "manifest.json").read_text(encoding="utf-8"))
            with tempfile.TemporaryDirectory(prefix="baton-answer-") as tmp:
                ia.write_result(manifest, values, ans.get("artifacts") or {}, req["files"], words, tmp)
                with ia.answering(request_id, via):
                    out = self.submit(rid, req["ref"], tmp)
            return {**out, "request_id": request_id, "via": via}
        if ans.get("artifacts"):
            raise EngineError("answer.invalid", "files are only for a person's step")
        choice = ans.get("choice")
        names = [c["decision"] for c in req["choices"]]
        if choice not in names:
            raise EngineError("answer.invalid", f"choice must be one of {names}, got {choice!r}")
        spec = next(c for c in req["choices"] if c["decision"] == choice).get("answer")
        if spec is None:
            if values:
                raise EngineError("answer.invalid", f"{choice!r} takes no values")
        else:
            ia.check_values(spec["schema"], values, partial=partial)
        if partial and req["kind"] != "blocked":
            raise EngineError("answer.invalid", "partial is only for a blocked step's questions")
        words = ia.words_for(note, via)
        ref, kind = req["ref"], req["kind"]
        with ia.answering(request_id, via):
            if kind == "baseline":
                out = self.establish_baseline(rid, words)
            elif kind == "drift" and choice == "ingest":
                out = self.ingest_revision(rid, p["step_path"], p["artifact"], words)
            elif kind == "blocked" and choice == "retry" and spec is not None:
                answers = ia.answer_rows(req, ans, words, via)
                out = self.decide(rid, ref, "retry", words, answers=answers, partial=partial, harder=harder)
            elif kind == "frame" and choice == "select":
                out = self.decide(rid, ref, "select", words, items=list(values.get("items") or []), requirements=values.get("requirements"),
                                  without_answers=bool(values.get("without_answers")))
            elif kind == "gate" and spec is not None and "cases" in values:
                out = self.decide(rid, ref, choice, words, answers=values["cases"])
            elif kind in ("iteration_limit", "correction_limit") and choice == "extend":
                out = self.decide(rid, ref, "extend", words, rounds=values.get("rounds"), harder=harder)
            elif kind == "verdict_items" and choice == "resolve":
                items = [{"id": k, **v} for k, v in values.items() if isinstance(v, dict)]
                out = self.decide(rid, ref, "resolve", words, answers={"verdict": p.get("verdict_seq"), "items": items})
            elif spec is not None and values and (kind, choice) in ia._WITH_OPEN_ANSWERS:  # with answers to open questions
                answers = ia.answer_rows(req, ans, words, via)
                out = self.decide(rid, ref, choice, words, answers=answers, harder=harder)
            else:
                out = self.decide(rid, ref, choice, words, path=values.get("path"), harder=harder)
        return {**out, "request_id": request_id, "via": via}

    def waive(self, run_id: str, step_path: str, gate: str, reason: str, occurrence: int | None = None) -> dict[str, Any]:
        """Waive one gate occurrence (§9.3). The reason is the owner's decision; the director skill requires it.
        ``occurrence``: for a program verdict, the held verdict's sequence."""

        def body(ctx: RunContext) -> dict[str, Any]:
            outcome = waive(ctx, step_path, gate, reason, actor="human", recorded_by=self.director.actor, occurrence=occurrence)
            return {"run_id": ctx.run_id, **_outcome_dict(outcome)}

        return self._mutate(run_id, body)

    def disposition(self, run_id: str, step_path: str, finding: str, value: str, evidence: str | None = None) -> dict[str, Any]:
        """Record a finding's disposition (§9.2): fixed / rejected with evidence, or accepted-risk with the owner's decision id."""

        def body(ctx: RunContext) -> dict[str, Any]:
            outcome = disposition(ctx, step_path, finding, value, evidence, actor=self.director.actor)
            return {"run_id": ctx.run_id, **_outcome_dict(outcome)}

        return self._mutate(run_id, body)

    def restart_review(self, run_id: str, step_path: str, cause: str, note: str) -> dict[str, Any]:
        """Start a step's review over as a first review (§9.2). Owner approval is the director skill's rule."""

        def body(ctx: RunContext) -> dict[str, Any]:
            return {"run_id": ctx.run_id, **_outcome_dict(restart_review(ctx, step_path, cause, note, actor=self.director.actor))}

        return self._mutate(run_id, body)

    def revise(self, run_id: str, step_path: str, reason: str) -> dict[str, Any]:
        """Correct an earlier step of this run (§8.9). Owner approval is the director skill's rule."""

        def body(ctx: RunContext) -> dict[str, Any]:
            outcome = revise(ctx, step_path, reason, actor=self.director.actor)
            stale = [e.step_path for e in ctx.log.events() if e.type == "step_stale" and e.data.get("revised") == step_path and e.seq > ctx.record().last("step_revised", step_path).seq]
            return {"run_id": ctx.run_id, **_outcome_dict(outcome), "stale": stale}

        return self._mutate(run_id, body)

    def retriage(self, run_id: str, reason: str, axes: list[str] | None = None) -> dict[str, Any]:
        """Rerun triage (§5.5), reassessing ``axes`` if given; the new ratings wait on the owner's decision at the triage step."""

        def body(ctx: RunContext) -> dict[str, Any]:
            outcome = retriage(ctx, reason, axes=axes or None, actor=self.director.actor)
            return {"run_id": ctx.run_id, **_outcome_dict(outcome)}

        return self._mutate(run_id, body)

    def ingest_revision(self, run_id: str, step_path: str, artifact: str, note: str, *, feed: str = "revision_inputs") -> dict[str, Any]:
        """Accept a drifted published file as a human revision (§10.5); the note is the owner's decision."""
        from . import publish

        def body(ctx: RunContext) -> dict[str, Any]:
            res = publish.ingest_drift(ctx, step_path, artifact, note, feed, "human", {"recorded_by": self.recorder})
            refresh(ctx)
            return {"run_id": ctx.run_id, **res}

        return self._mutate(run_id, body)

    def abandon(self, run_id: str, reason: str) -> dict[str, Any]:
        extra: list[Path] = []

        def body(ctx: RunContext) -> dict[str, Any]:
            restored = abandon_run(ctx, reason, actor=self.director.actor)
            extra.extend(self.project.root / p for p in restored)  # committed with the run's checkpoint
            return {"run_id": ctx.run_id, "state": "abandoned", **({"restored": restored} if restored else {})}

        out = self._mutate(run_id, body, extra=extra)
        self._drop_run_entries(run_id, "the run was abandoned")
        self.start_queued()
        return out

    # -- adoption (§11) -----------------------------------------------------

    # -- experts, platform area, process feedback (§12) ----------------------

    def _project_paths(self) -> list[Path]:
        """Project-level records (§4.3) that ride along with the next checkpoint when they changed."""
        b = self.project.baton
        return [p for p in (b / "project", b / "platform", b / "process") if p.exists()]

    # -- the project's list of ideas and requirements (§10.4; Decisions 0249, 0250, 0252) --------

    def _lists(self) -> Any:
        from .backlog import Lists

        return Lists(self.project, self.director.actor)

    @staticmethod
    def _backlog_note(note: str | None) -> str:
        if not (note or "").strip():
            raise EngineError("backlog.note_required", "--note is required: the owner's words")
        return str(note)

    def _backlog_checkpoint(self, out: dict[str, Any], phrase: str) -> dict[str, Any]:
        """Commit a change to a list, or an addition the project log holds for it."""
        if out.get("changed") or out.get("held"):
            files = [self.project.root / p for p in (out.get("path"), out.get("to_path")) if p]
            cp = self._project_checkpoint(phrase, extra=files if out.get("changed") and files else None)
            if cp is not None:
                out["checkpoint"] = cp.as_dict()
        return out

    def _raised(self, out: dict[str, Any]) -> dict[str, Any]:
        """Add ``raised``: the active jobs an owner's change of the list now asks about (§8.9; Decision 0252, item 4)."""
        from . import item_changes

        if not out.get("changed"):
            return out
        raised = []
        for rid in self.project.store.run_ids():
            try:
                if self.project.store.run(rid).state().state != "active":
                    continue
                ctx = self._ctx(rid)
                raised += [{"run": rid, "title": ctx.record().started.get("title"), "ref": c["ref"], "item": c["after"]["item"]}
                           for c in item_changes.changes(self.project, ctx)]
            except EngineError:  # expected: a run whose recipe no longer loads; its own commands say so
                continue
        return {**out, **({"raised": raised} if raised else {})}

    def backlog(self, list_id: str = "project") -> dict[str, Any]:
        """A list as accepted: its items, the owner's edits not confirmed yet (``edited``), and the additions still
        waiting for the file (``backlog_waiting``). Those are written first when the file is free again."""
        from .locks import project_lock

        with project_lock(self.project.baton):
            wrote = self._lists().write_waiting(list_id)
            out = self._lists().show(list_id)
        if out["items"] and list_id == "project":
            from .frame import idea_parts

            parts = idea_parts(self)
            out["items"] = [{**i, **({"in_part": parts[i["id"]]} if i["id"] in parts else {})} for i in out["items"]]
        if list_id != "project" and out["items"]:
            from .item_changes import taken

            by = taken(self.project, list_id)
            out["items"] = [{**i, **({"taken_by": by[i["id"]]} if i["id"] in by and i["status"] == "open" else {})} for i in out["items"]]
        if wrote is not None:
            out["written"] = wrote["written"]
            self._backlog_checkpoint({**wrote}, "added waiting items to the list")
        return out

    def backlog_add(self, text: str | None = None, list_id: str = "project", *, kind: str | None = None, about: str | None = None,
                    from_file: str | None = None, accept_edits: str | None = None, source: str | None = None,
                    confirmed: str | None = None, detail_of: str | None = None) -> dict[str, Any]:
        """Add an item in the owner's words, or every item of ``from_file``, and accept the new version. The first item
        creates the list. When the file is not free, the item is held in the project log and added later (``held``).
        ``source="talk"``: the Director worded it, so ``confirmed``, the owner's yes, is required. ``detail_of``: the item
        of the list this one says more about."""
        from . import backlog
        from .locks import project_lock

        if (text is None) == (from_file is None):
            raise EngineError("backlog.one_source", "give the owner's words, or --from with a file of items, not both")
        if (kind or "") not in backlog.KINDS:
            raise EngineError("backlog.bad_kind", f"kind is requirement or left out, not {kind!r}")
        if source not in (None, "owner", backlog.TALK):
            raise EngineError("backlog.bad_source", f"source is talk, for an item you worded, or left out, not {source!r}")
        confirmed = (confirmed or "").strip() or None
        if source == backlog.TALK and confirmed is None:
            raise EngineError("backlog.confirm_required", "the owner has not confirmed an item you worded: read it back, and add it with their yes (--confirmed)")
        if confirmed and source != backlog.TALK:
            raise EngineError("backlog.confirm_without_talk", "--confirmed goes with --source talk, for an item you worded; the owner's own words need no confirming")
        if from_file is not None and (confirmed or detail_of):
            raise EngineError("backlog.one_item", "--source talk and --detail-of are for one item at a time, not a file")
        lists = self._lists()
        extra: dict[str, Any] = {}
        with project_lock(self.project.baton):
            if text is not None:
                items = [backlog._item(backlog.clean(text), kind or "", about or "", source=source or "owner")]
                out = lists.add(list_id, items, accept_edits, confirmed=confirmed, detail_of=detail_of)
            else:
                full = (self.project.root / str(from_file)).resolve()
                notes = full == (self.project.root / lists._notes_path()).resolve()
                items, left = backlog.read_items(full, notes)
                items = [{**i, "kind": i["kind"] or kind or "", "about": i["about"] or about or ""} for i in items]
                have = {(i.get("source"), i["item"]) for i in lists.show(list_id)["items"]}
                fresh = [i for i in items if not (i["source"].startswith("note ") and (i["source"], i["item"]) in have)]
                extra = {**({"already_there": len(items) - len(fresh)} if len(fresh) < len(items) else {}),
                         **({"columns_left_out": left} if left else {})}
                if not fresh:
                    raise EngineError("backlog.nothing_to_add", f"{from_file} holds no items" if not items else
                                      f"every note in {from_file} is already on the list")
                out = lists.add(list_id, fresh, accept_edits, from_file=str(from_file), old_notes=notes)
        return self._backlog_checkpoint({**out, **extra}, "added to the list" if not out.get("held") else "an item waiting for the list")

    def backlog_move(self, items: list[str], to: str, note: str, *, keep_open: bool = False, accept_edits: str | None = None) -> dict[str, Any]:
        """Move items of the project's list to a body of work's own list, as the owner said. ``keep_open``: a requirement that
        applies to more than one body of work is given to this one and stays open on the project's list."""
        from .locks import project_lock

        note = self._backlog_note(note)
        with project_lock(self.project.baton):
            out = self._lists().move(items, to, note, keep_open, accept_edits)
        return self._raised(self._backlog_checkpoint(out, f"moved items to the {to} list"))

    def backlog_close(self, item: str, status: str, note: str, list_id: str = "project", *, accept_edits: str | None = None) -> dict[str, Any]:
        """Mark an item ``done`` or ``dropped``, with the owner's reason as its comment."""
        from .locks import project_lock

        note = self._backlog_note(note)
        with project_lock(self.project.baton):
            out = self._lists().close(list_id, item, status, note, accept_edits)
        return self._raised(self._backlog_checkpoint(out, f"{item} is {status}"))

    def backlog_mark(self, items: list[str], requirement: bool, note: str, list_id: str = "project", *,
                     accept_edits: str | None = None, finished: str | None = None) -> dict[str, Any]:
        """Mark items as requirements, or as not, as the owner said. ``finished``: for an item an earlier job finished, the
        owner's answer whether to ``reopen`` it or ``leave`` it done; without it such a change asks (``needs_owner``)."""
        from .locks import project_lock

        note = self._backlog_note(note)
        with project_lock(self.project.baton):
            out = self._lists().mark(list_id, items, requirement, note, accept_edits, finished=finished)
        return self._raised(self._backlog_checkpoint(out, "marked items on the list"))

    def backlog_accept(self, note: str, list_id: str = "project", *, finished: str | None = None) -> dict[str, Any]:
        """Accept the owner's own edits of the list, after they confirmed them. A row they deleted stays, as dropped.
        ``finished``: as for :meth:`backlog_mark`."""
        from .locks import project_lock

        note = self._backlog_note(note)
        with project_lock(self.project.baton):
            out = self._lists().accept(list_id, note, finished)
        return self._raised(self._backlog_checkpoint(out, "accepted the owner's edits of the list"))

    def backlog_decline(self, note: str, list_id: str = "project", *, old_notes: bool = False) -> dict[str, Any]:
        """The owner said no to the offer of a list (or to bringing an old notes file in), so nobody offers it again."""
        from .locks import project_lock

        note = self._backlog_note(note)
        with project_lock(self.project.baton):
            out = self._lists().decline(list_id, note, old_notes=old_notes)
        return self._backlog_checkpoint(out, "no list wanted" if not old_notes else "old notes stay where they are")

    def backlog_talk(self, answer: str, note: str) -> dict[str, Any]:
        """The owner's answer (``yes`` or ``no``) to talking their ideas through before the pieces of work are worked out.
        On a yes, ``guide`` says how to hold that conversation."""
        from .locks import project_lock

        note = self._backlog_note(note)
        with project_lock(self.project.baton):
            out = self._lists().talk(answer, note)
        return self._backlog_checkpoint(out, "the owner wants to talk their ideas through" if answer == "yes" else "no talk about the ideas wanted")

    # -- project documents (§10.4; Decisions 0142, 0146) -------------------------------

    def documents(self) -> dict[str, Any]:
        """Every project document: published deliverables of accepted steps in any run, and attested files,
        each with its accepted version, the living file's hash and state (unchanged | edited | deleted)."""
        from . import documents, workstreams

        from . import acceptance

        out: dict[str, Any] = {"documents": documents.list_documents(self.project.store, standing=True)}
        saved = acceptance.file_recoveries(self.project.store)
        if saved:  # drafts of ended runs, for the owner to restore or discard (§10.4; Decision 0238 Q6)
            out["saved_drafts"] = [{k: r[k] for k in ("ref", "run", "role", "path", "cause", "at", "restored", "uncertain")} for r in saved]
        in_force = self.project.workstream_state().in_force
        if in_force:  # a document's source.workstream is one of these (criterion 9); without any, the output is unchanged
            described = workstreams.describe(in_force, self.project.recipe)
            out["workstreams"] = [{"id": wid, "name": w["name"], **({"summary": described[wid]["summary"]} if wid in described else {})}
                                  for wid, w in in_force.items()]
        return out

    def obligations(self, recipe: str | None = None, workstream: str | None = None, source: str | None = None) -> dict[str, Any]:
        """What a recipe version changes for the records each body of work relies on (§14.4; Decisions 0213, 0214):
        ``recipe`` a vendored version (``id@version``; an id alone is its newest), or ``source`` a package not vendored
        yet. For ``workstream``, against the version it uses now; otherwise for every body of work that would take that
        version by itself (Q3, U3). Read-only; ``text`` is the report in plain words."""
        from . import obligations
        from .recipe import RecipeError, load_recipe

        if source is not None:
            try:
                to = load_recipe(source)
            except RecipeError as e:
                raise EngineError("recipe.invalid", str(e)) from e
        elif recipe:
            to = self.project.recipe(recipe)
        else:
            raise EngineError("obligations.no_recipe", "name the version to compare (id@version) or a package (--source)")
        out = obligations.report(self.project, to, workstream)
        out["text"] = obligations.text(out)
        return out

    def bundles(self) -> dict[str, Any]:
        """Every bundle of the project (§10.4; Decisions 0207, 0210): its steward, its versions, the accepted tree and
        commit, and whether the living directory still holds it (unchanged | edited | deleted). Derived from the logs."""
        from . import bundles

        names = {wid: w["name"] for wid, w in self.project.workstream_state().in_force.items()}
        reg = bundles.register(self.project.store)
        rows = bundles.listing(self.project.store, names)
        waiting = bundles.recoveries(self.project.store)
        for row in rows:
            row["grant"] = self._grant_block(reg[row["id"]], names)
            row["recovery"] = [{k: r[k] for k in ("ref", "run", "attempt", "files", "cause", "at")} for r in waiting if r["bundle"] == row["id"]]
            if (rp := bundles.restore_pending(self.project.store, reg[row["id"]])) is not None:
                row["restore_pending"] = rp["ref"]
        return {"bundles": rows}

    # -- write grants: stalled writers and recovery (§8.7, §8.9; criteria 7-9; Decisions 0210 Q1/Q5, 0212 B8) --------

    #: Step states in which an attempt is open and its worker may still be writing.
    _WRITING = ("dispatched", "running", "waiting")

    def _grant_block(self, b: Any, names: dict[str, str] | None = None) -> dict[str, Any] | None:
        """What a bundle's write grant shows (criterion 7): who holds it, the attempt writing under it, whether that
        writer is ``running``, ``exited`` or ``unknown`` (the running marker and its processes), its last activity, the
        edits since acceptance, and whether it is ``stalled`` (B8). Being stalled is only shown; nothing acts on it."""
        import os

        from . import bundles, supervisor

        g = bundles.holder(self.project.store, b)
        if g is None:
            return None
        ctx = self._ctx(g["run"])
        events = ctx.log.events()
        rs = ctx.log.state()
        open_steps = []
        for p, s in rs.steps.items():
            if s.state not in self._WRITING + ("submitted", "verifying", "awaiting_human"):
                continue
            try:
                node = node_for(ctx.recipe, p)
            except Exception:  # expected: a path no longer in the plan writes nothing
                continue
            if isinstance(node, Step) and node.workspace == "write":
                open_steps.append((s.last_seq, p, s))
        ws = ctx.record().started.get("workstream") or {}
        holder: dict[str, Any] = {"workstream": ws.get("id"), "run": g["run"], "step": g["step"], "attempt": None}
        if names and ws.get("id") in names:
            holder["name"] = names[ws["id"]]
        last = [events[-1].ts] if events else []
        writer, attempt_open, effort = "exited", False, self.project.config.effort.default
        if open_steps:
            _, p, s = max(open_steps)
            holder.update(step=p, attempt=s.attempt)
            disp = _last_data(events, "dispatched", p, s.attempt)
            effort = disp.get("effort") or effort
            attempt_open = s.state in self._WRITING
            if attempt_open:
                if disp.get("adapter") == "manual" or not disp.get("dispatch_id"):
                    writer = "unknown"  # a person, or a worker Baton did not start: nothing here to judge
                else:
                    lv = supervisor.liveness(self.project.baton, disp["dispatch_id"])
                    if lv.elsewhere or lv.unreadable:
                        writer = "unknown"
                    elif lv.supervisor_alive or lv.worker_alive:
                        writer = "running"
                    if lv.marker and lv.marker.get("heartbeat"):
                        last.append(lv.marker["heartbeat"])
            logf = self.project.home / "logs" / g["run"] / p / f"attempt-{s.attempt}.log"
            if logf.is_file():
                last.append(supervisor.fmt(datetime.fromtimestamp(os.path.getmtime(logf), timezone.utc)))
        last_activity = max(last) if last else g["since"]
        age = (ctx.log.clock() - supervisor.parse(last_activity)).total_seconds()
        stalled = (writer == "exited" and attempt_open) or age > self.project.config.effort.seconds(effort)
        return {"bundle": b.id, "path": b.path, "version": len(b.versions), "holder": holder, "mode": "write", "since": g["since"],
                "last_activity": last_activity, "writer": writer, "attempt_open": attempt_open,
                "edits_since_accepted": list(bundles.drift(self.project.root, b)), "stalled": stalled}

    def _grants_of(self, run_id: str) -> list[dict[str, Any]]:
        """The grant blocks of the bundles this run holds (``status``, ``board``)."""
        from . import bundles

        out = []
        for b in sorted(bundles.register(self.project.store).values(), key=lambda x: x.id):
            g = bundles.holder(self.project.store, b)
            if g is not None and g["run"] == run_id:
                out.append(self._grant_block(b))
        return [x for x in out if x]

    def grant(self, bundle: str, action: str, note: str, *, stopped: bool = False) -> dict[str, Any]:
        """The owner's choice about a bundle's write grant (criterion 8): ``resume`` (the holder keeps it), ``recover``
        (its edits are kept under a recovery ref, nothing else changes) or ``revoke`` (only with evidence the writer has
        stopped: it ``exited``, or the owner says so with ``stopped``; its edits are kept, the bundle put back, the grant
        and the workspace released, and its open attempt ends without counting). Recorded with the owner's words."""
        from . import bundles

        if action not in ("resume", "recover", "revoke"):
            raise EngineError("grant.bad_action", f"action must be resume, recover or revoke, got {action!r}")
        if not (note or "").strip():
            raise EngineError("grant.note_required", "a grant's fate is the owner's decision; give their words with --note")
        b, _ = bundles.find(bundles.register(self.project.store), bundle)
        if b is None:
            raise EngineError("grant.invalid", f"{bundle} is not a bundle of this project (see `bundles`)")
        block = self._grant_block(b)
        if block is None:
            raise EngineError("grant.not_held", f"no run holds the write grant on {b.id}")
        h = block["holder"]
        if action == "revoke" and block["writer"] == "running":
            raise EngineError("grant.writer_running", f"the worker writing {b.id} ({h['step']}, attempt {h['attempt']} of run {h['run']}) is "
                                                      "still running on this machine; stop it first (`cancel`, or end its process), then revoke")
        if action == "revoke" and block["writer"] == "unknown" and not stopped:
            raise EngineError("grant.writer_unknown", f"Baton cannot tell whether the worker writing {b.id} ({h['step']}, attempt "
                                                      f"{h['attempt']} of run {h['run']}) has stopped: it runs elsewhere or by hand. "
                                                      "Revoke only when the owner confirms it has stopped (--stopped)")
        attempt_ref = h["attempt"] if h["attempt"] is not None else f"grant-{bundles.holder(self.project.store, b)['seq']}"
        rref = f"{bundles.RECOVERY_PREFIX}/{h['run']}/{attempt_ref}"
        dispatch_id: list[str] = []

        def body(ctx: RunContext) -> dict[str, Any]:
            log = ctx.log
            decision_id = f"d{log.state().last_seq + 1}"
            log.append("human_decision", actor="human", data={
                "ref": f"grant:{b.id}", "kind": "grant", "decision": action, "bundle": b.id, "note": note, "decision_id": decision_id,
                "writer": block["writer"], **({"stopped": True} if stopped else {}), "recorded_by": self.director.actor})
            out: dict[str, Any] = {"bundle": b.id, "run_id": h["run"], "action": action, "decision_id": decision_id, "grant": block}
            if action == "resume":
                return out
            root = self.project.root
            commit = bundles.save_recovery(root, rref, b, f"baton: edits to bundle {b.id} by {h['run']} ({action}, {decision_id})")
            if commit is not None:
                log.append("bundle_recovered", step_path=h["step"] if h["attempt"] else None, attempt=h["attempt"], data={
                    "bundle": b.id, "ref": rref, "commit": commit, "files": block["edits_since_accepted"], "base_tree": b.accepted["tree"],
                    "cause": action, "decision_id": decision_id, "restored": []})
                out["recovery_ref"] = rref
            if action == "recover":
                return out
            restored = bundles.restore(root, b)
            from .handoff import held_leases

            held = next(r for r, e in held_leases(log.events()).items() if e.data.get("grant") and bundles.norm(e.data.get("path") or "") == bundles.norm(b.path))
            log.append("grant_revoked", actor="human", data={"bundle": b.id, "run": h["run"], "step": h["step"], "attempt": h["attempt"],
                                                           "decision_id": decision_id, "recovery_ref": rref if commit else None,
                                                           "restored": restored})
            log.append("role_lease_released", actor="human", data={"role": held, "cause": "revoked", "decision_id": decision_id})
            if h["attempt"] is not None and block["attempt_open"]:
                st = log.state().step(h["step"])
                disp = _last_data(log.events(), "dispatched", h["step"], st.attempt)
                if disp.get("dispatch_id"):
                    dispatch_id.append(disp["dispatch_id"])
                if st.state == "waiting":
                    from . import waits

                    waits.forget(self.project.baton, ctx.run_id, h["step"], st.attempt)
                log.append("attempt_revoked", actor="human", step_path=h["step"], attempt=st.attempt, data={"bundle": b.id, "decision_id": decision_id})
                log.append("step_ready", step_path=h["step"], data={"retry_of": st.attempt, "not_counted": True, "after": "revoked"})
            return out

        out = self._mutate(h["run"], body)
        if action == "revoke":
            if dispatch_id:
                self._release_workspace(dispatch_id=dispatch_id[0])
            self._release_workspace(run_id=h["run"])
            self.start_queued()
        return out

    def recovery(self, ref: str, action: str, note: str) -> dict[str, Any]:
        """Dispose of recovered edits (``refs/baton/recovery/...``): ``discard`` deletes the ref (the record keeps its
        commit); ``restore`` puts the edits back into the bundle for the steward's next grant to start from, allowed
        only while no run holds the grant. ``recovery_disposed`` in the project log, with the owner's words."""
        from . import bundles
        from .locks import project_lock

        if action not in ("discard", "restore"):
            raise EngineError("recovery.bad_action", f"action must be discard or restore, got {action!r}")
        if not (note or "").strip():
            raise EngineError("recovery.note_required", "recovered edits are the owner's to dispose of; give their words with --note")
        store = self.project.store
        from . import acceptance

        if ref.startswith(acceptance.DRAFT_RECOVERY):  # a saved file draft of an ended run (§10.4; Decision 0238 Q6)
            with project_lock(self.project.baton):
                res = acceptance.dispose(store, self.project.root, ref, action)
                plog = store.project_log()
                decision_id = f"d{len(plog.events()) + 1}"
                plog.append("human_decision", actor="human", data={
                    "ref": f"recovery:{ref}", "kind": "recovery", "decision": action, "role": res["role"], "note": note,
                    "decision_id": decision_id, "recorded_by": self.director.actor})
                plog.append("recovery_disposed", actor="human", data={"ref": ref, "role": res["role"], "path": res["path"], "run": res["run"],
                                                                      "sha256": res["sha256"], "decision": action, "decision_id": decision_id,
                                                                      **({"written": res["written"]} if "written" in res else {})})
            out = {"ref": ref, "role": res["role"], "action": action, "decision_id": decision_id,
                   **({"written": res["written"]} if "written" in res else {})}
            cp = self._project_checkpoint(f"{action} saved draft {ref}")
            if cp is not None:
                out["checkpoint"] = cp.as_dict()
            return out
        full = ref if ref.startswith("refs/") else f"{bundles.RECOVERY_PREFIX}/{ref}"
        with project_lock(self.project.baton):
            rec = next((r for r in bundles.recoveries(store) if r["ref"] == full), None)
            if rec is None:
                raise EngineError("recovery.unknown", f"{ref} is not recovered edits waiting for the owner (see `bundles`)")
            b = bundles.register(store).get(rec["bundle"])
            if action == "restore":
                if b is None or b.accepted is None:
                    raise EngineError("recovery.unknown", f"{ref}: its bundle {rec['bundle']} has no accepted version")
                g = bundles.holder(store, b)
                if g is not None:
                    raise EngineError("recovery.grant_held", f"run {g['run']} holds the write grant on {b.id}; recovered edits are put "
                                                             "back only while the steward's next grant is being taken")
                if bundles.drift(self.project.root, b):
                    raise EngineError("dispatch.bundle_edited", bundles.edited_message(b, bundles.drift(self.project.root, b)))
            plog = store.project_log()
            decision_id = f"d{len(plog.events()) + 1}"
            plog.append("human_decision", actor="human", data={
                "ref": f"recovery:{full}", "kind": "recovery", "decision": action, "bundle": rec["bundle"], "note": note,
                "decision_id": decision_id, "recorded_by": self.director.actor})
            written: list[str] = []
            if action == "restore":
                written = bundles.restore(self.project.root, b, bundles.recovered_files(self.project.root, b, rec["commit"]))
            plog.append("recovery_disposed", actor="human", data={
                "ref": full, "bundle": rec["bundle"], "commit": rec["commit"], "decision": action, "decision_id": decision_id,
                **({"written": written} if action == "restore" else {})})
            if action == "discard":
                bundles.delete_ref(self.project.root, full)
        out = {"ref": full, "bundle": rec["bundle"], "action": action, "decision_id": decision_id,
               **({"written": written} if action == "restore" else {})}
        cp = self._project_checkpoint(f"{action} recovered edits {full}")
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    def handover(self, bundle: str, to: str, note: str) -> dict[str, Any]:
        """Hand a bundle's stewardship to another workstream, with the owner's words (criterion 6; Decision 0210, Q4).
        Recorded in the project log as ``human_decision {kind: handover}`` and ``bundle_handed_over {bundle, from, to}``;
        afterwards only the new steward's runs write it. Refused while a run holds its write grant."""
        from . import bundles, documents, workstreams
        from .locks import project_lock

        if not (note or "").strip():
            raise EngineError("handover.note_required", "handing a bundle over is the owner's decision; give their words with --note")
        store = self.project.store
        with project_lock(self.project.baton):
            reg = bundles.register(store)
            b, _ = bundles.find(reg, bundle)
            if b is None:
                raise EngineError("handover.invalid", f"{bundle} is not a bundle of this project (see `bundles`)")
            current = bundles.steward(store, b)
            in_force = self.project.workstream_state().in_force
            entry = in_force.get(to)
            if entry is None:
                known = ", ".join(f"{w} ({e['name']})" for w, e in in_force.items()) or "none"
                raise EngineError("handover.invalid", f"there is no body of work {to!r} to hand {b.id} to (recorded: {known}); "
                                                      "the owner sets one with `workstream set`")
            if to == current:
                raise EngineError("handover.invalid", f"{entry['name']} ({to}) already keeps {b.id}")
            g = bundles.holder(store, b)
            if g is not None:
                raise EngineError("handover.grant_held", f"run {g['run']} holds the write grant on {b.id} (since {g['since']}); it finishes "
                                                         "first, or the owner releases or revokes the grant, before the bundle changes hands")
            waiting = [r["ref"] for r in bundles.recoveries(store) if r["bundle"] == b.id]
            if waiting:
                raise EngineError("handover.recovery_pending", f"recovered edits of {b.id} wait for the owner ({', '.join(waiting)}); "
                                                               "discard or restore them (`recovery`) before the bundle changes hands")
            loaded = self.project.recipe(entry["recipe"])
            r = loaded.recipe.with_records(workstreams.active_records(loaded.recipe, entry))
            variables = {"paths": workstreams.paths_for(self.project.config.paths, entry), "project": self.project.config.project}
            keeps = [o.role for o in r.bundle_outputs() if bundles.norm(documents.standing_path(r, o, variables, self.project.root) or "") == bundles.norm(b.path)]
            if not keeps:
                raise EngineError("handover.invalid", f"{entry['name']} ({to}) keeps no bundle at {b.path}/: its process must keep a bundle "
                                                      "record whose path is that folder (`workstream set --record ... --path ...`) first")
            plog = store.project_log()
            decision_id = f"d{len(plog.events()) + 1}"
            plog.append("human_decision", actor="human", data={
                "kind": "handover", "decision": "handover", "bundle": b.id, "from": current, "to": to, "note": note,
                "decision_id": decision_id, "recorded_by": self.director.actor})
            plog.append("bundle_handed_over", actor="human", data={"bundle": b.id, "path": b.path, "from": current, "to": to,
                                                                   "role": keeps[0], "decision_id": decision_id})
        out: dict[str, Any] = {"bundle": b.id, "from": current, "to": to, "decision_id": decision_id}
        previous = in_force.get(current)
        if previous is not None:  # B6: nothing changes in the previous steward; the Director offers what may
            out["previous_keeps"] = {"workstream": current, "name": previous["name"],
                                     "notice": f"{previous['name']} still lists {b.id} as a record it keeps; its runs can no longer write it. "
                                               "Switch the record off there, or have it read the bundle instead (`workstream set`)"}
        cp = self._project_checkpoint(f"handed {b.id} to {to}")
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    def attest(self, path: str, note: str) -> dict[str, Any]:
        """The owner's attestation of a project file (their words in ``note``): recorded with its hash, kept
        in the project CAS, and listed by ``documents`` as ``attested``. Again on the same path: a newer version."""
        from . import backlog, documents

        list_id = backlog.list_at(self.project, documents.project_path(self.project.root, path))
        if list_id is not None:
            raise EngineError("attest.is_list", f"{path} is a list of ideas and requirements: `baton backlog accept --list {list_id}` checks the owner's edits and accepts them")
        from . import frame as framing, publish

        rel = documents.project_path(self.project.root, path)
        if framing.proposed_text(self.project.store, rel, publish.file_sha(self.project.root / rel)):
            raise EngineError("attest.proposed_plan", f"{path} is a proposed plan: nothing in it is decided, so no work can build on it. "
                              "It becomes one of the project's documents when the owner chooses its pieces")
        out = documents.attest(self.project.store, path, note, recorded_by=self.director.actor)
        cp = self._project_checkpoint(f"attested {out['document']['path']}")
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    # -- guides (§5.7; Decisions 0145, 0163) -------------------------------------------

    def guides(self) -> dict[str, Any]:
        """Every guidance document a quick run may follow: the project's own (``guides/``) and the shipped ones,
        each with id, version, title, description, produces, where and path; ``problems`` names the project's
        files under ``guides/`` that are not valid guides."""
        from . import guides

        return guides.listing(self.project.root)

    def guides_copy(self, guide_id: str, note: str) -> dict[str, Any]:
        """Copy a shipped guide into the project's ``guides/`` and record the owner's attestation of the copy
        (their words in ``note``), so a quick run can bind it. Refuses to overwrite an existing file."""
        from . import guides

        out = guides.copy(self.project.store, guide_id, note, recorded_by=self.director.actor)
        cp = self._project_checkpoint(f"copied guide {guide_id}", extra=[self.project.root / out["guide"]["path"]])
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    def _project_checkpoint(self, phrase: str, extra: list[Path] | None = None) -> Any:
        """Commit project-level records after a call that touches no run (§10.1)."""
        from . import gitops
        from .locks import project_lock

        if not self.project.config.checkpoints.commit:
            return gitops.Checkpoint(False, reason="checkpoint commits are off in project.yaml")
        with project_lock(self.project.baton):
            paths = self._project_paths() + list(extra or [])
            if not paths:
                return None
            pf = gitops.preflight(self.project.root, paths)
            if isinstance(pf, str):
                return gitops.Checkpoint(False, reason=pf)
            top, rels = pf
            subject = f"baton(project): {phrase}"
            self.project.store.project_log().append("checkpoint_committed", data={"subject": subject})
            try:
                sha = gitops.commit(top, rels, subject, [])
            except gitops.GitError as e:
                return gitops.Checkpoint(False, subject=subject, reason=str(e))
        return gitops.Checkpoint(sha is not None, sha, subject, None if sha else "nothing to commit")

    def _open_incident(self, data: dict[str, Any]) -> str:
        import secrets

        from . import sme

        inc = f"inc_{secrets.token_hex(3)}"
        run, path, n = data.get("run"), data.get("step_path"), data.get("attempt")
        refs = ["facts"] + ([f"log:{run}:{path}@{n}"] if run and path and n else [])
        sme.project_append(self.project, "platform_incident_opened", {"incident": inc, **data, "refs": refs})
        return inc

    def _open_incidents(self, ctx: RunContext, new: list[Any]) -> list[str]:
        """Open a platform incident for every new ``platform`` / ``unknown`` classification (§12.3)."""
        from . import sme

        opened = []
        for e in new:
            if e.type != "failure_classified" or e.data.get("class") not in ("platform", "unknown"):
                continue
            if e.data.get("code") in ("capability_absent", "quota_exhausted", "at_capacity"):
                continue  # re-routed to another worker, nothing to fix (0086)
            if sme.incident_for(self.project.store.project_log().events(), ctx.run_id, e.step_path, e.attempt) is not None:
                continue
            data = {"run": ctx.run_id, "step_path": e.step_path, "attempt": e.attempt, "class": e.data.get("class"),
                    "code": e.data.get("code"), "message": e.data.get("message")}
            if "gate" in e.data:
                data["gate"] = e.data["gate"]
            opened.append(self._open_incident(data))
        return opened

    def platform_incident(self, action: str = "list", incident: str | None = None, fix: str | None = None) -> dict[str, Any]:
        """``list`` incidents, ``show`` one, or ``resolve`` one with the fix (§12.3).

        Resolving readies each step the incident escalated, once: the "one automatic
        retry" of a platform failure (§8.8). The Director then dispatches it.
        """
        from . import sme

        found = sme.incidents(self.project.store.project_log().events())
        if action == "list":
            return {"incidents": list(found.values()), "open": [i["id"] for i in found.values() if i["status"] == "open"]}
        if incident not in found:
            raise EngineError("incident.unknown", f"no platform incident {incident!r} (open: {', '.join(i for i, v in found.items() if v['status'] == 'open') or 'none'})")
        inc = found[incident]
        if action == "show":
            return {"incident": inc}
        if action != "resolve":
            raise EngineError("incident.bad_action", f"action must be list, show or resolve, got {action!r}")
        if inc["status"] != "open":
            raise EngineError("incident.resolved", f"{incident} is already resolved")
        if not (fix or "").strip():
            raise EngineError("incident.no_fix", "resolving an incident needs the fix that was made (--fix)")
        retry: list[dict[str, Any]] = []
        run, path, n = inc.get("run"), inc.get("step_path"), inc.get("attempt")
        if run and path and n:
            try:
                st = self.project.store.run(run).state()
                if st.state == "active" and st.step(path).state == "escalated" and st.step(path).attempt == n:
                    retry.append({"run": run, "step_path": path, "attempt": n})
            except StoreError as e:
                diag.note("incident.resolve_run_unreadable", "engine:Api.platform_incident", error=f"{type(e).__name__}: {e}", run=run)
                pass
        sme.project_append(self.project, "platform_incident_resolved", {"incident": incident, "fix": redact_text(fix or ""), "retried": retry},
                           actor=self.director.actor)
        readied = []
        for r in retry:
            def body(ctx: RunContext, r: dict[str, Any] = r) -> dict[str, Any]:
                st = ctx.log.state().step(r["step_path"])
                if st.state == "escalated" and st.attempt == r["attempt"]:
                    ctx.log.append("step_ready", step_path=r["step_path"], data={"after_incident": incident})
                    return {"readied": True}
                return {}
            try:
                if self._mutate(r["run"], body).get("readied"):
                    readied.append(r)
            except EngineError as e:
                readied.append({**r, "not_readied": str(e)})
        out: dict[str, Any] = {"incident": incident, "resolved": True, "readied": readied}
        cp = self._project_checkpoint(f"incident {incident} resolved")
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    def platform_fact(self, text: str, source: str = "owner") -> dict[str, Any]:
        """Record a durable platform fact (§12.3) in the project log and ``.baton/platform/facts.md``."""
        from . import sme

        if not text.strip():
            raise EngineError("fact.empty", "a platform fact needs text")
        entry = sme.add_fact(self.project.baton, text, source, self.project.store.clock())
        ev = sme.project_append(self.project, "platform_fact_recorded", {"fact": redact_text(text), "source": source}, actor=self.director.actor)
        out: dict[str, Any] = {"recorded": True, "seq": ev.seq, "entry": entry}
        cp = self._project_checkpoint("platform fact recorded")
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    # -- project policy (§13.7; Decisions 0143, 0151, 0153) -------------------

    def policy(self) -> dict[str, Any]:
        """The policy in force (floors, governing recipes, permissions), each rule with the decision that last
        changed it; ``unconfirmed`` when project.yaml was edited by hand or the policy was never recorded."""
        from . import policy

        return policy.listing(self.project.policy_state())

    def policy_set(self, note: str, *, floors: dict[str, dict[str, str | None]] | None = None,
                   governing: dict[str, str | None] | None = None, permissions: dict[str, str] | None = None,
                   person_steps: str | None = None) -> dict[str, Any]:
        """Change the policy with the owner's words: a ``None`` floor or governing recipe removes it;
        ``person_steps`` says who does person steps, ``owner`` or a name (Decision 0174).
        Recorded as ``human_decision {kind: policy}`` and ``policy_changed``; project.yaml is rewritten and committed."""
        from . import policy

        self._policy_note(note)
        st = self.project.policy_state()
        if st.state == "edited":
            raise EngineError("policy.unconfirmed_edit",
                              "project.yaml's policy was edited by hand and not confirmed: confirm it first (`baton policy confirm`), "
                              "or restore the file, then make this change")
        after = policy.apply(st.in_force, floors=floors, governing=governing, permissions=permissions, person_steps=person_steps)
        if policy.sha256(after) == st.sha256:
            raise EngineError("policy.unchanged", "the policy already says that; nothing to change")
        warnings = self._policy_checked(after)
        return self._record_policy(st.in_force, after, note, "set", warnings)

    def policy_confirm(self, note: str) -> dict[str, Any]:
        """Record project.yaml's policy, edited by hand or never recorded, as the owner's decision (their words)."""
        self._policy_note(note)
        st = self.project.policy_state()
        if st.state == "recorded":
            raise EngineError("policy.nothing_to_confirm", "project.yaml holds the recorded policy; there is no edit to confirm")
        warnings = self._policy_checked(st.file)
        return self._record_policy(st.recorded, st.file, note, "confirm", warnings, write=False)

    @staticmethod
    def _policy_note(note: str | None) -> None:
        if not (note or "").strip():
            raise EngineError("policy.note", "a policy change needs the owner's words (--note), recorded verbatim")

    def _recipe_scales(self, rid: str | None) -> Any:
        """A recipe's axes and scales (the highest vendored version, else the catalog's), or every vendored one's."""
        from .project import catalog

        vendored: dict[str, Any] = {}
        for ref in self.project.vendored():
            vendored[ref.split("@", 1)[0]] = ref  # sorted by version: the highest wins
        if rid is None:
            return {r: tailoring.scales(self.project.recipe(ref).recipe.complexity) for r, ref in vendored.items()}
        if rid in vendored:
            return tailoring.scales(self.project.recipe(vendored[rid]).recipe.complexity)
        found = catalog().get(rid)
        return None if found is None else tailoring.scales(found.recipe.complexity)

    def _policy_checked(self, value: dict[str, Any]) -> list[str]:
        """Refuse floors the named recipe does not declare and governing recipes nobody knows; warnings for the rest."""
        from . import policy

        refusals, warnings = policy.floor_problems(value, self._recipe_scales)
        for g in value.get("governing") or []:
            if self._recipe_scales(g["recipe"]) is None:
                refusals.append(f"no recipe {g['recipe']} is vendored or in the catalog (for {g['work']!r})")
        if refusals:
            raise EngineError("policy.invalid", "; ".join(refusals))
        return warnings

    def _record_policy(self, before: dict[str, Any] | None, after: dict[str, Any], note: str, decision: str,
                       warnings: list[str], *, write: bool = True) -> dict[str, Any]:
        from . import policy
        from .locks import project_lock
        from .project import PROJECT_FILE

        changes = policy.differences(before, after)
        path = self.project.baton / PROJECT_FILE
        with project_lock(self.project.baton):
            plog = self.project.store.project_log()
            decision_id = f"d{len(plog.events()) + 1}"
            if write:
                policy.write(path, after)
            sha = self.project.store.project_cas.put(canonical_json(after).encode("utf-8"))
            plog.append("human_decision", actor="human", data={
                "kind": "policy", "decision": decision, "note": note, "decision_id": decision_id,
                "changes": changes, "recorded_by": self.director.actor})
            plog.append("policy_changed", actor="human", data={
                "before": before, "after": after, "sha256": sha, "decision_id": decision_id, "changes": changes})
        self.project.reload_config()
        out = {**self.policy(), "decision_id": decision_id, "changes": changes}
        if warnings:
            out["warnings"] = warnings
        cp = self._project_checkpoint(f"policy {'changed' if decision == 'set' else 'confirmed'} ({decision_id})", extra=[path])
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    # -- workstreams (§4.3, §13.1; Decisions 0204, 0205, 0208) -------------------

    def workstreams(self) -> dict[str, Any]:
        """The project's bodies of work in force, each with the owner's decision that last changed it; ``unconfirmed``
        when project.yaml's ``workstreams`` block was edited by hand."""
        from . import workstreams

        st = self.project.workstream_state()
        out = workstreams.listing(st)
        described = workstreams.describe(st.in_force, self.project.recipe) if st.in_force else {}
        for w in out["workstreams"]:
            if w["id"] in described:
                w["description"] = described[w["id"]]
        if any("from" in b for w in out["workstreams"] for b in w["bind"].values()):
            self._add_consumes(out["workstreams"], workstreams.named_runs(st.changes))
        return out

    def _add_consumes(self, items: list[dict[str, Any]], names: dict[str, tuple[str, str]]) -> None:
        """Criterion 11 (Decision 0206): for each standing binding ``from`` another workstream, the version this one's
        latest run bound beside the newest its producer handed on (``consumes [{role, from, used?, latest?, newer}]``).
        Reported only: nothing starts, rebinds or reopens because of it."""
        from . import documents, workstreams
        from .handoff import latest_of, published_by_workstream

        latest = published_by_workstream(self.project.store)
        used: dict[tuple[str, str], dict[str, Any]] = {}
        store = self.project.store
        logs = [(rid, store.run(rid).events()) for rid in store.run_ids()]
        for rid, events in sorted((x for x in logs if x[1]), key=lambda x: (x[1][0].ts, x[0])):  # the latest run's binding wins
            ws = workstreams.of_run(events[0].data, rid, names)
            for role, ev in documents.bound(events).items():
                d = ev.data.get("bundle") or (ev.data.get("documents") or [{}])[0]
                used[(ws["id"], role)] = {"run": rid, "path": d.get("path"), "version": d.get("version")}
        for w in items:
            consumes = []
            for role, b in sorted(w["bind"].items()):
                if "from" not in b:
                    continue
                src, _, out_role = b["from"].partition(".")
                try:
                    cur, names = self._output_names(src, out_role, b["from"])
                except EngineError:  # expected: an ambiguous rename; `workstreams` shows the binding, `check` reports it
                    cur, names = out_role, {out_role}
                u, lt = used.get((w["id"], role)), latest_of(latest, src, names)
                newer = bool(lt and (u is None or u.get("path") != lt["path"] or (lt["version"] or 0) > (u.get("version") or 0)))
                consumes.append({"role": role, "from": b["from"], **({"via_alias": f"{src}.{cur}"} if cur != out_role else {}),
                                 **({"used": u} if u else {}), **({"latest": lt} if lt else {}),
                                 "newer": newer})
            if consumes:
                w["consumes"] = consumes

    def workstream_set(self, workstream: str, note: str, *, name: str | None = None, recipe: str | None = None,
                       records_on: list[str] | None = None, records_off: list[str] | None = None,
                       bind: dict[str, dict[str, Any] | None] | None = None, paths: dict[str, str | None] | None = None,
                       remove: bool = False, from_run: str | None = None, approved: bool = False) -> dict[str, Any]:
        """Create or change one workstream with the owner's words (Decision 0208, Q1). ``records_on``/``records_off``
        switch optional records, ``bind`` maps an input role to ``{documents: [...]}`` or ``{from: "<ws>.<role>"}`` (or
        ``None`` to remove), ``paths`` overlays ``paths.*`` (``None`` removes a key). Recorded as ``human_decision {kind:
        workstream}`` and ``workstream_set``; project.yaml is rewritten and committed. Applies from each run's start (Q4).

        ``from_run`` names the implicit workstream that run belongs to (Q2; Decision 0211): the new workstream takes the
        run's recipe and kept records unless told otherwise, and every run that implicit workstream held is attributed
        to it (``workstream_set.named_from``). Later runs started without a workstream get a new implicit one."""
        from . import workstreams

        self._workstream_note(note)
        st = self.project.workstream_state()
        if st.state == "edited":
            raise EngineError("workstream.unconfirmed_edit",
                              "project.yaml's workstreams were edited by hand and not confirmed: confirm them first "
                              "(`baton workstream confirm`), or restore the file, then make this change")
        named_from = None
        if from_run is not None:
            if remove:
                raise EngineError("workstream.invalid", "--from-run names a body of work; it can't be given with --remove")
            if workstream in st.in_force:
                raise EngineError("workstream.exists", f"{workstream!r} is already a body of work ({st.in_force[workstream]['name']}); "
                                                       "name the run's work with a new id")
            started = self._ctx(from_run).record().started
            names = workstreams.named_runs(st.changes)
            held = workstreams.of_run(started, from_run, names)
            if not held["implicit"]:
                raise EngineError("workstream.already_named", f"run {from_run} already belongs to {held.get('name')} ({held['id']})")
            store = self.project.store
            runs = [rid for rid in store.run_ids()
                    if workstreams.of_run(store.run(rid).first_data(), rid, names) == held]
            recipe = recipe or str(started.get("recipe") or "").split("@", 1)[0]
            optional = self.project.recipe(str(started.get("recipe"))).recipe.optional_roles()
            kept = sorted(set(started.get("records_active") or []) & optional)
            records_on = sorted(set(kept) | set(records_on or []))
            named_from = {"implicit": held["id"], "run": from_run, "runs": runs}
        after = workstreams.apply(st.in_force, workstream, name=name, recipe=recipe, records_on=records_on,
                                  records_off=records_off, bind=bind, paths=paths, remove=remove)
        if named_from is None:  # a run's own work keeps its records where that run put them
            from . import backlog

            after = backlog.own_folder(self.project, after, workstream, st.in_force)
        if workstreams.sha256(after) == st.sha256:
            raise EngineError("workstream.unchanged", "the workstream already says that; nothing to change")
        items, after = self._adoptions(st.in_force, after)
        self._workstreams_checked(after)
        if any(i["needs_decision"] for i in items) and not approved:
            return self._adoption_needed(items, f"workstream set {workstream}")
        out = self._record_workstreams(st.in_force if st.recorded is not None else None, after, note, "set", workstream,
                                       named_from=named_from)
        self._record_adoption(items, out["decision_id"], rewrite=False)
        if items:
            out["obligations"] = {"workstreams": items, "needs_decision": any(i["needs_decision"] for i in items)}
        if not remove and "backlog" in after[workstream]["records"] and "backlog" not in (st.in_force.get(workstream) or {}).get("records", []):
            from . import backlog

            if offer := backlog.move_offer(self, workstream):
                out["move_offer"] = offer
        return out

    def workstream_confirm(self, note: str, *, approved: bool = False) -> dict[str, Any]:
        """Record project.yaml's workstreams, edited by hand, as the owner's decision (their words). A hand edit that
        changes a workstream's recipe version is an adoption, as with ``workstream set`` (§14.2; U4)."""
        self._workstream_note(note)
        st = self.project.workstream_state()
        if st.state != "edited":
            raise EngineError("workstream.nothing_to_confirm", "project.yaml holds the recorded workstreams; there is no edit to confirm")
        items, after = self._adoptions(st.recorded or {}, st.file)
        self._workstreams_checked(after)
        if any(i["needs_decision"] for i in items) and not approved:
            return self._adoption_needed(items, "workstream confirm")
        out = self._record_workstreams(st.recorded, after, note, "confirm", None, write=after != st.file)
        self._record_adoption(items, out["decision_id"], rewrite=False)
        if items:
            out["obligations"] = {"workstreams": items, "needs_decision": any(i["needs_decision"] for i in items)}
        return out

    def _adoptions(self, before: dict[str, Any], after: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
        """For each workstream whose recipe version changes from ``before`` to ``after`` (same recipe id), its
        obligations report (§14.4), and ``after`` with its entry rewritten for the new version's names (Q5). A version
        that would move an established bundle is refused (``workstream.bundle_moved``)."""
        from . import obligations

        items: list[dict[str, Any]] = []
        out = dict(after)
        for wid, a1 in after.items():
            b0 = before.get(wid)
            if b0 is None or b0["recipe"] == a1["recipe"] or b0["recipe"].split("@", 1)[0] != a1["recipe"].split("@", 1)[0]:
                continue
            frm, to = self.project.recipe(b0["recipe"]), self.project.recipe(a1["recipe"])
            if frm.recipe.ref == to.recipe.ref:
                continue
            item = obligations.compare(self.project, frm, to, wid, b0, name=a1["name"], pinned="@" in a1["recipe"])
            moved = obligations.bundle_moves(self.project, item)
            if moved:
                raise EngineError("workstream.bundle_moved", f"{to.recipe.ref} would move {', '.join(moved)}, a set of files "
                                  f"{a1['name']} keeps, to another folder; a bundle stays in its folder (keep it there through "
                                  "this body of work's paths, or stay on the current version)")
            items.append(item)
            out[wid] = obligations.adopted_entry(a1, frm.recipe, to.recipe, self.project.role_aliases(to.recipe.id))
        return items, out

    @staticmethod
    def _adoption_needed(items: list[dict[str, Any]], command: str) -> dict[str, Any]:
        """``needs_owner`` with the report: adopting changes an active obligation (U4); nothing is changed."""
        from . import obligations

        report = {"recipe": items[0]["to"].split("@", 1)[0], "to": items[0]["to"], "workstreams": items, "needs_decision": True}
        return {"needs_owner": True, "changed": False, "obligations": {**report, "text": obligations.text(report)},
                "message": f"this changes records a body of work relies on; show the owner what changes, then repeat "
                           f"`{command}` with --approved and their words"}

    @staticmethod
    def _workstream_note(note: str | None) -> None:
        if not (note or "").strip():
            raise EngineError("workstream.note", "a change to a body of work needs the owner's words (--note), recorded verbatim")

    def _workstream_standing_paths(self, value: dict[str, Any]) -> Callable[[str, Any], dict[str, str]]:
        """``(workstream id, loaded recipe) -> {role: path}`` for its active standing records, over its paths."""
        from . import documents, workstreams

        def paths(wid: str, loaded: Any) -> dict[str, str]:
            entry = value.get(wid)
            r = loaded.recipe.with_records(workstreams.active_records(loaded.recipe, entry))
            variables = {"paths": workstreams.paths_for(self.project.config.paths, entry), "project": self.project.config.project}
            out = {}
            for o in r.standing_outputs():
                if o.bundle:  # a bundle has one history whoever keeps it, written only by its steward (§8.9): shared by handover
                    continue
                p = documents.standing_path(r, o, variables, self.project.root)
                if p is not None:
                    out[o.role] = p
            return out

        return paths

    def _workstreams_checked(self, value: dict[str, Any]) -> None:
        """Refuse a configuration that names unknown recipes, records or roles, or gives two workstreams one standing path."""
        from . import documents, workstreams

        def bind_check(recipe: Any, role: str, paths: list[str]) -> None:
            documents.check_binding(self.project.store, recipe, role, paths)

        found = workstreams.problems(value, self.project.recipe, self._workstream_standing_paths(value), bind_check,
                                     self.project.role_aliases)
        found += self._bundle_problems(value)
        if found:
            codes = [c for c in ("workstream.path_shared", "bundle.path", "bundle.overlap") if all(c in f for f in found)]
            code = codes[0] if codes else "workstream.invalid"
            raise EngineError(code, "; ".join(found))

    def _record_workstreams(self, before: dict[str, Any] | None, after: dict[str, Any], note: str, decision: str,
                            workstream: str | None, *, write: bool = True, named_from: dict[str, Any] | None = None) -> dict[str, Any]:
        from . import workstreams
        from .locks import project_lock
        from .project import PROJECT_FILE

        changes = workstreams.differences(before, after)
        path = self.project.baton / PROJECT_FILE
        with project_lock(self.project.baton):
            plog = self.project.store.project_log()
            decision_id = f"d{len(plog.events()) + 1}"
            if write:
                workstreams.write(path, after)
            sha = self.project.store.project_cas.put(canonical_json(after).encode("utf-8"))
            plog.append("human_decision", actor="human", data={
                "kind": "workstream", "decision": decision, "note": note, "decision_id": decision_id,
                **({"workstream": workstream} if workstream else {}), "changes": changes, "recorded_by": self.director.actor})
            plog.append("workstream_set", actor="human", data={
                "workstream": workstream, "before": before, "after": after, "sha256": sha, "decision_id": decision_id,
                "changes": changes, **({"named_from": named_from} if named_from else {})})
        self.project.reload_config()
        out = {**self.workstreams(), "decision_id": decision_id, "changes": changes}
        cp = self._project_checkpoint(f"workstreams {'changed' if decision == 'set' else 'confirmed'} ({decision_id})", extra=[path])
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    # -- action permissions (§13.7) ------------------------------------------

    def push(self, *, approved: bool = False, note: str | None = None) -> dict[str, Any]:
        """Push the current branch under ``permissions.push``.

        The commits being pushed are sorted into ``docs_only`` / ``after_verified`` /
        ``other`` (``permissions.py``). ``deny`` is refused and never attempted; ``ask``
        records ``permission_requested`` and returns ``needs_owner``; the owner's approval is
        the same call with ``approved`` and their words. An allowed push records
        ``permission_used`` and commits that record first, so it travels with the push.
        """
        from . import gitops, permissions

        try:
            plan = permissions.plan_push(self.project.root, self.project.store, self.project.config.docs_only_globs)
        except gitops.GitError as e:
            raise EngineError("push.git", str(e)) from e
        if not plan.commits:
            return {"pushed": False, "reason": "nothing to push", **plan.summary(), "needs_owner": False}
        rule = permissions.rule_for(self.project.permissions_in_force(), "push", plan.category)
        out = self._permit("push", rule, plan.summary(), approved, note, label=f"push ({plan.category.replace('_', '-')})")
        if not out["granted"]:
            return out
        args = ["push", "--porcelain"] + (["--set-upstream"] if plan.upstream is None else []) + [plan.remote, f"HEAD:refs/heads/{plan.branch}"]
        proc = gitops.git(self.project.root, *args, check=False)
        if proc.returncode != 0:
            raise EngineError("push.failed", f"git push failed: {redact_text((proc.stderr or proc.stdout).strip())}")
        out["pushed"] = True
        return out

    def permission(self, action: str, detail: str | None = None, *, approved: bool = False, note: str | None = None) -> dict[str, Any]:
        """Check an action the Director takes outside the runtime (tag, merge, deploy, force_push).

        ``allow`` records ``permission_used`` and grants it; ``deny`` is refused; ``ask`` records
        ``permission_requested`` and returns ``needs_owner`` until the call is repeated with the
        owner's approval in their own words.
        """
        from . import permissions

        if action == "push":
            raise EngineError("permission.use_push", "the runtime does the pushing: use `baton push`, which checks permissions.push itself")
        try:
            rule = permissions.rule_for(self.project.permissions_in_force(), action)
        except ValueError as e:
            raise EngineError("permission.unknown_action", str(e)) from e
        return self._permit(action, rule, {"detail": detail} if detail else {}, approved, note, label=action.replace("_", "-"))

    def _permit(self, action: str, rule: str, detail: dict[str, Any], approved: bool, note: str | None, *, label: str) -> dict[str, Any]:
        from . import sme

        actor = self.director.actor
        base = {"action": action, "rule": rule, **detail}
        if rule == "deny":
            raise EngineError("permission.denied", f"{label} is denied by project.yaml permissions; it is never attempted")
        out: dict[str, Any] = {**base}
        if rule == "ask" and not approved:
            ev = sme.project_append(self.project, "permission_requested", base, actor=actor)
            cp = self._project_checkpoint(f"permission requested: {label}")
            out.update(granted=False, permission="ask", requested_seq=ev.seq, needs_owner=True,
                       message=f"{label} needs the owner's approval; repeat with --approved --note \"<the owner's words>\"")
            if cp is not None:
                out["checkpoint"] = cp.as_dict()
            return out
        data = dict(base)
        if rule == "ask":
            if not (note or "").strip():
                raise EngineError("permission.note", "an approval needs the owner's words (--note), recorded verbatim")
            log = self.project.store.project_log()
            decision_id = f"d{len(log.events()) + 1}"
            sme.project_append(self.project, "human_decision", {"kind": "permission", "action": action, "decision": "approve",
                                                                 "note": note, "decision_id": decision_id, **detail}, actor="human")
            data["decision_id"] = decision_id
            out["decision_id"] = decision_id
        ev = sme.project_append(self.project, "permission_used", data, actor=actor)
        cp = self._project_checkpoint(f"permission used: {label}")
        out.update(granted=True, permission="approved" if rule == "ask" else "allow", used_seq=ev.seq, needs_owner=False)
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    # -- explain (§10.6) -------------------------------------------------------

    def explain(self, run_id: str) -> dict[str, Any]:
        """Process facts only: what is done, where the run is, what remains at this level and what other levels would change.

        Never step outputs or artifacts: the Director can describe progress without loading subject matter.
        """
        st = self.status(run_id)
        ctx = self._ctx(run_id)
        cx = ctx.recipe.recipe.complexity
        multi = tailoring.is_multi(cx)
        ratings = st.get("ratings")
        if multi:
            # One table per combination that matters: the run's, and each one rating away from it (§5.5).
            full = build_plan(ctx.recipe, ratings=ratings) if ratings else build_plan(ctx.recipe)
            level = "*" if ratings else None
            by_level = {"*": [s for s in full.levels[0].steps if s.depth == 0]} if ratings else {}
            for axis, scale in (tailoring.scales(cx).items() if ratings else ()):
                for v in scale:
                    if v != ratings.get(axis):
                        alt = build_plan(ctx.recipe, ratings={**ratings, axis: v})
                        by_level[f"{axis} {v}"] = [s for s in alt.levels[0].steps if s.depth == 0]
            levels = list(by_level) or [None, None]  # unrated: what remains depends on triage
            titles = {s.path: s.title for lv in full.levels for s in lv.steps}
        else:
            level = st["level"]
            full = build_plan(ctx.recipe)
            levels = [lv.level for lv in full.levels]
            by_level = {lv.level: [s for s in lv.steps if s.depth == 0] for lv in full.levels}
            titles = {s.path: s.title for lv in full.levels for s in lv.steps}
        done = {"passed": [], "imported": [], "skipped": []}
        for path, info in st["steps"].items():
            if info.get("review_of"):
                continue
            state = info["state"]
            key = {"passed": "passed", "imported": "imported", "skipped": "skipped"}.get(state)
            if key:
                done[key].append({"step": path, "title": titles.get(path, path)})
        finished = {d["step"] for k in done.values() for d in k}
        current = by_level.get(level) if level is not None or None in by_level else None

        def remaining_at(lv: str | None) -> list[dict[str, Any]]:
            rows = []
            for s in by_level.get(lv, []):
                if not s.included or s.path in finished:
                    continue
                gates = [g.type for g in s.gates if g.included]
                rows.append({"step": s.path, "title": s.title, "kind": s.kind, "state": st["steps"].get(s.path, {}).get("state"),
                             "gates": gates, **({"group": s.group} if s.group else {})})
            return rows

        remaining = remaining_at(level) if current is not None else []
        other_levels: dict[str, Any] = {}
        if level is not None and len(levels) > 1:
            here = {s.path for s in by_level[level] if s.included}
            for lv in levels:
                if lv == level:
                    continue
                there = {s.path for s in by_level[lv] if s.included}
                other_levels[lv] = {"adds": sorted(there - here), "drops": sorted(here - there)}
        branches: list[str] = []
        for r in remaining:
            if "human" in r["gates"]:
                branches.append(f"{r['step']}: the owner approves or rejects (a rejection sends it back for another attempt)")
            if "review" in r["gates"] or "findings" in r["gates"]:
                branches.append(f"{r['step']}: open blocking findings send the work back before it can pass")
            if r.get("group") and r["group"].get("max_iterations"):
                branches.append(f"{r['step']}: repeats until its judges pass, at most {r['group']['max_iterations']} iterations, then the owner decides")
        if multi and not ratings:
            branches.append(f"triage rates the work on its axes ({', '.join(tailoring.scales(cx))}); the ratings decide which steps and gates run")
        elif level is None and len(levels) > 1 and levels[0] is not None:
            branches.append(f"triage sets the level ({', '.join(levels)}); the level decides which steps and gates run")
        position = {
            "running": [r["step_path"] for r in st["running"]], "queued": [q["step_path"] for q in st["queued"]],
            "ready": st["ready"], "stale": [x["step_path"] for x in st["stale"]],
            "owner_decisions": [{"ref": p["ref"], "kind": p["kind"]} for p in st["pending_decisions"]],
            "groups": {g: i["summary"] for g, i in st["groups"].items()},
        }
        at = f" rated {tailoring.describe(ratings)}" if multi and ratings else (f" at level {level}" if level and not multi else "")
        here = "these ratings" if multi else "this level"
        lines = [f"{run_id} ({st['title'] or 'untitled'}), recipe {st['recipe']}" + at + f": {st['state']}."]
        for k, label in (("passed", "Done"), ("imported", "Imported from the prior process"), ("skipped", f"Skipped at {here}")):
            if done[k]:
                lines.append(f"{label}: " + ", ".join(d["step"] for d in done[k]) + ".")
        for k, label in (("running", "Running"), ("queued", "Queued for the working tree"), ("ready", "Ready to dispatch"), ("stale", "Stale")):
            if position[k]:
                lines.append(f"{label}: " + ", ".join(position[k]) + ".")
        for g, summary in position["groups"].items():
            lines.append(f"{g}: {summary}.")
        if position["owner_decisions"]:
            lines.append("Waiting on the owner: " + ", ".join(d["ref"] for d in position["owner_decisions"]) + ".")
        checks = {path: info["checks"] for path, info in st["steps"].items() if info.get("checks")}
        for path, rows in checks.items():
            for c in rows:
                lines.append(f"Check {path} (gate {c['gate']}): ran {c['execution']}, report {c['report']}, verdict {c['verdict']}, "
                             f"clearance {c['clearance']}. {c['text']}")
        if st["state"] == "active":
            todo = [r["step"] for r in remaining if r["step"] not in position["ready"] and r["step"] not in position["running"]]
            if multi and not ratings:
                lines.append("The ratings are not set yet; what remains depends on triage.")
            elif level is None and len(levels) > 1 and levels[0] is not None:
                lines.append("The level is not set yet; what remains depends on triage.")
            elif todo:
                lines.append(f"Still to come at {here}: " + ", ".join(todo) + ".")
        for lv, diff in other_levels.items():
            bits = ([f"adds {', '.join(diff['adds'])}"] if diff["adds"] else []) + ([f"drops {', '.join(diff['drops'])}"] if diff["drops"] else [])
            if bits:
                lines.append(f"At {lv}: " + "; ".join(bits) + ".")
        lines += [f"Possible: {b}." for b in branches]
        for lk in st.get("locks") or []:
            lines.append(f"Locked: the {lk['files']} file(s) matching {', '.join(lk['globs'])}, approved at {lk['step_path']} "
                         f"(decision {lk.get('decision_id') or '?'}); a later change waits on the owner"
                         + (" or fails the step" if lk["mode"] == "fail" else "")
                         + (f". Changed since: {', '.join(lk['changed'])}" if lk.get("changed") else "") + ".")
        if multi:
            extra_rt: dict[str, Any] = {"level": None, "levels": [], "ratings": ratings, "axes": tailoring.scales(cx)}
        else:
            extra_rt = {"level": level, "levels": levels}
        if st.get("drafts"):  # records handed on only once accepted (§10.4; Decision 0238)
            lines += ["", "Handed on once accepted:"] + [f"  {d['set']}: {d['text']}" for d in st["drafts"]]
        return {"run_id": run_id, "title": st["title"], "recipe": st["recipe"], "state": st["state"], **extra_rt,
                "done": done, "position": position, "remaining": remaining, "other_levels": other_levels, "branches": branches,
                **({"locks": st["locks"]} if st.get("locks") else {}), **({"checks": checks} if checks else {}),
                **({"drafts": st["drafts"]} if st.get("drafts") else {}),
                "text": "\n".join(lines), "pending_decisions": st["pending_decisions"], "needs_owner": st["needs_owner"]}

    def _observed_fact(self, worker: str, resolved: Any) -> None:
        """A harness CLI found only through ``path.search`` is an observed platform fact (§6.2, §12.3)."""
        from . import sme

        if resolved is None or not resolved.how.startswith("search:"):
            return
        text = f"{worker}: `{Path(resolved.executable).name}` resolves to {resolved.executable} via {resolved.how[7:]} on this host"
        if sme.fact_known(self.project.baton, text):
            return
        sme.add_fact(self.project.baton, text, "runtime", self.project.store.clock(), observed=True)
        sme.project_append(self.project, "platform_fact_recorded", {"fact": text, "source": "runtime", "observed": True})

    def feedback(self, kind: str, text: str, run_id: str | None = None, step_path: str | None = None,
                 gate: str | None = None, informed_owner: bool = False, *, fix_in: str | None = None,
                 evidence: list[str] | None = None, owner_words: str | None = None,
                 director_harness: str | None = None, director_model: str | None = None,
                 clarified_before: str | None = None, clarified_after: str | None = None,
                 owner_reply: str | None = None, report: str | None = None, request: str | None = None) -> dict[str, Any]:
        """Record process feedback, a case (§12.4). A report that a blocking gate or approval was skipped outside
        Baton (``skipped_step``) is surfaced to the owner at once: ``on_needs_human`` fires and a notice
        stays pending (``decide <run> skip:<seq> acknowledge``) until the owner acknowledges it.

        The keyword fields make it a case (change 2026-11-self-improvement, D1): where its fix lives, the evidence,
        the owner's words, the Director's harness and model when it is about the Director, the "Is that clearer?"
        check, and the repro bundle written for it.
        """
        from . import docs, sme, supervisor

        if kind not in sme.FEEDBACK_KINDS or kind in sme.DETECTOR_KINDS:
            allowed = [k for k in sme.FEEDBACK_KINDS if k not in sme.DETECTOR_KINDS]
            raise EngineError("feedback.bad_kind", f"kind must be one of {', '.join(allowed)}, got {kind!r}")
        if not text.strip():
            raise EngineError("feedback.empty", "feedback needs text")
        if fix_in is not None and fix_in not in sme.FIX_IN:
            raise EngineError("feedback.bad_fix_in", f"--fix-in must be one of {', '.join(sme.FIX_IN)}, got {fix_in!r}")
        clarified = {k: v for k, v in (("before", clarified_before), ("after", clarified_after), ("owner_reply", owner_reply)) if v}
        if clarified and (kind != "confusing" or not (clarified_before and clarified_after)):
            raise EngineError("feedback.clarified", "the clarification check is recorded on a confusing case, with both the wording before and after")
        ctx = self._ctx(run_id) if run_id else None
        blocking = None
        if kind == "skipped_step":
            if ctx is None or not step_path:
                raise EngineError("feedback.needs_step", "a skipped_step report names the run and the step (--run, --step)")
            node = node_for(ctx.recipe, step_path)
            if not isinstance(node, Step):
                raise EngineError("feedback.unknown_step", f"{step_path} is not a step of run {run_id}")
            blocking = True
            if gate is not None:
                gi = _gate_index(node, gate)
                blocking = not node.gates[gi].advisory
        elif gate is not None:
            raise EngineError("feedback.gate", "--gate applies only to skipped_step reports")
        data: dict[str, Any] = {"kind": kind, "text": redact_text(text)}
        if run_id:
            data["run"] = run_id
        if step_path:
            data["step_path"] = step_path
            if ctx is not None:
                data["qualified"] = sme.qualified(ctx.recipe.recipe.ref, step_path)
        if gate is not None:
            data["gate"] = gate
        if informed_owner:
            data["informed_owner"] = True
        data["source"] = "director"
        if fix_in:
            data["fix_in"] = fix_in
        ev = [x.strip() for x in evidence or [] if x.strip()]
        if ev:
            data["evidence"] = ev
        if owner_words:
            data["owner_words"] = redact_text(owner_words)  # verbatim but for secrets, as notes are (§13.8)
        if director_harness or director_model:
            data["director"] = {k: v for k, v in (("harness", director_harness), ("model", director_model)) if v}
        if clarified:
            data["clarified"] = {k: redact_text(v) for k, v in clarified.items()}
        if report:
            data["report"] = report
        if request:
            data["request"] = request
        fb = sme.project_append(self.project, "process_feedback", data, actor=self.director.actor)
        out: dict[str, Any] = {"recorded": True, "seq": fb.seq}
        if kind == "skipped_step":
            assert ctx is not None
            skip = sme.project_append(self.project, "step_skip_recorded", {
                "feedback_seq": fb.seq, "run": run_id, "step_path": step_path, "gate": gate, "blocking": blocking,
                "surfaced": blocking, "informed_owner": informed_owner,
            })
            if blocking:
                ref = f"skip:{skip.seq}"
                out["notice"] = ref
                st = ctx.log.state().step(step_path or "")
                fired = supervisor.fire_hooks(self.project, {
                    "run_id": run_id, "step_path": step_path, "outcome": "needs_human", "needs_owner": True, "classification": None,
                    "director": self._holder(ctx),
                    "dispatch_id": None, "step_state": st.state, "record": str(ctx.run_dir / "docs" / f"{step_path}.md"),
                })
                with self._run_lock(ctx.run_id):
                    for d in fired:
                        ctx.log.append("completion_hook_fired" if d.get("ok") else "completion_hook_failed", data={**d, "notice": ref})
                    docs.write_records(ctx)
                out["hooks"] = fired
                out["pending_decisions"] = self._pending(ctx)
                out["needs_owner"] = True
        cp = self._project_checkpoint(f"process feedback ({kind})")
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    def report(self, run_id: str, step_path: str | None = None, case: int | None = None, title: str | None = None) -> dict[str, Any]:
        """Write a repro bundle for a Baton problem in a run (change 2026-11-self-improvement, D2). Records nothing."""
        from . import report

        ctx = self._ctx(run_id)
        try:
            c = report.case_event(self.project, case) if case is not None else None
            return report.write(self.project, ctx, step_path, c, title)
        except report.ReportError as e:
            raise EngineError(e.code, str(e)) from e

    # consultations

    def _sme_routing(self, subject: str, ctx: RunContext | None) -> tuple[Any, Any, list[dict[str, Any]], list[dict[str, Any]]]:
        from . import sme
        from .vocab import DEFAULT, load

        recipe = ctx.recipe if ctx is not None else None
        vocab = recipe.vocab if recipe is not None else load(DEFAULT)
        req = sme.requirements(subject, recipe, vocab)
        cfg = self.project.config.sme.get(subject)  # type: ignore[call-overload]
        el, ex = sme.eligible(subject, req, self.project.profiles(), vocab, cfg.preferred_profiles if cfg else [])
        return req, vocab, el, ex

    def sme_eligible(self, subject: str, run_id: str | None = None) -> dict[str, Any]:
        """The profiles that may answer as this subject's expert, in order, and those excluded with reasons."""
        from . import sme

        if subject not in sme.SUBJECTS:
            raise EngineError("sme.bad_subject", f"subject must be one of {', '.join(sme.SUBJECTS)}")
        from . import supervisor

        req, _v, el, ex = self._sme_routing(subject, self._ctx(run_id) if run_id else None)
        self._show_reasoning(el, req, sme.workspace_mode(req))
        cfg = self.project.config.effort
        # A turn gets the default band and is never extended; an expert is never a person (decision 0045).
        wake = supervisor.wake_info(self.project, cfg.seconds(cfg.default), False, what="the expert's answer comes back", director=self.director.id)
        return {"subject": subject, "requires": req.model_dump(exclude_none=True), "eligible": el, "excluded": ex, "wake": wake}

    def _sme_locked(self, run_id: str | None, body: Callable[[], dict[str, Any]]) -> dict[str, Any]:
        """Run ``body`` holding the run's lease and lock (run consultations) or the project lock."""
        from .locks import project_lock

        if run_id is not None:
            return self._mutate(run_id, lambda _ctx: body(), allow_closed=True)
        with project_lock(self.project.baton):
            return body()

    def ask_sme(self, subject: str, question: str, refs: list[str] | None = None, *, run_id: str | None = None, mode: str = "relay",
                worker: str | None = None, contact: str | None = None, wait: bool = False, timeout: float | None = None) -> dict[str, Any]:
        """Consult an expert by subject (§12.1). ``relay`` dispatches a turn; ``handoff`` returns a prompt to paste elsewhere."""
        from . import sme

        if subject not in sme.SUBJECTS:
            raise EngineError("sme.bad_subject", f"subject must be one of {', '.join(sme.SUBJECTS)}, got {subject!r}")
        if mode not in sme.MODES:
            raise EngineError("sme.bad_mode", f"mode must be relay or handoff, got {mode!r}")
        if not question.strip():
            raise EngineError("sme.no_question", "a consultation needs a question")
        if run_id is not None:
            self._ctx(run_id)  # the run must exist
        c_id = sme.new_id()
        try:
            if mode == "handoff":
                return self._sme_handoff(c_id, subject=subject, run_id=run_id, contact=contact, refs=list(refs or []), question=question)
            return self._sme_turn(c_id, 1, subject=subject, run_id=run_id, question=question, refs=list(refs or []), contact=contact,
                                  attach=[], worker=worker, wait=wait, timeout=timeout)
        except sme.SmeError as e:
            raise EngineError(e.code, str(e)) from e

    def sme_followup(self, c_id: str, question: str | None = None, refs: list[str] | None = None, attach: list[str] | None = None,
                     *, worker: str | None = None, wait: bool = False, timeout: float | None = None) -> dict[str, Any]:
        """The next relay turn (§12.1): the prior turns plus new refs, a new question, or attachments (e.g. a person's reply)."""
        from . import sme

        try:
            w = sme.locate(self.project, c_id)
            cons = sme.consultation(w.log.events(), c_id)
            if cons["turns"] and cons["turns"][-1]["answer"] is None:
                raise sme.SmeError("sme.in_flight", f"{c_id} turn {cons['turns'][-1]['turn']} has no answer yet (wait for it)")
            if not (question or refs or attach):
                raise sme.SmeError("sme.empty_followup", "a follow-up needs a question, refs, or an attachment")
            if worker is None and cons["turns"]:
                worker = cons["turns"][-1]["requested"].get("worker")
                req, _v, el, _x = self._sme_routing(cons["subject"], self._ctx(w.run_id) if w.run_id else None)
                if worker not in [e["profile"] for e in el]:
                    worker = None
            turn = (cons["turns"][-1]["turn"] + 1) if cons["turns"] else 1
            return self._sme_turn(c_id, turn, subject=cons["subject"], run_id=w.run_id, question=question, refs=list(refs or []),
                                  contact=cons.get("contact"), attach=list(attach or []), worker=worker, wait=wait, timeout=timeout)
        except sme.SmeError as e:
            raise EngineError(e.code, str(e)) from e

    def _sme_turn(self, c_id: str, turn: int, *, subject: str, run_id: str | None, question: str | None, refs: list[str],
                  contact: str | None, attach: list[str], worker: str | None, wait: bool, timeout: float | None) -> dict[str, Any]:
        import secrets

        from . import adapters, sme, supervisor
        from .profiles import SetupError, build_env

        att_items = sme.attachments(attach, contact, self.project.root)  # read before any lock (paths are the caller's)

        def body() -> dict[str, Any]:
            ctx = self._ctx(run_id) if run_id else None
            req, _vocab, el, ex = self._sme_routing(subject, ctx)
            names = [e["profile"] for e in el]
            chosen = worker or (names[0] if names else None)
            if chosen is None:
                why = "; ".join(f"{x['profile']}: {'; '.join(x['reasons'])}" for x in ex) or "no worker profiles on this machine"
                raise sme.SmeError("sme.no_eligible_worker", f"no profile can answer as the {subject} expert ({why})")
            if chosen not in names:
                why = next(("; ".join(x["reasons"]) for x in ex if x["profile"] == chosen), "no such profile on this machine")
                raise sme.SmeError("sme.ineligible", f"{chosen} cannot answer as the {subject} expert: {why}")
            profile = self.project.profiles()[chosen]
            adapter = adapters.get(profile.adapter)
            src = sme.Sources(self.project, ctx)
            items, auto = sme.assemble(src, subject, refs)
            w = sme.where(self.project, c_id, run_id)
            cons = sme.consultation(w.log.events(), c_id)
            prior = sme.prior_items(w, cons, turn)
            idx = sme.index(src, subject, set(refs) | set(auto))
            mode = sme.workspace_mode(req)
            workspace = self.project.root if mode != "none" else None
            tdir = sme.turn_dir(w, turn)
            try:
                adapter.check_profile(profile)
                env = build_env(profile, home=self.project.home, packet_dir=tdir / "packet", result_dir=tdir / "result",
                                workspace=workspace, config_home_var=adapter.config_home_var, resolve=adapter.needs_executable)
            except SetupError as e:
                raise sme.SmeError(e.code, str(e)) from e
            cfg = self.project.config.effort
            band_s = cfg.seconds(cfg.default)
            deadline = supervisor.fmt(self.project.store.clock() + timedelta(seconds=band_s))
            sel = [i for i in items if i.ref in refs]
            aut = [i for i in items if i.ref not in refs]
            built = sme.build_packet(
                w, consultation_id=c_id, turn=turn, subject=subject, question=question, contact=contact,
                groups={"prior": prior, "attachments": att_items, "selected": sel, "auto": aut}, idx=idx, worker=chosen, profile=profile,
                deadline=deadline, workspace=mode, recipe=ctx.recipe.recipe.ref if ctx else None,
            )
            dispatch_id = f"d_{secrets.token_hex(4)}"

            def ents(group: str) -> list[dict[str, Any]]:
                return [{k: e[k] for k in ("ref", "label", "path", "sha256")} for e in built.entries if e["group"] == group]

            data: dict[str, Any] = {
                "consultation": c_id, "turn": turn, "subject": subject, "mode": "relay", "question": redact_text(question or ""),
                "refs": ents("selected"), "auto": ents("auto"), "attachments": ents("attachments"), "index": len(idx),
                **{("worker" if k == "profile" else k): v for k, v in identity_record(chosen, profile).items()},
                "packet_sha256": built.sha256, "dispatch_id": dispatch_id, "deadline": deadline, "workspace": mode,
                "env": env.describe(),
            }
            if run_id:
                data["run"] = run_id
            if contact:
                data["contact"] = redact_text(contact)
            tools = self._tool_plan(profile, req, mode)
            if tools is not None:
                data["tools"] = tools.describe()
            level = self._reasoning_plan(profile, req, mode)
            if level is not None:
                data["reasoning"] = level.describe()
            w.log.append("sme_requested", actor=self.director.actor, data=data)
            argv = adapter_argv(adapter, profile, built, workspace, mode, tools, level)
            if env.resolved is not None:
                argv = [env.resolved.executable, *argv[1:]]
            rel_baton = self.project.baton.resolve().relative_to(self.project.root.resolve()).as_posix()
            log_path = self.project.home / "logs" / (run_id or "project") / "sme" / c_id / f"turn-{turn}.log"
            spec = {
                "root": str(self.project.root), "home": str(self.project.home), "director": self.director.id,
                "run_id": run_id or "", "step_path": f"sme/{c_id}", "attempt": turn, "dispatch_id": dispatch_id,
                "worker": chosen, "adapter": adapter.name, "argv": argv, "env": env.env, "secret_names": env.secrets,
                "cwd": str(workspace or tdir), "log_path": str(log_path), "deadline": deadline, "band_s": band_s, "effort": cfg.default,
                "extend_once": False, "check_tree": getattr(adapter, "touches_files", False),
                "exclude": [f"{rel_baton}/runs", f"{rel_baton}/project"],
                "sme": {"consultation": c_id, "turn": turn, "run": run_id, "packet_sha256": built.sha256},
            }
            proc = supervisor.spawn(spec, log_path.with_suffix(".supervisor.log"))
            marker = supervisor.await_start(self.project.baton, dispatch_id, proc)
            out = {"consultation": c_id, "turn": turn, "subject": subject, "run_id": run_id, "worker": chosen, "dispatch_id": dispatch_id,
                   "packet": str(built.dir), "packet_sha256": built.sha256, "deadline": deadline, "warnings": []}
            if marker is None:
                w.log.append("sme_answered", data={"consultation": c_id, "turn": turn, "status": "failed", "classification": "platform",
                                                   "code": "supervisor_failed", "reasons": ["the supervisor did not start"]})
                out["state"] = "failed"
            elif supervisor.wake_path(self.project, self.director.id) is None:
                out["warnings"].append(f"{supervisor.NO_WAKE_WARNING}; check with `baton sme {c_id}` or `baton sme {c_id} --wait`")
            return out

        out = self._sme_locked(run_id, body)
        if wait and out.get("state") != "failed":
            return {**out, **self.sme_status(c_id, wait=True, timeout=timeout)}
        return out

    def sme_complete(self, spec: dict[str, Any], child: Any, changes: list[str]) -> dict[str, Any] | None:
        """The supervisor's end of a consultation turn: record the answer (or why there is none), fire hooks."""
        from . import adapters, sme, supervisor
        from .locks import project_lock

        info = spec["sme"]
        c_id, turn, run_id = info["consultation"], info["turn"], info.get("run")
        lock = self._run_lock(run_id) if run_id else project_lock(self.project.baton)
        with lock:
            w = sme.where(self.project, c_id, run_id)
            cons = sme.consultation(w.log.events(), c_id)
            t = next((x for x in cons["turns"] if x["turn"] == turn), None)
            if t is None or t["answer"] is not None:
                return None
            signals = getattr(adapters.get(spec["adapter"]), "failure_signals", None)
            data = self._sme_outcome(w, turn, info["packet_sha256"], child, changes, signals)
            w.log.append("sme_answered", actor=f"worker:{spec['worker']}", data={"consultation": c_id, "turn": turn, **data})
        outcome = "answered" if data["status"] == "answered" else "failed"
        fired = supervisor.fire_hooks(self.project, {
            "run_id": run_id or "", "step_path": f"sme/{c_id}", "outcome": outcome, "classification": data.get("classification"),
            "dispatch_id": spec["dispatch_id"], "needs_owner": False, "step_state": data["status"], "record": str(sme.turn_dir(w, turn)),
            "director": spec.get("director") or self.director.id,
        })
        lock = self._run_lock(run_id) if run_id else project_lock(self.project.baton)
        with lock:
            for d in fired:
                w.log.append("completion_hook_fired" if d.get("ok") else "completion_hook_failed", data={**d, "consultation": c_id, "turn": turn})
        return data

    def _sme_outcome(self, w: Any, turn: int, packet_sha256: str, child: Any, changes: list[str], signals: Any) -> dict[str, Any]:
        from . import sme

        if changes:
            return {"status": "failed", "code": "workspace_modified", "changed": changes,
                    "reasons": [f"the expert changed the working tree ({', '.join(changes[:5])}); inspect it, Baton does not revert it"]}
        if child is not None and child.timed_out:
            return {"status": "failed", "classification": "subject", "code": "timeout", "reasons": [f"no answer within the time limit ({child.duration_s}s)"]}
        if (sme.turn_dir(w, turn) / "result" / "result.json").is_file():
            return sme.intake(w, turn, packet_sha256)
        cls = classify.classify_exit(child.exit_code, child.tail, signals) if child is not None else classify.supervisor_died()
        return {"status": "failed", "classification": cls["class"], "code": cls["code"], "reasons": [f"{cls['class']} failure ({cls['code']}): {cls['message']}"]}

    def sme_status(self, c_id: str, *, wait: bool = False, timeout: float | None = None) -> dict[str, Any]:
        """A consultation: turns, answers (text), the expert's artifacts, what it waits for. ``wait`` blocks for the latest answer."""
        import time

        from . import sme, supervisor
        from .locks import project_lock

        try:
            w = sme.locate(self.project, c_id)
        except sme.SmeError as e:
            raise EngineError(e.code, str(e)) from e
        end = None if timeout is None else time.monotonic() + timeout
        while True:
            cons = sme.consultation(w.log.events(), c_id)
            last = cons["turns"][-1] if cons["turns"] else None
            if last is None or last["answer"] is not None:
                break
            did = last["requested"].get("dispatch_id")
            lv = supervisor.liveness(self.project.baton, did)
            if lv.dead:
                # The supervisor is gone without recording the turn (§8.7 table): finish it here.
                if lv.worker_alive:
                    supervisor.kill_tree_pid(lv.marker["worker_pid"])
                lock = self._run_lock(w.run_id) if w.run_id else project_lock(self.project.baton)
                with lock:
                    cons2 = sme.consultation(w.log.events(), c_id)
                    if cons2["turns"][-1]["answer"] is None:
                        data = self._sme_outcome(w, last["turn"], last["requested"]["packet_sha256"], None, [], None)
                        w.log.append("sme_answered", data={"consultation": c_id, "turn": last["turn"], **data})
                supervisor.remove_marker(self.project.baton, did)
                continue
            if not wait or (end is not None and time.monotonic() >= end):
                break
            time.sleep(0.2)
        turns = []
        for t in cons["turns"]:
            a = t["answer"]
            entry: dict[str, Any] = {"turn": t["turn"], "question": t["requested"].get("question"), "worker": t["requested"].get("worker"),
                                     "refs": [r["ref"] for r in t["requested"].get("refs") or []], "auto": [r["ref"] for r in t["requested"].get("auto") or []],
                                     "attachments": [r["label"] for r in t["requested"].get("attachments") or []],
                                     "packet": str(sme.turn_dir(w, t["turn"]) / "packet")}
            if a is not None:
                entry["status"] = a["status"]
                if a.get("answer_sha256"):
                    entry["answer"] = json.loads(w.cas.read(a["answer_sha256"]))
                for k in ("reasons", "classification", "code", "awaiting"):
                    if a.get(k):
                        entry[k] = a[k]
                if a.get("artifacts"):
                    entry["artifacts"] = {n: str(sme.turn_dir(w, t["turn"]) / x["path"]) for n, x in a["artifacts"].items()}
            else:
                entry["status"] = "waiting_on_expert"
            turns.append(entry)
        return {"consultation": c_id, "subject": cons.get("subject"), "run_id": w.run_id, "contact": cons.get("contact"),
                "state": cons["state"], "turns": turns, "handoffs": cons["handoffs"], "promotions": cons["promotions"]}

    def sme_handoff(self, c_id: str) -> dict[str, Any]:
        """A copy-and-paste prompt to continue this consultation with the expert directly (§18 #17)."""
        from . import sme

        try:
            w = sme.locate(self.project, c_id)
            cons = sme.consultation(w.log.events(), c_id)
            refs: list[str] = []
            for t in cons["turns"]:
                refs += [r["ref"] for r in t["requested"].get("refs") or [] if r["ref"] not in refs]
            adapter = cons["turns"][-1]["requested"].get("adapter") if cons["turns"] else None
            return self._sme_handoff(c_id, subject=cons["subject"], run_id=w.run_id, contact=cons.get("contact"), refs=refs,
                                     question=None, adapter=adapter)
        except sme.SmeError as e:
            raise EngineError(e.code, str(e)) from e

    def _sme_handoff(self, c_id: str, *, subject: str, run_id: str | None, contact: str | None, refs: list[str],
                     question: str | None, adapter: str | None = None) -> dict[str, Any]:
        from . import sme

        def body() -> dict[str, Any]:
            ctx = self._ctx(run_id) if run_id else None
            req, _v, _el, _ex = self._sme_routing(subject, ctx)
            refusal = sme.handoff_refusal(req, adapter)
            if refusal:
                raise sme.SmeError("sme.handoff_refused", refusal)
            w = sme.where(self.project, c_id, run_id)
            cons = sme.consultation(w.log.events(), c_id)
            if question:
                cons["turns"] = [{"requested": {"question": question}}]
            items, _auto = sme.assemble(sme.Sources(self.project, ctx), subject, refs)
            prior = sme.prior_items(w, sme.consultation(w.log.events(), c_id), 10**9)
            text = sme.render_handoff(cons, subject, contact, items, prior)
            n = len(cons["handoffs"]) + 1
            path = sme.ensure_dir(w.dir) / ("handoff.md" if n == 1 else f"handoff-{n}.md")
            path.write_bytes(text.encode("utf-8"))
            sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
            data: dict[str, Any] = {"consultation": c_id, "mode": "handoff", "subject": subject, "question": redact_text(question or ""),
                                    "refs": [{"ref": i.ref, "label": i.label, "sha256": i.sha256} for i in items],
                                    "path": path.relative_to(self.project.root).as_posix(), "handoff_sha256": sha}
            if run_id:
                data["run"] = run_id
            if contact:
                data["contact"] = redact_text(contact)
            w.log.append("sme_requested", actor=self.director.actor, data=data)
            return {"consultation": c_id, "mode": "handoff", "path": str(path), "sha256": sha, "handoff": text}

        return self._sme_locked(run_id, body)

    def promote_sme(self, c_id: str, target: str, note: str, *, text: str | None = None, turn: int | None = None,
                    artifact: str | None = None, from_artifact: str | None = None, feed: str = "revision_inputs") -> dict[str, Any]:
        """Bring an expert's answer into the work with the owner's agreement (§12.2), recorded verbatim.

        ``decision``: a ``human_decision`` steps may reference as ``human.<decision_id>`` (needs a run);
        ``fact``: a platform fact; ``lesson``: ``.baton/process/lessons.md``; ``proposal``: a process
        proposal file under ``.baton/process/proposals/`` (applied as a new recipe version by its maintainer);
        ``revision``: a human revision of a published artifact (``artifact`` = ``<step_path>.<name>``; the
        content is the expert's artifact ``from_artifact``, else the answer or ``text``), written to its
        published path (§10.5).
        """
        from . import sme

        if target not in sme.PROMOTE_TARGETS:
            raise EngineError("sme.bad_target", f"target must be one of {', '.join(sme.PROMOTE_TARGETS)}, got {target!r}")
        if not note.strip():
            raise EngineError("sme.no_note", "promotion needs the owner's agreement in their own words (--note)")
        try:
            w = sme.locate(self.project, c_id)
        except sme.SmeError as e:
            raise EngineError(e.code, str(e)) from e
        cons = sme.consultation(w.log.events(), c_id)
        answered = [t for t in cons["turns"] if t["answer"] and t["answer"]["status"] == "answered"]
        chosen = next((t for t in answered if t["turn"] == turn), None) if turn is not None else (answered[-1] if answered else None)
        if turn is not None and chosen is None:
            raise EngineError("sme.no_answer", f"{c_id} has no answered turn {turn}")
        if target == "revision":
            return self._promote_revision(w, cons, chosen, c_id, note, text, artifact, from_artifact, feed)
        if artifact is not None or from_artifact is not None:
            raise EngineError("sme.bad_target", "--artifact and --from are only for target revision")
        if chosen is None and not (text or "").strip():
            raise EngineError("sme.no_answer", f"{c_id} has no recorded answer; give the content to promote with --text")
        content = text if (text or "").strip() else json.loads(w.cas.read(chosen["answer"]["answer_sha256"]))["answer"]
        content = redact_text(content)
        n = chosen["turn"] if chosen else None
        now = self.project.store.clock()
        promoted: dict[str, Any] = {"consultation": c_id, "turn": n, "target": target, "note": note,
                                    "content_sha256": hashlib.sha256(content.encode("utf-8")).hexdigest(), "edited": bool((text or "").strip())}
        out: dict[str, Any] = {"consultation": c_id, "target": target, "turn": n}
        if target == "decision":
            if w.run_id is None:
                raise EngineError("sme.decision_needs_run", "only a consultation about a run can be promoted to a decision of that run")

            def body(ctx: RunContext) -> dict[str, Any]:
                decision_id = f"d{ctx.log.state().last_seq + 1}"
                ctx.log.append("human_decision", actor="human", data={
                    "ref": f"sme:{c_id}", "kind": "sme", "decision": content, "note": note, "decision_id": decision_id,
                    "consultation": c_id, "turn": n, "recorded_by": self.director.actor,
                })
                ctx.log.append("sme_promoted", actor="human", data={**promoted, "decision_id": decision_id})
                return {"decision_id": decision_id, "reference": f"human.{decision_id}"}

            return {**out, **self._mutate(w.run_id, body, allow_closed=True)}
        source = f"expert consultation {c_id}" + (f" turn {n}" if n else "") + f"; owner: \"{redact_text(note)}\""
        if target == "fact":
            out["entry"] = sme.add_fact(self.project.baton, content, source, now)
            sme.project_append(self.project, "platform_fact_recorded", {"fact": content, "source": f"consultation {c_id}", "consultation": c_id,
                                                                        "turn": n, "note": note}, actor="human")
        elif target == "lesson":
            out["entry"] = sme.add_lesson(self.project.baton, content, f"consultation {c_id}", now)
        else:
            p = sme.write_proposal(self.project.baton, c_id, n or 0, content, note, cons.get("subject") or "?", now)
            out["path"] = str(p)
            promoted["path"] = p.relative_to(self.project.root).as_posix()

        def record() -> dict[str, Any]:
            w.log.append("sme_promoted", actor="human", data=promoted)
            return {}

        self._sme_locked(w.run_id, record)
        cp = self._project_checkpoint(f"expert answer {c_id} promoted ({target})")
        if cp is not None:
            out["checkpoint"] = cp.as_dict()
        return out

    def _promote_revision(self, w: Any, cons: dict[str, Any], chosen: Any, c_id: str, note: str, text: str | None,
                          artifact: str | None, from_artifact: str | None, feed: str) -> dict[str, Any]:
        from . import publish

        if w.run_id is None:
            raise EngineError("sme.revision_needs_run", "only a consultation about a run can be promoted to a revision of that run's artifact")
        if not artifact or "." not in artifact:
            raise EngineError("sme.revision_needs_artifact", "give the artifact to revise as --artifact <step_path>.<name>")
        step_path, name = artifact.rsplit(".", 1)
        if from_artifact is not None:
            turns = [chosen] if chosen is not None else []
            arts = ((turns[0]["answer"] or {}).get("artifacts") or {}) if turns else {}
            if from_artifact not in arts:
                raise EngineError("sme.no_artifact", f"{c_id} turn {chosen['turn'] if chosen else '?'} returned no artifact {from_artifact!r} (it has {sorted(arts) or 'none'})")
            content = w.cas.read(arts[from_artifact]["sha256"])
            try:
                content = redact_text(content.decode("utf-8")).encode("utf-8")
            except UnicodeDecodeError:  # expected: a binary artifact is kept as it is; there is no text to redact
                pass
        elif (text or "").strip():
            content = redact_text(text or "").encode("utf-8")
        elif chosen is not None:
            content = redact_text(json.loads(w.cas.read(chosen["answer"]["answer_sha256"]))["answer"]).encode("utf-8")
        else:
            raise EngineError("sme.no_answer", f"{c_id} has no recorded answer; give the content with --text or --from")
        n = chosen["turn"] if chosen else None

        def body(ctx: RunContext) -> dict[str, Any]:
            res = publish.ingest_sme(ctx, step_path, name, content, note=note, feed=feed, actor="human",
                                     extra={"recorded_by": self.director.actor, "consultation": c_id, "turn": n},
                                     decision={"ref": f"sme:{c_id}", "kind": "sme", "decision": "revision"})
            ctx.log.append("sme_promoted", actor="human", data={
                "consultation": c_id, "turn": n, "target": "revision", "note": note, "content_sha256": res["sha256"],
                "decision_id": res["decision_id"], "artifact": artifact, "path": res["path"], **({"from": from_artifact} if from_artifact else {}),
            })
            return res

        return {"consultation": c_id, "target": "revision", "turn": n, **self._mutate(w.run_id, body)}

    def detect(self) -> dict[str, Any]:
        from .adopt import detect

        return detect(self.project.root, home=self.project.home, director=self.director)

    def _active_adoption(self) -> str | None:
        for rid in self.project.store.run_ids():
            log = self.project.store.run(rid)
            ev = log.events()
            if ev and ev[0].data.get("kind") == "adoption" and log.state().state == "active":
                return rid
        return None

    def frame(self, words: str, *, list_as_accepted: bool = False) -> dict[str, Any]:
        """Start a framing run from the owner's goal in their words (§11.6), or report the one awaiting its decision.

        Framing reads every open item of the project's list, so a list with an edit the owner has not confirmed, or an
        item still waiting to be written, asks first (``needs_owner``); ``list_as_accepted`` is their choice to go on without."""
        from . import frame as framing
        from .project import slugify

        for rid in self.project.store.run_ids():
            log = self.project.store.run(rid)
            if framing.is_framing(log.events()) and log.state().state == "active":
                return {**framing.status(self, rid), "started": False}
        if not (words or "").strip():
            raise EngineError("frame.no_words", "framing starts from the owner's goal in their own words (--note)")
        listed = self.backlog()
        unsettled = {k: listed[k] for k in ("edited", "problems", "backlog_waiting") if listed.get(k)}
        if unsettled and not list_as_accepted:
            return {"framing": None, "state": "not started", "started": False, "needs_owner": True, "list": unsettled,
                    "next": ("the project's list is not settled, and framing reads all of it: say what differs or still waits, and ask once whether to settle it "
                             "first (`baton backlog`, `baton backlog accept`) or go on with the list as last accepted (`baton frame --list-as-accepted`)")}
        inputs = framing.inputs_for(self.project, words, framing.FRAME_RECIPE)
        ctx = start(self.project.store, self.project.recipe(framing.FRAME_RECIPE), inputs, title=inputs["title"],
                    project=self.project.variables(), actor=self.director.actor,
                    work_item={"kind": "framing", "slug": slugify(inputs["title"]), "branch": self.project.branch()})
        leases = self._leases(ctx)
        leases.ensure()
        self._after(ctx, leases, 0, {})
        return {**framing.status(self, ctx.run_id), "started": True}

    def frame_status(self, run_id: str) -> dict[str, Any]:
        from . import frame as framing

        return framing.status(self, run_id)

    def adopt(self, recipe: str | None = None, *, crosswalk: str | None = None, scope: list[str] | None = None) -> dict[str, Any]:
        """Start an adoption run (§11.1), or report the one in progress. With no recipe and no run in progress, start
        nothing and say how to find or build the recipe (Decision: 0136)."""
        from . import adopt as ad

        active = self._active_adoption()
        if active is not None:
            return {**self.adoption_status(active), "started": False}
        if not recipe:
            situation = ad.detect(self.project.root, home=self.project.home, director=self.director, machine=False)
            return {"state": "recipe_needed", "started": False, "situation": {"project": situation["project"], "runs": situation["runs"]},
                    "steps": list(ad.RECIPE_NEEDED_STEPS), "next": ad.RECIPE_NEEDED_NEXT}
        ref = self.vendor(recipe)["recipe"] if Path(recipe).is_dir() else self.project.resolve_ref(recipe)
        loaded = self.project.recipe(ref)
        root = self.project.root
        files = ad.scope_files(root, scope)
        counts = ad.check_scope(files)
        cw = ad.load_crosswalk(crosswalk, loaded, root) if crosswalk else None
        situation = ad.detect(root, home=self.project.home, director=self.director, machine=False)
        inputs: dict[str, Any] = {
            "title": f"Adopt {root.name} into {ref}", "recipe": ad.recipe_summary(loaded), "candidates": ad.match_candidates(cw, files, root),
            "scope": list(scope or ["."]), "situation": {"project": situation["project"], "runs": situation["runs"]},
        }
        if cw is not None:
            inputs["crosswalk"] = cw
        from .project import slugify

        work_item = {"kind": "adoption", "slug": slugify(f"adopt-{ref}"), "branch": self.project.branch(), "adoption_of": ref}
        if cw is not None:
            work_item["crosswalk"] = cw["id"]
        ctx = start(self.project.store, self.project.recipe(ad.ADOPT_RECIPE), inputs, title=inputs["title"], project=self.project.variables(),
                    actor=self.director.actor, work_item=work_item)
        ctx.log.append("situation_detected", data={"situation": inputs["situation"], "scope": {"paths": inputs["scope"], **counts}, "recipe": ref,
                                                   **({"crosswalk": cw["id"]} if cw else {}), "candidates": len(inputs["candidates"])})
        leases = self._leases(ctx)
        leases.ensure()
        self._after(ctx, leases, 0, {})
        return {**self.adoption_status(ctx.run_id), "started": True}

    def adoption_status(self, adoption: str) -> dict[str, Any]:
        """Where an adoption stands: research, the work-item runs and their triage, the baseline."""
        from .adopt import baseline_path

        ctx = self._ctx(adoption)
        started = ctx.record().started
        if started.get("kind") != "adoption":
            raise EngineError("adopt.not_adoption", f"run {adoption} is not an adoption run")
        st = self.status(adoption)
        rr = ctx.record().last("research_recorded")
        items: dict[str, Any] = {}
        pending_triage = []
        for key, rid in sorted((rr.data.get("runs") if rr else {}).items()):
            wst = self.status(rid)
            cx = self.project.recipe_for_run(rid).recipe.complexity
            tri = wst["steps"].get(cx.triage_step, {}).get("state") if cx else None
            items[key] = {"run_id": rid, "title": wst["title"], "state": wst["state"], "triage": tri}
            if cx and wst["state"] == "active" and tri != "passed":
                pending_triage.append(f"{rid} {cx.triage_step}")
        bp = baseline_path(self.project.baton, adoption)
        research = st["steps"]["research"]["state"]
        if st["state"] != "active":
            nxt = "adoption finished"
        elif research != "passed":
            nxt = f"dispatch research (`baton eligible {adoption} research`)"
        elif pending_triage:
            nxt = "dispatch triage in each work-item run: " + ", ".join(pending_triage)
        elif bp.is_file():
            nxt = f"the owner reviews {bp.relative_to(self.project.root).as_posix()}, then `baton establish-baseline {adoption} --note \"<their words>\"`"
        else:
            nxt = "waiting for the baseline proposal"
        return {
            "adoption": adoption, "recipe": started.get("adoption_of"), "crosswalk": started.get("crosswalk"), "state": st["state"],
            "research": research, "runs": items, "history": (rr.data.get("history") if rr else []) or [], "gaps": (rr.data.get("gaps") if rr else []) or [],
            "baseline": bp.relative_to(self.project.root).as_posix() if bp.is_file() else None, "next": nxt,
            "ready": st["ready"], "pending_decisions": st["pending_decisions"], "needs_owner": st["needs_owner"],
        }

    def _adoption_progress(self, ctx: RunContext) -> list[Path]:
        """After a change to an adoption or work-item run: start the work-item runs, then write the baseline proposal (§11.1).

        Returns the files and run directories the checkpoint must commit with this run.
        """
        from . import adopt as ad

        started = ctx.record().started
        if started.get("kind") == "adoption":
            actx = ctx
        elif started.get("adoption"):
            actx = self._ctx(started["adoption"]["run"])
        else:
            return []
        if actx.log.state().state != "active" or not awaiting_baseline(actx.log.events(), kind="adoption"):
            return []
        if actx.log.state().step("research").state != "passed":
            return []
        extra: list[Path] = []
        rr = actx.record().last("research_recorded")
        if rr is None:
            if actx is not ctx:
                return []
            extra += self._start_work_items(actx)
            rr = actx.record().last("research_recorded")
        bp = ad.baseline_path(self.project.baton, actx.run_id)
        if bp.is_file():
            return extra
        runs = {}
        for key, rid in (rr.data.get("runs") or {}).items():
            rctx = ctx if rid == ctx.run_id else self._ctx(rid)
            if rctx.log.state().state != "active":
                continue
            cx = rctx.recipe.recipe.complexity
            if cx is not None and rctx.log.state().step(cx.triage_step).state != "passed":
                return extra  # still being triaged
            runs[key] = rctx
        research = json.loads(actx.log.cas.read(actx.record().registered("research")["output_sha256"]))
        doc = ad.propose(self.project, actx, research, runs, rr.data.get("history") or [], rr.data.get("gaps") or [])
        from .locks import project_lock

        with project_lock(self.project.baton):
            ad.write_baseline(bp, doc)
        return [*extra, bp]

    def _start_work_items(self, actx: RunContext) -> list[Path]:
        """One run of the target recipe per in-flight work item research found (§11.1 step 3)."""
        from . import adopt as ad, docs

        reg = actx.record().registered("research")
        research = json.loads(actx.log.cas.read(reg["output_sha256"]))
        target = self.project.recipe(actx.record().started["adoption_of"])
        items, history, gaps = ad.work_items(research, target)
        runs: dict[str, str] = {}
        paths: list[Path] = []
        for w in items:
            inputs = w["inputs"]
            wctx = start(
                self.project.store, target, inputs, title=w["title"], project=self.project.variables(), actor="runtime",
                work_item={"kind": inputs.get("kind"), "slug": self.project.render_slug(inputs, w["title"]), "branch": self.project.branch(),
                           "adoption": {"run": actx.run_id, "work_item": w["key"]}},
            )
            sha = wctx.log.cas.put(canonical_json({**research, "work_item": w["key"]}).encode("utf-8"))
            wctx.log.append("research_recorded", data={"research_sha256": sha, "adoption": actx.run_id, "work_item": w["key"]})
            docs.write_records(wctx)
            runs[w["key"]] = wctx.run_id
            paths.append(wctx.run_dir)
        actx.log.append("research_recorded", data={"research_sha256": reg["output_sha256"], "runs": runs, "history": history, "gaps": gaps})
        return paths

    def establish_baseline(self, adoption: str, note: str) -> dict[str, Any]:
        """Apply the (owner-reviewed) baseline proposal as the owner's one adoption decision (§11.5)."""
        from . import adopt as ad, docs
        from .project import PROJECT_FILE

        if not note.strip():
            raise EngineError("baseline.note_required", "establishing the baseline is the owner's decision; record their words with --note")
        extra: list[Path] = []

        def body(actx: RunContext) -> dict[str, Any]:
            if actx.record().started.get("kind") != "adoption":
                raise EngineError("adopt.not_adoption", f"run {adoption} is not an adoption run")
            if not awaiting_baseline(actx.log.events(), kind="adoption"):
                raise EngineError("baseline.not_pending", f"adoption {adoption} has no baseline waiting")
            rr = actx.record().last("research_recorded")
            bp = ad.baseline_path(self.project.baton, adoption)
            if rr is None or not bp.is_file():
                raise EngineError("baseline.not_ready", f"adoption {adoption} has no baseline proposal yet: {self.adoption_status(adoption)['next']}")
            doc = ad.load_baseline(bp)
            runs = {k: c for k, rid in (rr.data.get("runs") or {}).items() if (c := self._ctx(rid)).log.state().state == "active"}
            problems = ad.check_baseline(self.project, actx, doc, runs, doc)
            if problems:
                raise EngineError("baseline.invalid", "the baseline cannot be applied: " + "; ".join(problems))
            for wctx in runs.values():
                self._hold(wctx)  # before anything is recorded: a run held elsewhere refuses the whole baseline
            bsha = actx.log.cas.put(bp.read_bytes())
            decision_id = f"d{actx.log.state().last_seq + 1}"
            actx.log.append("human_decision", actor="human", data={
                "ref": "baseline", "kind": "baseline", "decision": "establish", "note": note, "decision_id": decision_id,
                "baseline_sha256": bsha, "recorded_by": self.recorder,
            })
            attested = self._baseline_records(doc, runs, note, decision_id)
            applied: dict[str, Any] = {}
            for key, wctx in runs.items():
                item = next(w for w in doc["work_items"] if w.get("key") == key)
                with self._run_lock(wctx.run_id):
                    o = apply_baseline(wctx, item, adoption=adoption, decision_id=decision_id)
                    docs.write_records(wctx)
                applied[key] = {"run_id": wctx.run_id, "outcome": o.outcome, "ready": o.ready, "state": wctx.log.state().state}
                extra.append(wctx.run_dir)
            actx.log.append("baseline_established", actor="human", data={
                "baseline_sha256": bsha, "decision_id": decision_id, "note": note, "runs": {k: c.run_id for k, c in runs.items()},
            })
            if ad.merge_project_yaml(self.project.baton / PROJECT_FILE, doc.get("project_yaml") or {}):
                extra.append(self.project.baton / PROJECT_FILE)
            if ad.apply_agents_md(self.project.root, doc.get("agents_md") or {}):
                extra.append(self.project.root / ((doc.get("agents_md") or {}).get("path") or "AGENTS.md"))
            extra.append(bp)
            refresh(actx)
            return {"adoption": adoption, "decision_id": decision_id, "runs": applied, "state": actx.log.state().state,
                    **({"attested": attested} if attested else {})}

        return self._mutate(adoption, body, extra=extra)

    def _baseline_records(self, doc: dict[str, Any], runs: dict[str, RunContext], note: str, decision_id: str) -> list[str]:
        """The standing records the owner attested in the baseline (§11.5): each file attested under the baseline's
        decision, and bound into each work-item run that would otherwise establish it."""
        from . import adopt as ad, documents

        out = []
        for g in ad.records_to_attest(doc):
            documents.attest(self.project.store, g["path"], note, recorded_by=self.recorder, decision_id=decision_id)
            out.append(g["path"])
            for wctx in runs.values():
                if g["role"] in wctx.record().roles_to_establish():
                    role = wctx.recipe.recipe.role(g["role"])
                    if role is not None:
                        with self._run_lock(wctx.run_id):
                            documents.record_baseline_binding(wctx, role, self.project.store, g["path"], decision_id)
        return out

    # -- continuity ---------------------------------------------------------

    def resume(self, run_id: str) -> dict[str, Any]:
        """Verify, rebuild, reconcile and claim the lease (§10.3); returns status.

        Raises ``LeaseHeld`` (with the status attached) when another Director
        holds the lease.
        """
        from .check import run_integrity
        from .locks import LeaseHeld

        store = self.project.store
        store.run(run_id)
        problems = run_integrity(store, run_id)
        if problems:
            raise IntegrityError(run_id, problems)
        store.rebuild_run(run_id)
        # Reconcile in-flight attempts with their running markers (§8.7, §10.3).
        reconciled = self.reconcile(run_id)
        ctx = self._ctx(run_id)
        # Manual attempts wait for submit; git does not keep empty directories,
        # so recreate their result directories.
        rs = ctx.log.state()
        events = ctx.log.events()
        for path, st in sorted(rs.steps.items()):
            if st.state == "running" and _last_data(events, "dispatched", path, st.attempt).get("adapter") in ("manual", None):
                (ctx.attempt_dir(path, st.attempt) / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
                reconciled.append({"step_path": path, "attempt": st.attempt, "action": "waiting_for_submit"})
        out: dict[str, Any] = {}
        if rs.state == "active":
            leases = self._leases(ctx)
            before = rs.last_seq
            try:
                leases.ensure()
            except LeaseHeld as e:
                e.status = {**self.status(run_id), "reconciled": reconciled}  # type: ignore[attr-defined]
                raise
            self._after(ctx, leases, before, out)
        out.update(self.status(run_id))
        out["reconciled"] = reconciled
        return out

    def lease(self, run_id: str, action: str, reason: str | None = None) -> dict[str, Any]:
        """``claim`` | ``release`` | ``take_over`` (with a reason; owner approval is the skill's rule)."""
        ctx = self._ctx(run_id)
        leases = self._leases(ctx)
        before = ctx.log.state().last_seq
        if action == "claim":
            leases.ensure()
        elif action == "take_over":
            leases.take_over(reason or "")
        elif action == "release":
            leases.release()
        else:
            raise EngineError("lease.bad_action", f"lease action must be claim, release or take_over, got {action!r}")
        out: dict[str, Any] = {"run_id": run_id, "action": action}
        self._after(ctx, leases, before, out)
        out["lease"] = self.status(run_id)["lease"]
        return out

    # -- records ------------------------------------------------------------

    def record(self, run_id: str, step_path: str) -> str:
        from . import docs

        ctx = self._ctx(run_id)
        if node_for(ctx.recipe, step_path) is None:
            raise EngineError("engine.unknown_step", f"{step_path} is not a step of {ctx.recipe.recipe.ref}")
        return docs.step_record(ctx, step_path)

    def summary(self, run_id: str) -> str:
        from . import docs

        return docs.summary(self._ctx(run_id))

    def trace(self, run_id: str, limit: int | None = 20) -> list[str]:
        from . import docs

        return docs.trace(self.project.store.run(run_id).events(), limit)

    def programs_setup(self) -> dict[str, Any]:
        """Build every vendored recipe's programs' environments ahead of first use (§5.9; ``baton programs setup``).

        Each program is ``built``, ``reused`` or ``failed`` with the reason; nothing is recorded in any run.
        """
        from . import program_env

        results: list[dict[str, Any]] = []
        for ref in self.project.vendored():
            loaded = self.project.recipe(ref)
            for tid, program in sorted(loaded.programs.items()):
                item: dict[str, Any] = {"recipe": ref, "program": tid}
                try:
                    env = program_env.ensure(program, self.project.home)
                except program_env.ProgramSetupError as e:
                    item.update(status="failed", code=e.code, reason=str(e))
                else:
                    item.update(status="built" if env.built else "reused", env_id=env.id, python_version=env.python_version)
                ready = program_env.readiness(program, self.project.home)
                if item["status"] != "failed" and not ready.ready:
                    item.update(status="not_ready", reason="; ".join(ready.reasons))
                results.append(item)
        return {"programs": results, "ok": all(r["status"] in ("built", "reused") for r in results)}

    def check(self) -> list[Any]:
        from .check import check

        return check(self.project.root, home=self.project.home)


class IntegrityError(EngineError):
    """A run's log or CAS failed verification; nothing was changed."""

    def __init__(self, run_id: str, issues: list[Any]):
        super().__init__("resume.integrity", f"run {run_id} failed verification: " + "; ".join(f"{i.where}: {i.message}" for i in issues))
        self.issues = issues


def _last_data(events: list[Any], etype: str, step_path: str, attempt: int) -> dict[str, Any]:
    for ev in reversed(events):
        if ev.type == etype and ev.step_path == step_path and ev.attempt == attempt:
            return ev.data
    return {}


def _position(st: dict[str, Any]) -> dict[str, Any]:
    """Where a run is: top-level steps done of total, and the ones in progress."""
    top = {p: s for p, s in st["steps"].items() if "review_of" not in s}
    done = [p for p, s in top.items() if s["state"] in ("passed", "skipped", "imported")]
    current = [p for p, s in top.items() if s["state"] not in ("passed", "skipped", "imported", "blocked_on_deps")]
    return {"done": len(done), "total": len(top), "current": current}


def _holder_text(h: dict[str, Any]) -> str:
    if h.get("reserved"):
        return f"a queued dispatch of {h.get('step_path')} (run {h.get('run_id')}) that is starting"
    return f"{h.get('step_path')} of run {h.get('run_id')} (dispatch {h.get('dispatch_id')})"


def _passed_outcome(ctx: RunContext, ev: Any) -> str:
    """``passed``; for a judge whose gate failed: ``next_iteration`` | ``iteration_limit``; for a check whose result
    was kept when a declared correction sent the work back: ``correction`` (§8.5)."""
    cond = ev.data.get("condition") or {}
    if cond.get("gates_passed") is not False:
        return "passed"
    if cond.get("correction"):
        return "correction"
    loc = groups.locate(ctx.recipe, ev.step_path)
    if loc is not None and loc.frame is not None:
        for e in ctx.log.events():
            if e.type == "iteration_limit_reached" and e.step_path == loc.frame.instance_path and e.data.get("judged_seq") == ev.seq:
                return "iteration_limit"
    return "next_iteration"


def _outcome_dict(o: Outcome) -> dict[str, Any]:
    return {
        "step_path": o.step_path, "attempt": o.attempt, "outcome": o.outcome, "reasons": o.reasons,
        "ready": o.ready, "run_completed": o.run_completed,
    }


def _checkpoint_message(ctx: RunContext, triggers: list[Any], new: list[Any]) -> tuple[str, list[str]]:
    """``baton(<run_id>): <step_path> passed [attempt 1, <profile>]`` (§10.1), one phrase per trigger."""
    events = ctx.log.events()

    def profile(e: Any) -> str:
        return _last_data(events, "dispatched", e.step_path, e.attempt).get("profile") or "?"

    phrases: list[str] = []
    ended = any(e.type in ("run_completed", "run_abandoned") for e in triggers)
    for e in triggers:
        if e.type == "step_passed" and e.data.get("confirmed"):
            phrases.append(f"{e.step_path} confirmed unchanged by the owner")
        elif e.type == "step_passed" and (e.data.get("condition") or {}).get("correction"):
            phrases.append(f"{e.step_path} sent the work back for correction [attempt {e.attempt}, {profile(e)}]")
        elif e.type == "step_passed" and (e.data.get("condition") or {}).get("gates_passed") is False:
            phrases.append(f"{e.step_path} judged not done [attempt {e.attempt}, {profile(e)}]")
        elif e.type == "step_passed":
            phrases.append(f"{e.step_path} passed [attempt {e.attempt}, {profile(e)}]")
        elif e.type == "step_escalated":
            if e.data.get("reason") != "correction_pending":  # a correction's own bookkeeping, phrased by its step_passed
                phrases.append(f"{e.step_path} escalated ({e.data.get('reason')}) [attempt {e.attempt}, {profile(e)}]")
        elif e.type == "wait_started":
            phrases.append(f"{e.step_path} waiting until {e.data.get('deadline')} [attempt {e.attempt}, {profile(e)}]")
        elif e.type == "human_decision" and e.data.get("kind") == "sme":
            phrases.append(f"expert answer promoted ({e.data.get('consultation')}) as {e.data.get('decision_id')}")
        elif e.type == "human_decision" and e.data.get("kind") == "skip_notice":
            phrases.append(f"{e.data.get('ref')} acknowledged")
        elif e.type == "human_decision" and e.data.get("kind") == "bind":
            phrases.append(f"{e.data.get('role')} bound to {', '.join(e.data.get('paths') or [])}")
        elif e.type == "human_decision":
            phrases.append(f"{e.step_path} decision {e.data.get('decision')}" + (f" [attempt {e.attempt}]" if e.attempt else ""))
        elif e.type == "iteration_limit_reached":
            phrases.append(f"{e.step_path} used {_all_rounds(e.data.get('ceiling') or e.data.get('max_iterations'))}")
        elif e.type == "framing_started_later":
            phrases.append(f"part {e.data.get('part')} started later as {e.data.get('run')}")
        elif e.type == "process_plan_proposed":
            phrases.append(f"process plan {'set aside' if e.data.get('set_aside') else 'proposed'}")
        elif e.type == "run_completed":
            phrases.append("run completed")
        elif e.type == "run_abandoned":
            phrases.append("run abandoned")
        elif e.type == "lease_released" and not ended:
            phrases.append(f"lease released by {e.data.get('director_id')}")
    subject = f"baton({ctx.run_id}): " + "; ".join(phrases)
    body = [f"seq {e.seq} {e.type}" + (f" {e.step_path}" if e.step_path else "") + (f"#{e.attempt}" if e.attempt else "") for e in new]
    return subject, body
