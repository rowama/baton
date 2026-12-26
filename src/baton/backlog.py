"""The lists of ideas and requirements: the project's, and a body of work's backlog (§10.4, §13.1; Decisions 0249, 0250, 0252).

Each is one CSV file a spreadsheet program opens, which is a project document: a version of it counts once it is
accepted. The project's list needs nothing else; a body of work keeps one when its recipe hands on a ``backlog``
record (:func:`record_of`) and it selected that record, and then its jobs update it too. Four parts:

* **The file.** :func:`parse` reads whatever a spreadsheet program left (with or without a byte order mark, comma,
  semicolon or tab, Windows-1252, extra or reordered columns, blank rows); :func:`dump` writes one exact form.
* **The owner's edits.** :func:`reconcile` compares the living file with the accepted version, says what differs in
  terms of items, and gives the list as it would be accepted. An item never disappears and an id is never reused.
* **The changes.** Each call reads, changes and writes the list under the project lock. The owner's unconfirmed edit
  is never overwritten, accepted or ignored: the call changes nothing and returns ``needs_owner`` with what differs.
  When the file is not free, an addition is recorded in the project log (``backlog_held``) and written later
  (``backlog_written``); :func:`waiting` derives what still waits from the log, for whoever shows it.
* **A job's update.** :func:`update_problems` holds the file a job returns to what its result says it changed.

Baton never ranks, orders, schedules or starts anything from a list (§1.3).
"""

from __future__ import annotations

import csv
import io
import re
from collections.abc import Callable, Iterable
from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path
from typing import Any

from . import data
from .packet import EngineError
from .store import Store

PROJECT = "project"  # the project's own list; refused as a workstream id
ROLE = "backlog"  # the record a recipe hands on to keep a body of work's own list (the backlog kit, §5.9)
MEDIA_TYPE = "text/csv"
FORMAT = 1
COLUMNS = ("id", "item", "kind", "status", "about", "comment", "source", "added", "closed_by", "placed_in")
#: Baton's own bookkeeping: an edit to one of these is put back from the accepted version, and said.
KEPT = ("source", "closed_by", "placed_in")
#: What the owner may change on an item.
OWNERS = ("item", "kind", "status", "about", "comment")
TEXT = ("item", "about", "comment")  # columns whose first character a spreadsheet might run as a formula
KINDS = ("", "requirement")
CLOSED = ("done", "dropped")
TALK = "talk"  # the source of an item the Director worded and the owner confirmed (Decision 0253, item 2)
BOM = b"\xef\xbb\xbf"
csv.field_size_limit(16 * 1024 * 1024)  # an item may be as long as the owner makes it

_FORMULA = re.compile(r"\A'*[=+\-@]")
_QUOTED = re.compile(r"\A'+[=+\-@]")
_NOTE_LABEL = re.compile(r"\A\s*note\s*:\s*", re.IGNORECASE)
_NOTE_HEAD = re.compile(r"^## (\d{4}-\d{2}-\d{2}) (\d{2}:\d{2})[ \t]*$", re.MULTILINE)
_NOTES_INTRO = "Things you asked to have noted, word for word. Edit freely; new notes are added at the end."
_BULLET = re.compile(r"\A\s*[-*•]\s+")


class BadList(EngineError):
    """The file can't be read as a list, or an edit breaks it. ``problems`` says why, in plain words."""

    def __init__(self, problems: list[str], code: str = "backlog.bad_edit"):
        super().__init__(code, "; ".join(problems))
        self.problems = problems


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------


@dataclass
class Table:
    """A list as rows of cells, in the file's own column and row order. Known columns have their own names."""

    header: list[str]
    rows: list[list[str]]

    @classmethod
    def empty(cls, prefix: str = "P") -> Table:
        return cls(list(columns_of(prefix)), [])

    def col(self, name: str) -> int | None:
        return self.header.index(name) if name in self.header else None

    def get(self, row: list[str], name: str) -> str:
        i = self.col(name)
        return row[i] if i is not None else ""

    def set(self, row: list[str], name: str, value: str) -> None:
        i = self.col(name)
        assert i is not None
        row[i] = value

    def items(self) -> list[list[str]]:
        """The rows that are items: an id or words. Any other row (blank, or the owner's own heading) is left alone."""
        return [r for r in self.rows if self.get(r, "id") or self.get(r, "item").strip()]

    def by_id(self) -> dict[str, list[str]]:
        return {self.get(r, "id"): r for r in self.rows if self.get(r, "id")}

    def extras(self) -> dict[str, int]:
        """The owner's own columns, by a name unique in this file."""
        out: dict[str, int] = {}
        for i, h in enumerate(self.header):
            if h in COLUMNS:
                continue
            base = h or f"column {i + 1}"
            name, n = base, 2
            while name in out:
                name, n = f"{base} ({n})", n + 1
            out[name] = i
        return out

    def describe(self, row: list[str]) -> dict[str, Any]:
        out = {c: v for c in COLUMNS if (v := self.get(row, c)) or c in ("id", "item", "status")}
        own = {name: row[i] for name, i in self.extras().items() if row[i]}
        return {**out, **({"own_columns": own} if own else {})}


def _decode(data: bytes) -> str:
    if data[:2] in (b"\xff\xfe", b"\xfe\xff"):
        return data.decode("utf-16", errors="replace")
    try:
        return data.decode("utf-8-sig")
    except UnicodeDecodeError:  # expected: a spreadsheet program saved it in the older Windows encoding
        return data.decode("cp1252", errors="replace")


def _cells(text: str) -> list[list[str]]:
    """The file's cells, with the separator its first line uses (the one that finds the most known columns)."""
    best: tuple[int, int, list[list[str]]] | None = None
    for sep in (",", ";", "\t"):
        try:
            rows = list(csv.reader(io.StringIO(text, newline=""), delimiter=sep))
        except csv.Error as e:
            raise BadList([f"the file is not a readable CSV file ({e})"], "backlog.unreadable") from e
        head = next((r for r in rows if any(c.strip() for c in r)), [])
        score = (sum(c.strip().lower() in COLUMNS for c in head), len(head))
        if best is None or score > best[:2]:
            best = (*score, rows)
    assert best is not None
    return [[c.replace("\r\n", "\n").replace("\r", "\n") for c in r] for r in best[2]]


def parse(data: bytes) -> Table:
    rows = _cells(_decode(data))
    while rows and not any(c.strip() for c in rows[0]):
        rows.pop(0)
    while rows and not any(c.strip() for c in rows[-1]):
        rows.pop()
    if not rows:
        raise BadList(["the file is empty: its row of column names is gone"], "backlog.unreadable")
    header = [h.strip().lower() if h.strip().lower() in COLUMNS else h.strip() for h in rows[0]]
    twice = sorted({h for h in header if h in COLUMNS and header.count(h) > 1})
    if twice:
        raise BadList([f"there are two columns named {h!r}" for h in twice], "backlog.unreadable")
    if "item" not in header:
        raise BadList(["there is no column named 'item' in the first row"], "backlog.unreadable")
    width = max(len(r) for r in rows)
    header += [""] * (width - len(header))
    table = Table(header, [r + [""] * (width - len(r)) for r in rows[1:]])
    for r in table.rows:
        for c in COLUMNS:
            if (i := table.col(c)) is None:
                continue
            if c in TEXT:
                r[i] = r[i][1:] if _QUOTED.match(r[i]) else r[i]
            else:
                r[i] = r[i].strip()
        for c in ("kind", "status"):
            if (i := table.col(c)) is not None:
                r[i] = r[i].lower()
        if (i := table.col("id")) is not None:
            r[i] = r[i].upper()
    return table


