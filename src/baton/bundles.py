"""Bundles (§2, §4.3, §10.4; Decisions 0207, 0210, 0212): a directory of the project accepted as one record.

A bundle is a ``project_outputs`` role with ``bundle: true``, written in place by a ``workspace: write`` step. Its
version is the git tree of its directory at the accepted commit (Decision 0210, Q2), so an edit elsewhere in the
repository is not a change to it, and the same files hash the same after a move. Nothing here is hand-kept: the
register is derived from the runs' logs (``bundle_established``, ``bundle_accepted``), as ``documents()`` is.

* **Identity.** Established by its first accepted snapshot, with an id that never changes (B3: the role's name, or
  ``<workstream>-<role>`` when that is taken). Its steward is the named workstream whose run established it (B2).
* **Where.** A directory below the project root, never containing ``.baton``, never overlapping another bundle (B1).
* **Retention.** Each accepted version is kept reachable by ``refs/baton/bundles/<id>/v<n>`` (B7); Baton never pushes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import gitops
from .packet import EngineError

REF_PREFIX = "refs/baton/bundles"


def norm(path: str) -> str:
    """A bundle directory in POSIX form relative to the project root, without a trailing slash."""
    return path.replace("\\", "/").strip().strip("/")


def path_problem(path: str | None) -> str | None:
    """Why ``path`` cannot be a bundle (B1), or None."""
    p = norm(path or "")
    if p in ("", "."):
        return "a bundle is a directory below the project root, not the root itself"
    parts = p.split("/")
    if parts[0] in (".git", ".baton") or ".baton" in parts:
        return f"a bundle may not be or contain {parts[0] if parts[0] in ('.git', '.baton') else '.baton'}"
    return None


def overlaps(a: str, b: str) -> bool:
    a, b = norm(a), norm(b)
    return a == b or a.startswith(b + "/") or b.startswith(a + "/")


def inside(path: str, bundle_path: str) -> bool:
    """Whether a file ``path`` lies inside the bundle directory."""
    return norm(path).startswith(norm(bundle_path) + "/")


# ---------------------------------------------------------------------------
# Git: the tree of a directory, its uncommitted changes, and refs
# ---------------------------------------------------------------------------


def _git(root: Path, *args: str) -> Any:
    return gitops.git(root, *args, check=False)


def head(root: Path) -> str | None:
    if not gitops.is_repo(root):
        return None
    return _git(root, "rev-parse", "--verify", "-q", "HEAD").stdout.strip() or None


def tree_at(root: Path, rev: str | None, path: str) -> str | None:
    """The git tree hash of directory ``path`` (relative to the project root) at ``rev``; None when it has none."""
    if not rev:
        return None
    proc = _git(root, "rev-parse", "--verify", "-q", f"{rev}:./{norm(path)}")
    sha = proc.stdout.strip()
    if proc.returncode != 0 or not sha:
        return None
    return sha if _git(root, "cat-file", "-t", sha).stdout.strip() == "tree" else None


def uncommitted(root: Path, path: str) -> list[str]:
    """Paths under the bundle directory that differ from HEAD (changed, staged or untracked; ignored files are not)."""
    if not gitops.is_repo(root):
        return []
    raw = _git(root, "status", "--porcelain=v1", "-z", "--untracked-files=all", "--", f"./{norm(path)}").stdout
    out, entries, i = [], raw.split("\0"), 0
    while i < len(entries):
        e = entries[i]
        i += 1
        if len(e) < 4:
            continue
        out.append(e[3:])
        if "R" in e[:2] or "C" in e[:2]:
            i += 1
    return out


def ref_name(bundle: str, version: int) -> str:
    return f"{REF_PREFIX}/{bundle}/v{version}"


def write_ref(root: Path, name: str, commit: str) -> None:
    gitops.git(root, "update-ref", name, commit)


# ---------------------------------------------------------------------------
# The register, derived from the logs
# ---------------------------------------------------------------------------


@dataclass
class Bundle:
    id: str
    path: str
    role: str
    steward: str  # a workstream id
    established: dict[str, Any]
    versions: list[dict[str, Any]] = field(default_factory=list)  # oldest first: {version, tree, commit, run, step, at, ...}

    @property
    def accepted(self) -> dict[str, Any] | None:
        return self.versions[-1] if self.versions else None


def register(store: Any) -> dict[str, Bundle]:
    """Every bundle of the project by id, with its versions in order."""
    found: list[tuple[tuple[str, str, int], str, Any]] = []
    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except Exception:  # expected: an unreadable run log holds no bundle here; its own commands report it
            continue
        for e in events:
            if e.type in ("bundle_established", "bundle_accepted", "records_accepted"):
                found.append(((e.ts, rid, e.seq), rid, e))
    found.sort(key=lambda x: x[0])
    out: dict[str, Bundle] = {}
    for _, rid, e in found:
        d = e.data
        if e.type == "records_accepted":  # a deferred bundle's checked version (§10.4; Decision 0230)
            for m in d.get("members") or []:
                if m.get("kept") != "changed" or not m.get("tree") or not m.get("bundle"):
                    continue
                if m.get("established"):
                    out.setdefault(m["bundle"], Bundle(m["bundle"], m["path"], m["role"], m["established"]["steward"],
                                                       {"bundle": m["bundle"], "path": m["path"], "role": m["role"],
                                                        "steward": m["established"]["steward"], "run": rid, "at": e.ts}))
                b = out.get(m["bundle"])
                if b is not None:
                    b.versions.append({"version": len(b.versions) + 1, "tree": m["tree"], "commit": m["commit"], "run": rid,
                                       "step": e.step_path, "at": e.ts, "role": m.get("role"), **({"format": m["format"]} if m.get("format") else {})})
        elif e.type == "bundle_established":
            out.setdefault(d["bundle"], Bundle(d["bundle"], d["path"], d["role"], d["steward"], {**d, "run": rid, "at": e.ts}))
        elif d.get("bundle") in out:
            b = out[d["bundle"]]
            b.versions.append({"version": len(b.versions) + 1, "tree": d["tree"], "commit": d["commit"], "run": rid,
                               "step": e.step_path, "at": e.ts, "role": d.get("role"),
                               **({"source": d["source"]} if d.get("source") else {}),
                               **({"format": d["format"]} if d.get("format") else {})})
    return out


def by_path(reg: dict[str, Bundle], path: str) -> Bundle | None:
    p = norm(path)
    return next((b for b in reg.values() if norm(b.path) == p), None)


def overlapping(reg: dict[str, Bundle], path: str) -> Bundle | None:
    """A registered bundle at another path that overlaps ``path`` (B1)."""
    p = norm(path)
    return next((b for b in reg.values() if norm(b.path) != p and overlaps(b.path, p)), None)


def new_id(reg: dict[str, Bundle], role: str, workstream: str) -> str:
    """B3: the role's name, or ``<workstream>-<role>`` when that is taken (then numbered, should that be taken too)."""
    if role not in reg:
        return role
    base = f"{workstream}-{role}"
    cand, n = base, 2
    while cand in reg:
        cand, n = f"{base}-{n}", n + 1
    return cand


