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
"""

from __future__ import annotations

import json
from typing import Any

from .packet import RunContext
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
    """Whether this run may update the standing record at ``target`` without asking: it bound the record's latest
    version (or established it, the latest version being its own), and the living file still holds that version."""
    from .documents import collect

    doc = collect(ctx.store).get(target)
    if doc is None or now != doc.latest.sha256:
        return False
    record = ctx.record()
    ev = record.binding(role)
    if ev is not None:
        docs = ev.data.get("documents") or []
        return len(docs) == 1 and docs[0].get("path") == target and docs[0].get("version") == len(doc.versions)
    return role in record.roles_to_establish() and doc.latest.source.get("run") == ctx.run_id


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
    return now != _baseline_sha(ctx, out, target)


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
    if now is None or now == _baseline_sha(ctx, out, target):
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
