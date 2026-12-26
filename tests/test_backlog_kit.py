"""A body of work's own list: the backlog record, the kit a recipe copies, and the check of a job's update
(change 2026-12-backlog, slice 3; §5.9, §10.4)."""

from __future__ import annotations

import hashlib
import json
import os
import shutil
import sys
from pathlib import Path

import pytest
import yaml

from baton import backlog
from baton.backlog import BOM, Table, dump, parse, update_problems
from test_record_acceptance import NOTE, _do, _events, _project

ROOT = Path(__file__).resolve().parents[1]
KIT = ROOT / "examples" / "kits" / "backlog"
RUN = "r_1"
HEAD = "id,item,kind,status,about,comment,source,added,closed_by,Cost\n"
BASE = (HEAD + "B1,Accept coupons,requirement,open,,,owner,2026-12-01,,5\n"
        "B2,Dark theme,,open,looks,Ask Dana,owner,2026-12-01,,\n"
        "B3,Old idea,,dropped,,No,owner,2026-12-01,owner,\n").encode()
GOOD = (HEAD + f"B1,Accept coupons,requirement,done,,The till takes them.,owner,2026-12-01,{RUN},5\n"
        "B2,Dark theme,,open,looks,Ask Dana. Not started.,owner,2026-12-01,,\n"
        "B3,Old idea,,dropped,,No,owner,2026-12-01,owner,\n"
        f"B4,Gift cards,,open,till,You said later.,job {RUN},2026-12-25,,\n").encode()
SAYS = {"closed": [{"id": "B1", "why": "The till takes them."}], "left_open": [{"id": "B2", "why": "Not started."}],
        "added": [{"item": "Gift cards", "about": "till", "why": "You said later."}]}


def _check(data: bytes | None = GOOD, says: dict | None = None, taken=("B1", "B2"), base: bytes | None = BASE) -> list[str]:
    return update_problems(parse(base) if base else None, data, SAYS if says is None else says, RUN, list(taken))


@pytest.mark.not_slow("compares files in this process")
def test_an_update_that_does_what_its_result_says_passes():
    assert _check() == []
    assert _check(None, {}, taken=()) == []  # nothing taken on, nothing changed
    assert _check(None, {}, taken=("B3",)) == []  # the owner dropped it meanwhile: no longer the job's
    new = f"id,item,kind,status,about,comment,source,added,closed_by\nB1,Gift cards,,open,till,You said later.,job {RUN},2026-12-25,\n".encode()
    assert _check(new, {"added": SAYS["added"]}, taken=(), base=None) == []  # the first list
    assert _check(GOOD, base=GOOD) == []  # the step ran again on its own accepted update


@pytest.mark.not_slow("compares files in this process")
@pytest.mark.parametrize(("old", "new", "says"), [
    ("B3,Old idea,,dropped,,No,owner,2026-12-01,owner,\n", "", "items are gone: B3"),
    ("B4,Gift", "B3,Gift", "id B3 is used twice"),
    ("B4,Gift", "B7,Gift", "id must be 'B4'"),
    ("Accept coupons", "Accept vouchers", "B1: item changed"),
    ("requirement", "", "B1: kind changed"),
    ("No,owner,2026", "No,job x,2026", "B3: source changed, and the result does not name it"),
    ("Ask Dana. Not started.,owner,2026-12-01", "Ask Dana. Not started.,owner,2026-12-02", "B2: added changed"),
    (",dropped,,No,", ",open,,No,", "B3: status changed"),
    (f"{RUN},5", f"{RUN},9", "B1: Cost changed"),
    (",Cost\n", ",Price\n", "columns are gone: Cost"),
    ("Ask Dana. Not", "Not", "B2: its comment was 'Ask Dana'"),
    (" Not started.", "", "B2: its comment must hold the reason"),
    (f"2026-12-01,{RUN}", "2026-12-01,owner", f"set its status to done and its closed_by to {RUN}"),
    (f"job {RUN},", "owner,", f"source must be 'job {RUN}'"),
    ("Gift cards,,open", "Gift cards,requirement,open", "leave kind empty"),
    ("2026-12-25", "25/12/2026", "added must be today's date"),
    ("Gift cards", "Gift cárds", "byte order mark"),
    ("You said later.", "=1+1", "needs an apostrophe in front"),
])
def test_the_check_refuses_what_a_job_may_not_do(old, new, says):
    data = GOOD.decode()
    assert old in data
    assert says in "\n".join(_check(data.replace(old, new, 1).encode()))


