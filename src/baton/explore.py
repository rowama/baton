"""Reading a recipe as a process map (§13.9; Decisions 0216, 0217, 0222).

Turns one recipe package into one JSON description: what it is for, its steps and groups, when each runs, what each
reads and hands on, who can do it, its checks and the owner's decisions, and where every effective value comes from.
The local page draws it. Wording is fixed sentences around the recipe's own titles and declarations (Decision 0222,
item 1), so it can say nothing the recipe does not.

It only reads. No recipe code runs, nothing is installed, and no project file, pin or run changes. Files are read from
the package's own listing, never through a symbolic link. No runtime module imports this one.
"""

from __future__ import annotations

import json
import os
import re
import textwrap
import threading
from pathlib import Path
from typing import Any, Iterable

import yaml

from . import data, refs, tailoring, versions
from .intake import DEFAULT_SCRIPT_TIMEOUT_S
from .models import Artifact, FindingsGate, Group, HumanGate, ProgramVerdictGate, ReviewGate, ScriptGate, Step
from .packet import EngineError
from .recipe import RECIPE_FILE, LoadedRecipe, build_plan, inspect_recipe, package_sha256
from .vocab import Vocabulary

#: A file's text is shown up to this size; a larger one is named with its size.
MAX_TEXT = 1024 * 1024

Node = Step | Group


