"""``baton check``: repository consistency, for pre-commit and CI (§13.5).

Needs no network and no worker profiles. Returns every problem as an
``Issue``; the CLI prints one ``ERROR <path>: <message>`` line each and exits
0 only when there are no errors. Checks:

* hash chains, event envelopes and legal state sequences (impossible states),
  for every run log and the project log;
* CAS integrity, and that every blob an event references exists;
* lockfile versus vendored recipes, and each vendored recipe's validation and
  neutrality lint; every run's pinned recipe is vendored with its hash;
* no secrets under ``.baton/`` (sentinels and token patterns; the gitignored
  cache and local profile overrides are skipped);
* ``project.yaml`` and ``communication.md`` present and valid;
* format versions readable by this runtime.

Drift of an active run's published deliverables is a warning (an error with ``--strict``).
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Iterable

from . import redact, versions
from .data import read_text
from .models import Event, Issue
from .packet import PROTOCOL
from .project import BUILTIN_RECIPES, builtin_recipe, COMM_FILE, GITATTRIBUTES_RULE, LOCAL_PROFILES, LOCK_FILE, PROJECT_FILE, load_config
from .recipe import RecipeError, load_recipe
from .store import BATON_DIR, RunLog, Store, StoreError
from .vocab import load as load_vocab

#: Paths under .baton/ that are never committed and so are not scanned for secrets.
UNSCANNED = ("cache", LOCAL_PROFILES)


def referenced_blobs(events: Iterable[Event]) -> set[str]:
    """Every CAS hash a run's events reference."""
    out: set[str] = set()
    for ev in events:
        d = ev.data
        for key in ("inputs_sha256", "result_sha256", "output_sha256", "research_sha256", "baseline_sha256", "answer_sha256"):
            if isinstance(d.get(key), str):
                out.add(d[key])
        if ev.type in ("document_attested", "policy_changed", "workstream_set") and isinstance(d.get("sha256"), str):
            out.add(d["sha256"])
        if ev.type == "project_input_bound":
            out.update(x["sha256"] for x in d.get("documents") or [] if isinstance(x, dict) and isinstance(x.get("sha256"), str))
        arts = d.get("artifacts")
        if isinstance(arts, dict):
            out.update(a["sha256"] for a in arts.values() if isinstance(a, dict) and isinstance(a.get("sha256"), str))
    return out


def run_integrity(store: Store, run_id: str) -> list[Issue]:
    """Chain, state and CAS checks for one run."""
    log = RunLog(store, run_id)
    issues = log.verify()
    events, _ = log.scan()
    issues += log.cas.verify(referenced_blobs(events))
    return issues


def _rel(root: Path, p: Path | str) -> str:
    try:
        return Path(p).resolve().relative_to(root.resolve()).as_posix()
    except ValueError:
        return str(p)


def _relabel(root: Path, issues: list[Issue]) -> list[Issue]:
    out = []
    for i in issues:
        where, sep, line = i.where.rpartition(":") if i.where.rpartition(":")[2].isdigit() else (i.where, "", "")
        out.append(i.model_copy(update={"where": _rel(root, where) + (sep + line if sep else "")}))
    return out