def dump(table: Table) -> bytes:
    buf = io.StringIO(newline="")
    w = csv.writer(buf, lineterminator="\n")
    w.writerow(table.header)
    text = {i for c in TEXT if (i := table.col(c)) is not None}
    for r in table.rows:
        w.writerow([f"'{v}" if i in text and _FORMULA.match(v) else v for i, v in enumerate(r)])
    return BOM + buf.getvalue().encode("utf-8")


# ---------------------------------------------------------------------------
# The owner's edits
# ---------------------------------------------------------------------------


@dataclass
class Edit:
    """What the living file says that the accepted version does not."""

    added: list[dict[str, Any]] = field(default_factory=list)
    changed: list[dict[str, Any]] = field(default_factory=list)  # {id, item, fields: {column: {before, after}}}
    removed: list[dict[str, Any]] = field(default_factory=list)  # comes back as dropped once accepted
    put_back: list[dict[str, Any]] = field(default_factory=list)  # {id?, column}: Baton's own columns, restored
    columns: dict[str, list[str]] = field(default_factory=dict)  # {added, removed}: the owner's own columns
    reordered: bool = False
    other_rows: bool = False  # rows that are not items
    deleted: bool = False  # the file itself is gone

    def __bool__(self) -> bool:
        return bool(self.as_dict())

    def as_dict(self) -> dict[str, Any]:
        return {k: v for k, v in vars(self).items() if v}


def _number(item_id: str, prefix: str) -> int:
    return int(item_id[len(prefix):]) if re.fullmatch(prefix + r"[1-9]\d*", item_id) else 0


def prefix_of(list_id: str) -> str:
    """What the list's ids begin with: ``P`` on the project's list, ``B`` in a body of work's."""
    return "P" if list_id == PROJECT else "B"


def columns_of(prefix: str) -> tuple[str, ...]:
    """The list's own columns: only the project's list says where an item was placed."""
    return COLUMNS if prefix == "P" else tuple(c for c in COLUMNS if c != "placed_in")


def next_id(table: Table, prefix: str) -> str:
    """One more than the highest id in the list. Items are never removed from it, so none is ever reused."""
    return f"{prefix}{max((_number(i, prefix) for i in table.by_id()), default=0) + 1}"


def _other_rows(t: Table) -> list[list[str]]:
    return [[c for c in r if c] for r in t.rows if any(r) and not (t.get(r, "id") or t.get(r, "item").strip())]


def reconcile(accepted: Table | None, living: Table, prefix: str, today: str) -> tuple[Table, Edit]:
    """The living file as it would be accepted, and what it changes; ``BadList`` when an edit can't be accepted."""
    old = accepted or Table.empty(prefix)
    columns = columns_of(prefix)
    kept = [c for c in KEPT if c in columns]
    new = Table(list(living.header), [list(r) for r in living.rows])
    edit = Edit()
    before = old.by_id()
    problems: list[str] = []
    if new.col("id") is None and before:
        problems.append("the 'id' column is gone, so Baton can't tell which item is which")
    for c in columns:
        if new.col(c) is None:
            new.header.append(c)
            for r in new.rows:
                known = before.get(new.get(r, "id")) if c != "id" else None
                r.append(old.get(known, c) if known is not None else "")
            edit.put_back.append({"column": c})
    ids = [i for r in new.rows if (i := new.get(r, "id"))]
    problems += [f"item {i} is in the list twice" for i in sorted({i for i in ids if ids.count(i) > 1}, key=ids.index)]
    placed_ok = prefix == "P"
    for r in new.items():
        i, words = new.get(r, "id"), new.get(r, "item")
        name = f"item {i}" if i else f"the new item {words.strip()[:40]!r}"
        if i and i not in before and (accepted is not None or not _number(i, prefix)):
            problems.append(f"{i} is not an id Baton gave; leave the id empty for a new item")
        if not words.strip():
            problems.append(f"{name} has no words; to drop it, set its status to dropped")
        if new.get(r, "kind") not in KINDS:
            problems.append(f"{name} has kind {new.get(r, 'kind')!r}; leave it empty or write requirement")
        status = new.get(r, "status") or "open"
        was = old.get(before[i], "status") if i in before else ""
        if status not in ("open", *CLOSED) and not (status == "placed" and was == "placed" and placed_ok):
            problems.append(f"{name} has status {status!r}; use open, done or dropped")
    if problems:
        raise BadList(problems)

    old_extra, new_extra = old.extras(), living.extras()
    cols = {"added": [n for n in new_extra if n not in old_extra], "removed": [n for n in old_extra if n not in new_extra]}
    if accepted is not None or cols["added"]:
        edit.columns = {k: v for k, v in cols.items() if v}
    fresh = []
    for r in new.items():
        i = new.get(r, "id")
        new.set(r, "status", new.get(r, "status") or "open")
        status = new.get(r, "status")
        prev = before.get(i)
        if prev is None:
            fresh.append(r)
            new.set(r, "source", "owner")
            new.set(r, "added", today)
            new.set(r, "closed_by", "owner" if status in CLOSED else "")
            if "placed_in" in columns:
                new.set(r, "placed_in", "")
            continue
        fields = {c: {"before": old.get(prev, c), "after": new.get(r, c)} for c in OWNERS if old.get(prev, c) != new.get(r, c)}
        fields |= {n: {"before": prev[old_extra[n]], "after": r[new_extra[n]]} for n in new_extra
                   if n in old_extra and prev[old_extra[n]] != r[new_extra[n]]}
        if fields:
            edit.changed.append({"id": i, "item": new.get(r, "item"), "fields": fields})
        for c in kept:
            if new.get(r, c) != old.get(prev, c):
                edit.put_back.append({"id": i, "column": c})
            new.set(r, c, old.get(prev, c))
        new.set(r, "added", old.get(prev, "added"))  # a spreadsheet rewrites dates in the local style
        if "status" in fields:
            new.set(r, "closed_by", "owner" if status in CLOSED else "")
    n = max((_number(i, prefix) for i in [*before, *ids]), default=0)
    for r in fresh:
        if not new.get(r, "id"):
            n += 1
            new.set(r, "id", f"{prefix}{n}")
        edit.added.append(new.describe(r))
    present = new.by_id()
    edit.reordered = [i for i in ids if i in before] != [i for i in before if i in present]
    edit.other_rows = _other_rows(old) != _other_rows(living)
    above = None  # a deleted row comes back under the one it followed
    for i, prev in before.items():
        if i not in present:
            back = [""] * len(new.header)
            for c in columns:
                new.set(back, c, old.get(prev, c))
            for name, at in new_extra.items():
                if name in old_extra:
                    back[at] = prev[old_extra[name]]
            if old.get(prev, "status") == "open":
                new.set(back, "status", "dropped")
                new.set(back, "closed_by", "owner")
            at = next((k + 1 for k, r in enumerate(new.rows) if above is not None and new.get(r, "id") == above), 0)
            new.rows.insert(at, back)
            edit.removed.append({"id": i, "item": old.get(prev, "item")})
        above = i
    return new, edit


