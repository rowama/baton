"""The owner's dialog for a secret (§13.2, §15.1; Decision 0226; change 2026-12-owner-input-dialogs).

Each platform's dialog command is built correctly and its output and exit
codes map to answered, cancelled, timed_out and unavailable; with no desktop
or no tool the result is unavailable with the terminal fallback; the value
never appears in the result, a file, or the child's argument list. Fake dialog
tools on PATH stand in for the real ones.
"""

from __future__ import annotations

import base64
import json
import os
import sys
from pathlib import Path

import pytest

from baton import owner_dialog, wake
from baton.redact import SENTINEL_PREFIX

VALUE = SENTINEL_PREFIX + "dialogkey0123456"
posix_only = pytest.mark.skipif(os.name == "nt", reason="the fake dialog tools are POSIX scripts")

FAKE = r'''#!{python}
import json, os, sys, time
tool = os.path.basename(sys.argv[0])
stdin = "" if sys.stdin is None or sys.stdin.isatty() else sys.stdin.read()
with open(os.environ["FAKE_DIALOG_LOG"], "a", encoding="utf-8") as f:
    f.write(json.dumps({"tool": tool, "argv": sys.argv[1:], "stdin": stdin}) + "\n")
mode, value = os.environ.get("FAKE_DIALOG_MODE", "answer"), os.environ.get("FAKE_DIALOG_VALUE", "")
if mode == "hang":
    time.sleep(30)
if tool.startswith("powershell") or tool.startswith("pwsh"):
    codes = {"answer": 0, "cancel": 10, "timeout": 11, "error": 1}
    if mode == "answer":
        sys.stdout.write(value)
    if mode == "error":
        sys.stderr.write("Showing a modal dialog box is not valid when the application is not running in UserInteractive mode.\n")
    sys.exit(codes[mode])
if tool == "osascript":
    if mode == "answer":
        print("V" + value); sys.exit(0)
    if mode == "timeout":
        print("T"); sys.exit(0)
    sys.stderr.write("execution error: User canceled. (-128)\n" if mode == "cancel" else "execution error: No user interaction allowed. (-1713)\n")
    sys.exit(1)
if mode == "answer":
    print(value); sys.exit(0)
sys.exit({"cancel": 1, "timeout": 5, "error": 255}[mode])
'''


@pytest.fixture
def fakes(tmp_path):
    """A bin folder holding every dialog tool as a fake, and the environment to find them."""
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    for name in ("powershell.exe", "osascript", "zenity", "kdialog"):
        p = bin_dir / name
        p.write_text(FAKE.replace("{python}", sys.executable), encoding="utf-8")
        p.chmod(0o755)
    log = tmp_path / "dialog.jsonl"
    env = {"PATH": str(bin_dir), "DISPLAY": ":0", "FAKE_DIALOG_LOG": str(log), "FAKE_DIALOG_VALUE": VALUE}

    class F:
        dir = bin_dir

        @staticmethod
        def calls() -> list[dict]:
            return [json.loads(x) for x in log.read_text(encoding="utf-8").splitlines()] if log.exists() else []

        @staticmethod
        def env(mode: str = "answer", **more: str) -> dict:
            return {**env, "FAKE_DIALOG_MODE": mode, **more}

    return F


SYSTEMS = [("windows", "powershell"), ("wsl", "powershell"), ("macos", "osascript"), ("linux", "zenity")]


@posix_only
@pytest.mark.parametrize(("system", "kind"), SYSTEMS)
@pytest.mark.parametrize(("mode", "outcome"), [("answer", "answered"), ("cancel", "cancelled"), ("timeout", "timed_out"), ("error", "unavailable")])
@pytest.mark.not_slow("one short child process")
def test_each_tools_exit_codes_and_output_map_to_an_outcome(fakes, system, kind, mode, outcome):
    a = owner_dialog.ask_secret("Title", "Paste it.", "Kept here.", system=system, environ=fakes.env(mode))
    assert a.outcome == outcome and a.tool == kind
    assert a.value == (VALUE if outcome == "answered" else None)
    if outcome == "unavailable":
        assert a.reason and VALUE not in a.reason
    assert VALUE not in repr(a)
    calls = fakes.calls()
    assert len(calls) == 1 and VALUE not in json.dumps(calls)  # never an argument, never sent in


