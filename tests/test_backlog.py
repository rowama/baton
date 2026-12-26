"""The project's list of ideas and requirements (change 2026-12-backlog; Decisions 0249, 0250, 0252; §10.4, §13.1)."""

from __future__ import annotations

import csv
import io
import json
from pathlib import Path

import pytest

from baton import backlog
from baton.backlog import BOM, COLUMNS, BadList, Table, dump, parse, reconcile
from projectkit import Cli, git, make_git_project, make_home

REL = "docs/backlog/project.csv"
TODAY = "2026-12-25"


def table(*items: dict, extra: tuple[str, ...] = ()) -> Table:
    t = Table([*COLUMNS, *extra], [])
    for n, it in enumerate(items, 1):
        row = {"id": f"P{n}", "status": "open", "source": "owner", "added": "2026-12-01", **it}
        t.rows.append([row.get(c, "") for c in t.header])
    return t


def edited(t: Table, **cells: str) -> Table:
    """A copy of ``t`` with ``P1``'s cells changed."""
    new = parse(dump(t))
    for c, v in cells.items():
        new.set(new.by_id()["P1"], c, v)
    return new


# -- the file -------------------------------------------------------------------


@pytest.mark.parametrize("words", [
    "Café, señor \"quoted\"; semicolon", "=SUM(A1)", "+1 machine", "- a dash", "@home", "'=already quoted", "'plain apostrophe",
    "two\nlines\n\nand a gap", "x" * 200_000,
])
def test_words_survive_the_file_exactly(words):
    t = table({"item": words, "comment": words})
    data = dump(t)
    assert data.startswith(BOM) and parse(data).rows == t.rows
    cell = next(csv.DictReader(io.StringIO(data.decode("utf-8-sig"), newline="")))["item"]
    assert cell[0] not in "=+-@"  # nothing a spreadsheet would run


def _as(t: Table, *, sep=",", encoding="utf-8", eol="\r\n") -> bytes:
    buf = io.StringIO(newline="")
    csv.writer(buf, delimiter=sep, lineterminator=eol).writerows([t.header, *t.rows])
    return buf.getvalue().encode(encoding)


@pytest.mark.parametrize("how", [{}, {"sep": ";"}, {"sep": "\t", "encoding": "utf-16"}, {"encoding": "utf-8-sig"}, {"encoding": "cp1252"},
                                 {"eol": "\n"}, {"sep": ";", "encoding": "cp1252"}])
def test_what_a_spreadsheet_saves_is_read_as_no_edit(how):
    t = table({"item": "Café on the corner, by June; or later", "about": "sites"}, {"item": "Two\nlines", "kind": "requirement"})
    merged, edit = reconcile(t, parse(_as(t, **how)), "P", TODAY)
    assert not edit and merged.rows == t.rows


def test_rewritten_dates_blank_rows_and_case_are_not_edits():
    t = table({"item": "One"}, {"item": "Two"})
    living = parse(dump(t))
    for r in living.rows:
        living.set(r, "added", "12/1/2026")
    living.rows.insert(1, [""] * len(living.header))
    text = _as(living).decode().replace("id,item,kind,status", "ID,Item,Kind,Status").replace(",open,", ",Open,").replace("P2,", "p2,")
    merged, edit = reconcile(t, parse(text.encode()), "P", TODAY)
    assert not edit
    assert {merged.get(r, "added") for r in merged.items()} == {"2026-12-01"}
    assert not any(merged.rows[1])  # the blank row stays where the owner put it


def test_the_owners_columns_and_order_survive_and_are_an_edit():
    t = table({"item": "One"}, {"item": "Two"}, {"item": "Three"})
    h = ["priority", "item", "id", *[c for c in COLUMNS if c not in ("id", "item")]]
    rows = [[{"P1": "low", "P2": "high", "P3": ""}[t.get(r, "id")], *(t.get(r, c) for c in h[1:])] for r in reversed(t.rows)]
    merged, edit = reconcile(t, parse(_as(Table(h, rows))), "P", TODAY)
    assert edit.reordered and edit.columns == {"added": ["priority"]} and not (edit.added or edit.changed or edit.removed)
    assert merged.header == h and [merged.get(r, "id") for r in merged.rows] == ["P3", "P2", "P1"]
    again, none = reconcile(merged, parse(dump(merged)), "P", TODAY)
    assert not none and again.header == h and [r[0] for r in again.rows] == ["", "high", "low"]
    changed = parse(dump(merged))
    changed.rows[0][0] = "medium"
    assert reconcile(merged, changed, "P", TODAY)[1].changed == [
        {"id": "P3", "item": "Three", "fields": {"priority": {"before": "", "after": "medium"}}}]


