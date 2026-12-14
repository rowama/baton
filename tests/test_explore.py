"""Reading a recipe as a process map (§13.9; Decisions 0216, 0217, 0222; change 2026-12-recipe-explorer).

- The catalog listing names what ``project.catalog`` would; a project's copies come from its lockfile.
- recipe-builder 19 (frozen): two routes, the audit's blocking severities, independence, conditional approval and
  three-round return; guided examples wait on an answer; building repeats per program.
- Recipes with one scale, or none, render from their own declarations.
- A recipe Baton would refuse is described with its problems when its steps can be read.
"""

from __future__ import annotations

import json
import shutil
from pathlib import Path

import pytest

from baton import data, explore, project
from baton.recipe import RecipeError, load_recipe, package_sha256

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "recipes"
CATALOG = ROOT / "examples" / "recipes"


def flat(steps):
    out = {}
    for s in steps:
        out[s["path"]] = s
        out.update(flat(s.get("steps", [])))
    return out


def texts(when):
    return [w["text"] for w in when]


@pytest.fixture(scope="module")
def v19():
    return explore.open_package(FIXTURES / "recipe-builder-v19")


@pytest.fixture
def copy(tmp_path):
    def make(name):
        return Path(shutil.copytree(CATALOG / name, tmp_path / name))
    return make


def project_with(root: Path, name: str) -> Path:
    """A project whose lockfile names a copy of the fixture ``name``, as ``vendor`` leaves it (which loads every shipped
    recipe, and takes seconds)."""
    project.init(root, agents_md=False, bare=True)
    r = data.load_yaml(FIXTURES / name / "recipe.yaml")
    ref, lock = f"{r['id']}@{r['version']}", root / ".baton" / "baton.lock"
    shutil.copytree(FIXTURES / name, root / ".baton" / "recipes" / ref)
    doc = json.loads(lock.read_text(encoding="utf-8"))
    doc.setdefault("recipes", {})[ref] = {"sha256": package_sha256(FIXTURES / name), "vocab": r["capabilities_vocab"], "steps": {}}
    lock.write_text(json.dumps(doc), encoding="utf-8")
    return root


# -- listing ---------------------------------------------------------------


@pytest.mark.slow
def test_the_listing_names_what_the_catalog_holds():
    assert {ref: row["description"] for ref, (_, row) in explore.catalog_roots().items()} == {
        x.recipe.ref: x.recipe.description for x in project.catalog().values()}


def test_a_projects_copies_come_from_its_lockfile_older_version_and_all(tmp_path):
    project_with(tmp_path, "fit-check-v5")
    rows = explore.vendored_roots(tmp_path)
    (folder, row), = rows.values()
    assert row["recipe"] == "fit-check@5" and "problem" not in row and row["description"]
    assert any(r.startswith("fit-check@") and r != "fit-check@5" for r in explore.catalog_roots())
    (folder / "prompts" / "extra.md").write_text("added later")
    assert "changed after it was added" in explore.vendored_roots(tmp_path)["fit-check@5"][1]["problem"]
    (folder / "recipe.yaml").write_text("steps: [")
    assert "damaged" in explore.vendored_roots(tmp_path)["fit-check@5"][1]["problem"]
    shutil.rmtree(folder)
    assert "missing" in explore.vendored_roots(tmp_path)["fit-check@5"][1]["problem"]


# -- the process at a glance -------------------------------------------------


def test_recipe_builder_forks_into_a_quick_and_a_full_route(v19):
    lay = v19["layout"]
    assert lay["trunk"] == [["profile"]]
    quick, full = lay["lanes"]
    assert quick == {"label": "When approach is quick", "rows": [["guide"]]}
    assert full["label"] == "When approach is simple, standard or complex"
    assert [r[0] for r in full["rows"]][:3] == ["research", "shape", "generate"] and full["rows"][-1] == ["accept"]
    asks = {d["step"]: d["text"] for d in v19["decisions"]}
    assert asks["guide"] == "Use this guide?" and asks["accept"] == "Use this process?"
    assert {"title", "idea"} == {s["name"] for s in v19["starting"] if s["required"]}
    assert ("guide", "guides/<name of the work>.md") in {(o["name"], o["place"]) for o in v19["outcomes"]}


def test_the_design_group_says_what_sends_it_back_where_and_how_often(v19):
    g = flat(v19["steps"])["shape"]["group"]
    assert g["loop"] == {"judges": ["shape/audit"], "back_to": "shape/design", "max": 3, "back_from": "step"}
    assert "Goes back to “Design the process” until “Audit the design” passes, at most 3 rounds" in g["sentences"][0]


