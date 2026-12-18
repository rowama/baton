"""What a recipe version changes for the records a workstream relies on (§14.4; Decisions 0213, 0214).

An **obligation** is what a workstream's active records promise: each record it keeps (where, in what format, with
which checks), each it hands on (and who reads it), each it reads (and in which format). ``report`` compares the
version a workstream uses (``from``) with one it would adopt (``to``), record by record, and says which changes need
the owner's decision (Q1). It is read-only: adoption is ``vendor``'s and ``workstream set``'s (§14.2).

Records are matched by their current name through the recipe's renames (``renames.py``), so a rename is one record
that changed, never a removal plus an addition. Each entry is ``{role, was?, changes, needs_decision, detail,
consumers?, writers?, review?}``; ``changes`` lists every kind that applies, in the order of ``KINDS``.
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

from .packet import EngineError

#: The kinds of change, in the order they are listed, and whether each needs the owner's decision (Decision 0213 Q1,
#: 0214 U2). ``compatible`` and ``added_optional`` carry forward with no question.
KINDS: dict[str, bool] = {
    "added_intrinsic": True,
    "renamed": True,
    "ambiguous": True,
    "moved": True,
    "bundle_layout": True,
    "format_changed": True,
    "assurance_changed": True,
    "removed": True,
    "reads_unreadable": True,
    "compatible": False,
    "added_optional": False,
}


def _walk(nodes: list[Any]) -> list[Any]:
    out = []
    for n in nodes:
        out.append(n)
        out += _walk(getattr(n, "steps", None) or [])
    return out


def _gate_key(g: Any) -> tuple[str, str, bool]:
    what = getattr(g, "rubric", None) or getattr(g, "prompt", None) or getattr(g, "run", None) or ""
    return (g.type, what, bool(g.advisory))


def _checks(recipe: Any, out: Any) -> set[tuple[str, str, bool]]:
    """A record's truth checks: the gates on its producing step, and every gate ``for`` it (§5.1)."""
    sid = out.from_.removeprefix("steps.").split(".", 1)[0]
    found: set[tuple[str, str, bool]] = set()
    for n in _walk(recipe.steps):
        for g in getattr(n, "gates", None) or []:
            if n.id == sid or out.role in (g.for_ or []):
                found.add(_gate_key(g))
    return found


def _template(recipe: Any, out: Any) -> str | None:
    if out.path is not None:
        return out.path
    sid, _, name = out.from_.removeprefix("steps.").partition(".artifacts.")
    node = next((n for n in recipe.steps if n.id == sid), None)
    art = next((a for a in getattr(node, "artifacts", None) or [] if a.name == name), None)
    return art.publish.to if art is not None and art.publish is not None else None


def _acceptance_change(ra: Any, fo: Any, rb: Any, to_: Any) -> str | None:
    """How a record's acceptance changes between two versions: its point, writers, set, checks or owner approval."""
    from .acceptance import set_of, writers

    xa, xb = fo.accept, to_.accept
    if xa is None and xb is None:
        return None
    if xa is None:
        return f"now handed on only once accepted at {xb.at}"
    if xb is None:
        return f"now handed on as soon as it is written, not once accepted at {xa.at}"
    out = []
    if xa.at != xb.at:
        out.append(f"accepted at {xb.at} instead of {xa.at}")
    if sorted(writers(ra, fo)) != sorted(writers(rb, to_)):
        out.append(f"written by {', '.join(sorted(writers(rb, to_)))} instead of {', '.join(sorted(writers(ra, fo)))}")
    sa = sorted(m.role for m in (set_of(ra, fo.role) or ("", []))[1])
    sb = sorted(m.role for m in (set_of(rb, to_.role) or ("", []))[1])
    if sa != sb:
        out.append(f"handed on together with {', '.join(sb)} instead of {', '.join(sa)}")
    ca = sorted((c.step, str(c.gate)) for c in xa.checks)
    cb = sorted((c.step, str(c.gate)) for c in xb.checks)
    if ca != cb:
        out.append("checks before acceptance: " + (", ".join(f"{s} gate {g}" for s, g in cb) or "none"))
    if (xa.owner_gate is None) != (xb.owner_gate is None) or str(xa.owner_gate) != str(xb.owner_gate):
        out.append("the owner approves it before it is handed on" if xb.owner_gate is not None else "no longer needs the owner's approval")
    return "acceptance: " + "; ".join(out) if out else None