# ---------------------------------------------------------------------------
# Where a list is, and what was accepted
# ---------------------------------------------------------------------------


def path_of(project: Any, list_id: str = PROJECT) -> str:
    """The list's path in the project, or a refusal when there is no such list."""
    from .publish import check_target, with_defaults

    if list_id != PROJECT:
        ws = project.workstream_state().in_force.get(list_id)
        if ws is None:
            raise EngineError("backlog.unknown_list", f"there is no list {list_id!r}; the project's own list is {PROJECT!r}")
        offers, keeps = record_of(project, ws)
        if keeps is None:
            how = f"; its recipe offers one (`baton workstream set {list_id} --record {ROLE}`)" if offers else ", and its recipe offers none"
            raise EngineError("backlog.not_kept", f"{ws['name']} ({list_id}) keeps no list of its own{how}. "
                                                  "Until it does, put the item on the project list, with about naming the work")
        return keeps
    folder = str(with_defaults(project.config.paths)["backlog"]).replace("\\", "/").rstrip("/")
    return check_target(project.root, f"{folder}/project.csv")


def record_of(project: Any, entry: dict[str, Any]) -> tuple[bool, str | None]:
    """For a body of work: whether its recipe offers a list of its own, and the path when it keeps one."""
    from . import documents, workstreams

    recipe = project.recipe(entry["recipe"]).recipe
    if output_of(recipe) is None:
        return False, None
    out = output_of(recipe.with_records(workstreams.active_records(recipe, entry)))
    if out is None:
        return True, None
    path = documents.standing_path(recipe, out, {"paths": workstreams.paths_for(project.config.paths, entry), "project": project.config.project},
                                   project.root)
    if path is None:
        raise EngineError("backlog.no_path", f"the path of {entry['name']}'s list can't be worked out from the project's paths")
    return True, path


def output_of(recipe: Any) -> Any | None:
    """The recipe's ``backlog`` record, when it is a list as this module reads one."""
    return next((o for o in recipe.standing_outputs() if o.role == ROLE and o.media_type == MEDIA_TYPE and o.format_version == FORMAT), None)


def list_at(project: Any, rel: str) -> str | None:
    """The id of the list kept at ``rel``, if one is."""
    if rel == path_of(project):
        return PROJECT
    for wid, entry in project.workstream_state().in_force.items():
        try:
            if record_of(project, entry)[1] == rel:
                return str(wid)
        except EngineError:  # expected: a recipe that no longer loads, or an unmapped path; `check` reports it
            continue
    return None


def own_folder(project: Any, value: dict[str, Any], wid: str, before: dict[str, Any]) -> dict[str, Any]:
    """``value`` with a folder of its own for a body of work that starts to keep a list, unless it has one: two may not
    share a standing record's path (``workstream.path_shared``)."""
    from .publish import with_defaults

    entry = value.get(wid)
    if entry is None or ROLE not in entry["records"] or ROLE in (before.get(wid) or {}).get("records", []) or "backlog" in entry["paths"]:
        return value
    if output_of(project.recipe(entry["recipe"]).recipe) is None:
        return value
    folder = str(with_defaults(project.config.paths)["backlog"]).replace("\\", "/").rstrip("/")
    return {**value, wid: {**entry, "paths": dict(sorted({**entry["paths"], "backlog": f"{folder}/{wid}"}.items()))}}


def accepted_table(store: Store, rel: str) -> Table | None:
    from . import documents

    doc = documents.collect(store).get(rel)
    if doc is None:
        return None
    data = documents.accepted_bytes(store, doc.latest)
    if data is None:
        raise EngineError("backlog.version_missing", f"the accepted version of {rel} is not in this copy of the project's records; run `baton check`")
    return parse(data)


def not_free(store: Store, rel: str) -> str | None:
    """Why the list can't be written now, or ``None``: a job is drafting it, or a spreadsheet program has it open."""
    from .acceptance import protected_at

    draft = protected_at(store, rel)
    if draft is not None:
        return f"run {draft['run']} is updating the list until the owner accepts that work"
    full = store.root / rel
    # LibreOffice does not stop another program writing, but would then save its own older copy over the change.
    if (full.parent / f".~lock.{full.name}#").exists():
        return "the list is open in a spreadsheet program"
    if full.is_file():
        try:
            with open(full, "r+b"):
                pass
        except OSError as e:  # expected: a program that has the file open can keep others out
            return f"the list can't be written: it may be open in a spreadsheet program ({type(e).__name__})"
    return None


def waiting(events: Iterable[Any], list_id: str | None = None) -> list[dict[str, Any]]:
    """The additions recorded in the project log that no list holds yet, oldest first (Decision 0252, item 2)."""
    held: dict[int, dict[str, Any]] = {}
    for e in events:
        if e.type == "backlog_held":
            d = e.data
            held[e.seq] = {"held": e.seq, "list": d["list"], "item": d["item"], **{k: d[k] for k in ("kind", "about", "comment", "confirmed") if d.get(k)},
                           **({"source": d["source"]} if d.get("source") == TALK else {}),
                           "why": d["why"], "since": e.ts}
        elif e.type == "backlog_written":
            for seq in e.data.get("held") or []:
                held.pop(seq, None)
    return [h for h in held.values() if list_id in (None, h["list"])]


def shown_waiting(store: Store) -> dict[str, Any]:
    """``{backlog_waiting}`` for a view of the project, or nothing."""
    log = store.project_log()
    found = waiting(log.events()) if log.path.is_file() else []
    return {"backlog_waiting": [_shown(w) for w in found]} if found else {}


def _shown(held: dict[str, Any]) -> dict[str, Any]:
    return {k: v for k, v in held.items() if k not in ("held", "confirmed")}


# ---------------------------------------------------------------------------
# Items brought in from elsewhere
# ---------------------------------------------------------------------------


def _item(words: str, kind: str = "", about: str = "", comment: str = "", source: str = "owner", added: str = "") -> dict[str, str]:
    return {"item": words, "kind": kind, "about": about, "comment": comment, "source": source, "added": added}


def read_notes(text: str) -> list[dict[str, str]]:
    """One item per dated note of an old notes file, word for word; words above the first note are one more."""
    text = text.replace("\r\n", "\n")
    heads = list(_NOTE_HEAD.finditer(text))
    out = []
    top = text[:heads[0].start()] if heads else text
    top = re.sub(r"\A\s*# Notes[ \t]*$", "", top, count=1, flags=re.MULTILINE).replace(_NOTES_INTRO, "", 1).strip("\n")
    if top.strip():
        out.append(_item(top))
    for h, following in zip(heads, [*heads[1:], None]):
        body = text[h.end():following.start() if following else len(text)].strip("\n")
        if body.strip():
            out.append(_item(body, source=f"note {h[1]} {h[2]}", added=h[1]))
    return out


