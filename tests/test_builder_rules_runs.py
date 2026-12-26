"""The builder's earlier rules, held on recipe-builder@25 end to end (change 2026-12-builder-successor, Slice 4).

Each scenario was a run of an earlier version in ``test_recipe_builder_runs.py``; several rules share a run here.
"""

from __future__ import annotations

import copy
import json

import pytest

import test_recipe_builder_runs as old  # the scenarios' shared documents: the deferred package, the event brief, the HOA project
from baton import guides
from baton.recipe import load_recipe

import builderkit as k
from projectkit import git, packet_dir
from realkit import Director, calls, owner_does, run_events
from test_builder_successor_runs import assert_draft_is_ready, build, failures, project_with  # noqa: F401


def designed(stages: list[dict], ledger: list[dict] | None = None, **output) -> dict:
    """``k.design`` with other fields of its output set."""
    out = copy.deepcopy(k.design(stages, ledger))
    out["output"].update(output)
    return out


def drafted(files: dict[str, str], slug: str, design: dict, summary: str) -> dict:
    """package_generation's response for a whole package, with the design's ledger, discovery and handoff copied."""
    record = json.dumps({key: design["output"][key] for key in ("ledger", "discovery", "handoff")})
    return {"commit_files": {**{f"recipes/drafts/{slug}/{p}": t for p, t in files.items()}, f"recipes/ledgers/{slug}.ledger.json": record},
            "artifacts": {"ledger": record, "change_list": "# What changed\n\nEverything the design asks for.\n"},
            "output": {**k.generated([k.SURVEY], slug=slug)["output"], "summary": summary}}


def whole(root) -> dict[str, str]:
    return {p.relative_to(root).as_posix(): p.read_text(encoding="utf-8") for p in sorted(root.rglob("*"))
            if p.is_file() and p.name != "ledger.json" and "__pycache__" not in p.parts}


class Answering(k.BuilderDirector):
    """The owner's answers to a blocked step's questions, as given here."""

    answers: list[dict] = []

    def decide(self, p: dict) -> None:
        if p["kind"] == "escalation" and p.get("reason") == "blocked":
            self.asked.append((k.plain(p["ref"]), ",".join(q["id"] for q in p["questions"])))
            f = self.cli.home / "answers.json"
            f.write_text(json.dumps(self.answers), encoding="utf-8")
            self.cli.run("decide", self.run, p["ref"], "retry", "--answers", str(f), "--note", self.answers[0]["owner_words"])
            return
        super().decide(p)


# -- An implementation choice that shapes the process is the owner's, before design (Decision 0141) ----------------


