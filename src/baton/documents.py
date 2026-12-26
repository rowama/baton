"""Project documents (§10.4; Decisions 0142, 0146): what one run can build on from another.

A **project document** is a file in the repo, identified by its path, that the
project has accepted: a deliverable an accepted step published (in any run,
whether or not that run has completed), or a file the owner attested. Nothing
here is a hand-kept index. The list is derived each time from

* every run's ``artifact_published`` (not ``kept``) and ``human_revision_ingested``
  with a path: a deliverable's versions, and an owner-accepted revision of one;
* the project log's ``document_attested``: the owner's attestations, with the
  attested bytes in the project CAS (``.baton/project/cas/``);

then the living file is hashed. Versions of one path are ordered by time; the
latest is the document's accepted version. The living file is ``unchanged``
when it holds that version's bytes, ``edited`` when it holds others, and
``deleted`` when it is gone. A moved file is a new document (0146).

Workspace-step output (code) is not a project document automatically; the
owner may attest a file from the tree (0146).
"""

from __future__ import annotations

import mimetypes
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

from .packet import EngineError
from .publish import PublishError, check_target, file_sha
from .store import Store, StoreError


@dataclass
class Version:
    """One accepted version of a project document."""

    path: str
    sha256: str
    kind: str  # "deliverable" | "attested"
    source: dict[str, Any]
    ts: str
    order: tuple[str, str, int]  # (ts, log id, seq): a total order across logs
    media_type: str | None = None
    format: int | None = None  # the record's format, when its recipe declares one (§5.1; Decision 0213 Q4)


@dataclass
class Document:
    path: str
    versions: list[Version] = field(default_factory=list)

    @property
    def latest(self) -> Version:
        return self.versions[-1]


def guess_media_type(path: str) -> str | None:
    mt, _ = mimetypes.guess_type(PurePosixPath(path).name)
    if mt is None and PurePosixPath(path).suffix.lower() in (".md", ".markdown"):
        return "text/markdown"
    return mt


def _registered_media_type(events: list[Any], passed_seq: Any, artifact: str) -> str | None:
    for e in events:
        if e.seq == passed_seq and e.type in ("step_passed", "step_imported"):
            return ((e.data.get("artifacts") or {}).get(artifact) or {}).get("media_type")
    return None


def collect(store: Store) -> dict[str, Document]:
    """Every project document by path, with its versions in order (oldest first). A deliverable's source names the
    workstream that produced it (§10.4) when that workstream is named; an implicit one is never shown (Decision 0211)."""
    from .workstreams import named_runs, of_run

    found: dict[str, list[Version]] = {}
    plog = store.project_log()
    pevents = plog.events() if plog.path.is_file() else []
    names = named_runs([e for e in pevents if e.type == "workstream_set"])
    for rid in store.run_ids():
        events = store.run(rid).events()
        ws = of_run(events[0].data, rid, names) if events else {"implicit": True}
        for e in events:
            d = e.data
            if e.type == "artifact_published" and not d.get("kept") and d.get("path") and d.get("sha256"):
                mt = _registered_media_type(events, d.get("passed_seq"), d.get("artifact") or "")
                src = {"kind": "deliverable", "run": rid, "step": e.step_path, "artifact": d.get("artifact")}
                if not ws["implicit"]:
                    src["workstream"] = ws["id"]
                if d.get("decision_id"):
                    src["decision_id"] = d["decision_id"]
                if d.get("revision"):
                    src["revision"] = d["revision"]
                found.setdefault(d["path"], []).append(Version(d["path"], d["sha256"], "deliverable", src, e.ts, (e.ts, rid, e.seq), mt,
                                                               d.get("format")))
            elif e.type == "records_accepted":  # a deferred record's checked version, handed on at acceptance (§10.4; Decision 0230)
                for m in d.get("members") or []:
                    if m.get("kept") != "changed" or m.get("tree") or not m.get("path") or not m.get("sha256"):
                        continue
                    src = {"kind": "deliverable", "run": rid, "step": e.step_path, "artifact": m.get("role"), "accepted": d.get("identity")}
                    if not ws["implicit"]:
                        src["workstream"] = ws["id"]
                    found.setdefault(m["path"], []).append(Version(m["path"], m["sha256"], "deliverable", src, e.ts, (e.ts, rid, e.seq),
                                                                   None, m.get("format")))
            elif e.type == "human_revision_ingested" and d.get("path") and d.get("sha256") and d.get("source") == "drift":
                # The owner accepted their edit of a published file (§10.5): that edit is the accepted version now.
                src = {"kind": "deliverable", "run": rid, "step": e.step_path, "artifact": d.get("artifact"),
                       "revision": d.get("revision"), "decision_id": d.get("decision_id")}
                found.setdefault(d["path"], []).append(Version(d["path"], d["sha256"], "deliverable", src, e.ts, (e.ts, rid, e.seq)))
    if pevents:
        for e in pevents:
            if e.type == "document_attested":
                d = e.data
                src = {"kind": "attested", "decision_id": d.get("decision_id"), "note": d.get("note")}
                found.setdefault(d["path"], []).append(
                    Version(d["path"], d["sha256"], "attested", src, e.ts, (e.ts, "", e.seq), d.get("media_type"), d.get("format")))
    out = {}
    for path, vs in found.items():
        vs.sort(key=lambda v: v.order)
        out[path] = Document(path, vs)
    return out


