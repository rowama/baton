"""Workstreams (§4.3, §13.1; Decisions 0204, 0205, 0208): the bodies of work a project names.

A workstream is ``project.yaml``'s ``workstreams.<id>`` entry: its ``name`` in the owner's terms, the ``recipe`` it uses
(an id, the newest vendored, or an approved ``id@version``), the optional ``records`` it keeps, standing ``bind``ings
of its input roles, and ``paths`` that overlay ``paths.*`` for its runs. Its **value** is the validated block as plain
JSON, hashed like the project policy's (``policy.py``).

Changes are recorded as the policy's are: ``workstream set`` and ``workstream confirm`` append
``human_decision {kind: workstream}`` and ``workstream_set {workstream, before, after, sha256, decision_id, changes}``
(the whole block before and after) to the project log, ``after`` also stored in the project CAS. The block **in
force** is the latest recorded one, and none (no workstream) before the first record: a hand edit changes nothing until
the owner confirms it (criterion 1). States: ``recorded``; ``edited`` (the file differs from the record, or holds
workstreams never recorded); ``none`` (nothing recorded and nothing in the file).
"""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import Any, Callable, Mapping

from .models import WorkstreamConfig
from .packet import EngineError
from .store import canonical_json


def value_of(config: Any) -> dict[str, Any]:
    """The ``workstreams`` block of a project configuration, as plain JSON."""
    return {wid: entry_value(w) for wid, w in sorted(config.workstreams.items())}


def entry_value(w: WorkstreamConfig) -> dict[str, Any]:
    return {"name": w.name, "recipe": w.recipe, "records": sorted(w.records),
            "bind": {role: ({"documents": list(b.documents)} if b.documents is not None else {"from": b.from_})
                     for role, b in sorted(w.bind.items())},
            "paths": dict(sorted(w.paths.items()))}


def sha256(value: Mapping[str, Any]) -> str:
    return hashlib.sha256(canonical_json(value).encode("utf-8")).hexdigest()


def differences(before: Mapping[str, Any] | None, after: Mapping[str, Any]) -> list[dict[str, Any]]:
    """What changed, one entry per workstream and key: ``{workstream, key, before, after}`` (``None`` for absent)."""
    b, a = before or {}, after
    out = []
    for wid in sorted(set(b) | set(a)):
        x, y = b.get(wid) or {}, a.get(wid) or {}
        for key in ("name", "recipe", "records", "bind", "paths"):
            if x.get(key) != y.get(key):
                out.append({"workstream": wid, "key": key, "before": x.get(key), "after": y.get(key)})
    return out


@dataclass
class State:
    state: str                         # recorded | edited | none
    in_force: dict[str, Any]
    file: dict[str, Any]
    recorded: dict[str, Any] | None
    changes: list[Any]                 # the project log's workstream_set events, oldest first

    @property
    def sha256(self) -> str:
        return sha256(self.in_force)

    def notice(self) -> dict[str, Any] | None:
        """For ``status``, ``board`` and ``doctor``: what the owner is asked, or ``None``."""
        if self.state != "edited":
            return None
        return {"state": "edited", "differences": differences(self.recorded, self.file),
                "message": "project.yaml's workstreams were edited by hand; runs keep the recorded ones until the owner confirms the edit",
                "next": "show the owner the differences in their terms and ask; on yes: `baton workstream confirm --note \"<their words>\"`"}


def current(events: list[Any], config: Any) -> State:
    """The workstreams' state from the project log's events and the loaded configuration."""
    changes = [e for e in events if e.type == "workstream_set"]
    file = value_of(config)
    recorded = changes[-1].data["after"] if changes else None
    in_force = recorded if recorded is not None else {}
    if recorded is None:
        return State("none" if not file else "edited", in_force, file, None, changes)
    return State("recorded" if sha256(recorded) == sha256(file) else "edited", in_force, file, recorded, changes)


def decided(changes: list[Any]) -> dict[str, dict[str, Any]]:
    """For each workstream in force, the change that last set it: ``decision_id``, actor, time."""
    out: dict[str, dict[str, Any]] = {}
    for e in changes:
        for wid in {d["workstream"] for d in differences(e.data.get("before"), e.data["after"])}:
            if wid in e.data["after"]:
                out[wid] = {"decision_id": e.data.get("decision_id"), "actor": e.actor, "at": e.ts}
            else:
                out.pop(wid, None)
    return out


def listing(state: State) -> dict[str, Any]:
    """What ``workstreams`` returns: each workstream in force with the decision that last changed it."""
    who = decided(state.changes)
    items = [{"id": wid, **w, **(who.get(wid) or {"decision_id": None, "actor": None, "at": None})}
             for wid, w in state.in_force.items()]
    out: dict[str, Any] = {"state": state.state, "sha256": state.sha256, "workstreams": items}
    notice = state.notice()
    if notice is not None:
        out["unconfirmed"] = notice
    return out


