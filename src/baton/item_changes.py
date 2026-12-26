"""An item of a list changed after work began on it (§8.9, §10.4; Decision 0252, item 4).

The owner may change an item at any time. This module derives, from the lists' accepted versions and the runs' logs,
which active runs a change concerns, so nothing is recorded to raise it and nothing is raised twice:

* ``taken``: the run took the item on (``backlog_items``) from its own body of work's list.
* ``words``: the run was started from a framing part that covers the item, whose words went into its inputs.
* ``built_on``: an earlier job finished the item, and the run is bound to something that job handed on.

Each is a pending decision ``item:<id>`` of that run, ``use`` or ``keep``. Until it is answered, only the steps not yet
started that read what the item reached the run through, and the steps after them, wait. The answer is
``human_decision {kind: backlog_item}`` with the item before and after; it is what the next comparison starts from.
A job's own update of a list is no such change.
"""

from __future__ import annotations

import functools
import json
from collections.abc import Callable
from typing import Any

from . import refs
from .backlog import PROJECT, ROLE, Table, accepted_table, output_of, parse, path_of
from .packet import EngineError

FIELDS = ("item", "kind", "status")
DECISIONS = ("use", "keep")
State = dict[str, str]


@functools.lru_cache(maxsize=256)
def _states(data: bytes) -> dict[str, State]:
    t = parse(data)
    return {i: {c: t.get(r, c) for c in (*FIELDS, "closed_by", "placed_in")} for i, r in t.by_id().items()}


def _version_states(store: Any, version: Any) -> dict[str, State]:
    from .documents import accepted_bytes

    data = accepted_bytes(store, version)
    return _states(data) if data is not None else {}


def _shown(s: State) -> State:
    return {c: s.get(c, "") for c in FIELDS}


def _by_job(s: State) -> bool:
    return s.get("closed_by", "") not in ("", "owner")


def _differs(before: State, now: State) -> bool:
    """Whether the owner changed the item: its words, its mark, or its status (one a job set is not theirs)."""
    return (before["item"], before["kind"]) != (now["item"], now["kind"]) or (before["status"] != now["status"] and not _by_job(now))


def _active(events: list[Any]) -> bool:
    return bool(events) and not any(e.type in ("run_completed", "run_abandoned") for e in events)


def _inputs(ctx: Any) -> dict[str, Any]:
    got = json.loads(ctx.log.cas.read(ctx.record().started["inputs_sha256"]))
    return got if isinstance(got, dict) else {}


def _workstream(project: Any, run_id: str, started: dict[str, Any]) -> str:
    from . import workstreams

    return str(workstreams.of_run(started, run_id, workstreams.named_runs(project.workstream_state().changes))["id"])


def taken(project: Any, list_id: str) -> dict[str, dict[str, Any]]:
    """The items of a body of work's list its active jobs took on, by id: ``{run, title}`` (Decision 0250, item 1)."""
    out: dict[str, dict[str, Any]] = {}
    if list_id == PROJECT:
        return out
    for rid in sorted(project.store.run_ids()):
        log = project.store.run(rid)
        events = log.events()
        if not _active(events) or _workstream(project, rid, events[0].data) != list_id:
            continue
        inputs = json.loads(log.cas.read(events[0].data["inputs_sha256"]))
        for i in (inputs.get("backlog_items") or []) if isinstance(inputs, dict) else []:
            out.setdefault(str(i).upper(), {"run": rid, "title": events[0].data.get("title")})
    return out


# ---------------------------------------------------------------------------
# What changed for a run
# ---------------------------------------------------------------------------


def _answers(events: list[Any], list_id: str) -> dict[str, tuple[int, State]]:
    """The item as it was when the owner last answered about it, by id, with the answer's seq."""
    return {e.data["id"]: (e.seq, e.data["after"]) for e in events
            if e.type == "human_decision" and e.data.get("kind") == "backlog_item" and e.data.get("list") == list_id}


def _change(list_id: str, item_id: str, how: str, before: State, now: State, uses: dict[str, list[str]], own: bool,
            **more: Any) -> dict[str, Any]:
    return {"ref": f"item:{item_id}" if own else f"item:{list_id}/{item_id}", "list": list_id, "id": item_id, "how": how,
            "before": _shown(before), "after": _shown(now), "uses": uses, **more}


