"""The recipe explorer's routes (§13.9; Decisions 0216, 0217, 0222): choosing and opening over the real wire, read-only."""

from __future__ import annotations

import json
import shutil

import pytest

from baton import ui

from test_explore import project_with
from test_ui import Page

pytestmark = pytest.mark.not_slow("loopback requests and files only")


@pytest.fixture
def books(tmp_path):
    root = tmp_path / "books"
    root.mkdir()
    return project_with(root, "fit-check-v5")


@pytest.fixture
def page(tmp_path, books):
    home = tmp_path / "home"
    home.mkdir()
    ui.register_project(home, books)
    p = Page(home)
    yield p
    p.close()


def get(page, path):
    r, raw = page.req("GET", path)
    return r.status, json.loads(raw)


def snapshot(root):
    return {p.relative_to(root).as_posix(): (p.stat().st_mtime_ns, p.read_bytes()) for p in root.rglob("*") if p.is_file()}


def test_the_tab_is_served_and_the_catalog_lists_without_a_project(page):
    r, raw = page.req("GET", "/recipes")
    assert r.status == 200 and b'data-tab="recipes"' in raw
    status, out = get(page, "/api/recipes")
    assert status == 200 and out["projects"] == ["books"] and out["vendored"] == []
    assert {"recipe-builder", "backyard-project"} <= {x["id"] for x in out["catalog"]}


def test_a_projects_older_copy_opens_beside_the_catalogs_newer_one_and_nothing_changes(page, books):
    before = snapshot(books)
    _, out = get(page, "/api/recipes?project=books")
    newer = next(x["recipe"] for x in out["catalog"] if x["id"] == "fit-check")
    assert [x["recipe"] for x in out["vendored"]] == ["fit-check@5"] and newer != "fit-check@5"
    s1, old = get(page, "/api/recipes/map?from=project&project=books&recipe=fit-check@5")
    s2, new = get(page, f"/api/recipes/map?from=catalog&recipe={newer}")
    assert (s1, s2) == (200, 200) and old["sha256"] != new["sha256"]
    assert old["source"]["label"] == "used by books" and new["source"]["label"] == "Baton's catalog"
    assert str(books) not in json.dumps(old)  # where a package is kept never reaches the page
    assert snapshot(books) == before


@pytest.mark.parametrize("query, status, code", [
    ("from=catalog&recipe=nope@1", 404, "explore.no_recipe"),
    ("from=catalog&recipe=../../tests@1", 404, "explore.no_recipe"),
    ("from=project&project=books&recipe=recipe-builder@19", 404, "explore.no_recipe"),
    ("from=project&project=elsewhere&recipe=fit-check@5", 404, "ui.unknown_project"),
    ("recipe=fit-check@5", 400, "explore.no_recipe"),
])
def test_an_address_names_only_what_is_listed(page, query, status, code):
    got, out = get(page, "/api/recipes/map?" + query)
    assert (got, out["error"]) == (status, code)


def test_a_damaged_project_leaves_the_catalog_and_a_recipe_that_cannot_be_read_names_its_problems(page, books):
    f = books / ".baton" / "recipes" / "fit-check@5" / "recipe.yaml"
    f.write_text(f.read_text(encoding="utf-8").replace("format: baton-recipe/1", "format: baton-recipe/99"), encoding="utf-8")
    status, out = get(page, "/api/recipes/map?from=project&project=books&recipe=fit-check@5")
    assert status == 422 and out["error"] == "explore.unreadable" and out["problems"]
    (books / ".baton" / "baton.lock").write_text("{")
    _, out = get(page, "/api/recipes?project=books")
    assert out["problem"] and out["catalog"]
    shutil.rmtree(books)
    _, out = get(page, "/api/recipes?project=books")
    assert out["projects"] == [] and out["catalog"]


def test_a_prompt_is_read_in_place_and_a_changed_package_is_refused(page, books):
    q = "from=project&project=books&recipe=fit-check@5"
    _, d = get(page, "/api/recipes/map?" + q)
    prompt = d["steps"][0]["files"][0]["path"]
    status, out = get(page, f"/api/recipes/file?{q}&file={prompt}&sha256={d['sha256']}")
    kept = books / ".baton" / "recipes" / "fit-check@5" / prompt
    assert status == 200 and out["text"] == kept.read_text(encoding="utf-8")
    assert get(page, f"/api/recipes/file?{q}&file=../../project.yaml&sha256={d['sha256']}")[0] == 404
    kept.write_text("other words", encoding="utf-8")
    status, out = get(page, f"/api/recipes/file?{q}&file={prompt}&sha256={d['sha256']}")
    assert status == 409 and out["error"] == "explore.changed"


def test_choosing_a_rating_says_what_runs(page):
    _, out = get(page, "/api/recipes")
    ref = next(x["recipe"] for x in out["catalog"] if x["id"] == "backyard-project")
    status, got = get(page, f"/api/recipes/route?from=catalog&recipe={ref}&rate.level=minor")
    assert status == 200 and got["steps"]["permits"] == "no" and got["choices"]["level"] == ["minor", "standard", "major"]
    assert get(page, f"/api/recipes/route?from=catalog&recipe={ref}&rate.size=big")[0] == 422
