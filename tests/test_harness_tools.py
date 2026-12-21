"""Harness tool maps, least privilege and verification by use (§6.3, §8.8; 0085, 0086)."""

from __future__ import annotations

import json
import sys
from pathlib import Path

import pytest

from baton import capability_states as cs
from baton import resources
from baton.engine import Api
from baton.project import init

from harnesskit import calls, fake_exe, harness_profile, install_fake, set_outputs
from projectkit import git, make_git_project, make_home
from runkit import Clock, make_recipe

WEB_CAPS = ["structured_output", "web_access", "tool_use"]
USED = [
    {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": "t1", "name": "WebSearch", "input": {"query": "x"}}]}},
    {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": "t1", "content": "results", "is_error": False}]}},
]
DENIED = [{"type": "result", "subtype": "success", "permission_denials": [{"tool_name": "WebSearch", "tool_use_id": "t1"}]}]


@pytest.fixture
def web(tmp_path):
    """A git project with a one-step recipe needing web_access, and two fake Claude Code profiles."""
    recipe = make_recipe(
        tmp_path / "toy",
        [{"id": "search", "requires": {"capabilities": ["structured_output", "web_access"]}, "output_schema": "schemas/out.json"}],
        schemas={"out.json": {"type": "object"}},
    )
    root = make_git_project(tmp_path / "proj")
    init(root)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "init")
    bins = {n: install_fake(tmp_path / f"bin-{n}", "claude", {"search": {"output": {}}}) for n in ("a", "b")}
    home = make_home(tmp_path / "home", "".join(
        harness_profile(f"claude-{n}", "claude_code", "acme", executable=str(exe), capabilities=WEB_CAPS) for n, exe in bins.items()
    ))
    api = Api.open(root, director_id="alice@host1", home=home, clock=Clock())
    api.vendor(recipe)
    git(root, "add", "-A")
    git(root, "commit", "-qm", "vendor")
    run = api.start("toy", {"title": "Web"})["run_id"]
    return api, home, {n: e.parent for n, e in bins.items()}, run


def observed(api):
    return [e.data for e in api.project.store.project_log().events() if e.type == "capability_observed"]


@pytest.mark.slow
def test_a_web_step_turns_on_web_tools_and_a_used_tool_is_verified(web):
    api, home, bins, run = web
    set_outputs(bins["a"], {"search": {"output": {}, "events": USED}})
    out = api.dispatch(run, "search", "claude-a", wait=True)
    assert out["outcome"] == "passed", out
    (call,) = calls(bins["a"])
    assert call["argv"][call["argv"].index("--allowedTools") + 1] == "WebSearch,WebFetch"
    assert "--disallowedTools" not in call["argv"] and "stream-json" in call["argv"]
    disp = next(e.data for e in api._ctx(run).log.events() if e.type == "dispatched")
    assert disp["tools"] == {"on": ["web_access"], "off": [], "args": ["--allowedTools", "WebSearch,WebFetch"]}
    assert disp["harness_version"] == "9.9.0"
    state = cs.load(home)["claude-a"]["web_access"]
    assert (state.state, state.by, state.harness_version, state.attempt) == ("verified", "observed", "9.9.0", 1)
    (ev,) = observed(api)
    assert ev["state"] == "verified" and ev["run"] == run and ev["step_path"] == "search" and ev["attempt"] == 1


@pytest.mark.slow
def test_a_step_that_passed_without_the_tool_records_nothing(web):
    api, home, bins, run = web
    assert api.dispatch(run, "search", "claude-a", wait=True)["outcome"] == "passed"
    assert cs.load(home) == {} and observed(api) == []


@pytest.mark.slow
def test_a_denied_tool_reroutes_without_spending_an_attempt(web):
    api, home, bins, run = web
    set_outputs(bins["a"], {"search": {"output": {}, "events": DENIED}})
    out = api.dispatch(run, "search", "claude-a", wait=True)
    assert out["outcome"] == "retry", out
    assert cs.load(home)["claude-a"]["web_access"].state == "absent"
    ev = api._ctx(run).log.events()
    cls = [e.data for e in ev if e.type == "failure_classified"][-1]
    assert (cls["class"], cls["code"], cls["capabilities"]) == ("platform", "capability_absent", ["web_access"])
    assert [e.data for e in ev if e.type == "step_ready"][-1]["not_counted"] is True
    assert not [e for e in api.project.store.project_log().events() if e.type == "platform_incident_opened"]
    st = api._ctx(run).log.state().step("search")
    assert st.attempt - st.budget_base == 0  # the denied attempt is not counted
    assert [e["profile"] for e in api.eligible(run, "search")["eligible"]] == ["claude-b"]
    set_outputs(bins["b"], {"search": {"output": {}, "events": USED}})
    assert api.dispatch(run, "search", "claude-b", wait=True)["outcome"] == "passed"


@pytest.mark.slow
def test_absent_on_every_profile_escalates_at_once(web):
    api, home, bins, run = web
    cs.record(home, "claude-b", "web_access", "absent", by="owner", evidence="declared by the owner")
    set_outputs(bins["a"], {"search": {"output": {}, "events": DENIED}})
    out = api.dispatch(run, "search", "claude-a", wait=True)
    assert out["outcome"] == "escalated", out
    esc = [e.data for e in api._ctx(run).log.events() if e.type == "step_escalated"][-1]
    assert esc["reason"] == "no_eligible_worker"


@pytest.mark.slow
def test_a_rejected_flag_opens_an_incident_and_marks_the_tool_absent(web):
    api, home, bins, run = web
    set_outputs(bins["a"], {"reject_flag": "--allowedTools", "search": {"output": {}}})
    out = api.dispatch(run, "search", "claude-a", wait=True)
    assert out["outcome"] == "escalated", out
    cls = [e.data for e in api._ctx(run).log.events() if e.type == "failure_classified"][-1]
    assert (cls["class"], cls["code"]) == ("platform", "harness_flag_rejected")
    (inc,) = [e.data for e in api.project.store.project_log().events() if e.type == "platform_incident_opened"]
    assert inc["code"] == "harness_flag_rejected"
    assert cs.load(home)["claude-a"]["web_access"].state == "absent"


@pytest.mark.slow
def test_a_new_harness_version_returns_observed_states_to_likely(web):
    api, home, bins, run = web
    cs.record(home, "claude-a", "web_access", "absent", by="observed", evidence="denied", harness_version="9.9.0")
    cs.record(home, "claude-b", "web_access", "absent", by="owner", evidence="declared by the owner")
    assert [e["profile"] for e in api.eligible(run, "search")["eligible"]] == []
    (bins["a"] / "version.txt").write_text("9.10.0\n", encoding="utf-8")
    exe = fake_exe(bins["a"], "claude")  # the file the profile runs (claude.cmd on Windows)
    exe.touch()  # an upgrade changes the executable
    import os
    import time

    t = time.time() + 5
    os.utime(exe, (t, t))
    out = api.eligible(run, "search")
    assert [e["profile"] for e in out["eligible"]] == ["claude-a"]
    assert "claude-a" not in cs.load(home)  # forgotten, so likely again
    assert cs.load(home)["claude-b"]["web_access"].state == "absent"  # the owner's declaration stays


@pytest.mark.not_slow("measured under 1 s")
def test_setup_offers_a_tool_only_when_the_cli_shows_its_flag(tmp_path, monkeypatch):
    home = tmp_path / "home"
    home.mkdir()
    bin_dir = tmp_path / "bin"
    install_fake(bin_dir, "claude")
    install_fake(bin_dir, "codex")
    (bin_dir / "help.txt").write_text("  --allowedTools <tools...>\n  --json\n", encoding="utf-8")  # no --search
    monkeypatch.setattr(resources, "DISCOVERY_SEARCH", [str(bin_dir)])
    monkeypatch.setenv("HOME", str(tmp_path))
    out = resources.setup(home)
    det = {d["provider"]: d for d in out["detected"]}
    assert det["claude_code"]["tools"] == {"web_access": True} and det["codex"]["tools"] == {"web_access": False}
    claude = resources.read_generated_dir(home)["claude-code"][1]
    codex = resources.read_generated_dir(home)["codex"][1]
    assert "web_access" in claude["capabilities"] and "web_access" not in codex["capabilities"]


# --- CLIs Baton cannot run yet (change 2026-12-harness-landscape, criterion 6) ---

def _cli(bin_dir, name, body):
    """A CLI of a few lines: ``body`` sees ``args`` and may print and exit."""
    exe = install_fake(bin_dir, name)
    script = bin_dir / f"{name}.fake.py" if sys.platform == "win32" else exe
    first = "" if sys.platform == "win32" else f"#!{sys.executable}\n"
    script.write_text(f"{first}import os, sys\nargs = sys.argv[1:]\n{body}\n", encoding="utf-8")
    return exe


GROK = """if args == ["version"]: print("grok 1.0.116 (abc) [stable]")
elif args == ["models"]: print(%r + (" KEY" if "XAI_API_KEY" in os.environ else ""))
else: sys.exit(9)"""
AGY = """if args == ["--version"]: print("1.6.1")
elif args == ["login", "--status"]: print("Signed in as someone@example.com"); sys.exit(%d)
else: sys.exit(9)"""


@pytest.fixture
def future(tmp_path, monkeypatch):
    home, bins = tmp_path / "home", tmp_path / "bin"
    home.mkdir()
    bins.mkdir()
    monkeypatch.setattr(resources, "DISCOVERY_SEARCH", [str(bins)])
    monkeypatch.setenv("HOME", str(tmp_path))
    # Only the CLIs this test installs: a real one on the base PATH must not be found.
    monkeypatch.setattr("baton.profiles.system_path", lambda environ: [])
    return home, bins


@pytest.mark.not_slow("tiny fake CLIs")
def test_a_cli_without_an_adapter_is_found_and_never_becomes_a_worker(future):
    home, bins = future
    _cli(bins, "kimi", 'print("0.9.2")')
    _cli(bins, "gemini", 'print("0.40.0")')
    out = resources.setup(home)
    rows = {d["provider"]: d for d in out["found_not_runnable"]}
    assert {p: (d["version"], d["login"]) for p, d in rows.items()} == {"kimi_code": ("0.9.2", "login not checked"), "gemini_cli": ("0.40.0", "login not checked")}
    assert rows["gemini_cli"]["name"] == "Gemini CLI" and rows["gemini_cli"]["executable"]
    assert not {d["provider"] for d in out["detected"]} & set(rows)
    assert out["written"] == [] and resources.read_generated_dir(home) == {}
    assert resources.status(home)["found_not_runnable"] == out["found_not_runnable"]


@pytest.mark.not_slow("tiny fake CLIs")
@pytest.mark.parametrize("name, provider, body, login", [
    ("grok", "grok_build", GROK % "You are logged in with grok.com.", "logged in"),
    ("grok", "grok_build", GROK % "You are not authenticated.", "not logged in"),   # it exits 0 all the same
    ("grok", "grok_build", GROK % "You are using XAI_API_KEY.", "using an API key"),
    ("grok", "grok_build", GROK % "Something new.", "login unknown"),
    ("agy", "antigravity_cli", AGY % 0, "logged in"),
    ("agy", "antigravity_cli", AGY % 1, "not logged in"),
])
def test_the_login_shown_is_what_the_cli_says(future, monkeypatch, name, provider, body, login):
    home, bins = future
    monkeypatch.setenv("XAI_API_KEY", "x")  # env_deny keeps it from the check, so what shows is the subscription's login
    _cli(bins, name, body)
    det = resources._discover_not_runnable(home, provider, resources._inputs(home)[0].providers[provider])
    (row,) = resources.not_runnable({provider: det})
    assert row["login"] == login and "KEY" not in str(det.models)
    assert "someone@example.com" not in json.dumps(row)


@pytest.mark.not_slow("nothing is started")
def test_a_missing_cli_baton_cannot_run_is_not_mentioned(future):
    st = resources.status(future[0])
    assert st["found_not_runnable"] == [] and {d["provider"] for d in st["detected"]} >= {"claude_code", "codex", "grok_build", "antigravity_cli"}


# --- Grok Build (criteria 7 to 11) ---

LISTED = """You are logged in with grok.com.

Available models:
  * grok-4.7 (default)
  - grok-4.6"""


def _grok(bins, listing):
    _cli(bins, "grok", f"""if args == ["version"]: print("grok 1.0.116 (abc) [stable]")
elif args == ["models"]: print({listing!r})
elif args == ["--help"]: print("  --allow <RULE>")""")


@pytest.mark.not_slow("tiny fake CLIs")
def test_a_logged_in_grok_becomes_workers_for_the_models_the_account_lists(future):
    home, bins = future
    _grok(bins, LISTED)
    out = resources.setup(home)
    assert set(out["written"]) == {"grok-build", "grok-build-grok-4-7-20260916"}
    body = resources.read_generated_dir(home)["grok-build-grok-4-7-20260916"][1]
    assert body["creator"] == "x-ai" and body["model"] == "grok-4.7" and body["auth"] == {"mode": "cli_login"}
    assert {"XAI_API_KEY", "GROK_CODE_XAI_API_KEY"} <= set(body["env_deny"]) and "web_access" in body["capabilities"]


@pytest.mark.not_slow("tiny fake CLIs")
def test_a_logged_in_agy_becomes_workers_for_the_models_the_account_lists(future):
    home, bins = future
    _cli(bins, "agy", """if args == ["--version"]: print("1.6.1")
elif args == ["login", "--status"]: print("Signed in as someone@example.com")
elif args == ["models"]: print("gemini-helium-high\\tGemini Helium (High)\\ngemini-4-hydrogen-high\\tGemini Hydrogen (High)")
elif args == ["--help"]: print("  --settings  Settings")""")
    out = resources.setup(home)
    assert set(out["written"]) == {"antigravity-cli-gemini-helium", "antigravity-cli-gemini-4-hydrogen-20261112"}
    body = resources.read_generated_dir(home)["antigravity-cli-gemini-4-hydrogen-20261112"][1]
    assert body["creator"] == "google" and body["model"] == "gemini-4-hydrogen-high" and "AGY_ADC_AUTH" in body["env_deny"]
    assert not any("someone@example.com" in f.read_text(encoding="utf-8", errors="replace") for f in home.rglob("*.yaml"))


@pytest.mark.not_slow("tiny fake CLIs")
def test_a_model_the_account_does_not_list_is_left_out(future):
    home, bins = future
    _grok(bins, LISTED.replace("grok-4.7", "grok-4.5"))
    out = resources.setup(home)
    assert out["written"] == ["grok-build"]  # its default model stays
    assert "your account's model list does not have it" in {s["reason"] for s in out["skipped"]}


@pytest.mark.not_slow("tiny fake CLIs")
def test_a_grok_using_an_api_key_never_becomes_a_subscription_worker(future):
    home, bins = future
    _grok(bins, LISTED.replace("logged in with grok.com", "using XAI_API_KEY"))
    resources.setup(home)
    assert all(b["auth"]["mode"] != "cli_login" for _p, b in resources.read_generated_dir(home).values())
