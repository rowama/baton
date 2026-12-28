"""The packet builder (§7.1, §8.6): the critical module.

The runtime, not the Director, decides what a worker receives. ``build_packet``
resolves every declared input from the run's record, refuses with
``HandoffError`` (listing *all* missing inputs, writing nothing) when a
required one is unresolvable, and writes a read-only, content-hashed packet::

    runs/<run_id>/steps/<step_path>/attempt-<n>/packet/
        manifest.json  INSTRUCTIONS.md  output_schema.json  inputs/<name>.<ext>
    runs/<run_id>/steps/<step_path>/attempt-<n>/result/       (empty, for the worker)

**Provenance.** Step outputs and artifacts are resolved only from hashes the
runtime recorded in ``step_passed`` (written by intake) and read from the run's
CAS, never from published copies or from files a Director placed anywhere.

**packet_sha256** (``packet_digest``)::

    sha256( "baton-packet/1\\n"
            + canonical_json(manifest with packet_sha256 = null) + "\\n"
            + for each packet file except manifest.json, sorted by POSIX path:
                  "<path>\\0<sha256 of its bytes>\\n" )

``canonical_json`` is the event-log encoding (sorted keys, no whitespace,
UTF-8). The manifest carries no clock reading other than ``deadline``, which
the caller supplies, so the same state and profile give the same hash.
"""

from __future__ import annotations

import dataclasses

import hashlib
import json
import os
import secrets
import shutil
import stat
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from . import groups, refs, reviews, tailoring, versions
from .data import read_text
from .models import INFORMED, Event, FindingsGate, Group, HumanGate, ReviewGate, ScriptGate, Step, WorkerProfile, recorded_questions
from .recipe import LoadedRecipe
from .routing import requirement_gaps
from .runner_tools import DEFAULT_TOOL_CALLS
from .state import SATISFIES_DEPS
from .store import RunLog, Store, StoreError, canonical_json, ensure_dir

PROTOCOL = "baton-packet/1"
#: JSON inputs up to this size are inlined in INSTRUCTIONS.md; larger ones are referenced by path.
INLINE_LIMIT = 16 * 1024
JSON_DUMP = dict(indent=2, sort_keys=True, ensure_ascii=False)


class HandoffError(Exception):
    """Required inputs could not be resolved. ``missing`` lists every one, as (name, ref, reason)."""

    def __init__(self, step_path: str, missing: list[tuple[str, str, str]]):
        self.step_path = step_path
        self.missing = missing
        lines = "; ".join(f"{n} (from {r}): {why}" for n, r, why in missing)
        super().__init__(f"{step_path}: cannot build packet; missing required inputs: {lines}")


class EngineError(Exception):
    """A request the runtime refuses. ``code`` is stable."""

    def __init__(self, code: str, message: str):
        super().__init__(message)
        self.code = code


# ---------------------------------------------------------------------------
# Run context and record
# ---------------------------------------------------------------------------


@dataclass
class RunContext:
    """One run, with the recipe it is pinned to and the project's variables.

    ``project`` holds the non-secret project configuration used for template
    variables (``project.*``, ``paths.*``); ``project.yaml`` loading arrives with
    the core CLI (Phase 4).
    """

    store: Store
    run_id: str
    recipe: LoadedRecipe
    project: dict[str, Any] = field(default_factory=dict)

    @property
    def log(self) -> RunLog:
        return self.store.run(self.run_id)

    @property
    def run_dir(self) -> Path:
        return self.store.run_dir(self.run_id)

    def attempt_dir(self, step_path: str, attempt: int) -> Path:
        return self.run_dir / "steps" / PurePosixPath(step_path) / f"attempt-{attempt}"

    def record(self) -> RunRecord:
        return RunRecord(self.log.events())

    def __post_init__(self) -> None:
        # A run sees only its active records (§5.1; Decision 0205): its recipe's inactive optional outputs are dropped
        # here, once, so the handoff contract (binding, leases, intake, close) never owes them.
        # A named workstream's paths overlay the project's for its runs (§8.6; Decision 0208), as pinned at the start.
        if not self.store.run_dir(self.run_id).exists():
            return
        started = self.log.first_data()
        ws = started.get("workstream")
        if isinstance(ws, dict) and ws.get("paths"):
            self.project = {**self.project, "paths": {**(self.project.get("paths") or {}), **ws["paths"]}}
        r = self.recipe.recipe
        active = started.get("records_active")
        if r.optional_roles() and isinstance(active, list):
            self.recipe = dataclasses.replace(self.recipe, recipe=r.with_records(set(active)))


class RunRecord:
    """Queries over a run's events. The events are the only source of truth."""

    def __init__(self, events: list[Event]):
        self.events = events

    @property
    def started(self) -> dict[str, Any]:
        return self.events[0].data if self.events and self.events[0].type == "run_started" else {}

    def level(self) -> str | None:
        """The complexity level of a one-axis recipe, once set (§5.5)."""
        return (self.ratings() or {}).get(tailoring.LEVEL_AXIS)

    def unbound_roles(self) -> set[str] | None:
        """The project document roles that had no document at the run's start (§5.5, ``when_unbound``); ``None`` for a
        run that did not record them (its recipe uses no ``when_unbound`` and is not continuing)."""
        roles = self.started.get("roles_unbound")
        return set(roles) - self._baseline_roles() if isinstance(roles, list) else None

    def records_active(self) -> set[str] | None:
        """The records active in this run, as its start recorded them (§5.1; Decision 0205): its intrinsic records and
        the optional ones its workstream selected. ``None`` for a run that did not record them (its recipe offers no
        optional record), where every record is active."""
        roles = self.started.get("records_active")
        return set(roles) if isinstance(roles, list) else None

    def roles_to_establish(self) -> list[str]:
        """A continuing run's standing roles that had no record at its start, which this run establishes (§8.6); a record
        the adoption baseline attested before the run's work began is no longer one (§11.5)."""
        attested = self._baseline_roles()
        return [r for r in self.started.get("roles_to_establish") or [] if r not in attested]

    def _baseline_roles(self) -> set[str]:
        return {e.data.get("role") for e in self.events if e.type == "project_input_bound" and e.data.get("bound_by") == "baseline"}

    def ratings(self) -> dict[str, str] | None:
        """The run's ratings, once set: ``{"level": ...}`` for a one-axis recipe (§5.5)."""
        ratings = None
        for ev in self.events:
            if ev.type in ("complexity_set", "retriage_applied"):
                ratings = tailoring.from_event(ev.data) or ratings
        return ratings

    def last(self, etype: str, step_path: str | None = None, attempt: int | None = None) -> Event | None:
        for ev in reversed(self.events):
            if ev.type == etype and (step_path is None or ev.step_path == step_path) and (attempt is None or ev.attempt == attempt):
                return ev
        return None

    def attempt_events(self, step_path: str, attempt: int) -> list[Event]:
        return [e for e in self.events if e.step_path == step_path and e.attempt == attempt]

    def registered(self, step_path: str) -> dict[str, Any] | None:
        """Output and artifact hashes intake recorded for the step's current result."""
        for ev in reversed(self.events):
            if ev.step_path != step_path:
                continue
            if ev.type in ("step_passed", "step_imported"):
                return ev.data
            if ev.type in ("step_revised", "step_stale"):
                return None
        return None

    def binding(self, role: str) -> Event | None:
        """The latest ``project_input_bound`` for a role (§8.6)."""
        return next((e for e in reversed(self.events) if e.type == "project_input_bound" and e.data.get("role") == role), None)

    def decision(self, decision_id: str) -> Event | None:
        for ev in reversed(self.events):
            if ev.type == "human_decision" and ev.data.get("decision_id") == decision_id:
                return ev
        return None


def node_for(recipe: LoadedRecipe, step_path: str) -> Step | Group | None:
    """The recipe node for a step or group path (``<group>/<instance>/i<n>/<step>`` inside groups)."""
    loc = groups.locate(recipe, step_path)
    return loc.node if loc is not None else None


def view_of(ctx: RunContext) -> groups.View:
    """The run's group view (§8.5), derived from its events."""
    log = ctx.log
    return groups.View(ctx.recipe, log.events(), log.state(), log.cas)


def revision_of(record: RunRecord, step_path: str) -> tuple[Event, Event] | None:
    """``(step_revised, the result it superseded)`` while a revision of the step is not yet accepted."""
    revised = None
    for ev in reversed(record.events):
        if ev.step_path != step_path:
            continue
        if revised is None:
            if ev.type in ("step_passed", "step_imported"):
                return None
            if ev.type == "step_revised":
                revised = ev
        elif ev.type in ("step_passed", "step_imported"):
            return revised, ev
    return None


def gate_included(gate: Any, ratings: dict[str, str] | None, unbound: set[str] | None = None,
                  active: set[str] | None = None) -> bool:
    """A gate with ``applies_to`` runs only at those ratings (any listed axis matching); before triage sets them, it runs.
    One with ``when_unbound`` runs only when one of its roles had no document at the run's start (``unbound``), one
    with ``for`` only when one of its records is ``active``, and all must hold (§5.5; Decisions 0196 Q2, 0208 Q6).
    Where the run's unbound roles or active records are unknown (``None``), that condition holds."""
    return when_unbound_applies(gate, unbound) and for_applies(gate, active) and tailoring.applies(gate.applies_to, ratings)


def for_applies(node: Any, active: set[str] | None) -> bool:
    """Whether a step, group or gate's ``for`` lets it apply: absent, or one of its records active in the run (§5.5)."""
    roles = getattr(node, "for_", None)
    return roles is None or active is None or bool(set(roles) & active)


def when_unbound_applies(node: Any, unbound: set[str] | None) -> bool:
    """Whether a step, group or gate's ``when_unbound`` lets it apply: absent, or one of its roles unbound at start."""
    roles = getattr(node, "when_unbound", None)
    return roles is None or unbound is None or bool(set(roles) & unbound)


def runner_tools_for(profile: WorkerProfile, node: Any) -> list[str]:
    """The tools Baton's API runner offers this step's model: those of the needed capabilities it provides."""
    from .routing import needed_capabilities
    from .runner_tools import offered

    requires = getattr(node, "requires", None)
    if profile.adapter != "litellm_api" or requires is None:
        return []
    return offered(c for c in needed_capabilities(requires, node.workspace) if profile.provided_by_runner(c))