def _media_type(recipe: Any, out: Any) -> str | None:
    if out.media_type:
        return out.media_type
    sid, _, name = out.from_.removeprefix("steps.").partition(".artifacts.")
    node = next((n for n in recipe.steps if n.id == sid), None)
    art = next((a for a in getattr(node, "artifacts", None) or [] if a.name == name), None)
    return art.media_type if art is not None else None


class _Side:
    """One version as one workstream would run it: its active records, by current name."""

    def __init__(self, loaded: Any, active: set[str], aliases: Any, place: Any) -> None:
        self.loaded, self.recipe = loaded, loaded.recipe
        self.active = active
        self.outs = {aliases.resolve(o.role) or o.role: o for o in self.recipe.project_outputs if o.role in active}
        self.ins = {aliases.resolve(p.role) or p.role: p for p in self.recipe.project_inputs if not p.optional or p.role in active}
        self.place = place

    def path(self, out: Any) -> str | None:
        return self.place(self.recipe, out)


def _active_after(frm: Any, to: Any, entry: dict[str, Any] | None, aliases: Any) -> set[str]:
    """The records a workstream keeps on ``to``: its intrinsic ones, the optional ones it selected (by their names in
    ``to``), and any record intrinsic in ``from`` that ``to`` made optional, which adoption keeps active (0208 Q3)."""
    to_name = {aliases.resolve(e.role) or e.role: e.role for e in (*to.project_inputs, *to.project_outputs)}
    keep = set(to.intrinsic_roles())
    was_active = set(frm.intrinsic_roles()) | set((entry or {}).get("records") or [])
    for role in was_active:
        cur = aliases.resolve(role) or role
        if cur in to_name and to_name[cur] in to.optional_roles():
            keep.add(to_name[cur])
    return keep


def compare(project: Any, frm: Any, to: Any, wid: str, entry: dict[str, Any] | None, *, name: str | None = None,
            pinned: bool = False) -> dict[str, Any]:
    """One workstream's report: ``{workstream, name?, from, to, pinned, reverting, records, unchanged,
    needs_decision}``. ``frm`` and ``to`` are loaded recipes of one recipe id."""
    from . import documents, workstreams
    from .renames import aliases as make_aliases

    vendored = []
    for ref in project.vendored():
        if ref.split("@", 1)[0] == to.recipe.id:
            try:
                vendored.append(project.recipe(ref).recipe)
            except EngineError:  # expected: an edited vendored copy; check reports it
                continue
    aliases = make_aliases([*vendored, frm.recipe, to.recipe])
    variables = {"paths": workstreams.paths_for(project.config.paths, entry), "project": project.config.project}
    root = Path(project.root)

    def place(recipe: Any, out: Any) -> str | None:
        return documents.standing_path(recipe, out, variables, root) or _template(recipe, out)

    a = _Side(frm, workstreams.active_records(frm.recipe, entry), aliases, place)
    b = _Side(to, _active_after(frm.recipe, to.recipe, entry, aliases), aliases, place)
    ctx = _Context(project, wid, to.recipe.ref, aliases)
    records: list[dict[str, Any]] = []
    unchanged = 0
    for cur in sorted(set(a.outs) | set(b.outs) | set(a.ins) | set(b.ins)):
        entry_out = _record(ctx, a, b, cur, frm.recipe.version > to.recipe.version)
        if entry_out is None:
            unchanged += 1
        else:
            records.append(entry_out)
    known = {aliases.resolve(e.role) or e.role for e in (*frm.recipe.project_inputs, *frm.recipe.project_outputs)}
    for o in to.recipe.project_outputs:  # a new optional record, off until chosen: carried forward with no question
        cur = aliases.resolve(o.role) or o.role
        if o.role not in b.active and cur not in known:
            records.append({"role": o.role, "changes": ["added_optional"], "needs_decision": False,
                            "detail": ["a new optional record, off until chosen"]})
    records.sort(key=lambda r: r["role"])
    out: dict[str, Any] = {"workstream": wid, **({"name": name} if name else {}), "from": frm.recipe.ref, "to": to.recipe.ref,
                           "pinned": pinned, "reverting": frm.recipe.version > to.recipe.version, "records": records,
                           "unchanged": unchanged, "needs_decision": any(r["needs_decision"] for r in records)}
    return out


