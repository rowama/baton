"""Moving items to a body of work's own list, choosing them for a job, and an item changed after work began on it
(change 2026-12-backlog, slice 4; §8.9, §10.4, §13.1; Decision 0252, item 4)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baton import item_changes
from baton.backlog import parse
from baton.packet import EngineError
from projectkit import git, packet_dir, write_result
from runkit import OBJ, make_recipe
from test_backlog import REL, log
from test_backlog_kit import SHOP, _close, _items, _recipe, _start, _updated, shop  # noqa: F401  (a fixture)
from test_conversation import manual, status
from test_frame_ideas import ITEMS, listed, output  # noqa: F401  (a fixture)
from test_frame_ideas import _start as _framing
from test_record_acceptance import NOTE, _do, _events, _project

pytestmark = pytest.mark.slow


def _refused(code: str, call) -> str:
    with pytest.raises(EngineError) as e:
        call()
    assert e.value.code == code, str(e.value)
    return str(e.value)


def _edit(root: Path, old: str, new: str, rel: str = SHOP) -> None:
    """The owner's own edit in their spreadsheet program."""
    f = root / rel
    text = f.read_bytes().decode("utf-8")
    assert old in text
    f.write_bytes(text.replace(old, new, 1).encode("utf-8"))


def _clean(root: Path) -> bool:
    return git(root, "status", "--porcelain", "docs", ".baton/project", ".baton/runs").strip() == ""


# ---------------------------------------------------------------------------
# Moving
# ---------------------------------------------------------------------------


def test_items_move_to_a_body_of_works_list_and_the_project_says_where(shop):  # noqa: F811
    api, root = shop
    api.backlog_add("Accept coupons", about="till")
    api.backlog_add("Dark theme")
    out = api.backlog_move(["p1"], "shop", "That is the shop's.")
    assert out["changed"] and out["moved"] == {"P1": "B1"} and _clean(root)
    there, here = _items(api)["B1"], _items(api, "project")
    assert (there["item"], there["about"], there["source"], there["status"]) == ("Accept coupons", "till", "project P1", "open")
    assert there["added"] == here["P1"]["added"]
    assert (here["P1"]["status"], here["P1"]["placed_in"]) == ("placed", "shop B1") and here["P2"]["status"] == "open"
    moves = [e["data"] for e in log(root) if e["type"] == "human_decision" and e["data"]["decision"] == "move"]
    assert len(moves) == 2 and all("That is the shop's." in m["note"] for m in moves)

    _refused("backlog.closed_item", lambda: api.backlog_move(["P1"], "shop", NOTE))
    _refused("backlog.unknown_item", lambda: api.backlog_move(["P9"], "shop", NOTE))
    _refused("backlog.unknown_list", lambda: api.backlog_move(["P2"], "boat", NOTE))
    _refused("backlog.unknown_list", lambda: api.backlog_move(["P2"], "project", NOTE))
    assert "only a requirement" in _refused("backlog.not_requirement", lambda: api.backlog_move(["P2"], "shop", NOTE, keep_open=True))
    assert _items(api, "project")["P2"]["status"] == "open" and list(_items(api)) == ["B1"]


def test_a_requirement_is_given_to_two_bodies_of_work_and_stays_open(shop):  # noqa: F811
    api, root = shop
    api.workstream_set("van", NOTE, name="the van", recipe="shop", records_on=["backlog"])
    api.backlog_add("It must work without a signal", kind="requirement")
    assert api.backlog_move(["P1"], "shop", NOTE, keep_open=True)["moved"] == {"P1": "B1"}
    _refused("backlog.already_there", lambda: api.backlog_move(["P1"], "shop", NOTE, keep_open=True))
    api.backlog_move(["P1"], "van", NOTE, keep_open=True)
    here = _items(api, "project")["P1"]
    assert (here["status"], here["placed_in"]) == ("open", "shop B1; van B1")
    assert _items(api)["B1"]["kind"] == _items(api, "van")["B1"]["kind"] == "requirement"