@pytest.mark.slow
def test_a_shaping_choice_is_researched_and_decided_by_the_owner_before_design(project_with):  # noqa: F811
    ledger, full = k.LEDGER, [*k.LEDGER, old.PRINTED]
    stages = [k.SURVEY, k.PLANT]
    asks = {"status": "blocked", "output": {"discovery": [{**old.BEFORE, "status": "researched", "comparison": old.CHOSEN["comparison"]}],
                                            "ledger": ledger, "sources": []}, "questions_for_human": [old.QUESTION]}
    decided = {"output": {"discovery": [old.CHOSEN], "ledger": full, "sources": [{"title": "A gardening handbook", "url": None, "what_it_supports": "D1"}]}}
    design = designed(stages, full, discovery=[old.CHOSEN])
    record = {"ledger": full, "discovery": [old.CHOSEN], "handoff": None}
    unconfirmed = {**record, "ledger": [*ledger, {**old.PRINTED, "status": "researched", "owner_words": None}]}
    cli, project, script = project_with(k.script(
        stages, "standard", ledger=full, intake=k.intake("standard", ledger=ledger, discovery=[old.BEFORE]),
        research=[{"output": {"discovery": [old.BEFORE], "ledger": ledger, "sources": []}}, asks, decided], design=design,
        package_generation=[k.generated(stages, full, ledger_file=unconfirmed), k.generated(stages, full, ledger_file=record)]))
    run = k.start(cli)
    d = Answering(cli, project, run, person={"initial_approval": k.confirmed("standard", before_design_choices=True)})
    d.answers = old.ANSWER
    st = d.drive()
    assert st["state"] == "completed" and d.asked == [("research", "q1")]  # asked once, about the one choice
    assert d.steps.index("shape/i1/design") > max(i for i, s in enumerate(d.steps) if s == "research") and d.steps.count("research") == 3
    unanswered, recommendation = failures(project, run)
    assert unanswered[0] == "research"  # research cannot complete with the choice unanswered
    assert recommendation[0] == "package_generation"  # and a recommendation cannot stand in for the owner's choice
    assert "must be a `decision` the owner confirmed (with their words) or stated" in recommendation[1]
    assert json.loads((packet_dir(project, run, "research", 3) / "manifest.json").read_text(encoding="utf-8"))["prior_feedback"]["answers"] == old.ANSWER
    inst = st["groups"]["shape"]["instances"][0]["id"]
    seen = json.loads(k.input_text(project, run, f"shape/{inst}/i1/design", "research"))
    assert seen["discovery"][0]["decision"] == {"ledger_id": "E9"} and seen["discovery"][0]["comparison"]["recommendation"] == "A printed guide"
    assert next(e for e in seen["ledger"] if e["id"] == "E9")["owner_words"] == old.ANSWER[0]["owner_words"]
    kept = json.loads((project / "recipes" / "ledgers" / f"{k.SLUG}.ledger.json").read_text(encoding="utf-8"))
    assert kept["discovery"][0]["status"] == "decided"
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_a_choice_left_to_each_job_must_be_used_by_the_work_that_depends_on_it(project_with):  # noqa: F811
    table = old.deferred_script(k.LEDGER)
    stages = table["design"]["output"]["stages"][-3:]  # compare the ways, the owner chooses, make the plan
    design = designed(stages, discovery=[old.DEFERRED])
    # The generated package says the reasoning levels its design chose.
    recipe = old.DEFERRED_PACKAGE["recipe.yaml"].replace("[structured_output, web_access] }", "[structured_output, web_access], reasoning: high }") \
        .replace("requires: { capabilities: [structured_output] }", "requires: { capabilities: [structured_output], reasoning: high }")
    levels = {s["id"]: s.get("reasoning", {}).get("level") for s in stages}
    recipe = recipe.replace("web_access], reasoning: high", f"web_access], reasoning: {levels['research_options']}") \
        .replace("[structured_output], reasoning: high", f"[structured_output], reasoning: {levels['build_plan']}")
    unused = recipe.replace("{ name: choice, from: steps.decide.output, required: true }", "{ name: choice, from: run.inputs.goal, required: true }")
    assert unused != recipe
    good = {**old.DEFERRED_PACKAGE, "recipe.yaml": recipe}
    cli, project, _ = project_with(k.script(
        stages, intake=k.intake(discovery=[k.NONE_NEEDED, old.DEFERRED]), design=design,
        package_generation=[drafted({**good, "recipe.yaml": unused}, k.SLUG, design, "Plans in the way each job calls for"),
                            drafted(good, k.SLUG, design, "Plans in the way each job calls for")],
        research_options={"output": old.FINDINGS}, build_plan={"output": {"summary": "Plan made as chosen"}}))
    run = k.start(cli)
    st = k.BuilderDirector(cli, project, run, person={"initial_approval": k.confirmed()}).drive()
    assert st["state"] == "completed" and st["steps"]["research"]["state"] == "skipped"  # deferred: nothing to research while building
    ((step, why),) = failures(project, run)
    assert step == "package_generation" and "step `build_plan` must take the output of `decide`" in why
    assert_draft_is_ready(project)

    # In the process it built, the work waits for the owner's choice, and gets it with the findings.
    cli.run("vendor", str(project / "recipes" / "drafts" / k.SLUG))
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Use the process")
    job = cli.run("start", k.SLUG, "--inputs", json.dumps({"title": "Bed plan", "goal": "Plan the bed"}))["run_id"]
    d = k.BuilderDirector(cli, project, job, person={"decide": [{"choice": "A spreadsheet"}, {"choice": "A printed guide"}]},
                          decisions={"decide": [("reject", "Not that one; the printed guide."), ("approve", "Yes, the printed guide.")]},
                          route=lambda p: "owner" if p == "decide" else "builder")
    assert d.drive()["state"] == "completed" and d.steps == ["research_options", "decide", "decide", "build_plan"]
    assert json.loads(k.input_text(project, job, "build_plan", "choice")) == {"choice": "A printed guide"}
    assert json.loads(k.input_text(project, job, "build_plan", "findings")) == old.FINDINGS
    assert json.loads(k.input_text(project, job, "decide", "findings", attempt=2)) == old.FINDINGS