def profile_sha256(profile: WorkerProfile) -> str:
    """Hash of the profile's non-secret fields: ``auth.env`` keeps variable names only.

    Empty ``options`` are left out, so adding that field kept earlier hashes.
    """
    body = profile.model_dump(mode="json", exclude_none=True, exclude={"generated"})
    body["vendor"] = body.pop("creator")  # its name before 0075, so earlier hashes hold
    if not body.get("options"):
        body.pop("options", None)
    auth = body.get("auth") or {}
    if "env" in auth:
        auth["env"] = sorted(auth["env"])
    return hashlib.sha256(canonical_json(body).encode("utf-8")).hexdigest()


# ---------------------------------------------------------------------------
# Input resolution
# ---------------------------------------------------------------------------


@dataclass
class _Resolved:
    name: str
    ref: str
    kind: str  # "json" | "file" | "dir" (a whole bundle, §8.6)
    filename: str
    content: bytes
    media_type: str | None = None
    inline: Any = None  # the JSON value, when kind == "json"
    revision: dict[str, Any] | None = None  # a human revision given in place of the recorded artifact (§10.5)
    source: dict[str, Any] | None = None  # where a bound project document came from (§7.1, §8.6)
    index: int | None = None  # its place in a ``many`` role's list, from 1
    files: dict[str, bytes] | None = None  # a "dir": each file of the bundle, by its path inside it


class _Unresolvable(Exception):
    pass


class _NotApplicable(Exception):
    pass


def _json_bytes(value: Any) -> bytes:
    return (json.dumps(value, **JSON_DUMP) + "\n").encode("utf-8")


def _walk(value: Any, path: tuple[str, ...], ref: str) -> Any:
    for seg in path:
        if isinstance(value, dict) and seg in value:
            value = value[seg]
        elif isinstance(value, list) and seg.isdigit() and int(seg) < len(value):
            value = value[int(seg)]
        else:
            raise _Unresolvable(f"no {seg!r} in the value at {ref}")
    return value


def _source(ctx: RunContext, record: RunRecord, step_id: str) -> dict[str, Any]:
    state = ctx.log.state().step(step_id).state
    if state == "skipped":
        raise _NotApplicable(f"step {step_id} is skipped at this run's level")
    reg = record.registered(step_id)
    if state not in SATISFIES_DEPS or reg is None:
        raise _Unresolvable(f"step {step_id} has no accepted result (it is {state})")
    return reg


def _artifact(ctx: RunContext, name: str, raw: str, reg: dict[str, Any], source: str, artifact: str | None) -> _Resolved:
    art = (reg.get("artifacts") or {}).get(artifact)
    if art is None:
        raise _Unresolvable(f"step {source} registered no artifact {artifact!r}")
    suffix = PurePosixPath(art.get("filename", "")).suffix
    return _Resolved(name, raw, "file", f"{name}{suffix}", ctx.log.cas.read(art["sha256"]), art.get("media_type"))


def _resolve(
    ctx: RunContext, record: RunRecord, name: str, raw: str, loc: groups.Located | None = None, view: groups.View | None = None
) -> _Resolved:
    """Resolve one reference for the step at ``loc`` (needed for ``item`` and ``group.*``)."""
    ref = refs.parse(raw)
    cas = ctx.log.cas
    if ref.kind in refs.GROUP_ONLY or ref.kind == "group_outputs":
        view = view or view_of(ctx)
        if ref.kind != "group_outputs" and (loc is None or loc.frame is None):
            raise _Unresolvable(f"{raw} is only available inside a group")
    if ref.kind == "item":
        assert view is not None and loc is not None
        try:
            value = _walk(view.item_value(loc), ref.path, raw)
        except LookupError as e:
            raise _Unresolvable(str(e)) from e
    elif ref.kind in ("sibling_output", "sibling_artifact"):
        assert loc is not None and loc.frame is not None
        sib = groups.child_path(loc.frame, ref.step or "")
        reg = _source(ctx, record, sib)
        if ref.kind == "sibling_artifact":
            return _artifact(ctx, name, raw, reg, sib, ref.name)
        value = _walk(json.loads(cas.read(reg["output_sha256"])), ref.path, raw)
    elif ref.kind == "previous_findings":
        assert view is not None and loc is not None
        try:
            value = view.previous_findings(loc)
        except LookupError as e:
            raise _Unresolvable(str(e)) from e
        if value is None:
            raise _NotApplicable("this is the first iteration")
    elif ref.kind in ("previous_step_output", "previous_step_artifact"):  # Decision 0193
        assert view is not None and loc is not None
        try:
            prev = view.previous_result(loc, ref.step or "")
        except LookupError as e:
            raise _Unresolvable(str(e)) from e
        if prev is None:
            raise _NotApplicable(f"step {ref.step} has no accepted result in a previous iteration")
        if ref.kind == "previous_step_artifact":
            return _artifact(ctx, name, raw, prev.data, prev.step_path or "", ref.name)
        if not prev.data.get("output_sha256"):
            raise _NotApplicable(f"step {ref.step} returned no output in the previous iteration")
        value = _walk(json.loads(cas.read(prev.data["output_sha256"])), ref.path, raw)
    elif ref.kind == "group_outputs":
        assert view is not None
        node = groups.locate(ctx.recipe, ref.step or "")
        state = view.state(ref.step or "")
        if state == "skipped":
            raise _NotApplicable(f"group {ref.step} is skipped")
        if node is None or not isinstance(node.node, Group) or state != "passed":
            raise _Unresolvable(f"group {ref.step} has not passed (it is {state})")
        value = view.group_outputs(node.node, ref.step or "")
    elif ref.kind == "step_approvals":  # the owner's words on the approvals at or under a step (§5.2; Decision 0200)
        value = approvals(ctx, record, ref.step or "")
        if not value:
            raise _NotApplicable(f"the owner has decided no approval of {ref.step}")
    elif ref.kind == "step_answers":  # the owner's answers to the questions at or under a step (§5.2; Decision 0203)
        value = answers(ctx, record, ref.step or "")
        if not value:
            raise _NotApplicable(f"the owner has answered no question of {ref.step}")
    elif ref.kind == "run_input":
        sha = record.started.get("inputs_sha256")
        values = json.loads(cas.read(sha)) if sha else {}
        if ref.name not in values:
            raise _Unresolvable(f"run input {ref.name!r} was not given")
        value = values[ref.name]
    elif ref.kind == "step_output":
        reg = _source(ctx, record, ref.step)
        value = _walk(json.loads(cas.read(reg["output_sha256"])), ref.path, raw)
    elif ref.kind == "step_artifact":
        resolved = _artifact(ctx, name, raw, _source(ctx, record, ref.step), ref.step or "", ref.name)
        if loc is not None:
            from .publish import revision_for_dependent

            rev = revision_for_dependent(record.events, ref.step or "", ref.name or "", loc.path)
            if rev is not None:  # the owner chose to feed a not-yet-started dependent their revision (§10.5)
                return _revision(ctx, name, raw, rev, resolved.filename)
        return resolved
    elif ref.kind == "static":
        rel = PurePosixPath(ref.name)
        full = ctx.recipe.root / "static" / rel
        if rel.is_absolute() or ".." in rel.parts or not full.is_file():
            raise _Unresolvable(f"recipe has no static file {ref.name!r}")
        return _Resolved(name, raw, "file", rel.name, full.read_bytes())
    elif ref.kind == "human":
        ev = record.decision(ref.name)
        if ev is None:
            raise _Unresolvable(f"no recorded decision {ref.name!r}")
        value = {k: ev.data.get(k) for k in ("decision_id", "decision", "note")}
    elif ref.kind == "platform":
        facts = ctx.store.baton / "platform" / "facts.md"
        if not facts.is_file():
            raise _Unresolvable("the project has no platform facts")
        return _Resolved(name, raw, "file", f"{name}.md", facts.read_bytes(), "text/markdown")
    elif ref.kind == "catalog" and ref.name == "guides":  # the guides a quick run may follow (§5.2; Decision 0163)
        from . import guides

        value = guides.catalog_input(ctx.store.root)
    elif ref.kind == "catalog":
        from .frame import recipe_listing
        from .project import Project

        try:
            value = recipe_listing(Project.over_store(ctx.store), with_scope=True, governing=_pinned_governing(ctx, record),
                                   with_outputs=True)
        except EngineError as e:  # a recipe that will not load must not stop an unrelated step; an optional input is left out
            from . import diag

            diag.note("catalog.summaries_unavailable", "packet:catalog", error=f"{e.code}: {e}", run=ctx.run_id)
            raise _Unresolvable(f"the recipe summaries could not be read ({e.code})") from e
    elif ref.kind == "research":
        ev = record.last("research_recorded")
        if ev is None or not ev.data.get("research_sha256"):
            raise _NotApplicable("this run was not started by an adoption")
        value = json.loads(cas.read(ev.data["research_sha256"]))
    elif ref.kind == "project":
        return _project_input(ctx, record, name, raw, ref.name or "")
    elif ref.kind == "candidate":  # this run's saved draft of a deferred record (§5.2; Decision 0230)
        from .acceptance import candidate_input

        return candidate_input(ctx, name, raw, ref.name or "")
    elif ref.kind == "policy":  # the project policy pinned at the run's start (§5.2, §13.7; Decision 0151)
        sha = record.started.get("policy_sha256")
        if not sha:
            raise _Unresolvable("this run was started before the project policy was pinned")
        value = {"sha256": sha, **json.loads(ctx.store.project_cas.read(sha))}
    elif ref.kind == "summary":  # the project's state, from the records, metadata only (§5.2; Decision 0152)
        from .summary import build

        value = build(ctx.store, exclude_run=ctx.run_id, policy_sha256=record.started.get("policy_sha256"))
    elif ref.kind == "human_revision":
        from .publish import latest_revision

        _source(ctx, record, ref.step)
        rev = latest_revision(record.events, ref.step or "", ref.name or "")
        if rev is None:
            raise _NotApplicable(f"no human revision of {ref.step}.{ref.name} has been ingested")
        reg = record.registered(ref.step or "") or {}
        art = (reg.get("artifacts") or {}).get(ref.name) or {}
        return _revision(ctx, name, raw, rev, f"{name}{PurePosixPath(art.get('filename', '') or rev.data.get('path') or '').suffix}")
    else:  # pragma: no cover - every reference kind is handled above
        raise _Unresolvable(f"{ref.kind} references are not supported by this runtime")
    return _Resolved(name, raw, "json", f"{name}.json", _json_bytes(value), "application/json", value)