def test_new_rows_get_the_next_id_and_deleted_ones_come_back_dropped():
    t = table({"item": "One"}, {"item": "Two"}, {"item": "Three", "status": "done", "closed_by": "owner"})
    living = parse(dump(t))
    del living.rows[1:]
    living.rows.append([{"item": "Typed in"}.get(c, "") for c in living.header])
    merged, edit = reconcile(t, living, "P", TODAY)
    assert [x["id"] for x in edit.removed] == ["P2", "P3"] and [x["id"] for x in edit.added] == ["P4"]
    got = {i["id"]: i for i in map(merged.describe, merged.items())}
    assert list(got) == ["P1", "P2", "P3", "P4"]
    assert (got["P2"]["status"], got["P2"]["closed_by"]) == ("dropped", "owner") and got["P3"]["status"] == "done"
    assert (got["P4"]["status"], got["P4"]["source"], got["P4"]["added"]) == ("open", "owner", TODAY)


def test_batons_own_columns_are_put_back_and_said():
    t = table({"item": "One", "status": "placed", "placed_in": "app B4"})
    merged, edit = reconcile(t, edited(t, source="me", placed_in=""), "P", TODAY)
    assert {(p["id"], p["column"]) for p in edit.put_back} == {("P1", "source"), ("P1", "placed_in")} and merged.rows == t.rows
    without = parse(dump(t))
    i = without.header.index("source")
    without = Table([h for h in without.header if h != "source"], [[c for k, c in enumerate(r) if k != i] for r in without.rows])
    merged, edit = reconcile(t, without, "P", TODAY)
    assert edit.put_back == [{"column": "source"}] and merged.get(merged.rows[0], "source") == "owner"


def test_the_owner_closes_and_reopens_in_the_file():
    t = table({"item": "One"})
    done, edit = reconcile(t, edited(t, status="Done".lower()), "P", TODAY)
    assert edit.changed[0]["fields"] == {"status": {"before": "open", "after": "done"}} and done.get(done.rows[0], "closed_by") == "owner"
    again, _ = reconcile(done, edited(done, status="open"), "P", TODAY)
    assert again.get(again.rows[0], "closed_by") == ""


@pytest.mark.parametrize(("change", "says"), [
    ({"id": "P2"}, "item P2 is in the list twice"), ({"id": "P9"}, "P9 is not an id Baton gave"), ({"status": "finished"}, "use open, done or dropped"),
    ({"status": "placed"}, "use open, done or dropped"), ({"item": " "}, "item P1 has no words"), ({"kind": "idea"}, "leave it empty or write requirement"),
])
def test_an_edit_that_breaks_an_item_is_refused_in_plain_words(change, says):
    t = table({"item": "One"}, {"item": "Two"})
    with pytest.raises(BadList, match=says):
        reconcile(t, edited(t, **change), "P", TODAY)


@pytest.mark.parametrize("data", [b"", b"\n\n", b"id,words\nP1,x\n", b"id,item,item\nP1,x,y\n"])
def test_a_file_that_is_not_a_list_is_refused(data):
    with pytest.raises(BadList) as e:
        parse(data)
    assert e.value.code == "backlog.unreadable"


def test_a_lost_id_column_is_refused():
    t = table({"item": "One"})
    with pytest.raises(BadList, match="the 'id' column is gone"):
        reconcile(t, parse(b"item,status\nOne,open\n"), "P", TODAY)