def test_a_move_asks_about_the_owners_edits_first_and_changes_both_lists_or_neither(shop):  # noqa: F811
    api, root = shop
    api.backlog_add("Accept coupons")
    api.backlog_add("Dark theme", "shop")
    _edit(root, "Accept coupons", "Accept vouchers", REL)
    _edit(root, "Dark theme", "Darker theme")
    out = api.backlog_move(["P1"], "shop", NOTE)
    assert out["needs_owner"] and not out["changed"] and set(out["edits"]) == {"project", "shop"}
    assert list(_items(api)) == ["B1"]
    lock = (root / SHOP).with_name(".~lock.backlog.csv#")
    lock.write_text("x", encoding="utf-8")
    _refused("backlog.not_free", lambda: api.backlog_move(["P1"], "shop", NOTE, accept_edits="Yes, both."))
    lock.unlink()
    assert _items(api, "project")["P1"]["status"] == "open"
    assert api.backlog_move(["P1"], "shop", NOTE, accept_edits="Yes, both.")["moved"] == {"P1": "B2"}
    assert [x["item"] for x in _items(api).values()] == ["Darker theme", "Accept vouchers"]


def test_a_move_that_was_cut_off_is_finished_by_repeating_it(shop, monkeypatch):  # noqa: F811
    from baton import backlog

    api, root = shop
    api.backlog_add("Accept coupons")
    real = backlog.Lists._change

    def cut(self, list_id, *a, **k):
        if list_id == "project":
            raise OSError("cut off")
        return real(self, list_id, *a, **k)

    monkeypatch.setattr(backlog.Lists, "_change", cut)
    with pytest.raises(OSError):
        api.backlog_move(["P1"], "shop", NOTE)
    monkeypatch.undo()
    assert _items(api, "project")["P1"]["status"] == "open" and list(_items(api)) == ["B1"]
    assert api.backlog_move(["P1"], "shop", NOTE)["moved"] == {"P1": "B1"}
    assert list(_items(api)) == ["B1"] and _items(api, "project")["P1"]["placed_in"] == "shop B1"


def test_a_body_of_work_that_starts_a_list_is_offered_the_projects_items(shop):  # noqa: F811
    api, root = shop
    api.workstream_set("van", NOTE, name="the van", recipe="shop")
    assert "move_offer" not in api.workstream_set("van", NOTE, records_on=["backlog"])  # nothing on the project's list
    api.backlog_add("New tyres")
    offer = api.workstream_set("bus", NOTE, name="the bus", recipe="shop", records_on=["backlog"])["move_offer"]
    assert offer["items"] == [] and offer["other_open"] == 1 and "backlog move <ids> --to bus" in offer["next"]
    assert "move_offer" not in api.workstream_set("bus", NOTE, name="the big bus")  # it keeps one already


# ---------------------------------------------------------------------------
# Choosing items for a job
# ---------------------------------------------------------------------------


def test_a_job_takes_items_on_and_no_other_job_can(shop):  # noqa: F811
    api, root = shop
    for w in ("Accept coupons", "Dark theme", "Old idea"):
        api.backlog_add(w, "shop")
    api.backlog_close("B3", "dropped", NOTE, "shop")

    def start(*ids, ws="shop"):
        return api.start(None, {"title": "A job", "backlog_items": list(ids)}, workstream=ws)

    assert "no item B9" in _refused("backlog.unknown_item", lambda: start("B9"))
    assert "already dropped" in _refused("backlog.closed_item", lambda: start("B3"))
    api.workstream_set("van", NOTE, name="the van", recipe="shop")
    assert "the van keeps no list" in _refused("backlog.not_kept", lambda: start("B1", ws="van"))
    assert list(api.project.store.run_ids()) == []

    run = start("b1")["run_id"]
    n = api.dispatch(run, "work", "owner")["attempt"]
    given = packet_dir(root, run, "work", n) / "inputs"
    assert json.loads((given / "backlog_items.json").read_text(encoding="utf-8")) == ["B1"]
    now = _items(api)
    assert now["B1"]["taken_by"] == {"run": run, "title": "A job"} and "taken_by" not in now["B2"]
    assert run in _refused("backlog.taken", lambda: start("B2", "B1"))
    api.abandon(run, "Not now.")
    assert "taken_by" not in _items(api)["B1"] and start("B1")["run_id"]


