"""Routing: eligibility, independence, preferences, escalation (§8.4; §18 #2)."""

from __future__ import annotations

from pathlib import Path

import pytest

from baton.engine import Api
from baton.packet import EngineError
from baton.project import init

from projectkit import make_home, packet_dir, write_result
from runkit import Clock, make_recipe

PROFILES = """\
alice:
  adapter: manual
  vendor: acme
  capabilities: [structured_output]
  tier: strong
bob:
  adapter: manual
  vendor: ACME
  capabilities: [structured_output]
  tier: basic
carol:
  adapter: manual
  vendor: zenith
  capabilities: [structured_output]
  tier: standard
weak:
  adapter: manual
  vendor: other
  capabilities: []
  tier: strong
"""


@pytest.fixture
def routed(tmp_path):
    recipe = make_recipe(
        tmp_path / "toy",
        [
            {"id": "draft", "requires": {"capabilities": ["structured_output"], "tier": "standard"}, "output_schema": "schemas/out.json"},
            {
                "id": "review",
                "depends_on": ["draft"],
                "requires": {"capabilities": ["structured_output"]},
                "independence": {"from_step": "draft", "level": "different_vendor"},
                "output_schema": "schemas/out.json",
            },
            {"id": "look", "depends_on": ["review"], "requires": {"capabilities": ["vision"]}, "output_schema": "schemas/out.json"},
        ],
        schemas={"out.json": {"type": "object"}},
    )
    root = tmp_path / "proj"
    root.mkdir()
    init(root)
    home = make_home(tmp_path / "home", PROFILES)
    api = Api.open(root, director_id="alice@host1", home=home, clock=Clock())
    api.vendor(recipe)
    run = api.start("toy", {"title": "Routing"})["run_id"]
    return api, root, run


def names(out: dict) -> list[str]:
    return [e["profile"] for e in out["eligible"]]


def excluded(out: dict) -> dict[str, list[str]]:
    return {e["profile"]: e["reasons"] for e in out["excluded"]}


def pass_step(api: Api, root: Path, run: str, step: str, worker: str) -> None:
    d = api.dispatch(run, step, worker)
    write_result(packet_dir(root, run, step, d["attempt"]), {})
    assert api.submit(run, step)["outcome"] == "passed"


@pytest.mark.slow
def test_requirements_filter_with_reasons(routed):
    api, root, run = routed
    out = api.eligible(run, "draft")
    assert names(out) == ["alice", "carol"]
    ex = excluded(out)
    assert ex["bob"] == ["needs tier standard; profile is basic"]
    assert ex["weak"] == ["missing capabilities: structured_output"]
    assert out["escalated"] is False


def test_preferences_reorder_and_exclude_but_never_add(routed):
    api, root, run = routed
    (root / ".baton" / "preferences.yaml").write_text("prefer:\n  by_step: { draft: [weak, carol] }\n", encoding="utf-8")
    out = api.eligible(run, "draft")
    assert names(out) == ["carol", "alice"]  # weak is preferred but ineligible: never added
    assert "preferred for step draft" in out["eligible"][0]["reasons"]
    (root / ".baton" / "preferences.yaml").write_text(
        "prefer:\n  by_capability: { structured_output: [carol] }\nexclude: [alice]\n", encoding="utf-8"
    )
    out = api.eligible(run, "draft")
    assert names(out) == ["carol"]
    assert "excluded by preferences.yaml" in excluded(out)["alice"]
    with pytest.raises(EngineError) as e:
        api.dispatch(run, "draft", "alice")
    assert e.value.code == "routing.ineligible" and "preferences" in str(e.value)


@pytest.mark.slow
def test_bad_preferences_are_configuration(routed):
    api, root, run = routed
    (root / ".baton" / "preferences.yaml").write_text("prefer: { by_model: {} }\n", encoding="utf-8")
    with pytest.raises(EngineError) as e:
        api.eligible(run, "draft")
    assert e.value.code == "configuration.preferences"


def test_independence_uses_the_recorded_worker(routed):
    api, root, run = routed
    pass_step(api, root, run, "draft", "alice")
    out = api.eligible(run, "review")
    assert names(out) == ["carol"]  # weak lacks structured_output
    ex = excluded(out)
    assert any("independence: different_vendor from draft (done by alice, creator acme" in r for r in ex["alice"])
    assert any("independence" in r for r in ex["bob"])  # vendor match is case-insensitive
    # The record, not this machine's profiles, says who did draft.
    (Path(api.project.home) / "workers.yaml").write_text(PROFILES.replace("vendor: acme", "vendor: renamed"), encoding="utf-8")
    assert "alice" not in names(api.eligible(run, "review"))
    with pytest.raises(EngineError) as e:
        api.dispatch(run, "review", "bob")
    assert e.value.code == "routing.ineligible"