def approvals(ctx: RunContext, record: RunRecord, step_id: str) -> list[dict[str, Any]]:
    """Every owner decision on a human gate of the top-level step or group ``step_id`` or any step under it, oldest
    first: ``{step, gate, prompt, decision, owner_words, request, at}`` (§5.2; Decision 0200); ``request`` is the
    interaction request it answered, ``None`` when it was decided another way. ``prompt`` is the gate's question,
    or "approve the ratings" for a triage step's implicit approval."""
    out: list[dict[str, Any]] = []
    for ev in record.events:
        path = ev.step_path or ""
        if ev.type != "human_decision" or ev.data.get("kind") != "gate" or not (path == step_id or path.startswith(step_id + "/")):
            continue
        gate = ev.data.get("gate")
        prompt = None
        if gate == "triage":
            prompt = "approve the ratings"
        elif isinstance(gate, int):
            loc = groups.locate(ctx.recipe, path)
            node = loc.node if loc is not None else None
            if isinstance(node, Step) and 0 <= gate < len(node.gates) and isinstance(node.gates[gate], HumanGate):
                prompt = node.gates[gate].prompt
        out.append({"step": path, "gate": gate, "prompt": prompt, "decision": ev.data.get("decision"),
                    "owner_words": ev.data.get("note") or "", "request": ev.data.get("request_id"), "at": ev.ts})
    return out


def answers(ctx: RunContext, record: RunRecord, step_id: str) -> list[dict[str, Any]]:
    """The owner's confirmed answers to the questions of the top-level step or group ``step_id`` or any step under
    it, oldest first: ``{step, attempt, id, ask, answer, owner_words, request, at}`` (§5.2; Decision 0203), from a
    blocked step's ``retry``, an answer to its open questions, or an answer to what no question asked. ``ask`` is the
    question as it was asked (or as the owner confirmed it, for an answer no question asked), ``None`` when it
    cannot be found. So a later step hears what the owner settled at an earlier one."""
    asked: dict[tuple[str, str], str] = {}
    out: list[dict[str, Any]] = []
    for ev in record.events:
        path = ev.step_path or ""
        if not (path == step_id or path.startswith(step_id + "/")):
            continue
        qs = ev.data.get("questions") if ev.type in ("result_submitted", "step_escalated") else None
        for q in qs if isinstance(qs, list) else []:
            if isinstance(q, dict) and isinstance(q.get("id"), str) and isinstance(q.get("ask"), str):
                asked[(path, q["id"])] = q["ask"]
        if ev.type != "human_decision" or ev.data.get("kind") != "answers":
            continue
        for a in ev.data.get("answers") or []:
            if not isinstance(a, dict):
                continue
            out.append({"step": path, "attempt": ev.attempt, "id": a.get("id"),
                        "ask": a.get("ask") or asked.get((path, str(a.get("id")))), "answer": a.get("answer"),
                        "owner_words": a.get("owner_words") or "", "request": ev.data.get("request_id"), "at": ev.ts})
    return out


def _pinned_governing(ctx: RunContext, record: RunRecord) -> list[dict[str, str]]:
    """``policy.governing`` of the policy pinned at the run's start (none for a run started before pinning)."""
    sha = record.started.get("policy_sha256")
    return list(json.loads(ctx.store.project_cas.read(sha)).get("governing") or []) if sha else []


def _project_input(ctx: RunContext, record: RunRecord, name: str, raw: str, role_name: str) -> list[_Resolved]:
    """A bound role's documents, from the run's record and CAS, never from the living file (§8.6)."""
    role = ctx.recipe.recipe.role(role_name)
    ev = record.binding(role_name)
    if ev is None:
        if role_name in record.roles_to_establish():  # a continuing run's record that does not exist yet (§8.6)
            raise _NotApplicable(f"role {role_name!r} has no record yet: this run establishes it")
        if role is not None and not role.required:
            raise _NotApplicable(f"no project document is bound to role {role_name!r}")
        raise _Unresolvable(f"role {role_name!r} is not bound to a project document (the owner confirms one with `bind`)")
    if ev.data.get("bundle"):
        return [_bundle_input(ctx, name, raw, ev)]
    out = []
    docs = ev.data.get("documents") or []
    many = bool(ev.data.get("many"))
    for i, d in enumerate(docs, 1):
        suffix = PurePosixPath(d["path"]).suffix
        src = {"kind": d.get("kind"), "path": d["path"], "version": d.get("version"), **{k: v for k, v in (d.get("source") or {}).items() if k != "kind"},
               "bound_by": ev.data.get("bound_by") or ev.data.get("decision_id")}
        if d.get("edited_since_accepted"):
            src["edited_since_accepted"] = True
        if d.get("draft_in_progress"):
            src["draft_in_progress"] = d["draft_in_progress"]
        filename = f"{name}/{i}{suffix}" if many else f"{name}{suffix}"
        out.append(_Resolved(name, raw, "file", filename, ctx.log.cas.read(d["sha256"]), d.get("media_type"), source=src, index=i if many else None))
    return out


def _bundle_input(ctx: RunContext, name: str, raw: str, ev: Any) -> _Resolved:
    """A bound bundle at its pinned version (§8.6; criterion 3): the whole tree as a folder, or one file, read from git's
    objects (never the working tree, so a write in progress changes nothing here) and checked against the binding."""
    import hashlib

    from . import bundles

    b = ev.data["bundle"]
    root = ctx.store.root
    src = {"kind": "bundle", "bundle": b["id"], "path": b["path"], "version": b["version"], "tree": b["tree"], "commit": b["commit"],
           "bound_by": ev.data.get("bound_by") or ev.data.get("decision_id"), **({"file": b["file"]} if b.get("file") else {})}
    if not bundles.has_object(root, b["tree"]):
        raise EngineError("bundle.objects_missing", f"bundle {b['id']} version {b['version']} (tree {b['tree']}) is not in this repository; "
                                                    f"fetch it (`git fetch <remote> {bundles.ref_name(b['id'], b['version'])}`) and try again")
    if b.get("file"):
        content = bundles.read_blob(root, b["blob"])
        if hashlib.sha256(content).hexdigest() != b["sha256"]:
            raise EngineError("bundle.objects_missing", f"{b['file']} of bundle {b['id']} version {b['version']} does not match its binding")
        return _Resolved(name, raw, "file", f"{name}{PurePosixPath(b['file']).suffix}", content, None, source=src)
    return _Resolved(name, raw, "dir", name, b"", None, source=src, files=bundles.read_tree(root, b["tree"]))


def _revision(ctx: RunContext, name: str, raw: str, rev: Any, filename: str) -> _Resolved:
    d = rev.data
    info = {"step_path": rev.step_path, "artifact": d.get("artifact"), "revision": d.get("revision"), "source": d.get("source")}
    return _Resolved(name, raw, "file", filename, ctx.log.cas.read(d["sha256"]), None, None, info)


def resolve_inputs(
    ctx: RunContext, step: Step, record: RunRecord, step_path: str | None = None, view: groups.View | None = None
) -> tuple[list[_Resolved], list[dict[str, str]]]:
    """(resolved inputs, not-applicable entries) or raise ``HandoffError`` listing all missing."""
    resolved: list[_Resolved] = []
    not_applicable: list[dict[str, str]] = []
    missing: list[tuple[str, str, str]] = []
    step_path = step_path or step.id
    loc = groups.locate(ctx.recipe, step_path)
    for inp in step.inputs:
        try:
            got = _resolve(ctx, record, inp.name, inp.from_, loc, view)
            resolved.extend(got if isinstance(got, list) else [got])
        except _NotApplicable as e:
            not_applicable.append({"name": inp.name, "from": inp.from_, "reason": str(e)})
        except (_Unresolvable, StoreError) as e:
            if inp.required:
                missing.append((inp.name, inp.from_, str(e)))
    if missing:
        raise HandoffError(step_path, missing)
    return resolved, not_applicable


# ---------------------------------------------------------------------------
# Rendering
# ---------------------------------------------------------------------------


def _handoff_exit(ctx: RunContext, step: Step, step_path: str) -> list[str]:
    """The handoff's exit criteria, only for a step that produces a standing record (§7.1, §8.7)."""
    if not ctx.recipe.recipe.project_outputs:
        return []
    from .handoff import exit_lines

    return exit_lines(ctx, step, step_path)


def exit_criteria(step: Step, level: dict[str, str] | None, unbound: set[str] | None = None,
                  active: set[str] | None = None) -> list[str]:
    """What "done" means for this step, rendered from its output contract and gates."""
    out = ["Write result/result.json (status, output, artifacts), echoing packet_sha256 from manifest.json."]
    if step.output_schema:
        out.append("When `status` is `completed`, `output` validates against output_schema.json.")
    for a in step.artifacts:
        if a.required:
            mt = f" ({a.media_type})" if a.media_type else ""
            out.append(f"Artifact `{a.name}`{mt} is written under result/artifacts/ and listed in `artifacts`.")
    for g in step.gates:
        if not gate_included(g, level, unbound, active):
            continue
        adv = " (advisory)" if g.advisory else ""
        if isinstance(g, ScriptGate):
            out.append(f"The check `{g.run}` exits 0{adv}.")
        elif isinstance(g, HumanGate):
            # The runtime asks the owner after intake; a worker must not block on it (seen live: it did).
            out.append(f"Afterwards the owner is asked{adv} (by the runtime, not by you; do not report `blocked` for it): {g.prompt}")
        elif isinstance(g, (ReviewGate, FindingsGate)):
            sev = ", ".join(g.block_on or []) or "any blocking"
            out.append(f"An independent review leaves no open {sev} findings{adv}.")
    return out