def _taken_changes(project: Any, ctx: Any, events: list[Any], list_id: str, items: list[str]) -> list[dict[str, Any]]:
    from .documents import collect

    base: dict[str, State] = {}
    path = None
    for e in events:
        if e.type == "project_input_bound" and e.data.get("role") == ROLE and e.data.get("documents"):
            doc = e.data["documents"][0]
            path = doc["path"]
            if e.data.get("bound_by") != "backlog_item":  # one made by an answer here says nothing about the other items
                base.update(_states(ctx.log.cas.read(doc["sha256"])))
        elif e.type == "human_decision" and e.data.get("kind") == "backlog_item" and e.data.get("list") == list_id:
            base[e.data["id"]] = e.data["after"]
    doc = collect(project.store).get(path) if path else None
    now = _version_states(project.store, doc.latest) if doc is not None else {}
    uses = {"roles": [ROLE], "inputs": ["backlog_items"]}
    return [_change(list_id, i, "taken", base[i], now[i], uses, True) for i in items if i in base and i in now and _differs(base[i], now[i])]


def _word_changes(project: Any, ctx: Any, events: list[Any], started: dict[str, Any]) -> list[dict[str, Any]]:
    """Project items whose words went into this run's inputs through the framing part it was started from."""
    from .frame import FRAME_STEP, frame_output, proposer

    f = started.get("framing") or {}
    if not f.get("run"):
        return []
    try:
        fctx = project.context(f["run"])
        out = frame_output(fctx, fctx.log.state().step(proposer(fctx) or FRAME_STEP).attempt)
        given = {i["id"]: i for i in _inputs(fctx).get("ideas") or []}
    except EngineError:  # expected: the framing run's recipe no longer loads; `check` reports it
        return []
    part = next((p for p in out.get("parts") or [] if p.get("id") == f.get("part")), {})
    covered = [i for i in part.get("ideas") or [] if i in given]
    if not covered:
        return []
    table = accepted_table(project.store, path_of(project))
    now = _placed(project, table) if table is not None else {}
    sel = next((e for e in fctx.log.events() if e.type == "framing_selected"), None)
    confirmed = set((sel.data.get("requirements") if sel is not None else None) or [])
    marked = {i for e in project.store.project_log().events() if e.type == "human_decision" and e.data.get("kind") == "backlog"
              and e.data.get("framing") == f["run"] for i in e.data.get("ids") or []}
    answered = _answers(events, PROJECT)
    inputs = _inputs(ctx)
    changes = []
    for i in covered:
        if i not in now:
            continue
        said = "requirement" if i in confirmed else ""
        was: State = {"item": given[i]["item"], "kind": given[i].get("kind") or "", "status": "open"}
        if i in marked or now[i]["kind"] == said:  # the selection's own mark, made then or by hand since, is not a change
            was["kind"] = said
        if i in answered:
            was = answered[i][1]
        if _differs(was, now[i]):
            words = " ".join(given[i]["item"].split()).lower()
            hit = [k for k, v in inputs.items() if words in " ".join(json.dumps(v, ensure_ascii=False).split()).lower()]
            changes.append(_change(PROJECT, i, "words", was, now[i], {"roles": [], "inputs": hit or [k for k in inputs if k != "title"]}, True))
    return changes


def _placed(project: Any, table: Table) -> dict[str, State]:
    """The project's items as they are now: one that moved is what it is on the list it moved to."""
    out = {i: {c: table.get(r, c) for c in (*FIELDS, "closed_by", "placed_in")} for i, r in table.by_id().items()}
    for i, s in out.items():
        if s["status"] != "placed":
            continue
        wid, _, there = s["placed_in"].split(";")[0].strip().rpartition(" ")
        s["status"] = "open"
        try:
            other = accepted_table(project.store, path_of(project, wid))
        except EngineError:  # expected: that body of work is gone or keeps no list now; the item is as it was when it moved
            continue
        row = other.by_id().get(there) if other is not None else None
        if other is not None and row is not None:
            s.update({c: other.get(row, c) for c in (*FIELDS, "closed_by")})
    return out