@pytest.mark.not_slow("compares files in this process")
def test_the_check_refuses_a_result_that_does_not_match_the_file():
    def without(key: str) -> str:
        return "\n".join(_check(says={**SAYS, key: []}))

    assert "this job took on B1 (Accept coupons); say in closed" in without("closed")
    assert "this job took on B2" in without("left_open") and "the file adds 1 items and the result's added names 0" in without("added")
    assert "B9 is in the result but not on the list" in "\n".join(_check(says={**SAYS, "closed": [*SAYS["closed"], {"id": "B9", "why": "x"}]}))
    assert "B3 was already dropped" in "\n".join(_check(says={**SAYS, "left_open": [*SAYS["left_open"], {"id": "B3", "why": "No"}]}))
    assert "B1 is in both" in "\n".join(_check(says={**SAYS, "left_open": [*SAYS["left_open"], SAYS["closed"][0]]}))
    lines = GOOD.decode().splitlines(keepends=True)
    assert "must stay in their order" in "\n".join(_check("".join([lines[0], lines[2], lines[1], *lines[3:]]).encode()))
    assert "can't be read as a list" in "\n".join(_check(b"nothing here\n"))


# ---------------------------------------------------------------------------
# The kit
# ---------------------------------------------------------------------------

ACCEPT = {"at": "approve", "owner_gate": "human"}


def _recipe(root: Path, change=None) -> Path:
    """work -> close (the kit's step) -> approve, where the owner accepts the job and its update of the list."""
    from runkit import OBJ, make_recipe

    kit = "static/backlog"
    doc: dict = {
        "steps": [
            {"id": "work", "output_schema": "schemas/out.json", "inputs": [
                {"name": "backlog", "from": "project.backlog", "required": False},
                {"name": "backlog_items", "from": "run.inputs.backlog_items", "required": False}]},
            {"id": "close", "depends_on": ["work"], "for": ["backlog"], "prompt": f"{kit}/prompt.md", "output_schema": f"{kit}/result.schema.json",
             "inputs": [{"name": "guide", "from": "static.backlog/guide.md", "required": True},
                        {"name": "backlog", "from": "project.backlog", "required": False},
                        {"name": "backlog_items", "from": "run.inputs.backlog_items", "required": False}],
             "artifacts": [{"name": "backlog", "required": False, "media_type": "text/csv", "publish": {"to": "{{ paths.backlog }}/backlog.csv"}}],
             "gates": [{"type": "schema"}, {"type": "script", "run": "baton backlog check --result"}]},
            {"id": "approve", "depends_on": ["work", "close"], "output_schema": "schemas/out.json",
             "gates": [{"type": "schema"}, {"type": "human", "prompt": "Is this job done?"}]},
        ],
        "project_inputs": [{"role": "backlog", "description": "Ideas and requirements for later", "required": False, "optional": True}],
        "project_outputs": [{"role": "backlog", "description": "Ideas and requirements for later", "from": "steps.close.artifacts.backlog",
                             "standing": True, "optional": True, "default": "active", "default_reason": "Later jobs build on this one's result",
                             "concurrency": "reconcile", "media_type": "text/csv", "accept": dict(ACCEPT)}],
        "run_inputs": {"type": "object", "properties": {"title": {"type": "string"}, "backlog_items": {"type": "array", "items": {"type": "string"}}}},
    }
    if change is not None:
        change(doc)
    (root / kit).mkdir(parents=True)
    make_recipe(root, doc.pop("steps"), schemas={"out.json": OBJ}, id="shop", **doc)
    shutil.copytree(KIT, root / kit, dirs_exist_ok=True)  # over the prompt make_recipe wrote
    return root


