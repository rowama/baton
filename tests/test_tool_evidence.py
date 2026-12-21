"""Tool evidence read from a harness's event stream (§6.3; 0085)."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from baton.tool_evidence import scan

WEB = ["WebSearch", "WebFetch"]


def lines(*events) -> str:
    return "\n".join(json.dumps(e) for e in events) + "\n"


def use(id_, name):
    return {"type": "assistant", "message": {"content": [{"type": "tool_use", "id": id_, "name": name, "input": {}}]}}


def result(id_, text, error=False):
    return {"type": "user", "message": {"content": [{"type": "tool_result", "tool_use_id": id_, "content": text, "is_error": error}]}}


def test_a_successful_claude_tool_call_is_a_use():
    text = lines({"type": "system", "subtype": "init"}, use("t1", "WebSearch"), result("t1", "results..."), {"type": "result", "is_error": False})
    assert scan(text, WEB) == ("used", "WebSearch call succeeded")


def test_a_denied_claude_tool_call_is_a_denial():
    text = lines(use("t1", "WebFetch"), result("t1", "Claude requested permissions to use WebFetch, but you haven't granted it yet.", error=True))
    assert scan(text, WEB)[0] == "denied"
    text = lines({"type": "result", "permission_denials": [{"tool_name": "WebSearch", "tool_use_id": "x"}]})
    assert scan(text, WEB) == ("denied", "WebSearch was denied or unavailable")


def test_a_tool_error_that_is_not_a_denial_says_nothing():
    text = lines(use("t1", "WebFetch"), result("t1", "HTTP 404 for the page", error=True))
    assert scan(text, WEB) == (None, "")


def test_other_tools_and_noise_say_nothing():
    text = "not json\n" + lines(use("t1", "Bash"), result("t1", "ok")) + "{broken\n"
    assert scan(text, WEB) == (None, "")
    assert scan("", WEB) == (None, "")


def test_codex_web_search_events_are_uses():
    text = lines({"type": "thread.started"}, {"type": "item.completed", "item": {"id": "i1", "type": "web_search", "query": "x"}})
    assert scan(text, ["web_search"]) == ("used", "web_search call succeeded")
    text = lines({"id": "1", "msg": {"type": "web_search_end", "query": "x"}})
    assert scan(text, ["web_search"])[0] == "used"
    text = lines({"type": "item.started", "item": {"id": "i1", "type": "web_search"}})
    assert scan(text, ["web_search"]) == (None, "")  # begun, never completed


# Streams recorded from grok 1.0.116 on 2026-12-21 (stderr first, as in an attempt's log).
STREAMS = Path(__file__).parent / "fixtures" / "harness-streams"
GROK_WEB = ["web_search", "web_fetch", "Fetch"]


@pytest.mark.parametrize("name, verdict", [("grok-web-used", "used"), ("grok-fetch-refused", "denied"), ("grok-write-refused", None), ("grok-no-shell", None)])
def test_grok_streams(name, verdict):
    assert scan((STREAMS / f"{name}.log").read_text(encoding="utf-8"), GROK_WEB)[0] == verdict


def test_a_failed_provider_search_is_not_a_denial():
    blocks = [{"type": "server_tool_use", "id": "w", "name": "web_search", "input": {}},
              {"type": "web_search_tool_result", "tool_use_id": "w", "content": {"type": "web_search_tool_result_error", "error_code": "unavailable"}}]
    assert scan(json.dumps({"type": "assistant", "message": {"content": blocks}}), GROK_WEB) == (None, "")


# Recorded from agy 1.6.1 on 2026-12-21.
@pytest.mark.parametrize("name, names, verdict", [
    ("agy-web-used", ["search_web", "read_url"], "used"), ("agy-read-commands", ["search_web", "read_url"], None),
    # A refused call shows as DONE; only the closing denied_actions tells.
    ("agy-command-refused", ["run_command", "command"], "denied"),
    ("agy-command-denied-by-rule", ["run_command"], "denied"), ("agy-read-commands", ["run_command"], "used"),
])
def test_antigravity_streams(name, names, verdict):
    assert scan((STREAMS / f"{name}.log").read_text(encoding="utf-8"), names)[0] == verdict