def _list_path(events: list[Any]) -> str | None:
    """The path of the list a run's body of work kept, from the run's own record."""
    for e in reversed(events):
        if e.type == "record_candidate" and e.data.get("role") == ROLE and e.data.get("path"):
            return str(e.data["path"])
        if e.type == "project_input_bound" and e.data.get("role") == ROLE and e.data.get("documents"):
            return str(e.data["documents"][0]["path"])
        if e.type == "artifact_published" and e.data.get("role") == ROLE and e.data.get("path"):
            return str(e.data["path"])
    return None


def _built_on_changes(project: Any, events: list[Any], own: str, skip: set[str]) -> list[dict[str, Any]]:
    """Items an earlier job finished, when this run is bound to something that job handed on."""
    from .documents import collect

    sources: dict[str, dict[str, Any]] = {}  # the earlier run -> the roles bound from it, and when
    for e in events:
        if e.type != "project_input_bound" or e.data.get("role") == ROLE:
            continue
        for s in sources.values():  # a later binding of the role replaces the earlier one
            s["roles"].discard(e.data["role"])
        for d in e.data.get("documents") or []:
            if (d.get("source") or {}).get("run"):
                s = sources.setdefault(d["source"]["run"], {"roles": set(), "ts": e.ts})
                s["roles"].add(e.data["role"])
    out: list[dict[str, Any]] = []
    docs = None
    for rid, s in sources.items():
        if not s["roles"] or rid not in project.store.run_ids():
            continue
        theirs = project.store.run(rid).events()
        path = _list_path(theirs)
        if path is None:
            continue
        docs = collect(project.store) if docs is None else docs
        if path not in docs:
            continue
        list_id = _workstream(project, rid, theirs[0].data)
        answered = _answers(events, list_id)
        base: dict[str, State] = {}
        for v in docs[path].versions:
            for i, st in _version_states(project.store, v).items():
                if (st["status"], st["closed_by"]) == ("done", rid) and (i not in base or v.ts <= s["ts"]):
                    base[i] = st
        now = _version_states(project.store, docs[path].latest)
        for i, was in base.items():
            was = answered[i][1] if i in answered else was
            if i in now and not (list_id == own and i in skip) and _differs(was, now[i]):
                out.append(_change(list_id, i, "built_on", was, now[i], {"roles": sorted(s["roles"]), "inputs": []}, list_id == own, finished_by=rid))
    return out


def changes(project: Any, ctx: Any) -> list[dict[str, Any]]:
    """Every change of an item this active run uses that the owner has not answered for it, oldest id first."""
    events = ctx.log.events()
    if not _active(events):
        return []
    started = events[0].data
    own = _workstream(project, ctx.run_id, started)
    items = [str(i).upper() for i in _inputs(ctx).get("backlog_items") or []] if output_of(ctx.recipe.recipe) is not None else []
    out = _taken_changes(project, ctx, events, own, items) if items else []
    out += _word_changes(project, ctx, events, started)
    return out + _built_on_changes(project, events, own, set(items))


# ---------------------------------------------------------------------------
# What waits, and the decision
# ---------------------------------------------------------------------------


def reads(uses: dict[str, list[str]]) -> Callable[[Any], bool]:
    """Whether a step (or a group's ``foreach``) reads what an item reached the run through."""
    def one(raw: Any) -> bool:
        try:
            ref = refs.parse(str(raw))
        except refs.RefSyntaxError:  # expected: reported by the loader
            return False
        return (ref.kind == "project" and ref.name in uses["roles"]) or (ref.kind == "run_input" and ref.name in uses["inputs"])

    def node_reads(node: Any) -> bool:
        return any(one(i.from_) for i in getattr(node, "inputs", None) or []) or bool(getattr(node, "foreach", None) and one(node.foreach))

    return node_reads


