"""What a run hands to the next (§8.7, §10.4; Decisions 0195, 0196): the handoff contract's publishing and close.

A continuing recipe's *standing* roles (§5.1) are living documents at fixed paths. This module holds the rules that
turn them into a contract Baton enforces on shape only:

* **Silent update.** Publishing a standing role is not a conflict when this run bound the role's latest version, or
  established it, and nobody edited the file since (the rest of §10.4 is unchanged).
* **Workspace source.** A role a ``workspace: write`` step commits in place becomes a new version when that step is
  accepted and the file differs from the version the run started from (``artifact_published {source: workspace}``).
* **Unchanged.** A producing step that leaves a standing role as it was says so in its result (``unchanged
  [{role, reason}]``, §7.2), recorded on acceptance as ``output_unchanged``; a skipped or imported producer records it
  by itself (Decision 0196, Q9).
* **Close.** A continuing run completes only when each standing role has, from this run, a publication or an
  ``output_unchanged``.
* **No lost update** (§8.9). A run *sees* the version it bound, then each newer version Baton gave it since (a hold's
  merge, or the latest at its lease). A producing step whose record moved on past what the run saw is held at
  acceptance (``output_held``) and gets a merge attempt with ``project.<role>.latest``, not counted against its budget.
  ``append`` refuses a new version that does not begin with the seen version's bytes (``output.append_rewrote``).
  ``serialize`` lets one active run at a time dispatch a role's producer (``role_lease_acquired``); the others wait
  (``waiting_on_lease``) until the lease is released at close or by the owner.
"""

from __future__ import annotations

import json
from typing import Any

from .packet import EngineError, RunContext
from .publish import PublishError, file_sha, project_root, render_target


def _step_of(out: Any) -> str:
    return out.from_.removeprefix("steps.").split(".", 1)[0]


def _artifact_of(out: Any) -> str | None:
    _, _, name = out.from_.partition(".artifacts.")
    return name or None


def is_workspace(out: Any) -> bool:
    return out.from_.endswith(".workspace")


def standing_role_for(recipe: Any, step_id: str, artifact: str) -> Any | None:
    """The standing role a step's published artifact hands on, if any."""
    for o in recipe.standing_outputs():
        if not is_workspace(o) and _step_of(o) == step_id and _artifact_of(o) == artifact:
            return o
    return None


def produced_by(recipe: Any, step_id: str) -> list[Any]:
    """The standing roles a top-level step produces."""
    return [o for o in recipe.standing_outputs() if _step_of(o) == step_id]


# ---------------------------------------------------------------------------
# Silent update (§10.4)
# ---------------------------------------------------------------------------


def standing_current(ctx: RunContext, role: str, target: str, now: str | None) -> bool:
    """Whether this run may update the standing record at ``target`` without asking: the record's latest version is
    one this run saw (bound, merged or leased) or its own, and the living file still holds that version."""
    from .documents import collect

    doc = collect(ctx.store).get(target)
    if doc is None or now != doc.latest.sha256:
        return False
    if doc.latest.source.get("run") == ctx.run_id:
        return True
    version, _ = seen(ctx, role, target)
    return version == len(doc.versions)


def output_for(recipe: Any, role: str) -> Any | None:
    return next((o for o in recipe.standing_outputs() if o.role == role), None)


def role_target(ctx: RunContext, out: Any) -> str | None:
    """Where a standing role lives in this project: its artifact's rendered ``publish.to``, or its workspace path."""
    if is_workspace(out):
        return _workspace_target(ctx, out)
    from .documents import standing_path

    return standing_path(ctx.recipe.recipe, out, {"paths": (ctx.project or {}).get("paths"), "project": (ctx.project or {}).get("project")},
                         project_root(ctx))