class _Context:
    """What the comparison reads from the project: documents, who binds what, and which runs still write."""

    def __init__(self, project: Any, wid: str, to_ref: str, aliases: Any) -> None:
        from . import documents
        from .handoff import published_by_workstream

        self.project, self.wid, self.to_ref, self.aliases = project, wid, to_ref, aliases
        self.store = project.store
        self.docs = documents.collect(self.store)
        self.latest = published_by_workstream(self.store)
        self._runs: list[tuple[str, list[Any], dict[str, Any]]] | None = None

    def runs(self) -> list[tuple[str, list[Any], dict[str, Any]]]:
        """Active runs: ``(run id, events, workstream {id, implicit, name?})``."""
        if self._runs is None:
            from .workstreams import named_runs, of_run

            plog = self.store.project_log()
            names = named_runs([e for e in plog.events() if e.type == "workstream_set"]) if plog.path.is_file() else {}
            self._runs = []
            for rid in self.store.run_ids():
                try:
                    events = self.store.run(rid).events()
                except Exception:  # expected: an unreadable run log is reported by check's integrity pass
                    continue
                if not events or events[0].type != "run_started":
                    continue
                if any(e.type in ("run_completed", "run_abandoned") for e in events):
                    continue
                self._runs.append((rid, events, of_run(events[0].data, rid, names)))
        return self._runs

    def doc_at(self, path: str | None) -> Any:
        return self.docs.get(path) if path else None