def waiting(ctx: Any, found: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The steps not started yet that wait for an answer: ``[{step_path, items: [ref]}]``."""
    from .engine import reach

    held: dict[str, list[str]] = {}
    for c in found:
        affected = reach(ctx, reads(c["uses"]), accepted_only=False)
        for p, st in ctx.log.state().steps.items():
            if st.state in ("ready", "stale") and affected(p):
                held.setdefault(p, []).append(c["ref"])
    return [{"step_path": p, "items": r} for p, r in sorted(held.items())]


def words(s: State) -> str:
    return s["item"] + (" (a requirement)" if s["kind"] else "") + (f" [{s['status']}]" if s["status"] != "open" else "")


_WHY = {"taken": "This job took it on.", "words": "Its words went into this job when it started.",
        "built_on": "An earlier job finished it, and this one builds on that job's result."}


def pending(project: Any, ctx: Any) -> list[dict[str, Any]]:
    from . import labels

    found = changes(project, ctx)
    if not found:
        return []
    held = waiting(ctx, found)
    return [{"ref": c["ref"], "step_path": None, "kind": "backlog_item", "list": c["list"], "id": c["id"], "before": c["before"], "after": c["after"],
             "prompt": f"You changed an item on the list after work began on it. {_WHY[c['how']]} It was: {words(c['before'])}. It is now: {words(c['after'])}. "
                       "Should this job use the change?",
             "waits": [w["step_path"] for w in held if c["ref"] in w["items"]],
             "options": labels.options("backlog_item", list(DECISIONS))} for c in found]


def decide(project: Any, ctx: Any, ref: str, decision: str, note: str, recorded_by: str) -> dict[str, Any]:
    """``use``: accepted steps that read the item, and those after them, become stale, and a list the job took the item
    from is bound at its latest version. ``keep``: nothing changes in the job."""
    from . import documents, engine

    c = next((x for x in changes(project, ctx) if x["ref"] == ref), None)
    if c is None:
        raise EngineError("decide.nothing_pending", f"{ref} is not a change waiting for an answer in run {ctx.run_id}")
    if decision not in DECISIONS:
        raise EngineError("decide.bad_decision", f"{ref} is a changed item; decision must be one of {DECISIONS}, got {decision!r}")
    stale: list[str] = []
    entry = None
    if decision == "use":
        stale = engine.reads_stale(ctx, reads(c["uses"]), f"the item {c['id']}")
        if c["how"] == "taken":
            path = ctx.record().binding(ROLE).data["documents"][0]["path"]
            doc = documents.collect(project.store)[path]
            entry = {"info": documents.describe(doc, project.root), "content": documents.accepted_bytes(project.store, doc.latest)}
    decision_id = f"d{ctx.log.state().last_seq + 1}"
    ctx.log.append("human_decision", actor="human", data={
        "ref": ref, "kind": "backlog_item", "decision": decision, "list": c["list"], "id": c["id"], "note": note, "decision_id": decision_id,
        "how": c["how"], "before": c["before"], "after": c["after"], "uses": c["uses"], "recorded_by": recorded_by})
    if entry is not None:
        documents.record_continuity_binding(ctx, ctx.recipe.recipe.role(ROLE), entry, bound_by="backlog_item")
    for p in stale:
        ctx.log.append("step_stale", step_path=p, data={"cause": "item_changed", "item": ref, "decision_id": decision_id})
    ready = engine.refresh(ctx)
    return {"ref": ref, "decision": decision, "outcome": "recorded", "stale": stale, "ready": ready, "step_path": None}


def notices(ctx: Any, step: Any) -> list[dict[str, Any]]:
    """For a step's packet: each answered change of an item the step reads, when its inputs do not already say the same."""
    last: dict[tuple[str, str], Any] = {}
    for e in ctx.log.events():
        if e.type == "human_decision" and e.data.get("kind") == "backlog_item":
            last[(e.data["list"], e.data["id"])] = e.data
    bound = ctx.record().binding(ROLE) if last else None
    docs = (bound.data.get("documents") or []) if bound is not None else []
    out = []
    for (_, i), d in last.items():
        if not reads(d["uses"])(step):
            continue
        if d["decision"] == "keep":  # said only where the job's list shows the change it goes on without
            shown = _states(ctx.log.cas.read(docs[0]["sha256"])).get(i) if d["how"] == "taken" and docs else None
            if shown is None or not _differs(d["before"], shown):
                continue
        out.append({"id": i, "decision": d["decision"], "before": words(d["before"]), "after": words(d["after"])})
    return out