def state(root: Path, b: Bundle) -> str:
    """The living directory against the accepted tree: ``unchanged``, ``edited`` (committed or not) or ``deleted``."""
    acc = b.accepted
    if not (root / b.path).is_dir():
        return "deleted"
    if acc is None:
        return "edited"
    if uncommitted(root, b.path) or tree_at(root, head(root), b.path) != acc["tree"]:
        return "edited"
    return "unchanged"


def listing(store: Any, names: dict[str, str] | None = None) -> list[dict[str, Any]]:
    """``bundles()``: each bundle, its steward by name, its versions and the living directory's state (§13.1)."""
    root = Path(store.root)
    out = []
    for b in sorted(register(store).values(), key=lambda x: x.id):
        acc = b.accepted
        sid = steward(store, b)
        steward_out: dict[str, Any] = {"workstream": sid}
        if names and sid in names:
            steward_out["name"] = names[sid]
        out.append({
            "id": b.id, "path": b.path, "role": b.role, "steward": steward_out, "versions": len(b.versions),
            "accepted": ({k: acc[k] for k in ("version", "tree", "commit", "run", "step", "at", "format") if k in acc} if acc else None),
            "state": state(root, b),
        })
    return out


def check_paths(reg: dict[str, Bundle], targets: dict[str, str], who: str) -> None:
    """Refuse bundle directories that are the root, contain ``.baton``, or overlap another bundle (B1)."""
    for role, path in targets.items():
        why = path_problem(path)
        if why:
            raise EngineError("bundle.path", f"{who} would keep its {role} at {path or '.'}: {why}; give it a directory of its own (`--path`)")
        other = overlapping(reg, path)
        if other is not None:
            raise EngineError("bundle.overlap", f"{who} would keep its {role} at {path}, which overlaps the bundle {other.id} at {other.path}; "
                                                "bundles never nest or overlap")