def seen(ctx: RunContext, role: str, target: str | None = None) -> tuple[int, str | None]:
    """``(version, sha256)`` of the newest version of a standing record this run has seen: the one it bound, or a newer
    one Baton gave it since (a hold's merge, its lease); ``(0, None)`` for a record it establishes."""
    version, sha = 0, None
    ev = ctx.record().binding(role)
    if ev is not None:
        docs = ev.data.get("documents") or []
        if len(docs) == 1 and (target is None or docs[0].get("path") == target):
            version, sha = int(docs[0].get("version") or 0), docs[0].get("sha256")
    for e in ctx.log.events():
        if e.type in ("output_held", "role_lease_acquired") and e.data.get("role") == role and (e.data.get("current_version") or 0) > version:
            version, sha = int(e.data["current_version"]), e.data.get("current_sha256")
    return version, sha


def bound_version(ctx: RunContext, role: str) -> int:
    ev = ctx.record().binding(role)
    docs = (ev.data.get("documents") or []) if ev is not None else []
    return int(docs[0].get("version") or 0) if len(docs) == 1 else 0


def moved_on(ctx: RunContext, out: Any) -> dict[str, Any] | None:
    """The standing record's newer version, when another run published or attested one past what this run saw:
    ``{role, path, bound_version, current_version, current_sha256}``, its bytes put in this run's CAS."""
    from .documents import accepted_bytes, collect

    target = role_target(ctx, out)
    doc = collect(ctx.store).get(target) if target is not None else None
    if doc is None:
        return None
    version, _ = seen(ctx, out.role, target)
    if len(doc.versions) <= version or doc.latest.source.get("run") == ctx.run_id:
        return None
    content = accepted_bytes(ctx.store, doc.latest)
    if content is None:
        return None
    sha = ctx.log.cas.put(content)
    return {"role": out.role, "path": target, "bound_version": version, "current_version": len(doc.versions), "current_sha256": sha,
            **({"current_run": doc.latest.source["run"]} if doc.latest.source.get("run") else {})}


def latest_inputs(ctx: RunContext, step: Any, step_path: str) -> list[dict[str, Any]]:
    """For a producing step: each standing record this run saw a newer version of than it bound, to merge into
    (§7.1 ``project.<role>.latest``): ``{role, path, version, sha256, bound_version}``."""
    if "/" in step_path or not ctx.recipe.recipe.project_outputs:
        return []
    out = []
    for o in produced_by(ctx.recipe.recipe, step.id):
        target = role_target(ctx, o)
        version, sha = seen(ctx, o.role, target)
        if sha is not None and version > bound_version(ctx, o.role):
            out.append({"role": o.role, "path": target, "version": version, "sha256": sha, "bound_version": bound_version(ctx, o.role)})
    return out


def updates(ctx: RunContext, step_path: str, artifacts: dict[str, Any]) -> list[tuple[Any, bytes | None]]:
    """The standing records an attempt updates: ``(output, new bytes)``."""
    if "/" in step_path:
        return []
    out: list[tuple[Any, bytes | None]] = []
    step_id = step_path
    for o in produced_by(ctx.recipe.recipe, step_id):
        if is_workspace(o):
            if _workspace_changed(ctx, o):
                target = _workspace_target(ctx, o)
                out.append((o, (project_root(ctx) / target).read_bytes() if target else None))
        else:
            reg = artifacts.get(_artifact_of(o) or "")
            if reg is not None:
                sha = reg.get("sha256") if isinstance(reg, dict) else None
                out.append((o, ctx.log.cas.read(sha) if sha and ctx.log.cas.has(sha) else None))
    return out


def holds(ctx: RunContext, step_path: str, artifacts: dict[str, Any]) -> list[dict[str, Any]]:
    """Each standing record this attempt updates that moved on past what the run saw (criterion 6)."""
    out = []
    for o, _ in updates(ctx, step_path, artifacts):
        m = moved_on(ctx, o)
        if m is not None:
            out.append({**m, "step": step_path, "strategy": ctx.recipe.recipe.output_concurrency(o)})
    return out


def hold_message(h: dict[str, Any]) -> str:
    who = f" by run {h['current_run']}" if h.get("current_run") else ""
    return (f"standing record {h['role']!r} moved on: version {h['current_version']} was written{who} after this run saw version "
            f"{h['bound_version']}; the step merges its update into the newer version (project.{h['role']}.latest) and is checked again")