def check(root: Path, *, strict: bool = False, home: Path | None = None) -> list[Issue]:
    """Every problem found; drift of an active run's deliverables is a warning, an error with ``strict``.

    A vendored recipe's program that is not ready on this machine (``home``,
    default ``$BATON_HOME``) is a warning (§5.9): it says what to install or set.
    """
    root = Path(root)
    baton = root / BATON_DIR
    issues: list[Issue] = []
    if not baton.is_dir():
        return [Issue(code="project.missing", where=BATON_DIR, message="not a Baton project (run `baton init`)")]

    # project.yaml and communication.md
    cfg, cfg_issues = load_config(baton / PROJECT_FILE)
    issues += cfg_issues
    comm = baton / COMM_FILE
    if not comm.is_file():
        issues.append(Issue(code="project.no_communication", where=str(comm), message="communication.md is missing (run `baton init`)"))
    elif not read_text(comm).strip():
        issues.append(Issue(code="project.no_communication", where=str(comm), message="communication.md is empty"))

    # line endings: git must store .baton/ byte for byte (§15.1)
    ga = baton / ".gitattributes"
    if not ga.is_file() or GITATTRIBUTES_RULE not in read_text(ga).splitlines():
        issues.append(
            Issue(
                code="project.line_endings",
                where=str(ga),
                message=f"must contain `{GITATTRIBUTES_RULE}` so git never converts line endings in hashed files (run `baton init`)",
            )
        )

    # lockfile and vendored recipes
    lock: dict[str, Any] = {}
    lock_path = baton / LOCK_FILE
    if not lock_path.is_file():
        issues.append(Issue(code="lock.missing", where=str(lock_path), message="baton.lock is missing (run `baton init`)"))
    else:
        try:
            lock = json.loads(read_text(lock_path))
        except json.JSONDecodeError as e:
            issues.append(Issue(code="lock.invalid", where=str(lock_path), message=f"not valid JSON: {e}"))
    if lock:
        issues += _check_lock(baton, lock_path, lock)

    # logs and CAS
    store = Store(root)
    try:
        issues += store.project_log().verify()
        from .store import CAS

        pevents, _ = store.project_log().scan()
        issues += CAS(baton / "project" / "cas").verify(referenced_blobs(pevents))
        recipes = lock.get("recipes", {}) if lock else {}
        all_docs = None  # the project's documents, collected once if any run bound one
        for rid in store.run_ids():
            issues += run_integrity(store, rid)
            events, _ = RunLog(store, rid).scan()
            from .publish import drift

            for x in drift(events, root):
                what = "was deleted" if x["current_sha256"] is None else "was edited"
                issues.append(Issue(code="publish.drift", where=x["path"], severity="error" if strict else "warning",
                                    message=f"{x['artifact']} of {x['step_path']} in run {rid} {what} after publishing (leave it or ingest it: `baton status {rid}`)"))
            from .documents import collect, upstream_changes

            if any(e.type == "project_input_bound" for e in events):
                all_docs = all_docs if all_docs is not None else collect(store)
            for x in upstream_changes(store, rid, events, all_docs):
                what = {"newer_version": f"has a newer version ({x['current_version']})", "edited": "was edited", "deleted": "was deleted"}[x["change"]]
                issues.append(Issue(code="document.upstream_changed", where=x["path"], severity="warning",
                                    message=f"run {rid} bound version {x['bound_version']} of it as {x['role']}; it {what} since "
                                            f"(the run keeps its version; the owner may rebind: `baton status {rid}`)"))
            if events and events[0].type == "run_started":
                ref, sha = events[0].data.get("recipe"), events[0].data.get("recipe_sha256")
                entry = recipes.get(ref)
                if entry is None and ref in BUILTIN_RECIPES:
                    entry = {"sha256": builtin_recipe(ref).sha256}  # the runtime's own (§11.1)
                if entry is None or entry.get("sha256") != sha:
                    issues.append(
                        Issue(code="run.recipe_not_vendored", where=str(RunLog(store, rid).path), message=f"pinned recipe {ref} ({sha}) is not vendored with that hash")
                    )
        from .handoff import check_warnings
        from .store import StoreError

        try:
            for code, where, message in check_warnings(store):  # standing records (§8.9): a merge owed, a run waiting on a lease
                issues.append(Issue(code=code, where=where, severity="warning", message=message))
        except StoreError:  # expected: an unreadable run log is already reported above, by run_integrity
            pass
    finally:
        store.close()

    # project policy (§13.7; Decisions 0151, 0153)
    if cfg is not None:
        issues += _check_policy(root, cfg, strict)


    # programs not ready on this machine (§5.9; 2026-11-tool-steps criterion 6)
    if lock:
        issues += _program_readiness(baton, lock, home)

    # secrets
    issues += _scan_secrets(baton)
    return _relabel(root, issues)


def _program_readiness(baton: Path, lock: dict[str, Any], home: Path | None) -> list[Issue]:
    from . import diag
    from .engine import programs_not_ready
    from .recipe import RecipeError, load_recipe

    home = home if home is not None else diag.home()
    out = []
    for ref in sorted(lock.get("recipes") or {}):
        try:
            loaded = load_recipe(baton / "recipes" / ref)
        except RecipeError:  # expected: a recipe that does not load is reported by the lock check above
            continue
        if not loaded.programs:
            continue
        for t in programs_not_ready(loaded, home):
            out.append(Issue(code="program.not_ready", where=f"{ref}/programs/{t['program']}", severity="warning",
                             message=f"program {t['program']} (for {', '.join(t['steps'])}) is not ready on this machine: {'; '.join(t['reasons'])}"))
    return out


