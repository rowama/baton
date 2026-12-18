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


def output_role_for(recipe: Any, step_id: str, artifact: str) -> dict[str, Any] | None:
    """``{role, standing}`` of the ``project_outputs`` role a step's published artifact hands on, recorded with its
    publication so the record says which role a document is (§10.4)."""
    for o in recipe.project_outputs or []:
        if not is_workspace(o) and _step_of(o) == step_id and _artifact_of(o) == artifact:
            return {"role": o.role, "standing": recipe.is_standing(o), **format_of(o)}
    return None


def format_of(out: Any) -> dict[str, Any]:
    """``{format}`` for a record whose recipe declares its format (§5.1; Decision 0213 Q4), recorded with each accepted
    version so a later version of the recipe can tell what it holds; ``{}`` when undeclared (format 1)."""
    return {"format": out.format} if out is not None and out.format is not None else {}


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
    recipe = ctx.recipe.recipe
    deferred = [o for o in recipe.deferred_outputs() if _step_of(o) == step.id and not recipe.is_standing(o)]  # merged too (§10.4)
    for o in produced_by(recipe, step.id) + deferred:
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
                out.append((o, None if o.bundle or not target else (project_root(ctx) / target).read_bytes()))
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


def grant_roles(ctx: RunContext, step_path: str) -> list[str]:
    """The bundles a step's dispatch takes a write grant on (§8.9; Decision 0210, Q3): every bundle the run keeps, at its
    first ``workspace: write`` step, at any depth; one writer per working tree means any write step can change it."""
    from . import groups
    from .models import Step

    bundled = ctx.recipe.recipe.bundle_outputs()
    if not bundled:
        return []
    loc = groups.locate(ctx.recipe, step_path)
    node = loc.node if loc is not None else None
    return [o.role for o in bundled] if isinstance(node, Step) and node.workspace == "write" else []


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
    recipe = ctx.recipe.recipe
    roles = [] if "/" in step_path else lease_roles(recipe, step_path)
    roles += [r for r in grant_roles(ctx, step_path) if r not in roles]
    if not roles:
        return []
    mine = held_leases(ctx.log.events())
    _check_grants(ctx, [r for r in roles if r not in mine])
    blocked = []
    for role in roles:
        if role in mine:
            continue
        o = output_for(recipe, role)
        target = role_target(ctx, o)
        holder = lease_holder(ctx, role, target)
        if holder is None and o is not None and o.bundle and target:  # a bundle's grant, whatever role names it elsewhere
            from . import bundles

            g = bundles.holder(ctx.store, bundles.Bundle("", target, role, "", {}))
            if g is not None and g["run"] != ctx.run_id:
                holder = {"run": g["run"], "step": g["step"], "since": g["since"]}
        if holder is not None:
            blocked.append({"role": role, **holder})
    if blocked:
        events = ctx.log.events()
        for b in blocked:
            last = next((e for e in reversed(events) if e.type in ("waiting_on_lease", "role_lease_acquired") and e.data.get("role") == b["role"]
                         and e.step_path == step_path), None)
            if last is None or last.type != "waiting_on_lease" or last.data.get("holder") != b["run"]:
                ctx.log.append("waiting_on_lease", step_path=step_path, data={"role": b["role"], "holder": b["run"], "holder_step": b["step"],
                                                                              "path": role_target(ctx, output_for(recipe, b["role"]))})
        return blocked
    for role in roles:
        if role in mine:
            continue
        o = output_for(recipe, role)
        target = role_target(ctx, o)
        m = moved_on(ctx, o)
        data: dict[str, Any] = {"role": role, "path": target}
        if o.bundle:  # a write grant on a bundle (Decision 0210, Q3), on the version it starts from
            from . import bundles

            b = bundles.by_path(bundles.register(ctx.store), target) if target else None
            data.update(grant=True, **({"bundle": b.id, "version": len(b.versions)} if b is not None else {}))
            if b is not None and (succ := bundles.successor_of(ctx.store, b)) is not None:  # the first grant after a revoke
                data["successor_of"] = succ
            if b is not None and (rp := bundles.restore_pending(ctx.store, b)) is not None:  # starts from recovered edits
                data["restored_from"] = rp["ref"]
        if m is not None:  # the record moved on since this run bound it: this run starts from the newer version
            data.update(current_version=m["current_version"], current_sha256=m["current_sha256"])
        ctx.log.append("role_lease_acquired", step_path=step_path, data=data)
    return []