# ---------------------------------------------------------------------------
# Reading a pinned version (§8.6): from git objects, never the working tree
# ---------------------------------------------------------------------------


def has_object(root: Path, sha: str) -> bool:
    return _git(root, "cat-file", "-e", sha).returncode == 0


def blob_in(root: Path, tree: str, file: str) -> str | None:
    """The blob of ``file`` in ``tree``, or None."""
    proc = _git(root, "rev-parse", "--verify", "-q", f"{tree}:{file}")
    sha = proc.stdout.strip()
    if proc.returncode != 0 or not sha or _git(root, "cat-file", "-t", sha).stdout.strip() != "blob":
        return None
    return sha


def read_blob(root: Path, sha: str) -> bytes:
    import subprocess

    return subprocess.run([*gitops.GIT, "-C", str(root), "cat-file", "blob", sha], capture_output=True, check=True).stdout


def read_tree(root: Path, tree: str) -> dict[str, bytes]:
    """Every file of ``tree`` (relative path -> bytes), read from git's objects, which git addresses by hash: what is
    read is exactly what was accepted. Submodules are left out."""
    import subprocess

    listing = _git(root, "ls-tree", "-r", "-z", "--full-tree", tree).stdout
    entries = []
    for line in filter(None, listing.split("\0")):
        meta, path = line.split("\t", 1)
        _mode, kind, sha = meta.split()
        if kind == "blob":
            entries.append((path, sha))
    if not entries:
        return {}
    proc = subprocess.run([*gitops.GIT, "-C", str(root), "cat-file", "--batch"], input="".join(f"{s}\n" for _, s in entries).encode(),
                          capture_output=True, check=True)
    out, data, pos = {}, proc.stdout, 0
    for path, _sha in entries:
        header_end = data.index(b"\n", pos)
        size = int(data[pos:header_end].split()[2])
        start = header_end + 1
        out[path] = data[start:start + size]
        pos = start + size + 1
    return out


def find(reg: dict[str, Bundle], raw: str) -> tuple[Bundle | None, int | None]:
    """A bundle named by id or path, optionally ``@<version>``: ``(bundle, version or None for the latest)``."""
    name, _, ver = raw.strip().partition("@")
    b = reg.get(name) or by_path(reg, name)
    if not ver:
        return b, None
    return b, int(ver) if ver.isdigit() else -1


def pin(b: Bundle, version: int | None, file: str | None, root: Path) -> dict[str, Any]:
    """What a binding records (§8.6): the bundle, the version, exactly which tree and commit, and for one file its blob
    and sha256. ``EngineError`` when that version or file does not exist."""
    import hashlib

    if not b.versions:
        raise EngineError("bind.bundle_no_version", f"bundle {b.id} has no accepted version yet")
    n = len(b.versions) if version is None else version
    if not 1 <= n <= len(b.versions):
        raise EngineError("bind.bundle_version", f"bundle {b.id} has versions 1 to {len(b.versions)}, not {version}")
    v = b.versions[n - 1]
    out: dict[str, Any] = {"id": b.id, "path": b.path, "version": n, "tree": v["tree"], "commit": v["commit"]}
    if file:
        blob = blob_in(root, v["tree"], file)
        if blob is None:
            raise EngineError("bind.bundle_file", f"bundle {b.id} version {n} has no file {file}")
        out.update(file=file, blob=blob, sha256=hashlib.sha256(read_blob(root, blob)).hexdigest())
    return out


