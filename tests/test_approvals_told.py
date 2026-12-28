"""An approval says what is being approved (change 2026-12-informed-decisions, slice 5; §7.1, §7.2, §13.1; Decision 0254)."""

from __future__ import annotations

import json

import pytest

from baton import briefing, engine, interactions
from baton.models import WorkerProfile
from baton.recipe import load_recipe
from conftest import ROOT
from conftest import make_recipe
from runkit import WRITER, make_recipe, start, write_result
from test_groups import store  # noqa: F401 (a fixture)

MODEL = WorkerProfile(adapter="command", vendor="acme", command="true", capabilities=["structured_output"], tier="strong")
EXAMPLES = ROOT / "examples" / "recipes"
OBJ = {"type": "object"}
ASK = {"type": "human", "prompt": "Use this?"}
SAID = "The van would do for the first year, and it costs less than hiring."
POINT = {"id": "van", "what": "One van is enough", "why": "The round takes a morning", "about": []}


def _recipe(tmp_path, **step):
    return make_recipe(tmp_path / "r", [
        {"id": "look", "output_schema": "schemas/out.json"},
        {"id": "plan", "depends_on": ["look"], "output_schema": "schemas/out.json", "gates": [{"type": "schema"}, ASK], **step},
    ], schemas={"out.json": OBJ})


def begin(ctx, path, profile=MODEL):
    return engine.begin_attempt(ctx, path, "m", profile)


def _manifest(p) -> dict:
    return json.loads((p.dir / "manifest.json").read_text(encoding="utf-8"))


@pytest.mark.not_slow("in-process engine calls, under 1 s")
def test_an_approved_step_must_say_what_it_is_and_the_request_opens_with_it(store, tmp_path):
    ctx = start(store, _recipe(tmp_path), {})
    p = begin(ctx, "look")
    assert "summary" not in _manifest(p)  # nobody approves this one
    write_result(p, {}, summary="The round was looked at.", determinations=[POINT])
    engine.submit(ctx, "look")

    p = begin(ctx, "plan")
    assert _manifest(p)["summary"] == "required" and "determinations" not in _manifest(p)
    assert "**`summary` is required here:**" in (p.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    write_result(p, {}, summary="  ")
    out = engine.submit(ctx, "plan")
    assert out.outcome != "needs_human" and "summary is required" in str(out.reasons)

    write_result(begin(ctx, "plan"), {}, summary=SAID)
    assert engine.submit(ctx, "plan").outcome == "needs_human"
    (pd,) = interactions.stamp(ctx, engine.pending_decisions(ctx))
    req = interactions.build(None, ctx, pd)
    assert req["briefing"]["summary"] == SAID and [d["what"] for d in req["briefing"]["worked_out"]] == [POINT["what"]]
    assert req["briefing"]["standing"]["proposed"] == [POINT["what"]] and list(req).index("briefing") < list(req).index("context")
    engine.decide(ctx, "plan", "approve", "Yes, the van.")
    assert [d["status"] for d in briefing.determinations(ctx)] == ["decided"]


@pytest.mark.not_slow("in-process engine calls, under 1 s")
def test_a_blocked_or_failed_result_is_not_asked_for_a_summary(store, tmp_path):
    from runkit import informed

    ctx = start(store, _recipe(tmp_path), {})
    write_result(begin(ctx, "look"), {})
    engine.submit(ctx, "look")
    q = informed([{"id": "days", "ask": "Which days?", "why": "It sets the round", "brief": "A short summary of what the answer decides, what each choice means and costs, and the recommendation."}])
    write_result(begin(ctx, "plan"), None, status="blocked", questions_for_human=q)
    assert engine.submit(ctx, "plan").outcome == "escalated"


@pytest.mark.not_slow("in-process engine calls, under 1 s")
def test_a_person_doing_an_approved_step_is_not_asked_for_one(store, tmp_path):
    ctx = start(store, _recipe(tmp_path), {})
    write_result(begin(ctx, "look"), {})
    engine.submit(ctx, "look")
    p = begin(ctx, "plan", WRITER)
    assert "summary" not in _manifest(p)
    write_result(p, {})
    assert engine.submit(ctx, "plan").outcome == "needs_human"


def test_the_shipped_recipes_must_say_what_they_worked_out():
    want = {("fit-check", "assess"), ("project-review", "recommend"), ("recipe-builder", "shape/design")}
    from baton.models import Group

    def steps(nodes, prefix=""):
        for n in nodes:
            if isinstance(n, Group):
                yield from steps(n.steps, f"{prefix}{n.id}/")
            else:
                yield prefix + n.id, n

    got = {(name, path) for name in ("fit-check", "project-review", "recipe-builder")
           for path, n in steps(load_recipe(EXAMPLES / name).recipe.steps) if n.determinations == "required"}
    assert got == want
    for name, prompt in (("fit-check", "assess"), ("project-review", "recommend"), ("recipe-builder", "design")):
        text = (EXAMPLES / name / "prompts" / f"{prompt}.md").read_text(encoding="utf-8")
        assert "before they are asked anything" in text and "`determinations`" in text and "They are proposals" in text


@pytest.mark.parametrize("old", ["fit-check-v7", "project-review-v2", "recipe-builder-v25"])
def test_the_versions_before_ask_for_nothing_new(old):
    loaded = load_recipe(ROOT / "tests" / "fixtures" / "recipes" / old)
    name, version = old.rsplit("-v", 1)
    assert loaded.recipe.ref == f"{name}@{version}" and "determinations: required" not in (loaded.root / "recipe.yaml").read_text(encoding="utf-8")


def test_the_directors_skill_is_no_larger_than_it_was():
    """Criterion 17: rules the runtime holds leave the skill, so adding one means taking one out."""
    assert len((ROOT / "skills" / "baton-director" / "SKILL.md").read_bytes()) <= 62_134