# -- What the design may not hand on ---------------------------------------------------------------------------------


@pytest.mark.slow
def test_a_stage_software_could_do_says_so_and_a_check_of_format_alone_is_refused(project_with):  # noqa: F811
    by_ai = {key: v for key, v in k.COUNT.items()} | {"done_by": "ai", "reasoning": {"level": "low", "reason": "A count by rule."}}
    said = {**by_ai, "executor_choice": old.CEILING}
    photo = {**k.PLANT, "acceptance": {"kind": "format", "what": "A photo was attached."}}
    good = [k.SURVEY, k.PLAN, k.PLANT]
    signal = {"axis": "software", "suggested": "simple", "reason": "A small program could work out how many plants each bed needs."}
    cli, project, run, d = build(project_with, k.script(
        good, design=[k.design([k.SURVEY, by_ai, k.PLANT]), k.design([k.SURVEY, said, photo]), {**k.design(good), "rating_signal": signal}]),
        decisions={"rating:software": [("dismiss", "Keep it without programs.")]})
    st = d.drive()
    assert st["state"] == "completed" and st["ratings"]["software"] == "none"
    no_record, format_only = failures(project, run)
    assert no_record[0] == format_only[0] == "shape/i1/design" and "executor_choice" in no_record[1] and "format" in format_only[1]
    assert [r for r, _ in d.owner_decisions if r.startswith("rating:")] == ["rating:software"]  # told once, at a ceiling of none


@pytest.mark.slow
def test_a_guessed_choice_and_a_record_nobody_makes_are_sent_back_to_the_design(project_with):  # noqa: F811
    guessed, confirmed = [*k.LEDGER, old.GUESSED, old.SMALL], [*k.LEDGER, old.VER_CONFIRMED, old.SMALL]
    stages = [k.SURVEY, k.PLANT]
    log = old.continuing_design(k.LEDGER, {**old.GARDEN_LOG, "produced_by": "harvest"})["output"]["handoff"]
    cli, project, _ = project_with(k.script(stages, ledger=confirmed, intake=k.intake(), design=[
        k.design(stages, guessed), {"status": "blocked", "output": k.design(stages, guessed)["output"], "questions_for_human": [old.VER_QUESTION]},
        designed(stages, confirmed, handoff=log), {**k.design(stages, confirmed), "questions_for_human": [old.SMALL_QUESTION]}]))
    run = k.start(cli)
    d = Answering(cli, project, run, person={"initial_approval": k.confirmed()})
    d.answers = [{"id": "A-VER-1", "answer": "Ask me first", "owner_words": old.VER_WORDS}]
    st = d.drive()
    assert st["state"] == "completed" and d.asked == [("shape/i1/design", "A-VER-1")]
    assert d.steps.count("shape/i1/design") == 4 and d.steps.count("shape/i1/audit") == 1  # the audit saw only the design that asked
    guess, record = failures(project, run)
    assert "ledger entry A-VER-1: a choice that is the owner's is still a guess" in guess[1] and "A-WATER-1" not in guess[1]
    assert "handoff record garden_log: produced_by 'harvest' is not a stage of this design" in record[1]
    inst = st["groups"]["shape"]["instances"][0]["id"]
    again = json.loads((packet_dir(project, run, f"shape/{inst}/i1/design", 3) / "manifest.json").read_text(encoding="utf-8"))["prior_feedback"]
    assert again["answers"][0]["owner_words"] == old.VER_WORDS
    asked = [q["id"] for e in run_events(project, run) if e["type"] == "result_submitted" and e["attempt"] == 4 for q in e["data"].get("questions", [])]
    assert asked == ["A-WATER-1"]  # a smaller guess is asked, and holds nothing up


# -- What reaches the steps --------------------------------------------------------------------------------------------