def describe(doc: Document, root: Path) -> dict[str, Any]:
    """One document as ``documents()`` lists it."""
    v = doc.latest
    now = file_sha(root / doc.path)
    state = "deleted" if now is None else ("unchanged" if now == v.sha256 else "edited")
    media_type = v.media_type or next((x.media_type for x in reversed(doc.versions) if x.media_type), None) or guess_media_type(doc.path)
    return {
        "path": doc.path,
        "kind": v.kind,
        "media_type": media_type,
        "version": len(doc.versions),
        "accepted_sha256": v.sha256,
        "sha256": now,
        "state": state,
        "accepted_at": v.ts,
        "source": dict(v.source),
        **({"format": v.format} if v.format else {}),
    }


def list_documents(store: Store, *, standing: bool = False) -> list[dict[str, Any]]:
    """Every project document; with ``standing``, a standing record (§5.1) also carries ``standing {role, recipe,
    last_run, unchanged_since, held, lease}`` (criterion 10 of the handoff contract)."""
    out = [describe(doc, store.root) for _, doc in sorted(collect(store).items())]
    if standing:
        from .handoff import records

        recs = records(store)
        for d in out:
            if d["path"] in recs:
                d["standing"] = recs[d["path"]]
    return out


def project_path(root: Path, raw: str) -> str:
    """``raw`` as a POSIX path relative to the project root, or ``EngineError(document.bad_path)``.

    An absolute path inside the project is accepted; anything outside it, in
    ``.git`` or ``.baton``, is refused.
    """
    text = (raw or "").strip()
    p = Path(text)
    if text and p.is_absolute():
        try:
            text = p.resolve().relative_to(root.resolve()).as_posix()
        except ValueError:
            raise EngineError("document.bad_path", f"{raw!r} is outside the project") from None
    try:
        return check_target(root, text)
    except PublishError as e:
        raise EngineError("document.bad_path", str(e).replace("publish target", "path")) from e


