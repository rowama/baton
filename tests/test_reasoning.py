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


def command(shipped, tmp_path, adapter, level, **kw):
    p = profile(adapter, **kw)
    plan = reasoning.plan(p, Requires(reasoning=level), "none", shipped)
    return plan, ADAPTERS[adapter].command(p, tmp_path, tmp_path, None, "none", reasoning=plan)


def test_grok_receives_the_level_its_model_offers(shipped, tmp_path):
    plan, argv = command(shipped, tmp_path, "grok_build", "max", model="grok-4.7")
    assert argv[argv.index("--effort") + 1] == "xhigh" and plan.describe() == {"asked": "max", "passed": "max", "value": "xhigh"}
    plan, argv = command(shipped, tmp_path, "grok_build", "max", model="grok-4.5")  # it stops at high
    assert argv[argv.index("--effort") + 1] == "high" and plan.passed == "high"


@pytest.mark.parametrize("level,name", [("low", "low"), ("medium", "medium"), ("high", "high"), ("max", "xhigh")])
def test_antigravitys_level_chooses_the_model_name_and_the_profile_stays_one(shipped, tmp_path, level, name):
    p = profile("antigravity_cli", creator="google", model="gemini-4-hydrogen-high", model_id="google/gemini-4-hydrogen-20261112")
    plan = reasoning.plan(p, Requires(reasoning=level), "none", shipped)
    argv = ADAPTERS["antigravity_cli"].command(p, tmp_path, tmp_path, None, "none", reasoning=plan)
    assert argv.count("--model") == 1 and argv[argv.index("--model") + 1] == f"gemini-4-hydrogen-{name}"
    assert (p.model, p.canonical_model()) == ("gemini-4-hydrogen-high", "google/gemini-4-hydrogen-20261112")
    assert plan.describe()["value"] == f"gemini-4-hydrogen-{name}"


def test_an_antigravity_model_whose_other_names_are_unknown_runs_under_its_own(shipped, tmp_path):
    for model in ("gemini-4-neon-high", "gemini-4-hydrogen-low"):  # no names in the data; a name the owner chose
        plan, argv = command(shipped, tmp_path, "antigravity_cli", "medium", model=model)
        assert plan.passed is None and argv[argv.index("--model") + 1] == model


# -- API models ---------------------------------------------------------------

CATALOG = {
    "acme/deep": {"litellm_provider": "acme", "supports_reasoning": True, "supports_xhigh_reasoning_effort": True, "supports_max_reasoning_effort": True},
    "acme/plain": {"litellm_provider": "acme"},
    "acme/three": {"litellm_provider": "acme", "supports_reasoning": True},
    "acme/two": {"litellm_provider": "acme", "supports_reasoning": True, "reasoning_effort_levels": ["none", "high"]},
    "acme/no-low": {"litellm_provider": "acme", "supports_reasoning": True, "supports_low_reasoning_effort": False, "supports_xhigh_reasoning_effort": True},
}


@pytest.fixture
def catalog(monkeypatch):
    monkeypatch.setattr("baton.runner_tools._catalog", lambda: CATALOG)


def api_profile(model="acme/deep", **kw) -> WorkerProfile:
    return WorkerProfile(**{"adapter": "litellm_api", "creator": "acme", "model": model, **kw})


@pytest.mark.parametrize("model,levels", [
    ("acme/deep", {"low": "low", "medium": "medium", "high": "high", "max": "max"}),
    ("acme/three", {"low": "low", "medium": "medium", "high": "high"}),
    ("acme/two", {"high": "high"}),
    ("acme/no-low", {"medium": "medium", "high": "high", "max": "xhigh"}),
    ("acme/plain", {}), ("acme/unknown", {}),
    ("hub/acme/deep", {"low": "low", "medium": "medium", "high": "high", "max": "max"}),  # the same model through an intermediary
])
def test_an_api_models_levels_are_litellms(catalog, model, levels):
    assert reasoning.api_levels(api_profile(model)) == levels