# -- changes -----------------------------------------------------------------


def apply(value: Mapping[str, Any], wid: str, *, name: str | None = None, recipe: str | None = None,
          records_on: list[str] | None = None, records_off: list[str] | None = None,
          bind: Mapping[str, Mapping[str, Any] | None] | None = None,
          paths: Mapping[str, str | None] | None = None, remove: bool = False) -> dict[str, Any]:
    """``value`` with one workstream changed: created when new (it then needs ``name`` and ``recipe``), a ``None`` binding
    or path removed, ``remove`` deleting the workstream. The result is validated as configuration."""
    out = {k: _copy(v) for k, v in value.items()}
    if remove:
        if wid not in out:
            raise EngineError("workstream.unknown", f"there is no workstream {wid!r} to remove")
        del out[wid]
        return out
    if wid == "project":  # names the project's own list (§13.1; Decision 0249)
        raise EngineError("workstream.invalid", "'project' names the project's own list; give the body of work another id")
    entry = out.get(wid)
    if entry is None:
        if not name or not recipe:
            raise EngineError("workstream.incomplete", f"a new workstream {wid!r} needs a name (the owner's term) and a recipe")
        entry = {"name": name, "recipe": recipe, "records": [], "bind": {}, "paths": {}}
    else:
        entry = _copy(entry)
        entry["name"] = name if name is not None else entry["name"]
        entry["recipe"] = recipe if recipe is not None else entry["recipe"]
    records = set(entry["records"]) | set(records_on or [])
    for r in records_off or []:
        if r not in records:
            raise EngineError("workstream.record_not_kept", f"{wid} does not keep {r!r}, so it cannot be switched off")
        records.discard(r)
    entry["records"] = sorted(records)
    for role, b in (bind or {}).items():
        if b is None:
            if role not in entry["bind"]:
                raise EngineError("workstream.no_such_binding", f"{wid} has no standing binding of {role!r} to remove")
            del entry["bind"][role]
        else:
            entry["bind"][role] = dict(b)
    for key, v in (paths or {}).items():
        if v is None:
            entry["paths"].pop(key, None)
        else:
            entry["paths"][key] = v
    try:
        cfg = WorkstreamConfig.model_validate(entry)
    except ValueError as e:
        raise EngineError("workstream.invalid", str(e)) from e
    from .models import ProjectConfig

    try:
        ProjectConfig.model_validate({"workstreams": {wid: entry}})
    except ValueError as e:
        raise EngineError("workstream.invalid", f"{wid!r} is not a workstream id (lower-case words joined by _ or -): {e}") from e
    out[wid] = entry_value(cfg)
    return dict(sorted(out.items()))


def _copy(v: Any) -> Any:
    return {k: _copy(x) for k, x in v.items()} if isinstance(v, dict) else (list(v) if isinstance(v, list) else v)


def problems(value: Mapping[str, Any], recipe_of: Callable[[str], Any], standing_paths: Callable[[str, Any], dict[str, str]],
             bind_check: Callable[[Any, str, list[str]], None] | None = None,
             aliases_of: Callable[[str], Any] | None = None) -> list[str]:
    """Why ``value`` cannot be recorded, one line each (empty when it can).

    ``recipe_of(ref)`` gives the vendored recipe (``LoadedRecipe``) or raises ``EngineError``; ``standing_paths(wid,
    recipe)`` gives each active standing record's resolved path for that workstream; ``bind_check(recipe, role, paths)``
    raises ``EngineError`` for documents that can't be bound to the role; ``aliases_of(recipe id)`` gives its role
    renames (``renames.Aliases``), through which a binding ``from`` an earlier name still resolves (Decision 0213 Q5).
    """
    out: list[str] = []
    loaded: dict[str, Any] = {}
    for wid, w in value.items():
        try:
            loaded[wid] = recipe_of(w["recipe"])
        except EngineError as e:
            out.append(f"{wid}: {e}")
    for wid, lr in loaded.items():
        w, r = value[wid], lr.recipe
        optional = r.optional_roles()
        for rec in w["records"]:
            if rec not in optional:
                out.append(f"{wid}: {r.ref} offers no optional record {rec!r} (optional: {', '.join(sorted(optional)) or 'none'})")
            for need in r.record_requires(rec):
                if need not in w["records"]:
                    out.append(f"{wid}: {rec!r} is kept only together with {need!r}; keep both")
        active = r.intrinsic_roles() | set(w["records"])
        for role, b in w["bind"].items():
            inp = r.role(role)
            if inp is None:
                out.append(f"{wid}: {r.ref} reads no document {role!r} (it reads: {', '.join(p.role for p in r.project_inputs) or 'none'})")
                continue
            if inp.optional and role not in active:
                out.append(f"{wid}: {role!r} is an optional record it does not keep; keep it before binding it")
            if "from" in b:
                src, _, out_role = b["from"].partition(".")
                if src == wid:
                    out.append(f"{wid}: {role!r} cannot be bound to its own output")
                elif src not in value:
                    out.append(f"{wid}: {role!r} is bound from {src!r}, which is not a workstream")
                elif src in loaded:
                    sr = loaded[src].recipe
                    s_active = sr.intrinsic_roles() | set(value[src]["records"])
                    declared = [o.role for o in sr.project_outputs]
                    cur = aliases_of(sr.id).in_version(out_role, declared) if aliases_of is not None else out_role
                    if cur is None:
                        out.append(f"{wid}: {role!r} is bound from {b['from']!r}, which was renamed to more than one record "
                                   f"({', '.join(aliases_of(sr.id).candidates(out_role))}); bind the one you mean")
                    elif not any(o.role == cur for o in sr.project_outputs) or cur not in s_active:
                        out.append(f"{wid}: {role!r} is bound from {b['from']!r}, but {value[src]['name']} hands on no {out_role!r}")
            elif bind_check is not None:
                try:
                    bind_check(r, role, b["documents"])
                except EngineError as e:
                    out.append(f"{wid}: {e}")
    out += shared_paths(value, loaded, standing_paths)
    return out