def append_problems(ctx: RunContext, step_path: str, artifacts: dict[str, Any]) -> list[str]:
    """``append`` roles: a new version begins with the bytes of the version this run saw (``output.append_rewrote``)."""
    from .documents import accepted_bytes, collect

    problems = []
    for o, new in updates(ctx, step_path, artifacts):
        if ctx.recipe.recipe.output_concurrency(o) != "append" or new is None:
            continue
        target = role_target(ctx, o)
        _, sha = seen(ctx, o.role, target)
        base = ctx.log.cas.read(sha) if sha and ctx.log.cas.has(sha) else None
        if base is None:
            doc = collect(ctx.store).get(target) if target else None
            if doc is not None and doc.latest.source.get("run") == ctx.run_id:
                base = accepted_bytes(ctx.store, doc.latest)
        if base is not None and not new.startswith(base):
            problems.append(f"output.append_rewrote: standing record {o.role!r} is append-only: the new version must begin with the "
                            "current one unchanged and add after it")
    return problems


# ---------------------------------------------------------------------------
# Role leases (§8.9; serialize)
# ---------------------------------------------------------------------------


def lease_roles(recipe: Any, step_id: str) -> list[str]:
    """The ``serialize`` roles a top-level step produces."""
    return [o.role for o in produced_by(recipe, step_id) if recipe.output_concurrency(o) == "serialize"]


def held_leases(events: list[Any]) -> dict[str, Any]:
    """role -> the ``role_lease_acquired`` event of a lease a run still holds (closed runs hold none)."""
    if any(e.type in ("run_completed", "run_abandoned") for e in events):
        return {}
    out: dict[str, Any] = {}
    for e in events:
        if e.type == "role_lease_acquired":
            out[e.data["role"]] = e
        elif e.type == "role_lease_released":
            out.pop(e.data.get("role"), None)
    return out


def lease_holder(ctx: RunContext, role: str, target: str | None) -> dict[str, Any] | None:
    """Another active run holding the lease on this role's record (the same path), with when it took it."""
    for rid in ctx.store.run_ids():
        if rid == ctx.run_id:
            continue
        try:
            events = ctx.store.run(rid).events()
        except Exception:  # expected: an unreadable run log holds nothing here; its own commands report it
            continue
        ev = held_leases(events).get(role)
        if ev is not None and (target is None or ev.data.get("path") in (None, target)):
            return {"run": rid, "step": ev.step_path, "since": ev.ts}
    return None


def acquire(ctx: RunContext, step_path: str) -> list[dict[str, Any]]:
    """Take the leases a producing step needs before its dispatch (the caller holds the project lock). Returns the
    leases held by other runs, each recorded once as ``waiting_on_lease``; empty when the step may go."""
    if "/" in step_path:
        return []
    recipe = ctx.recipe.recipe
    roles = lease_roles(recipe, step_path)
    if not roles:
        return []
    mine = held_leases(ctx.log.events())
    blocked = []
    for role in roles:
        if role in mine:
            continue
        target = role_target(ctx, output_for(recipe, role))
        holder = lease_holder(ctx, role, target)
        if holder is not None:
            blocked.append({"role": role, **holder})
    if blocked:
        events = ctx.log.events()
        for b in blocked:
            last = next((e for e in reversed(events) if e.type in ("waiting_on_lease", "role_lease_acquired") and e.data.get("role") == b["role"]
                         and e.step_path == step_path), None)
            if last is None or last.type != "waiting_on_lease" or last.data.get("holder") != b["run"]:
                ctx.log.append("waiting_on_lease", step_path=step_path, data={"role": b["role"], "holder": b["run"], "holder_step": b["step"]})
        return blocked
    for role in roles:
        if role in mine:
            continue
        o = output_for(recipe, role)
        target = role_target(ctx, o)
        m = moved_on(ctx, o)
        data: dict[str, Any] = {"role": role, "path": target}
        if m is not None:  # the record moved on since this run bound it: this run starts from the newer version
            data.update(current_version=m["current_version"], current_sha256=m["current_sha256"])
        ctx.log.append("role_lease_acquired", step_path=step_path, data=data)
    return []


