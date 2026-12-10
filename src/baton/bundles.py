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
            if e.type in ("bundle_established", "bundle_accepted"):
                found.append(((e.ts, rid, e.seq), rid, e))
    found.sort(key=lambda x: x[0])
    out: dict[str, Bundle] = {}
    for _, rid, e in found:
        d = e.data
        if e.type == "bundle_established":
            out.setdefault(d["bundle"], Bundle(d["bundle"], d["path"], d["role"], d["steward"], {**d, "run": rid, "at": e.ts}))
        elif d.get("bundle") in out:
            b = out[d["bundle"]]
            b.versions.append({"version": len(b.versions) + 1, "tree": d["tree"], "commit": d["commit"], "run": rid,
                               "step": e.step_path, "at": e.ts, "role": d.get("role"),
                               **({"source": d["source"]} if d.get("source") else {})})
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
        steward: dict[str, Any] = {"workstream": b.steward}
        if names and b.steward in names:
            steward["name"] = names[b.steward]
        out.append({
            "id": b.id, "path": b.path, "role": b.role, "steward": steward, "versions": len(b.versions),
            "accepted": ({k: acc[k] for k in ("version", "tree", "commit", "run", "step", "at")} if acc else None),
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