def _review_round_lines(prior: dict[str, Any] | None) -> list[str]:
    """What a reviewer is told about its round (§7.1, §9.2; Decision 0244)."""
    first = ["Report every problem you can find now: later rounds check the fixes, and a problem found only then counts as",
             "missed here. Report only real problems, though. Each finding's `detail` says what goes wrong if it is not fixed;",
             "if you cannot say, leave it out. No findings is a good result. If you could not judge something, say so in",
             "`coverage`. Leave `origin` out: it is for later rounds.", ""]
    if prior is None:
        return ["## Earlier findings", "", "This is the first review of this work.", "", *first]
    n = prior["round"]
    which = "This review starts over: judge the work afresh, as a first review does." if n == 1 else f"This is round {n} of this review."
    lines = ["## Earlier findings", "",
             f"{which} An earlier review of this work ({prior['evaluated_at']}, attempt {prior['attempt']}) reported the findings below.",
             "Reuse a finding's `id` when you still see the problem, even if it is marked fixed or rejected; leave out a",
             "finding that is resolved. Check each disposition's evidence yourself. Give new findings new ids.", ""]
    for f in prior["findings"]:
        d = f.get("disposition") or {}
        claim = f" — marked **{d['disposition']}**" + (f" by {d.get('by')}" if d.get("by") else "") + (f": {d['evidence']}" if d.get("evidence") else "") if d else ""
        lines.append(f"- `{f['id']}` ({f.get('severity')}, {f.get('status')}): {f.get('title')}" + (f" at `{f['location']}`" if f.get("location") else "") + claim)
    if not prior["findings"]:
        lines.append("- None: the last round found nothing.")
    lines.append("")
    if prior.get("earlier"):
        lines += ["Findings of the rounds before that, which a later round no longer saw. Check that they are still resolved, and",
                  "reuse the `id` of one that is back:", ""]
        lines += [f"- `{f['id']}` ({f.get('severity')}, last seen in round {f['round']}): {f.get('title')}" + (f" at `{f['location']}`" if f.get("location") else "")
                  for f in prior["earlier"]]
        lines.append("")
    if prior.get("reviewed_before"):
        lines += ["The version reviewed last time, to compare with:", ""]
        lines += [f"- `{x['name']}`: `{x['path']}`" for x in prior["reviewed_before"]]
        lines.append("")
    if prior.get("reviewed_commit"):
        lines += [f"The project was at commit `{prior['reviewed_commit']}` when it was reviewed last time.", ""]
    if prior.get("new_information"):
        lines += ["What the owner has said since the last round:", ""]
        lines += [f"- `{x['id']}`: {x['text']}" for x in prior["new_information"]]
        lines.append("")
    if n == 1:
        return [*lines, "### This review", "", *first]
    lines += ["### New findings", ""]
    if n == 2:
        lines += ["Your job in this round is to check the fixes. Report a new problem only if it is real and matters, never to have",
                  "something to report; no findings is a good result."]
    else:
        lines += ["Your job in this round is only to confirm that every earlier finding is resolved and that no fix broke something",
                  "else. Do not look for new problems. If you come across a serious one anyway, report it: do not hide it. One that",
                  "was simply missed before is put to the owner, and does not by itself send the work back."]
    lines += ["Each finding with a new `id` must say where it came from, or the review is not accepted:", "",
              "- `\"origin\": \"revision\"`: a fix caused it. `caused_by` is the `id` of the earlier finding that was fixed.",
              "- `\"origin\": \"new_information\"`: something the owner said since the last round makes it a problem. `answer` is that item's `id` above.",
              "- `\"origin\": \"missed\"`: it was already there last time. `shown_by` says where the version reviewed last time shows it.", "",
              "Be exact: say `missed` when the problem was there before, whoever reviewed it.", ""]
    return lines


def render_instructions(step: Step, prompt: str, manifest: dict[str, Any], inputs: list[_Resolved], schema: dict[str, Any]) -> str:
    title = step.title or step.id
    lines = [
        f"# {title}",
        "",
        f"You are the worker for step `{manifest['step_path']}` (attempt {manifest['attempt']}) of a Baton run.",
        "Do this step's work only, as described below, and report through the result files.",
        "",
        "## Task",
        "",
        prompt.rstrip("\n"),
        "",
    ]
    if manifest.get("ratings"):
        lines += ["## Ratings", "",
                  "This work was rated " + tailoring.describe(manifest["ratings"]) + " (the recipe's complexity axes, in manifest.json "
                  "`ratings`). Size your work to them. If a rating looks wrong for what you find, say so in the result's "
                  "`rating_signal` (`{axis, suggested, reason}`); it does not stop your work.", ""]
    if manifest.get("roles_to_establish"):
        lines += ["## Records to establish", "",
                  "This process keeps standing records that each run updates. These have no record yet, so this run establishes "
                  "them (manifest.json `roles_to_establish`): " + ", ".join(f"`{x}`" for x in manifest["roles_to_establish"]) + ".", ""]
    if manifest.get("reconcile"):
        lines += ["## Merge required", "",
                  "Another run updated a record this step hands on after this run started. Start from its newer version, not the "
                  "one you were first given, and bring this run's changes into it, keeping what the other run added "
                  "(manifest.json `reconcile`):", ""]
        lines += [f"- `{x['role']}`: version {x['current_version']} is input `{x['input']}` (this run started from "
                  + (f"version {x['bound_version']})." if x["bound_version"] else "no version: it was to establish it).")
                  for x in manifest["reconcile"]]
        lines.append("")
    if manifest.get("item_changes"):  # the owner's answer about an item changed after this work began (§8.9; Decision 0252)
        lines += ["## Changed by the owner", "",
                  "After this work began, the owner changed what they had asked for. This stands over what your inputs say:", ""]
        for x in manifest["item_changes"]:
            lines.append(f"- It was: {x['before']}. It is now: {x['after']}. " + ("Go by it as it is now." if x["decision"] == "use" else
                                                                                 "The owner decided that this job goes on with it as it was."))
        lines.append("")
    lines += ["## Inputs", ""]
    if not inputs and not manifest["not_applicable"]:
        lines += ["This step has no inputs.", ""]
    for r in inputs:
        lines.append(f"### `{r.name}`")
        lines.append("")
        if r.kind == "dir":
            lines.append(f"Folder: `inputs/{r.filename}/` ({len(r.files or {})} files)")
        else:
            lines.append(f"File: `inputs/{r.filename}`" + (f" ({r.media_type})" if r.media_type else ""))
        lines.append("")
        if r.source is not None and r.source.get("kind") == "candidate":  # this run's saved draft (§5.2; Decision 0230)
            by = (f"as `{r.source['step']}` left it (attempt {r.source.get('attempt')})" if r.source.get("step") else
                  f"unchanged in this work, so as its accepted version {r.source.get('base_version')} left it")
            lines += [f"This is this work's draft of `{r.source['role']}`, {by}. It is not handed on yet: other work keeps using the "
                      "last accepted version until this draft is accepted. Check it as it is; changes to this copy go nowhere.", ""]
            continue
        if r.source is not None and r.source.get("kind") == "bundle":  # a set of files accepted together (§8.6)
            what = f"`{r.source['file']}` from the bundle" if r.source.get("file") else "The bundle"
            own = r.source.get("bound_by") == "continuity"
            lines += [f"{what} `{r.source['bundle']}` (`{r.source['path']}/`), version {r.source['version']}, exactly as accepted "
                      f"(tree `{r.source['tree']}` at commit `{r.source['commit']}`). "
                      + ("It is what this process keeps; you change it in the workspace, at its directory, not here." if own
                         else "Read it as it is: this is a copy, and changes to it go nowhere."), ""]
            continue
        if r.revision is not None:
            by = "an expert's answer the owner promoted" if r.revision.get("source") == "sme" else "the owner's edit of the published file"
            lines += [f"This is revision {r.revision['revision']} of `{r.revision['artifact']}` from `{r.revision['step_path']}`: {by}, ingested by the owner.", ""]
        if r.source is not None:
            how = "a file the owner attested" if r.source.get("kind") == "attested" else "a document an earlier process in this project published"
            edited = " The owner confirmed it as it is now, edited since it was accepted." if r.source.get("edited_since_accepted") else ""
            if r.source.get("draft_in_progress"):  # another job is still checking a newer draft (Decision 0238 Q4)
                edited += " A newer draft is being checked by other work; this is the version accepted before it."
            if r.source.get("kind") == "latest":  # another run's newer version of a standing record (§8.9)
                lines += [f"This is the newest version of `{r.source['path']}` (version {r.source.get('version')}), written by another "
                          "run after this one started. Merge your update into it (see \"Merge required\").", ""]
            elif r.source.get("bound_by") == "continuity":  # a continuing process's own record, carried forward (§8.6)
                lines += [f"This is the project document `{r.source['path']}` (version {r.source.get('version')}): the record this "
                          "process keeps, as its last accepted version left it. Build on it, and keep it current.", ""]
            else:
                lines += [f"This is the project document `{r.source['path']}` (version {r.source.get('version')}): {how}, "
                          f"confirmed by the owner for this work.{edited}", ""]
        if r.kind == "json" and len(r.content) <= INLINE_LIMIT:
            lines += ["```json", r.content.decode("utf-8").rstrip("\n"), "```", ""]
        elif r.kind == "json":
            lines += [f"Too large to inline ({len(r.content)} bytes); read the file.", ""]
    for na in manifest["not_applicable"]:
        lines += [f"### `{na['name']}`", "", f"Not applicable: {na['reason']}.", ""]
    lines += ["## Done when", ""]
    lines += [f"- {c}" for c in manifest["exit_criteria"]]
    if manifest["deadline"]:
        lines.append(f"- Finished before {manifest['deadline']}.")
    lines.append("")
    if manifest["prior_feedback"]:
        pf = manifest["prior_feedback"]
        if pf["reasons"] or pf.get("guidance"):
            lines += ["## Feedback on the previous attempt", ""]
        if pf["reasons"]:
            lines += [f"Attempt {pf['attempt']} was not accepted:", ""]
            lines += [f"- {r}" for r in pf["reasons"]]
            lines.append("")
        if pf.get("guidance"):
            lines += ["Additional guidance for this attempt:", "", pf["guidance"], ""]
        if pf.get("answers"):
            lines += ["## The owner's answers", "",
                      "Confirmed with the owner. `answer` is the confirmed answer; `owner_words` quotes the owner. "
                      "Use them as given; ask again only about what they leave open.", ""]
            for a in pf["answers"]:
                ans = a["answer"] if isinstance(a["answer"], str) else ", ".join(a["answer"])
                lines.append(f"- **{a['id']}**: {ans} (owner: \"{a['owner_words']}\")")
            lines.append("")
        if pf.get("prior_output"):
            po = pf["prior_output"]
            lines += ["## Your previous output", "",
                      f"Attempt {po['attempt']}'s output, which you sent with your questions, is in `{po['output']}`. The owner's answers "
                      "refer to it: an answer that accepts what you proposed accepts that output. Build on it; do not rebuild it from a summary.", ""]
        if pf.get("answers_earlier"):
            lines += ["## The owner's earlier answers", "",
                      "Confirmed with the owner in an earlier round or attempt; they still stand. Do not ask about them again. "
                      "Ask only about what they leave open, and if something has changed since, say what changed.", ""]
            for e in pf["answers_earlier"]:
                where = f"`{e['step']}`, " + (f"attempt {e['attempt']}" if e.get("attempt") is not None else "given before its attempt")
                for a in e["answers"]:
                    ans = a["answer"] if isinstance(a["answer"], str) else ", ".join(a["answer"])
                    asked = f" — asked: {a['ask']}" if a.get("ask") else ""  # an answer to a question nobody asked (Decision 0194)
                    lines.append(f"- **{a['id']}** ({where}){asked}: {ans} (owner: \"{a['owner_words']}\")")
            lines.append("")
        if pf["reasons"] or pf.get("guidance"):
            lines += ["Address every point above in this attempt.", ""]
        pr = pf.get("previous_round")
        if pr:
            arts = pr["artifacts"]
            lines += ["## The previous round", "",
                      f"This is a later round of a review loop. Your accepted result from round {pr['iteration']} is in `{pr['output']}`" + (
                          " (artifacts: " + ", ".join(f"`{a['path']}`" for a in arts) + ")" if arts else "") + ".",
                      "Start from it and amend it: change what the open findings, the gate reasons and the owner's answers call for, "
                      "and keep everything else as it is, with the names, ids and section numbers the findings refer to. "
                      "Do not rebuild it from your inputs.", ""]
            lines += _correction_lines(pr)
        rev = pf.get("revision")
        if rev:
            lines += ["## Revision", "", f"This step is being revised. The reason: {rev['reason']}", ""]
            lines += [f"Your previous accepted result is in `{rev['output']}`" + (
                " (artifacts: " + ", ".join(f"`{a['path']}`" for a in rev["artifacts"]) + ")" if rev["artifacts"] else ""
            ) + ". Start from it and change only what the reason calls for.", ""]
            lines += _correction_lines({"corrections": rev.get("corrections")})
            for chk in rev.get("inspections") or []:
                lines += [f"The check `{chk['step']}` (attempt {chk['attempt']}) examined your previous version" + (
                    f"; its full report is in `{chk['report']}`" if chk.get("report") else "") + ".", ""]
                if chk["defects"]:
                    lines += ["It found these problems. Correct each one:", ""]
                    lines += [f"- **{x['id']}**: {x['description']}" for x in chk["defects"]]
                    lines.append("")
                if chk["unresolved"]:
                    lines += ["It could not decide these; they will be settled for your new version:", ""]
                    lines += [f"- **{x['id']}**: {x['description']}" for x in chk["unresolved"]]
                    lines.append("")
            if rev.get("items"):
                lines += [
                    f"Items under `{rev['items']}` carry their current `id`. Echo the `id` of every item you keep "
                    "(changed or not); leave out items to drop; give new items no `id`.",
                    "",
                ]
    disposable = bool((manifest["prior_feedback"] or {}).get("findings")) or any(
        i.get("from") == "group.previous_iteration.findings" for i in manifest["inputs"]
    )
    pf_find = (manifest["prior_feedback"] or {}).get("findings")
    if pf_find:
        lines += ["Open findings of that attempt's review:", ""]
        lines += [f"- `{f['id']}` ({f.get('severity')}): {f.get('title')}" + (f" at `{f['location']}`" if f.get("location") else "") for f in pf_find]
        lines.append("")
    if disposable:
        lines += [
            "## Dispositions",
            "",
            "For each earlier finding you fixed or believe is wrong, you may add an entry to `dispositions` in",
            "`result.json`: `{\"step\": <the step that recorded it>, \"finding\": <its id>, \"disposition\": \"fixed\" | \"rejected\",",
            "\"evidence\": ...}`. `fixed` needs a commit SHA or a `file:line` in the project as it is when you submit, which",
            "may be a file you wrote in `../result/` (cite it by its path from the project root); `rejected` needs a",
            "`file:line` that exists at the reviewed commit, or a test reference `path::name`. Evidence is checked: a",
            "claim whose evidence does not check out is dropped, and your result is otherwise judged as usual. A disposition",
            "is only a claim until the next review confirms it (a finding reported again stays open). Present evidence so",
            "that someone without subject expertise can check it.",
            "",
        ]
    if "prior_findings" in manifest:
        lines += _review_round_lines(manifest["prior_findings"])
    lines += [
        "## Protocol",
        "",
        "- This directory is the packet. Do not modify anything in it.",
        "- Write results only to `../result/` (relative to this packet directory): artifacts under",
        "  `../result/artifacts/`, then `../result/result.json` **last**.",
    ]
    if manifest["workspace"] == "write":
        lines.append("- You may change the project working tree; record your commit as `commit_sha` in `output` if the schema asks.")
    elif manifest["workspace"] == "read":
        lines.append("- You may read the project working tree. Do not modify it.")
    else:
        lines.append("- Do not read or modify the project working tree.")
    if manifest["protected_paths"]:
        lines.append(f"- Never modify these paths: {', '.join(f'`{p}`' for p in manifest['protected_paths'])}.")
    lines += [
        "- `result.json` is a JSON object:",
        "",
        "```json",
        json.dumps(
            {
                "protocol": PROTOCOL,
                "packet_sha256": "<copy from manifest.json>",
                "status": "completed | blocked | failed",
                "output": "<matches output_schema.json when completed; partial output or {} otherwise>",
                "artifacts": [{"name": "<declared artifact name>", "path": "artifacts/<file>"}],
                "notes": "",
                "questions_for_human": [],
                "process_feedback": [],
                **({"dispositions": [{"step": "<step>", "finding": "<id>", "disposition": "fixed | rejected", "evidence": "<commit | file:line | path::test>"}]} if disposable else {}),
            },
            indent=2,
        ),
        "```",
        "",
        "- Use `blocked` with `questions_for_human` when only the owner can answer something you cannot go on",
        "  without; `failed` when you cannot do the step. Never guess or improvise around a mismatch: report it.",
        "- A `completed` result may also list `questions_for_human` for choices you made on a reasonable guess that",
        "  the owner should confirm, with your guess as `best_guess`. The work goes on; the owner's answers reach",
        "  later attempts and reviews. A choice the work cannot rest on until the owner decides is still `blocked`.",
        "- The output schema and required artifacts apply only to `completed` results. For `blocked` or `failed`,",
        "  return partial `output` or `{}` and list no artifacts. The result envelope, protocol and packet hash",
        "  must still be valid. An unanswered owner choice is `blocked`; never invent a decision to satisfy the schema.",
        *QUESTION_RULES,
        *determination_rules(manifest.get("determinations") == "required", manifest.get("summary") == "required"),
        "- Report friction with the process itself in `process_feedback`.",
        "",
    ]
    declared = manifest["required_artifacts"] + manifest["optional_artifacts"]
    if declared:
        lines += ["## Artifacts", ""]
        for a in declared:
            req = "required" if a in manifest["required_artifacts"] else "optional"
            mt = f", {a['media_type']}" if a.get("media_type") else ""
            lines.append(f"- `{a['name']}` ({req}{mt})")
        lines.append("")
    lines += ["## Output schema", "", "Also in `output_schema.json`.", "", "```json", json.dumps(schema, indent=2, ensure_ascii=False), "```", ""]
    return "\n".join(lines)