def _record(ctx: _Context, a: _Side, b: _Side, cur: str, reverting: bool) -> dict[str, Any] | None:
    """The entry for one record (by current name), or ``None`` when nothing about it changes."""
    fo, to_ = a.outs.get(cur), b.outs.get(cur)
    fi, ti = a.ins.get(cur), b.ins.get(cur)
    changes: list[str] = []
    detail: list[str] = []
    review = False
    old_names = {e.role for e in (fo, fi) if e is not None}
    new_names = {e.role for e in (to_, ti) if e is not None}
    out: dict[str, Any] = {"role": next(iter(new_names or old_names))}
    if old_names and new_names and old_names != new_names:
        out["was"] = next(iter(old_names))
        changes.append("renamed")
        detail.append(f"renamed from {out['was']!r} to {out['role']!r}")
    if ctx.aliases.resolve(cur) is None:
        changes.append("ambiguous")
        detail.append(f"{cur!r} was renamed to more than one record ({', '.join(ctx.aliases.candidates(cur))})")

    # What the workstream keeps or hands on.
    if fo is not None and to_ is None:
        changes.append("removed")
        last = _last_version(ctx, a, fo)
        detail.append(f"no longer kept or handed on; {last} stays available, and whoever reads it keeps that version "
                      "until the owner switches them" if last else "no longer kept or handed on")
        cands = [o.role for c, o in b.outs.items() if c not in a.outs and (b.path(o) == a.path(fo) or o.description == fo.description)]
        if cands:
            changes.append("ambiguous")
            detail.append(f"perhaps {', '.join(sorted(cands))}, which no renamed_from says; it is treated as removed")
    elif fo is None and to_ is not None:
        intrinsic = to_.role in b.recipe.intrinsic_roles()
        changes.append("added_intrinsic" if intrinsic else "added_optional")
        detail.append("a new record every run must keep or hand on" if intrinsic else "a new optional record, off until chosen")
    elif fo is not None and to_ is not None:
        before = len(changes)
        pa, pb = a.path(fo), b.path(to_)
        if pa != pb:
            changes.append("moved")
            detail.append(f"kept at {pb} instead of {pa}")
        if fo.bundle != to_.bundle:
            changes.append("bundle_layout")
            detail.append("now a set of files kept together" if to_.bundle else "no longer a set of files kept together")
        if fo.format_version != to_.format_version:
            changes.append("format_changed")
            detail.append(f"format {fo.format_version} becomes {to_.format_version}: what it holds may mean something different")
            review = True
        mta, mtb = _media_type(a.recipe, fo), _media_type(b.recipe, to_)
        if mta != mtb:
            changes.append("format_changed")
            detail.append(f"its type changes from {mta or 'unstated'} to {mtb or 'unstated'}")
        weaker = sorted(_checks(a.recipe, fo) - _checks(b.recipe, to_))
        if weaker:
            changes.append("assurance_changed")
            detail.append("checks removed or relaxed: " + ", ".join(f"{t} ({w})" if w else t for t, w, _ in weaker))
        if a.recipe.is_standing(fo) != b.recipe.is_standing(to_):
            changes.append("assurance_changed")
            detail.append("now kept from run to run" if b.recipe.is_standing(to_) else "no longer kept from run to run")
        if (fo.concurrency or "reconcile") != (to_.concurrency or "reconcile") and not fo.bundle:
            changes.append("assurance_changed")
            detail.append(f"concurrent updates: {fo.concurrency or 'reconcile'} becomes {to_.concurrency or 'reconcile'}")
        acc = _acceptance_change(a.recipe, fo, b.recipe, to_)
        if acc:  # where and how the record is accepted before it is handed on (§10.4; Decision 0238)
            changes.append("assurance_changed")
            detail.append(acc)
        if fo.role in a.recipe.intrinsic_roles() and to_.role in b.recipe.optional_roles():
            changes.append("assurance_changed")
            detail.append("becomes optional; it stays chosen for this body of work")
        if fo.description != to_.description and len(changes) == before:
            changes.append("compatible")
            detail.append("its description changes; the author says it is compatible")

    # What it reads.
    if fi is not None and ti is None and fo is None:
        bound = _binds(ctx, fi.role)
        changes.append("removed" if bound else "compatible")
        detail.append(f"no longer read{' (this body of work binds it)' if bound else ''}")
    elif fi is None and ti is not None and to_ is None:
        need = ti.required and not ti.optional
        changes.append("added_intrinsic" if need else "added_optional")
        detail.append("a new document every run must be given" if need else "a new document it can read")
    if ti is not None and (fi is not None or to_ is not None):
        own = to_.format_version if to_ is not None else None
        held = _held_format(ctx, a, b, fo, fi, cur)
        if held is not None and held["format"] not in ti.reads(own):
            changes.append("reads_unreadable")
            msg = f"the record it reads is format {held['format']}, which this version doesn't read ({ti.reads(own)})"
            if reverting and held.get("recover"):
                msg += f"; version {held['recover']} is in a format it reads and could be recovered"
            elif reverting:
                msg += "; no earlier version is in a format it reads"
            detail.append(msg)
        if fi is not None and (fi.file != ti.file) and (fi.bundle or ti.bundle):
            changes.append("bundle_layout")
            detail.append(f"reads {ti.file or 'the whole set of files'} instead of {fi.file or 'the whole set of files'}")

    if not changes:
        return None
    changes = sorted(dict.fromkeys(changes), key=list(KINDS).index)
    out.update(changes=changes, needs_decision=any(KINDS[c] for c in changes), detail=detail)
    if review:
        out["review"] = True
    if fo is not None:
        consumers = _consumers(ctx, a, fo, cur, to_)
        if consumers:
            out["consumers"] = consumers
        writers = _writers(ctx, fo)
        if writers:
            out["writers"] = writers
    return out


def _binds(ctx: _Context, role: str) -> bool:
    """Whether the workstream's own configuration binds ``role`` (a removed read then changes it)."""
    entry = ctx.project.workstream_state().in_force.get(ctx.wid) or {}
    return role in (entry.get("bind") or {})