def test_old_notes_are_read_one_item_per_note():
    text = (f"# Notes\n\n{backlog._NOTES_INTRO}\n\n## 2026-11-05 09:30\n\nPermits for the *corner* site\n  before May.\n"
            "\n## 2026-11-06 10:00\n\nSecond.\n\n## My own heading\n\nstays with it\n")
    got = backlog.read_notes(text)
    assert [(i["item"], i["source"], i["added"]) for i in got] == [
        ("Permits for the *corner* site\n  before May.", "note 2026-11-05 09:30", "2026-11-05"),
        ("Second.\n\n## My own heading\n\nstays with it", "note 2026-11-06 10:00", "2026-11-06")]
    assert [i["item"] for i in backlog.read_notes("# Notes\n\nOn top.\n\n" + text[8:])] == ["On top.", *(i["item"] for i in got)]


# -- the calls ------------------------------------------------------------------


@pytest.fixture
def bare(tmp_path):
    project = make_git_project(tmp_path / "proj")
    cli = Cli(project, make_home(tmp_path / "home"))
    cli.run("init", str(project), "--bare")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "Adopt Baton")
    return cli, project


def items(out: dict) -> dict[str, dict]:
    return {i["id"]: i for i in out["items"]}


def log(project: Path) -> list[dict]:
    return [json.loads(x) for x in (project / ".baton" / "project" / "events.jsonl").read_text(encoding="utf-8").splitlines()]


def text_of(cli: Cli, *args: str) -> str:
    """What a person sees: the command without --json."""
    from typer.testing import CliRunner

    from baton.cli import app

    return CliRunner(env={"BATON_HOME": str(cli.home), "BATON_DIRECTOR": cli.director, "BATON_PROJECT": str(cli.project)}).invoke(app, list(args)).stdout


def clean(project: Path) -> bool:
    return git(project, "status", "--porcelain").strip() == ""


@pytest.mark.slow
def test_the_first_item_creates_the_list_with_no_recipe(bare):
    cli, project = bare
    assert cli.run("backlog")["state"] == "none" and not (project / REL).exists()
    out = cli.run("backlog", "add", "note: Ask the council about\n  permits — before May.")
    assert out["created"] and out["path"] == REL and out["items"][0]["item"] == "Ask the council about\n  permits — before May."
    second = cli.run("backlog", "add", "It must work offline", "--requirement", "--about", "machines")
    assert second["items"][0]["id"] == "P2" and "created" not in second
    got = cli.run("backlog")
    assert got["state"] == "kept" and got["open"] == 2 and items(got)["P2"]["kind"] == "requirement" and "edited" not in got
    assert clean(project) and cli.run("check")["ok"]
    decisions = [e["data"] for e in log(project) if e["type"] == "human_decision"]
    assert [(d["kind"], d["decision"], d["ids"]) for d in decisions] == [("backlog", "add", ["P1"]), ("backlog", "add", ["P2"])]
    doc = next(d for d in cli.run("documents")["documents"] if d["path"] == REL)
    assert (doc["media_type"], doc["format"], doc["version"], doc["state"]) == ("text/csv", 1, 2, "unchanged")
    assert cli.run("backlog", "add", "note:  ", expect=1)["error"] == "backlog.empty"
    assert cli.run("backlog", "add", expect=1)["error"] == "backlog.one_source"
    assert cli.run("backlog", "add", "x", "--to", "app", expect=1)["error"] == "backlog.unknown_list"
    assert cli.run("attest", REL, "--note", "Fine.", expect=1)["error"] == "attest.is_list"


@pytest.mark.slow
def test_close_and_mark(bare):
    cli, project = bare
    for w in ("One", "Two", "Three"):
        cli.run("backlog", "add", w)
    cli.run("backlog", "mark", "P1", "p3", "--requirement", "yes", "--note", "Those two are musts.")
    cli.run("backlog", "close", "P2", "dropped", "--note", "Too costly.")
    got = items(cli.run("backlog"))
    assert [got[i].get("kind") for i in ("P1", "P2", "P3")] == ["requirement", None, "requirement"]
    assert (got["P2"]["status"], got["P2"]["comment"], got["P2"]["closed_by"]) == ("dropped", "Too costly.", "owner")
    cli.run("backlog", "mark", "P1", "--requirement", "no", "--note", "Not that one.")
    assert "kind" not in items(cli.run("backlog"))["P1"]
    assert cli.run("backlog", "mark", "P1", "--requirement", "no", "--note", "Again.")["changed"] is False
    assert cli.run("backlog", "close", "P2", "done", "--note", "x", expect=1)["error"] == "backlog.closed_item"
    assert cli.run("backlog", "close", "P9", "done", "--note", "x", expect=1)["error"] == "backlog.unknown_item"
    assert cli.run("backlog", "close", "P1", "placed", "--note", "x", expect=1)["error"] == "backlog.bad_status"
    assert cli.run("backlog", "close", "P1", "done", "--note", " ", expect=1)["error"] == "backlog.note_required"
    assert clean(project)