def run_workstream(ctx: RunContext) -> str:
    """The workstream a run belongs to (its pinned id; an implicit one starts with ``~``)."""
    return (ctx.record().started.get("workstream") or {}).get("id") or ""


def _check_grants(ctx: RunContext, roles: list[str]) -> None:
    """Before a run takes write grants: its workstream is each bundle's steward (criterion 4), and nothing in the bundle
    has changed since it was accepted with no grant covering it (B4). ``EngineError`` otherwise; nothing is recorded."""
    from . import bundles

    recipe = ctx.recipe.recipe
    reg = None
    for role in roles:
        o = output_for(recipe, role)
        if o is None or not o.bundle:
            continue
        target = role_target(ctx, o)
        reg = bundles.register(ctx.store) if reg is None else reg
        b = bundles.by_path(reg, target) if target else None
        if b is None:
            continue
        steward = bundles.steward(ctx.store, b)
        if steward != run_workstream(ctx):
            raise EngineError("bundle.not_steward", f"bundle {b.id} ({b.path}/) is kept by {steward}, not this run's body of work; only "
                                                    "its steward's runs write it. The owner may hand it over (`handover`), or this work "
                                                    "can read it instead")
        edited = bundles.drift(project_root(ctx), b)
        if edited and bundles.restore_pending(ctx.store, b) is None:  # put back by the owner for this grant to start from
            raise EngineError("dispatch.bundle_edited", bundles.edited_message(b, edited))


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
            if o.bundle and (target := _workspace_target(ctx, o)) is not None:
                from . import bundles

                grant = held_leases(ctx.log.events()).get(o.role)
                if grant is None or not grant.data.get("grant"):  # publication verifies the current grant (criterion 9)
                    problems.append(f"bundle.no_grant: this run holds no write grant on bundle {o.role!r} ({target}/), so it cannot "
                                    "accept a version of it")
                    continue
                b = bundles.by_path(bundles.register(ctx.store), target)
                if b is not None and bundles.steward(ctx.store, b) != run_workstream(ctx):  # established or handed over meanwhile
                    problems.append(f"bundle.not_steward: bundle {b.id} is kept by {bundles.steward(ctx.store, b)}, not this run's body of "
                                    "work, so this run cannot accept a version of it")
                    continue
                if b is not None and grant.data.get("version") is not None and len(b.versions) != grant.data["version"]:
                    problems.append(f"bundle.base_moved: bundle {b.id} was at version {grant.data['version']} when this run's grant "
                                    f"began and is at version {len(b.versions)} now; this run's work is not built on it")
                    continue
                dirty = bundles.uncommitted(project_root(ctx), target)
                if dirty:  # a snapshot is a commit's tree, so everything in the bundle is committed first (§10.4)
                    shown = ", ".join(dirty[:10]) + (f" and {len(dirty) - 10} more" if len(dirty) > 10 else "")
                    problems.append(f"bundle.uncommitted: bundle {o.role!r} has changes under {target}/ that are not committed "
                                    f"({shown}); commit them, or put them back, so the bundle can be accepted as one version")
                    continue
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
        if getattr(o, "bundle", False):
            what = f"change the files under `{_workspace_target(ctx, o)}/` and commit them"
        elif is_workspace(o):
            what = f"update `{_workspace_target(ctx, o)}` in the workspace"
        else:
            what = f"return artifact `{_artifact_of(o)}`"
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
    if getattr(out, "bundle", False):
        return _bundle_tree(ctx, target) is not None
    now = file_sha(project_root(ctx) / target)
    if now is None:
        return False
    return now not in (_baseline_sha(ctx, out, target), _latest_sha(ctx, target))