# ---------------------------------------------------------------------------
# Retrievable elsewhere (B7): Baton never pushes; it says when a remote lacks a ref
# ---------------------------------------------------------------------------

PUSH_REFSPEC = "refs/baton/*:refs/baton/*"


def local_refs(root: Path) -> dict[str, str]:
    """``refs/baton/...`` (bundle versions and recovered edits) -> commit."""
    if not gitops.is_repo(root):
        return {}
    out = {}
    for line in _git(root, "for-each-ref", "--format=%(refname) %(objectname)", "refs/baton/").stdout.splitlines():
        name, _, sha = line.partition(" ")
        out[name] = sha
    return out


def unpushed(root: Path, timeout: float = 15.0) -> dict[str, Any] | None:
    """``{remote, refs}``: the Baton refs the repository's remote lacks (its first remote, ``origin`` when there is one),
    or None when there are no Baton refs or no remote. ``refs`` is None when the remote could not be asked."""
    import os
    import subprocess

    mine = local_refs(root)
    remotes = _git(root, "remote").stdout.split() if mine else []
    if not remotes:
        return None
    remote = "origin" if "origin" in remotes else remotes[0]
    try:
        proc = subprocess.run([*gitops.GIT, "-C", str(root), "ls-remote", "--refs", remote, "refs/baton/*"], capture_output=True, text=True,
                              timeout=timeout, env={**os.environ, "GIT_TERMINAL_PROMPT": "0"}, check=False)
    except subprocess.TimeoutExpired:  # expected: an unreachable remote; the caller says it could not check
        return {"remote": remote, "refs": None}
    if proc.returncode != 0:
        return {"remote": remote, "refs": None}
    theirs = {}
    for line in proc.stdout.splitlines():
        sha, _, name = line.partition("\t")
        theirs[name] = sha
    missing = sorted(n for n, sha in mine.items() if theirs.get(n) != sha)
    return {"remote": remote, "refs": missing} if missing else None


def unpushed_message(u: dict[str, Any]) -> str:
    if u["refs"] is None:
        return (f"could not ask {u['remote']} whether it holds the accepted bundle versions; to keep them retrievable on another machine, "
                f"push them: git push {u['remote']} '{PUSH_REFSPEC}'")
    shown = ", ".join(u["refs"][:5]) + (f" and {len(u['refs']) - 5} more" if len(u["refs"]) > 5 else "")
    return (f"{u['remote']} lacks {len(u['refs'])} accepted bundle version or recovery ref(s) ({shown}); another machine can't retrieve "
            f"them until they are pushed: git push {u['remote']} '{PUSH_REFSPEC}'")


# ---------------------------------------------------------------------------
# Edits against the accepted tree, recovery refs and restoring (§8.9; Decisions 0210 Q5, 0212 B4, B5)
# ---------------------------------------------------------------------------

RECOVERY_PREFIX = "refs/baton/recovery"


def drift(root: Path, b: Bundle) -> dict[str, str | None]:
    """Each file under the bundle that differs from its accepted version in the working tree (committed or not):
    path -> the git blob of its current bytes (written to git's objects, so it can be put back), or None if deleted."""
    acc = b.accepted
    if acc is None or not gitops.is_repo(root):
        return {}
    d = f"./{norm(b.path)}"
    changed = set(_git(root, "diff", "--relative", "--name-only", "--no-renames", "-z", acc["commit"], "--", d).stdout.split("\0"))
    changed |= set(_git(root, "ls-files", "--others", "--exclude-standard", "-z", "--", d).stdout.split("\0"))
    out: dict[str, str | None] = {}
    for p in sorted(x for x in changed if x):
        f = root / p
        out[p] = _git(root, "hash-object", "-w", "--", p).stdout.strip() if f.is_file() else None
    return out