@pytest.mark.slow
def test_an_owners_edit_is_said_and_used_only_on_their_yes(bare):
    cli, project = bare
    cli.run("backlog", "add", "One")
    cli.run("backlog", "add", "Two")
    f = project / REL
    f.write_bytes(_as(edited(parse(f.read_bytes()), item="One, reworded €"), sep=";", encoding="cp1252"))
    mine = f.read_bytes()
    seen = cli.run("backlog")
    assert items(seen)["P1"]["item"] == "One" and seen["edited"]["changed"][0]["fields"]["item"]["after"] == "One, reworded €" and "ask once" in seen["next"]
    for args in (("add", "Three"), ("close", "P2", "done", "--note", "Did it."), ("mark", "P2", "--requirement", "yes", "--note", "Must.")):
        out = cli.run("backlog", *args, expect=4)
        assert out["changed"] is False and out["edited"]["changed"][0]["id"] == "P1"
    assert f.read_bytes() == mine
    out = cli.run("backlog", "add", "Three", "--accept-edits", "Yes, use my change.")
    assert out["accepted_edits"]["changed"] and out["items"][0]["id"] == "P3"
    assert [i["item"] for i in cli.run("backlog")["items"]] == ["One, reworded €", "Two", "Three"] and clean(project)
    # A deleted row stays on the list, as dropped; a deleted file is put back.
    t = parse(f.read_bytes())
    t.rows.pop(1)
    f.write_bytes(dump(t))
    assert cli.run("backlog", "accept", "--note", "Yes, I took it out.")["accepted_edits"]["removed"] == [{"id": "P2", "item": "Two"}]
    assert items(cli.run("backlog"))["P2"]["status"] == "dropped"
    good = f.read_bytes()
    f.unlink()
    assert cli.run("backlog", "add", "Four", expect=4)["edited"] == {"deleted": True}
    cli.run("backlog", "accept", "--note", "Oops, put it back.")
    assert f.read_bytes() == good
    assert cli.run("backlog", "accept", "--note", "And now?")["changed"] is False


@pytest.mark.slow
def test_a_list_the_owner_wrote_first_is_accepted_on_their_yes(bare):
    cli, project = bare
    (project / REL).parent.mkdir(parents=True)
    (project / REL).write_text("item,who\nA drain,Dana\nA light,\n", encoding="utf-8")
    assert len(cli.run("backlog")["edited"]["added"]) == 2
    cli.run("backlog", "accept", "--note", "Yes, that's my list.")
    got = items(cli.run("backlog"))
    assert got["P1"]["item"] == "A drain" and got["P1"]["own_columns"] == {"who": "Dana"} and list(got) == ["P1", "P2"]


@pytest.mark.slow
def test_an_item_waits_in_the_log_while_the_file_is_open(bare):
    cli, project = bare
    cli.run("backlog", "add", "One")
    lock = project / "docs" / "backlog" / ".~lock.project.csv#"  # what LibreOffice leaves beside an open file
    lock.write_text("x", encoding="utf-8")
    before = (project / REL).read_bytes()
    held = cli.run("backlog", "add", "Two, given while it was open", "--requirement")
    assert held["held"] and "open in a spreadsheet program" in held["why"] and (project / REL).read_bytes() == before
    for view in ("backlog", "board"):
        (w,) = cli.run(view)["backlog_waiting"]
        assert w["list"] == "project" and w["item"] == "Two, given while it was open" and w["since"]
    assert "Waiting to be added to the project list: Two, given while it was open (the list is open" in text_of(cli, "board")
    assert cli.run("backlog", "close", "P1", "done", "--note", "x", expect=1)["error"] == "backlog.not_free"
    from baton import summary
    from baton.store import Store

    (w,) = summary.build(Store(project))["backlog_waiting"]
    assert set(w) == {"list", "why", "since"}  # metadata only: the words stay in the record
    lock.unlink()
    out = cli.run("backlog")
    assert out["written"] == ["P2"] and "backlog_waiting" not in out and items(out)["P2"]["kind"] == "requirement"
    assert "backlog_waiting" not in cli.run("board") and "written" not in cli.run("backlog")
    assert [e["type"] for e in log(project) if e["type"].startswith("backlog_")] == ["backlog_held", "backlog_written"]
    assert clean(project) and cli.run("check")["ok"]


