"""The recipe explorer's pure parts (ui/explore.js; §13.9; Decision 0216): which links are drawn at each depth, rows,
and the address that brings a view back."""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

from baton import explore

ROOT = Path(__file__).resolve().parents[1]
pytestmark = [pytest.mark.slow, pytest.mark.skipif(shutil.which("node") is None, reason="needs node to run the page's script")]
V19 = ROOT / "tests" / "fixtures" / "recipes" / "recipe-builder-v19"


def js(*calls):
    p = subprocess.run(["node", str(ROOT / "tests" / "ui_explore_check.mjs"), str(ROOT / "ui" / "explore.js")],
                       input=json.dumps(calls), capture_output=True, text=True, timeout=60)
    assert p.returncode == 0, p.stderr
    return json.loads(p.stdout)


def S(*paths):
    return {"__set": list(paths)}


@pytest.fixture(scope="module")
def steps():
    return explore.open_package(V19)["steps"]


def test_a_closed_group_is_one_box_and_opening_it_shows_its_steps_and_the_way_back(steps):
    closed, opened = js(["links", steps, S(), None], ["links", steps, S("shape"), None])
    assert {"from": "shape", "to": "generate", "kind": "after"} in closed
    assert not any("/" in x["from"] + x["to"] or x["kind"] == "loop" for x in closed)
    assert {"from": "shape/design", "to": "shape/audit", "kind": "after"} in opened
    assert {"from": "shape/audit", "to": "shape/design", "kind": "loop", "group": "shape"} in opened
    assert not any(x["kind"] == "reads" for x in opened)


def test_selecting_a_step_adds_what_it_reads_and_who_reads_it(steps):
    (links,) = js(["links", steps, S("shape"), "shape/audit"])
    reads = [x for x in links if x["kind"] == "reads"]
    # one line stands for every input it carries, so pointing at it can name them all
    assert {(x["from"], x["to"]): [i["input"] for i in x["items"]] for x in reads} == {
        ("shape/design", "shape/audit"): ["design", "document", "previous_design", "previous_document"],
        ("profile", "shape/audit"): ["profile", "profile_answers"], ("research", "shape/audit"): ["research"]}


def test_a_line_to_a_closed_group_says_which_of_its_steps_reads_what(steps):
    (links,) = js(["links", steps, S(), "profile"])
    (line,) = [x for x in links if x["kind"] == "reads" and x["to"] == "shape"]
    assert {"step": "shape/audit", "input": "profile"} in line["items"] and {"step": "shape/design", "input": "profile"} in line["items"]


def test_an_address_brings_back_the_recipe_the_open_groups_and_the_step():
    pkg = {"from": "project", "project": "my-books", "recipe": "recipe-builder@19"}
    (url,) = js(["address", pkg, S("shape", "build_programs"), "shape/audit", {"approach": "quick", "software": ""}])
    back, none = js(["parseAddress", url.split("?")[1]], ["parseAddress", ""])
    assert back == {"pkg": pkg, "open": ["build_programs", "shape"], "step": "shape/audit", "rates": {"approach": "quick"}}
    assert none["pkg"] is None


def test_independent_steps_stand_side_by_side_and_a_link_goes_round_what_is_in_the_way():
    def s(i, *after):
        return {"path": i, "after": list(after)}

    rows, clear, blocked = js(["rowsOf", [s("a"), s("b", "a"), s("c", "a"), s("d", "b", "c")]],
                              ["blocked", {"x": 0, "y": 0, "w": 10, "h": 10}, {"x": 0, "y": 30, "w": 10, "h": 10}, []],
                              ["blocked", {"x": 0, "y": 0, "w": 10, "h": 10}, {"x": 0, "y": 60, "w": 10, "h": 10}, [{"x": 0, "y": 30, "w": 10, "h": 10}]])
    assert [[x["path"] for x in r] for r in rows] == [["a"], ["b", "c"], ["d"]]
    assert clear is False and blocked is True