def test_guided_examples_wait_on_an_answer_and_building_repeats_per_program(v19):
    s = flat(v19["steps"])
    answer = next(w for w in s["guided_examples"]["when"] if w["kind"] == "answer")
    assert answer["step"] == "example_plan" and "“guided”" in answer["text"]
    each = s["build_programs"]["group"]["each"]
    assert each["step"] == "generate" and each["concurrency"] == 1
    assert s["build_programs"]["group"]["sentences"][0] == "Repeats for each of the engineered programs from “Build the recipe package”, one at a time"


def test_a_single_scale_renders_from_its_own_declarations():
    d = explore.open_package(CATALOG / "backyard-project")
    assert d["ratings"]["single"] and d["ratings"]["axes"][0]["scale"] == ["minor", "standard", "major"]
    assert d["layout"]["trunk"] == [["triage"]] and len(d["layout"]["lanes"]) == 1 and d["layout"]["lanes"][0]["label"] == ""
    s = flat(d["steps"])
    assert texts(s["permits"]["when"]) == ["Only when the rating is major"] and s["materials"]["when"] == []


def test_a_recipe_with_no_ratings_is_all_trunk_and_its_program_says_what_it_touches():
    d = explore.open_package(FIXTURES / "program-demo")
    assert d["ratings"] is None and d["layout"] == {"trunk": [["parameters"], ["backtest"], ["report"]], "lanes": []}
    who = flat(d["steps"])["backtest"]["who"]
    assert who["kind"] == "program" and "The network: no" in who["touches"]


def test_steps_that_share_nothing_stand_side_by_side():
    class N:
        applies_to = only_if = when_unbound = for_ = None

        def __init__(self, i, *d):
            self.id, self.depends_on = i, list(d)

    assert explore.layout([N("a"), N("b"), N("c", "a", "b")]) == {"trunk": [["a", "b"], ["c"]], "lanes": []}


@pytest.mark.slow
def test_every_shipped_recipe_and_fixture_opens():
    for folder in [*CATALOG.iterdir(), *FIXTURES.iterdir()]:
        if (folder / "recipe.yaml").is_file() and not folder.name.startswith("recipe-builder-v1"):  # the frozen series is alike
            d = explore.open_package(folder)
            assert d["runs"], d["problems"]
            placed = [i for rows in (d["layout"]["trunk"], *(x["rows"] for x in d["layout"]["lanes"])) for r in rows for i in r]
            assert sorted(placed) == sorted(s["id"] for s in d["steps"])  # every step has one place
            for path, s in flat(d["steps"]).items():
                assert f"id: {s['id']}" in s["declaration"]["text"], path


# -- recipes with something wrong --------------------------------------------


def test_a_missing_file_is_named_and_the_map_still_opens(copy):
    root = copy("backyard-project")
    gone = load_recipe(root).recipe.steps[0].prompt
    (root / gone).unlink()
    d = explore.open_package(root)
    assert d["runs"] is False and any(gone in p["message"] for p in d["problems"])
    assert {"path": gone, "missing": True} in d["files"]
    assert next(f for f in d["steps"][0]["files"] if f["path"] == gone)["missing"] is True
    with pytest.raises(RecipeError):  # what runs or vendors a recipe still refuses it
        load_recipe(root)


@pytest.mark.parametrize("old, new, words", [
    ("format: baton-recipe/1", "format: baton-recipe/99", "different version of Baton"),
    ("depends_on: [triage]", "depends_on: [nowhere]", "steps cannot be read"),
    ("steps:", "steps: [", "steps cannot be read"),
])
def test_a_recipe_whose_steps_cannot_be_read_does_not_open_and_says_why(copy, old, new, words):
    f = copy("backyard-project") / "recipe.yaml"
    f.write_text(f.read_text(encoding="utf-8").replace(old, new, 1), encoding="utf-8")
    with pytest.raises(explore.ExploreError) as e:
        explore.open_package(f.parent)
    assert words in e.value.message and e.value.problems


@pytest.mark.slow
def test_bad_references_in_a_readable_recipe_do_not_stop_the_map(copy):
    f = copy("recipe-builder") / "recipe.yaml"
    f.write_text(f.read_text(encoding="utf-8").replace("from: steps.research.output", "from: nonsense here")
                 .replace("repeat_until: group.steps.audit.gates.passed", "repeat_until: whenever"), encoding="utf-8")
    d = explore.open_package(f.parent)
    assert not d["runs"] and "does not know this reference" in str(d["steps"])


def test_a_changed_file_is_read_again(copy):
    root = copy("fit-check")
    before = explore.open_package(root)["sha256"]
    (root / "static" / "note.md").write_text("new")
    assert explore.open_package(root)["sha256"] != before