def waiting(ctx: RunContext) -> list[dict[str, Any]]:
    """This run's steps waiting on another run's role lease: ``{step_path, role, holder, since}``."""
    events = ctx.log.events()
    latest: dict[tuple[str, str], Any] = {}
    for e in events:
        if e.type in ("waiting_on_lease", "role_lease_acquired"):
            latest[(e.step_path, e.data.get("role"))] = e
    out = []
    for (sp, role), e in sorted(latest.items()):
        if e.type != "waiting_on_lease" or ctx.log.state().step(sp).state != "ready":
            continue
        o = output_for(ctx.recipe.recipe, role)
        holder = lease_holder(ctx, role, role_target(ctx, o)) if o is not None else None
        if holder is not None:
            first = next(x for x in events if x.type == "waiting_on_lease" and x.step_path == sp and x.data.get("role") == role
                         and x.seq >= _since_acquired(events, sp, role))
            out.append({"step_path": sp, "role": role, "holder": holder["run"], "waiting_since": first.ts})
    return out


def _since_acquired(events: list[Any], step_path: str, role: str) -> int:
    last = next((e.seq for e in reversed(events) if e.type == "role_lease_acquired" and e.data.get("role") == role), 0)
    return last


def release_all(ctx: RunContext, cause: str) -> int:
    """Release every lease this run holds (``completed``, ``abandoned``): the number released."""
    held = held_leases(ctx.log.events())
    for role in sorted(held):
        ctx.log.append("role_lease_released", data={"role": role, "cause": cause})
    return len(held)


# ---------------------------------------------------------------------------
# Intake (§7.2)
# ---------------------------------------------------------------------------


def intake_problems(ctx: RunContext, step: Any, step_path: str, artifacts: dict[str, Any], unchanged: list[dict[str, str]]) -> list[str]:
    """What a completed result owes the handoff: each standing role this step produces is updated or declared
    unchanged, never both, and a role this run establishes is never unchanged."""
    recipe = ctx.recipe.recipe
    if "/" in step_path:
        roles: list[Any] = []
    else:
        roles = produced_by(recipe, step.id)
    names = {o.role: o for o in roles}
    problems = []
    seen: set[str] = set()
    for u in unchanged:
        if u["role"] not in names:
            problems.append(f"unchanged names {u['role']!r}, which this step does not hand on as a standing record")
        elif u["role"] in seen:
            problems.append(f"unchanged names {u['role']!r} more than once")
        seen.add(u["role"])
    establish = set(ctx.record().roles_to_establish())
    for o in roles:
        declared = o.role in seen
        if declared and o.role in establish:
            problems.append(f"standing record {o.role!r} has no version yet: this run establishes it, so it cannot be unchanged")
            continue
        if is_workspace(o):
            changed = _workspace_changed(ctx, o)
            if changed is None:
                problems.append(f"standing record {o.role!r}: its path cannot be rendered")
            elif changed and declared:
                problems.append(f"standing record {o.role!r} was changed in the workspace but is declared unchanged")
            elif not changed and not declared:
                problems.append(f"standing record {o.role!r}: update {_workspace_target(ctx, o)} or declare it unchanged with a reason "
                                "(result `unchanged`)")
        else:
            updated = _artifact_of(o) in artifacts
            if updated and declared:
                problems.append(f"standing record {o.role!r} is both returned (artifact {_artifact_of(o)!r}) and declared unchanged")
            elif not updated and not declared:
                problems.append(f"standing record {o.role!r}: return artifact {_artifact_of(o)!r} or declare it unchanged with a reason "
                                "(result `unchanged`)")
    if not problems:
        problems += append_problems(ctx, step_path, artifacts)
    return problems