def attest(store: Store, raw_path: str, note: str, *, actor: str = "human", recorded_by: str | None = None,
           decision_id: str | None = None, media_type: str | None = None, format: int | None = None) -> dict[str, Any]:
    """Record the owner's attestation of a project file (§10.4): a project decision with the file's hash.

    The bytes go to the project CAS, so a later binding (and any machine that
    resumes a run) can rely on exactly what was attested. Attesting the same
    path again records a newer version.
    """
    if not (note or "").strip():
        raise EngineError("attest.note_required", "attesting a file is the owner's decision; give their words with --note")
    root = store.root
    rel = project_path(root, raw_path)
    full = root / rel
    if not full.is_file():
        raise EngineError("attest.no_file", f"{rel} is not a file in the project" if full.exists() else f"{rel} does not exist")
    from . import bundles

    from .acceptance import protected_at

    draft = protected_at(store, rel)
    if draft is not None:  # a draft is never attested into a version (Decision 0238 Q4)
        raise EngineError("attest.draft_in_progress", f"{rel} is a draft run {draft['run']} is still checking ({draft['role']}); it is "
                                                      "handed on when that work accepts it, and cannot be attested meanwhile")
    inside = next((b for b in bundles.register(store).values() if bundles.inside(rel, b.path)), None)
    if inside is not None:  # a file in a bundle is accepted only with the bundle (criterion 5)
        raise EngineError("attest.in_bundle", f"{rel} is inside the bundle {inside.id} ({inside.path}/), whose versions are accepted "
                                              "as a whole; bind the bundle, or one file of it, instead")
    content = full.read_bytes()
    sha = store.project_cas.put(content)
    plog = store.project_log()
    previous = collect(store).get(rel)
    if decision_id is None:  # else the decision that attests it is recorded elsewhere (an adoption baseline's, §11.5)
        decision_id = f"d{len(plog.events()) + 1}"
        plog.append("human_decision", actor=actor, data={
            "kind": "attest", "decision": "attest", "path": rel, "sha256": sha, "note": note, "decision_id": decision_id,
            **({"recorded_by": recorded_by} if recorded_by else {}),
        })
    media_type = media_type or guess_media_type(rel)
    plog.append("document_attested", actor=actor, data={
        "path": rel, "sha256": sha, "note": note, "decision_id": decision_id, "size": len(content),
        **({"media_type": media_type} if media_type else {}), **({"format": format} if format else {}),
    })
    doc = collect(store)[rel]
    return {"document": describe(doc, root), "decision_id": decision_id, "previous_version": len(previous.versions) if previous else 0}


# ---------------------------------------------------------------------------
# Binding (§8.6; Decisions 0142, 0146)
# ---------------------------------------------------------------------------


def media_fits(want: str | None, have: str | None) -> bool:
    """Whether a document of type ``have`` fits a role asking for ``want`` (``type/*`` matches any subtype)."""
    if not want:
        return True
    if not have:
        return False
    if want.endswith("/*"):
        return have.split("/", 1)[0] == want[:-2]
    return have == want


def check_binding(store: Store, recipe: Any, role_name: str, raw_paths: list[str],
                  active: set[str] | None = None) -> tuple[Any, list[dict[str, Any]]]:
    """The role and the documents to bind to it, with their living bytes, or ``EngineError``. Writes nothing.

    Each path must be a project document whose file exists now (the binding takes
    the living file, 0146) and whose type fits the role. A single role takes
    exactly one path; a ``many`` role one or more, in the order given.
    """
    role = recipe.role(role_name)
    if role is None:
        declared = ", ".join(r.role for r in recipe.project_inputs) or "none"
        raise EngineError("bind.unknown_role", f"{recipe.ref} declares no project document role {role_name!r} (declared: {declared})")
    if role.optional and active is not None and role_name not in active:  # never bound or waited on (Decision 0205)
        raise EngineError("bind.record_inactive", f"{role_name} is an optional record this work does not keep; "
                          "it is chosen for the body of work, from its next job (§8.6)")
    if role.bundle:
        return role, [{"bundle": check_bundle(store, role, raw_paths)}]
    paths = [project_path(store.root, p) for p in raw_paths]
    if not paths:
        raise EngineError("bind.no_document", f"binding {role_name} needs a project document (see `documents`)")
    if not role.many and len(paths) != 1:
        raise EngineError("bind.one_document", f"role {role_name} takes exactly one document, got {len(paths)}")
    if len(set(paths)) != len(paths):
        raise EngineError("bind.duplicate", f"role {role_name}: a document is given more than once")
    docs = collect(store)
    from .acceptance import protected_at

    out = []
    for rel in paths:
        doc = docs.get(rel)
        if doc is None:
            raise EngineError("bind.not_a_document", f"{rel} is not a project document: only a published deliverable or a file "
                                                     "the owner attested can be bound (the owner may attest it first)")
        info = describe(doc, store.root)
        draft = protected_at(store, rel)
        if draft is not None:  # a draft is in progress there: the accepted copy, never the living file (Decision 0238 Q4)
            content = accepted_bytes(store, doc.latest)
            if content is None:
                raise EngineError("bind.not_a_document", f"{rel} is being drafted by run {draft['run']} and its accepted version's "
                                                         "bytes are not available here")
            if not media_fits(role.media_type, info["media_type"]):
                raise EngineError("bind.media_type", f"role {role_name} takes {role.media_type}; {rel} is {info['media_type'] or 'of unknown type'}")
            info = {**info, "sha256": doc.latest.sha256, "state": "unchanged", "draft_in_progress": {"run": draft["run"], "role": draft["role"]}}
            out.append({"info": info, "content": content})
            continue
        if info["state"] == "deleted":
            raise EngineError("bind.deleted", f"{rel} was deleted; restore it, or bind another document")
        if not media_fits(role.media_type, info["media_type"]):
            raise EngineError("bind.media_type", f"role {role_name} takes {role.media_type}; {rel} is {info['media_type'] or 'of unknown type'}")
        content = (store.root / rel).read_bytes()
        out.append({"info": info, "content": content})
    return role, out


