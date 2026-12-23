"""Change 2026-12-builder-person-needs (Decision 0215): recipe-builder@19 says why each stage a person does needs a
person, and the delegation mark follows from the reason."""

from __future__ import annotations

import json
import re
from pathlib import Path

import pytest
from test_recipe_builder import AI_STAGE, OPEN, PERSON, PROGRAM_STAGE, design_valid

from baton.recipe import load_recipe

ROOT = Path(__file__).resolve().parents[1]
BUILDER = ROOT / "tests" / "fixtures" / "recipes" / "recipe-builder-v23"  # frozen by 2026-12-builder-successor
V18 = ROOT / "tests" / "fixtures" / "recipes" / "recipe-builder-v18"

SAFE = {"risky": False, "reason": "It can be changed later."}
RISKY = {"risky": True, "reason": "Only they may sign."}
PRINTER = {"needs": "operation", "reason": "Someone starts the print.", "operates": {"name": "the 3D printer"}}


def person(needs: str, **stage) -> dict:
    """A person's stage that needs a person for ``needs``, with no delegation mark unless ``stage`` gives one."""
    why = PRINTER if needs == "operation" else {"needs": needs, "reason": "Why, in the owner's words."}
    return {**{k: v for k, v in PERSON.items() if k != "delegation"}, "person": why, **stage}


def read(*parts: str) -> str:
    return " ".join(BUILDER.joinpath(*parts).read_text(encoding="utf-8").split())


def test_it_loads_and_v18_is_kept_as_a_fixture_without_the_field():
    loaded = load_recipe(BUILDER)
    assert loaded.recipe.ref == "recipe-builder@23" and not loaded.warnings
    assert load_recipe(V18).recipe.ref == "recipe-builder@18"
    old = json.loads((V18 / "schemas" / "design_out.json").read_text(encoding="utf-8"))
    assert "person" not in old["properties"]["stages"]["items"]["properties"]


def test_every_stage_a_person_does_says_why_and_no_other_stage_does():
    assert design_valid(PERSON)
    assert not design_valid({k: v for k, v in PERSON.items() if k != "person"})
    assert not design_valid({**PERSON, "person": {"needs": "authority"}})
    assert not design_valid({**PERSON, "person": {"needs": "authority", "reason": ""}})
    assert not design_valid({**PERSON, "person": {"needs": "equipment", "reason": "x"}})
    why = PERSON["person"]
    assert not design_valid({**AI_STAGE, "person": why}) and not design_valid({**PROGRAM_STAGE, "person": why})
    # An owner decision in a stage someone else does is the owner's authority already (Decision 0215, item 2).
    assert design_valid({**AI_STAGE, "owner_decision": "Send it?", "delegation": SAFE})


@pytest.mark.parametrize("needs", ["physical", "operation"])
def test_work_an_assistant_cannot_do_has_no_delegation_mark_unless_the_owner_decides_there(needs):
    assert design_valid(person(needs)) and design_valid(person(needs, owner_decision=None))
    assert not design_valid(person(needs, delegation=SAFE))
    assert design_valid(person(needs, traits={**OPEN, "effect": "irreversible"}))
    assert not design_valid(person(needs, owner_decision="Is it right?"))
    assert design_valid(person(needs, owner_decision="Is it right?", delegation=SAFE))


def test_the_owners_say_carries_its_mark_and_a_particular_persons_act_is_always_risky():
    assert design_valid(person("authority", delegation=SAFE)) and design_valid(person("authority", delegation=RISKY))
    assert not design_valid(person("authority"))
    assert not design_valid(person("identity"))
    assert not design_valid(person("identity", delegation=SAFE))
    assert design_valid(person("identity", delegation=RISKY))


def test_an_operation_stage_names_what_is_operated_and_may_point_at_how_it_is_reached():
    assert design_valid(person("operation"))
    assert design_valid(person("operation", person={**PRINTER, "operates": {"name": "the 3D printer", "discovery_id": "D2"}}))
    assert not design_valid(person("operation", person={k: v for k, v in PRINTER.items() if k != "operates"}))
    assert not design_valid(person("operation", person={**PRINTER, "operates": {"discovery_id": "D2"}}))
    assert not design_valid(person("physical", person={**PRINTER, "needs": "physical"}))


def test_how_it_is_reached_fits_a_discovery_record_as_the_prompt_says():
    import jsonschema

    record = {"id": "D2", "question": "How is the 3D printer reached?", "target_status": "none", "timing": "settled",
              "timing_reason": "The owner starts prints from its web page.", "status": "closed"}
    schema = json.loads((BUILDER / "schemas" / "discovery.json").read_text(encoding="utf-8"))
    jsonschema.validate([record], schema)
    design = read("prompts", "design.md")
    assert "`timing: settled` and `status: closed`" in design and "`operates.discovery_id`" in design


def test_the_patterns_prompts_and_rubrics_carry_the_reason_to_the_owner():
    patterns, design = read("static", "patterns.md"), read("prompts", "design.md")
    for needs in ("physical", "operation", "authority", "identity"):
        assert f"- `{needs}`: " in patterns and f"`{needs}` (" in design
    assert "never give a check to a person only to make it independent of an AI worker" in patterns
    assert "say why it needs a person, in the owner's terms" in design
    assert re.search(r"\| 40 \| [^|]*`person`[^|]*only to make a check independent of an AI worker \| high \|", read("static", "readiness.md"))
    assert "checks 21 to 27, and 40" in read("prompts", "audit.md")
    assert "why each stage a person does needs a person" in read("prompts", "generate.md")
    assert "The walkthrough does not say why a stage a person does needs a person" in read("prompts", "package_review_rubric.md")
