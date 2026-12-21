"""The owner asks for more thinking when they decide to try again (§8.5; Decision 0242, item 7; change 2026-12-reasoning-effort)."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

import pytest

from baton import reasoning
from baton.engine import Api
from baton.packet import EngineError
from baton.project import init

from harnesskit import harness_profile, install_fake, set_outputs
from projectkit import git, make_git_project, make_home
from test_groups import HIGH, slice_recipe, write_recipe

pytestmark = pytest.mark.slow

CAPS = ["structured_output", "tool_use"]


class Work:
    """A project whose one worker is a fake Claude Code."""

    def __init__(self, tmp_path: Path, recipe: Path, outputs: dict[str, Any], **profile: Any):
        root = make_git_project(tmp_path / "proj")
        init(root)
        self.exe = install_fake(tmp_path / "bin", "claude", outputs)
        home = make_home(tmp_path / "home", harness_profile("claude", "claude_code", "acme", executable=str(self.exe), capabilities=CAPS, **profile))
        self.api = Api.open(root, director_id="alice@host1", home=home)
        self.api.vendor(recipe)
        git(root, "add", "-A")
        git(root, "commit", "-qm", "vendor")
        self.run = self.api.start("loop", {"title": "Auth"})["run_id"]

    def outputs(self, spec: dict[str, Any]) -> None:
        set_outputs(self.exe.parent, spec)

    def do(self, path: str) -> dict[str, Any]:
        return self.api.dispatch(self.run, path, "claude", wait=True)

    def level(self, path: str) -> dict[str, Any]:
        return [e.data["reasoning"] for e in self.api._ctx(self.run).log.events() if e.type == "dispatched" and e.step_path == path][-1]

    def pending(self) -> dict[str, Any]:
        (p,) = self.api.status(self.run)["pending_decisions"]
        return p

    def offers(self) -> list[str]:
        return [o["decision"] for o in self.pending()["options"] if o.get("harder")]

    def last_decision(self) -> Any:
        return [e for e in self.api._ctx(self.run).log.events() if e.type == "human_decision"][-1]


def test_an_escalated_step_rises_for_the_tries_allowed_and_then_returns(tmp_path):
    recipe = write_recipe(tmp_path / "r", [{"id": "draft"}])
    w = Work(tmp_path, recipe, {"draft": {"status": "failed", "output": None, "notes": "could not"}})
    assert w.do("draft")["outcome"] == "escalated"
    assert w.level("draft") == {"asked": "default", "passed": "medium"} and w.offers() == ["retry"]
    offer = w.pending()["options"][0]["harder"]
    assert offer["label"] == "Think harder this time" and "plan or budget" in offer["effect"]
    w.api.decide(w.run, "draft", "retry", "Think about it more.", harder=True)
    dec = w.last_decision()
    assert dec.data["reasoning"] == "harder"
    assert w.api.eligible(w.run, "draft")["eligible"][0]["reasoning"]["passed"] == "high"
    w.do("draft")
    assert w.level("draft") == {"asked": "default", "passed": "high", "raised_by": f"d{dec.seq}",
                                "why": f"the owner asked for more thinking (d{dec.seq})"}
    # Again, from the level last used; at the top there is nothing more to offer.
    w.api.decide(w.run, "draft", "retry", "More.", harder=True)
    w.do("draft")
    assert w.level("draft")["passed"] == "max" and w.offers() == []
    with pytest.raises(EngineError) as e:
        w.api.decide(w.run, "draft", "retry", "Even more.", harder=True)
    assert e.value.code == "decide.harder_not_offered"
    # A plain retry is the step's own level again: the last decision allowed its own tries only.
    w.api.decide(w.run, "draft", "retry", "Once more, as usual.")
    w.do("draft")
    assert w.level("draft") == {"asked": "default", "passed": "medium"}


def test_at_a_round_limit_the_work_rises_and_its_judge_does_not(tmp_path):
    w = Work(tmp_path, slice_recipe(tmp_path / "r", max_iterations=2), {"plan": {"output": {"slices": [{"title": "Login"}]}}})
    w.do("plan")
    (a,) = [i["id"] for i in w.api.status(w.run)["groups"]["slices"]["instances"]]

    w.outputs({f"slices/{a}/i{n}/{s}": {"output": out} for n in range(1, 6) for s, out in (("implement", {}), ("review", HIGH))})

    def fail(n: int) -> None:
        w.do(f"slices/{a}/i{n}/implement")
        w.do(f"slices/{a}/i{n}/review")

    fail(1)
    fail(2)
    assert w.offers() == ["retry", "extend"]
    # Through the request, as the setup page and the Director answer it; the id does not depend on the offer.
    p = w.pending()
    req = w.api.interaction(p["request_id"])
    assert next(c for c in req["choices"] if c["decision"] == "extend")["harder"]["label"] == "Think harder this time"
    with pytest.raises(EngineError) as e:
        w.api.answer(p["request_id"], {"choice": "abandon", "harder": True}, "Stop.")
    assert e.value.code == "answer.invalid"
    w.api.answer(p["request_id"], {"choice": "extend", "values": {"rounds": 2}, "harder": True}, "Two more, thinking harder.")
    dec = f"d{w.last_decision().seq}"
    for n in (3, 4):  # both rounds the decision allows
        fail(n)
        assert (w.level(f"slices/{a}/i{n}/implement")["passed"], w.level(f"slices/{a}/i{n}/implement")["raised_by"]) == ("high", dec)
        assert w.level(f"slices/{a}/i{n}/review") == {"asked": "default", "passed": "medium"}
    w.api.decide(w.run, f"slices/{a}", "retry", "One more.")
    w.do(f"slices/{a}/i5/implement")
    assert w.level(f"slices/{a}/i5/implement") == {"asked": "default", "passed": "medium"}


def test_at_a_correction_limit_the_writer_rises_for_the_returns_allowed(tmp_path):
    import yaml

    recipe = write_recipe(tmp_path / "r", [
        {"id": "write"},
        {"id": "check", "depends_on": ["write"], "output_schema": "baton:findings", "gates": [{"type": "findings", "block_on": ["critical", "high"]}],
         "inputs": [{"name": "draft", "from": "steps.write.output", "required": True}]}])
    doc = yaml.safe_load((recipe / "recipe.yaml").read_text())
    doc["corrections"] = [{"id": "review", "subject": {"step": "write"}, "count": "review_round", "limit": 1, "at_limit": ["stop", {"extend": [1, 2]}],
                           "routes": [{"when": {"step": "check", "gate": 0, "outcome": "blocking"}, "to": [{"step": "write"}]}]}]
    (recipe / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False))
    w = Work(tmp_path, recipe, {"write": {"output": {}}, "check": {"output": HIGH}})

    def round_() -> tuple[str | None, str | None]:
        w.do("write")
        w.do("check")
        return w.level("write")["passed"], w.level("check")["passed"]

    assert round_() == ("medium", "medium") and w.pending()["kind"] == "correction_limit"
    assert w.offers() == ["retry", "extend"]
    w.api.decide(w.run, "check", "extend", "Two more, harder.", rounds=2, harder=True)
    assert round_() == ("high", "medium")
    assert round_() == ("high", "medium")
    w.api.decide(w.run, "check", "retry", "One more.")
    assert round_() == ("medium", "medium")


def test_automatic_retries_and_the_directors_retry_keep_the_level(tmp_path):
    recipe = write_recipe(tmp_path / "r", [{"id": "draft"}], schemas={"obj.json": {"type": "object", "required": ["n"]}})
    w = Work(tmp_path, recipe, {"draft": {"output": {}}})
    assert w.do("draft")["outcome"] == "retry"
    w.outputs({"draft": {"output": {"m": 1}}})
    w.api.retry(w.run, "draft", guidance="Think harder.", wait=True)
    assert w.level("draft") == {"asked": "default", "passed": "medium"}


def test_it_is_not_offered_where_more_thinking_would_not_help(tmp_path):
    recipe = write_recipe(tmp_path / "r", [{"id": "draft", "requires": {"capabilities": ["structured_output"], "reasoning": "max"}}])
    failed = {"draft": {"status": "failed", "output": None, "notes": "no"}}
    top = Work(tmp_path / "top", recipe, failed)
    top.do("draft")
    assert top.offers() == []  # already at the top

    from baton import harder

    ctx = top.api._ctx(top.run)
    entry = {"kind": "escalation", "ref": "draft", "attempt": 1}
    assert harder.targets(ctx, {**entry, "reason": "attempts_exhausted"}) == ["draft"]
    for reason in ("no_eligible_worker", "platform", "configuration", "unknown", "workspace_modified", "wait_expired", "verdict_failed"):
        assert harder.targets(ctx, {**entry, "reason": reason}) == []
    assert harder.targets(ctx, {"kind": "gate", "ref": "draft"}) == []  # a rejection says what to change; nothing failed


def test_the_owners_choice_wins_over_their_profile(tmp_path):
    recipe = write_recipe(tmp_path / "r", [{"id": "draft"}])
    w = Work(tmp_path, recipe, {"draft": {"status": "failed", "output": None, "notes": "no"}}, reasoning="low")
    w.do("draft")
    assert w.level("draft")["passed"] == "low"
    w.api.decide(w.run, "draft", "retry", "Harder.", harder=True)
    w.do("draft")
    assert w.level("draft")["passed"] == "medium"


@pytest.mark.not_slow("no process")
@pytest.mark.parametrize("floor,last,offered,passed", [
    ("medium", "medium", ["low", "medium", "high", "max"], "high"),
    ("medium", "low", ["low", "medium", "high"], "medium"),
    ("high", "medium", ["low", "medium", "high"], "high"),  # another worker's lower level: at least the step's own
    ("medium", "low", ["low", "high"], "high"),             # the next one this model offers
    ("max", "max", ["low", "medium", "high", "max"], "max"),
    ("medium", "high", ["low", "medium", "high"], "high"),  # none above
])
def test_one_level_above_the_last(floor, last, offered, passed):
    assert reasoning._harder(floor, last, offered) == passed