def read_items(path: Path, notes: bool) -> tuple[list[dict[str, str]], list[str]]:
    """The items of a CSV file (one per row), an old notes file (one per note) or a text file (one per line), and the
    columns that were not taken over."""
    try:
        data = path.read_bytes()
    except OSError as e:
        raise EngineError("backlog.no_file", f"{path} can't be read ({type(e).__name__})") from e
    if path.suffix.lower() in (".xlsx", ".xls", ".ods", ".docx", ".pdf") or b"\0" in data[:4096] and data[:2] not in (b"\xff\xfe", b"\xfe\xff"):
        raise EngineError("backlog.not_text", f"{path.name} is not a CSV or text file; save it as CSV and give that")
    text = _decode(data)
    if path.suffix.lower() in (".csv", ".tsv"):
        cells = [r for r in _cells(text) if any(c.strip() for c in r)]
        if cells and "item" not in [c.strip().lower() for c in cells[0]]:
            if any(any(c.strip() for c in r[1:]) for r in cells):
                raise EngineError("backlog.no_item_column", f"{path.name} has several columns and none is named 'item'; "
                                                            "name the column that holds the items 'item'")
            return [_item(r[0]) for r in cells], []
        t = parse(data)
        taken = ("item", "kind", "about", "comment")
        rows = [r for r in t.rows if t.get(r, "item").strip()]
        bad = sorted({k for r in rows if (k := t.get(r, "kind")) not in KINDS})
        if bad:
            raise EngineError("backlog.bad_kind", f"{path.name}: kind is empty or requirement, not {', '.join(map(repr, bad))}")
        left = [h for i, h in enumerate(t.header) if h not in taken and any(r[i] for r in rows)]
        return [_item(*(t.get(r, c) for c in taken)) for r in rows], left
    if notes or _NOTE_HEAD.search(text):
        return read_notes(text), []
    return [_item(_BULLET.sub("", line).strip()) for line in text.splitlines() if line.strip()], []


# ---------------------------------------------------------------------------
# The calls
# ---------------------------------------------------------------------------