def _last_version(ctx: _Context, a: _Side, fo: Any) -> str | None:
    from .handoff import latest_of

    if a.recipe.is_standing(fo):
        doc = ctx.doc_at(a.path(fo))
        if doc is not None:
            return f"version {len(doc.versions)} at {doc.path}"
    lt = latest_of(ctx.latest, ctx.wid, ctx.aliases.names_of(ctx.aliases.resolve(fo.role) or fo.role))
    return f"version {lt['version']} at {lt['path']}" if lt and lt.get("version") else None


def _held_format(ctx: _Context, a: _Side, b: _Side, fo: Any, fi: Any, cur: str) -> dict[str, Any] | None:
    """The format of the record a role reads now: its own standing record's latest accepted version, or the latest
    version a standing binding ``from`` another workstream would bind. ``recover``: the newest earlier version in a
    format the new side reads (Q2)."""
    from .handoff import latest_of

    if fo is not None and a.recipe.is_standing(fo) and not fo.bundle:
        doc = ctx.doc_at(a.path(fo))
        if doc is None:
            return None
        ti = b.ins.get(cur)
        to_ = b.outs.get(cur)
        reads = ti.reads(to_.format_version if to_ is not None else None) if ti is not None else []
        fmt = doc.latest.format or 1
        recover = next((i + 1 for i, v in reversed(list(enumerate(doc.versions))) if (v.format or 1) in reads), None)
        return {"format": fmt, "recover": recover}
    if fi is not None:
        entry = ctx.project.workstream_state().in_force.get(ctx.wid) or {}
        src = ((entry.get("bind") or {}).get(fi.role) or {}).get("from")
        if not src:
            return None
        pw, _, prole = src.partition(".")
        lt = latest_of(ctx.latest, pw, {prole} | _producer_names(ctx, pw, prole))
        doc = ctx.doc_at(lt["path"]) if lt else None
        return {"format": (doc.latest.format or 1)} if doc is not None else None
    return None


def _producer_names(ctx: _Context, wid: str, role: str) -> set[str]:
    entry = ctx.project.workstream_state().in_force.get(wid)
    if entry is None:
        return set()
    al = ctx.project.role_aliases(entry["recipe"].split("@", 1)[0])
    cur = al.resolve(role)
    return al.names_of(cur) if cur else set()


def _consumers(ctx: _Context, a: _Side, fo: Any, cur: str, to_: Any) -> list[dict[str, Any]]:
    """Who reads a record this workstream hands on: workstreams with a standing binding from it, each with the formats
    its role reads, and active runs that bound one of its versions."""
    out: list[dict[str, Any]] = []
    names = ctx.aliases.names_of(cur) | {fo.role}
    st = ctx.project.workstream_state()
    for wid, entry in sorted(st.in_force.items()):
        if wid == ctx.wid:
            continue
        for role, b in sorted((entry.get("bind") or {}).items()):
            src = b.get("from") or ""
            pw, _, prole = src.partition(".")
            if pw != ctx.wid or prole not in names:
                continue
            item: dict[str, Any] = {"workstream": wid, "name": entry["name"], "role": role}
            try:
                inp = ctx.project.recipe(entry["recipe"]).recipe.role(role)
            except EngineError:  # expected: a consumer whose recipe is gone; `workstreams` reports it
                inp = None
            if inp is not None:
                item["reads"] = inp.reads()
                if to_ is not None and to_.format_version not in item["reads"]:
                    item["misreads"] = True
            out.append(item)
    path = a.path(fo)
    for rid, events, ws in ctx.runs():
        if ws["id"] == ctx.wid:
            continue
        for e in events:
            if e.type != "project_input_bound":
                continue
            paths = {d.get("path") for d in e.data.get("documents") or []}
            if path in paths or (e.data.get("bundle") or {}).get("path") == path:
                out.append({"run": rid, "role": e.data["role"], **({"workstream": ws["name"]} if ws.get("name") else {})})
                break
    return out