@pytest.mark.slow
def test_the_owners_procedures_reach_every_step_that_uses_them_and_research_may_run_on_an_api_model(project_with):  # noqa: F811
    from baton import runner_tools

    model = "anthropic/claude-sonnet-4-6"
    if runner_tools.search_backend(model) != "provider":
        pytest.skip(f"this LiteLLM's model list does not show web search for {model}")
    ledger, stages = [*k.LEDGER, k.SOIL], [k.SURVEY, k.PLANT]
    cli, project, script = project_with(k.script(stages, "standard", ledger=ledger, audit=[k.finding("Two kinds of work in one stage (check 21)"), k.CLEAN]))
    (cli.home / "secrets").mkdir(exist_ok=True)
    (cli.home / "secrets" / "anthropic_key").write_text("BATON-SENTINEL-researchkey01", encoding="utf-8")
    finish = {"status": "completed", "output": k.research(ledger)["output"], "notes": "searched and read"}
    options = {"mock_tool_calls": [{"id": "f1", "type": "function", "function": {"name": "finish", "arguments": json.dumps(finish)}}]}
    with (cli.home / "workers.yaml").open("a", encoding="utf-8") as f:
        f.write(f"api-research:\n  adapter: litellm_api\n  creator: anthropic\n  model: {model}\n"
                "  capabilities: [structured_output, long_form_writing, technical_reasoning, tool_use]\n  tier: strong\n"
                "  context_tokens: 200000\n  auth: { mode: api_key, env: { ANTHROPIC_API_KEY: \"secret:anthropic_key\" } }\n"
                f"  options: {json.dumps(options)}\n")
    (project / "docs").mkdir(exist_ok=True)
    (project / "docs" / "procedures.md").write_text(old.PROCEDURES, encoding="utf-8")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Our procedures")
    cli.run("attest", "docs/procedures.md", "--note", "That's how we do it now.")
    run = cli("start", "recipe-builder", "--workstream", k.BODY, "--inputs", json.dumps({
        **k.INPUTS, "base_recipe": "backyard-project@2",
        "profile": {"assumptions": [{"field": "occurrences", "value": "rare", "basis": "the owner said once a year"}]}}),
        "--bind", "context=docs/procedures.md", "--note", "Yes, learn from our manual.", expect=None).payload["run_id"]
    d = k.BuilderDirector(cli, project, run, person={"initial_approval": k.confirmed("standard")},
                          route=lambda p: "api-research" if p == "research" else k.route(p))
    st = d.drive()
    assert st["state"] == "completed" and "research" in d.steps
    first = calls(script)[0]
    assert first["step"] == "intake" and {"idea", "profile", "base_recipe", "recipes"} <= set(first["inputs"])
    assert {"backyard-project", "recipe-builder", "fit-check"} <= {r["id"] for r in json.loads(k.input_text(project, run, "intake", "recipes"))}
    inst = st["groups"]["shape"]["instances"][0]["id"]
    for step in ("intake", "research", f"shape/{inst}/i1/design", f"shape/{inst}/i1/audit", "design_approval", "package_generation"):
        assert k.input_text(project, run, step, "context") == old.PROCEDURES, step
    # Round 2 works from round 1's finding, and its audit sees the design it last reviewed (Decisions 0192, 0193).
    assert "check 21" in k.input_text(project, run, f"shape/{inst}/i2/design", "open_findings")
    assert "Survey then plant" in k.input_text(project, run, f"shape/{inst}/i2/audit", "previous_design")
    disp = next(e["data"] for e in run_events(project, run) if e["type"] == "dispatched" and e["step_path"] == "research")
    assert disp["profile"] == "api-research" and disp["tools"] == {"runner": ["search", "fetch"], "limit": 40, "search": "provider"}


# -- Quick guided runs -------------------------------------------------------------------------------------------------