class Lists:
    """The project's lists for one caller. A change commits nothing itself: the engine makes the checkpoint."""

    def __init__(self, project: Any, recorded_by: str):
        self.project = project
        self.store: Store = project.store
        self.recorded_by = recorded_by

    # -- reading ----------------------------------------------------------------

    def _now(self) -> datetime:
        return self.store.project_log().clock().astimezone()

    def _events(self) -> list[Any]:
        log = self.store.project_log()
        return log.events() if log.path.is_file() else []

    def _load(self, list_id: str) -> tuple[str, Table | None, Table, Edit]:
        """Path, accepted version, the list as it would be accepted now, and the owner's unconfirmed edit."""
        rel = path_of(self.project, list_id)
        accepted = accepted_table(self.store, rel)
        full = self.store.root / rel
        if not full.exists():
            return rel, accepted, accepted or Table.empty(prefix_of(list_id)), Edit(deleted=accepted is not None)
        try:
            data = full.read_bytes()
        except OSError as e:
            raise EngineError("backlog.not_free", f"the list can't be read: it may be open in another program ({type(e).__name__})") from e
        table, edit = reconcile(accepted, parse(data), prefix_of(list_id), self._now().strftime("%Y-%m-%d"))
        return rel, accepted, table, edit

    def show(self, list_id: str = PROJECT) -> dict[str, Any]:
        rel = path_of(self.project, list_id)
        accepted = accepted_table(self.store, rel)
        problems: list[str] = []
        edit = Edit()
        try:
            _, _, _, edit = self._load(list_id)
        except BadList as e:
            problems = e.problems
        except EngineError as e:
            if e.code != "backlog.not_free":
                raise
            problems = [str(e)]
        items = [accepted.describe(r) for r in accepted.items()] if accepted else []
        events = self._events()
        declined = _declined(events, "list", list_id)
        state = "kept" if accepted or edit or problems else ("declined" if declined else "none")
        held = [_shown(w) for w in waiting(events, list_id)]
        talk = talked(events) if list_id == PROJECT else None
        out: dict[str, Any] = {"list": list_id, "path": rel, "state": state, "items": items,
                               "open": sum(i["status"] == "open" for i in items),
                               **({"edited": edit.as_dict()} if edit else {}), **({"problems": problems} if problems else {}),
                               **({"backlog_waiting": held} if held else {}), **({"talk": talk} if talk else {}), **(self._old_notes(events) if list_id == PROJECT else {})}
        nxt = []
        if problems:
            nxt.append("the file can't be used as it is: tell the owner what is wrong with it, in these words")
        elif edit:
            nxt.append(_ask_edit(edit) + " record a yes with `baton backlog accept"
                       + (f" --list {list_id}" if list_id != PROJECT else "") + " --note \"<their words>\"`")
        if "old_notes" in out:
            nxt.append(f"offer once to bring the notes in {out['old_notes']['path']} into the list, in their original words: "
                       f"`baton backlog add --from {out['old_notes']['path']}`, or `baton backlog decline --old-notes --note \"<their words>\"`")
        return {**out, **({"next": "; ".join(nxt)} if nxt else {})}

    def _notes_path(self) -> str:
        return f"{str((self.project.config.paths or {}).get('notes') or 'docs').rstrip('/')}/notes.md"

    def _old_notes(self, events: list[Any]) -> dict[str, Any]:
        """An old notes file nobody has decided about yet: to be offered once."""
        rel = self._notes_path()
        if not any(e.type == "note_recorded" for e in events) or not (self.store.root / rel).is_file():
            return {}
        if _declined(events, "old_notes", PROJECT) or any(
                e.type == "human_decision" and e.data.get("kind") == "backlog" and e.data.get("old_notes") for e in events):
            return {}
        return {"old_notes": {"path": rel, "notes": len(read_notes((self.store.root / rel).read_text(encoding="utf-8", errors="replace")))}}

    # -- changing ---------------------------------------------------------------

    def _decide(self, decision: str, list_id: str, note: str, **data: Any) -> str:
        from .redact import redact_text

        log = self.store.project_log()
        decision_id = f"d{len(log.events()) + 1}"
        log.append("human_decision", actor="human", data={"kind": "backlog", "decision": decision, "list": list_id, "note": redact_text(note),
                                                          "decision_id": decision_id, "recorded_by": self.recorded_by, **data})
        return decision_id

    def _append(self, table: Table, list_id: str, items: list[dict[str, str]]) -> list[str]:
        ids = []
        for it in items:
            row = [""] * len(table.header)
            for c, v in {**it, "id": next_id(table, prefix_of(list_id)), "status": "open",
                         "added": it["added"] or self._now().strftime("%Y-%m-%d")}.items():
                table.set(row, c, v)
            table.rows.append(row)
            ids.append(table.get(row, "id"))
        return ids

    def _change(self, list_id: str, accept_edits: str | None, op: Callable[[Table], tuple[str, str, list[str], dict[str, Any]] | None],
                note: str, finished: str | None = None) -> dict[str, Any]:
        """Apply ``op`` to the list and accept the result: ``(decision, note, ids, extra)``, or ``None`` for no change of
        its own. A change to an item an earlier job finished asks whether to reopen it (``finished``: reopen | leave). Waiting additions are written with it. Raises ``backlog.not_free`` when the file can't be written."""
        from . import documents
        from .publish import write_file

        rel = path_of(self.project, list_id)
        why = not_free(self.store, rel)
        if why:
            raise EngineError("backlog.not_free", why)
        rel, accepted, table, edit = self._load(list_id)
        out: dict[str, Any] = {"list": list_id, "path": rel, "changed": False, "needs_owner": False}
        if edit and not (accept_edits or "").strip():
            return {**out, "needs_owner": True, "edited": edit.as_dict(),
                    "next": _ask_edit(edit) + " nothing was changed; on a yes, repeat this call with --accept-edits \"<their words>\""}
        held = waiting(self._events(), list_id)
        written = self._append(table, list_id, [_item(h["item"], h.get("kind", ""), h.get("about", ""), h.get("comment", ""),
                                                      h.get("source", "owner"), added=_local_date(h["since"])) for h in held])
        did = op(table)
        if did is None and not edit and not held:
            return {**out, "items": []}
        done = _finished(accepted, table)
        if done and finished not in ("reopen", "leave"):
            titles = {d["finished_by"]: self.store.run(d["finished_by"]).first_data().get("title") for d in done if d["finished_by"] in self.store.run_ids()}
            return {**out, "needs_owner": True, "finished": [{**d, **({"title": titles[d["finished_by"]]} if titles.get(d["finished_by"]) else {})} for d in done],
                    "next": "an earlier job finished what this changes: say which, and ask whether to reopen it for later work or leave it done; "
                            "nothing was changed; repeat this call with --finished reopen, or --finished leave"}
        for d in done if finished == "reopen" else []:
            row = table.by_id()[d["id"]]
            table.set(row, "status", "open")
            table.set(row, "closed_by", "")
        try:
            write_file(self.store.root / rel, dump(table))
        except OSError as e:
            raise EngineError("backlog.not_free", f"the list can't be written: it may be open in a spreadsheet program ({type(e).__name__})") from e
        decision_id = ""
        if edit:
            touched = [x["id"] for x in (*edit.added, *edit.changed, *edit.removed)]
            decision_id = self._decide("accept", list_id, accept_edits or "", ids=touched, **({"finished": finished} if done else {}))
            out["accepted_edits"] = edit.as_dict()
        if held:
            decision_id = self._decide("add", list_id, "\n".join(h["item"] for h in held), ids=written,
                                       **_confirmed({i: h["confirmed"] for i, h in zip(written, held) if h.get("confirmed")}))
            self.store.project_log().append("backlog_written", data={"list": list_id, "held": [h["held"] for h in held], "ids": written,
                                                                    "decision_id": decision_id})
            out["written"] = written
        ids: list[str] = []
        if did is not None:
            decision, words, ids, extra = did
            decision_id = self._decide(decision, list_id, words, ids=ids, **extra, **({"finished": finished} if done else {}))
        documents.attest(self.store, rel, note, decision_id=decision_id, recorded_by=self.recorded_by, media_type=MEDIA_TYPE, format=FORMAT)
        rows = table.by_id()
        out.update(changed=True, decision_id=decision_id, items=[table.describe(rows[i]) for i in ids])
        if accepted is None:
            out["created"] = True
        return out

    def add(self, list_id: str, items: list[dict[str, str]], accept_edits: str | None = None, *, from_file: str | None = None,
            old_notes: bool = False, confirmed: str | None = None, detail_of: str | None = None) -> dict[str, Any]:
        """``confirmed``: the owner's yes to an item the Director worded (its ``source`` is ``talk``). ``detail_of``: the item
        of this list the new one says more about; its words go in the comment, which still makes sense if either moves."""
        from .redact import redact_text

        extra = {**({"from": from_file} if from_file else {}), **({"old_notes": True} if old_notes else {})}
        words = f"{len(items)} items from {from_file}" if from_file else items[0]["item"]
        problems: list[str] = []

        def op(t: Table) -> tuple[str, str, list[str], dict[str, Any]]:
            new = [{**i, "comment": _more_on(t, self._row(t, detail_of))} for i in items] if detail_of else items
            ids = self._append(t, list_id, new)
            return "add", words, ids, {**extra, **_confirmed({i: confirmed for i in ids} if confirmed else {})}

        try:
            return self._change(list_id, accept_edits, op,
                                f"added to the {list_id} list")
        except BadList as e:
            why, problems = "the list has an edit that can't be used: " + "; ".join(e.problems), e.problems
        except EngineError as e:
            if e.code != "backlog.not_free" or from_file:  # a file of items is still there to give again
                raise
            why = str(e)
        if from_file:
            raise BadList(problems)
        it = items[0]
        if detail_of:  # the living file can't be used now, so the item is looked up as last accepted
            known = accepted_table(self.store, path_of(self.project, list_id)) or Table.empty(prefix_of(list_id))
            it = {**it, "comment": _more_on(known, self._row(known, detail_of))}
        text = redact_text(it["item"])
        self.store.project_log().append("backlog_held", actor="human", data={
            "list": list_id, "item": text, **{k: redact_text(it[k]) for k in ("kind", "about", "comment") if it[k]}, "source": it["source"], "why": why,
            **({"confirmed": redact_text(confirmed)} if confirmed else {})})
        return {"list": list_id, "path": path_of(self.project, list_id), "changed": False, "held": True, "why": why,
                **({"problems": problems} if problems else {}), **({"masked": True} if text != it["item"] else {}), "needs_owner": bool(problems),
                "next": ("the item is recorded and will be added once the list can be written; "
                         + ("tell the owner what is wrong with the file, in these words" if problems else
                            "tell the owner so; if they have the list open, ask them to save and close it"))}

    def close(self, list_id: str, item_id: str, status: str, note: str, accept_edits: str | None = None) -> dict[str, Any]:
        if status not in CLOSED:
            raise EngineError("backlog.bad_status", f"an item is closed as done or dropped, not {status!r}")

        def op(t: Table) -> tuple[str, str, list[str], dict[str, Any]]:
            row = self._row(t, item_id)
            if t.get(row, "status") != "open":
                raise EngineError("backlog.closed_item", f"{t.get(row, 'id')} is already {t.get(row, 'status')}")
            t.set(row, "status", status)
            t.set(row, "closed_by", "owner")
            t.set(row, "comment", "\n".join(x for x in (t.get(row, "comment"), note) if x))
            return "close", note, [t.get(row, "id")], {"status": status}

        return self._change(list_id, accept_edits, op, note)

    def mark(self, list_id: str, ids: list[str], requirement: bool, note: str, accept_edits: str | None = None, *,
             finished: str | None = None, framing: str | None = None) -> dict[str, Any]:
        def op(t: Table) -> tuple[str, str, list[str], dict[str, Any]] | None:
            rows = [self._row(t, i) for i in ids]
            kind = "requirement" if requirement else ""
            if all(t.get(r, "kind") == kind for r in rows):
                return None
            for r in rows:
                t.set(r, "kind", kind)
            return "mark", note, [t.get(r, "id") for r in rows], {"requirement": requirement, **({"framing": framing} if framing else {})}

        if not ids:
            raise EngineError("backlog.no_ids", "name the items to mark")
        return self._change(list_id, accept_edits, op, note, finished)

    def accept(self, list_id: str, note: str, finished: str | None = None) -> dict[str, Any]:
        """The owner's own edits, after they confirmed them. A deleted file is put back as it was accepted."""
        return self._change(list_id, note, lambda t: None, note, finished)

    def move(self, ids: list[str], to: str, note: str, keep_open: bool = False, accept_edits: str | None = None) -> dict[str, Any]:
        """Copy items of the project's list to the list of the body of work ``to``, under new ids, and mark them ``placed``;
        ``keep_open`` leaves a requirement open here. Both lists change, or neither."""
        if not ids:
            raise EngineError("backlog.no_ids", "name the items to move")
        if to == PROJECT:
            raise EngineError("backlog.unknown_list", "items move from the project's list to a body of work's; name the body of work")
        ids = list(dict.fromkeys(i.strip().upper() for i in ids))
        edits: dict[str, Any] = {}
        tables: dict[str, Table] = {}
        for list_id in (PROJECT, to):
            if why := not_free(self.store, path_of(self.project, list_id)):
                raise EngineError("backlog.not_free", why)
            _, _, tables[list_id], edit = self._load(list_id)
            if edit:
                edits[list_id] = edit.as_dict()
        if edits and not (accept_edits or "").strip():
            return {"list": PROJECT, "to": to, "changed": False, "needs_owner": True, "edits": edits,
                    "next": "the owner edited a list themselves: say what changed on each and ask once whether to use it; nothing was moved; "
                            "on a yes, repeat this call with --accept-edits \"<their words>\""}
        t = tables[PROJECT]
        items = []
        for i in ids:
            row = self._row(t, i)
            if t.get(row, "status") != "open":
                raise EngineError("backlog.closed_item", f"{i} is {t.get(row, 'status')}, not open")
            if any(p.strip().rpartition(" ")[0] == to for p in t.get(row, "placed_in").split(";")):
                raise EngineError("backlog.already_there", f"{i} is already on that list ({t.get(row, 'placed_in')})")
            if keep_open and t.get(row, "kind") != "requirement":
                raise EngineError("backlog.not_requirement", f"{i} is not marked as a requirement; only a requirement for several bodies of work stays open "
                                                             "on the project's list as well (`backlog mark`)")
            items.append(_item(*(t.get(row, c) for c in ("item", "kind", "about", "comment")), source=f"project {i}", added=t.get(row, "added")))
        there = {tables[to].get(r, "source"): tables[to].get(r, "id") for r in tables[to].items()}  # placed by a call that was interrupted
        fresh = [it for it in items if it["source"] not in there]
        landed = self._change(to, accept_edits, lambda x: ("move", note, self._append(x, to, fresh), {"from": PROJECT, "items": ids}) if fresh else None,
                              f"moved from the project list: {note}")
        new = {**there, **{i["source"]: i["id"] for i in landed.get("items") or []}}

        def op(x: Table) -> tuple[str, str, list[str], dict[str, Any]]:
            for i in ids:
                row = self._row(x, i)
                x.set(row, "placed_in", "; ".join(p for p in (x.get(row, "placed_in"), f"{to} {new[f'project {i}']}") if p))
                if not keep_open:
                    x.set(row, "status", "placed")
            return "move", note, ids, {"to": to, **({"keep_open": True} if keep_open else {})}

        out = self._change(PROJECT, accept_edits, op, f"moved to the {to} list: {note}")
        written = [w for r in (landed, out) for w in r.get("written") or []]
        return {**out, "to": to, "to_path": path_of(self.project, to), "moved": {i: new[f"project {i}"] for i in ids}, **({"written": written} if written else {})}

    def decline(self, list_id: str, note: str, *, old_notes: bool = False) -> dict[str, Any]:
        path_of(self.project, list_id)
        offer = "old_notes" if old_notes else "list"
        return {"list": list_id, "declined": offer, "decision_id": self._decide("decline", list_id, note, offer=offer), "changed": True}

    def talk(self, answer: str, note: str) -> dict[str, Any]:
        """The owner's answer to talking their ideas through first (Decision 0253, items 1 and 6); on a yes, the guide."""
        from .redact import redact_text

        if answer not in ("yes", "no"):
            raise EngineError("backlog.bad_answer", f"the answer is yes or no, not {answer!r}")
        log = self.store.project_log()
        decision_id = f"d{len(log.events()) + 1}"
        log.append("human_decision", actor="human", data={"kind": "elicit", "decision": "accept" if answer == "yes" else "decline",
                                                          "note": redact_text(note), "decision_id": decision_id, "recorded_by": self.recorded_by})
        return {"list": PROJECT, "talk": answer, "decision_id": decision_id, "changed": True,
                **({"guide": data.read_text(data.path("defaults") / "drawing-out-ideas.md")} if answer == "yes" else {})}

    def write_waiting(self, list_id: str = PROJECT) -> dict[str, Any] | None:
        """Write the additions waiting for the list, when it is free and holds no unconfirmed edit; else ``None``."""
        if not waiting(self._events(), list_id):
            return None
        try:
            out = self._change(list_id, None, lambda t: None, f"added to the {list_id} list")
        except EngineError as e:  # expected: still open, being drafted, or edited badly; it goes on waiting and is shown
            if e.code not in ("backlog.not_free", "backlog.bad_edit", "backlog.unreadable"):
                raise
            return None
        return out if out["changed"] else None

    def write_all_waiting(self) -> list[dict[str, Any]]:
        """What :meth:`write_waiting` wrote, for every list with additions waiting."""
        out = []
        for list_id in dict.fromkeys(w["list"] for w in waiting(self._events())):
            try:
                wrote = self.write_waiting(list_id)
            except EngineError as e:  # expected: the body of work was removed or stopped keeping its list; the item stays shown as waiting
                if e.code not in ("backlog.unknown_list", "backlog.not_kept", "backlog.no_path"):
                    raise
                continue
            if wrote is not None:
                out.append(wrote)
        return out

    @staticmethod
    def _row(t: Table, item_id: str) -> list[str]:
        row = t.by_id().get(item_id.strip().upper())
        if row is None:
            raise EngineError("backlog.unknown_item", f"the list has no item {item_id!r}")
        return row