def _bundle_tree(ctx: RunContext, target: str) -> str | None:
    """A bundle's committed tree when it differs from its latest accepted one (a new version), else None (§10.4)."""
    from . import bundles

    root = project_root(ctx)
    tree = bundles.tree_at(root, bundles.head(root), target)
    if tree is None:
        return None
    b = bundles.by_path(bundles.register(ctx.store), target)
    return None if b is not None and b.accepted is not None and b.accepted["tree"] == tree else tree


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
        if out.accept is not None:  # handed on only once accepted (acceptance.py; Decision 0230)
            continue
        sid = _step_of(out)
        ev = _last_pass(events, sid)
        if ev is None or (out.role, ev.seq) in done:
            continue
        standing = recipe.is_standing(out)
        where = {"path": t} if standing and (t := role_target(ctx, out)) else {}
        if ev.type == "step_skipped" and standing:
            log.append("output_unchanged", step_path=sid, data={"role": out.role, "reason": "skipped", "step": sid, "passed_seq": ev.seq, **where})
            n += 1
        elif ev.type == "step_imported" and standing:
            log.append("output_unchanged", step_path=sid, data={"role": out.role, "reason": "imported", "step": sid, "passed_seq": ev.seq, **where})
            n += 1
        elif ev.type == "step_passed":
            declared = next((u for u in _declared(ctx, events, sid, ev.attempt) if u["role"] == out.role), None)
            if declared is not None and standing:
                log.append("output_unchanged", actor="worker", step_path=sid,
                           data={"role": out.role, "reason": declared["reason"], "step": sid, "passed_seq": ev.seq, **where})
                n += 1
            elif out.bundle:
                n += _record_bundle(ctx, out, sid, ev)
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
        "artifact": out.role, "role": out.role, "standing": ctx.recipe.recipe.is_standing(out), "path": target, "sha256": sha,
        "attempt": ev.attempt, "passed_seq": ev.seq, "source": "workspace", **({"commit_sha": commit} if commit else {}),
        **format_of(out)})
    return 1


