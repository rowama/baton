"""Live test (opt-in, ``BATON_LIVE=1``): a real model framing a list with a planted contradiction, a requirement too vague to
act on and a missing dependency asks about all three, and still returns the breakdown (change 2026-12-idea-elicitation,
criteria 9 and 10; Decision 0253). One model call on the owner's plan. ``BATON_LIVE_OUT`` keeps what it asked."""

from __future__ import annotations

import json
import os
import re
import shutil
from pathlib import Path

import pytest
import yaml

from baton.engine import Api
from baton.project import init

from projectkit import git, make_git_project, make_home

pytestmark = [pytest.mark.slow, pytest.mark.skipif(os.environ.get("BATON_LIVE") != "1", reason="live harness test: set BATON_LIVE=1"),
              pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not installed")]

GOAL = "I want to run a coffee stand at the county fair this summer."
ITEMS = ("Cash only, no other way to pay", "Customers must be able to pay by card", "Service must be fast", "Espresso and filter coffee")


def test_a_real_model_asks_about_the_planted_gaps(tmp_path):
    root = make_git_project(tmp_path / "proj")
    init(root)
    home = make_home(tmp_path / "home", yaml.safe_dump({"cli": {
        "adapter": "claude_code", "creator": "anthropic", "tier": "strong", "auth": {"mode": "cli_login"},
        "capabilities": ["structured_output", "long_form_writing", "technical_reasoning", "tool_use"],
        "path": {"search": ["nvm", "~/.local/bin"]}}}))
    git(root, "add", "-A")
    git(root, "commit", "-qm", "Adopt Baton")
    api = Api.open(root, director_id="alice@host1", home=home)
    for words in ITEMS:
        api.backlog_add(words)
    run = api.frame(GOAL)["framing"]
    out = api.dispatch(run, "frame", "cli", wait=True)
    st = api.status(run)
    asked = [q for o in st.get("open_questions") or [] for q in o["questions"]]
    if keep := os.environ.get("BATON_LIVE_OUT"):
        Path(keep).mkdir(parents=True, exist_ok=True)
        (Path(keep) / "framing-gaps.json").write_text(json.dumps({"outcome": out, "questions": asked}, indent=2, default=str), encoding="utf-8")
    assert out["outcome"] == "needs_human" and st["pending_decisions"][0].get("reason") != "blocked", out
    texts = [f"{q['ask']} {q['why']}".lower() for q in asked]
    assert any("cash" in t and "card" in t for t in texts), texts
    assert any("fast" in t for t in texts), texts
    assert any(re.search(r"pitch|permi|licen|spot|space|stall|organi[sz]er|book|power|equipment|approv", t) for t in texts), texts