# ---------------------------------------------------------------------------
# Hashing and the packet directory
# ---------------------------------------------------------------------------


#: How a worker writes a question for the owner (§7.2; Decision 0198); the API runner's prompt says the same.
QUESTION_RULES = [
    "- Each question is `{\"id\", \"ask\", \"why\", \"brief\", \"about\", \"decides\", \"change_later\", \"best_guess\"?,",
    "  \"why_recommended\"?, \"gives_up\"?, \"options\"?: [{\"id\", \"label\", \"means\", \"pros\", \"cons\"}], \"settles\"?,",
    "  \"multi_select\"?, \"priority\"?: \"needed\" | \"helpful\"}`, written in the owner's terms (never this process's",
    "  vocabulary). Infer what you reasonably can and offer it as `best_guess`; ask only what you cannot infer.",
    "- `ask` is the question in one line; `why` is one line on what the answer changes.",
    "- `brief` is required on every question: an executive summary of about 60 to 150 words, in plain text, that",
    "  lets an owner who is not an expert decide with confidence: what the answer decides, what each option means in",
    "  practice with a concrete example, what each costs or gives up, and which you recommend and why.",
    "- Each option's `means` says in one or two sentences what choosing it leads to. Its `pros` and `cons` are lists of",
    "  one to three short phrases each, at most 15 words apiece; `[\"None found\"]` is a valid `cons`.",
    "- `about` lists the pieces of work the question concerns, or is `[]` for the whole goal or job: the ids of your",
    "  parts when your output has `parts`, otherwise a few words in the owner's terms.",
    "- `decides` is `first_version` (it settles only the first version) or `lasting`. `change_later` is",
    "  `{\"how\": \"easy\" | \"costly\" | \"hard\", \"why\"}`, `why` at most 15 words.",
    "- With options, `best_guess` is the label of the one you recommend, word for word. `why_recommended` (at most 30",
    "  words) goes with every `best_guess`; without options, so does `gives_up` (at most 30 words): what taking it costs.",
    "- `settles` lists the ids of the `determinations` your `best_guess` rests on, if any.",
]


def determination_rules(required: bool, summary: bool = False) -> list[str]:
    """How a worker says what it worked out, for the owner to hear before any question (§7.2; Decision 0254)."""
    return [
        "- `summary` and `determinations`, beside `output`, tell the owner what you worked out before they are asked anything. "
        + ("**Both are required here.**" if required else "**`summary` is required here:** the owner approves this work and reads it first. Give `determinations` when you settled "
           "something that shapes the project or a later question." if summary else "Give them when you settled something that shapes the project or a later question."),
        "  `summary` is at most 45 words. `determinations` is a list of at most 12 `{\"id\", \"what\", \"why\", \"about\",",
        "  \"change_later\"?}`: `what` you determined (at most 25 words), `why` (at most 40), and `about` and `change_later` as",
        "  for a question. Write them in the owner's terms, as proposals: nothing is decided until the owner decides it.",
    ]


def packet_digest(manifest: dict[str, Any], files: dict[str, str]) -> str:
    """``packet_sha256``; ``files`` maps POSIX paths (excluding manifest.json) to their SHA-256."""
    body = dict(manifest, packet_sha256=None)
    h = hashlib.sha256()
    h.update(PROTOCOL.encode("utf-8") + b"\n")
    h.update(canonical_json(body).encode("utf-8") + b"\n")
    for rel in sorted(files):
        h.update(f"{rel}\0{files[rel]}\n".encode("utf-8"))
    return h.hexdigest()


def _tree(root: Path) -> dict[str, str]:
    out = {}
    for p in sorted(root.rglob("*")):
        if p.is_file() or p.is_symlink():
            rel = p.relative_to(root).as_posix()
            out[rel] = hashlib.sha256(p.read_bytes()).hexdigest() if p.is_file() else "symlink"
    return out