def shared_paths(value: Mapping[str, Any], loaded: Mapping[str, Any], standing_paths: Callable[[str, Any], dict[str, str]],
                 extra: Mapping[str, tuple[str, dict[str, str]]] | None = None) -> list[str]:
    """``workstream.path_shared``: two workstreams resolving one standing record's path (criterion 7), naming both.
    ``extra`` adds ``{id: (name, {role: path})}`` for workstreams not in ``value`` (an implicit one at ``start``)."""
    seen: dict[str, tuple[str, str, str]] = {}
    out: list[str] = []
    entries = [(wid, value[wid]["name"], standing_paths(wid, lr)) for wid, lr in loaded.items()]
    entries += [(wid, n, p) for wid, (n, p) in (extra or {}).items()]
    for wid, name, by_role in entries:
        for role, path in by_role.items():
            if path in seen and seen[path][0] != wid:
                ow, oname, orole = seen[path]
                out.append(f"{name} ({wid}) and {oname} ({ow}) would both keep their {role} at {path}; give one its own "
                           f"paths (workstream.path_shared)")
            seen.setdefault(path, (wid, name, role))
    return out


def active_records(recipe: Any, entry: Mapping[str, Any] | None) -> set[str]:
    """The records a run of this workstream keeps: the recipe's intrinsic ones plus the optional ones it selected."""
    return recipe.intrinsic_roles() | set((entry or {}).get("records") or [])


def paths_for(project_paths: Mapping[str, str], entry: Mapping[str, Any] | None) -> dict[str, str]:
    """``paths.*`` for this workstream's runs: the project's, overlaid with its own."""
    return {**project_paths, **((entry or {}).get("paths") or {})}


def write(path: Any, value: Mapping[str, Any]) -> None:
    """Replace ``project.yaml``'s ``workstreams`` block, keeping its other lines and comments."""
    from .policy import replace_blocks

    block: dict[str, Any] = {}
    for wid, w in value.items():
        e: dict[str, Any] = {"name": w["name"], "recipe": w["recipe"]}
        if w["records"]:
            e["records"] = list(w["records"])
        if w["bind"]:
            e["bind"] = {k: dict(v) for k, v in w["bind"].items()}
        if w["paths"]:
            e["paths"] = dict(w["paths"])
        block[wid] = e
    replace_blocks(path, {"workstreams": block})


# -- runs (§8.6; Decisions 0208 Q2, 0211) -------------------------------------


def implicit_id(recipe: Any, run_id: str) -> str:
    """The implicit workstream of a run started without one (Decision 0211): ``~<recipe id>``, shared by every unnamed
    run of the recipe, when its intrinsic records include a standing one; otherwise ``~<run id>``, its own."""
    kept = recipe.with_records(recipe.intrinsic_roles())
    return f"~{recipe.id}" if kept.standing_outputs() else f"~{run_id}"


def pin(wid: str, entry: Mapping[str, Any] | None, recipe: Any, run_id: str) -> dict[str, Any]:
    """``run_started.workstream``: the run's workstream and the configuration it starts under (criterion 2). A named
    one carries its ``name``, its entry's hash (``config_sha256``) and its ``paths``; an implicit one only its id."""
    if entry is None:
        return {"id": implicit_id(recipe, run_id), "implicit": True}
    return {"id": wid, "implicit": False, "name": entry["name"], "config_sha256": sha256(entry),
            **({"paths": dict(entry["paths"])} if entry.get("paths") else {})}