def _writers(ctx: _Context, fo: Any) -> list[dict[str, Any]]:
    """Active runs of this workstream on another version that keep the record (Q6), with whether they hold its lease
    or write grant now."""
    from .handoff import held_leases

    out = []
    for rid, events, ws in ctx.runs():
        if ws["id"] != ctx.wid:
            continue
        started = events[0].data
        ref = str(started.get("recipe") or "")
        if ref == ctx.to_ref:
            continue
        try:
            r = ctx.project.recipe(ref).recipe
        except EngineError:  # expected: a run whose recipe is gone; status reports it
            continue
        active = set(started.get("records_active") or r.intrinsic_roles())
        names = ctx.aliases.names_of(ctx.aliases.resolve(fo.role) or fo.role)
        kept = [o for o in r.project_outputs if o.role in names and (o.role in active or not o.optional) and r.is_standing(o)]
        if not kept:
            continue
        holds = any(role in names for role in held_leases(events))
        out.append({"run": rid, "recipe": ref, "holds": holds, **({"title": started["title"]} if started.get("title") else {})})
    return out


# -- which workstreams a version reaches ---------------------------------------


def _newest_below(project: Any, recipe_id: str, version: int) -> Any | None:
    refs = [r for r in project.vendored() if r.split("@", 1)[0] == recipe_id and int(r.split("@", 1)[1]) < version]
    return project.recipe(refs[-1]) if refs else None


def _newest(project: Any, recipe_id: str) -> int:
    vs = [int(r.split("@", 1)[1]) for r in project.vendored() if r.split("@", 1)[0] == recipe_id]
    return max(vs) if vs else 0


def reached(project: Any, to: Any) -> list[tuple[str, dict[str, Any] | None, Any, str | None]]:
    """The workstreams that would take ``to`` by themselves (Q3, U3): ``(id, entry, from, name)`` for each unpinned
    named workstream of the recipe, and the recipe's shared implicit workstream when it has an active run or a
    standing record it published. None when ``to`` is not newer than every other vendored version."""
    rid, v = to.recipe.id, to.recipe.version
    if any(int(r.split("@", 1)[1]) > v for r in project.vendored() if r.split("@", 1)[0] == rid):
        return []
    frm = _newest_below(project, rid, v)
    if frm is None:
        return []
    out: list[tuple[str, dict[str, Any] | None, Any, str | None]] = []
    for wid, entry in sorted(project.workstream_state().in_force.items()):
        if entry["recipe"] == rid:
            out.append((wid, entry, frm, entry["name"]))
    shared = f"~{rid}"
    if _implicit_owes(project, shared):
        out.append((shared, None, frm, None))
    return out


def _implicit_owes(project: Any, wid: str) -> bool:
    from .workstreams import named_runs, of_run

    store = project.store
    plog = store.project_log()
    names = named_runs([e for e in plog.events() if e.type == "workstream_set"]) if plog.path.is_file() else {}
    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except Exception:  # expected: an unreadable run log is reported by check's integrity pass
            continue
        if not events or events[0].type != "run_started" or of_run(events[0].data, rid, names)["id"] != wid:
            continue
        if not any(e.type in ("run_completed", "run_abandoned") for e in events):
            return True
        if any(e.type == "artifact_published" and e.data.get("standing") for e in events):
            return True
    return False


def report(project: Any, to: Any, workstream: str | None = None) -> dict[str, Any]:
    """``obligations``: for ``workstream`` (it would use ``to`` next) or else for every workstream ``to`` reaches by
    itself, what changes for its records. ``{recipe, to, workstreams [...], needs_decision}``."""
    rid = to.recipe.id
    items = []
    if workstream is not None:
        entry = project.workstream_state().in_force.get(workstream)
        if entry is None:
            raise EngineError("workstream.unknown", f"there is no body of work {workstream!r}")
        if entry["recipe"].split("@", 1)[0] != rid:
            raise EngineError("obligations.other_recipe", f"{entry['name']} ({workstream}) follows {entry['recipe']}, not {rid}")
        pinned = "@" in entry["recipe"]
        if pinned:
            frm = project.recipe(entry["recipe"])
        else:
            n = _newest(project, rid)
            frm = project.recipe(f"{rid}@{n}") if n and n != to.recipe.version else _newest_below(project, rid, to.recipe.version)
        if frm is not None and frm.recipe.ref != to.recipe.ref:
            items.append(compare(project, frm, to, workstream, entry, name=entry["name"], pinned=pinned))
    else:
        for wid, entry, frm, name in reached(project, to):
            items.append(compare(project, frm, to, wid, entry, name=name))
    return {"recipe": rid, "to": to.recipe.ref, "workstreams": items, "needs_decision": any(w["needs_decision"] for w in items)}