@pytest.mark.slow
def test_the_quick_path_never_has_software_and_adopts_a_shipped_guide_a_quick_run_then_uses(project_with):  # noqa: F811
    shipped = guides.shipped()["lean-business-plan"].file.read_text(encoding="utf-8")
    adopt = {"action": "adopt", "base": "lean-business-plan", "why": "It is the plan the owner asked for"}
    cli, project, script = project_with({
        "intake": [k.intake("quick", "simple", guide_choice=adopt), k.intake("quick", guide_choice=adopt)],
        "guide_write": {"output": {"id": "lean-business-plan", "action": "adopted", "base": "lean-business-plan", "summary": "A lean plan", "changes": []},
                        "artifacts": {"guide": shipped}},
        "guide_approval~review": k.CLEAN, "produce": {"output": old.PRODUCED, "artifacts": {"deliverable": old.PLAN_DOC}}})
    run = k.start(cli, k.WATER)
    d = k.BuilderDirector(cli, project, run, person={
        "initial_approval": k.confirmed("quick"), "guide_approval": {"output": {"published": True}, "artifacts": {"quick_guide": shipped}}})
    assert d.drive()["state"] == "completed"
    ((step, why),) = failures(project, run)
    assert step == "intake" and "ratings" in why
    assert "guides" in calls(script)[0]["inputs"]
    assert next(g for g in json.loads(k.input_text(project, run, "guide_write", "guides")) if g["id"] == "lean-business-plan")["text"] == shipped
    guide = "guides/water-stand-plan.md"
    assert (project / guide).read_text(encoding="utf-8") == shipped

    cli.run("vendor", "quick-run", "--note", "Yes, do the quick run.")
    job = cli.run("start", "quick-run", "--inputs", json.dumps({"title": "Business plan", "request": "A business plan for the water stand"}),
                  "--bind", f"guide={guide}", "--note", "Use the guide we just made.", expect=None)["run_id"]
    assert Director(cli, project, job, route=lambda p: "builder").drive()["state"] == "completed"
    manifest = json.loads((packet_dir(project, job, "produce", 1) / "manifest.json").read_text(encoding="utf-8"))
    (used,) = [e for e in manifest["inputs"] if e["name"] == "guide"]
    assert used["source"]["kind"] == "deliverable" and used["source"]["run"] == run  # the guide the builder's owner approved
    assert (project / "docs" / "business-plan.md").read_text(encoding="utf-8") == old.PLAN_DOC


# -- Whole packages ----------------------------------------------------------------------------------------------------


@pytest.mark.slow
def test_a_stage_built_on_the_kit_carries_it_whole(project_with):  # noqa: F811
    cases = {**k.PLAN, "id": "cases", "title": "Work out the cases with the owner", "kit": "spec-by-example"}
    stages = [k.SURVEY, cases]
    kit_step = old.KIT_STEP.replace("title: Work out the cases with the owner\n", "title: Work out the cases with the owner\n    depends_on: [survey]\n") \
        .replace("tier: strong }\n    prompt", "tier: strong, reasoning: high }\n    prompt")
    assert "reasoning: high" in kit_step and "depends_on" in kit_step

    def package(edit: str | None = None) -> dict:
        files = k.package([k.SURVEY])
        files["recipe.yaml"] += kit_step
        for f in old.KIT.iterdir():
            files[f"static/spec-by-example/{f.name}"] = f.read_text(encoding="utf-8") + ("\nA friendlier line.\n" if f.name == edit else "")
        return drafted(files, k.SLUG, k.design(stages), "Works out the cases with you")

    cli, project, run, d = build(project_with, k.script(stages, package_generation=[package("guide.md"), package()]))
    assert d.drive()["state"] == "completed"
    ((step, why),) = failures(project, run)
    assert step == "package_generation" and "kit.modified: static/spec-by-example/guide.md differs from kit spec-by-example@1" in why
    draft = project / "recipes" / "drafts" / k.SLUG
    for f in old.KIT.iterdir():
        assert (draft / "static" / "spec-by-example" / f.name).read_bytes() == f.read_bytes()
    assert_draft_is_ready(project)


@pytest.mark.slow
def test_one_recipe_serves_a_one_off_and_a_series_with_its_record_offered(project_with):  # noqa: F811
    """Change 2026-12-builder-workstreams, criterion 7: nothing is asked about continuity; the record is a choice."""
    design = designed(old._event_stages(), [old.EVENT_GOAL], handoff=json.loads((old.EVENT / "ledger.json").read_text(encoding="utf-8"))["handoff"])
    slug = old.EVENT_SLUG
    cli, project, _ = project_with(k.script(
        design["output"]["stages"], slug=slug, intake=k.intake(ledger=[old.EVENT_GOAL]), design=design,
        package_generation=drafted(whole(old.EVENT), slug, design, "An event brief, once or for a series")))
    run = k.start(cli, old.EVENT_INPUTS)
    d = k.BuilderDirector(cli, project, run, person={"initial_approval": k.confirmed()})
    assert d.drive()["state"] == "completed" and failures(project, run) == []
    assert d.owner_decisions == [("initial_approval", "approve")] * 2 + [("owner_acceptance", "approve")] * 4
    assert whole(project / "recipes" / "drafts" / slug) == whole(old.EVENT)
    assert load_recipe(project / "recipes" / "drafts" / slug).recipe.optional_roles() == {"event_brief"}
    assert_draft_is_ready(project, slug)


