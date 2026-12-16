"""Wake endpoints (§8.7; Decision 0225; change 2026-12-webhook-wake).

A Director registers its endpoint; the owner gives its key once; Baton POSTs
a ``baton-wake/1`` body, with Bearer or Standard Webhooks auth, to the
verified endpoint of the Director holding the run, retrying a failed
delivery, and records it without the URL or key.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

import pytest
import yaml

from baton import wake
from baton.redact import SENTINEL_PREFIX

KEY = SENTINEL_PREFIX + "wakekey0123456789"
URL_SECRET = SENTINEL_PREFIX + "routine0123456"


class Receiver:
    """A local endpoint: records each POST, answers from ``statuses`` (then 200)."""

    def __init__(self, statuses: list[int] | None = None):
        self.got: list[dict] = []
        self.statuses = list(statuses or [])
        outer = self

        class H(BaseHTTPRequestHandler):
            def do_POST(self) -> None:  # noqa: N802 - http.server's name
                body = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                outer.got.append({"path": self.path, "headers": {k.lower(): v for k, v in self.headers.items()}, "body": body})
                code = outer.statuses.pop(0) if outer.statuses else 200
                self.send_response(code)
                self.end_headers()
                self.wfile.write(b"{}")

            def log_message(self, *a: object) -> None:
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), H)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    @property
    def url(self) -> str:
        return f"http://127.0.0.1:{self.server.server_address[1]}/hook/{URL_SECRET}"

    def close(self) -> None:
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def receiver():
    r = Receiver()
    yield r
    r.close()


def _verified(home: Path, name: str) -> None:
    """What `wake test` and `wake confirm` leave (Slice 2 proves them), written directly."""
    data = yaml.safe_load(wake.path(home).read_text(encoding="utf-8"))
    data["endpoints"][name]["verified"] = "2026-12-15T00:00:00Z"
    wake.path(home).write_text(yaml.safe_dump(data), encoding="utf-8")


INFO = {"run_id": "r1", "step_path": "describe", "outcome": "needs_human", "classification": None, "step_state": "awaiting_human",
        "dispatch_id": "d_1", "needs_owner": True, "record": "/somewhere/describe.md"}


# ---------------------------------------------------------------------------
# Registering and the key
# ---------------------------------------------------------------------------


@pytest.mark.not_slow("in-process, no network")
def test_register_records_the_endpoint_without_a_key_and_needs_the_owner(tmp_path):
    out = wake.register(tmp_path, "grok-bot", "https://api.example.com/hook/abc", harness="cursor")
    assert out["registered"] == "grok-bot" and out["state"] == "needs_key" and out["needs_owner"] is True
    assert out["owner_command"] == "baton wake key grok-bot" and "baton wake key grok-bot" in out["message"]
    assert out["host"] == "api.example.com" and "abc" not in json.dumps(out)
    for word in ("webhook", "endpoint", "Director", "hook"):
        assert word not in out["message"]
    entry = yaml.safe_load(wake.path(tmp_path).read_text(encoding="utf-8"))["endpoints"]["grok-bot"]
    assert entry["url"] == "https://api.example.com/hook/abc" and entry["director"] == "grok-bot" and entry["harness"] == "cursor"
    assert "key" not in entry and not (tmp_path / "secrets").exists()


@pytest.mark.parametrize("url", ["http://example.com/x", "ftp://example.com/x", "not a url", "https:///nohost", "http://10.0.0.1/x"])
@pytest.mark.not_slow("in-process, no network")
def test_only_https_or_loopback_http_is_accepted(tmp_path, url):
    with pytest.raises(wake.WakeError) as e:
        wake.register(tmp_path, "d", url)
    assert e.value.code == "wake.bad_url"
    assert not wake.path(tmp_path).exists()


@pytest.mark.not_slow("in-process, no network")
def test_loopback_http_is_accepted(tmp_path):
    for url in ("http://127.0.0.1:8080/x", "http://localhost/x", "http://[::1]/x"):
        assert wake.register(tmp_path, "d", url)["registered"] == "d"


@pytest.mark.not_slow("in-process, no network")
def test_the_same_url_again_updates_and_asks_nothing_more(tmp_path):
    wake.register(tmp_path, "d", "https://a.example/1")
    wake.store_key(tmp_path, "d", KEY)
    _verified(tmp_path, "d")
    again = wake.register(tmp_path, "d", "https://a.example/1", auth="standard-webhooks")
    assert again["updated"] is True and again["needs_owner"] is False and again["state"] == "verified" and again["auth"] == "standard-webhooks"
    moved = wake.register(tmp_path, "d", "https://a.example/2")  # a new endpoint: a new key, proved again
    assert moved["updated"] is False and moved["state"] == "needs_key" and moved["needs_owner"] is True
    assert not wake.has_key(tmp_path, "d")


@pytest.mark.not_slow("in-process, no network")
def test_one_endpoint_per_director(tmp_path):
    wake.register(tmp_path, "d", "https://a.example/1", name="first")
    wake.store_key(tmp_path, "first", KEY)
    out = wake.register(tmp_path, "d", "https://b.example/2", name="second")
    assert out["replaced"] == ["first"] and not wake.has_key(tmp_path, "first")
    assert list(wake.load(tmp_path)) == ["second"]
    with pytest.raises(wake.WakeError) as e:
        wake.register(tmp_path, "someone-else", "https://c.example/3", name="second")
    assert e.value.code == "wake.name_taken"


@pytest.mark.not_slow("in-process, no network")
def test_the_key_goes_to_the_secret_store_and_nowhere_else(tmp_path):
    wake.register(tmp_path, "d", "https://a.example/1")
    with pytest.raises(wake.WakeError) as e:
        wake.store_key(tmp_path, "nope", KEY)
    assert e.value.code == "wake.unknown"
    out = wake.store_key(tmp_path, "d", KEY + "\n")
    assert out == {"stored": "d", "stored_in": "file", "state": "unverified"}
    assert (tmp_path / "secrets" / "wake-d").read_text(encoding="utf-8").strip() == KEY
    assert KEY not in wake.path(tmp_path).read_text(encoding="utf-8")


@pytest.mark.not_slow("CliRunner, no network")
def test_the_cli_registers_and_reads_the_key_hidden(tmp_path):
    from typer.testing import CliRunner

    from baton.cli import app

    env = {"BATON_HOME": str(tmp_path), "BATON_DIRECTOR": "grok-bot", "BATON_HARNESS": "cursor"}
    r = CliRunner(env=env).invoke(app, ["wake", "register", "--url", "https://api.example.com/hook/abc", "--json"])
    assert r.exit_code == 4, r.stdout  # the owner is needed
    out = json.loads(r.stdout)
    assert out["needs_owner"] is True and out["harness"] == "cursor"
    r = CliRunner(env=env).invoke(app, ["wake", "key", "grok-bot"], input=KEY + "\n")
    assert r.exit_code == 0, r.stdout
    assert KEY not in r.stdout and "Kept the key for grok-bot" in r.stdout
    assert wake.has_key(tmp_path, "grok-bot")
    r = CliRunner(env=env).invoke(app, ["wake", "key", "nope", "--json"], input=KEY + "\n")
    assert r.exit_code == 1 and json.loads(r.stdout)["error"] == "wake.unknown"
    r = CliRunner(env=env).invoke(app, ["wake", "register", "--url", "http://example.com/x", "--json"])
    assert r.exit_code == 1 and json.loads(r.stdout)["error"] == "wake.bad_url"


# ---------------------------------------------------------------------------
# Delivery
# ---------------------------------------------------------------------------


@pytest.mark.not_slow("a loopback receiver, under 1 s")
def test_bearer_delivery_carries_the_wake_body_and_nothing_else(tmp_path, receiver):
    wake.register(tmp_path, "d", receiver.url)
    wake.store_key(tmp_path, "d", KEY)
    assert wake.deliver(tmp_path, INFO, "d", "proj") == []  # not verified yet: not a wake path, never called
    _verified(tmp_path, "d")
    fired = wake.deliver(tmp_path, INFO, "d", "proj")
    assert len(receiver.got) == 1
    got = receiver.got[0]
    assert got["headers"]["authorization"] == f"Bearer {KEY}" and got["headers"]["content-type"] == "application/json"
    body = json.loads(got["body"])
    assert set(body) == {"format", "run", "step", "outcome", "classification", "step_state", "dispatch_id", "director", "project", "sent"}
    assert body["format"] == "baton-wake/1" and body["run"] == "r1" and body["step"] == "describe" and body["outcome"] == "needs_human"
    assert body["director"] == "d" and body["project"] == "proj" and body["dispatch_id"] == "d_1"
    assert "/somewhere" not in got["body"].decode()  # never a path
    assert fired == [{"hook": "webhook", "source": "webhook:d", "outcome": "needs_human", "dispatch_id": "d_1", "ok": True, "tries": 1,
                      "duration_s": fired[0]["duration_s"], "status": 200}]
    assert URL_SECRET not in json.dumps(fired) and KEY not in json.dumps(fired)


@pytest.mark.not_slow("a loopback receiver, under 1 s")
def test_standard_webhooks_signature_verifies(tmp_path, receiver):
    raw = b"0123456789abcdef0123456789abcdef"
    secret = "whsec_" + base64.b64encode(raw).decode()
    wake.register(tmp_path, "d", receiver.url, auth="standard-webhooks")
    wake.store_key(tmp_path, "d", secret)
    _verified(tmp_path, "d")
    assert wake.deliver(tmp_path, INFO, "d", "proj")[0]["ok"] is True
    h, body = receiver.got[0]["headers"], receiver.got[0]["body"]
    assert "authorization" not in h
    msg_id, ts = h["webhook-id"], h["webhook-timestamp"]
    assert msg_id.startswith("msg_") and "." not in msg_id and ts.isdigit()
    want = base64.b64encode(hmac.new(raw, f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()).decode()
    assert h["webhook-signature"] == f"v1,{want}"


@pytest.mark.not_slow("a loopback receiver with no pauses, under 1 s")
def test_failed_deliveries_are_retried_three_times_with_backoff(tmp_path):
    r = Receiver([500, 502, 503])
    pauses: list[float] = []
    try:
        wake.register(tmp_path, "d", r.url, auth="standard-webhooks")
        wake.store_key(tmp_path, "d", KEY)
        _verified(tmp_path, "d")
        ok = wake.deliver(tmp_path, INFO, "d", "proj", sleep=pauses.append)[0]
        assert ok["ok"] is True and ok["tries"] == 4 and len(r.got) == 4
        assert len({g["headers"]["webhook-id"] for g in r.got}) == 1  # one message, retried
        assert pauses == [2.0, 4.0, 8.0]
        r.statuses = [500] * 4
        bad = wake.deliver(tmp_path, INFO, "d", "proj", sleep=pauses.append)[0]
        assert bad["ok"] is False and bad["tries"] == 4 and bad["status"] == 500 and bad["message"] == "HTTP 500"
        assert wake.load(tmp_path)["d"]["failed_outcomes"] == 1
    finally:
        r.close()


@pytest.mark.not_slow("no network: the connection is refused at once")
def test_a_network_error_is_a_failed_delivery_without_the_url(tmp_path):
    wake.register(tmp_path, "d", f"http://127.0.0.1:9/{URL_SECRET}")
    wake.store_key(tmp_path, "d", KEY)
    _verified(tmp_path, "d")
    data = wake.deliver(tmp_path, INFO, "d", "proj", sleep=lambda s: None)[0]
    assert data["ok"] is False and data["tries"] == 4 and data["message"]
    assert URL_SECRET not in json.dumps(data)


@pytest.mark.not_slow("a loopback receiver, under 1 s")
def test_only_the_endpoint_of_the_director_holding_the_run_fires(tmp_path, receiver):
    wake.register(tmp_path, "alice", receiver.url, name="a")
    wake.store_key(tmp_path, "a", KEY)
    _verified(tmp_path, "a")
    assert wake.deliver(tmp_path, INFO, "bob", "proj") == []
    assert wake.deliver(tmp_path, INFO, None, "proj") == []
    assert receiver.got == []
    assert wake.deliver(tmp_path, INFO, "alice", "proj")[0]["source"] == "webhook:a"


@pytest.mark.slow
def test_the_supervisor_wakes_the_director_holding_the_run(tmp_path, receiver):
    from test_async import Setup

    s = Setup(tmp_path)
    wake.register(s.home, s.cli.director, receiver.url, name="mine")
    wake.store_key(s.home, "mine", KEY)
    _verified(s.home, "mine")
    wake.register(s.home, "someone-else", "https://other.example/x", name="theirs")
    s.cli.run("dispatch", s.run, "describe", "--worker", "bot", "--wait")
    assert len(receiver.got) == 1
    body = json.loads(receiver.got[0]["body"])
    assert body["run"] == s.run and body["step"] == "describe" and body["outcome"] == "passed" and body["director"] == s.cli.director
    assert body["project"] == s.project.name and body["dispatch_id"].startswith("d_")
    fired = [e for e in s.events() if e["type"] == "completion_hook_fired"]
    assert [e["data"]["source"] for e in fired] == ["webhook:mine"]
    log = json.dumps(s.events())
    assert URL_SECRET not in log and KEY not in log and "127.0.0.1" not in log


# ---------------------------------------------------------------------------
# Proved, counted and falling back
# ---------------------------------------------------------------------------


def _fake_project(home: Path, hooks: dict | None = None):
    from types import SimpleNamespace

    from baton.models import HooksConfig

    return SimpleNamespace(home=home, config=SimpleNamespace(hooks=HooksConfig.model_validate(hooks or {}), project={}), root=home,
                           store=SimpleNamespace(run_ids=lambda: []))


def _proved(home: Path, r: Receiver, director: str = "d", name: str = "d") -> None:
    wake.register(home, director, r.url, name=name)
    wake.store_key(home, name, KEY)
    wake.test(home, name, sleep=lambda s: None)
    code = json.loads(r.got[-1]["body"])["code"]
    assert wake.confirm(home, name, code) == {"confirmed": name, "state": "verified"}


@pytest.mark.not_slow("a loopback receiver, under 1 s")
def test_test_and_confirm_with_the_right_code_verify_the_endpoint(tmp_path, receiver):
    wake.register(tmp_path, "d", receiver.url)
    with pytest.raises(wake.WakeError) as e:
        wake.test(tmp_path, "d")
    assert e.value.code == "wake.needs_key" and "baton wake key d" in str(e.value)
    wake.store_key(tmp_path, "d", KEY)
    out = wake.test(tmp_path, "d", project_name="proj")
    assert out["sent"] is True and out["tested"] == "d"
    first = json.loads(receiver.got[0]["body"])
    assert first["outcome"] == "test" and first["format"] == "baton-wake/1" and first["project"] == "proj" and first["code"]
    assert first["code"] not in json.dumps(out) and first["code"] not in wake.path(tmp_path).read_text(encoding="utf-8")
    with pytest.raises(wake.WakeError) as e:
        wake.confirm(tmp_path, "d", "wrong")
    assert e.value.code == "wake.wrong_code"
    wake.test(tmp_path, "d")
    second = json.loads(receiver.got[1]["body"])["code"]
    with pytest.raises(wake.WakeError):
        wake.confirm(tmp_path, "d", first["code"])  # an older test's code
    assert wake.state(tmp_path, "d", wake.load(tmp_path)["d"]) == "unverified"
    assert wake.confirm(tmp_path, "d", second)["state"] == "verified"
    with pytest.raises(wake.WakeError):
        wake.confirm(tmp_path, "d", second)  # used once


@pytest.mark.not_slow("a loopback receiver, under 1 s")
def test_a_verified_endpoint_is_the_wake_path_and_others_give_the_notice(tmp_path, receiver):
    from baton import supervisor

    project = _fake_project(tmp_path)
    assert supervisor.wake_info(project, 3600, False, director="d")["configured"] is False
    wake.register(tmp_path, "d", receiver.url)
    assert "notice" in supervisor.wake_info(project, 3600, False, director="d")  # waiting for its key
    wake.store_key(tmp_path, "d", KEY)
    assert "notice" in supervisor.wake_info(project, 3600, False, director="d")  # not proved yet
    wake.test(tmp_path, "d")
    wake.confirm(tmp_path, "d", json.loads(receiver.got[-1]["body"])["code"])
    assert supervisor.wake_info(project, 3600, False, director="d") == {"configured": True, "webhook": "d"}
    assert supervisor.wake_path(project, "d") == "webhook:d"
    assert supervisor.wake_info(project, 3600, False, director="someone-else")["configured"] is False
    hooked = _fake_project(tmp_path, {"on_needs_human": "x"})
    assert supervisor.wake_info(hooked, 3600, False, director="d") == {"configured": True, "hook": "on_needs_human"}


@pytest.mark.not_slow("a loopback receiver with no pauses, under 1 s")
def test_three_failed_outcomes_make_it_failing_and_one_success_heals_it(tmp_path):
    from baton import doctor, supervisor

    r = Receiver()
    try:
        _proved(tmp_path, r)
        project = _fake_project(tmp_path)
        assert doctor._endpoint_check(project)[:2] == ([], [])
        r.statuses = [500] * 12
        for n in range(3):
            assert wake.deliver(tmp_path, INFO, "d", "proj", sleep=lambda s: None)[0]["ok"] is False
            assert wake.load(tmp_path)["d"]["failed_outcomes"] == n + 1
        assert wake.state(tmp_path, "d", wake.load(tmp_path)["d"]) == "failing"
        assert supervisor.wake_path(project, "d") is None
        assert "notice" in supervisor.wake_info(project, 3600, False, director="d")
        problems, warnings, listed = doctor._endpoint_check(project)
        assert problems == [] and len(warnings) == 1 and "d (127.0.0.1) is failing" in warnings[0] and "HTTP 500" in warnings[0]
        assert listed[0]["state"] == "failing"
        assert doctor._wake_check(project, "d")[1][0].startswith(doctor.NO_WAKE)
        assert wake.deliver(tmp_path, INFO, "d", "proj", sleep=lambda s: None)[0]["ok"] is True  # still called while failing
        assert wake.state(tmp_path, "d", wake.load(tmp_path)["d"]) == "verified"
        assert doctor._wake_check(project, "d") == ([], [])
        # A new test and confirm heal it too; a failed test is not an outcome and counts nothing.
        r.statuses = [500] * 16  # three outcomes and one test, four tries each
        for _ in range(3):
            wake.deliver(tmp_path, INFO, "d", "proj", sleep=lambda s: None)
        with pytest.raises(wake.WakeError) as e:
            wake.test(tmp_path, "d", sleep=lambda s: None)
        assert e.value.code == "wake.not_delivered" and "HTTP 500" in str(e.value)
        assert wake.load(tmp_path)["d"]["failed_outcomes"] == 3
        wake.test(tmp_path, "d", sleep=lambda s: None)
        wake.confirm(tmp_path, "d", json.loads(r.got[-1]["body"])["code"])
        assert wake.state(tmp_path, "d", wake.load(tmp_path)["d"]) == "verified"
    finally:
        r.close()


@pytest.mark.not_slow("in-process, no network")
def test_doctor_names_endpoints_not_proved_or_waiting_for_their_key(tmp_path):
    from baton import doctor

    wake.register(tmp_path, "a", "https://a.example/1", name="a")
    wake.register(tmp_path, "b", "https://b.example/1", name="b")
    wake.store_key(tmp_path, "b", KEY)
    _problems, warnings, listed = doctor._endpoint_check(_fake_project(tmp_path))
    assert [e["state"] for e in listed] == ["needs_key", "unverified"]
    assert "a (a.example) is waiting for its key: the owner runs `baton wake key a`" in warnings[0]
    assert "b (b.example) is not proved yet" in warnings[1]
    wake.path(tmp_path).write_text("endpoints: [nope]\n", encoding="utf-8")
    assert doctor._endpoint_check(_fake_project(tmp_path))[0][0].startswith(str(wake.path(tmp_path)))


@pytest.mark.not_slow("CliRunner and a loopback receiver, under 1 s")
def test_the_cli_tests_confirms_lists_and_removes(tmp_path, receiver):
    from typer.testing import CliRunner

    from baton.cli import app

    env = {"BATON_HOME": str(tmp_path / "home"), "BATON_DIRECTOR": "grok-bot", "BATON_PROJECT": str(tmp_path / "nowhere")}

    def baton(*args: str, input: str | None = None, expect: int = 0) -> dict:
        r = CliRunner(env=env).invoke(app, [*args, "--json"], input=input)
        assert r.exit_code == expect, r.stdout
        return json.loads(r.stdout)

    baton("wake", "register", "--url", receiver.url, expect=4)
    baton("wake", "key", "grok-bot", input=KEY + "\n")
    out = baton("wake", "test", "grok-bot")
    assert out["sent"] is True and json.loads(receiver.got[0]["body"])["project"] is None  # outside a project
    assert baton("wake", "confirm", "grok-bot", "nope", expect=1)["error"] == "wake.wrong_code"
    code = json.loads(receiver.got[0]["body"])["code"]
    assert baton("wake", "confirm", "grok-bot", code)["state"] == "verified"
    listed = baton("wake", "list")["endpoints"]
    assert [(e["name"], e["director"], e["host"], e["state"]) for e in listed] == [("grok-bot", "grok-bot", "127.0.0.1", "verified")]
    text = CliRunner(env=env).invoke(app, ["wake", "list"]).stdout
    assert URL_SECRET not in text and "/hook" not in text and "grok-bot: grok-bot at 127.0.0.1 (bearer); verified" in text
    assert baton("wake", "remove", "grok-bot") == {"removed": "grok-bot", "key_removed_from": ["file"]}
    assert baton("wake", "list")["endpoints"] == [] and not wake.has_key(tmp_path / "home", "grok-bot")
    assert baton("wake", "remove", "grok-bot", expect=1)["error"] == "wake.unknown"
    receiver.statuses = [500] * 4
    baton("wake", "register", "--url", receiver.url, expect=4)
    baton("wake", "key", "grok-bot", input=KEY + "\n")
    import os

    os.environ["BATON_WAKE_BACKOFF_S"] = "0"
    try:
        out = baton("wake", "test", "grok-bot", expect=1)
    finally:
        del os.environ["BATON_WAKE_BACKOFF_S"]
    assert out["error"] == "wake.not_delivered" and "HTTP 500" in out["message"]


@pytest.mark.slow
def test_eligible_reports_a_verified_webhook_and_doctor_its_trouble(tmp_path, receiver):
    from test_async import Setup

    s = Setup(tmp_path)
    assert s.cli.run("eligible", s.run, "describe")["wake"]["configured"] is False
    _proved(s.home, receiver, director=s.cli.director, name="mine")
    assert s.cli.run("eligible", s.run, "describe")["wake"] == {"configured": True, "webhook": "mine"}
    doc = s.cli("doctor", "--no-run", expect=None).payload
    assert not any("wake" in w for w in doc["warnings"]) and doc["wake_endpoints"][0]["state"] == "verified"
    data = yaml.safe_load(wake.path(s.home).read_text(encoding="utf-8"))
    data["endpoints"]["mine"]["failed_outcomes"] = 3
    wake.path(s.home).write_text(yaml.safe_dump(data), encoding="utf-8")
    assert "notice" in s.cli.run("eligible", s.run, "describe")["wake"]
    doc = s.cli("doctor", "--no-run", expect=None).payload
    assert any("wake endpoint mine (127.0.0.1) is failing" in w for w in doc["warnings"])


# ---------------------------------------------------------------------------
# The Director's side
# ---------------------------------------------------------------------------


def _same(a: dict, b: dict) -> dict:
    """Two payloads compared without their times."""
    drop = {"registered_at", "verified", "duration_s", "last_delivery", "ok"}
    return {k: v for k, v in a.items() if k not in drop} == {k: v for k, v in b.items() if k not in drop}


@pytest.mark.slow
def test_the_mcp_tools_give_the_cli_results(tmp_path, monkeypatch, receiver):
    import asyncio

    from mcp import Client
    from typer.testing import CliRunner

    from baton.cli import app
    from baton.mcp_server import build_server
    from projectkit import setup_fit_check

    _cli, project = setup_fit_check(tmp_path)
    mcp_home, cli_home = tmp_path / "mcp-home", tmp_path / "cli-home"
    monkeypatch.setenv("BATON_HOME", str(mcp_home))
    monkeypatch.delenv("BATON_HARNESS", raising=False)
    env = {"BATON_HOME": str(cli_home), "BATON_DIRECTOR": "grok-bot", "BATON_PROJECT": str(project), "BATON_HARNESS": ""}

    def cli(*args: str, input: str | None = None) -> dict:
        return json.loads(CliRunner(env=env).invoke(app, [*args, "--json"], input=input).stdout)

    async def main() -> dict:
        out = {}
        async with Client(build_server(project, "grok-bot")) as c:
            async def call(tool: str, args: dict) -> dict:
                r = await c.call_tool(tool, args)
                return _tool_error(r) if r.is_error else r.structured_content

            out["register"] = await call("wake_register", {"url": receiver.url})
            wake.store_key(mcp_home, "grok-bot", KEY)
            out["test"] = await call("wake_test", {"name": "grok-bot"})
            code = json.loads(receiver.got[-1]["body"])["code"]
            out["wrong"] = await call("wake_confirm", {"name": "grok-bot", "code": "nope"})
            out["confirm"] = await call("wake_confirm", {"name": "grok-bot", "code": code})
            out["list"] = await call("wake_list", {})
            out["remove"] = await call("wake_remove", {"name": "grok-bot"})
            out["gone"] = await call("wake_remove", {"name": "grok-bot"})
        return out

    m = asyncio.run(main())
    assert m["register"]["needs_owner"] is True and m["test"]["sent"] is True and m["confirm"]["state"] == "verified"
    assert m["wrong"]["error"] == "wake.wrong_code" and m["wrong"]["exit_code"] == 1 and m["gone"]["error"] == "wake.unknown"
    assert json.loads(receiver.got[-1]["body"])["project"] == project.name

    c = {"register": cli("wake", "register", "--url", receiver.url)}
    cli("wake", "key", "grok-bot", input=KEY + "\n")
    c["test"] = cli("wake", "test", "grok-bot")
    code = json.loads(receiver.got[-1]["body"])["code"]
    c["wrong"] = cli("wake", "confirm", "grok-bot", "nope")
    c["confirm"] = cli("wake", "confirm", "grok-bot", code)
    c["list"] = cli("wake", "list")
    c["remove"] = cli("wake", "remove", "grok-bot")
    c["gone"] = cli("wake", "remove", "grok-bot")
    for k in ("register", "test", "confirm", "remove"):
        assert _same(m[k], c[k]), k
    assert [_same(a, b) for a, b in zip(m["list"]["endpoints"], c["list"]["endpoints"])] == [True]
    for k in ("wrong", "gone"):
        assert {x: m[k][x] for x in ("error", "message")} == {x: c[k][x] for x in ("error", "message")}


def _tool_error(result) -> dict:
    text = result.content[0].text
    return json.loads(text[text.index("{"):])


@pytest.mark.slow
def test_a_detached_director_sets_up_its_wake_and_is_woken_when_the_owner_is_needed(tmp_path, receiver):
    """The scenario of criterion 9: register, the owner's key, test, confirm, detach, woken; no notice given."""
    import time

    from test_async import Setup
    from projectkit import GOOD_PROFILE, VERDICT

    s = Setup(tmp_path)
    s.cli.run("lease", s.run, "release")
    s.cli.director = "grok-bot"  # a Director that ends its turn
    s.cli.run("lease", s.run, "claim")
    reg = s.cli("wake", "register", "--url", receiver.url, "--auth", "standard-webhooks", expect=4).payload
    assert reg["needs_owner"] is True and "baton wake key grok-bot" in reg["message"]
    secret = "whsec_" + base64.b64encode(b"k" * 32).decode()
    wake.store_key(s.home, "grok-bot", secret)  # the owner, at the terminal
    s.cli.run("wake", "test", "grok-bot")
    code = json.loads(receiver.got[-1]["body"])["code"]  # the Director, woken by the test
    s.cli.run("wake", "confirm", "grok-bot", code)

    s.behave("good", output=GOOD_PROFILE)
    s.cli.run("dispatch", s.run, "describe", "--worker", "bot", "--wait", expect=None)
    s.behave("good", output=VERDICT)
    elig = s.cli.run("eligible", s.run, "assess")
    assert elig["wake"] == {"configured": True, "webhook": "grok-bot"}
    d = s.cli.run("dispatch", s.run, "assess", "--worker", "bot")  # detached: no --wait
    assert not any("wake" in w for w in d.get("warnings", []))
    deadline = time.monotonic() + 120
    while time.monotonic() < deadline and not any(json.loads(g["body"]).get("outcome") == "needs_human" for g in receiver.got):
        time.sleep(0.2)
    woke = [json.loads(g["body"]) for g in receiver.got if json.loads(g["body"]).get("outcome") == "needs_human"]
    assert woke and woke[0]["run"] == s.run and woke[0]["step"] == "assess" and woke[0]["director"] == "grok-bot"
    assert woke[0]["step_state"] == "awaiting_human"
    assert s.cli("status", s.run, expect=4).payload["steps"]["assess"]["state"] == "awaiting_human"