def check_bundle(store: Store, role: Any, raw: list[str]) -> dict[str, Any]:
    """A bundle role binds one bundle, by id or path, at its latest version or ``@<n>`` (§8.6; criterion 3), and with
    ``file`` one file of that version: what to record, or ``EngineError``."""
    from . import bundles

    if len(raw) != 1:
        raise EngineError("bind.one_document", f"role {role.role} takes exactly one bundle, got {len(raw)}")
    b, version = bundles.find(bundles.register(store), raw[0])
    if b is None:
        raise EngineError("bind.not_a_bundle", f"{raw[0]} is not a bundle of this project (see `bundles`)")
    return bundles.pin(b, version, role.file, store.root)


def record_binding(ctx: Any, role: Any, entries: list[dict[str, Any]], note: str, *, actor: str = "human",
                   recorded_by: str | None = None) -> dict[str, Any]:
    """Record the owner's binding of a role in this run: ``human_decision {kind: bind}`` then ``project_input_bound``.

    The bound bytes go into the run's CAS, so the run stays self-contained and
    resumable on another machine (§10.3).
    """
    import hashlib

    if not (note or "").strip():
        raise EngineError("bind.note_required", "binding a document is the owner's decision; give their words with --note")
    if entries and "bundle" in entries[0]:  # a bundle at a version (§8.6): its tree and commit, read from git when used
        b = entries[0]["bundle"]
        decision_id = f"d{ctx.log.state().last_seq + 1}"
        ctx.log.append("human_decision", actor=actor, data={
            "kind": "bind", "decision": "bind", "role": role.role, "paths": [f"{b['id']}@{b['version']}"], "note": note,
            "decision_id": decision_id, **({"recorded_by": recorded_by} if recorded_by else {})})
        ctx.log.append("project_input_bound", actor=actor, data={"role": role.role, "many": False, "documents": [], "bundle": b,
                                                                  "decision_id": decision_id})
        return {"role": role.role, "bundle": b, "decision_id": decision_id}
    docs = []
    for e in entries:
        info, content = e["info"], e["content"]
        sha = ctx.log.cas.put(content)
        assert sha == hashlib.sha256(content).hexdigest()
        src = {k: v for k, v in info["source"].items() if k != "note"}
        docs.append({"path": info["path"], "sha256": sha, "accepted_sha256": info["accepted_sha256"], "version": info["version"],
                     "kind": info["kind"], "source": src, "edited_since_accepted": sha != info["accepted_sha256"],
                     **({"media_type": info["media_type"]} if info["media_type"] else {}),
                     **({"draft_in_progress": info["draft_in_progress"]} if info.get("draft_in_progress") else {})})
    decision_id = f"d{ctx.log.state().last_seq + 1}"
    ctx.log.append("human_decision", actor=actor, data={
        "kind": "bind", "decision": "bind", "role": role.role, "paths": [d["path"] for d in docs], "note": note, "decision_id": decision_id,
        **({"recorded_by": recorded_by} if recorded_by else {}),
    })
    ctx.log.append("project_input_bound", actor=actor, data={"role": role.role, "many": role.many, "documents": docs, "decision_id": decision_id})
    return {"role": role.role, "documents": docs, "decision_id": decision_id}


def accepted_bytes(store: Store, v: Version) -> bytes | None:
    """The bytes of an accepted version, from the CAS that holds them (a run's for a deliverable, the project's for an
    attestation), else the living file when it still holds them."""
    try:
        if v.kind == "attested":
            return store.project_cas.read(v.sha256)
        rid = v.source.get("run")
        if rid:
            return store.run(rid).cas.read(v.sha256)
    except (StoreError, OSError, KeyError):  # expected: a CAS without the blob (a pruned or copied run); the living file may still hold it
        pass
    living = store.root / v.path
    if file_sha(living) == v.sha256:
        return living.read_bytes()
    return None


