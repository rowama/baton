"""recipe-builder@26, made as @24 (change 2026-12-builder-successor): what the package says, without running it."""

from __future__ import annotations

import json
import re

import pytest
import yaml

from baton import workstreams
from baton.recipe import build_plan, load_recipe

import builderkit as k
from conftest import ROOT

FROZEN = ROOT / "tests" / "fixtures" / "recipes"


@pytest.fixture(scope="module")
def loaded():
    return load_recipe(k.BUILDER)


def walk(steps):
    """Every step, without the groups that hold them."""
    for s in steps:
        if getattr(s, "steps", None):
            yield from walk(s.steps)
        else:
            yield s


def test_the_builder_loads_without_warnings_and_plans_at_every_rating(loaded):
    r = loaded.recipe
    assert r.ref == "recipe-builder@26" and r.provenance == "parent" and not loaded.warnings
    assert (r.parent.id, r.parent.version) == ("recipe-builder", 22)  # what it was made from, in the owner's words
    for approach in ("quick", "simple", "standard", "complex"):
        for software in ("none", "simple", "engineered"):
            assert build_plan(loaded, ratings={"approach": approach, "software": software}).levels


def test_the_script_checks_name_the_recipes_own_version(loaded):
    """The checks run a file of the vendored package, whose folder carries the version: a new version must change them too."""
    text = (k.BUILDER / "recipe.yaml").read_text(encoding="utf-8")
    paths = re.findall(r"\.baton/recipes/([\w-]+@\d+)/(\S+)", text)
    assert len(paths) == 9 and {ref for ref, _ in paths} == {loaded.recipe.ref}
    assert all((k.BUILDER / rel).is_file() for _, rel in paths)


def test_every_ai_step_and_every_reviewer_names_a_reasoning_level(loaded):
    levels = {}
    for s in walk(loaded.recipe.steps):
        if s.program is None and "human_judgment" not in s.requires.capabilities:
            levels[s.id] = s.requires.reasoning
        for g in s.gates:
            if g.type == "review":
                levels[f"{s.id}~review"] = g.reviewer_requires.reasoning
    assert {n for n, v in levels.items() if v == "high"} == {
        "intake", "design", "audit", "guided_examples", "guided_examples~review", "examples_draft", "examples_draft~review", "program_review",
        "rule_gap_review", "package_review"}
    assert {n for n, v in levels.items() if v == "medium"} == {
        "guide_write", "guide_approval~review", "research", "package_generation", "program_build", "walkthrough", "update_list"}
    assert {n for n, v in levels.items() if v == "low"} == {"examples_place", "examples_check", "built_programs_check", "final_checks"}


def test_the_ledger_is_kept_outside_the_drafts_bundle():
    """Decision 0246: a file inside a kept folder changes only with the folder, so the ledger has a place of its own."""
    raw = yaml.safe_load((k.BUILDER / "recipe.yaml").read_text(encoding="utf-8"))
    assert next(o for o in raw["project_outputs"] if o["role"] == "recipe_draft")["path"] == "recipes/drafts"
    text = "\n".join(p.read_text(encoding="utf-8") for p in sorted(k.BUILDER.rglob("*")) if p.suffix in (".md", ".yaml", ".py", ".json"))
    places = set(re.findall(r"recipes/(\w+)/(?:<[^>\n]+>|\{\{ run\.slug \}\})\.ledger\.json", text))
    assert places == {"ledgers"}, places


@pytest.mark.parametrize("version", [22, 23, 24, 25])
def test_the_versions_projects_are_pinned_to_are_kept_as_they_shipped(version):
    old = load_recipe(FROZEN / f"recipe-builder-v{version}")
    assert old.recipe.ref == f"recipe-builder@{version}" and not old.warnings
    names = {"profile", "generate", "accept"} if version < 24 else {"intake", "package_generation", "owner_acceptance"}
    assert names <= {s.id for s in walk(old.recipe.steps)}


def test_only_the_steps_that_wait_on_the_owner_belong_to_a_person(loaded):
    people = {s.id for s in walk(loaded.recipe.steps) if s.requires and "human_judgment" in s.requires.capabilities}
    assert people == set(k.OWNERS)
    assert {s.id for s in walk(loaded.recipe.steps) if s.program} == set(k.PROGRAMS)
    assert workstreams.active_records(loaded.recipe, None)


def test_programs_are_built_one_at_a_time_and_sent_back_to_their_builder():
    build = next(s for s in load_recipe(k.BUILDER).recipe.steps if s.id == "build_programs")
    loop = next(s for s in build.steps if s.id == "each_program")
    assert (loop.concurrency, loop.repeat_from, loop.max_iterations) == (1, "program_build", 3)