@pytest.mark.slow
def test_an_item_waits_when_the_write_fails_or_the_file_is_broken(bare, monkeypatch):
    from baton import publish

    cli, project = bare
    cli.run("backlog", "add", "One")
    real = publish.write_file

    def locked(path, data):
        if path.name == "project.csv":
            raise PermissionError(13, "in use")
        real(path, data)

    monkeypatch.setattr(publish, "write_file", locked)
    assert cli.run("backlog", "add", "Two")["held"] is True
    monkeypatch.setattr(publish, "write_file", real)
    f = project / REL
    good = f.read_bytes()
    f.write_bytes(good + b"P1,Copied row,,open,,,,,,\n")
    out = cli.run("backlog", "add", "Three", expect=4)
    assert out["held"] and out["problems"] == ["item P1 is in the list twice"]
    seen = cli.run("backlog")
    assert seen["problems"] == ["item P1 is in the list twice"] and len(seen["backlog_waiting"]) == 2
    assert cli.run("backlog", "accept", "--note", "Yes.", expect=1)["error"] == "backlog.bad_edit"
    f.write_bytes(good)
    out = cli.run("backlog", "add", "Four")
    assert out["written"] == ["P2", "P3"] and out["items"][0]["id"] == "P4"
    assert [i["item"] for i in cli.run("backlog")["items"]] == ["One", "Two", "Three", "Four"]


@pytest.mark.slow
def test_items_from_a_file(bare, tmp_path):
    cli, project = bare
    f = tmp_path / "ideas.txt"
    f.write_text("- A drain\n\n* A light\n3 machines\n", encoding="utf-8")
    cli.run("backlog", "add", "--from", str(f))
    c = tmp_path / "ideas.csv"
    c.write_text("Item;Kind;Owner\nCard payments;requirement;Dana\nCash;;\n", encoding="utf-8")
    out = cli.run("backlog", "add", "--from", str(c), "--about", "payments")
    assert out["columns_left_out"] == ["Owner"]
    got = cli.run("backlog")["items"]
    assert [i["item"] for i in got] == ["A drain", "A light", "3 machines", "Card payments", "Cash"]
    assert got[3]["kind"] == "requirement" and got[4]["about"] == "payments"
    c.write_text("What,Who\nx,y\n", encoding="utf-8")
    assert cli.run("backlog", "add", "--from", str(c), expect=1)["error"] == "backlog.no_item_column"
    assert cli.run("backlog", "add", "--from", str(tmp_path / "none.csv"), expect=1)["error"] == "backlog.no_file"
    (tmp_path / "book.xlsx").write_bytes(b"PK\0\0")
    assert cli.run("backlog", "add", "--from", str(tmp_path / "book.xlsx"), expect=1)["error"] == "backlog.not_text"


def _old_notes(project: Path) -> str:
    """A project from before the list: a notes file and its events."""
    from baton.store import Store

    text = "# Notes\n\n" + backlog._NOTES_INTRO + "\n\n## 2026-11-05 09:30\n\nAsk Dana.\n\n## 2026-11-06 10:00\n\n=not a formula\n"
    (project / "docs").mkdir(exist_ok=True)
    (project / "docs" / "notes.md").write_text(text, encoding="utf-8")
    Store(project).project_log().append("note_recorded", actor="human", data={"text": "Ask Dana.", "at": "2026-11-05 09:30",
                                                                                        "path": "docs/notes.md"})
    git(project, "add", "-A")
    git(project, "commit", "-qm", "notes")
    return text