@pytest.mark.not_slow("loads one small recipe")
def test_the_kit_ships_whole_and_a_recipe_on_it_loads_and_passes_the_check(tmp_path):
    from baton.recipe import load_recipe
    from baton.recipe_check import kit_problems

    manifest = json.loads((KIT / "kit.json").read_text(encoding="utf-8"))
    assert manifest["id"] == "backlog" and set(manifest["files"]) == {p.name for p in KIT.iterdir()} - {"kit.json"}
    for rel, sha in manifest["files"].items():
        assert hashlib.sha256((KIT / rel).read_bytes()).hexdigest() == sha, rel
    pkg = _recipe(tmp_path / "shop")
    assert load_recipe(pkg).recipe.id == "shop" and kit_problems(pkg) == []
    # A recipe with no final acceptance puts the owner's gate on the closing step, and needs no accept.
    def alone(doc: dict) -> None:
        doc["project_outputs"][0].pop("accept")
        doc["steps"].pop()
        doc["steps"][1]["gates"].append({"type": "human", "prompt": "Keep these for later?"})
    pkg = _recipe(tmp_path / "alone", alone)
    assert load_recipe(pkg).recipe.id == "shop" and kit_problems(pkg) == []


@pytest.mark.not_slow("loads one small recipe")
def test_a_step_on_the_kit_keeps_its_pattern(tmp_path):
    from baton.recipe_check import kit_problems

    pkg = _recipe(tmp_path / "shop")
    f = pkg / "recipe.yaml"
    good = f.read_text(encoding="utf-8")

    def lacks(change) -> str:
        doc = yaml.safe_load(good)
        change(doc)
        f.write_text(yaml.safe_dump(doc), encoding="utf-8")
        [problem] = kit_problems(pkg)
        assert problem.startswith("kit.step_pattern: step"), problem
        return problem

    close = 1
    assert "for: [backlog]" in lacks(lambda d: d["steps"][close].pop("for"))
    assert "`baton backlog check --result`" in lacks(lambda d: d["steps"][close]["gates"].pop(1))
    assert "output_schema static/backlog/result.schema.json" in lacks(lambda d: d["steps"][close].update(output_schema="schemas/out.json"))
    assert "input project.backlog" in lacks(lambda d: d["steps"][close]["inputs"].pop(1))
    assert "an artifact backlog" in lacks(lambda d: d["steps"][close]["artifacts"][0].pop("required"))
    assert "a project_inputs role backlog" in lacks(lambda d: d.pop("project_inputs"))
    assert "concurrency reconcile" in lacks(lambda d: d["project_outputs"][0].update(concurrency="append"))
    assert "accept.owner_gate" in lacks(lambda d: d["project_outputs"][0]["accept"].pop("owner_gate"))
    assert "accept on the backlog record" in lacks(lambda d: d["project_outputs"][0].pop("accept"))
    assert "a run input backlog_items" in lacks(lambda d: d.pop("run_inputs"))
    assert "one closing step" in lacks(lambda d: d["steps"].append({**d["steps"][close], "id": "again"}))


# ---------------------------------------------------------------------------
# A body of work that keeps a list
# ---------------------------------------------------------------------------

SHOP = "docs/backlog/shop/backlog.csv"


@pytest.fixture
def shop(tmp_path, monkeypatch):
    shim = tmp_path / "shim"  # the gate runs `baton`: this checkout's, not one installed on the machine
    shim.mkdir()
    (shim / "baton").write_text(f"#!/bin/sh\nPYTHONPATH={ROOT / 'src'} exec {sys.executable} -m baton \"$@\"\n", encoding="utf-8")
    (shim / "baton").chmod(0o755)
    monkeypatch.setenv("PATH", str(shim) + os.pathsep + os.environ.get("PATH", ""))
    api, root = _project(tmp_path)
    api.vendor(str(_recipe(tmp_path / "recipe")))
    api.workstream_set("shop", NOTE, name="the shop", recipe="shop", records_on=["backlog"])
    return api, root


