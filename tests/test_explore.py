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

from baton import data, explore, project, tailoring
from baton.recipe import RecipeError, build_plan, load_recipe, package_sha256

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


# -- one step, down to its files ----------------------------------------------


def test_the_audit_says_what_it_blocks_on_who_may_do_it_and_when_you_decide(v19):
    audit = flat(v19["steps"])["shape/audit"]
    review = next(c for c in audit["checks"] if c["type"] == "findings")
    assert review["severities"] == ["critical", "high"] and review["text"] == "This review must find nothing critical or high"
    assert audit["who"]["independence"] == "Must be a different provider's model from the one that did “Design the process”"
    asks = next(c for c in audit["checks"] if c["type"] == "human")
    assert texts(asks["when"]) == ["Only when approach is standard or complex, or software is simple or engineered"]
    inputs = {i["name"]: i for i in audit["inputs"]}
    assert inputs["design"]["step"] == "shape/design" and inputs["rubric"]["file"] == "static/readiness.md"
    assert inputs["context"]["supplied_by"] == "project"
    assert {"baton:findings", "static/readiness.md", "prompts/audit.md"} <= {f["path"] for f in audit["files"]}
    assert "block_on: [critical, high]" in audit["declaration"]["text"] and audit["declaration"]["text"].startswith("- id: audit")
    assert "id: generate" not in flat(v19["steps"])["shape"]["declaration"]["text"]


def test_effective_values_say_where_they_come_from(v19):
    assert flat(v19["steps"])["profile"]["attempts"] == {"value": 3, "from": "recipe"}
    demo = flat(explore.open_package(FIXTURES / "program-demo")["steps"])
    assert demo["report"]["attempts"] == {"value": 3, "from": "baton"} and demo["backtest"]["attempts"] == {"value": 1, "from": "baton"}
    scripts = [c for s in flat(v19["steps"]).values() for c in s.get("checks", []) if c["type"] == "script"]
    assert all(c["limit_from"] == "step" for c in scripts) and scripts[0]["command"].startswith("baton guides check")


def test_the_settings_are_the_recipes_own_lines(v19):
    s = {x["name"]: x["text"] for x in v19["settings"]}
    assert "steps" not in s and s["defaults"] == "defaults:\n  max_attempts: 3"
    assert s["complexity"].startswith("complexity:") and "triage_step: profile" in s["complexity"]


def test_files_are_text_from_the_package_alone(copy, tmp_path):
    root = copy("fit-check")
    (tmp_path / "secret.txt").write_text("outside")
    (root / "static" / "away.md").symlink_to(tmp_path / "secret.txt")
    (root / "linked").symlink_to(tmp_path)
    (root / "static" / "pic.bin").write_bytes(b"\x89PNG\0\xff")
    (root / "static" / "page.html").write_text("<script>alert(1)</script>")
    assert explore.read_file(root, "static/page.html")["text"] == "<script>alert(1)</script>"
    for link in ("static/away.md", "linked"):
        out = explore.read_file(root, link)
        assert "text" not in out and "link to another file" in out["note"]
    assert "not text" in explore.read_file(root, "static/pic.bin")["note"]
    for outside in ("../secret.txt", str(tmp_path / "secret.txt"), "linked/secret.txt", "static/../../secret.txt", "nope.md", "baton:nope"):
        with pytest.raises(explore.ExploreError):
            explore.read_file(root, outside)
    assert "findings" in explore.read_file(root, "baton:findings")["text"]


def test_a_very_large_file_is_named_with_its_size(copy, monkeypatch):
    root = copy("fit-check")
    monkeypatch.setattr(explore, "MAX_TEXT", 10)
    out = explore.read_file(root, "recipe.yaml")
    assert "too large" in out["note"] and "text" not in out


# -- ratings -------------------------------------------------------------------


V19 = FIXTURES / "recipe-builder-v19"


def test_the_quick_route_and_the_full_route():
    quick = explore.route(V19, {"approach": "quick"})
    assert quick["steps"]["guide"] == "yes" and quick["steps"]["shape"] == "no" and quick["steps"]["accept"] == "no"
    full = explore.route(V19, {"approach": "standard", "software": "engineered"})
    assert full["steps"]["guide"] == "no" and {full["steps"][s] for s in ("research", "shape/audit", "generate", "build_programs", "accept")} == {"yes"}
    assert full["checks"]["shape/audit"] == ["yes", "yes"]
    assert explore.route(V19, {"approach": "simple", "software": "none"})["checks"]["shape/audit"] == ["yes", "no"]
    assert explore.route(V19, {"approach": "standard", "software": "none"})["checks"]["shape/audit"] == ["yes", "yes"]  # either rating is enough
    assert explore.route(V19, {"approach": "simple"})["steps"]["examples"] == "maybe"


def test_ratings_the_recipe_rules_out_are_not_offered():
    assert explore.route(V19, {"approach": "quick"})["choices"]["software"] == ["none"]
    assert explore.route(V19, {"software": "engineered"})["choices"]["approach"] == ["simple", "standard", "complex"]
    impossible = explore.route(V19, {"approach": "quick", "software": "engineered"})
    assert impossible["possible"] is False