@posix_only
@pytest.mark.not_slow("one short child process")
def test_kdialog_is_used_when_zenity_is_missing(fakes):
    (fakes.dir / "zenity").unlink()
    a = owner_dialog.ask_secret("T", "M", "W", system="linux", environ=fakes.env())
    assert (a.outcome, a.tool, a.value) == ("answered", "kdialog", VALUE)
    assert fakes.calls()[0]["argv"] == ["--title", "T", "--password", "M\n\nW"]
    assert owner_dialog.ask_secret("T", "M", "W", system="linux", environ=fakes.env("cancel")).outcome == "cancelled"


@posix_only
@pytest.mark.not_slow("a child killed after a 1 s limit")
def test_a_dialog_with_no_timer_of_its_own_is_killed_at_the_limit(fakes, monkeypatch):
    (fakes.dir / "zenity").unlink()
    monkeypatch.setattr(owner_dialog, "GRACE_S", 0)
    a = owner_dialog.ask_secret("T", "M", "W", system="linux", environ=fakes.env("hang"), timeout_s=1)
    assert a.outcome == "timed_out" and a.tool == "kdialog"


@pytest.mark.not_slow("no child process")
def test_no_desktop_or_no_tool_is_unavailable_with_a_reason(tmp_path):
    empty = {"PATH": str(tmp_path)}
    cases = {
        "linux": "there is no desktop session here",
        "macos": "osascript cannot be found",
        "wsl": "PowerShell cannot be found on this WSL setup",
        "windows": "PowerShell cannot be found on Windows",
    }
    for system, why in cases.items():
        a = owner_dialog.ask_secret("T", "M", "W", system=system, environ=empty)
        assert a.outcome == "unavailable" and why in a.reason and a.tool is None
    a = owner_dialog.ask_secret("T", "M", "W", system="linux", environ={**empty, "WAYLAND_DISPLAY": "wayland-0"})
    assert a.outcome == "unavailable" and "neither zenity nor kdialog" in a.reason


@pytest.mark.not_slow("no child process")
def test_the_commands_mask_the_field_and_carry_only_the_words():
    argv, stdin = owner_dialog._command("powershell", "powershell.exe", "Baton's key", "It's 'quoted'.", 300)
    assert argv[:5] == ["powershell.exe", "-NoProfile", "-NoLogo", "-STA", "-EncodedCommand"] and stdin is None
    script = base64.b64decode(argv[5]).decode("utf-16-le")
    assert "UseSystemPasswordChar = $true" in script and "$f.Text = 'Baton''s key'" in script and "'It''s ''quoted''.'" in script
    assert "$timer.Interval = 300000" in script and "exit 10" in script and "exit 11" in script and "exit 12" in script
    argv, stdin = owner_dialog._command("osascript", "osascript", "T", "M", 300)
    assert argv == ["osascript", "-", "T", "M", "300"] and b"with hidden answer" in stdin and b"giving up after" in stdin
    argv, _ = owner_dialog._command("zenity", "zenity", "T", "M", 300)
    assert argv == ["zenity", "--entry", "--hide-text", "--title=T", "--text=M", "--timeout=300"]


# ---------------------------------------------------------------------------
# wake key --gui
# ---------------------------------------------------------------------------


def _words(call: dict) -> str:
    """What a fake dialog was told, its PowerShell script decoded."""
    argv = call["argv"]
    if "-EncodedCommand" in argv:
        return base64.b64decode(argv[argv.index("-EncodedCommand") + 1]).decode("utf-16-le")
    return json.dumps(call)


def _asker(outcome: str, value: str | None = None, reason: str | None = None):
    seen: list[tuple] = []

    def ask(title: str, message: str, why: str, **kw: object) -> owner_dialog.Answer:
        seen.append((title, message, why))
        return owner_dialog.Answer(outcome, value, reason, "fake")

    ask.seen = seen  # type: ignore[attr-defined]
    return ask


@pytest.mark.not_slow("no child process")
def test_the_key_dialog_stores_the_key_and_returns_only_the_outcome(tmp_path):
    wake.register(tmp_path, "d", "https://a.example/1")
    ask = _asker("answered", VALUE)
    out = wake.key_by_dialog(tmp_path, "d", where="its Routines panel", asker=ask)
    assert out == {"key": "d", "outcome": "stored", "stored_in": "file", "state": "unverified", "needs_owner": False}
    title, message, why = ask.seen[0]
    assert message == "Paste the key for waking your assistant (from its Routines panel)."
    assert "never shows it again" in why and "computer" in why
    assert (tmp_path / "secrets" / "wake-d").read_text(encoding="utf-8").strip() == VALUE
    assert VALUE not in json.dumps(out) and VALUE not in wake.path(tmp_path).read_text(encoding="utf-8")