def test_an_api_model_not_marked_as_reasoning_is_sent_nothing(catalog, tmp_path):
    for p, why in ((api_profile("acme/plain"), "does not mark"), (api_profile(options={"base_url": "http://localhost:1/v1"}), "does not mark"),
                   (api_profile(options={"reasoning_effort": "low"}), "own options")):
        plan = reasoning.plan(p, Requires(reasoning="high"), "none", None)
        assert plan.passed is None and why in plan.why
        assert "--reasoning" not in ADAPTERS["litellm_api"].command(p, tmp_path, tmp_path, None, "none", reasoning=plan)
    p = api_profile()
    argv = ADAPTERS["litellm_api"].command(p, tmp_path, tmp_path, None, "none", reasoning=reasoning.plan(p, None, "none", None))
    assert argv[argv.index("--reasoning") + 1] == "medium"
    assert "--reasoning" not in ADAPTERS["litellm_api"].noop_command(p)


def test_a_tool_loop_sends_back_the_thinking_its_provider_wants():
    from types import SimpleNamespace

    from baton.worker_runner import _message_dict, _reasoning_fields

    msg = SimpleNamespace(content="x", tool_calls=None, thinking_blocks=[{"type": "thinking", "thinking": "t", "signature": "s"}], reasoning_content="t")
    assert _message_dict(msg, _reasoning_fields("anthropic/m"))["thinking_blocks"] == msg.thinking_blocks
    assert _message_dict(msg, _reasoning_fields("deepseek/m"))["reasoning_content"] == "t"
    assert set(_message_dict(msg, _reasoning_fields("openai/m"))) == {"role", "content"}


@pytest.mark.slow
def test_litellm_takes_every_level_baton_would_send_to_a_shipped_route(shipped, monkeypatch):
    monkeypatch.setenv("LITELLM_LOCAL_MODEL_COST_MAP", "True")
    litellm = pytest.importorskip("litellm")
    sent = 0
    for r in shipped.routes:
        if r.adapter != "litellm_api" or not r.supported:
            continue
        p = WorkerProfile(adapter="litellm_api", creator=shipped.route_creator(r), model=r.invocation, model_id=r.model_id)
        provider, model = r.invocation.split("/", 1)
        for word in reasoning.api_levels(p).values():
            litellm.get_optional_params(model=model, custom_llm_provider=provider, reasoning_effort=word)
            sent += 1
    assert sent


@pytest.mark.slow
def test_the_api_runner_sends_the_level_and_the_track_record_keeps_it(tmp_path, monkeypatch):
    """The real child, with a stand-in for LiteLLM that writes down what it was called with."""
    pkg = tmp_path / "site" / "litellm"
    pkg.mkdir(parents=True)
    (pkg / "__init__.py").write_text(
        "import json, os\nfrom types import SimpleNamespace as N\n"
        "search = None\n"
        "def supports_response_schema(model): return False\n"
        "def completion_cost(completion_response): return 0.0\n"
        "def completion(**kw):\n"
        f"    open({str(tmp_path / 'sent.jsonl')!r}, 'a').write(json.dumps(kw.get('reasoning_effort')) + '\\n')\n"
        "    return N(choices=[N(message=N(content=json.dumps({'status': 'completed', 'output': {}}), tool_calls=None))], usage=None)\n", encoding="utf-8")
    monkeypatch.setattr("baton.runner_tools._catalog", lambda: CATALOG)
    recipe = make_recipe(tmp_path / "toy", [{"id": "hard", "requires": {"capabilities": ["structured_output"], "reasoning": "max"}, "output_schema": "schemas/out.json"}],
                         schemas={"out.json": {"type": "object"}})
    root = make_git_project(tmp_path / "proj")
    init(root)
    home = make_home(tmp_path / "home", yaml.safe_dump({"deep": {
        "adapter": "litellm_api", "creator": "acme", "model_id": "acme/deep", "model": "acme/deep", "capabilities": ["structured_output"],
        "env_mode": "inherit", "auth": {"mode": "none"}}}))
    monkeypatch.setenv("PYTHONPATH", str(tmp_path / "site"))
    a = Api.open(root, director_id="alice@host1", home=home)
    a.vendor(recipe)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "vendor")
    run = a.start("toy", {"title": "Think"})["run_id"]
    out = a.dispatch(run, "hard", "deep", wait=True)
    assert out["outcome"] == "passed", out
    assert (tmp_path / "sent.jsonl").read_text().split() == ['"max"']
    assert recorded(a, run, "hard") == {"asked": "max", "passed": "max"}
    from baton import assessment

    (rec,) = assessment.load_models(home).values()
    assert [o["reasoning"] for o in rec["outcomes"]] == ["max"]