def _check_policy(root: Path, cfg: Any, strict: bool) -> list[Issue]:
    """An unconfirmed or unrecorded policy, and floors that match no vendored recipe or that it does not declare."""
    from . import policy, tailoring
    from .project import Project

    where = f"{BATON_DIR}/{PROJECT_FILE}"
    store = Store(root)
    try:
        try:
            st = policy.current(store.project_log().events(), cfg)
        except StoreError:  # expected: an unreadable project log is reported by the log checks above
            return []
        out: list[Issue] = []
        sev = "error" if strict else "warning"
        if st.state == "edited":
            keys = ", ".join(d["key"] for d in policy.differences(st.recorded, st.file))
            out.append(Issue(code="policy.unconfirmed", where=where, severity=sev,
                             message=f"the policy was edited by hand ({keys}); runs keep the recorded policy until the owner confirms it (`baton policy`)"))
        elif st.state == "unrecorded":
            out.append(Issue(code="policy.unrecorded", where=where, severity=sev,
                             message="the policy (permissions included) is not recorded yet; ask the owner once and record it (`baton policy confirm`)"))
        from . import workstreams

        ws = workstreams.current(store.project_log().events(), cfg)
        if ws.state == "edited":  # a hand edit of the workstreams changes nothing until confirmed (Decision 0208, Q1)
            names = ", ".join(sorted({d["workstream"] for d in workstreams.differences(ws.recorded, ws.file)}))
            out.append(Issue(code="workstreams.unconfirmed", where=where, severity=sev,
                             message=f"the workstreams were edited by hand ({names}); runs keep the recorded ones until the owner "
                                     "confirms it (`baton workstreams`)"))
        proj = Project.over_store(store)
        scales: dict[str, Any] = {}
        try:
            for ref in proj.vendored():
                scales[ref.split("@", 1)[0]] = tailoring.scales(proj.recipe(ref).recipe.complexity)
        except Exception:  # expected: a broken vendored recipe is reported by the lock check above
            return out
        refusals, warnings = policy.floor_problems(st.in_force, lambda rid: scales if rid is None else scales.get(rid), unknown_ok=True)
        out += [Issue(code="policy.floor", where=where, severity="warning", message=m) for m in refusals + warnings]
        return out
    finally:
        store.close()


def _check_lock(baton: Path, lock_path: Path, lock: dict[str, Any]) -> list[Issue]:
    issues: list[Issue] = []
    where = str(lock_path)
    problem = versions.format_problem("lock", lock.get("format"), "baton.lock")
    if problem is not None:
        issues.append(Issue(code=versions.issue_code("lock", problem[0]), where=where, message=problem[1]))
        if problem[0] != "format.needs_migration":
            return issues
    if versions.classify("lock", lock.get("format")) in ("readable", "needs_migration"):
        lock = versions.upcast("lock", lock)
    formats = lock.get("formats") or {}
    for k in ("events", "recipe"):
        problem = versions.format_problem(k, formats.get(k), f"baton.lock's {k} format")
        if problem is not None:
            issues.append(Issue(code=versions.issue_code("lock", problem[0]), where=where, message=problem[1]))
    if formats.get("packet") != PROTOCOL:
        issues.append(Issue(code="lock.unknown_format", where=where, message=f"packet format {formats.get('packet')!r} is not readable by this runtime"))
    for v in lock.get("vocab") or []:
        try:
            load_vocab(v)
        except Exception:
            issues.append(Issue(code="lock.unknown_vocab", where=where, message=f"capability vocabulary {v!r} is not shipped with this runtime"))
    recipes = lock.get("recipes") or {}
    rdir = baton / "recipes"
    on_disk = {p.name for p in rdir.iterdir() if p.is_dir() and not p.name.startswith(".")} if rdir.is_dir() else set()
    for ref in sorted(on_disk - set(recipes)):
        issues.append(Issue(code="lock.unrecorded_recipe", where=str(rdir / ref), message="vendored recipe is not in baton.lock"))
    for ref in sorted(recipes):
        target = rdir / ref
        if ref not in on_disk:
            issues.append(Issue(code="lock.missing_recipe", where=str(target), message=f"{ref} is in baton.lock but not vendored"))
            continue
        try:
            loaded = load_recipe(target)
        except RecipeError as e:
            for i in e.issues:
                if i.severity == "error":
                    issues.append(i.model_copy(update={"where": f"{target}/{i.where}" if i.where else str(target)}))
            continue
        if loaded.recipe.ref != ref:
            issues.append(Issue(code="lock.recipe_ref", where=str(target), message=f"directory {ref} holds {loaded.recipe.ref}"))
        if loaded.sha256 != recipes[ref].get("sha256"):
            issues.append(Issue(code="lock.recipe_hash", where=str(target), message=f"{ref} does not match its baton.lock hash (edited in place?)"))
    return issues


def _scan_secrets(baton: Path) -> list[Issue]:
    issues = []
    for p in sorted(baton.rglob("*")):
        rel = p.relative_to(baton)
        if not p.is_file() or p.is_symlink() or (rel.parts and rel.parts[0] in UNSCANNED):
            continue
        try:
            data = p.read_bytes()
        except OSError:  # expected: a file that vanished while scanning is not there to check (pragma: no cover)
            continue
        names = sorted({h.pattern for h in redact.scan_bytes(data)})
        if names:
            issues.append(Issue(code="secret.found", where=str(p), message=f"possible secret ({', '.join(names)}); remove it and rotate the credential"))
    return issues