def legacy_id(started: Mapping[str, Any], run_id: str) -> str:
    """The implicit workstream of a run started before workstreams (Decision 0208 Q3, 0211): a continuing run, which
    recorded ``roles_to_establish``, shares its recipe's; any other run has its own."""
    rid = str(started.get("recipe") or "").split("@", 1)[0]
    return f"~{rid}" if "roles_to_establish" in started and rid else f"~{run_id}"


def named_runs(changes: list[Any]) -> dict[str, tuple[str, str]]:
    """``run id -> (workstream id, name)`` for the runs an implicit workstream held when ``workstream set --from-run``
    named it (Decision 0211): they are attributed to the name from then on."""
    out: dict[str, tuple[str, str]] = {}
    for e in changes:
        nf = e.data.get("named_from")
        if nf:
            wid = e.data["workstream"]
            for rid in nf.get("runs") or []:
                out[rid] = (wid, e.data["after"][wid]["name"])
    return out


def of_run(started: Mapping[str, Any], run_id: str, names: Mapping[str, tuple[str, str]]) -> dict[str, Any]:
    """The workstream a run belongs to now: ``{id, implicit, name?}``. Its pinned one, unless that implicit workstream
    was named since; a run from before workstreams gets its legacy implicit one."""
    if run_id in names:
        wid, name = names[run_id]
        return {"id": wid, "implicit": False, "name": name}
    ws = started.get("workstream")
    if isinstance(ws, dict) and ws.get("id"):
        return {"id": ws["id"], "implicit": bool(ws.get("implicit")), **({"name": ws["name"]} if ws.get("name") else {})}
    return {"id": legacy_id(started, run_id), "implicit": True}


# -- how a workstream is described (criterion 9) -------------------------------


def _words(text: str) -> str:
    return text[:1].lower() + text[1:] if text and not text[:2].isupper() else text


def describe(value: Mapping[str, Any], recipe_of: Callable[[str], Any]) -> dict[str, dict[str, Any]]:
    """Each workstream as its active records make it (criterion 9; continuity is shown, never declared): ``keeps`` (its
    standing records), ``hands_on [{role, to?}]`` (what it supplies, and to which workstreams bind it), ``reads [{role,
    from?}]`` (what it uses, and the workstream it takes it from), ``kinds`` (``continuing``, ``producer``,
    ``consumer``, or ``terminal`` when none), and ``summary``, one line in the owner's terms, by its ``name``. A
    workstream whose recipe can't be loaded is left out (``workstreams`` reports it)."""
    loaded: dict[str, Any] = {}
    for wid, w in value.items():
        try:
            loaded[wid] = recipe_of(w["recipe"]).recipe
        except EngineError:  # expected: a recipe no longer vendored; the configuration check names it
            continue
    takers: dict[tuple[str, str], list[str]] = {}
    for wid, w in value.items():
        for b in (w.get("bind") or {}).values():
            if "from" in b:
                src, _, role = b["from"].partition(".")
                takers.setdefault((src, role), []).append(wid)
    out: dict[str, dict[str, Any]] = {}
    for wid, r in loaded.items():
        w = value[wid]
        view = r.with_records(active_records(r, w))
        keeps = sorted(o.role for o in view.standing_outputs())
        hands_on = [{"role": o.role, **({"to": sorted(takers[(wid, o.role)])} if (wid, o.role) in takers else {})}
                    for o in view.project_outputs if not view.is_standing(o) or (wid, o.role) in takers]
        active = active_records(r, w)
        reads = [{"role": p.role, **({"from": b["from"]} if (b := (w.get("bind") or {}).get(p.role)) and "from" in b else {})}
                 for p in r.project_inputs if p.role not in keeps and not (p.optional and p.role not in active)]
        kinds = [k for k, on in (("continuing", keeps), ("producer", hands_on), ("consumer", reads)) if on] or ["terminal"]
        desc = {d.role: _words(d.description) for d in [*r.project_inputs, *r.project_outputs]}
        name_of = {x: value[x]["name"] for x in value}
        parts = []
        if keeps:
            parts.append("keeps " + ", ".join(desc.get(k, k) for k in keeps) + " up to date from job to job")
        if hands_on:
            parts.append("hands on " + ", ".join(desc.get(h["role"], h["role"]) + (f" to {' and '.join(name_of[t] for t in h['to'])}" if h.get("to") else "")
                                                 for h in hands_on))
        if reads:
            parts.append("works from " + ", ".join(desc.get(x["role"], x["role"]) + (f" from {name_of.get(x['from'].split('.')[0], x['from'])}" if x.get("from") else "")
                                                   for x in reads))
        summary = f"{w['name']} " + ("; ".join(parts) if parts else "is done job by job, with nothing carried forward or handed on")
        out[wid] = {"keeps": keeps, "hands_on": hands_on, "reads": reads, "kinds": kinds, "summary": summary}
    return out