def exit_lines(ctx: RunContext, step: Any, step_path: str) -> list[str]:
    """What "done" means for the standing records a step hands on (§7.1): update each, or say why it needs no change."""
    if "/" in step_path:
        return []
    establish = set(ctx.record().roles_to_establish())
    out = []
    for o in produced_by(ctx.recipe.recipe, step.id):
        what = f"update `{_workspace_target(ctx, o)}` in the workspace" if is_workspace(o) else f"return artifact `{_artifact_of(o)}`"
        if o.role in establish:
            out.append(f"Standing record `{o.role}` has no version yet: {what} to establish it.")
        else:
            out.append(f"Standing record `{o.role}` is handed to the next run: {what} with it brought up to date, or, if it needs "
                       f"no change, list it in result.json `unchanged` as `{{\"role\": \"{o.role}\", \"reason\": \"...\"}}`.")
    return out


def _workspace_target(ctx: RunContext, out: Any) -> str | None:
    try:
        return render_target(ctx, out.path)
    except PublishError:  # expected: an unmapped paths key; start's configuration check names it
        return None


def _baseline_sha(ctx: RunContext, out: Any, target: str) -> str | None:
    """The bytes the run started from at ``target``: its binding of the role there, else the document's latest
    accepted version, else nothing."""
    from .documents import collect

    ev = ctx.record().binding(out.role)
    if ev is not None:
        docs = ev.data.get("documents") or []
        if len(docs) == 1 and docs[0].get("path") == target:
            return docs[0].get("sha256")
    doc = collect(ctx.store).get(target)
    return doc.latest.sha256 if doc is not None else None


def _workspace_changed(ctx: RunContext, out: Any) -> bool | None:
    target = _workspace_target(ctx, out)
    if target is None:
        return None
    now = file_sha(project_root(ctx) / target)
    if now is None:
        return False
    return now not in (_baseline_sha(ctx, out, target), _latest_sha(ctx, target))


def _latest_sha(ctx: RunContext, target: str) -> str | None:
    """The latest accepted version's hash at ``target`` (another run's commit there is not this run's change)."""
    from .documents import collect

    doc = collect(ctx.store).get(target)
    return doc.latest.sha256 if doc is not None else None


# ---------------------------------------------------------------------------
# On acceptance: workspace publications and unchanged declarations
# ---------------------------------------------------------------------------


def _last_pass(events: list[Any], step_id: str) -> Any:
    return next((e for e in reversed(events) if e.step_path == step_id and e.type in ("step_passed", "step_imported", "step_revised",
                                                                                      "step_skipped", "step_unskipped")), None)


def record_due(ctx: RunContext) -> int:
    """Record what accepted (or skipped) producing steps hand on; the number of events appended."""
    recipe = ctx.recipe.recipe
    if not recipe.project_outputs:
        return 0
    log = ctx.log
    events = log.events()
    done = {(e.data.get("role") or e.data.get("artifact"), e.data.get("passed_seq")) for e in events
            if e.type in ("output_unchanged", "artifact_published")}
    n = 0
    for out in recipe.project_outputs:
        sid = _step_of(out)
        ev = _last_pass(events, sid)
        if ev is None or (out.role, ev.seq) in done:
            continue
        standing = recipe.is_standing(out)
        if ev.type == "step_skipped" and standing:
            log.append("output_unchanged", step_path=sid, data={"role": out.role, "reason": "skipped", "step": sid, "passed_seq": ev.seq})
            n += 1
        elif ev.type == "step_imported" and standing:
            log.append("output_unchanged", step_path=sid, data={"role": out.role, "reason": "imported", "step": sid, "passed_seq": ev.seq})
            n += 1
        elif ev.type == "step_passed":
            declared = next((u for u in _declared(ctx, events, sid, ev.attempt) if u["role"] == out.role), None)
            if declared is not None and standing:
                log.append("output_unchanged", actor="worker", step_path=sid,
                           data={"role": out.role, "reason": declared["reason"], "step": sid, "passed_seq": ev.seq})
                n += 1
            elif is_workspace(out):
                n += _record_workspace(ctx, out, sid, ev)
    return n