def save_recovery(root: Path, ref: str, b: Bundle, message: str) -> str | None:
    """Preserve the bundle's working state as a commit on ``ref`` (its parent the accepted commit), without touching the
    branch, the index or the working tree. Returns the commit, or None when nothing differs."""
    import os
    import subprocess
    import tempfile

    acc = b.accepted
    if acc is None or not drift(root, b):
        return None
    with tempfile.TemporaryDirectory() as tmp:
        env = {**os.environ, "GIT_INDEX_FILE": str(Path(tmp) / "index")}

        def run(*args: str) -> str:
            return subprocess.run([*gitops.GIT, "-C", str(root), *args], capture_output=True, text=True, check=True, env=env).stdout.strip()

        run("read-tree", acc["commit"])
        run("add", "-A", "--", f"./{norm(b.path)}")
        tree = run("write-tree")
        commit = run("-c", "user.name=Baton", "-c", "user.email=baton@localhost", "commit-tree", tree, "-p", acc["commit"], "-m", message)
    gitops.git(root, "update-ref", ref, commit)
    return commit


def restore(root: Path, b: Bundle, keep: dict[str, str | None] | None = None) -> list[str]:
    """Put the bundle's files back as accepted, except those in ``keep`` (path -> blob, or None for absent), which are put
    back as they were then. Only the working tree changes. Returns the paths written or removed."""
    acc = b.accepted
    if acc is None:
        return []
    keep = keep or {}
    done = []
    for p in sorted(set(drift(root, b)) | set(keep)):
        f = root / p
        want = keep.get(p) if p in keep else blob_in(root, acc["tree"], p[len(norm(b.path)) + 1:])
        now = _git(root, "hash-object", "--", p).stdout.strip() if f.is_file() else None
        if want == now:
            continue
        if want is None:
            if f.is_file():
                f.unlink()
        else:
            f.parent.mkdir(parents=True, exist_ok=True)
            f.write_bytes(read_blob(root, want))
        done.append(p)
    return done


def recovery_refs(root: Path) -> dict[str, str]:
    return {k: v for k, v in local_refs(root).items() if k.startswith(RECOVERY_PREFIX + "/")}


def handovers(store: Any) -> list[Any]:
    """Every ``bundle_handed_over`` in the project log, oldest first."""
    plog = store.project_log()
    return [e for e in plog.events() if e.type == "bundle_handed_over"] if plog.path.is_file() else []


def steward(store: Any, b: Bundle) -> str:
    """The bundle's steward workstream now: its establishing workstream, or the latest handover's (criterion 6)."""
    last = next((e for e in reversed(handovers(store)) if e.data.get("bundle") == b.id), None)
    return last.data["to"] if last is not None else b.steward


def edited_message(b: Bundle, edited: dict[str, str | None]) -> str:
    shown = ", ".join(list(edited)[:10]) + (f" and {len(edited) - 10} more" if len(edited) > 10 else "")
    return (f"bundle {b.id} ({b.path}/) was changed outside any write grant since version {len(b.versions)} was accepted ({shown}); "
            f"the owner decides first: keep the edits as a new version (`decide <run> bundle:{b.id} accept`) or set them aside "
            f"(`decide <run> bundle:{b.id} set_aside`)")


def holder(store: Any, b: Bundle) -> dict[str, Any] | None:
    """The active run holding the bundle's write grant: ``{run, step, since, seq}``, or None."""
    from .handoff import held_leases

    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except Exception:  # expected: an unreadable run log holds nothing here; its own commands report it
            continue
        for role, ev in held_leases(events).items():
            if ev.data.get("grant") and norm(ev.data.get("path") or "") == norm(b.path):
                return {"run": rid, "step": ev.step_path, "since": ev.ts, "seq": ev.seq, "role": role}
    return None