def test_an_unconfirmed_edit_asks_only_when_the_job_takes_that_item(shop):  # noqa: F811
    api, root = shop
    api.backlog_add("Accept coupons", "shop")
    api.backlog_add("Dark theme", "shop")
    _edit(root, "Dark theme", "Darker theme")
    out = api.start(None, {"title": "A job", "backlog_items": ["B2"]}, workstream="shop")
    assert out["started"] is False and out["run_id"] is None and out["needs_owner"] and out["list"]["touches"] == ["B2"]
    assert list(api.project.store.run_ids()) == []
    out = api.start(None, {"title": "A job", "backlog_items": ["B1"]}, workstream="shop")  # another item: a warning only
    assert out["run_id"] and any("not confirmed" in w for w in out["warnings"])
    second = api.start(None, {"title": "Another", "backlog_items": ["B2"]}, workstream="shop", list_as_accepted=True)
    assert second["run_id"]
    (doc,) = _events(root, second["run_id"], "project_input_bound")[0]["data"]["documents"]
    assert b"Dark theme" in api.project.store.run(second["run_id"]).cas.read(doc["sha256"])


# ---------------------------------------------------------------------------
# An item changed after work began on it
# ---------------------------------------------------------------------------


@pytest.fixture
def job(shop, tmp_path):  # noqa: F811
    """A body of work whose jobs also have a step that reads nothing of the list (``paint``)."""
    api, root = shop

    def change(doc: dict) -> None:
        doc["steps"].insert(1, {"id": "paint", "output_schema": "schemas/out.json"})
        doc["steps"][-1]["depends_on"] = ["work", "paint", "close"]

    pkg = _recipe(tmp_path / "recipe2", change)
    f = pkg / "recipe.yaml"
    f.write_text(f.read_text(encoding="utf-8").replace("id: shop", "id: decor", 1), encoding="utf-8")
    api.vendor(str(pkg))
    api.workstream_set("shop", NOTE, recipe="decor")
    api.backlog_add("Accept coupons", "shop")
    api.backlog_add("Dark theme", "shop")
    return api, root


def _items_asked(api, run: str) -> list[dict]:
    return [p for p in api.status(run)["pending_decisions"] if p["kind"] == "backlog_item"]