def standing_path(recipe: Any, out: Any, variables: dict[str, Any], root: Path) -> str | None:
    """Where a standing role lives: its artifact's ``publish.to`` or its workspace ``path``, rendered over ``paths.*``
    and ``project.*`` (a standing path never uses ``run.*``, §5.3). ``None`` when it cannot be rendered."""
    import jinja2

    from .publish import check_target, with_defaults

    template = out.path
    if template is None:
        sid, _, name = out.from_.removeprefix("steps.").partition(".artifacts.")
        node = next((n for n in recipe.steps if n.id == sid), None)
        art = next((a for a in getattr(node, "artifacts", []) if a.name == name), None)
        template = art.publish.to if art is not None and art.publish is not None else None
    if template is None:
        return None
    env = jinja2.Environment(undefined=jinja2.StrictUndefined, autoescape=False)
    try:
        text = env.from_string(template).render(paths=with_defaults((variables or {}).get("paths")),
                                                project=(variables or {}).get("project") or {})
        return check_target(root, text)
    except (jinja2.TemplateError, PublishError):  # expected: an unmapped paths key; start's configuration check names it
        return None


def previous_standing(store: Store, workstream: str, recipe_ref: str, names: dict[str, set[str]]) -> dict[str, str]:
    """``role -> path`` of the latest standing document a workstream's runs on *another* version of the recipe published
    for each role, under its current name or an earlier one (``names``: role -> its names, §5.1). Continuity falls back
    to it when the new version keeps the record somewhere else, so an upgrade that moves or renames a record never
    starts it over (Decision 0213, criterion 2)."""
    from .workstreams import named_runs, of_run

    rid_of = recipe_ref.split("@", 1)[0]
    plog = store.project_log()
    wnames = named_runs([e for e in plog.events() if e.type == "workstream_set"]) if plog.path.is_file() else {}
    role_of = {n: role for role, ns in names.items() for n in ns}
    best: dict[str, tuple[tuple[str, str, int], str]] = {}
    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except StoreError:  # expected: an unreadable run log is reported by check's integrity pass
            continue
        if not events or events[0].type != "run_started":
            continue
        ref = str(events[0].data.get("recipe") or "")
        if ref.split("@", 1)[0] != rid_of or ref == recipe_ref or of_run(events[0].data, rid, wnames)["id"] != workstream:
            continue
        for e in events:
            d = e.data
            entries = [(d.get("role"), d.get("path"))] if e.type == "artifact_published" and d.get("standing") and not d.get("kept") else \
                [(m.get("role"), m.get("path")) for m in d.get("members") or [] if m.get("standing") and m.get("kept") == "changed"
                 and not m.get("tree")] if e.type == "records_accepted" else []
            for name, path in entries:
                role = role_of.get(name or "")
                if role and path:
                    key = (e.ts, rid, e.seq)
                    if role not in best or key > best[role][0]:
                        best[role] = (key, path)
    return {role: path for role, (_, path) in best.items()}


def continuity_bindings(store: Store, recipe: Any, variables: dict[str, Any], owner_roles: set[str],
                        previous: dict[str, str] | None = None) -> tuple[dict[str, Any], list[str]]:
    """(standing role -> its document entry, standing roles to establish) for a continuing recipe's start (§8.6;
    Decision 0196, Q1): each standing role the owner is not binding at start is bound to its latest accepted version;
    one with no document at its path is to be established by this run, unless ``previous`` (``previous_standing``)
    names where an earlier version of the recipe kept it: that version is bound, with ``moved_from``."""
    if not recipe.continuing:
        return {}, []
    docs = collect(store)
    bound_now: dict[str, Any] = {}
    establish: list[str] = []
    reg = None
    for out in recipe.standing_outputs():
        if out.role in owner_roles:
            continue
        rel = standing_path(recipe, out, variables, store.root)
        if out.bundle:  # a bundle carries on at its latest accepted version, from git (§8.6; Decision 0210)
            from . import bundles

            reg = bundles.register(store) if reg is None else reg
            b = bundles.by_path(reg, rel) if rel is not None else None
            if b is None or b.accepted is None:
                establish.append(out.role)
            else:
                bound_now[out.role] = {"bundle": bundle_binding(b)}
            continue
        doc = docs.get(rel) if rel is not None else None
        moved_from = None
        if doc is None and (previous or {}).get(out.role) not in (None, rel):
            moved_from = previous[out.role]
            doc = docs.get(moved_from)
        content = accepted_bytes(store, doc.latest) if doc is not None else None
        if doc is None or content is None:
            establish.append(out.role)
            continue
        info = describe(doc, store.root)
        bound_now[out.role] = {"info": info, "content": content, **({"moved_from": moved_from} if moved_from else {})}
    return bound_now, establish