def text(out: dict[str, Any]) -> str:
    """The report in plain words, one line per change; unchanged records counted, not listed."""
    lines = [f"{out['to']}:"]
    if not out["workstreams"]:
        return f"{out['to']}: no body of work takes this version by itself; nothing to compare"
    for w in out["workstreams"]:
        who = w.get("name") or ("unnamed work" if w["workstream"].startswith("~") else w["workstream"])
        head = f"  {who}: {w['from']} -> {w['to']}" + (" (going back)" if w["reverting"] else "")
        lines.append(head + ("" if w["records"] else ": nothing it keeps, hands on or reads changes"))
        for r in w["records"]:
            mark = "needs your decision" if r["needs_decision"] else "carries forward"
            lines.append(f"    {r['role']}: {'; '.join(r['detail'])} [{mark}]")
            for c in r.get("consumers", []):
                lines.append(f"      read by {c.get('name') or c.get('workstream') or 'run ' + c['run']}"
                             + (" (it doesn't read the new format)" if c.get("misreads") else ""))
            for wr in r.get("writers", []):
                lines.append(f"      still written by run {wr['run']} on {wr['recipe']}" + (" (writing now)" if wr["holds"] else ""))
        if w["unchanged"]:
            lines.append(f"    {w['unchanged']} other record{'s' if w['unchanged'] != 1 else ''} unchanged")
    lines.append("Needs your decision." if out["needs_decision"] else "Nothing needs a decision.")
    return "\n".join(lines)


# -- adoption (§14.2, §13.1) ----------------------------------------------------


def adopted_entry(entry: dict[str, Any], frm: Any, to: Any, aliases: Any) -> dict[str, Any]:
    """A workstream's entry as it is once it adopts ``to`` (Q5, 0208 Q3): its chosen records and its own bindings by
    their names in ``to``, and a record ``from`` kept as intrinsic that ``to`` made optional chosen, so it stays
    active. A chosen record ``to`` no longer offers is dropped (the report named it removed)."""
    to_name = {aliases.resolve(e.role) or e.role: e.role for e in (*to.project_inputs, *to.project_outputs)}
    optional = to.optional_roles()
    records = set()
    for r in (*entry.get("records", []), *frm.intrinsic_roles()):
        n = to_name.get(aliases.resolve(r) or r)
        if n is not None and n in optional and (r in entry.get("records", []) or r in frm.intrinsic_roles()):
            records.add(n)
    bind = {to_name.get(aliases.resolve(k) or k, k): dict(v) for k, v in (entry.get("bind") or {}).items()}
    return {**entry, "records": sorted(records), "bind": dict(sorted(bind.items()))}


def bundle_moves(project: Any, item: dict[str, Any]) -> list[str]:
    """The established bundles a workstream's adoption would move to another folder: refused, since a bundle's history
    is its folder's (§10.4); moving one is change 2026-12-bundle-breakout's."""
    from . import bundles

    reg = bundles.register(project.store)
    out = []
    for r in item["records"]:
        if "moved" in r["changes"] and any(b.role in {r["role"], r.get("was")} and b.steward == item["workstream"]
                                           for b in reg.values()):
            out.append(r["role"])
    return out


def changes_summary(item: dict[str, Any]) -> list[dict[str, Any]]:
    """What ``recipe_adopted`` keeps of a report: each changed record and its kinds."""
    return [{"role": r["role"], **({"was": r["was"]} if r.get("was") else {}), "changes": r["changes"]} for r in item["records"]]