def _declared(ctx: RunContext, events: list[Any], step_path: str, attempt: int | None) -> list[dict[str, str]]:
    sub = next((e for e in reversed(events) if e.type == "result_submitted" and e.step_path == step_path and e.attempt == attempt), None)
    return list((sub.data.get("unchanged") if sub is not None else None) or [])


def _record_workspace(ctx: RunContext, out: Any, sid: str, ev: Any) -> int:
    target = _workspace_target(ctx, out)
    if target is None:
        return 0
    full = project_root(ctx) / target
    now = file_sha(full)
    if now is None or now in (_baseline_sha(ctx, out, target), _latest_sha(ctx, target)):
        return 0
    sha = ctx.log.cas.put(full.read_bytes())
    commit = _commit_sha(ctx, ev)
    ctx.log.append("artifact_published", step_path=sid, data={
        "artifact": out.role, "role": out.role, "path": target, "sha256": sha, "attempt": ev.attempt, "passed_seq": ev.seq,
        "source": "workspace", **({"commit_sha": commit} if commit else {})})
    return 1


def _commit_sha(ctx: RunContext, ev: Any) -> str | None:
    sha = ev.data.get("output_sha256")
    if not sha:
        return None
    try:
        out = json.loads(ctx.log.cas.read(sha))
    except Exception:  # expected: an unreadable output only loses the optional commit reference
        return None
    c = out.get("commit_sha") if isinstance(out, dict) else None
    return c if isinstance(c, str) and c else None


# ---------------------------------------------------------------------------
# Close (§8.7)
# ---------------------------------------------------------------------------


def missing(ctx: RunContext) -> list[dict[str, Any]]:
    """Each standing role of a continuing run with neither a publication nor an ``output_unchanged`` from this run."""
    recipe = ctx.recipe.recipe
    if recipe.continuity_kind != "continuing":
        return []
    events = ctx.log.events()
    rs = ctx.log.state()
    out = []
    for o in recipe.standing_outputs():
        sid = _step_of(o)
        art = o.role if is_workspace(o) else _artifact_of(o)
        handed = any(
            (e.type == "artifact_published" and e.step_path == sid and e.data.get("artifact") == art)
            or (e.type == "output_unchanged" and e.data.get("role") == o.role)
            for e in events
        )
        if not handed:
            out.append({"role": o.role, "step": sid, "state": rs.step(sid).state})
    return out


def summary(events: list[Any]) -> list[dict[str, Any]]:
    """Each handoff of a run, for its summary: what was published or left unchanged, and why."""
    out = []
    for e in events:
        if e.type == "output_unchanged":
            out.append({"role": e.data.get("role"), "step": e.data.get("step"), "unchanged": True, "reason": e.data.get("reason")})
        elif e.type == "artifact_published" and e.data.get("source") == "workspace":
            out.append({"role": e.data.get("role"), "step": e.step_path, "path": e.data.get("path"), "source": "workspace"})
    return out


def release_by_owner(ctx: RunContext, role: str, note: str, *, recorded_by: str | None = None) -> dict[str, Any]:
    """The owner releases this run's lease on a role (Decision 0196, Q11): ``human_decision {kind: release_lease}`` and
    ``role_lease_released {cause: owner}``. If another run then updates the record, this run merges before it publishes."""
    if not note.strip():
        raise EngineError("lease.no_note", "releasing a lease is the owner's decision; give their words with --note")
    if role not in held_leases(ctx.log.events()):
        raise EngineError("lease.not_held", f"run {ctx.run_id} holds no lease on {role!r}")
    decision_id = f"d{ctx.log.state().last_seq + 1}"
    ctx.log.append("human_decision", actor="human", data={
        "ref": f"lease:{role}", "kind": "release_lease", "decision": "release", "role": role, "note": note, "decision_id": decision_id,
        **({"recorded_by": recorded_by} if recorded_by else {})})
    ctx.log.append("role_lease_released", actor="human", data={"role": role, "cause": "owner", "decision_id": decision_id})
    return {"run_id": ctx.run_id, "role": role, "released": True, "decision_id": decision_id}