@pytest.mark.slow
def test_a_process_that_waits_is_built_with_its_checks_and_ends_its_wait_on_the_answer(project_with):  # noqa: F811
    """Change 2026-12-builder-waiting-stages, criteria 9 and 12. How a built process waits is the engine's, tested there and on ``@23``."""
    from baton.engine import Api

    hoa = old._hoa_design()
    design = designed(hoa["output"]["stages"], old.HOA_LEDGER["ledger"], discovery=old.HOA_LEDGER["discovery"], handoff=old.HOA_LEDGER["handoff"])
    design["process_feedback"] = hoa["process_feedback"]
    slug, files = old.HOA_SLUG, whole(old.HOA)
    levels = {x["reasoning"]["level"] for x in design["output"]["stages"] if "reasoning" in x}  # @24 checks the package asks for them
    files["recipe.yaml"] = files["recipe.yaml"].replace("capabilities: [structured_output] }", f"capabilities: [structured_output], reasoning: {levels.pop()} }}")
    assert not levels
    cli, project, _ = project_with(k.script(
        design["output"]["stages"], "simple", "simple", slug=slug, intake=k.intake("simple", "simple", old.HOA_LEDGER["ledger"], discovery=old.HOA_LEDGER["discovery"]),
        design=design, package_generation=drafted(files, slug, design, "A home project that waits for the HOA"),
        plan={"output": {"summary": "A back fence", "materials": [{"name": "fence panel", "quantity": "12"}]}}))
    run = k.start(cli, old.HOA_INPUTS)
    d = k.BuilderDirector(cli, project, run, person={"initial_approval": k.confirmed("simple", "simple")})
    assert d.drive()["state"] == "completed" and failures(project, run) == []
    assert {"design_approval", "package_review"} <= set(d.steps) and "research" not in d.steps  # software: simple adds both, at a simple approach
    log = [json.loads(line) for line in (project / ".baton" / "project" / "events.jsonl").read_text(encoding="utf-8").splitlines()]
    (seen,) = [e["data"] for e in log if e["type"] == "process_feedback"]
    assert (seen["kind"], seen["text"], seen["run"]) == ("waste", old.SHARED_CHECK, run) and seen["qualified"].startswith("recipe-builder@25/")
    assert_draft_is_ready(project, slug)

    cli.run("vendor", str(project / "recipes" / "drafts" / slug), "--approved", "--note", "Yes, use both checks.")
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Use the HOA process")
    job = cli.run("start", slug, "--inputs", json.dumps({"title": "Back fence", "project": "Back fence", "hoa_answer_file": "answers/fence.json",
                                                         "start_date": "2027-01-10"}))["run_id"]
    cli.run("dispatch", job, "plan", "--worker", "builder", "--wait")
    owner_does(cli, project, job, "apply", {"sent_on": "2026-12-13"})
    cli("dispatch", job, "hoa_answer", "--worker", "program:report_answer", "--wait", expect=None)
    assert cli("status", job, expect=None).payload["steps"]["hoa_answer"]["state"] == "waiting"
    (project / "answers").mkdir()
    (project / "answers" / "fence.json").write_text(json.dumps({"answer": "refused", "date": "2026-12-20"}), encoding="utf-8")
    api = Api.open(project, director_id="alice@host1", home=cli.home)
    try:
        assert api.waits_check(job)["checked"][0]["result"] == "met"  # a refusal is an answer
    finally:
        api.close()
    owner_does(cli, project, job, "go_ahead", {"go": False, "notes": "They said no."})
    st = cli("status", job, expect=None).payload
    assert st["state"] == "completed" and {st["steps"][s]["state"] for s in ("start_day", "approve_order", "order_list")} == {"skipped"}