@pytest.mark.slow
def test_no_eligible_worker_escalates_and_never_fails_the_run(routed):
    api, root, run = routed
    pass_step(api, root, run, "draft", "alice")
    pass_step(api, root, run, "review", "carol")
    out = api.eligible(run, "look")
    assert out["eligible"] == [] and out["escalated"] is True
    assert out["needs_owner"] is True
    st = api.status(run)
    assert st["state"] == "active"
    assert st["steps"]["look"]["state"] == "escalated"
    pending = st["pending_decisions"][0]
    assert pending["reason"] == "no_eligible_worker"
    assert any(r.startswith("alice: missing capabilities: vision") for r in pending["reasons"])
    # Asking again does not escalate twice.
    assert api.eligible(run, "look")["escalated"] is False
    # Once the owner says retry, the step is ready again (e.g. after a vision-capable profile is added).
    api.decide(run, "look", "retry", note="added a vision profile")
    assert api.status(run)["steps"]["look"]["state"] == "ready"


@pytest.mark.slow
def test_worker_selected_records_vendor_and_model(routed):
    api, root, run = routed
    api.dispatch(run, "draft", "carol")
    ev = [e for e in api.project.store.run(run).events() if e.type == "worker_selected"][-1]
    # Identity and route as at dispatch (0075); vendor is still written, equal to creator.
    assert {k: v for k, v in ev.data.items() if k != "excluded"} == {"profile": "carol", "vendor": "zenith", "creator": "zenith", "adapter": "manual",
                                                                       "included": False}
    # Every dispatch records who routing left out and why, not only a dispatch that found nobody (§8.4).
    assert ev.data["excluded"] == [{"profile": "bob", "reasons": ["needs tier standard; profile is basic"]},
                                   {"profile": "weak", "reasons": ["missing capabilities: structured_output"]}]



def test_worker_selected_records_identity_and_route(tmp_path):
    from baton.models import WorkerProfile
    from baton.routing import identity_from_record, identity_record

    p = WorkerProfile.model_validate({"adapter": "litellm_api", "creator": "anthropic", "model_id": "anthropic/claude-opus-5-5",
                                      "provider": "openrouter", "model": "openrouter/anthropic/claude-opus-5.5"})
    rec = identity_record("routed", p)
    assert rec == {"profile": "routed", "vendor": "anthropic", "creator": "anthropic", "model_id": "anthropic/claude-opus-5-5",
                   "provider": "openrouter", "model": "openrouter/anthropic/claude-opus-5.5", "adapter": "litellm_api"}
    assert identity_from_record(rec).model_id == "anthropic/claude-opus-5-5"


def test_an_event_from_before_0075_has_unknown_model_identity():
    from baton.routing import identity_from_record

    old = identity_from_record({"profile": "api", "vendor": "openai", "model": "openai/some-model"})
    # creator is the recorded vendor; the model string is a route, never an identity.
    assert old.creator == "openai" and old.model_id is None and old.model == "openai/some-model"


# ---------------------------------------------------------------------------
# Independence by identity, not route (0076)
# ---------------------------------------------------------------------------

from baton.routing import WorkerIdentity, independence_reason, same_at  # noqa: E402

DIRECT = WorkerIdentity("direct", "anthropic", "anthropic/claude-opus-5-5", "anthropic", "anthropic/claude-opus-5-5", "litellm_api")
ROUTED = WorkerIdentity("routed", "anthropic", "anthropic/claude-opus-5-5", "openrouter", "openrouter/anthropic/claude-opus-5.5", "litellm_api")
SONNET = WorkerIdentity("sonnet", "anthropic", "anthropic/claude-sonnet-5-5", "anthropic", "anthropic/claude-sonnet-5-5", "litellm_api")
GPT = WorkerIdentity("gpt", "openai", None, "openai", "openai/some-model", "litellm_api")
LEGACY_A = WorkerIdentity("a", "acme", None, None, "acme/one", "litellm_api")
LEGACY_B = WorkerIdentity("b", "acme", None, None, "acme/two", "litellm_api")


def test_the_same_model_on_another_route_satisfies_neither_level():
    assert same_at("different_model", DIRECT, ROUTED)
    assert same_at("different_vendor", DIRECT, ROUTED)
    assert not same_at("different_profile", DIRECT, ROUTED)


def test_distinct_models_of_one_creator_satisfy_only_different_model():
    assert not same_at("different_model", DIRECT, SONNET)
    assert same_at("different_vendor", DIRECT, SONNET)


