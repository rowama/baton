"""Live test (opt-in, ``BATON_LIVE=1``): one small step at ``low`` and one at ``high`` on each logged-in CLI, and the record
shows the level each was given (Decision 0242; change 2026-12-reasoning-effort, criterion 9). Each case is one small model
call on the owner's plan."""

from __future__ import annotations

import os
import shutil

import pytest
import yaml

from baton.engine import Api
from baton.project import init

from projectkit import git, make_git_project, make_home
from runkit import make_recipe

pytestmark = [pytest.mark.slow, pytest.mark.skipif(os.environ.get("BATON_LIVE") != "1", reason="live harness test: set BATON_LIVE=1")]

CLIS = {  # adapter: (command, creator, model or None for the CLI's own)
    "claude_code": ("claude", "anthropic", None),
    "codex": ("codex", "openai", None),
    "grok_build": ("grok", "xai", None),
    "antigravity_cli": ("agy", "google", "gemini-helium-high"),
}
OUT = {"type": "object", "required": ["answer"], "additionalProperties": False, "properties": {"answer": {"type": "integer"}}}


@pytest.mark.parametrize("level", ["low", "high"])
@pytest.mark.parametrize("adapter", list(CLIS))
def test_a_small_step_runs_at_the_level_asked_for(tmp_path, adapter, level):
    command, creator, model = CLIS[adapter]
    if shutil.which(command) is None:
        pytest.skip(f"{command} is not installed")
    recipe = make_recipe(tmp_path / "toy", [{"id": "sum", "requires": {"capabilities": ["structured_output"], "reasoning": level}, "output_schema": "schemas/out.json"}],
                         schemas={"out.json": OUT})
    (recipe / "prompts" / "sum.md").write_text("Return the sum of 17 and 25 as `answer`. Nothing else is needed.\n", encoding="utf-8")
    root = make_git_project(tmp_path / "proj")
    init(root)
    home = make_home(tmp_path / "home", yaml.safe_dump({"cli": {  # as setup writes one: the CLI is found, nvm's included
        "adapter": adapter, "creator": creator, "capabilities": ["structured_output", "tool_use"], "tier": "strong",
        "auth": {"mode": "cli_login"}, "path": {"search": ["nvm", "~/.local/bin"]}, **({"model": model} if model else {})}}))
    api = Api.open(root, director_id="alice@host1", home=home)
    api.vendor(recipe)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "vendor")
    run = api.start("toy", {"title": "Sum"})["run_id"]
    out = api.dispatch(run, "sum", "cli", wait=True)
    assert out["outcome"] == "passed", out
    (ev,) = [e for e in api._ctx(run).log.events() if e.type == "dispatched"]
    assert ev.data["reasoning"]["asked"] == level and ev.data["reasoning"]["passed"] == level