def _record_bundle(ctx: RunContext, out: Any, sid: str, ev: Any) -> int:
    """A bundle's step accepted with a new tree: its next version (§10.4; Decision 0210, Q2). The first one establishes
    the bundle (B2, B3), and a ref keeps each version reachable (B7)."""
    from . import bundles

    target = _workspace_target(ctx, out)
    if target is None:
        return 0
    root = project_root(ctx)
    tree = _bundle_tree(ctx, target)
    if tree is None:
        return 0
    reported = _commit_sha(ctx, ev)
    commit = reported if reported and bundles.tree_at(root, reported, target) == tree else bundles.head(root)
    assert commit is not None  # a tree was read at HEAD
    reg = bundles.register(ctx.store)
    b = bundles.by_path(reg, target)
    n = 0
    if b is None:
        ws = (ctx.record().started.get("workstream") or {}).get("id") or ""
        bid = bundles.new_id(reg, out.role, ws.lstrip("~"))
        ctx.log.append("bundle_established", step_path=sid, data={"bundle": bid, "path": target, "role": out.role, "steward": ws})
        n += 1
        version, base = 1, None
    else:
        bid, version = b.id, len(b.versions) + 1
        base = b.accepted["tree"] if b.accepted else None
    bound = ctx.record().binding(out.role)
    seen_tree = ((bound.data.get("bundle") or {}).get("tree") if bound is not None else None) or base
    lease = held_leases(ctx.log.events()).get(out.role)
    ctx.log.append("bundle_accepted", step_path=sid, data={
        "bundle": bid, "role": out.role, "path": target, "version": version, "tree": tree, "commit": commit,
        **({"base_tree": seen_tree} if seen_tree else {}), **({"grant_seq": lease.seq} if lease is not None else {}),
        "attempt": ev.attempt, "passed_seq": ev.seq, **format_of(out)})
    bundles.write_ref(root, bundles.ref_name(bid, version), commit)
    return n + 1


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
    if not recipe.continuing:
        return []
    events = ctx.log.events()
    rs = ctx.log.state()
    out = []
    for o in recipe.standing_outputs():
        sid = _step_of(o)
        art = o.role if is_workspace(o) else _artifact_of(o)
        handed = any(
            (e.type == "artifact_published" and e.step_path == sid and e.data.get("artifact") == art)
            or (e.type == "bundle_accepted" and e.data.get("role") == o.role)
            or (e.type == "output_unchanged" and e.data.get("role") == o.role)
            or (e.type == "records_accepted" and any(m.get("role") == o.role for m in e.data.get("members") or []))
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
        elif e.type == "bundle_accepted":
            out.append({"role": e.data.get("role"), "step": e.step_path, "path": e.data.get("path"), "source": "bundle",
                        "bundle": e.data.get("bundle"), "version": e.data.get("version")})
        elif e.type == "artifact_published" and e.data.get("source") == "workspace":
            out.append({"role": e.data.get("role"), "step": e.step_path, "path": e.data.get("path"), "source": "workspace"})
        elif e.type == "records_accepted":  # a deferred record, handed on once accepted (§10.4)
            for m in e.data.get("members") or []:
                out.append({"role": m.get("role"), "step": e.step_path, "path": m.get("path"), "source": "accepted", "kept": m.get("kept"),
                            "version": m.get("version"), **({"bundle": m["bundle"]} if m.get("bundle") else {})})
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


# ---------------------------------------------------------------------------
# Visibility (§10.4 documents(), §13.1 status, board, check; criterion 10)
# ---------------------------------------------------------------------------


def _open_holds(events: list[Any]) -> list[Any]:
    """``output_held`` events whose step has not passed since: a merge still owed."""
    out = []
    for e in events:
        if e.type == "output_held":
            out.append(e)
        elif e.type == "step_passed":
            out = [h for h in out if h.step_path != e.step_path]
    return out


def open_holds(events: list[Any]) -> list[dict[str, Any]]:
    """A run's held publications still to merge: ``{role, step, path, current_version, current_run?, since}``."""
    return [{"role": h.data.get("role"), "step": h.step_path, "path": h.data.get("path"), "current_version": h.data.get("current_version"),
             **({"current_run": h.data["current_run"]} if h.data.get("current_run") else {}), "since": h.ts} for h in _open_holds(events)]


def records(store: Any) -> dict[str, dict[str, Any]]:
    """Every standing record in the project, by path: ``{role, recipe, last_run, unchanged_since, held [{run, step}],
    lease {run, since, queued [{run, waiting_since}]} | None}``, from the runs' records alone."""
    from .documents import collect

    found: dict[str, dict[str, Any]] = {}
    unchanged: dict[str, list[str]] = {}
    holds: dict[str, list[dict[str, Any]]] = {}
    leases: dict[str, dict[str, Any]] = {}
    queued: dict[tuple[str, str], list[dict[str, Any]]] = {}  # (role, path) -> waiting runs
    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except Exception:  # expected: an unreadable run log is reported by check's integrity pass
            continue
        if not events:
            continue
        recipe = events[0].data.get("recipe") if events[0].type == "run_started" else None
        active = not any(e.type in ("run_completed", "run_abandoned") for e in events)

        def note(path: Any, role: Any) -> None:
            if path and role:
                found.setdefault(path, {"role": role, "recipe": recipe})
                found[path].update(role=role, recipe=recipe)

        for e in events:
            d = e.data
            if e.type == "artifact_published" and d.get("standing") and not d.get("kept"):
                note(d.get("path"), d.get("role"))
            elif e.type == "records_accepted":
                for m in d.get("members") or []:
                    if m.get("standing") and not m.get("tree"):
                        note(m.get("path"), m.get("role"))
            elif e.type == "project_input_bound" and d.get("bound_by") in ("continuity", "baseline"):
                for doc in d.get("documents") or []:
                    note(doc.get("path"), d.get("role"))
            elif e.type == "output_unchanged" and d.get("path"):
                note(d["path"], d.get("role"))
                unchanged.setdefault(d["path"], []).append(e.ts)
            elif e.type == "role_lease_acquired":
                note(d.get("path"), d.get("role"))
        if not active:
            continue
        for h in _open_holds(events):
            holds.setdefault(h.data.get("path"), []).append({"run": rid, "step": h.step_path})
        for role, ev in held_leases(events).items():
            leases[ev.data.get("path")] = {"run": rid, "since": ev.ts}
        last: dict[tuple[str, str], Any] = {}
        first: dict[tuple[str, str], str] = {}
        for e in events:
            if e.type in ("waiting_on_lease", "role_lease_acquired"):
                key = (e.data.get("role"), e.data.get("path"))
                if e.type == "waiting_on_lease" and (key not in last or last[key].type != "waiting_on_lease"):
                    first[key] = e.ts
                last[key] = e
        for key, e in last.items():
            if e.type == "waiting_on_lease":
                queued.setdefault(key, []).append({"run": rid, "waiting_since": first[key]})
    if not found:
        return {}
    docs = collect(store)
    out = {}
    for path, info in sorted(found.items()):
        doc = docs.get(path)
        latest_ts = doc.latest.ts if doc is not None else ""
        lease = leases.get(path)
        if lease is not None:
            lease = {**lease, "queued": sorted(queued.get((info["role"], path), []), key=lambda q: q["waiting_since"])}
        out[path] = {
            "role": info["role"], "recipe": info["recipe"],
            "last_run": doc.latest.source.get("run") if doc is not None else None,
            "unchanged_since": sum(1 for ts in unchanged.get(path, []) if ts > latest_ts),
            "held": holds.get(path, []), "lease": lease,
        }
    return out


def check_warnings(store: Any) -> list[tuple[str, str, str]]:
    """``(code, path, message)`` for `check`: held publications still to merge, and runs waiting on a role lease."""
    out = []
    for path, r in records(store).items():
        for h in r["held"]:
            out.append(("document.handoff_held", path, f"run {h['run']} must merge its update of {r['role']} at {h['step']}: another run "
                                                      "updated the record after it started (dispatch the step again)"))
        lease = r["lease"]
        for q in (lease or {}).get("queued") or []:
            out.append(("document.lease_waiting", path, f"run {q['run']} has waited since {q['waiting_since']} for run {lease['run']}'s lease on "
                                                        f"{r['role']} (held since {lease['since']}; the owner may release it: "
                                                        f"`baton release-lease {lease['run']} {r['role']} --note ...`)"))
    return out


# ---------------------------------------------------------------------------
# Producer hints (§11.6; Decision 0196, Q10): a hint, never a binding
# ---------------------------------------------------------------------------


def published_roles(store: Any) -> dict[tuple[str, str], dict[str, Any]]:
    """``(recipe id, role) -> {path, version, run}``: the latest document each recipe published for each role it hands on."""
    from .documents import collect

    best: dict[tuple[str, str], tuple[Any, str, Any]] = {}
    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except Exception:  # expected: an unreadable run log is reported by check's integrity pass
            continue
        if not events or events[0].type != "run_started":
            continue
        recipe_id = str(events[0].data.get("recipe") or "").split("@")[0]
        for e, role, path in _handed_on(events):
            key = (recipe_id, role)
            if key not in best or (e.ts, rid) >= (best[key][0].ts, best[key][1]):
                best[key] = (e, rid, path)
    docs = collect(store)
    out = {}
    for key, (_e, rid, path) in best.items():
        doc = docs.get(path)
        out[key] = {"path": path, "version": len(doc.versions) if doc is not None else None, "run": rid}
    return out


def published_by_workstream(store: Any) -> dict[tuple[str, str], dict[str, Any]]:
    """``(workstream id, role) -> {path, version, run}``: the latest document each named workstream's runs published for
    each role they hand on (§8.6; Decision 0208). Implicit workstreams are left out: nothing can name them."""
    from .documents import collect
    from .workstreams import named_runs, of_run

    plog = store.project_log()
    names = named_runs([e for e in plog.events() if e.type == "workstream_set"]) if plog.path.is_file() else {}
    best: dict[tuple[str, str], tuple[Any, str, str]] = {}
    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except Exception:  # expected: an unreadable run log is reported by check's integrity pass
            continue
        if not events or events[0].type != "run_started":
            continue
        ws = of_run(events[0].data, rid, names)
        if ws["implicit"]:
            continue
        for e, role, path in _handed_on(events, bundles=True):
            key = (ws["id"], role)
            if key not in best or (e.ts, rid) >= (best[key][0].ts, best[key][1]):
                best[key] = (e, rid, path)
    docs = collect(store)
    out = {}
    for key, (e, rid, path) in best.items():
        if e.type == "bundle_accepted":  # a bundle's version is its own count (§10.4)
            out[key] = {"path": path, "version": e.data.get("version"), "run": rid, "bundle": e.data.get("bundle"), "ts": e.ts}
            continue
        m = next((x for x in e.data.get("members") or [] if x.get("role") == key[1] and x.get("tree")), None) \
            if e.type == "records_accepted" else None
        if m is not None:
            out[key] = {"path": path, "version": m.get("version"), "run": rid, "bundle": m.get("bundle"), "ts": e.ts}
            continue
        doc = docs.get(path)
        out[key] = {"path": path, "version": len(doc.versions) if doc is not None else None, "run": rid, "ts": e.ts}
    return out


def _handed_on(events: list[Any], *, bundles: bool = False) -> list[tuple[Any, str, str]]:
    """``(event, role, path)`` for each version a run handed on: a publication with a role, a deferred record's accepted
    version and, with ``bundles``, a bundle's version."""
    out = []
    for e in events:
        d = e.data
        if e.type == "artifact_published" and d.get("role") and not d.get("kept") and d.get("path"):
            out.append((e, d["role"], d["path"]))
        elif e.type == "bundle_accepted" and bundles:
            out.append((e, d["role"], d["path"]))
        elif e.type == "records_accepted":
            for m in d.get("members") or []:
                if m.get("kept") == "changed" and m.get("path") and (bundles or not m.get("tree")):
                    out.append((e, m["role"], m["path"]))
    return out


def latest_of(latest: dict[tuple[str, str], dict[str, Any]], workstream: str, names: set[str]) -> dict[str, Any] | None:
    """The newest of ``published_by_workstream``'s entries for one workstream's role under any of its ``names`` (the
    role and its earlier names, §5.1; Decision 0213 Q5), without its ``ts``; ``None`` when none."""
    found = [latest[(workstream, n)] for n in names if (workstream, n) in latest]
    if not found:
        return None
    best = max(found, key=lambda x: (x["ts"], x["run"]))
    return {k: v for k, v in best.items() if k != "ts"}


def producer_hints(project: Any, loaded: Any, bound_roles: set[str] | None = None, *, workstream: str | None = None,
                   active: set[str] | None = None) -> list[dict[str, Any]]:
    """For each input role of a proposed recipe that the proposal does not bind (and that is not one of its own standing
    records, among ``active`` when given), who hands on a role of that name, each with its latest document if it has
    one: ``[{role, from [{workstream, name, recipe, latest?} | {recipe, latest?}]}]``. The project's named workstreams
    come first, those on the consumer's own recipe included and only its own ``workstream`` left out (Decision 0208,
    criterion 8); then the other catalog recipes. Material for proposing a binding the owner confirms; nothing is bound."""
    from .frame import recipe_listing
    from .workstreams import active_records

    r = loaded.recipe
    own = {o.role for o in r.with_records(active if active is not None else r.intrinsic_roles()).standing_outputs()}
    wanted = [p.role for p in r.project_inputs or [] if p.role not in (bound_roles or set()) and p.role not in own
              and not (p.optional and active is not None and p.role not in active)]  # an inactive input is never wanted
    if not wanted:
        return []
    listing = recipe_listing(project, with_scope=True, with_outputs=True)
    latest = published_roles(project.store)
    streams = []
    in_force = project.workstream_state().in_force
    for wid, entry in in_force.items():
        if wid == workstream:
            continue
        try:
            wr = project.recipe(entry["recipe"]).recipe
        except EngineError:  # expected: a workstream whose recipe is gone; `workstreams` and `check` report it
            continue
        kept = active_records(wr, entry)
        streams.append((wid, entry, wr, {o.role for o in wr.project_outputs if o.role in kept}))
    by_stream = published_by_workstream(project.store) if streams else {}
    out = []
    for role in wanted:
        sources = []
        for wid, entry, wr, hands_on in streams:
            if role in hands_on:
                lt = latest_of(by_stream, wid, {role})
                sources.append({"workstream": wid, "name": entry["name"], "recipe": wr.ref, **({"latest": lt} if lt else {})})
        named = {x["recipe"].split("@")[0] for x in sources}  # a recipe already offered through a workstream of it
        for s in listing:
            if s["id"] == r.id or s["id"] in named:
                continue
            if any(o["role"] == role for o in s.get("project_outputs") or []):
                lt = latest.get((s["id"], role))
                sources.append({"recipe": f"{s['id']}@{s['version']}", **({"latest": lt} if lt else {})})
        if sources:
            out.append({"role": role, "from": sources})
    return out


def hint_text(hints: list[dict[str, Any]]) -> str:
    parts = []
    for h in hints:
        srcs = ", ".join((s.get("name") or s["recipe"].split("@")[0]) + (f" (latest: {s['latest']['path']})" if s.get("latest") else "")
                         for s in h["from"])
        parts.append(f"{h['role']} could come from {srcs}")
    return "; ".join(parts)