def test_a_changed_item_holds_only_the_steps_that_read_it(job):
    api, root = job
    run = _start(api)
    api.backlog_add("Opening hours", "shop")  # the job did not take it on, so it asks nothing
    api.backlog_close("B3", "dropped", NOTE, "shop")
    assert _items_asked(api, run) == [] and "waiting_on_item" not in api.status(run)

    out = api.backlog_mark(["B1"], True, "Coupons are a must.", "shop")
    assert [(r["run"], r["ref"], r["title"]) for r in out["raised"]] == [(run, "item:B1", "A job")]
    (p,) = _items_asked(api, run)
    assert [o["decision"] for o in p["options"]] == ["use", "keep"] and p["before"]["kind"] == "" and p["after"]["kind"] == "requirement"
    assert api.interaction(p["request_id"])["title"] == "You changed something this work is about"
    st = api.status(run)
    assert "work" in p["waits"] and {w["step_path"] for w in st["waiting_on_item"]} == set(p["waits"])
    assert api.board()["runs"][0]["waiting_on_item"] == st["waiting_on_item"]
    from baton import summary

    (entry,) = summary.build(api.project.store)["runs"]
    assert entry["waiting_on_owner"] == [{"ref": "item:B1", "kind": "backlog_item"}]
    assert "decide" in _refused("item.waiting", lambda: api.dispatch(run, "work", "owner"))
    assert _do(api, root, run, "paint")["outcome"] == "passed"  # the rest of the job goes on

    # Changed back: there is nothing left to ask. Changed again: asked again.
    api.backlog_mark(["B1"], False, NOTE, "shop")
    assert _items_asked(api, run) == []
    api.backlog_mark(["B1"], True, NOTE, "shop")
    _refused("decide.bad_decision", lambda: api.decide(run, "item:B1", "maybe", NOTE))
    _refused("decide.nothing_pending", lambda: api.decide(run, "item:B2", "use", NOTE))
    api.decide(run, "item:B1", "use", "Yes, use it.")
    assert _items_asked(api, run) == []
    (d,) = [e["data"] for e in _events(root, run, "human_decision")]
    assert (d["kind"], d["decision"], d["id"], d["note"]) == ("backlog_item", "use", "B1", "Yes, use it.")
    n = api.dispatch(run, "work", "owner")["attempt"]
    pdir = packet_dir(root, run, "work", n)
    text = (pdir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "Changed by the owner" in text and "Accept coupons (a requirement)" in text and "Go by it as it is now." in text
    given = next((pdir / "inputs").glob("backlog.*"))
    assert parse(given.read_bytes()).by_id()["B1"][2] == "requirement"


def test_use_does_accepted_work_again_and_keep_leaves_it(job):
    api, root = job
    run = _start(api)
    _do(api, root, run, "work")
    _do(api, root, run, "paint")
    _edit(root, "Accept coupons", "Accept vouchers")
    api.backlog_accept("Vouchers, I mean.", "shop")
    out = api.decide(run, "item:B1", "keep", "This job stays as it is.")
    assert out["stale"] == [] and _items_asked(api, run) == [] and "work" not in api.status(run)["ready"]
    _edit(root, "Dark theme", "Light theme")
    api.backlog_accept("Light.", "shop")
    (p,) = _items_asked(api, run)
    assert p["ref"] == "item:B2" and p["waits"]
    out = api.decide(run, "item:B2", "use", "Use it.")
    assert "work" in out["stale"] and "paint" not in out["stale"]
    n = api.dispatch(run, "work", "owner")["attempt"]
    text = (packet_dir(root, run, "work", n) / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "It was: Dark theme. It is now: Light theme. Go by it as it is now." in text
    assert "It was: Accept coupons. It is now: Accept vouchers. The owner decided that this job goes on with it as it was." in text


def test_a_running_step_finishes_before_the_change_is_used(job):
    api, root = job
    run = _start(api)
    n = api.dispatch(run, "work", "owner")["attempt"]
    api.backlog_mark(["B1"], True, NOTE, "shop")
    _refused("bind.in_flight", lambda: api.decide(run, "item:B1", "use", NOTE))
    write_result(packet_dir(root, run, "work", n), {})
    assert api.submit(run, "work")["outcome"] == "passed"
    assert api.decide(run, "item:B1", "use", NOTE)["stale"] == ["work"]


def test_changing_what_an_earlier_job_finished_asks_first(job):
    api, root = job
    run = _start(api)
    _do(api, root, run, "work")
    _do(api, root, run, "paint")
    _close(api, root, run, *_updated(root, run))
    assert _items_asked(api, run) == []  # the job's own update is no change by the owner
    _do(api, root, run, "approve")
    api.decide(run, "approve", "approve", NOTE)
    out = api.backlog_mark(["B1"], True, NOTE, "shop")
    assert out["needs_owner"] and not out["changed"]
    assert out["finished"] == [{"id": "B1", "item": "Accept coupons", "finished_by": run, "title": "A job"}]
    assert _items(api)["B1"].get("kind", "") == ""
    assert api.backlog_mark(["B1"], True, NOTE, "shop", finished="leave")["changed"]
    assert (_items(api)["B1"]["status"], _items(api)["B1"]["kind"]) == ("done", "requirement")
    _edit(root, "Accept coupons", "Accept vouchers")
    assert api.backlog_accept(NOTE, "shop")["finished"][0]["id"] == "B1"
    assert api.backlog_accept(NOTE, "shop", finished="reopen")["changed"]
    now = _items(api)["B1"]
    assert (now["item"], now["status"], now.get("closed_by", "")) == ("Accept vouchers", "open", "")
    assert api.start(None, {"title": "Again", "backlog_items": ["B1"]}, workstream="shop")["run_id"]


def test_work_built_on_a_finished_item_is_asked_about(shop, tmp_path):  # noqa: F811
    api, root = shop

    def change(doc: dict) -> None:
        doc["steps"][0]["artifacts"] = [{"name": "menu", "media_type": "text/markdown", "publish": {"to": "docs/menu.md"}}]
        doc["project_outputs"].append({"role": "menu", "description": "The menu", "from": "steps.work.artifacts.menu"})

    pkg = _recipe(tmp_path / "recipe2", change)
    f = pkg / "recipe.yaml"
    f.write_text(f.read_text(encoding="utf-8").replace("id: shop", "id: cafe", 1), encoding="utf-8")
    api.vendor(str(pkg))
    api.workstream_set("shop", NOTE, recipe="cafe")
    make_recipe(tmp_path / "print", [{"id": "look", "output_schema": "schemas/out.json"},
                                     {"id": "print", "output_schema": "schemas/out.json", "inputs": [{"name": "menu", "from": "project.menu"}]}],
                schemas={"out.json": OBJ}, id="printing", project_inputs=[{"role": "menu", "description": "The menu"}])
    api.vendor(str(tmp_path / "print"))
    api.backlog_add("Accept coupons", "shop")
    api.backlog_add("Dark theme", "shop")
    run = _start(api)
    n = api.dispatch(run, "work", "owner")["attempt"]
    pdir = packet_dir(root, run, "work", n)
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "menu.md").write_text("# Menu\n", encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "menu", "path": "artifacts/menu.md"}])
    assert api.submit(run, "work")["outcome"] == "passed"
    _close(api, root, run, *_updated(root, run))
    _do(api, root, run, "approve")
    api.decide(run, "approve", "approve", NOTE)

    later = api.start("printing", {"title": "Print it"}, bind={"menu": ["docs/menu.md"]}, note=NOTE)["run_id"]
    assert _items_asked(api, later) == []
    out = api.backlog_mark(["B1"], True, NOTE, "shop", finished="leave")
    assert [(r["run"], r["ref"]) for r in out["raised"]] == [(later, "item:shop/B1")]
    (p,) = _items_asked(api, later)
    assert p["waits"] == ["print"] and "An earlier job finished it" in p["prompt"]
    _refused("item.waiting", lambda: api.dispatch(later, "print", "owner"))
    assert _do(api, root, later, "look")["outcome"] == "passed"
    api.decide(later, "item:shop/B1", "keep", NOTE)
    assert _do(api, root, later, "print")["outcome"] == "passed"


