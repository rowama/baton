"""How hard a step's worker thinks (§5.2, §6.3, §8.4; Decisions 0240, 0242; change 2026-12-reasoning-effort)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from baton import known_workers, reasoning, reviews, vocab
from baton.adapters import ADAPTERS
from baton.engine import Api
from baton.known_workers import KnownWorkers
from baton.models import Requires, WorkerProfile
from baton.project import init
from baton.recipe import RecipeError, load_recipe

from harnesskit import calls, harness_profile, install_fake, set_outputs
from projectkit import git, make_git_project, make_home
from runkit import Clock, make_recipe

pytestmark = pytest.mark.not_slow("most of it is in-process; the tests that spawn Baton are marked slow")

LEVELS = ("low", "medium", "high", "max")
CAPS = ["structured_output", "tool_use"]


@pytest.fixture(scope="module")
def shipped() -> KnownWorkers:
    return known_workers.load(vocab.load(vocab.DEFAULT))


def profile(adapter: str = "claude_code", **kw) -> WorkerProfile:
    return WorkerProfile(**{"adapter": adapter, "creator": "acme", "auth": {"mode": "cli_login"}, "executable": "/bin/x", **kw})


def data(levels: dict | None = None, route: dict | None = None) -> KnownWorkers:
    """Known-workers data whose one harness offers ``levels``, and ``m`` the levels in ``route``."""
    src = [{"url": "https://example.com", "retrieved": "2026-12-20"}]
    return KnownWorkers.model_validate({
        "format": "baton-known-workers/1",
        "providers": {"claude_code": {"kind": "harness", "sources": src, "reasoning": {"args": ["--effort", "{level}"], "flag": "--effort", "levels": levels or {}}}},
        "routes": [{"creator": "acme", "alias": True, "provider": "claude_code", "adapter": "claude_code", "invocation": "m", "supported": True, "reasoning": route}],
    })


# -- the recipe key ----------------------------------------------------------


def recipe_with(tmp_path: Path, level: object) -> Path:
    root = make_recipe(tmp_path / "toy", [{
        "id": "draft", "requires": {"capabilities": ["structured_output"], "reasoning": level}, "output_schema": "schemas/out.json",
        "gates": [{"type": "schema"}, {"type": "review", "rubric": "prompts/rubric.md", "block_on": ["high"],
                                       "reviewer_requires": {"capabilities": ["structured_output"], "reasoning": level}}],
    }], schemas={"out.json": {"type": "object"}}, sme={"process": {"capabilities": ["structured_output"], "reasoning": level}})
    (root / "prompts" / "rubric.md").write_text("Check it.\n", encoding="utf-8")
    return root


@pytest.mark.parametrize("level", LEVELS)
def test_steps_reviewers_and_experts_may_name_a_level(tmp_path, level):
    r = load_recipe(recipe_with(tmp_path, level)).recipe
    assert r.steps[0].requires.reasoning == level
    assert reviews.review_node(r.steps[0], "~review").requires.reasoning == level
    assert r.sme.process.reasoning == level


@pytest.mark.parametrize("bad", ["xhigh", "ultra", "High", 3])
def test_any_other_level_is_refused(tmp_path, bad):
    with pytest.raises(RecipeError) as e:
        load_recipe(recipe_with(tmp_path, bad))
    assert "reasoning" in str(e.value)


# -- choosing the level ------------------------------------------------------


@pytest.mark.parametrize("want,offered,got", [
    ("high", ["low", "medium", "high", "max"], "high"),
    ("max", ["low", "medium", "high"], "high"),      # the nearest lower one
    ("medium", ["low", "high"], "low"),
    ("low", ["medium", "high"], "medium"),           # none lower: the lowest
])
def test_a_missing_level_becomes_the_nearest_lower_one(want, offered, got):
    assert reasoning.nearest(want, offered) == got


def test_the_plan_says_what_was_asked_what_was_passed_and_why():
    d = data({x: x for x in LEVELS}, {"low": "low", "high": "xhigh"})
    assert reasoning.plan(profile(), None, "none", d).describe() == {"asked": "default", "passed": "medium"}
    assert reasoning.plan(profile(), Requires(reasoning="max"), "none", d).describe() == {"asked": "max", "passed": "max"}
    p = reasoning.plan(profile(model="m"), Requires(reasoning="max"), "none", d)
    assert p.describe() == {"asked": "max", "passed": "high", "value": "xhigh", "why": "this model does not offer max"}
    assert p.args == ["--effort", "xhigh"]


def test_a_model_with_no_control_runs_as_it_is():
    p = reasoning.plan(profile(model="m"), Requires(reasoning="high"), "none", data({x: x for x in LEVELS}, {}))
    assert (p.passed, p.args) == (None, []) and "no known way" in p.why
    assert reasoning.plan(profile(), Requires(reasoning="high"), "none", None).args == []  # the data cannot be read
    for adapter in ("manual", "command", "program"):
        assert reasoning.plan(profile(adapter), Requires(reasoning="high"), "none", data()) is None


def test_the_owners_profile_wins_over_the_recipe(shipped):
    p = reasoning.plan(profile(reasoning="low"), Requires(reasoning="high"), "none", shipped)
    assert p.describe() == {"asked": "high", "passed": "low", "why": "the worker profile sets low"}


@pytest.mark.parametrize("adapter,args", [
    ("claude_code", ["--effort", "low"]), ("claude_code", ["--effort=low"]),
    ("codex", ["-c", "model_reasoning_effort=low"]), ("codex", ["--config=model_reasoning_effort=low"]),
])
def test_a_level_in_the_profiles_own_args_is_not_passed_twice(shipped, adapter, args):
    p = reasoning.plan(profile(adapter, args={"write": args}), Requires(reasoning="high"), "write", shipped)
    assert (p.passed, p.args) == (None, []) and "args.write" in p.why
    assert reasoning.plan(profile(adapter, args={"write": args}), Requires(reasoning="high"), "none", shipped).passed == "high"


# -- the data and the adapters -----------------------------------------------


@pytest.mark.parametrize("adapter,pair", [("claude_code", ["--effort", "max"]), ("codex", ["-c", "model_reasoning_effort=max"])])
def test_claude_code_and_codex_receive_the_level(shipped, tmp_path, adapter, pair):
    p = profile(adapter)
    level = reasoning.plan(p, Requires(reasoning="max"), "none", shipped)
    argv = ADAPTERS[adapter].command(p, tmp_path, tmp_path, None, "none", reasoning=level)
    assert argv[argv.index(pair[0]) + 1] == pair[1]
    if adapter == "codex":
        assert argv.index("exec") < argv.index("-c")
    assert pair[0] not in ADAPTERS[adapter].noop_command(p)  # a login or no-op check passes no level


def test_every_route_of_a_controlled_harness_offers_all_levels_or_says_which(shipped):
    for r in shipped.routes:
        control, levels = shipped.reasoning_of(r.provider, r.invocation)
        if control is not None and r.supported:
            assert levels, f"{r.provider} {r.invocation} offers no level"


@pytest.mark.parametrize("change,code", [
    (lambda raw: raw["providers"]["codex"]["reasoning"].update(args=["-c"]), "reasoning_no_level"),
    (lambda raw: raw["providers"]["openai"].update(reasoning=raw["providers"]["codex"]["reasoning"]), "reasoning_not_harness"),
    (lambda raw: next(r for r in raw["routes"] if r["provider"] == "openai").update(reasoning={"low": "low"}), "reasoning_no_control"),
    (lambda raw: raw["providers"]["codex"]["reasoning"]["levels"].update(ultra="ultra"), "invalid"),
])
def test_the_validator_refuses_a_level_nothing_can_pass(change, code):
    raw = yaml.safe_load(known_workers.default_path().read_text(encoding="utf-8"))
    change(raw)
    _, issues = known_workers.validate(raw, vocab.load(vocab.DEFAULT), set(ADAPTERS))
    assert f"known_workers.{code}" in [i.code for i in issues]


# -- a real dispatch ---------------------------------------------------------


@pytest.fixture
def project(tmp_path):
    """Two one-step works, ``hard`` (high) and ``plain`` (no level), and fake Claude Code and Codex workers."""
    out = {"output_schema": "schemas/out.json"}
    recipe = make_recipe(tmp_path / "toy", [
        {"id": "hard", "requires": {"capabilities": ["structured_output"], "reasoning": "high"}, **out},
        {"id": "plain", **out},
    ], schemas={"out.json": {"type": "object"}}, sme={"process": {"capabilities": ["structured_output"], "reasoning": "max"}})
    root = make_git_project(tmp_path / "proj")
    init(root)
    outputs = {"hard": {"output": {}}, "plain": {"output": {}}}
    bins = {n: install_fake(tmp_path / f"bin-{n}", n, outputs) for n in ("claude", "codex")}
    home = make_home(tmp_path / "home", harness_profile("claude", "claude_code", "acme", executable=str(bins["claude"]), capabilities=CAPS)
                     + harness_profile("codex", "codex", "zeta", executable=str(bins["codex"]), capabilities=CAPS)
                     + harness_profile("pinned-low", "codex", "zeta", executable=str(bins["codex"]), capabilities=CAPS, reasoning="low"))
    api = Api.open(root, director_id="alice@host1", home=home)
    api.vendor(recipe)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "vendor")
    return api, {n: e.parent for n, e in bins.items()}, api.start("toy", {"title": "Think"})["run_id"]


def recorded(api, run, step):
    return [e.data for e in api._ctx(run).log.events() if e.type == "dispatched" and e.step_path == step][-1]["reasoning"]


@pytest.mark.slow
def test_a_dispatch_passes_and_records_the_level(project):
    api, bins, run = project
    assert api.dispatch(run, "hard", "claude", wait=True)["outcome"] == "passed"
    assert api.dispatch(run, "plain", "codex", wait=True)["outcome"] == "passed"
    argv = calls(bins["claude"])[-1]["argv"]
    assert argv[argv.index("--effort") + 1] == "high"
    argv = calls(bins["codex"])[-1]["argv"]
    assert argv[argv.index("-c") + 1] == "model_reasoning_effort=medium"  # named by no one: medium, whatever config.toml says
    assert recorded(api, run, "hard") == {"asked": "high", "passed": "high"}
    assert recorded(api, run, "plain") == {"asked": "default", "passed": "medium"}
    text = "\n".join(p.read_text(encoding="utf-8") for p in Path(api.project.baton).rglob("*.md"))
    assert "Reasoning: high (the step asks for high)" in text


@pytest.mark.slow
def test_eligible_shows_each_workers_level_and_changes_no_order(project):
    api, _bins, run = project
    out = api.eligible(run, "hard")
    assert {e["profile"]: e["reasoning"] for e in out["eligible"]} == {
        "claude": {"asked": "high", "passed": "high"}, "codex": {"asked": "high", "passed": "high"},
        "pinned-low": {"asked": "high", "passed": "low", "why": "the worker profile sets low"}}
    assert [e["profile"] for e in out["eligible"]] == [e["profile"] for e in api.eligible(run, "plain")["eligible"]]
    assert {e["reasoning"]["passed"] for e in api.sme_eligible("process", run)["eligible"]} == {"max", "low"}


@pytest.mark.slow
def test_an_expert_gets_its_own_level(project):
    api, bins, run = project
    api.ask_sme("process", "How?", run_id=run, worker="claude", wait=True)
    argv = calls(bins["claude"])[-1]["argv"]
    assert argv[argv.index("--effort") + 1] == "max"
    (ev,) = [e.data for e in api._ctx(run).log.events() if e.type == "sme_requested"]
    assert ev["reasoning"] == {"asked": "max", "passed": "max"}


@pytest.mark.slow
def test_a_refused_level_flag_does_not_blame_the_workers_tools(tmp_path):
    from baton import capability_states as cs

    recipe = make_recipe(tmp_path / "toy", [{"id": "search", "requires": {"capabilities": ["structured_output", "web_access"]}, "output_schema": "schemas/out.json"}],
                         schemas={"out.json": {"type": "object"}})
    root = make_git_project(tmp_path / "proj")
    init(root)
    exe = install_fake(tmp_path / "bin", "claude", {"search": {"output": {}}})
    set_outputs(exe.parent, {"reject_flag": "--effort"})
    home = make_home(tmp_path / "home", harness_profile("claude", "claude_code", "acme", executable=str(exe), capabilities=[*CAPS, "web_access"]))
    api = Api.open(root, director_id="alice@host1", home=home, clock=Clock())
    api.vendor(recipe)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "vendor")
    run = api.start("toy", {"title": "Web"})["run_id"]
    assert api.dispatch(run, "search", "claude", wait=True)["outcome"] == "escalated"
    cls = [e.data for e in api._ctx(run).log.events() if e.type == "failure_classified"][-1]
    assert cls["code"] == "harness_flag_rejected", json.dumps(cls)
    assert cs.load(home) == {}