def bundle_binding(b: Any, file: str | None = None) -> dict[str, Any]:
    """What a binding of a bundle records (§8.6): the bundle, the version, and exactly which tree and commit."""
    acc = b.accepted
    return {"id": b.id, "path": b.path, "version": acc["version"], "tree": acc["tree"], "commit": acc["commit"],
            **({"file": file} if file else {})}


def record_continuity_binding(ctx: Any, role: Any, entry: dict[str, Any], bound_by: str = "continuity") -> dict[str, Any]:
    """``project_input_bound {bound_by: continuity}``: a continuing recipe's own standing record, bound without asking
    (Decision 0196, Q1). The accepted version is bound, not the living file: no owner confirmed an edit since, and the
    upstream-change report says when the living file differs (§10.4). ``bound_by: backlog_item``: a list bound again at its
    latest version, after the owner had a job use an item they changed (§8.9; Decision 0252)."""
    if "bundle" in entry:
        ctx.log.append("project_input_bound", actor="runtime", data={"role": role.role, "many": False, "documents": [],
                                                                     "bundle": entry["bundle"], "bound_by": "continuity"})
        return {"role": role.role, "bundle": entry["bundle"], "bound_by": "continuity"}
    info, content = entry["info"], entry["content"]
    sha = ctx.log.cas.put(content)
    src = {k: v for k, v in info["source"].items() if k != "note"}
    doc = {"path": info["path"], "sha256": sha, "accepted_sha256": info["accepted_sha256"], "version": info["version"],
           "kind": info["kind"], "source": src, "edited_since_accepted": False,
           **({"media_type": info["media_type"]} if info["media_type"] else {})}
    moved = {"moved_from": entry["moved_from"]} if entry.get("moved_from") else {}  # kept elsewhere by an earlier version
    ctx.log.append("project_input_bound", actor="runtime", data={"role": role.role, "many": role.many, "documents": [doc],
                                                                 "bound_by": bound_by, **moved})
    return {"role": role.role, "documents": [doc], "bound_by": bound_by, **moved}


def record_workstream_binding(ctx: Any, role: Any, entries: list[dict[str, Any]], workstream: str,
                              from_: str | None = None) -> dict[str, Any]:
    """``project_input_bound {bound_by: workstream, workstream, from?}``: one of the workstream's own standing ``bind``
    entries, bound at the run's start (§8.6; Decision 0208). The owner decided it once, when the workstream was set; the
    decision is in the project log (``workstream_set``), so none is recorded in the run. Documents named in the binding
    are bound as they are now, as an owner's binding binds them; ``from: <workstream>.<role>`` binds that workstream's
    latest accepted version (Q5), whose bytes the caller gives."""
    extra = {"from": from_} if from_ else {}
    if entries and "bundle" in entries[0]:
        ctx.log.append("project_input_bound", actor="runtime", data={"role": role.role, "many": False, "documents": [],
                                                                     "bundle": entries[0]["bundle"], "bound_by": "workstream",
                                                                     "workstream": workstream, **extra})
        return {"role": role.role, "bundle": entries[0]["bundle"], "bound_by": "workstream", "workstream": workstream, **extra}
    docs = []
    for e in entries:
        info, content = e["info"], e["content"]
        sha = ctx.log.cas.put(content)
        src = {k: v for k, v in info["source"].items() if k != "note"}
        docs.append({"path": info["path"], "sha256": sha, "accepted_sha256": info["accepted_sha256"], "version": info["version"],
                     "kind": info["kind"], "source": src, "edited_since_accepted": sha != info["accepted_sha256"],
                     **({"media_type": info["media_type"]} if info["media_type"] else {}),
                     **({"draft_in_progress": info["draft_in_progress"]} if info.get("draft_in_progress") else {})})
    extra = {"from": from_} if from_ else {}
    ctx.log.append("project_input_bound", actor="runtime", data={"role": role.role, "many": role.many, "documents": docs,
                                                                 "bound_by": "workstream", "workstream": workstream, **extra})
    return {"role": role.role, "documents": docs, "bound_by": "workstream", "workstream": workstream, **extra}