def _finished(accepted: Table | None, table: Table) -> list[dict[str, Any]]:
    """Items a job finished whose words or mark a change alters while they stay done: ``[{id, item, finished_by}]``."""
    if accepted is None:
        return []
    now = table.by_id()
    out = []
    for i, row in accepted.by_id().items():
        run = accepted.get(row, "closed_by")
        if accepted.get(row, "status") != "done" or run in ("", "owner") or i not in now or table.get(now[i], "status") != "done":
            continue
        if any(accepted.get(row, c) != table.get(now[i], c) for c in ("item", "kind")):
            out.append({"id": i, "item": accepted.get(row, "item"), "finished_by": run})
    return out


def job_items(project: Any, wid: str | None, entry: dict[str, Any] | None, loaded: Any, inputs: Any) -> tuple[Any, dict[str, Any]]:
    """Before a job starts: its inputs, with the ids in ``backlog_items`` checked, and what is not confirmed on its list
    (``{edited?, problems?, touches?}``; ``touches``: the job's own items among them). Empty for a recipe without a list."""
    if output_of(loaded.recipe) is None:
        return inputs, {}
    ids = list(dict.fromkeys(str(i).strip().upper() for i in (inputs.get("backlog_items") or []))) if isinstance(inputs, dict) else []
    keeps = entry is not None and record_of(project, entry)[1] is not None
    if not keeps:
        if ids:
            raise EngineError("backlog.not_kept", f"{(entry or {}).get('name') or 'this work'} keeps no list of its own, so it can't take on {', '.join(ids)}")
        return inputs, {}
    assert wid is not None
    from .item_changes import taken

    table = accepted_table(project.store, path_of(project, wid))
    rows = table.by_id() if table is not None else {}
    by = taken(project, wid) if ids else {}
    for i in ids:
        if table is None or i not in rows:
            raise EngineError("backlog.unknown_item", f"{entry['name'] if entry else wid}'s list has no item {i}")
        if table.get(rows[i], "status") != "open":
            raise EngineError("backlog.closed_item", f"{i} is already {table.get(rows[i], 'status')}")
        if i in by:
            raise EngineError("backlog.taken", f"{i} is already taken on by run {by[i]['run']}" + (f" ({by[i]['title']})" if by[i].get("title") else ""))
    if ids:
        inputs = {**inputs, "backlog_items": ids}
    shown = Lists(project, "").show(wid)
    out = {k: shown[k] for k in ("edited", "problems") if shown.get(k)}
    if out:
        edited = {x["id"] for k in ("changed", "removed") for x in (shown.get("edited") or {}).get(k) or []}
        touches = ids if out.get("problems") else [i for i in ids if i in edited]
        if touches:
            out["touches"] = touches
    return inputs, out