# ---------------------------------------------------------------------------
# Revocation and recovered edits (criteria 7-9; Decision 0210, Q1 and Q5)
# ---------------------------------------------------------------------------


def _run_events(store: Any) -> list[tuple[str, Any]]:
    out = []
    for rid in store.run_ids():
        try:
            out += [(rid, e) for e in store.run(rid).events()]
        except Exception:  # expected: an unreadable run log contributes nothing; its own commands report it
            continue
    return out


def _project_events(store: Any) -> list[Any]:
    plog = store.project_log()
    return plog.events() if plog.path.is_file() else []


def successor_of(store: Any, b: Bundle) -> dict[str, Any] | None:
    """The latest revocation of the bundle's grant that no later grant has taken over: ``{run, attempt, decision_id}``,
    recorded on the next grant (criterion 8), or None."""
    revoked, taken = [], set()
    for rid, e in _run_events(store):
        if e.type == "grant_revoked" and e.data.get("bundle") == b.id:
            revoked.append((e.ts, {"run": rid, "attempt": e.data.get("attempt"), "decision_id": e.data.get("decision_id")}))
        elif e.type == "role_lease_acquired" and e.data.get("grant") and e.data.get("successor_of"):
            s = e.data["successor_of"]
            taken.add((s.get("run"), s.get("decision_id")))
    for _, r in sorted(revoked, key=lambda x: x[0], reverse=True):
        return None if (r["run"], r["decision_id"]) in taken else r
    return None


def recoveries(store: Any) -> list[dict[str, Any]]:
    """Recovered edits that still wait for the owner: each ``bundle_recovered`` whose ref is still there and has not been
    disposed of (``recovery_disposed`` in the project log). Newest last."""
    root = Path(store.root)
    refs = recovery_refs(root)
    disposed = {e.data.get("ref"): e for e in _project_events(store) if e.type == "recovery_disposed"}
    out: dict[str, dict[str, Any]] = {}
    for rid, e in _run_events(store):
        if e.type != "bundle_recovered":
            continue
        ref = e.data.get("ref")
        if ref not in refs or ref in disposed or refs[ref] != e.data.get("commit"):
            continue
        out[ref] = {"ref": ref, "bundle": e.data.get("bundle"), "run": rid, "step": e.step_path, "attempt": e.attempt,
                    "commit": e.data.get("commit"), "files": e.data.get("files") or [], "cause": e.data.get("cause"), "at": e.ts}
    return sorted(out.values(), key=lambda r: r["at"])


def restore_pending(store: Any, b: Bundle) -> dict[str, Any] | None:
    """A recovery the owner put back into the bundle for its next grant to start from (``recovery_disposed {decision:
    restore}``), until a grant records ``restored_from`` it; its edits are not edits outside a grant meanwhile."""
    restores = [e for e in _project_events(store) if e.type == "recovery_disposed" and e.data.get("decision") == "restore"
                and e.data.get("bundle") == b.id]
    if not restores:
        return None
    last = restores[-1]
    for _, e in _run_events(store):
        if e.type == "role_lease_acquired" and e.data.get("restored_from") == last.data.get("ref") and e.ts >= last.ts:
            return None
    return {"ref": last.data["ref"], "commit": last.data.get("commit"), "decision_id": last.data.get("decision_id")}


def recovered_files(root: Path, b: Bundle, commit: str) -> dict[str, str | None]:
    """The bundle's files as a recovery commit holds them, where they differ from the accepted version: path -> blob, or
    None when the recovery has it deleted."""
    acc = b.accepted
    if acc is None:
        return {}
    d = norm(b.path)
    names = _git(root, "diff", "--relative", "--name-only", "--no-renames", "-z", acc["commit"], commit, "--", f"./{d}").stdout.split("\0")
    out: dict[str, str | None] = {}
    for p in sorted(x for x in names if x):
        line = _git(root, "ls-tree", commit, "--", p).stdout.strip()
        out[p] = line.split()[2] if line else None
    return out


def delete_ref(root: Path, ref: str) -> None:
    gitops.git(root, "update-ref", "-d", ref)