def record_baseline_binding(ctx: Any, role: Any, store: Store, path: str, decision_id: str) -> dict[str, Any] | None:
    """A work-item run's standing record, attested by the adoption baseline: ``project_input_bound {bound_by: baseline,
    decision_id}``, so the run no longer establishes it (§11.5). ``None`` when the document is not there."""
    doc = collect(store).get(path)
    content = accepted_bytes(store, doc.latest) if doc is not None else None
    if doc is None or content is None:
        return None
    info = describe(doc, store.root)
    sha = ctx.log.cas.put(content)
    src = {k: v for k, v in info["source"].items() if k != "note"}
    entry = {"path": info["path"], "sha256": sha, "accepted_sha256": info["accepted_sha256"], "version": info["version"],
             "kind": info["kind"], "source": src, "edited_since_accepted": False, **({"media_type": info["media_type"]} if info["media_type"] else {})}
    ctx.log.append("project_input_bound", actor="human", data={"role": role.role, "many": role.many, "documents": [entry],
                                                               "bound_by": "baseline", "decision_id": decision_id})
    return entry


def bound(events: list[Any]) -> dict[str, Any]:
    """The latest ``project_input_bound`` event of each role in a run."""
    out: dict[str, Any] = {}
    for e in events:
        if e.type == "project_input_bound":
            out[e.data["role"]] = e
    return out


def upstream_changes(store: Store, run_id: str, events: list[Any], docs: dict[str, Document] | None = None) -> list[dict[str, Any]]:
    """Bound documents of an active run that have moved on since they were bound (§10.5): a newer accepted
    version, or a living file edited or deleted. Computed on demand, recorded nowhere, and nothing follows from it:
    the run keeps the version it bound until the owner rebinds."""
    if not events or any(e.type in ("run_completed", "run_abandoned") for e in events):
        return []
    bindings = bound(events)
    if not bindings:
        return []
    docs = collect(store) if docs is None else docs
    out = []
    reg = None
    for role, ev in sorted(bindings.items()):
        if ev.data.get("bundle"):  # a newer accepted version of a bound bundle is reported, never applied (Decision 0206)
            from . import bundles

            reg = bundles.register(store) if reg is None else reg
            pinned = ev.data["bundle"]
            b = reg.get(pinned.get("id"))
            if b is not None and len(b.versions) > (pinned.get("version") or 0):
                latest = b.accepted or {}
                out.append({"run": run_id, "role": role, "path": pinned.get("path"), "bundle": b.id, "change": "newer_version",
                            **({"from": ev.data["from"]} if ev.data.get("from") else {}),
                            **({"file": pinned["file"]} if pinned.get("file") else {}),
                            "bound_version": pinned.get("version"), "bound_tree": pinned.get("tree"),
                            "current_version": len(b.versions), "current_tree": latest.get("tree")})
            continue
        for d in ev.data.get("documents") or []:
            doc = docs.get(d["path"])
            living = file_sha(store.root / d["path"])
            current_version = len(doc.versions) if doc else d.get("version")
            if doc is not None and current_version > (d.get("version") or 0):
                change = "newer_version"
            elif living is None:
                change = "deleted"
            elif living != d["sha256"]:
                change = "edited"
            else:
                continue
            out.append({"run": run_id, "role": role, "path": d["path"], "change": change,
                        **({"from": ev.data["from"]} if ev.data.get("from") else {}),
                        "bound_version": d.get("version"), "bound_sha256": d["sha256"],
                        "current_version": current_version, "current_accepted_sha256": doc.latest.sha256 if doc else None,
                        "current_sha256": living})
    return out