def move_offer(api: Any, wid: str) -> dict[str, Any] | None:
    """When a body of work starts to keep a list: the open items of the project's list that its framing part covered, for
    the Director to offer in one question (criterion 7), and how many others are open."""
    from .frame import idea_parts

    table = accepted_table(api.project.store, path_of(api.project))
    rows = {i: r for i, r in table.by_id().items() if table.get(r, "status") == "open"} if table is not None else {}
    if table is None or not rows:
        return None

    def its(part: dict[str, Any]) -> bool:
        run = part.get("run")
        return part.get("workstream") == wid or (run is not None and api._run_workstream(run, api.project.store.run(run).first_data())["id"] == wid)

    covered = [i for i, parts in idea_parts(api).items() if i in rows and any(its(p) for p in parts)]
    return {"items": [{"id": i, "item": table.get(rows[i], "item")} for i in covered], "other_open": len(rows) - len(covered),
            "next": ("ask once which items of the project's list belong to this work: " + ("these, and any others the owner names; " if covered else "")
                     + f"`baton backlog move <ids> --to {wid} --note \"<their words>\"`")}


def _local_date(ts: str) -> str:
    return datetime.fromisoformat(ts.replace("Z", "+00:00")).astimezone().strftime("%Y-%m-%d")


def _declined(events: list[Any], offer: str, list_id: str) -> bool:
    return any(e.type == "human_decision" and e.data.get("kind") == "backlog" and e.data.get("decision") == "decline"
               and e.data.get("offer") == offer and e.data.get("list") == list_id for e in events)


def talked(events: Iterable[Any]) -> str | None:
    """The owner's latest answer to talking their ideas through: ``yes``, ``no``, or ``None`` when never asked."""
    found = [e.data.get("decision") for e in events if e.type == "human_decision" and e.data.get("kind") == "elicit"]
    return ("yes" if found[-1] == "accept" else "no") if found else None


def _confirmed(words: dict[str, str]) -> dict[str, Any]:
    from .redact import redact_text

    return {"confirmed": {i: redact_text(w) for i, w in words.items()}} if words else {}


def _more_on(t: Table, row: list[str]) -> str:
    words = " ".join(t.get(row, "item").split())
    return f"More on {t.get(row, 'id')}: {words if len(words) <= 120 else words[:119].rstrip() + '…'}"


def _ask_edit(edit: Edit) -> str:
    if edit.deleted:
        return "the owner deleted the list's file: ask whether to put it back as it was last accepted;"
    dropped = " (a row they deleted stays on the list as dropped)" if edit.removed else ""
    return f"the owner edited the list themselves: say what changed and ask once whether to use it{dropped};"


def clean(text: str) -> str:
    """The owner's words, less a leading ``note:``, which is said to the Director (Decision 0191)."""
    text = _NOTE_LABEL.sub("", text, count=1).rstrip("\n")
    if not text.strip():
        raise EngineError("backlog.empty", "an item needs the owner's words")
    return text


# ---------------------------------------------------------------------------
# A job's update of its body of work's list (the backlog kit, §5.9)
# ---------------------------------------------------------------------------


def _said(why: str, comment: str) -> bool:
    return " ".join(why.split()) in " ".join(comment.split())