@pytest.mark.slow
def test_an_old_notes_file_is_offered_once_and_brought_in_word_for_word(bare):
    cli, project = bare
    text = _old_notes(project)
    seen = cli.run("backlog")
    assert seen["old_notes"] == {"path": "docs/notes.md", "notes": 2} and "offer once" in seen["next"]
    cli.run("backlog", "add", "--from", "docs/notes.md")
    got = cli.run("backlog")
    assert [(i["item"], i["source"], i["added"]) for i in got["items"]] == [
        ("Ask Dana.", "note 2026-11-05 09:30", "2026-11-05"), ("=not a formula", "note 2026-11-06 10:00", "2026-11-06")]
    assert "old_notes" not in got and (project / "docs" / "notes.md").read_text(encoding="utf-8") == text
    assert cli.run("backlog", "add", "--from", "docs/notes.md", expect=1)["error"] == "backlog.nothing_to_add"
    assert cli.run("check")["ok"]


@pytest.mark.slow
def test_a_no_is_recorded_so_nobody_offers_again(bare):
    cli, project = bare
    _old_notes(project)
    cli.run("backlog", "decline", "--old-notes", "--note", "Leave my notes.")
    cli.run("backlog", "decline", "--note", "No list, thanks.")
    seen = cli.run("backlog")
    assert seen["state"] == "declined" and "old_notes" not in seen and "next" not in seen and clean(project)
    assert cli.run("backlog", "add", "Changed my mind")["created"] and cli.run("backlog")["state"] == "kept"


@pytest.mark.slow
def test_project_is_not_a_body_of_work_and_the_path_can_be_mapped(bare):
    cli, project = bare
    assert cli.run("workstream", "set", "project", "--name", "X", "--recipe", "fit-check", "--note", "x", expect=1)["error"] == "workstream.invalid"
    y = project / ".baton" / "project.yaml"
    y.write_text(y.read_text(encoding="utf-8").replace("backlog: docs/backlog", "backlog: planning"), encoding="utf-8")
    assert cli.run("backlog", "add", "One")["path"] == "planning/project.csv" and (project / "planning" / "project.csv").is_file()


@pytest.mark.slow
def test_what_the_commands_print(bare):
    cli, project = bare
    assert "No list yet" in text_of(cli, "backlog")
    assert text_of(cli, "backlog", "add", "One", "--about", "doors").splitlines() == ["Added: P1 One", f"The list is {REL}"]
    assert text_of(cli, "backlog").splitlines() == ["P1 [open] One (about: doors)"]
    f = project / REL
    f.write_text(f.read_text(encoding="utf-8-sig").replace("One", "Won") + ",New,,,,,,,,\n", encoding="utf-8")
    shown = text_of(cli, "backlog")
    assert "  added P2: New" in shown and "  P1 item: One -> Won" in shown
    assert "Nothing changed" in text_of(cli, "backlog", "close", "P1", "done", "--note", "x")
    assert text_of(cli, "backlog", "accept", "--note", "Yes.").startswith("Accepted the owner's edits:")
    assert text_of(cli, "backlog", "mark", "P1", "--requirement", "yes", "--note", "Must.").strip() == "A requirement: P1 Won"


# -- drawing out ideas (change 2026-12-idea-elicitation; Decisions 0251, 0253) -----


@pytest.mark.slow
def test_an_item_the_director_worded_needs_the_owners_yes(bare):
    cli, project = bare
    assert cli.run("backlog", "add", "Staff only", "--source", "talk", expect=1)["error"] == "backlog.confirm_required"
    assert cli.run("backlog", "add", "Staff only", "--source", "talk", "--confirmed", " ", expect=1)["error"] == "backlog.confirm_required"
    assert cli.run("backlog", "add", "Staff only", "--confirmed", "Yes.", expect=1)["error"] == "backlog.confirm_without_talk"
    assert cli.run("backlog", "add", "Staff only", "--source", "me", expect=1)["error"] == "backlog.bad_source"
    assert not (project / REL).exists() and cli.run("backlog")["state"] == "none"
    cli.run("backlog", "add", "Only for us")
    (it,) = cli.run("backlog", "add", "Only staff may use it", "--source", "talk", "--confirmed", "Yes, that's it.")["items"]
    assert it["id"] == "P2" and it["source"] == "talk" and items(cli.run("backlog"))["P1"]["source"] == "owner"
    said = [e["data"] for e in log(project) if e["type"] == "human_decision" and e["data"]["kind"] == "backlog"]
    assert "confirmed" not in said[0] and said[1]["confirmed"] == {"P2": "Yes, that's it."} and said[1]["note"] == "Only staff may use it"
    assert "P2 [open] Only staff may use it (worded by the assistant, confirmed by the owner)" in text_of(cli, "backlog")
    assert clean(project)