def verify_packet(packet_dir: Path) -> tuple[str | None, list[str]]:
    """(packet_sha256 recorded in the manifest, problems). Empty problems: the packet is intact."""
    mpath = packet_dir / "manifest.json"
    if not mpath.is_file():
        return None, ["packet manifest.json is missing"]
    try:
        manifest = json.loads(read_text(mpath))
    except json.JSONDecodeError as e:
        return None, [f"packet manifest.json is not valid JSON ({e})"]
    recorded = manifest.get("packet_sha256")
    files = _tree(packet_dir)
    files.pop("manifest.json", None)
    problems = []
    if packet_digest(manifest, files) != recorded:
        problems.append("the packet was modified after it was built")
    return recorded, problems


def _make_read_only(root: Path) -> None:
    if os.name != "posix":
        for p in root.rglob("*"):
            if p.is_file():
                os.chmod(p, stat.S_IREAD)
        return
    for p in sorted(root.rglob("*"), key=lambda q: len(q.parts), reverse=True):
        os.chmod(p, 0o444 if p.is_file() else 0o555)
    os.chmod(root, 0o555)


def _make_writable(root: Path) -> None:
    for p in [root, *root.rglob("*")]:
        try:
            os.chmod(p, 0o700 if p.is_dir() else 0o600)
        except OSError:  # expected: best effort: a file that cannot be made writable fails the removal that follows, loudly
            pass


def remove_tree(root: Path) -> None:
    if root.exists():
        _make_writable(root)
        shutil.rmtree(root)


def _write_text(p: Path, text: str) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    p.write_bytes(text.encode("utf-8"))


@dataclass
class BuiltPacket:
    step_path: str
    attempt: int
    dir: Path
    result_dir: Path
    manifest: dict[str, Any]

    @property
    def sha256(self) -> str:
        return self.manifest["packet_sha256"]


def output_schema_for(loaded: LoadedRecipe, step: Step) -> dict[str, Any]:
    owned = versions.runtime_schema(step.output_schema)
    if owned is not None:
        return owned
    if step.output_schema:
        return loaded.schemas[step.output_schema]
    return {"$schema": versions.DRAFT_2020_12}


def unsupported_reason(node: Step | Group | None) -> str | None:
    """Why this runtime cannot run the node yet, or ``None``."""
    if node is None:
        return "not a step of the recipe (inside a group, a step path is <group>/<instance>/i<n>/<step>)"
    if isinstance(node, Group):
        return "a group is not dispatched itself; dispatch the steps of its instances"
    return None


def prior_feedback(
    record: RunRecord, step_path: str, attempt: int, guidance: str | None = None, revision: dict[str, Any] | None = None
) -> dict[str, Any] | None:
    """Reasons the previous attempt was not accepted, from its events, plus any retry guidance.

    ``revision`` (§8.9) is the reason the step is being revised and where the
    previous accepted result is in the packet; it stays until a revised result
    is accepted.
    """
    if attempt < 1:
        return None
    if revision is not None:
        base = prior_feedback(record, step_path, attempt, guidance) or {"attempt": attempt, "reasons": []}
        return {**base, "revision": revision}
    reasons: list[str] = []
    findings: list[dict[str, Any]] = []
    answers: list[dict[str, Any]] | None = None
    mine = record.attempt_events(step_path, attempt)
    asked = any(ev.type == "human_decision" and ev.data.get("kind") == "late_finding" and ev.data.get("decision") == "fix" for ev in mine)
    for ev in mine:
        if ev.type == "findings_recorded" and (ev.data.get("blocking") or asked):
            # The work goes back anyway, so what was found late goes with it (§9.2; Decision 0244).
            findings += [{"step": step_path, **f} for f in ev.data.get("findings") or [] if f.get("status") in ("open", "late")]
        if ev.type == "result_rejected" or (ev.type == "gate_failed" and not ev.data.get("advisory")):
            reasons += ev.data.get("reasons") or []
        elif ev.type == "step_escalated" and ev.data.get("questions"):
            reasons += [f"you asked the owner ({q['id']}): {q['ask']}" for q in recorded_questions(ev.data["questions"])]
        elif ev.type == "human_decision" and ev.data.get("kind") == "escalation" and ev.data.get("note"):
            reasons.append(f"the owner answered: {ev.data['note']}")
        elif ev.type == "human_decision" and ev.data.get("kind") == "answers":
            answers = list(ev.data.get("answers") or [])
            reasons.append("the owner answered your questions (confirmed answers below)")
    out: dict[str, Any] = {"attempt": attempt, "reasons": reasons}
    if answers is not None:
        out["answers"] = answers
    if findings:
        out["findings"] = findings
    if guidance:
        out["guidance"] = guidance
        return out
    return out if reasons else None


def held_inspections(ctx: RunContext, record: RunRecord, step_path: str, since: int) -> tuple[list[dict[str, Any]], dict[str, bytes]]:
    """The checks holding the version of ``step_path`` accepted at ``since``: for each inspector and verdict gate whose
    subject came from that step, its latest verdict when the report was valid but did not clear (§9.1). With the report,
    materialized under ``previous/checks/`` so a writer can open it."""
    latest: dict[tuple[str, int], Any] = {}
    for ev in record.events:
        if ev.type != "verdict_recorded" or ev.seq < since:
            continue
        froms = [v.get("from") or "" for v in ((ev.data.get("subject") or {}).get("version") or [])]
        if any(_ref_step(f) == step_path for f in froms):
            latest[(ev.step_path or "", int(ev.data.get("gate", 0)))] = ev
    out, files = [], {}
    for (path, gate), ev in sorted(latest.items()):
        d = ev.data
        if d.get("report") != "valid" or d.get("clearance") == "complete":
            continue
        if any(e.type == "gate_waived" and e.data.get("verdict_seq") == ev.seq for e in record.events):
            continue  # the owner made an exception to this result (§9.3): nothing in it is for the writer to fix
        defects, unresolved = list(d.get("defects") or []), list(d.get("unresolved") or [])
        settled = [r for e in record.events if e.type == "verdict_resolved" and e.data.get("verdict_seq") == ev.seq
                   for r in [{**x, "by": e.data.get("by")} for x in e.data.get("resolutions") or []]]
        if settled and not any(r["outcome"] == "defect" for r in settled) and not defects:
            continue  # every open item settled as satisfied: this check cleared it
        done = {r["id"] for r in settled}
        defects += [{"id": r["id"], "description": r["evidence"], "confirmed_by": r["by"]} for r in settled if r["outcome"] == "defect"]
        unresolved = [u for u in unresolved if u["id"] not in done]
        entry: dict[str, Any] = {"step": path, "attempt": ev.attempt, "gate": gate, "verdict": "failed" if defects else d.get("verdict"),
                                 "clearance": "blocked" if defects else d.get("clearance"), "defects": defects, "unresolved": unresolved,
                                 "verdict_seq": ev.seq}
        if d.get("output_sha256"):
            rel = f"previous/checks/{path.replace('/', '-')}-gate{gate}-attempt{ev.attempt}.json"
            files[rel] = ctx.log.cas.read(d["output_sha256"])
            entry["report"] = rel
        out.append(entry)
    return out, files


def _ref_step(raw: str) -> str | None:
    try:
        ref = refs.parse(raw)
    except refs.RefSyntaxError:  # expected: never for a recorded packet entry; such an entry names no step
        return None
    return ref.step if ref.kind in ("step_output", "step_artifact") else None


def _reviewed_result(ctx: RunContext, record: RunRecord, review_path: str) -> list[_Resolved]:
    """The result under review (§9.1): the reviewed step's current attempt, as intake registered it."""
    ready = None
    for ev in reversed(record.events):
        if ev.type == "step_ready" and ev.step_path == review_path and "review_of" in ev.data:
            ready = ev
            break
    if ready is None:
        raise EngineError("packet.no_review_request", f"{review_path} was not readied for a review")
    ppath, pn = ready.data["review_of"], ready.data["attempt"]
    sub = record.last("result_submitted", ppath, pn)
    if sub is None:  # pragma: no cover - a review is readied only after intake
        raise EngineError("packet.no_review_request", f"{ppath} attempt {pn} has no submitted result")
    out = []
    if sub.data.get("output_sha256"):
        value = json.loads(ctx.log.cas.read(sub.data["output_sha256"]))
        out.append(_Resolved("reviewed_output", f"review.{ppath}.attempt-{pn}.output", "json", "reviewed_output.json", _json_bytes(value), "application/json", value))
    for aname, a in sorted((sub.data.get("artifacts") or {}).items()):
        suffix = PurePosixPath(a.get("filename", "")).suffix
        out.append(_Resolved(f"reviewed_{aname}", f"review.{ppath}.attempt-{pn}.artifacts.{aname}", "file", f"reviewed_{aname}{suffix}", ctx.log.cas.read(a["sha256"]), a.get("media_type")))
    return out


def _open_items(record: RunRecord, settle_path: str) -> _Resolved:
    """What a reviewer settles (§9.1): the held verdict's sequence, which the answer echoes, and each open item."""
    ready = next((ev for ev in reversed(record.events) if ev.type == "step_ready" and ev.step_path == settle_path and "verdict_seq" in ev.data), None)
    if ready is None:
        raise EngineError("packet.no_review_request", f"{settle_path} was not readied to settle a verdict's open items")
    seq = int(ready.data["verdict_seq"])
    rec = next((ev for ev in record.events if ev.seq == seq), None)
    items = ready.data["items"] if "items" in ready.data else (rec.data.get("unresolved") if rec else [])
    value = {"verdict": seq, "subject": (rec.data.get("subject") if rec else None), "open_items": items or []}
    return _Resolved("open_items", f"verdict.{ready.data['review_of']}.open_items", "json", "open_items.json", _json_bytes(value), "application/json", value)


def _prior_findings(ctx: RunContext, record: RunRecord, node: Step, loc: groups.Located) -> dict[str, Any] | None:
    """The previous evaluation of the reviewer's line, with dispositions (what the reviewer re-checks)."""
    line = reviews.reviewer_line(ctx.recipe, node, loc)
    return reviews.prior_findings(record.events, line) if line is not None else None