def _close(api, root: Path, run: str, table: Table | None, says: dict) -> dict:
    """Do the closing step by hand: the updated list as its artifact, or nothing changed."""
    from projectkit import packet_dir, write_result

    n = api.dispatch(run, "close", "owner")["attempt"]
    pdir = packet_dir(root, run, "close", n)
    extra: dict = {"unchanged": [{"role": "backlog", "reason": "Nothing to add."}]}
    if table is not None:
        (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
        (pdir.parent / "result" / "artifacts" / "backlog.csv").write_bytes(dump(table))
        extra = {"artifacts": [{"name": "backlog", "path": "artifacts/backlog.csv"}]}
    write_result(pdir, {"closed": [], "left_open": [], "added": [], **says}, **extra)
    return api.submit(run, "close")


def _updated(root: Path, run: str, base: Table | None = None) -> tuple[Table, dict]:
    """Close B1, leave B2 open, add one."""
    t = base or parse((root / SHOP).read_bytes())
    rows = t.by_id()
    for c, v in {"status": "done", "closed_by": run, "comment": "It works."}.items():
        t.set(rows["B1"], c, v)
    t.set(rows["B2"], "comment", "Next time.")
    new = [""] * len(t.header)
    for c, v in {"id": backlog.next_id(t, "B"), "item": "Café gift cards", "status": "open", "source": f"job {run}", "added": "2026-12-25",
                 "comment": "Put off."}.items():
        t.set(new, c, v)
    t.rows.append(new)
    return t, {"closed": [{"id": "B1", "why": "It works."}], "left_open": [{"id": "B2", "why": "Next time."}],
               "added": [{"item": "Café gift cards", "why": "Put off."}]}


def _items(api, list_id: str = "shop") -> dict[str, dict]:
    return {i["id"]: i for i in api.backlog(list_id)["items"]}


def _start(api) -> str:
    return api.start(None, {"title": "A job", "backlog_items": ["B1", "B2"]}, workstream="shop")["run_id"]


@pytest.mark.slow
def test_a_job_updates_its_list_and_the_owner_accepts_it_with_the_job(shop):
    api, root = shop
    assert api.workstreams()["workstreams"][0]["paths"] == {"backlog": "docs/backlog/shop"}
    assert api.backlog("shop")["state"] == "none"
    assert api.backlog_add("Accept coupons", "shop")["path"] == SHOP
    api.backlog_add("Dark theme", "shop", kind="requirement")
    assert (root / SHOP).read_bytes().startswith(BOM + b"id,item,kind,status,about,comment,source,added,closed_by\nB1,")
    from baton.packet import EngineError

    with pytest.raises(EngineError) as e:
        api.attest(SHOP, NOTE)
    assert e.value.code == "attest.is_list" and "--list shop" in str(e.value)

    run = _start(api)
    _do(api, root, run, "work")
    table, says = _updated(root, run)
    lost = parse(dump(table))
    lost.rows.pop(0)
    out = _close(api, root, run, lost, says)
    assert out["outcome"] == "retry" and "items are gone: B1" in json.dumps(out)
    before = (root / SHOP).read_bytes()
    assert _close(api, root, run, table, says)["outcome"] == "passed"
    assert (root / SHOP).read_bytes() == before and _items(api)["B1"]["status"] == "open"  # a draft until the owner accepts

    # While it is drafted an addition waits, and a change is refused.
    held = api.backlog_add("Opening hours", "shop")
    assert held["held"] and f"run {run} is updating the list" in held["why"]
    assert [w["list"] for w in api.board()["backlog_waiting"]] == ["shop"]
    with pytest.raises(EngineError) as e:
        api.backlog_close("B2", "dropped", NOTE, "shop")
    assert e.value.code == "backlog.not_free"
    assert api.backlog_add("For the whole project")["changed"]  # the project's own list is not held

    # Rejected: the accepted list is as it was, and the job redoes its update from it.
    _do(api, root, run, "approve")
    api.decide(run, "approve", "reject", "Dark theme is wrong.")
    api.revise(run, "close", "Dark theme is wrong.")
    assert (root / SHOP).read_bytes() == before
    assert _close(api, root, run, table, says)["outcome"] == "passed"
    _do(api, root, run, "approve")
    (p,) = api.status(run)["pending_decisions"]
    assert p["list_update"] == {"closed": [{"id": "B1", "item": "Accept coupons", "why": "It works."}],
                                "left_open": [{"id": "B2", "item": "Dark theme", "why": "Next time."}],
                                "added": [{"item": "Café gift cards", "why": "Put off."}]}
    tables = {c["id"]: c["rows"] for c in api.interaction(p["request_id"])["context"] if c["kind"] == "table"}
    assert tables["list_added"] == [["Café gift cards", "Put off."]]
    done = api.decide(run, "approve", "approve", NOTE)
    assert done["backlog_written"] == [{"list": "shop", "ids": ["B4"]}]
    now = _items(api)
    assert [(i, x["status"], x["item"]) for i, x in now.items()] == [
        ("B1", "done", "Accept coupons"), ("B2", "open", "Dark theme"), ("B3", "open", "Café gift cards"), ("B4", "open", "Opening hours")]
    assert now["B1"]["closed_by"] == run and now["B3"]["source"] == f"job {run}" and "backlog_waiting" not in api.board()
    assert api.status(run)["state"] == "completed"
    from projectkit import git

    assert git(root, "status", "--porcelain", "docs", ".baton/project", ".baton/runs").strip() == ""


@pytest.mark.slow
def test_an_addition_while_a_job_is_going_is_merged_by_that_job(shop):
    api, root = shop
    api.backlog_add("Accept coupons", "shop")
    api.backlog_add("Dark theme", "shop")
    run = _start(api)
    _do(api, root, run, "work")
    old = parse((root / SHOP).read_bytes())
    api.backlog_add("Opening hours", "shop")  # after the job started, before it updates the list
    table, says = _updated(root, run, old)
    out = _close(api, root, run, table, says)
    assert out["outcome"] == "retry" and "moved on" in json.dumps(out)
    table, says = _updated(root, run)  # from the newer version
    assert _close(api, root, run, table, says)["outcome"] == "passed"
    _do(api, root, run, "approve")
    api.decide(run, "approve", "approve", NOTE)
    assert [x["item"] for x in _items(api).values()] == ["Accept coupons", "Dark theme", "Opening hours", "Café gift cards"]


@pytest.mark.slow
def test_an_abandoned_job_leaves_the_list_as_it_was_and_the_waiting_item_is_added(shop):
    api, root = shop
    api.backlog_add("Accept coupons", "shop")
    api.backlog_add("Dark theme", "shop")
    run = _start(api)
    _do(api, root, run, "work")
    _close(api, root, run, *_updated(root, run))
    assert api.backlog_add("Opening hours", "shop")["held"]
    api.abandon(run, "Not now.")
    assert [(x["item"], x["status"]) for x in _items(api).values()] == [("Accept coupons", "open"), ("Dark theme", "open"), ("Opening hours", "open")]


@pytest.mark.slow
def test_a_first_job_that_puts_nothing_off_starts_an_empty_list(shop):
    api, root = shop
    run = api.start(None, {"title": "A first job"}, workstream="shop")["run_id"]
    _do(api, root, run, "work")
    assert "the work has no list yet" in (root / ".baton" / "recipes" / "shop@1" / "static" / "backlog" / "prompt.md").read_text(encoding="utf-8")
    _close(api, root, run, parse((",".join(c for c in backlog.COLUMNS if c != "placed_in") + "\n").encode()), {})
    _do(api, root, run, "approve")
    api.decide(run, "approve", "approve", NOTE)
    assert api.status(run)["state"] == "completed" and _items(api) == {}
    api.backlog_add("Gift cards", "shop")
    assert list(_items(api)) == ["B1"]


@pytest.mark.slow
def test_a_body_of_work_that_keeps_no_list_works_as_before(shop):
    from baton.packet import EngineError

    api, root = shop
    api.workstream_set("van", NOTE, name="the van", recipe="shop")
    assert next(w for w in api.workstreams()["workstreams"] if w["id"] == "van")["paths"] == {}
    with pytest.raises(EngineError) as e:
        api.backlog_add("New tyres", "van")
    assert e.value.code == "backlog.not_kept" and "its recipe offers one (`baton workstream set van --record backlog`)" in str(e.value)
    with pytest.raises(EngineError) as e:
        api.backlog("boat")
    assert e.value.code == "backlog.unknown_list"
    run = api.start(None, {"title": "A job"}, workstream="van")["run_id"]
    _do(api, root, run, "work")
    _do(api, root, run, "approve")  # the closing step does not run
    api.decide(run, "approve", "approve", NOTE)
    assert api.status(run)["state"] == "completed" and _events(root, run, "output_unchanged") == []
    # Turned on later, it gets a folder of its own, so two bodies of work never share a list.
    api.workstream_set("van", NOTE, records_on=["backlog"])
    assert api.backlog_add("New tyres", "van")["path"] == "docs/backlog/van/backlog.csv"