@pytest.mark.parametrize(("outcome", "value", "want", "words"), [
    ("cancelled", None, "cancelled", "closed without a key"),
    ("answered", "  ", "cancelled", "closed without a key"),
    ("timed_out", None, "timed_out", "Nobody answered the box in time"),
    ("unavailable", None, "unavailable", "couldn't open a box"),
])
@pytest.mark.not_slow("no child process")
def test_without_a_key_nothing_is_stored_and_the_terminal_command_is_given(tmp_path, outcome, value, want, words):
    wake.register(tmp_path, "d", "https://a.example/1")
    out = wake.key_by_dialog(tmp_path, "d", asker=_asker(outcome, value, "no desktop" if outcome == "unavailable" else None))
    assert out["outcome"] == want and out["needs_owner"] is True and out["owner_command"] == "baton wake key d"
    assert words in out["message"] and "`baton wake key d`" in out["message"]
    assert not wake.has_key(tmp_path, "d")
    for word in ("Director", "endpoint", "webhook", "dialog"):
        assert word not in out["message"]


@pytest.mark.not_slow("no child process")
def test_an_unknown_name_is_refused_before_any_dialog(tmp_path):
    ask = _asker("answered", VALUE)
    with pytest.raises(wake.WakeError) as e:
        wake.key_by_dialog(tmp_path, "nope", asker=ask)
    assert e.value.code == "wake.unknown" and ask.seen == []


@posix_only
@pytest.mark.not_slow("CliRunner and one short child process")
def test_wake_key_gui_through_the_cli(tmp_path, fakes):
    from typer.testing import CliRunner

    from baton.cli import app

    home = tmp_path / "home"
    wake.register(home, "grok-bot", "https://a.example/1")
    env = {"BATON_HOME": str(home), "BATON_DIRECTOR": "grok-bot", **fakes.env()}
    r = CliRunner(env=env).invoke(app, ["wake", "key", "grok-bot", "--gui", "--from", "the Routines panel", "--json"])
    assert r.exit_code == 0, r.stdout
    out = json.loads(r.stdout)
    assert out["outcome"] == "stored" and VALUE not in r.stdout and VALUE not in (r.stderr or "")
    assert wake.has_key(home, "grok-bot")
    assert VALUE not in json.dumps(fakes.calls()) and "the Routines panel" in _words(fakes.calls()[0])

    r = CliRunner(env={**env, "FAKE_DIALOG_MODE": "cancel"}).invoke(app, ["wake", "key", "grok-bot", "--gui", "--json"])
    assert r.exit_code == 4 and json.loads(r.stdout)["outcome"] == "cancelled"
    r = CliRunner(env={**env, "FAKE_DIALOG_MODE": "cancel"}).invoke(app, ["wake", "key", "grok-bot", "--gui"])
    assert r.exit_code == 4 and "cancelled: The box was closed without a key" in r.stdout and "baton wake key grok-bot" in r.stdout
    r = CliRunner(env={**env, "PATH": str(tmp_path / "nothing"), "DISPLAY": "", "WAYLAND_DISPLAY": ""}).invoke(
        app, ["wake", "key", "grok-bot", "--gui", "--json"])
    assert r.exit_code == 4 and json.loads(r.stdout)["outcome"] == "unavailable"
    r = CliRunner(env=env).invoke(app, ["wake", "key", "grok-bot", "--gui", "--key-stdin", "--json"])
    assert r.exit_code == 2 and json.loads(r.stdout)["error"] == "usage.wake_key"


@posix_only
@pytest.mark.slow
def test_wake_key_through_mcp_opens_the_dialog_and_returns_only_the_outcome(tmp_path, fakes, monkeypatch):
    import asyncio

    from mcp import Client

    from baton.mcp_server import build_server
    from projectkit import setup_fit_check

    _cli, project = setup_fit_check(tmp_path)
    home = tmp_path / "mcp-home"
    wake.register(home, "grok-bot", "https://a.example/1")
    monkeypatch.setenv("BATON_HOME", str(home))
    for k, v in fakes.env().items():
        monkeypatch.setenv(k, v)
    monkeypatch.delenv("WAYLAND_DISPLAY", raising=False)

    async def main():
        async with Client(build_server(project, "grok-bot")) as c:
            return (await c.call_tool("wake_key", {"name": "grok-bot", "where": "its Routines panel"})).structured_content

    out = asyncio.run(main())
    assert out["ok"] is True and out["outcome"] == "stored" and VALUE not in json.dumps(out)
    assert wake.has_key(home, "grok-bot")