def _reviewed_before(ctx: RunContext, record: RunRecord, node: Step, loc: groups.Located, entries: list[dict[str, Any]]) -> dict[str, tuple[str, bytes]]:
    """The version this review judged in its previous round (§7.1; Decision 0244), as ``name -> (path, content)``, so the
    reviewer can tell what was already there. A review gate's is the reviewed attempt's result; a findings step's is
    each input that has changed since, unless the recipe already gives it."""
    line = reviews.reviewer_line(ctx.recipe, node, loc)
    prev = reviews.latest_evaluation(record.events, line) if line is not None else None
    if prev is None:
        return {}
    found: dict[str, tuple[str, bytes]] = {}
    if reviews.review_target(node) is not None:
        sub = record.last("result_submitted", prev.step_path, prev.attempt)
        data = sub.data if sub is not None else {}
        if data.get("output_sha256"):
            found["reviewed_output"] = (".json", _json_bytes(json.loads(ctx.log.cas.read(data["output_sha256"]))))
        for name, a in sorted((data.get("artifacts") or {}).items()):
            found[f"reviewed_{name}"] = (PurePosixPath(a.get("filename", "")).suffix, ctx.log.cas.read(a["sha256"]))
    else:
        packet = ctx.attempt_dir(prev.step_path, prev.attempt) / "packet"
        try:
            before = json.loads(read_text(packet / "manifest.json")).get("inputs") or []
        except (OSError, ValueError):  # expected: the earlier packet is not on this machine; the reviewer goes without it
            return {}
        now = {e["name"]: e["sha256"] for e in entries}
        for e in before:
            f = packet / e["path"]
            if e["kind"] != "dir" and e["name"] in now and e["sha256"] not in now.values() and f.is_file():
                found[e["name"]] = (PurePosixPath(e["path"]).suffix, f.read_bytes())
    return {name: (f"previous/reviewed/{name}{suffix}", content) for name, (suffix, content) in found.items()}


def _iteration_free(path: str, depth: int) -> tuple[str, int | None]:
    """``path`` with the iteration of each of its ``depth`` enclosing groups replaced by ``i*``, and the innermost
    iteration: a group path is ``<group>/<instance>/i<n>/...`` (§5.8), so the same step in another round matches."""
    parts = path.split("/")
    iteration = None
    for j in range(depth):
        pos = 3 * j + 2
        m = groups._ITER.match(parts[pos]) if pos < len(parts) else None
        if m is not None:
            iteration = int(m.group(1))
            parts[pos] = "i*"
    return "/".join(parts), iteration


def answers_earlier(record: RunRecord, loc: groups.Located, step_path: str, attempt: int) -> list[dict[str, Any]]:
    """The owner's confirmed answers that last beyond one attempt (Decision 0181, item 2).

    For a step: every answer to it in an earlier iteration, or to an attempt before the previous one (whose answers
    are ``prior_feedback.answers``). For a review of a step (its ``~review``, or a findings step independent of it):
    every answer to that step, so the review does not fail what the owner chose. Oldest first."""
    node = loc.node
    depth = len(loc.frames)
    reviewed: str | None = None
    split = reviews.split_review(step_path)
    if split is not None:
        reviewed = split[0]
    elif reviews.is_reviewer(node) and isinstance(node, Step):
        # The step it reviews: the one it is independent of, else the one whose output it reads.
        firsts = node.independence.steps if node.independence is not None else []
        target = firsts[0] if firsts and firsts[0] != node.id else None
        if target is None:
            reads = [i.from_.split(".")[2] if i.from_.startswith("group.steps.") else i.from_.split(".")[1]
                     for i in node.inputs if i.from_.startswith(("group.steps.", "steps.")) and i.from_.endswith(".output")]
            target = reads[0] if len(reads) == 1 else None
        frame = loc.frame
        if target is not None and frame is not None and target in {c.id for c in frame.group.steps}:
            reviewed = groups.child_path(frame, target)
        elif target is not None:
            reviewed = target
    own, _ = _iteration_free(step_path, depth)
    target, _ = _iteration_free(reviewed, depth) if reviewed is not None else (None, None)
    out: list[dict[str, Any]] = []
    for ev in record.events:
        if ev.type != "human_decision" or ev.data.get("kind") != "answers" or not ev.step_path or not ev.data.get("answers"):
            continue
        key, iteration = _iteration_free(ev.step_path, depth)
        if key == target or (key == own and not (ev.step_path == step_path and ev.attempt == attempt - 1)):
            out.append({"step": ev.step_path, **({"iteration": iteration} if iteration is not None else {}), "attempt": ev.attempt,
                        "answers": list(ev.data["answers"])})
    return out


def _correction_lines(feedback: dict[str, Any]) -> list[str]:
    """What sent the work back under a declared correction (§7.1, §8.5): each check's outcome and its findings, and the
    owner's words with a grant. A program verdict's defects are listed with its inspection; this adds the rest."""
    out: list[str] = []
    for c in feedback.get("corrections") or []:
        out += [f"The check `{c['source']}` (attempt {c['attempt']}) sent this work back ({c['outcome']})" + (
            ": " + "; ".join(c["reasons"]) if c.get("reasons") else "") + "."]
        out += [f"- `{f['id']}` ({f.get('severity')}): {f.get('title')}" for f in c.get("findings") or []]
        if c.get("owner_note"):
            out += [f"The owner allowed this correction and said: \"{c['owner_note']}\""]
        out.append("")
    for chk in feedback.get("inspections") or []:
        out += [f"The check `{chk['step']}` (attempt {chk['attempt']}) found these problems in the work built on your previous version" + (
            f"; its full report is in `{chk['report']}`" if chk.get("report") else "") + ":", ""]
        out += [f"- **{x['id']}**: {x['description']}" for x in chk.get("defects") or []]
        out.append("")
    return out


def _previous_round_result(view: groups.View, loc: groups.Located, step_path: str) -> Event | None:
    """This step's accepted result in the previous round of its loop, when it runs again there (Decisions 0192, 0193).

    Only for a direct child of a ``repeat_until`` group (or of any group, in a round a declared correction started), in
    an iteration after the first, that the round runs again (``repeat_from`` on) and that is not a reviewer: a reviewer
    has its earlier findings as ``prior_findings``."""
    frame = loc.frame
    if frame is None or frame.iteration < 2:
        return None
    if reviews.split_review(step_path) is not None or reviews.is_reviewer(loc.node) or loc.node.id not in groups.iterated_ids(frame.group):
        return None
    if not frame.group.repeat_until:  # a round of a group that is no loop: only one a declared correction started (§8.5)
        started = next((e for e in view.iterations.get(frame.instance_path, []) if e.data.get("iteration") == frame.iteration), None)
        if started is None or not started.data.get("correction"):
            return None
        return view.accepted.get(groups.child_path(frame.at(frame.iteration - 1), loc.node.id))
    return view.previous_result(loc, loc.node.id)


def _blocked_output(ctx: RunContext, record: RunRecord, step_path: str, attempt: int) -> tuple[str, bytes] | None:
    """The output of attempt ``attempt`` when it was blocked and then answered: ``(sha256, bytes)`` (Decision 0181, item 3)."""
    if attempt < 1 or not any(ev.type == "human_decision" and ev.data.get("kind") == "answers" for ev in record.attempt_events(step_path, attempt)):
        return None
    sub = record.last("result_submitted", step_path, attempt)
    sha = sub.data.get("blocked_output_sha256") if sub is not None else None
    return (sha, ctx.log.cas.read(sha)) if sha else None


def task_digest(manifest: dict[str, Any]) -> str:
    """The task a packet gives, whoever does it: the run, step, attempt, recipe, inputs, exit criteria and prior feedback,
    without the worker's identity or tools. A shadow attempt's packet has the primary's task digest (§8.7)."""
    keys = ("run_id", "recipe_sha256", "step_path", "attempt", "workspace", "exit_criteria", "ratings", "protected_paths",
            "not_applicable", "required_artifacts", "optional_artifacts", "prior_feedback")
    body = {k: manifest.get(k) for k in keys}
    body["inputs"] = [{"name": i["name"], "sha256": i["sha256"]} for i in manifest.get("inputs") or []]
    return hashlib.sha256(json.dumps(body, sort_keys=True, ensure_ascii=False).encode("utf-8")).hexdigest()


def _workstream_keys(record: RunRecord) -> dict[str, Any]:
    """``workstream {id, name}`` for a run of a named workstream, and ``records_active`` for a recipe that offers optional
    records (§7.1; Decision 0208). Other packets are unchanged: an implicit workstream is never named (Decision 0211)."""
    ws = record.started.get("workstream")
    out: dict[str, Any] = {}
    if isinstance(ws, dict) and not ws.get("implicit") and ws.get("id"):
        out["workstream"] = {"id": ws["id"], "name": ws.get("name")}
    active = record.records_active()
    if active is not None:
        out["records_active"] = sorted(active)
    return out


