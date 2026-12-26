"""recipe-builder@25 builds programs to the owner's examples, end to end (change 2026-12-builder-successor, Slice 3)."""

from __future__ import annotations

import json

import pytest

from baton.recipe import load_recipe

import builderkit as k
from projectkit import packet_dir
from test_builder_successor_runs import BOTH_FIRST, TAIL, assert_draft_is_ready, build, failures, handed_on, project_with  # noqa: F401

START = ["intake", "initial_approval", "shape/i1/design", "shape/i1/audit", "design_approval", "package_generation"]
LOOP = "build_programs/i1/each_program/i1"
BUILT = [f"{LOOP}/program_build", f"{LOOP}/program_review", "build_programs/i1/built_programs_check"]
END = [*TAIL[1:4], "package_review", *TAIL[4:]]


def engineered(project_with, person: dict, decisions: dict | None = None, **over):  # noqa: F811
    person = {"examples_approval": k.set_approved(), **person}
    return build(project_with, k.engineered(**over), "simple", "engineered", person=person, decisions=decisions)


@pytest.mark.slow
def test_a_program_is_built_to_supplied_guided_and_drafted_examples(project_with):  # noqa: F811
    sources = {"three-by-one": "supplied", "two-by-two": "guided", "narrow": "drafted"}
    cli, project, run, d = engineered(
        project_with,
        {"design_approval": k.build_list(supply=1, guide=1, draft=1), "examples_supply": k.supply("three-by-one"),
         "examples_routes": k.routes({"three-by-one": "supplied", "two-by-two": "guide", "narrow": "draft"}),
         "supplied_approval": k.judged("supplied", "three-by-one"), "guided_approval": k.judged("guided", "two-by-two"),
         "drafted_approval": k.judged("drafted", "narrow")},
        decisions={"guided_examples": [("approve", k.NOTE)]},
        guided_examples=[k.ASKS, k.written("two-by-two", rests_on="count_plants.made_up"), k.written("two-by-two")],
        examples_draft=[k.ASKS, k.written("narrow")],
        examples_place=[k.placed(sources, texts={"three-by-one": k.owner_text("two-by-two")}), k.placed(sources)])
    st = d.drive()
    assert st["state"] == "completed" and handed_on(project, run) == BOTH_FIRST
    assert sorted(d.asked) == [("examples_draft", "count_plants.narrow"), ("guided_examples", "count_plants.narrow")]
    made_up, altered = failures(project, run)
    assert made_up[0] == "guided_examples" and "'count_plants.made_up' is not an answer the owner confirmed to this step" in made_up[1]
    assert altered[0] == "examples_check" and "the owner's files are copied byte for byte" in altered[1]
    # A bad copy is placed again, and only the approved examples reach the program's builder.
    assert d.steps[-len(BUILT + END) - 8:] == ["examples_place", "examples_check"] * 2 + ["supplied_approval", "guided_approval", "drafted_approval",
                                                                                      "examples_approval"] + BUILT + END
    assert d.dispatches[d.steps.index(BUILT[0])][1] == "checker"  # not the vendor that wrote or placed the examples
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_supplied_examples_only_and_a_program_its_review_sends_back(project_with):  # noqa: F811
    three = dict.fromkeys(k.BEDS, "supplied")
    special = k.COUNT_PY.replace("plants = int(", 'plants = 0 if bed["width_m"] == 0.3 else int(')
    cli, project, run, d = engineered(
        project_with,
        {"design_approval": k.build_list(supply=3), "examples_supply": [k.supply(*k.BEDS, texts={"narrow": k.owner_text("two-by-two")}), k.supply(*k.BEDS)],
         "examples_routes": k.routes(three), "supplied_approval": [k.judged("supplied", *k.BEDS, reject={"narrow": "Wrong file."}), k.judged("supplied", *k.BEDS)]},
        decisions={"supplied_approval": [("reject", "count_plants/narrow: that is the wrong file."), ("approve", k.NOTE)]},
        examples_place=[k.placed(three, texts={"narrow": k.owner_text("two-by-two")}), k.placed(three)],
        program_build=[k.built(special), k.built()], program_review=[k.finding("The awkward bed is recognised, not handled"), k.CLEAN])
    st = d.drive()
    assert st["state"] == "completed" and handed_on(project, run) == BOTH_FIRST
    assert d.steps[:len(START)] == START and "guided_examples" not in d.steps and "examples_draft" not in d.steps
    assert d.steps.count("examples_supply") == 2 and d.steps.count("supplied_approval") == 2  # the owner corrects their own file
    assert d.steps[-len(BUILT + END) - 2:] == [*BUILT[:2], *[s.replace("each_program/i1", "each_program/i2") for s in BUILT], *END][-len(BUILT + END) - 2:]
    owner, review = failures(project, run)
    assert owner[0] == "supplied_approval" and "that is the wrong file" in owner[1]
    assert review[0] == BUILT[1] and "The awkward bed is recognised, not handled" in review[1]
    # Routing itself keeps the worker that placed the examples from building to them; the owner is shown each program at the end.
    build_step = next(p for p, _ in d.dispatches if p.endswith("/program_build"))
    el = cli("eligible", run, build_step, expect=None).payload
    assert any(x["profile"] == "builder" and "independence: different_vendor from examples_place" in " ".join(x["reasons"]) for x in el["excluded"])
    manifest = json.loads((packet_dir(project, run, "owner_acceptance", 1) / "manifest.json").read_text(encoding="utf-8"))
    assert "programs" in {i["name"] for i in manifest["inputs"]}
    for name in k.BEDS:
        assert (project / k.EXAMPLES / name / "inputs" / "bed.json").read_bytes() == (project / k.owner_file(name)).read_bytes()
    # The accepted draft is a recipe with a built program: adding it asks the owner about that program.
    assert all(t.built for t in load_recipe(project / "recipes" / "drafts" / k.SLUG).programs.values())
    flags = cli("vendor", str(project / "recipes" / "drafts" / k.SLUG), expect=4).payload
    assert [f["program"] for f in flags["flags"] if f["code"] == "program"] == [k.PROGRAM]
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_a_drafted_example_goes_back_to_its_writer_and_then_moves_to_another_source(project_with):  # noqa: F811
    drafts, moved = dict.fromkeys(k.BEDS, "drafted"), {**dict.fromkeys(k.BEDS, "drafted"), "narrow": "guided"}
    names = list(k.BEDS)
    cli, project, run, d = engineered(
        project_with,
        {"design_approval": k.build_list(draft=3),
         "examples_routes": [k.routes(dict.fromkeys(k.BEDS, "draft"), draft=[]), k.routes(dict.fromkeys(k.BEDS, "draft")),
                             k.routes({**dict.fromkeys(k.BEDS, "draft"), "narrow": "guide"}, keep=("three-by-one", "two-by-two"), notes={"narrow": "Ask me."})],
         "drafted_approval": [k.judged("drafted", *names, reject={"narrow": "None at all."}), k.judged("drafted", *names), k.judged("drafted", *names[:2])],
         "guided_approval": k.judged("guided", "narrow"),
         "examples_approval": [k.set_approved(narrow="Work it out with me."), k.set_approved()]},
        decisions={"guided_examples": [("approve", k.NOTE)], "drafted_approval": [("reject", "count_plants/narrow: no plants at all."), ("approve", k.NOTE)],
                   "examples_approval": [("reject", "count_plants/narrow: work it out with me instead."), ("approve", k.NOTE)]},
        examples_draft=[k.ASKS, k.written(*names, wrong={"narrow": {"plants": 1}}), k.written(*names), k.written()],
        guided_examples=[k.ASKS, k.written("narrow")],
        examples_place=[k.placed(drafts, wrong={"narrow": {"plants": 1}}), k.placed(drafts), k.placed(moved)])
    st = d.drive()
    assert st["state"] == "completed" and handed_on(project, run) == BOTH_FIRST
    assert [a for a in d.asked if a[0] == "check_routes"] == [("check_routes", "worker_failed")]  # a routing that contradicts itself
    assert (d.steps.count("examples_draft"), d.steps.count("guided_examples")) == (4, 2)
    reasons = [(s, w) for s, w in failures(project, run) if s != "check_routes"]
    assert [s for s, _ in reasons] == ["drafted_approval", "examples_approval"]
    about = json.loads((project / k.EXAMPLES / "narrow" / "about.json").read_text(encoding="utf-8"))
    assert about["source"] == "guided"  # the rejected case has one source at the end, and the two kept ones are as they were
    assert json.loads((project / k.EXAMPLES / "two-by-two" / "about.json").read_text(encoding="utf-8"))["source"] == "drafted"
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_a_program_that_fails_its_rounds_waits_for_the_owner_who_simplifies_it(project_with):  # noqa: F811
    three = dict.fromkeys(k.BEDS, "supplied")
    plain_stages = [k.SURVEY, k.PLANT]
    cli, project, run, d = engineered(
        project_with,
        {"design_approval": [k.build_list(supply=3), k.build_list(supply=3), k.NO_BUILD], "examples_supply": k.supply(*k.BEDS), "examples_routes": k.routes(three),
         "supplied_approval": k.judged("supplied", *k.BEDS)},
        examples_place=k.placed(three), program_build=[k.built(k.COUNT_PY + f"# round {n}\n") for n in (1, 2, 3)],
        program_review=k.finding("It does not do what the contract says"),
        design=[k.design(k.STAGES), k.design(plain_stages)], package_generation=[k.generated(k.STAGES), k.generated(plain_stages)],
        final_checks=k.final_checks(plain_stages))
    (limit,) = d.drive()["pending_decisions"]
    assert limit["kind"] == "iteration_limit" and [o["decision"] for o in limit["options"]] == ["retry", "extend", "abandon"]
    before = len(d.steps)
    cli("revise", run, "design_approval", "--reason", "Leave the counting to me.", expect=None)
    d.decisions["design_approval"] = [("approve", k.NOTE), ("reject", "Leave the counting to me; no program."), ("approve", k.NOTE)]
    st = d.drive()
    assert st["state"] == "completed" and handed_on(project, run) == BOTH_FIRST
    # The new answer has no program to build, so nothing about examples or building runs again (Decision 0201, amended).
    assert d.steps[before:] == ["design_approval", "shape/i2/design", "shape/i2/audit", "design_approval", "package_generation", *END]
    assert load_recipe(project / "recipes" / "drafts" / k.SLUG).programs == {}