def test_only_a_rule_about_the_ratings_alone_rules_anything_out():
    cx = load_recipe(CATALOG / "backyard-project").recipe.complexity
    never_major = {"properties": {"level": {"enum": ["minor", "standard"]}}}
    about_level = {"if": {"properties": {"level": {"const": "major"}}}, "then": never_major}
    about_more = {"if": {"properties": {"level": {"const": "major"}, "site": {"const": "steep"}}}, "then": never_major}
    assert explore.ruled_out(about_level, cx, {"level": "major"}) and not explore.ruled_out(about_level, cx, {"level": "minor"})
    assert not explore.ruled_out(about_more, cx, {"level": "major"})
    assert not explore.ruled_out({"allOf": [{"if": {"required": ["site"]}, "then": never_major}]}, cx, {"level": "major"})


def test_a_single_scale_has_one_rating_and_a_bad_one_is_refused():
    got = explore.route(CATALOG / "backyard-project", {"level": "minor"})
    assert got["steps"]["permits"] == "no" and got["steps"]["build"] == "yes"
    with pytest.raises(explore.ExploreError):
        explore.route(CATALOG / "backyard-project", {"level": "huge"})
    with pytest.raises(explore.ExploreError):
        explore.route(FIXTURES / "program-demo", {})


@pytest.mark.parametrize("folder", [V19, CATALOG / "backyard-project", CATALOG / "software-feature"])
def test_what_a_condition_says_is_what_the_runtime_does(folder):
    """Read each "Only when …" sentence back as a reader would, and compare it with ``build_plan`` at every rating."""
    loaded = load_recipe(folder)
    cx = loaded.recipe.complexity
    top = [s for s in explore.open_package(folder)["steps"] if any(w["kind"] == "rating" for w in s["when"])]
    assert top
    for c in tailoring.combinations(cx):
        plan = build_plan(loaded, ratings=dict(c)) if tailoring.is_multi(cx) else build_plan(loaded, level=c[tailoring.LEVEL_AXIS])
        runs = {s.path: s.included for s in plan.levels[0].steps}
        for s in top:
            text = next(w["text"] for w in s["when"] if w["kind"] == "rating").removeprefix("Only when ")
            said = False
            for either in text.split(", or "):
                axis, _, values = either.partition(" is ")
                value = c[tailoring.LEVEL_AXIS if axis == "the rating" else axis]
                said = said or value in values.replace(" or ", ", ").split(", ")
            assert said == runs[s["path"]], (s["path"], text, c)


def test_a_condition_on_two_ratings_reads_as_either():
    assert explore.rating_words({"approach": ["standard", "complex"], "software": ["engineered"]}) == "approach is standard or complex, or software is engineered"


def test_a_named_input_says_what_it_is_made_of(v19):
    by = {i["name"]: i for i in flat(v19["steps"])["shape/audit"]["inputs"]}
    assert by["design"]["text"] == "The result of “Design the process”, from this round"
    assert {"name": "stages", "text": ""} in by["design"]["holds"]
    said = {h["name"]: h["text"] for h in by["design"]["holds"]}
    assert said["excluded"] == "Stated limits of this version" and not any("Decision" in t or "§" in t for t in said.values())
    assert by["document"]["about"] == "A document (text/markdown)"
    idea = next(i for i in flat(v19["steps"])["profile"]["inputs"] if i["name"] == "idea")
    assert idea["about"] == "The process, in the owner's words"


@pytest.mark.slow
def test_a_rating_says_what_it_means_and_what_each_choice_brings_in(v19):
    now = {a["name"]: a for a in explore.open_package(CATALOG / "recipe-builder")["ratings"]["axes"]}
    assert "not about software the work already uses" in now["software"]["about"]
    for a in now.values():  # every value the owner can choose is explained
        assert all(f"\n{v}: " in a["about"] for v in a["scale"]), a["name"]
    old = {a["name"]: a for a in v19["ratings"]["axes"]}  # a recipe that does not say
    assert old["software"]["about"] == "" and v19["ratings"]["file"] == "prompts/profile.md"
    assert old["software"]["brings"]["none"] == [] and "Build each program to its examples" in old["software"]["brings"]["engineered"]
    assert "your decision in “Audit the design”" in old["software"]["brings"]["simple"]
    single = explore.open_package(CATALOG / "backyard-project")["ratings"]["axes"][0]
    assert single["brings"]["minor"] == [] and "Check permits and neighbours" in single["brings"]["major"]


@pytest.mark.slow
def test_a_recipe_as_the_builder_writes_it_explains_its_one_scale(tmp_path):
    """recipe-builder's ``package_generation`` puts the meaning on ``level``; its review checks it (Decision 0224)."""
    builder = CATALOG / "recipe-builder" / "prompts"
    said = " ".join((builder / "package_generation.md").read_text(encoding="utf-8").split())
    assert "a `description` on `level` that says what is rated, then one line for each value, `<value>: <what it means>`" in said
    assert "never add one to have something to describe" in said
    assert "does not say, in the owner's terms, what is rated and what each value means" in (builder.parent / "static" / "package_review_rubric.md").read_text(encoding="utf-8")

    root = tmp_path / "yard"
    shutil.copytree(CATALOG / "backyard-project", root)
    form = root / next(s for s in explore.open_package(root)["steps"] if s["id"] == "triage")["result"]["path"]
    schema = json.loads(form.read_text(encoding="utf-8"))
    schema["properties"]["level"]["description"] = "How big the project is.\nminor: an afternoon.\nstandard: a few days.\nmajor: needs a permit."
    form.write_text(json.dumps(schema), encoding="utf-8")
    assert load_recipe(root).warnings == []
    assert explore.open_package(root)["ratings"]["axes"][0]["about"].split("\n") == [
        "How big the project is.", "minor: an afternoon.", "standard: a few days.", "major: needs a permit."]