def test_an_item_that_went_into_a_part_as_words_is_asked_about(listed):  # noqa: F811
    cli, project = listed
    fr = _framing(cli)
    manual(cli, project, fr, "frame", output())
    sel = cli.run("decide", fr, "frame", "select", "--items", "kiosk", "--note", "The site first. Yes.")
    run = sel["runs"][0]["run"]

    def asked() -> list[dict]:
        return [p for p in status(cli, run)["pending_decisions"] if p["kind"] == "backlog_item"]

    assert sel["requirements"] == ["P2"] and asked() == []  # the selection's own mark is no change
    cli.run("backlog", "mark", "P4", "--requirement", "yes", "--note", "In another part.")
    assert asked() == []
    out = cli("backlog", "mark", "P1", "--requirement", "yes", "--note", "Cards are a must.", expect=None).payload
    assert [r["ref"] for r in out["raised"]] == ["item:P1"]
    (p,) = asked()
    assert p["before"]["item"] == ITEMS[0] and p["waits"] and "Its words went into this job" in p["prompt"]
    cli("decide", run, "item:P1", "use", "--note", "Yes.", expect=None)
    assert asked() == []
    events = [json.loads(x) for x in (project / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    assert [e["data"]["how"] for e in events if e["type"] == "human_decision"] == ["words"]
    assert cli.run("check")["ok"]


def test_every_run_without_a_list_is_untouched(tmp_path):
    api, root = _project(tmp_path)
    make_recipe(tmp_path / "r", [{"id": "a", "output_schema": "schemas/out.json"}], schemas={"out.json": OBJ}, id="plain")
    api.vendor(str(tmp_path / "r"))
    run = api.start("plain", {"title": "Plain"})["run_id"]
    assert item_changes.changes(api.project, api._ctx(run)) == [] and "waiting_on_item" not in api.status(run)
    n = api.dispatch(run, "a", "owner")["attempt"]
    assert "item_changes" not in json.loads((packet_dir(root, run, "a", n) / "manifest.json").read_text(encoding="utf-8"))