def test_unknown_identity_is_never_proof_of_independence():
    # Same creator, model strings differ, no model_id: not proven different (no fallback to strings).
    assert same_at("different_model", LEGACY_A, LEGACY_B)
    assert "set model_id" in independence_reason("different_model", "draft", LEGACY_B, LEGACY_A)
    # Known, differing creators are different models even without model_id.
    assert not same_at("different_model", GPT, DIRECT)
    assert not same_at("different_vendor", GPT, DIRECT)
    # An unknown creator proves nothing.
    nobody = WorkerIdentity("x", None, None)
    assert same_at("different_vendor", nobody, GPT) and same_at("different_model", nobody, GPT)


@pytest.mark.parametrize("a,b", [("xai", "x-ai"), ("zai", "z-ai"), ("mistral", "mistralai"), ("meta-llama", "Meta"), ("bytedance-seed", "bytedance")])
def test_two_spellings_of_one_creator_are_one_vendor(a, b):
    # 0239, item 5: a Grok route recorded as xai and one listed as x-ai are the same vendor, old runs included.
    from baton.routing import identity_from_record

    one = WorkerIdentity("one", a, f"{a}/m-1", "p", "m-1", "litellm_api")
    two = WorkerIdentity("two", b, f"{b.lower()}/m-1", "openrouter", "m-1", "litellm_api")
    other = WorkerIdentity("other", b, f"{b.lower()}/m-2", "openrouter", "m-2", "litellm_api")
    assert same_at("different_vendor", one, two) and same_at("different_vendor", two, one)
    assert same_at("different_model", one, two)
    assert same_at("different_vendor", one, other) and not same_at("different_model", one, other)
    old = identity_from_record({"profile": "old", "vendor": a, "model": "m-1"})  # an event from before 0075
    assert same_at("different_vendor", old, two) and same_at("different_model", old, two)
    assert old.creator == a  # the record is read as it was written
    assert not same_at("different_vendor", one, DIRECT)


def test_people_are_different_models_but_one_creator():
    from baton.models import WorkerProfile
    from baton.routing import identity_of

    ann = identity_of("ann", WorkerProfile.model_validate({"adapter": "manual", "creator": "human", "person": "ann"}))
    ben = identity_of("ben", WorkerProfile.model_validate({"adapter": "manual", "creator": "human", "person": "ben"}))
    assert not same_at("different_model", ann, ben) and same_at("different_vendor", ann, ben)


MODEL_PROFILES = """\
direct:
  adapter: manual
  creator: anthropic
  model_id: anthropic/claude-opus-5-5
  provider: anthropic
  capabilities: [structured_output]
  tier: strong
routed:
  adapter: manual
  creator: anthropic
  model_id: anthropic/claude-opus-5-5
  provider: openrouter
  capabilities: [structured_output]
  tier: strong
sonnet:
  adapter: manual
  creator: anthropic
  model_id: anthropic/claude-sonnet-5-5
  capabilities: [structured_output]
  tier: strong
legacy:
  adapter: manual
  vendor: anthropic
  capabilities: [structured_output]
  tier: strong
"""


@pytest.mark.slow
def test_different_model_routing_uses_recorded_identity_and_stays_stable(tmp_path):
    recipe = make_recipe(
        tmp_path / "toy",
        [
            {"id": "draft", "requires": {"capabilities": ["structured_output"]}, "output_schema": "schemas/out.json"},
            {"id": "review", "depends_on": ["draft"], "requires": {"capabilities": ["structured_output"]},
             "independence": {"from_step": "draft", "level": "different_model"}, "output_schema": "schemas/out.json"},
        ],
        schemas={"out.json": {"type": "object"}},
    )
    root = tmp_path / "proj"
    root.mkdir()
    init(root)
    home = make_home(tmp_path / "home", MODEL_PROFILES)
    api = Api.open(root, director_id="alice@host1", home=home, clock=Clock())
    api.vendor(recipe)
    run = api.start("toy", {"title": "Models"})["run_id"]
    pass_step(api, root, run, "draft", "direct")
    out = api.eligible(run, "review")
    assert names(out) == ["sonnet"]
    ex = excluded(out)
    assert "routed" in ex and "direct" in ex and any("set model_id" in r for r in ex["legacy"])
    # Changing this machine's profiles later does not reinterpret the recorded worker.
    (Path(api.project.home) / "workers.yaml").write_text(
        MODEL_PROFILES.replace("model_id: anthropic/claude-opus-5-5\n  provider: anthropic", "model_id: anthropic/other\n  provider: anthropic"), encoding="utf-8")
    assert "routed" in excluded(api.eligible(run, "review"))