@pytest.mark.parametrize("change,code", [
    (lambda raw: raw["providers"]["codex"]["reasoning"].update(args=["-c"]), "reasoning_no_level"),
    (lambda raw: raw["providers"]["openai"].update(reasoning=raw["providers"]["codex"]["reasoning"]), "reasoning_not_harness"),
    (lambda raw: next(r for r in raw["routes"] if r["provider"] == "openai").update(reasoning={"low": "low"}), "reasoning_no_control"),
    (lambda raw: raw["providers"]["codex"]["reasoning"]["levels"].update(ultra="ultra"), "invalid"),
    (lambda raw: raw["providers"]["antigravity_cli"]["reasoning"].update(levels={"low": "x"}), "reasoning_by_model"),
    (lambda raw: next(r for r in raw["routes"] if r.get("invocation") == "gemini-helium-high").update(reasoning={"low": "gemini-helium-low"}), "reasoning_model_names"),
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


# -- the shipped recipes and recipe builder (criterion 7) --------------------


def _walk(nodes):
    for n in nodes:
        yield from _walk(n.steps) if hasattr(n, "steps") else [n]


def test_every_ai_step_of_a_shipped_recipe_names_its_level():
    from baton.manual_gen import shipped_recipes

    for rid, root in shipped_recipes().items():
        loaded = load_recipe(root)
        assert not [w for w in loaded.warnings if "strong_but_low" in str(w)], rid
        wanted = [(s.id, s.requires) for s in _walk(loaded.recipe.steps) if s.program is None and "human_judgment" not in s.requires.capabilities]
        wanted += [(f"{s.id} review", g.reviewer_requires) for s in _walk(loaded.recipe.steps) for g in s.gates if g.type == "review"]
        wanted += [(f"sme.{k}", r) for k, r in (dict(loaded.recipe.sme) if loaded.recipe.sme else {}).items() if r is not None]
        assert [where for where, r in wanted if r.reasoning is None] == [], rid


def test_a_strong_model_asked_to_think_little_is_warned_about(tmp_path):
    def codes(**kw):
        root = make_recipe(tmp_path / "-".join(kw.values()), [{"id": "a", "requires": {"capabilities": ["structured_output"], **kw}, "output_schema": "schemas/out.json"}],
                           schemas={"out.json": {"type": "object"}})
        return [w.code for w in load_recipe(root).warnings]

    assert codes(tier="strong", reasoning="low") == ["requires.strong_but_low"]
    assert codes(tier="strong", reasoning="medium") == codes(tier="standard", reasoning="low") == []


BUILDER = Path(__file__).resolve().parents[1] / "examples" / "recipes" / "recipe-builder"


def test_recipe_builder_chooses_a_level_for_each_ai_stage_and_says_why():
    import jsonschema

    stage = json.loads((BUILDER / "schemas" / "design_out.json").read_text(encoding="utf-8"))["properties"]["stages"]["items"]
    base = {"id": "plan", "title": "Plan the bed", "needs": ["site notes"], "hands_on": ["a plan"], "on_failure": "revise", "done_by": "ai",
            "traits": {"rules": "partial", "input": "open", "repeatable": "not_required", "result": "certain", "check": "judgment", "effect": "none", "basis": "It weighs light and soil."},
            "acceptance": {"kind": "judgment", "what": "The plan fits the site."}}
    level = {"level": "high", "reason": "The planting follows this plan."}

    def valid(**kw):
        return jsonschema.Draft202012Validator(stage).is_valid({**base, **kw})

    assert valid(reasoning=level) and not valid()
    assert not valid(reasoning={"level": "high"}) and not valid(reasoning={**level, "level": "xhigh"})
    by_hand = {"done_by": "person", "person": {"needs": "physical", "reason": "Someone has to dig."}}
    assert valid(**by_hand) and not valid(**by_hand, reasoning=level)


def test_recipe_builders_prompts_and_rubrics_carry_the_level_through():
    def read(*p):
        return " ".join(BUILDER.joinpath(*p).read_text(encoding="utf-8").split())

    design = read("prompts", "design.md")
    assert "choose the lowest that should do the work well" in design and "say how hard it thinks and why" in design
    assert "| 47 | Each AI stage says how hard the model should think" in read("static", "readiness.md") and "40 to 47" in read("prompts", "audit.md")
    assert "copy the design's `reasoning.level` for the stage to `requires.reasoning`" in read("prompts", "package_generation.md")
    assert "whose `requires.reasoning` is missing or differs from the design's level" in read("static", "package_review_rubric.md")