class ExploreError(Exception):
    """A recipe, or one of its files, cannot be shown: a code and the reason in plain words."""

    def __init__(self, code: str, message: str, problems: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.code, self.message, self.problems = code, message, problems or []


# --------------------------------------------------------------------------
# What can be opened on this machine
# --------------------------------------------------------------------------

_lock = threading.Lock()
_listed: dict[str, tuple[Any, Any]] = {}  # what was listed -> (its files' signature, the rows)


def _signature(root: Path) -> tuple[tuple[str, int, int], ...]:
    """Every file under ``root`` with its time and size: a cheap sign that something changed."""
    out = []
    for folder, dirs, names in os.walk(root, followlinks=False):
        dirs[:] = sorted(d for d in dirs if d != "__pycache__")
        for n in sorted(names):
            p = os.path.join(folder, n)
            try:
                st = os.lstat(p)
            except OSError:  # expected: removed while listing
                continue
            out.append((p, st.st_mtime_ns, st.st_size))
    return tuple(out)


def forget(under: Path) -> None:
    """Drop what is remembered of packages below a folder that is being removed."""
    with _lock:
        for key in [k for k in _listed if k.partition(":")[2].startswith(f"{under}{os.sep}")]:
            del _listed[key]


def _cached(key: str, sig: Any, make: Any) -> Any:
    with _lock:
        hit = _listed.get(key)
        if hit is not None and hit[0] == sig:
            return hit[1]
    got = make()
    with _lock:
        _listed[key] = (sig, got)
    return got


def _recipe_file(root: Path) -> dict[str, Any] | None:
    """A package's ``recipe.yaml``, for a listing: enough to name it, without checking the whole package."""
    f = root / RECIPE_FILE
    try:
        st = f.stat()
        raw = _cached(f"file:{f}", (st.st_mtime_ns, st.st_size), lambda: data.load_yaml(f))
    except (OSError, data.YamlError, UnicodeDecodeError):  # expected: missing or damaged; the caller says so
        return None
    return raw if isinstance(raw, dict) else None


def _row(rid: Any, version: Any, raw: dict[str, Any]) -> dict[str, Any]:
    row: dict[str, Any] = {"recipe": f"{rid}@{version}", "id": str(rid), "version": version,
                           "description": raw["description"] if isinstance(raw.get("description"), str) else ""}
    if isinstance(raw.get("retired"), dict):
        row["retired"] = str(raw["retired"].get("replaced_by"))
    return row


def catalog_roots() -> dict[str, tuple[Path, dict[str, Any]]]:
    """The recipes shipped with Baton: ref -> (folder, listing row), the highest version of each id, as
    ``project.catalog`` has them. It reads only each ``recipe.yaml``: checking them all takes seconds."""
    from . import project

    root, best = project.catalog_dir(), {}
    for d in sorted(root.iterdir()) if root.is_dir() else []:
        raw = _recipe_file(d)
        if raw is None or not isinstance(raw.get("version"), int):
            continue
        if raw.get("id") not in best or raw["version"] > best[raw["id"]][1]["version"]:
            best[raw.get("id")] = (d, _row(raw.get("id"), raw["version"], raw))
    return {row["recipe"]: (d, row) for d, row in best.values()}


def _vendored(project_root: Path) -> tuple[Path, dict[str, Any]]:
    from .project import BATON_DIR, LOCK_FILE, read_lock

    baton = Path(project_root) / BATON_DIR
    return baton / "recipes", read_lock(baton / LOCK_FILE).get("recipes") or {}


def vendored_roots(project_root: Path, only: str | None = None) -> dict[str, tuple[Path, dict[str, Any]]]:
    """A project's own copies (or ``only`` one), as its lockfile names them. Read from its files; the project is not
    opened, so nothing in it changes."""
    from .project import _ref_key

    base, entries = _vendored(project_root)
    return {ref: (base / ref, _vendored_row(ref, base / ref, entries[ref]))
            for ref in sorted(entries, key=_ref_key) if only is None or ref == only}


def _vendored_row(ref: str, root: Path, entry: dict[str, Any]) -> dict[str, Any]:
    rid, _, version = ref.partition("@")
    row = _row(rid, int(version) if version.isdigit() else version, {})
    if not (root / RECIPE_FILE).is_file():
        return {**row, "problem": "This project's copy is missing from its folder."}
    raw = _recipe_file(root)
    if raw is None:
        return {**row, "problem": "This project's copy cannot be read: its recipe.yaml is damaged."}
    row = _row(rid, row["version"], raw)
    if _cached(f"hash:{root}", _signature(root), lambda: package_sha256(root)) != entry.get("sha256"):
        row["problem"] = "This project's copy was changed after it was added, so Baton will not run it."
    return row


# --------------------------------------------------------------------------
# Files
# --------------------------------------------------------------------------


def package_files(root: Path, links: tuple[str, ...] = ()) -> list[dict[str, Any]]:
    """The package's files by relative path. A symbolic link is listed and never followed; ``links`` are those left out
    of a copy read from GitHub."""
    out: list[dict[str, Any]] = [{"path": p, "link": True} for p in links]
    for folder, dirs, names in os.walk(root, followlinks=False):
        here = Path(folder)
        linked = [d for d in dirs if (here / d).is_symlink()]
        dirs[:] = sorted(d for d in dirs if d != "__pycache__" and d not in linked)
        for n in sorted([*names, *linked]):
            p = here / n
            row: dict[str, Any] = {"path": p.relative_to(root).as_posix()}
            if p.is_symlink():
                row["link"] = True
            elif p.is_file():
                row["size"] = p.stat().st_size
            else:  # a socket or device is nothing a recipe holds
                continue
            out.append(row)
    return sorted(out, key=lambda r: r["path"])


def read_file(root: Path, rel: str, links: tuple[str, ...] = ()) -> dict[str, Any]:
    """One file of the package as text, by its name in ``package_files``; or one of Baton's own formats (``baton:…``)."""
    if rel.startswith("baton:"):
        schema = versions.runtime_schema(rel)
        if schema is None:
            raise ExploreError("explore.no_file", f"Baton has no format called {rel}.")
        return {"path": rel, "text": json.dumps(schema, indent=2, ensure_ascii=False), "owner": "baton"}
    row = next((f for f in package_files(root, links) if f["path"] == rel), None)
    if row is None:
        raise ExploreError("explore.no_file", f"This recipe has no file called {rel}.")
    if row.get("link"):
        return {**row, "note": "This is a link to another file. The explorer opens only files held in the recipe itself."}
    if row["size"] > MAX_TEXT:
        return {**row, "note": f"This file is too large to show ({row['size']:,} bytes)."}
    try:
        raw = (root / rel).read_bytes()
    except OSError:  # expected: removed while open; the note says so
        return {**row, "note": "This file could not be read."}
    try:
        if b"\0" in raw:
            raise UnicodeDecodeError("utf-8", raw, 0, 1, "binary")
        return {**row, "text": raw.decode("utf-8")}
    except UnicodeDecodeError:  # expected: a picture or other binary; the note says so
        return {**row, "note": f"This file is not text ({row['size']:,} bytes)."}


# --------------------------------------------------------------------------
# Wording: fixed sentences around the recipe's own words
# --------------------------------------------------------------------------


def _or(items: Iterable[str]) -> str:
    xs = [str(x) for x in items]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " or " + xs[-1]


def _and(items: Iterable[str]) -> str:
    xs = [str(x) for x in items]
    return xs[0] if len(xs) == 1 else ", ".join(xs[:-1]) + " and " + xs[-1]


def _ref(raw: str) -> refs.Ref | None:
    """A parsed reference, or None: a damaged recipe is shown with its problems, so a bad one must not stop it."""
    try:
        return refs.parse(raw)
    except refs.RefSyntaxError:  # expected: the loader has already listed it among the problems
        return None


def words(name: str) -> str:
    return str(name).replace("_", " ")


def place_words(template: str) -> str:
    """A path template for a reader: ``guides/{{ run.slug }}.md`` -> ``guides/<name of the work>.md``."""
    def fill(m: re.Match[str]) -> str:
        name = m.group(1)
        if name == "run.slug":
            return "<name of the work>"
        if name.startswith("paths."):
            return f"<your {words(name[6:])} folder>"
        return f"<{words(name.rsplit('.', 1)[-1])}>"
    return re.sub(r"\{\{\s*([^}]*?)\s*\}\}", fill, template)


def rating_words(applies_to: Any) -> str:
    """``approach is standard or complex, or software is engineered``; ``the rating is major`` on a single scale. Any one
    axis is enough (``tailoring.applies``)."""
    cond = tailoring.conditions(applies_to) or {}
    return ", or ".join(f"{'the rating' if a == tailoring.LEVEL_AXIS else words(a)} is {_or(v)}" for a, v in cond.items())


class _Describer:
    def __init__(self, loaded: LoadedRecipe, problems: list[dict[str, str]], links: tuple[str, ...] = ()) -> None:
        self.loaded, self.recipe, self.root = loaded, loaded.recipe, Path(loaded.root)
        self.problems = problems
        self.vocab: Vocabulary = loaded.vocab
        self.files = package_files(self.root, links)
        self.paths = {f["path"] for f in self.files}
        self.nodes: dict[str, Node] = {}
        self.where: dict[str, str] = {}  # step id -> its path (`shape/audit`)
        self.parent: dict[str, Group | None] = {}
        self._index(self.recipe.steps, "", None)
        self.missing: dict[str, dict[str, Any]] = {}
        self.source = _Source(self.root)

    def _index(self, nodes: list[Any], prefix: str, parent: Group | None) -> None:
        for n in nodes:
            self.nodes[n.id], self.where[n.id], self.parent[n.id] = n, prefix + n.id, parent
            if isinstance(n, Group):
                self._index(n.steps, f"{prefix}{n.id}/", n)

    def title(self, sid: str | None) -> str:
        n = self.nodes.get(sid or "")
        return (n.title or words(n.id)) if n is not None else str(sid)

    def q(self, sid: str | None) -> str:
        return f"“{self.title(sid)}”"

    # -- when a step runs --------------------------------------------------

    def when(self, n: Any) -> list[dict[str, Any]]:
        out: list[dict[str, Any]] = []
        if getattr(n, "applies_to", None) is not None:
            out.append({"kind": "rating", "ratings": tailoring.conditions(n.applies_to), "text": f"Only when {rating_words(n.applies_to)}"})
        if getattr(n, "only_if", None):
            ref = _ref(n.only_if)
            what = f"“{words('.'.join(ref.path))}”" if ref is not None and ref.path else "something"
            out.append({"kind": "answer", "step": self.where.get((ref.step if ref else None) or ""), "ref": n.only_if,
                        "text": f"Only if {what} is given in the result of {self.q(ref.step)}" if ref is not None else f"Only if {n.only_if}"})
        if getattr(n, "when_unbound", None):
            out.append({"kind": "project", "roles": n.when_unbound,
                        "text": f"Only if the project has no {_or(words(r) for r in n.when_unbound)} document yet"})
        if getattr(n, "for_", None):
            out.append({"kind": "project", "roles": n.for_, "text": f"Only if this work keeps {_or(words(r) for r in n.for_)} as a record"})
        return out

    # -- what a step reads -------------------------------------------------

    def origin(self, raw: str) -> dict[str, Any]:
        """Where an input comes from: in words, with the step or file to go to, and who supplies it."""
        ref = _ref(raw)
        if ref is None:
            return {"text": f"{raw} (Baton does not know this reference)", "supplied_by": "unknown"}
        k, s = ref.kind, ref.step
        part = f" ({words('.'.join(ref.path))})" if ref.path else ""
        step = {"step": self.where[s]} if s in self.where else {}
        by_step = {
            "step_output": f"The result of {self.q(s)}{part}",
            "step_artifact": f"The {words(ref.name or '')} from {self.q(s)}",
            "group_outputs": f"Everything {self.q(s)} produced",
            "step_approvals": f"What you said when approving {self.q(s)}",
            "step_answers": f"Your answers to questions from {self.q(s)}",
            "sibling_output": f"The result of {self.q(s)}{part}, from this round",
            "sibling_artifact": f"The {words(ref.name or '')} from {self.q(s)}, from this round",
            "previous_step_output": f"The result of {self.q(s)}{part}, from the round before",
            "previous_step_artifact": f"The {words(ref.name or '')} from {self.q(s)}, from the round before",
            "human_revision": f"Your changes to {self.q(s)}",
        }
        if k in by_step:
            return {"text": by_step[k], "supplied_by": "step", **step}
        if k == "run_input":
            return {"text": f"Given when the work starts: {words(ref.name or '')}", "supplied_by": "run", "input": ref.name}
        if k == "item":
            return {"text": f"The item this repeat is for{part}", "supplied_by": "step"}
        if k == "previous_findings":
            return {"text": "What the round before was sent back for", "supplied_by": "step"}
        if k == "static":
            return {"text": "A file in the recipe", "supplied_by": "recipe", "file": f"static/{ref.name}"}
        if k == "project":
            role = self.recipe.role(ref.name or "")
            return {"text": f"A document from your project: {words(ref.name or '')}" + (f". {role.description}" if role else ""),
                    "supplied_by": "project"}
        other = {"human": ("run", f"Your decision on {words(ref.name or '')}"),
                 "research": ("project", "What was found out about the project when it was brought in"),
                 "platform": ("baton", "What Baton knows about this computer"),
                 "policy": ("project", "The project's own rules"),
                 "summary": ("project", "Where the project stands"),
                 "catalog": ("baton", "The quick-run guides Baton can use" if ref.name == "guides" else "The recipes Baton can use")}
        by, text = other.get(k, ("unknown", raw))
        return {"text": text, "supplied_by": by}

    # -- files -------------------------------------------------------------

    def file(self, rel: str, what: str) -> dict[str, Any]:
        row: dict[str, Any] = {"path": rel, "what": what}
        if rel.startswith("baton:"):
            return {**row, "owner": "baton", "text": "Baton's own format, not part of the recipe"}
        if rel not in self.paths:
            row["missing"] = True
            self.missing[rel] = {"path": rel, "missing": True}
        return row

    def step_files(self, n: Step) -> list[dict[str, Any]]:
        out = []
        if n.prompt:
            out.append(self.file(n.prompt, "Instructions"))
        if n.doc_template:
            out.append(self.file(n.doc_template, "Document template"))
        if n.output_schema:
            out.append(self.file(n.output_schema, "Form of the result"))
        if n.interaction:
            out.append(self.file(n.interaction.hints, "How its questions are shown"))
        if n.program:
            base = f"programs/{n.program}/"
            mine = sorted(p for p in self.paths if p.startswith(base))
            if f"{base}program.yaml" not in mine:
                mine.insert(0, f"{base}program.yaml")
            out += [self.file(p, "What the program is" if p.endswith("/program.yaml") else "Program file") for p in mine]
        for i in n.inputs:
            if i.from_.startswith("static."):
                out.append(self.file("static/" + i.from_[len("static."):], "Read as " + words(i.name)))
        for g in n.gates:
            if isinstance(g, ReviewGate):
                out.append(self.file(g.rubric, "What the reviewer checks"))
            if isinstance(g, HumanGate) and g.interaction:
                out.append(self.file(g.interaction.hints, "How its question is shown"))
            if isinstance(g, ProgramVerdictGate) and g.rubric:
                out.append(self.file(g.rubric, "What the reviewer checks"))
        seen: set[str] = set()
        return [f for f in out if not (f["path"] in seen or seen.add(f["path"]))]  # type: ignore[func-returns-value]

    # -- who, checks -------------------------------------------------------

    def who(self, n: Step) -> dict[str, Any]:
        if n.program:
            p = self.loaded.programs.get(n.program)
            out: dict[str, Any] = {"kind": "program", "text": f"A program that comes with the recipe: {words(n.program)}"}
            if p is not None:
                r = p.spec.reach
                out["detail"] = p.spec.description
                out["touches"] = [f"Your project's files: {'may change them' if r.workspace == 'write' else 'reads them' if r.workspace == 'read' else 'no'}",
                                  f"The network: {'yes' if r.network else 'no'}",
                                  *([f"Secrets: {_and(r.secrets)}"] if r.secrets else [])]
            if n.wait is not None:
                out["wait"] = (f"Waits until the program finds it has happened, for at most {n.wait.until}. Then you are asked"
                               + (", and may go on without it." if n.wait.on_expire == "skip" else "."))
            return out
        req = n.requires
        out = self.needs(req)
        if req is not None and "human_judgment" in req.capabilities:
            out["kind"], out["text"] = "person", "A person"
        else:
            out["kind"], out["text"] = "worker", "An AI helper" + (f" rated {req.tier} or better" if req is not None and req.tier else "")
        out["touches"] = [{"write": "May change your project's files", "read": "Reads your project's files", "none": "Does not see your project's files"}[n.workspace]]
        if n.independence:
            out["independence"] = self.independence(n.independence)
        return out

    def needs(self, req: Any) -> dict[str, Any]:
        if req is None:
            return {"needs": []}
        rows = [{"name": c, "text": self.vocab.capabilities.get(c, c)} for c in req.capabilities]
        ctx = getattr(req, "min_context_tokens", None)
        if ctx:
            rows.append({"name": "min_context_tokens", "text": f"Can take in at least {ctx:,} tokens at once"})
        if getattr(req, "reasoning", None):
            rows.append({"name": "reasoning", "text": f"Asks for {req.reasoning} reasoning: how hard the model thinks before it answers"})
        return {"needs": rows, "tier": req.tier}

    def independence(self, ind: Any) -> str:
        what = {"different_profile": "a different worker", "different_model": "a different model", "different_vendor": "a different provider's model"}[ind.level]
        return f"Must be {what} from the one that did {_and(self.q(s) for s in ind.steps)}"

    def verdict(self, n: Step, g: ProgramVerdictGate) -> dict[str, Any]:
        """A program verdict that blocks: what it covers, what stops the work, who settles what it leaves open (§5.9)."""
        inp = next((i for i in n.inputs if i.name == g.subject), None)
        row: dict[str, Any] = {
            "text": f"The program's verdict on {words(g.subject)} must pass",
            "subject": {"input": g.subject, "from": inp.from_ if inp else None},
            "blocks": "A failed verdict stops the work that depends on this step until the checked work is corrected.",
            "fields": g.selectors(),
            "exception": "You may make an exception for one checked version, with your reason." if g.waivable else "No exceptions: the work must pass.",
        }
        if g.unresolved:
            who = "You settle" if g.resolve_with == "owner" else "A separate reviewer settles"
            row["open_items"] = f"{who} each item the program could not decide before the work goes on."
            if g.resolve_with == "reviewer" and g.reviewer_requires is not None:
                row["reviewer"] = self.needs(g.reviewer_requires)
                row["file"] = g.rubric
        return row

    def checks(self, n: Step) -> list[dict[str, Any]]:
        out = []
        for g in n.gates:
            row: dict[str, Any] = {"type": g.type, "when": self.when(g)}
            if isinstance(g, ScriptGate):
                limit = g.timeout_s or DEFAULT_SCRIPT_TIMEOUT_S
                row |= {"text": "A command must succeed", "command": g.run, "limit": f"{limit} s", "limit_from": "step" if g.timeout_s else "baton"}
            elif isinstance(g, ReviewGate):
                row |= {"text": f"A separate reviewer {self._blocks(g.block_on)}", "reviewer": self.needs(g.reviewer_requires), "file": g.rubric,
                        "severities": g.block_on or []}
                if g.independence:
                    row["independence"] = self.independence(g.independence)
            elif isinstance(g, FindingsGate):
                row |= {"text": f"This review {self._blocks(g.block_on)}", "severities": g.block_on or []}
            elif isinstance(g, ProgramVerdictGate):
                row |= self.verdict(n, g)
            elif isinstance(g, HumanGate):
                row |= {"text": f"You decide: {g.prompt}", "asks": g.prompt, "labels": g.labels.model_dump(exclude_none=True) if g.labels else {}}
                if g.locks is not None:
                    row["locks"] = f"Approving locks these files for the rest of the work: {', '.join(g.lock_globs())}"
            else:
                row |= {"text": "The result must have the declared form" if n.output_schema else "The result must be complete", "file": n.output_schema}
            if g.advisory:
                row["advisory"] = "Reported only. It does not stop the work."
            out.append(row)
        if n.protect is not None:
            fails = not isinstance(n.protect, list) and n.protect.on_violation == "fail"
            out.append({"type": "protected", "when": [], "implicit": True, "globs": n.protect_paths(),
                        "text": f"{'Must not change' if fails else 'Warns if it changes'}: {', '.join(n.protect_paths())}"})
        cx = self.recipe.complexity
        if cx is not None and n.id == cx.triage_step:
            out.append({"type": "human", "when": [], "implicit": True, "asks": "Are these ratings right?", "labels": {}, "text": self.triage_text()})
        return out

    @staticmethod
    def _blocks(severities: list[str] | None) -> str:
        return f"must find nothing {_or(severities)}" if severities else "is recorded, and nothing it finds stops the work"

    def triage_text(self) -> str:
        cx = self.recipe.complexity
        if not tailoring.is_multi(cx):
            return f"You approve the rating, unless it is {cx.levels[0]}"
        guarded = [a for a in cx.axes if tailoring.confirm_lowest(cx, a)]
        low = tailoring.lowest(cx)
        if guarded:
            return ("You approve the ratings, unless every one is the lowest it can be"
                    f" ({_and(f'{words(a)} {low[a]}' for a in guarded)} always asks you)")
        return f"You approve the ratings, unless they are {_and(f'{words(a)} {v}' for a, v in low.items())}"

    # -- one node ----------------------------------------------------------

    def output_rows(self, n: Step) -> list[dict[str, Any]]:
        def row(a: Artifact) -> dict[str, Any]:
            out: dict[str, Any] = {"name": a.name, "media_type": a.media_type, "required": a.required}
            if a.publish is not None:
                out["publish"] = a.publish.to
            return out
        return [row(a) for a in n.artifacts]

    def readers(self, sid: str) -> list[dict[str, str]]:
        out = []
        for other in self.nodes.values():
            for i in getattr(other, "inputs", []):
                ref = _ref(i.from_)
                if ref is not None and ref.step == sid:
                    out.append({"step": self.where[other.id], "input": i.name, "ref": i.from_})
        return out

    def about(self, raw: str) -> dict[str, Any]:
        """What an input is made of, from the form its source declares: its own description, and what it holds."""
        ref = _ref(raw)
        if ref is None:
            return {}
        if ref.kind == "run_input":
            ri = self.recipe.run_inputs
            schema: Any = (self.loaded.schemas.get(ri.schema_) if ri is not None else None) or {}
            return _about((schema.get("properties") or {}).get(ref.name))
        if ref.kind in ("step_artifact", "sibling_artifact", "previous_step_artifact"):
            made = next((a for a in getattr(self.nodes.get(ref.step or ""), "artifacts", []) if a.name == ref.name), None)
            return {"about": f"A document ({made.media_type})"} if made is not None and made.media_type else {}
        if ref.kind not in ("step_output", "sibling_output", "previous_step_output"):
            return {}
        schema = self.loaded.schemas.get(getattr(self.nodes.get(ref.step or ""), "output_schema", None) or "")
        for name in ref.path or ():
            schema = (schema.get("properties") or {}).get(name) if isinstance(schema, dict) else None
        return _about(schema)

    def attempts(self, n: Step) -> dict[str, Any]:
        if n.program is not None:
            return {"value": n.max_attempts or 1, "from": "step" if n.max_attempts else "baton"}
        declared = "defaults" in self.recipe.model_fields_set and "max_attempts" in self.recipe.defaults.model_fields_set
        return {"value": self.recipe.defaults.max_attempts, "from": "recipe" if declared else "baton"}

    def node(self, n: Node) -> dict[str, Any]:
        path = self.where[n.id]
        scope = self.parent[n.id].steps if self.parent[n.id] is not None else self.recipe.steps  # type: ignore[union-attr]
        siblings = {s.id for s in scope}
        out: dict[str, Any] = {
            "id": n.id, "path": path, "title": self.title(n.id), "untitled": not n.title, "when": self.when(n),
            "after": [self.where[d] for d in n.depends_on if d in siblings],
            "readers": self.readers(n.id), "declaration": self.source.step(path),
        }
        if isinstance(n, Group):
            return {**out, "kind": "group", "group": self.group(n), "steps": [self.node(s) for s in n.steps]}
        checks = self.checks(n)
        who = self.who(n)
        out |= {
            "kind": "step", "who": who, "checks": checks, "files": self.step_files(n),
            "inputs": [{"name": i.name, "ref": i.from_, "required": i.required, **self.origin(i.from_), **self.about(i.from_)} for i in n.inputs],
            "result": self.file(n.output_schema, "Form of the result") if n.output_schema else None,
            "outputs": self.output_rows(n), "attempts": self.attempts(n),
            "asks_you": who["kind"] == "person" or any(c["type"] == "human" for c in checks) or n.proposes_runs,
        }
        if n.proposes_runs:
            out["proposes"] = "Suggests further work. You choose what to start."
        return out

    def group(self, g: Group) -> dict[str, Any]:
        out: dict[str, Any] = {"sentences": []}
        if g.foreach:
            o = self.origin(g.foreach)
            ref = _ref(g.foreach)
            of = words(ref.path[-1]) if ref is not None and ref.path else "items"
            src = f" from {self.q(ref.step)}" if ref is not None and ref.step else ""
            pace = "one at a time" if g.concurrency == 1 else f"up to {g.concurrency} at the same time"
            out["each"] = {"ref": g.foreach, "step": o.get("step"), "concurrency": g.concurrency,
                           "concurrency_from": "step" if "concurrency" in g.model_fields_set else "baton"}
            out["sentences"].append(f"Repeats for each of the {of}{src}, {pace}")
        if g.repeat_until:
            try:
                judges = refs.parse_condition(g.repeat_until)
            except refs.RefSyntaxError:  # expected: a damaged recipe is shown with its problems
                judges = []
            back = g.repeat_from or g.steps[0].id
            out["loop"] = {"judges": [self.where.get(j, j) for j in judges], "back_to": self.where.get(back, back), "max": g.max_iterations,
                           "back_from": "step" if g.repeat_from else "baton"}
            out["sentences"].append(f"Goes back to {self.q(back)} until {_and(self.q(j) for j in judges) if judges else g.repeat_until} passes, at most {g.max_iterations} rounds. "
                                    "After the last round you decide what to do")
        return out

    # -- the whole recipe --------------------------------------------------

    def decisions(self) -> list[dict[str, Any]]:
        """Every place the owner decides or a person works, in the recipe's order."""
        out = []

        def visit(rows: list[dict[str, Any]], outer: list[dict[str, Any]]) -> None:
            for r in rows:
                when = [*outer, *r["when"]]
                if r["kind"] == "group":
                    visit(r["steps"], when)
                    continue
                if r["who"]["kind"] == "person":
                    out.append({"step": r["path"], "text": f"A person does this: {r['title']}", "when": when})
                for c in r["checks"]:
                    if c["type"] == "human":
                        out.append({"step": r["path"], "text": c["asks"], "when": [*when, *c["when"]], "note": c["text"] if c.get("implicit") else ""})
                if r.get("proposes"):
                    out.append({"step": r["path"], "text": r["proposes"], "when": when})

        visit(self.rows, [])
        return out

    def outcomes(self) -> list[dict[str, Any]]:
        """What the work leaves in the project: published artifacts and the records it hands on."""
        out = []
        for n in self.nodes.values():
            chain, at = [n], self.parent[n.id]
            while at is not None:
                chain.insert(0, at)
                at = self.parent[at.id]
            when = [w for c in chain for w in self.when(c)]
            out += [{"name": a.name, "place": place_words(a.publish.to), "step": self.where[n.id], "when": when, "required": a.required}
                    for a in getattr(n, "artifacts", []) if a.publish is not None]
            if getattr(n, "workspace", "none") == "write":
                out.append({"name": n.id, "changes": True, "place": "", "step": self.where[n.id], "when": when, "required": True})
        for o in self.recipe.project_outputs:
            ref = o.from_.split(".")
            sid = ref[1] if len(ref) > 1 else ""
            out.append({"name": o.role, "text": o.description, "place": place_words(o.path or ""), "record": True, "step": self.where.get(sid),
                        "when": self.when(self.nodes[sid]) if sid in self.nodes else [], "required": not o.optional})
        return out

    def starting(self) -> list[dict[str, Any]]:
        """What the owner gives at the start, from the recipe's own run-input schema; and the project's documents."""
        out = []
        ri = self.recipe.run_inputs
        if ri is not None:
            schema = self.loaded.schemas.get(ri.schema_) or {}
            need = schema.get("required") or []
            for name, s in (schema.get("properties") or {}).items():
                s = s if isinstance(s, dict) else {}
                out.append({"name": name, "text": s.get("description") or s.get("title") or "", "required": name in need, "supplied_by": "run"})
        out += [{"name": r.role, "text": r.description, "required": r.required and not r.optional, "supplied_by": "project"} for r in self.recipe.project_inputs]
        return sorted(out, key=lambda r: not r["required"])

    def ratings(self) -> dict[str, Any] | None:
        cx = self.recipe.complexity
        if cx is None:
            return None
        multi = tailoring.is_multi(cx)
        triage = self.nodes.get(cx.triage_step)
        form: Any = self.loaded.schemas.get(getattr(triage, "output_schema", None) or "") or {}
        rated = form.get("properties") or {}
        if multi:
            rated = (rated.get("ratings") or {}).get("properties") or {}
        return {"step": self.where.get(cx.triage_step), "single": not multi, "text": self.triage_text(), "file": getattr(triage, "prompt", None),
                "axes": [{"name": a, "label": "Rating" if a == tailoring.LEVEL_AXIS else words(a).capitalize(), "scale": s,
                          "about": _axis_about(rated.get(a)), "brings": {v: self.brings(a, v) for v in s}}
                         for a, s in tailoring.scales(cx).items()]}

    def brings(self, axis: str, value: str) -> list[str]:
        """The parts and checks that name this rating as one they run at."""
        def named(applies_to: Any) -> bool:
            return value in (tailoring.conditions(applies_to) or {}).get(axis, [])

        out = []
        for n in self.nodes.values():
            if named(n.applies_to):
                out.append(self.title(n.id))
            kinds = {"human": "your decision", "review": "a review", "program_verdict": "a program's verdict"}
            out += [f"{kinds.get(g.type, 'a check')} in {self.q(n.id)}" for g in getattr(n, "gates", []) if named(g.applies_to)]
        return out

    def corrections(self) -> list[dict[str, Any]]:
        """Each correction rule in plain words: what it counts, the checks that send work back, where it goes and what
        runs again, and your choices when the limit is reached (§5.4; Decision 0227)."""
        from . import corrections

        out = []
        for c in corrections.describe(self.recipe):
            who = (f"each draft of {self.q(c['subject']['step'])}" if "step" in c["subject"]
                   else f"each item of {self.q(c['subject']['group'])}")
            unit = {"review_round": f"At most {c['limit']} rounds of review for {who}",
                    "gate_failure": f"At most {c['limit']} failed checks for {who}",
                    "owner_send_back": f"You can send {who} back {c['limit']} times",
                    "rejected_case": f"At most {c['limit']} rejected examples for {who}, counted per example"}[c["count"]]
            sends = []
            for k in c["checks"]:
                where = _or(self.q(t["step"]) if "step" in t else f"the start of {self.q(t['group_entry'])}" for t in k["to"])
                again = sorted({self.title(x) for t in k["to"] for x in t["runs_again"]})
                what = {"blocking": "finds a blocking problem", "defect": "finds a defect", "rejected": "is not approved", "failed": "fails"}[k["outcome"]]
                sends.append({"step": self.where.get(k["step"], k["step"]),
                              "text": f"When {self.q(k['step'])} {what}, the work goes back to {where}"
                                      + (f"; {_and(again)} run again" if again else "") + (" (only when that check runs)" if k["conditional"] else "")})
            choice_text = {"stop": "stop"}
            choices = []
            for ch in c["choices"]:
                if ch["choice"] == "extend":
                    q = ch["quantities"]
                    choices.append(("one more" if q == [1] else f"{_or(str(n) for n in q)} more") + (" round" if q == [1] else ""))
                elif ch["choice"] == "waive":
                    choices.append(f"accept the work despite {self.q(ch['step'])}'s check, with your reason")
                elif ch["choice"] == "fresh_guidance":
                    choices.append(f"give new instructions, which starts {ch['rounds']} fresh rounds")
                else:
                    choices.append(choice_text[ch["choice"]])
            out.append({"id": c["id"], "count": c["count"], "limit": c["limit"], "rule": c, "text": unit, "sends": sends,
                        "at_limit": f"When that is used up, you choose: {_or(choices)}"})
        return out

    def describe(self) -> dict[str, Any]:
        r = self.recipe
        self.rows = [self.node(n) for n in r.steps]
        if r.run_inputs is not None:
            self.file(r.run_inputs.schema_, "")
        return {
            "recipe": r.ref, "id": r.id, "version": r.version, "sha256": self.loaded.sha256, "description": r.description or "",
            "scope": r.scope.model_dump(exclude_none=True) if r.scope else None, "retired": r.retired.replaced_by if r.retired else None,
            "runs": not self.problems, "problems": self.problems,
            "starting": self.starting(), "ratings": self.ratings(), "decisions": self.decisions(), "outcomes": self.outcomes(),
            "corrections": self.corrections(),
            "steps": self.rows, "layout": layout(r.steps, tailoring.scales(r.complexity) if r.complexity else None),
            "settings": self.source.settings(), "files": sorted([*self.files, *self.missing.values()], key=lambda f: f["path"]),
        }


_POINTER = re.compile(r"\s*\((?:Decisions?|§)[^()]*\)")  # a note to the recipe's maintainers, not to its reader


def _plain(schema: Any) -> str:
    text = (schema.get("description") or schema.get("title") or "") if isinstance(schema, dict) else ""
    return _POINTER.sub("", text).strip() if isinstance(text, str) else ""


def _about(schema: Any) -> dict[str, Any]:
    """A form's own description, and the names it holds with theirs."""
    if not isinstance(schema, dict):
        return {}
    holds = [{"name": words(k), "text": _plain(v)} for k, v in (schema.get("properties") or {}).items()]
    return {k: v for k, v in (("about", _plain(schema)), ("holds", holds)) if v}


def _axis_about(schema: Any) -> str:
    """What a rating means, in the recipe's words: the description of the rating, then that of its values."""
    if not isinstance(schema, dict):
        return ""
    return "\n".join(t for t in (_plain(schema), _plain((schema.get("properties") or {}).get("value"))) if t)


class _Source:
    """``recipe.yaml`` as written: the exact lines of each step and of each recipe-wide setting."""

    def __init__(self, root: Path) -> None:
        self.lines: list[str] = []
        self._steps: dict[str, dict[str, Any]] = {}
        self._settings: list[dict[str, Any]] = []
        try:
            text = data.read_text(root / RECIPE_FILE)
            doc = yaml.compose(text, Loader=yaml.SafeLoader)
        except (OSError, UnicodeDecodeError, yaml.YAMLError):  # pragma: no cover  # expected: the loader already read this file
            return
        self.lines = text.splitlines()
        if not isinstance(doc, yaml.MappingNode):  # pragma: no cover - as above
            return
        for k, v in doc.value:
            if k.value == "steps":
                self._walk(v, "")
            else:
                self._settings.append({"name": k.value, **self._cut(k.start_mark.line, v.end_mark)})

    def _cut(self, first: int, end: Any) -> dict[str, Any]:
        last = end.line if end.column > 0 else end.line - 1
        # A block ends where the next begins, so drop the blank and comment lines that belong to what follows.
        while last > first and (not self.lines[min(last, len(self.lines) - 1)].strip() or self.lines[min(last, len(self.lines) - 1)].lstrip().startswith("#")
                                or last >= len(self.lines)):
            last -= 1
        return {"file": RECIPE_FILE, "line": first + 1, "last": last + 1, "text": textwrap.dedent("\n".join(self.lines[first:last + 1]))}

    def _walk(self, seq: Any, prefix: str) -> None:
        if not isinstance(seq, yaml.SequenceNode):  # pragma: no cover - the loader refuses it
            return
        for item in seq.value:
            if not isinstance(item, yaml.MappingNode):  # pragma: no cover - as above
                continue
            fields = {k.value: v for k, v in item.value}
            sid = getattr(fields.get("id"), "value", None)
            end = item.end_mark
            if not item.flow_style and end.column > 0:  # the mark sits on the next item's line, past its indentation
                end = yaml.Mark(end.name, end.index, end.line, 0, None, None)
            self._steps[f"{prefix}{sid}"] = self._cut(item.start_mark.line, end)
            if "steps" in fields:
                self._walk(fields["steps"], f"{prefix}{sid}/")

    def step(self, path: str) -> dict[str, Any] | None:
        return self._steps.get(path)

    def settings(self) -> list[dict[str, Any]]:
        return self._settings


# --------------------------------------------------------------------------
# Where each top-level step goes
# --------------------------------------------------------------------------


def layout(nodes: list[Any], scales: dict[str, list[str]] | None = None) -> dict[str, Any]:
    """The trunk (what always runs first), and the lanes after it: sets of steps that share no link (§13.9)."""
    by_id = {n.id: n for n in nodes}

    def always(n: Any) -> bool:
        return n.applies_to is None and n.only_if is None and n.when_unbound is None and n.for_ is None

    deps = {n.id: [d for d in n.depends_on if d in by_id] for n in nodes}
    trunk: list[str] = []
    grew = True
    while grew:
        grew = False
        for n in nodes:
            if n.id not in trunk and always(n) and all(d in trunk for d in deps[n.id]):
                trunk.append(n.id)
                grew = True
    rest = [n.id for n in nodes if n.id not in trunk]
    lane_of = {i: i for i in rest}

    def top(i: str) -> str:
        while lane_of[i] != i:
            i = lane_of[i]
        return i

    for i in rest:
        for d in deps[i]:
            if d in lane_of and top(d) != top(i):
                lane_of[top(i)] = top(d)
    lanes: dict[str, list[str]] = {}
    for i in rest:
        lanes.setdefault(top(i), []).append(i)

    rank: dict[str, int] = {}

    def depth(i: str) -> int:
        if i not in rank:
            rank[i] = 1 + max((depth(d) for d in deps[i]), default=-1)
        return rank[i]

    def rows(ids: list[str]) -> list[list[str]]:
        out: dict[int, list[str]] = {}
        for i in ids:
            out.setdefault(depth(i), []).append(i)
        return [out[k] for k in sorted(out)]

    def label(ids: list[str]) -> str:
        """The ratings under which a lane is entered: those of its steps that can follow the trunk directly."""
        entries = [tailoring.conditions(by_id[i].applies_to) or {} for i in ids if not deps[i] or any(d in trunk for d in deps[i])]
        if not entries or not all(entries):  # one of them needs no rating
            return ""
        either: dict[str, list[str]] = {}
        for a in dict.fromkeys(a for e in entries for a in e):
            seen = {v for e in entries for v in e.get(a, [])}
            either[a] = [v for v in (scales or {}).get(a) or sorted(seen) if v in seen]
        return f"When {rating_words(either)}"

    return {"trunk": rows(trunk), "lanes": [{"label": label(ids) if len(lanes) > 1 else "", "rows": rows(ids)} for ids in lanes.values()]}


# --------------------------------------------------------------------------
# Ratings: what would run
# --------------------------------------------------------------------------


def _about_ratings_only(test: Any, key: str, multi: bool) -> bool:
    """Whether an ``if`` looks at the ratings' values and nothing else, so knowing them settles it."""
    def only(s: Any, names: Iterable[str] | None, inner: Any) -> bool:
        return (isinstance(s, dict) and set(s) <= {"type", "properties", "required"}
                and all((names is None or k in names) and inner(v) for k, v in (s.get("properties") or {}).items())
                and all(names is None or k in names for k in s.get("required") or []))

    def value(s: Any) -> bool:
        return isinstance(s, dict) and set(s) <= {"const", "enum", "type", "not"}

    ratings = (lambda s: only(s, None, lambda axis: only(axis, ["value"], value))) if multi else value
    return bool(isinstance(test, dict) and test.get("properties")) and only(test, [key], ratings)


def ruled_out(schema: Any, cx: Any, ratings: dict[str, str]) -> bool:
    """Whether the rating step's own ``if``/``then`` rules exclude this combination: only a rule that depends on the
    ratings alone counts, so a combination is never called impossible when the recipe could allow it."""
    from jsonschema import Draft202012Validator

    if not isinstance(schema, dict):
        return False
    multi = tailoring.is_multi(cx)
    key = "ratings" if multi else "level"
    given = {key: {a: {"value": v} for a, v in ratings.items()} if multi else ratings[tailoring.LEVEL_AXIS]}
    for rule in [schema, *(r for r in schema.get("allOf") or [] if isinstance(r, dict))]:
        if "if" not in rule or not _about_ratings_only(rule["if"], key, multi):
            continue
        then = rule.get("then" if Draft202012Validator(rule["if"]).is_valid(given) else "else")
        part = (then.get("properties") or {}).get(key) if isinstance(then, dict) else None
        if not isinstance(part, dict) or "$ref" in json.dumps(part):
            continue
        for e in Draft202012Validator(part).iter_errors(given[key]):
            if not multi or (len(e.absolute_path) == 2 and e.absolute_path[1] == "value"):
                return True
    return False


def route(root: Path, chosen: dict[str, str]) -> dict[str, Any]:
    """What would run at the ratings chosen so far, by ``build_plan``: each step and each declared check is ``yes``,
    ``no`` or, while an axis is open, ``maybe``. ``choices`` are the values still possible beside the others chosen."""
    loaded, _ = _inspected(root)
    cx = loaded.recipe.complexity if loaded is not None else None
    if loaded is None or cx is None:
        raise ExploreError("explore.no_ratings", "This recipe has no ratings to choose.")
    scales = tailoring.scales(cx)
    for a, v in chosen.items():
        if v not in scales.get(a, []):
            raise ExploreError("explore.bad_rating", f"This recipe has no rating {words(a)}: {v}.")
    triage = next((n for n in loaded.recipe.steps if n.id == cx.triage_step), None)
    schema = loaded.schemas.get(getattr(triage, "output_schema", None) or "")
    possible = [c for c in (dict(x) for x in tailoring.combinations(cx)) if not ruled_out(schema, cx, c)]
    fits = [c for c in possible if all(c[a] == v for a, v in chosen.items())]
    choices = {a: [v for v in s if any(c[a] == v and all(c[b] == w for b, w in chosen.items() if b != a) for c in possible)] for a, s in scales.items()}
    steps: dict[str, set[bool]] = {}
    checks: dict[str, list[set[bool]]] = {}
    for c in fits:
        plan = build_plan(loaded, ratings=c) if tailoring.is_multi(cx) else build_plan(loaded, level=c[tailoring.LEVEL_AXIS])
        for s in plan.levels[0].steps:
            steps.setdefault(s.path, set()).add(s.included)
            declared = [g for g in s.gates if not g.implicit]
            row = checks.setdefault(s.path, [set() for _ in declared])
            for at, g in zip(row, declared):
                at.add(g.included)

    def say(seen: set[bool]) -> str:
        return "maybe" if len(seen) > 1 else "yes" if True in seen else "no"

    return {"chosen": chosen, "possible": bool(fits), "choices": choices,
            "steps": {p: say(v) for p, v in steps.items()}, "checks": {p: [say(x) for x in v] for p, v in checks.items() if v}}


# --------------------------------------------------------------------------
# Opening a package
# --------------------------------------------------------------------------


def open_package(root: Path, links: tuple[str, ...] = ()) -> dict[str, Any]:
    """The whole description of the package in ``root``, kept until one of its files changes. A recipe Baton would refuse to run is described with its
    problems when its steps can be read (Decision 0222, item 2); otherwise ``ExploreError`` names why not."""
    return _cached(f"map:{root}", _signature(root), lambda: _open(root, links))


def _inspected(root: Path) -> tuple[LoadedRecipe | None, list[Any]]:
    return _cached(f"package:{root}", _signature(root), lambda: inspect_recipe(root))


def _open(root: Path, links: tuple[str, ...]) -> dict[str, Any]:
    loaded, issues = _inspected(root)
    problems = [{"code": i.code, "where": i.where, "message": i.message} for i in issues if i.severity == "error"]
    if loaded is None:
        too_new = any(p["code"] in ("format.unsupported", "vocab.unsupported", "recipe.unknown_key", "gate.unknown_type") for p in problems)
        raise ExploreError("explore.unreadable", "This recipe cannot be shown: " + (
            "it may be written for a different version of Baton." if too_new else "its steps cannot be read."), problems)
    return _Describer(loaded, problems, links).describe()