def update_problems(base: Table | None, data: bytes | None, output: dict[str, Any], run_id: str, taken: list[str]) -> list[str]:
    """Where a job's new version of the list (``data``; ``None`` when it returned none) differs from ``base``, the
    version it last saw, in a way its result does not say or a job may not do. ``taken``: the items the job took on.

    A job closes items, says why it left one open, and adds items at the end. The words, kind, subject, origin and date of
    an item, the owner's own columns and the order of the rows are not a job's to change."""
    old = base or Table.empty("B")
    if data is None:
        new = old
    else:
        try:
            new = parse(data)
        except BadList as e:
            return [f"the new version can't be read as a list: {p}" for p in e.problems]
    out: list[str] = []
    if data is not None and data[:3] != BOM and not data.isascii():
        out.append("the file does not begin with a UTF-8 byte order mark, so a spreadsheet program would garble its accented characters (in Python: encoding='utf-8-sig')")
    lost = [h or "(unnamed)" for h in old.header if h not in new.header]
    if lost:
        return [*out, f"columns are gone: {', '.join(lost)}; keep every column, the owner's too"]
    if new.header != old.header:
        return [*out, f"the columns must stay as they were, in the same order: {', '.join(old.header)}"]
    if data is not None:
        out += _unescaped(data, new)

    before = old.by_id()
    ids = [new.get(r, "id") for r in new.rows if new.get(r, "id")]
    out += [f"id {i} is used twice" for i in sorted({i for i in ids if ids.count(i) > 1}, key=ids.index)]
    gone = [i for i in before if i not in ids]
    if gone:
        out.append(f"items are gone: {', '.join(gone)}; an item is closed, never removed")
    if out:
        return out
    if [new.get(r, "id") for r in new.rows[:len(old.rows)]] != [old.get(r, "id") for r in old.rows]:
        return ["the rows that were there must stay in their order, with new items after them"]

    says = {k: [x for x in output.get(k) or [] if isinstance(x, dict)] for k in ("closed", "left_open", "added")}
    closed = {str(x.get("id")).upper(): str(x.get("why") or "") for x in says["closed"]}
    left = {str(x.get("id")).upper(): str(x.get("why") or "") for x in says["left_open"]}
    out += [f"{i} is in both closed and left_open" for i in closed if i in left]
    out += [f"{i} is in the result but not on the list" for i in (*closed, *left) if i not in before]
    # An item the owner closed meanwhile is no longer the job's to account for (Decision 0252).
    out += [f"this job took on {i} ({old.get(before[i], 'item')[:60]}); say in closed that it is done, or in left_open why not"
            for i in taken if i in before and old.get(before[i], "status") == "open" and i not in closed and i not in left]
    for was, now in zip(old.rows, new.rows):
        i = old.get(was, "id")
        mine = old.get(was, "status") == "done" and old.get(was, "closed_by") == run_id  # closed by an earlier version of this update
        changed = [h or "(unnamed)" for h, a, b in zip(old.header, was, now) if a != b]
        may = {"status", "closed_by", "comment"} if i in closed else {"comment"} if i in left else set()
        wrong = [h for h in changed if h not in may]
        name = i or "a row that is not an item"
        if wrong:
            out.append(f"{name}: {', '.join(wrong)} changed" + ("" if may else ", and the result does not name it") +
                       "; a job may close an item or say why it is left open, nothing else")
            continue
        if i not in closed and i not in left:
            continue
        if old.get(was, "status") != "open" and not mine:
            out.append(f"{i} was already {old.get(was, 'status')}; leave it as it is, and out of the result")
            continue
        if i in closed and (new.get(now, "status"), new.get(now, "closed_by")) != ("done", run_id):
            out.append(f"{i} is in closed: set its status to done and its closed_by to {run_id}")
        comment = new.get(now, "comment")
        if not _said(closed.get(i, left.get(i, "")), comment):
            out.append(f"{i}: its comment must hold the reason the result gives")
        if not _said(old.get(was, "comment"), comment):
            out.append(f"{i}: its comment was {old.get(was, 'comment')!r}; keep that and write after it")
    return out + _added_problems(old, new, says["added"], run_id)


def _added_problems(old: Table, new: Table, added: list[dict[str, Any]], run_id: str) -> list[str]:
    out = []
    source = f"job {run_id}"
    there = [old.get(r, "item").strip() for r in old.rows if old.get(r, "source") == source]  # from an earlier version of this update
    todo = [a for a in added if str(a.get("item") or "").strip() not in there]
    rows = new.rows[len(old.rows):]
    if len(rows) != len(todo):
        out.append(f"the file adds {len(rows)} items and the result's added names {len(todo)}; they must be the same, in the same order")
    n = _number(next_id(old, "B"), "B")
    for k, (r, a) in enumerate(zip(rows, todo)):
        want = {"id": f"B{n + k}", "item": str(a.get("item") or "").strip(), "kind": "", "status": "open", "about": str(a.get("about") or "").strip(),
                "source": source, "closed_by": ""}
        name = f"the new item {want['item'][:40]!r}"
        out += [f"{name}: {c} must be {v!r}" if v else f"{name}: leave {c} empty" for c, v in want.items() if new.get(r, c).strip() != v]
        if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", new.get(r, "added")):
            out.append(f"{name}: added must be today's date, YYYY-MM-DD")
        if not _said(str(a.get("why") or ""), new.get(r, "comment")):
            out.append(f"{name}: its comment must hold the reason the result gives")
        out += [f"{name}: leave the owner's column {c!r} empty" for c, i in new.extras().items() if r[i]]
    return out


def _unescaped(data: bytes, table: Table) -> list[str]:
    """Words a spreadsheet program would run as a formula, written without the apostrophe that stops it."""
    raw = _cells(_decode(data))
    cols = {i: c for c in TEXT if (i := table.col(c)) is not None}
    bad = {c for r in raw[1:] for i, c in cols.items() if i < len(r) and re.match(r"[=+\-@]", r[i])}
    return [f"in {c}, text that begins with =, +, - or @ needs an apostrophe in front, or a spreadsheet program runs it as a formula" for c in sorted(bad)]


def check_update(ctx: Any, step_path: str) -> list[str]:
    """``baton backlog check --result``: :func:`update_problems` for the latest result of ``step_path``, in a script gate."""
    import json

    from .handoff import role_target, seen

    recipe = ctx.recipe.recipe
    out = output_of(recipe)
    if out is None or not out.from_.startswith(f"steps.{step_path}.artifacts."):
        return [f"{step_path} hands on no {ROLE} record of type {MEDIA_TYPE}, so there is no list to check"]
    events, cas = ctx.log.events(), ctx.log.cas
    sub = next((e for e in reversed(events) if e.type == "result_submitted" and e.step_path == step_path), None)
    if sub is None or not sub.data.get("result_sha256"):
        return [f"{step_path} has no submitted result"]
    result = json.loads(cas.read(sub.data["result_sha256"]).decode("utf-8-sig"))
    output = result.get("output") if isinstance(result, dict) else None
    if not isinstance(output, dict):
        return [f"{step_path}: its result has no output"]
    _, sha = seen(ctx, ROLE, role_target(ctx, out))
    reg = (sub.data.get("artifacts") or {}).get(out.from_.partition(".artifacts.")[2])
    inputs = json.loads(cas.read(ctx.record().started["inputs_sha256"]))
    taken = [str(i).upper() for i in inputs.get("backlog_items") or []] if isinstance(inputs, dict) else []
    return update_problems(parse(cas.read(sha)) if sha else None, cas.read(reg["sha256"]) if reg and reg.get("sha256") else None,
                           output, ctx.run_id, taken)


def update_shown(ctx: Any, step_path: str, handed_on: bool) -> dict[str, Any] | None:
    """For the owner's approval at ``step_path``: what the job did to its list, with the items' words. ``handed_on``:
    whether this approval hands records on; else only the step that updated the list shows it."""
    import json

    out = output_of(ctx.recipe.recipe)
    if out is None:
        return None
    from .handoff import role_target, seen

    producer = out.from_.removeprefix("steps.").split(".", 1)[0]
    if producer != step_path and not (handed_on and out.accept is not None and out.accept.at == step_path):
        return None
    sub = next((e for e in reversed(ctx.log.events()) if e.type == "result_submitted" and e.step_path == producer), None)
    if sub is None or not sub.data.get("result_sha256"):
        return None
    output = json.loads(ctx.log.cas.read(sub.data["result_sha256"]).decode("utf-8-sig")).get("output")
    if not isinstance(output, dict):
        return None
    _, sha = seen(ctx, ROLE, role_target(ctx, out))
    table = parse(ctx.log.cas.read(sha)) if sha else Table.empty("B")
    words = {i: table.get(r, "item") for i, r in table.by_id().items()}
    said = {k: [{"id": x["id"], "item": words.get(str(x["id"]).upper(), ""), "why": x.get("why", "")} for x in output.get(k) or []]
            for k in ("closed", "left_open")}
    return {**said, "added": [{k: a[k] for k in ("item", "about", "why") if a.get(k)} for a in output.get("added") or []]}