@pytest.mark.slow
def test_a_detail_is_a_new_item_that_names_the_first_by_its_words(bare, tmp_path):
    cli, project = bare
    cli.run("backlog", "add", "A booking page")
    (it,) = cli.run("backlog", "add", "The booking page must work offline", "--detail-of", "p1")["items"]
    assert it["comment"] == "More on P1: A booking page" and it["source"] == "owner"
    assert items(cli.run("backlog"))["P1"]["item"] == "A booking page"
    before = (project / REL).read_bytes()
    assert cli.run("backlog", "add", "x", "--detail-of", "P9", expect=1)["error"] == "backlog.unknown_item"
    f = tmp_path / "more.txt"
    f.write_text("One\n", encoding="utf-8")
    assert cli.run("backlog", "add", "--from", str(f), "--detail-of", "P1", expect=1)["error"] == "backlog.one_item"
    assert (project / REL).read_bytes() == before
    cli.run("backlog", "add", "long " * 60)
    (it,) = cli.run("backlog", "add", "More", "--detail-of", "P3")["items"]
    assert it["comment"].endswith("…") and len(it["comment"]) < 140


@pytest.mark.slow
def test_an_item_that_waits_keeps_its_source_its_comment_and_the_yes(bare):
    cli, project = bare
    cli.run("backlog", "add", "A booking page")
    lock = project / "docs" / "backlog" / ".~lock.project.csv#"
    lock.write_text("x", encoding="utf-8")
    assert cli.run("backlog", "add", "x", "--detail-of", "P9", expect=1)["error"] == "backlog.unknown_item"
    assert cli.run("backlog", "add", "It must work offline", "--source", "talk", "--confirmed", "Right.", "--detail-of", "P1")["held"]
    for view in ("backlog", "board"):
        (w,) = cli.run(view)["backlog_waiting"]
        assert w["source"] == "talk" and w["comment"] == "More on P1: A booking page" and "confirmed" not in w
    lock.unlink()
    it = items(cli.run("backlog"))["P2"]
    assert it["source"] == "talk" and it["comment"] == "More on P1: A booking page"
    said = [e["data"] for e in log(project) if e["type"] == "human_decision"][-1]
    assert said["ids"] == ["P2"] and said["confirmed"] == {"P2": "Right."}


@pytest.mark.slow
def test_the_offer_to_talk_is_recorded_and_a_yes_returns_the_guide(bare, monkeypatch):
    import asyncio

    from mcp import Client

    from baton.mcp_server import build_server

    cli, project = bare
    cli.run("backlog", "add", "A booking page")
    assert "talk" not in cli.run("backlog")
    assert cli.run("backlog", "talk", "maybe", "--note", "x", expect=1)["error"] == "backlog.bad_answer"
    no = cli.run("backlog", "talk", "no", "--note", "Just the pieces.")
    assert "guide" not in no and cli.run("backlog")["talk"] == "no" and clean(project)
    yes = cli.run("backlog", "talk", "yes", "--note", "Actually, let's talk.")  # they may ask at any time
    assert yes["guide"].startswith("# Drawing out the owner's ideas") and cli.run("backlog")["talk"] == "yes"
    said = [e["data"] for e in log(project) if e["type"] == "human_decision" and e["data"]["kind"] == "elicit"]
    assert [(d["decision"], d["note"]) for d in said] == [("decline", "Just the pieces."), ("accept", "Actually, let's talk.")]
    assert text_of(cli, "backlog", "talk", "yes", "--note", "Yes.").startswith("# Drawing out the owner's ideas")
    monkeypatch.setenv("BATON_HOME", str(cli.home))

    async def main():
        async with Client(build_server(project, cli.director)) as c:
            return await c.call_tool("backlog_talk", {"answer": "yes", "note": "Yes."})

    assert json.loads(asyncio.run(main()).content[0].text)["guide"] == yes["guide"]