def build_packet(
    ctx: RunContext,
    step_path: str,
    profile_name: str,
    profile: WorkerProfile,
    *,
    deadline: str | None = None,
    guidance: str | None = None,
    effort: str | None = None,
    into: Path | None = None,
) -> BuiltPacket:
    """Assemble and write the packet for the step's next attempt. Writes no events.

    ``into``: write ``packet/`` and ``result/`` there instead of the attempt's directory (a shadow attempt's own
    packet, §8.7: the same task for another worker, under that worker's identity).

    ``effort`` is the resolved effort (``effort`` or ``effort_from``, §8.7);
    ``deadline`` is supplied by the caller (the manifest's only clock reading).

    ``guidance`` (a retry's additive note from the Director, §13.1) is added to
    ``prior_feedback``; it never replaces inputs or reasons.

    Raises ``EngineError`` (step not ready, unsupported, ineligible profile) or
    ``HandoffError`` (missing required inputs); in both cases nothing is written.
    """
    loaded = ctx.recipe
    node = node_for(loaded, step_path)
    why = unsupported_reason(node)
    if why:
        raise EngineError("packet.unsupported_step", f"{step_path}: {why}")
    assert isinstance(node, Step)
    rs = ctx.log.state()
    current = rs.step(step_path)
    if current.state not in ("ready", "stale"):
        raise EngineError("packet.not_ready", f"{step_path} is {current.state}, not ready")
    view = view_of(ctx)
    loc = groups.locate(loaded, step_path)
    assert loc is not None
    why_not = view.live_reason(step_path)
    if why_not:
        raise EngineError("packet.not_current", f"{step_path}: {why_not}")
    if not view.deps_met(node, loc.frame):
        unmet = [d for d in node.depends_on if view.state(groups.child_path(loc.frame, d)) not in SATISFIES_DEPS]
        raise EngineError("packet.deps_unmet", f"{step_path}: dependencies not satisfied: {', '.join(unmet)}")
    gaps = [] if node.program is not None else requirement_gaps(node.requires, node.workspace, profile, loaded.vocab)
    if gaps:
        raise EngineError("packet.ineligible_profile", f"{profile_name} cannot do {step_path}: {'; '.join(gaps)}")

    record = ctx.record()
    inputs, not_applicable = resolve_inputs(ctx, node, record, step_path, view)
    target = reviews.review_target(node)
    if target is not None:
        inputs += _reviewed_result(ctx, record, step_path)
    if reviews.is_settle(node):
        inputs.append(_open_items(record, step_path))
    reconcile = []
    if loaded.recipe.project_outputs:  # a standing record that moved on since this run bound it: merge into it (§7.1, §8.9)
        from .handoff import latest_inputs

        for lt in latest_inputs(ctx, node, step_path):
            name = f"{lt['role']}.latest"
            inputs.append(_Resolved(name, f"project.{lt['role']}.latest", "file", f"{name}{PurePosixPath(lt['path'] or '').suffix}",
                                    ctx.log.cas.read(lt["sha256"]), None,
                                    source={"kind": "latest", "path": lt["path"], "version": lt["version"]}))
            reconcile.append({"role": lt["role"], "input": name, "bound_version": lt["bound_version"], "current_version": lt["version"]})
    attempt = current.attempt + 1
    level = tailoring.ordered(loaded.recipe.complexity, record.ratings())
    schema = output_schema_for(loaded, node)
    prompt = read_text(loaded.root / node.prompt) if node.prompt is not None else None

    # Static files keep their own names; two of one name (two kits' guide.md) each go in a folder named for their input.
    names = [r.filename for r in inputs]
    for r in inputs:
        if r.ref.startswith("static.") and names.count(r.filename) > 1:
            r.filename = f"{r.name}/{r.filename}"
    files: dict[str, bytes] = {}
    entries = []
    for r in inputs:
        rel = f"inputs/{r.filename}"
        if rel in files or any(f.startswith(rel + "/") for f in files):
            raise EngineError("packet.input_collision", f"{step_path}: two inputs write {rel}")
        if r.kind == "dir":  # a bundle's files under inputs/<name>/; its hash is over their paths and hashes, in order
            listing = "".join(f"{p}\0{hashlib.sha256(c).hexdigest()}\n" for p, c in sorted((r.files or {}).items()))
            for p, c in (r.files or {}).items():
                files[f"{rel}/{p}"] = c
            entry = {"name": r.name, "from": r.ref, "kind": "dir", "path": f"{rel}/", "sha256": hashlib.sha256(listing.encode()).hexdigest(),
                     "files": len(r.files or {})}
            if r.source is not None:
                entry["source"] = r.source
            entries.append(entry)
            continue
        files[rel] = r.content
        entry = {"name": r.name, "from": r.ref, "kind": r.kind, "path": rel, "sha256": hashlib.sha256(r.content).hexdigest()}
        if r.media_type:
            entry["media_type"] = r.media_type
        if r.revision is not None:
            entry["human_revision"] = r.revision
        if r.source is not None:
            entry["source"] = r.source
        if r.index is not None:
            entry["index"] = r.index
        entries.append(entry)
    files["output_schema.json"] = (json.dumps(schema, indent=2, ensure_ascii=False) + "\n").encode("utf-8")
    revision = None
    rev = revision_of(record, step_path)
    if rev is not None:
        revised, previous = rev
        prev_output = json.loads(ctx.log.cas.read(previous.data["output_sha256"])) if previous.data.get("output_sha256") else None
        prev_output = view.with_item_ids(loc, prev_output)
        files["previous/output.json"] = _json_bytes(prev_output)
        arts = []
        for aname, a in sorted((previous.data.get("artifacts") or {}).items()):
            rel = f"previous/artifacts/{aname}{PurePosixPath(a.get('filename', '')).suffix}"
            files[rel] = ctx.log.cas.read(a["sha256"])
            arts.append({"name": aname, "path": rel})
        revision = {"reason": revised.data.get("reason", ""), "attempt": previous.attempt, "output": "previous/output.json", "artifacts": arts,
                    **({"axes": revised.data["axes"]} if revised.data.get("axes") else {})}
        fed = view.fed_groups(loc)
        if len(fed) == 1 and fed[0][2]:
            revision["items"] = "output." + ".".join(fed[0][2])
        if revised.data.get("correction"):  # what sent the work back, from the rule that authorized it (§7.1, §8.5)
            from . import corrections as cr

            revision["corrections"] = cr.evidence(record.events, int(revised.data["correction"]))
        checks, check_files = held_inspections(ctx, record, step_path, previous.seq)
        if checks:
            revision["inspections"] = checks  # what the checks found in the version being corrected (§7.1, §9.1)
            files.update(check_files)

    previous_round = None
    prev = _previous_round_result(view, loc, step_path) if revision is None and loc is not None else None
    if prev is not None:
        files["previous_round/output.json"] = _json_bytes(json.loads(ctx.log.cas.read(prev.data["output_sha256"])) if prev.data.get("output_sha256") else None)
        arts = []
        for aname, a in sorted((prev.data.get("artifacts") or {}).items()):
            rel = f"previous_round/artifacts/{aname}{PurePosixPath(a.get('filename', '')).suffix}"
            files[rel] = ctx.log.cas.read(a["sha256"])
            arts.append({"name": aname, "path": rel})
        frame = loc.frame
        assert frame is not None
        previous_round = {"iteration": frame.iteration - 1, "attempt": prev.attempt, "output": "previous_round/output.json", "artifacts": arts}
        started = next((e for e in reversed(record.events) if e.type == "iteration_started" and e.step_path == frame.instance_path
                        and e.data.get("iteration") == frame.iteration), None)
        if started is not None and started.data.get("correction"):  # a later check sent the work back here (§7.1, §8.5)
            from . import corrections as cr

            seq = int(started.data["correction"])
            previous_round["corrections"] = cr.evidence(record.events, seq)
            auth = next((e for e in record.events if e.seq == seq), None)
            if auth is not None and auth.data.get("submission"):
                checks, check_files = held_inspections(ctx, record, auth.data["subject"], int(auth.data["submission"]))
                if checks:
                    previous_round["inspections"] = checks
                    files.update(check_files)

    feedback = prior_feedback(record, step_path, attempt - 1, guidance, revision)
    if previous_round is not None:
        feedback = feedback or {"attempt": attempt - 1, "reasons": []}
        feedback["previous_round"] = previous_round
    earlier = answers_earlier(record, loc, step_path, attempt) if loc is not None else []
    blocked = _blocked_output(ctx, record, step_path, attempt - 1)
    if earlier or blocked:
        feedback = feedback or {"attempt": attempt - 1, "reasons": []}
    if earlier:
        feedback["answers_earlier"] = earlier
    if blocked is not None:
        files["blocked/output.json"] = blocked[1]
        feedback["prior_output"] = {"attempt": attempt - 1, "output": "blocked/output.json", "sha256": blocked[0]}

    from . import item_changes

    def art(a: Any) -> dict[str, Any]:
        return {"name": a.name, "media_type": a.media_type} if a.media_type else {"name": a.name}

    manifest: dict[str, Any] = {
        "protocol": PROTOCOL,
        "run_id": ctx.run_id,
        "recipe": loaded.recipe.ref,
        "recipe_sha256": loaded.sha256,
        "step_path": step_path,
        "attempt": attempt,
        "effort": effort or node.effort,
        "deadline": deadline,
        "workspace": node.workspace,
        "exit_criteria": exit_criteria(node, level, record.unbound_roles(), record.records_active()) + _handoff_exit(ctx, node, step_path),
        **({"ratings": level} if tailoring.is_multi(loaded.recipe.complexity) else {}),  # one axis: unchanged packets
        **_workstream_keys(record),  # a named workstream, and the kept records when the recipe offers a choice (§7.1)
        **({"roles_to_establish": record.roles_to_establish()} if record.roles_to_establish() else {}),  # only then (§7.1)
        **({"reconcile": reconcile} if reconcile else {}),  # only then (§7.1)
        "protected_paths": node.protect_paths(),
        "worker_profile": profile_name,
        "worker_profile_sha256": profile_sha256(profile),
        "inputs": entries,
        "not_applicable": not_applicable,
        "required_artifacts": [art(a) for a in node.artifacts if a.required],
        "optional_artifacts": [art(a) for a in node.artifacts if not a.required],
        "prior_feedback": feedback,
        **({"item_changes": changed} if (changed := item_changes.notices(ctx, node)) else {}),
        "packet_sha256": None,
    }
    tools = runner_tools_for(profile, node)
    if tools:
        # Only packets for Baton's API runner with tools carry the keys: other packets are unchanged (criterion 11).
        manifest["tools"] = tools
        manifest["tool_calls"] = node.tool_calls or DEFAULT_TOOL_CALLS
        if "search" in tools:
            manifest["search"] = profile.search_via()  # "provider", or the declared search provider's name (Decision 0168)
    if reviews.is_reviewer(node):
        manifest["prior_findings"] = _prior_findings(ctx, record, node, loc)
        if manifest["prior_findings"] is not None:
            before = _reviewed_before(ctx, record, node, loc, entries)
            files.update({rel: content for rel, content in before.values()})
            if before:
                manifest["prior_findings"]["reviewed_before"] = [{"name": k, "path": v[0]} for k, v in before.items()]
    if node.program is not None:
        # A program reads no instructions; its runner reads the manifest (§7.1, §5.9). Only program packets carry the key.
        program = loaded.programs[node.program]
        manifest["program"] = {"id": program.id, "sha256": program.sha256, "lock_sha256": program.lock_sha256}
    else:
        manifest["questions"] = INFORMED  # what a question must carry (§7.1; Decisions 0198, item 7, and 0254, item 9)
        if node.determinations == "required" and profile.adapter != "manual":  # a person is not asked for them
            manifest["determinations"] = "required"
        if any(isinstance(g, HumanGate) for g in node.gates) and profile.adapter != "manual":  # the owner approves it: say what it is
            manifest["summary"] = "required"
        files["INSTRUCTIONS.md"] = render_instructions(node, prompt or "", manifest, inputs, schema).encode("utf-8")
    manifest["packet_sha256"] = packet_digest(manifest, {k: hashlib.sha256(v).hexdigest() for k, v in files.items()})

    # Write: a temp directory renamed into place, then made read-only. An earlier
    # packet for the same (not yet dispatched) attempt is replaced.
    adir = ensure_dir(into if into is not None else ctx.attempt_dir(step_path, attempt))
    tmp = adir / f".packet-{secrets.token_hex(6)}"
    try:
        for rel, content in files.items():
            (tmp / rel).parent.mkdir(parents=True, exist_ok=True)
            (tmp / rel).write_bytes(content)
        _write_text(tmp / "manifest.json", json.dumps(manifest, **JSON_DUMP) + "\n")
        pdir, rdir = adir / "packet", adir / "result"
        remove_tree(pdir)
        remove_tree(rdir)
        os.replace(tmp, pdir)
    finally:
        remove_tree(tmp)
    _make_read_only(pdir)
    ensure_dir(rdir / "artifacts")
    return BuiltPacket(step_path, attempt, pdir, rdir, manifest)
