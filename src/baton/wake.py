"""Wake endpoints: webhooks a Director registers so Baton can wake it (§8.7; Decision 0225).

A Director that can make its own inbound wake endpoint (a routine with a
webhook trigger, for example) registers its URL here. Baton keeps one
endpoint per Director identity (``BATON_DIRECTOR``) in the machine-only file
``$BATON_HOME/wake.yaml``; its key is a machine secret (``wake-<name>``, §15.2)
that only the owner enters (``baton wake key``, or its dialog, §13.2), and
that entry is the endpoint's approval (Decision 0225, item 3).

* **Proved before it counts.** ``test`` sends a ``baton-wake/1`` event with a
  one-time code; only ``confirm`` with that code, which reaches the Director
  only through the wake, makes the endpoint ``verified``.
* **Delivery.** For every outcome a completion hook fires on, the supervisor
  POSTs a ``baton-wake/1`` body to the verified endpoint of the Director
  holding the run (``deliver``, called by ``supervisor.fire_hooks``). The body
  carries no step content, paths or secrets. A delivery is retried three times
  with backoff; outcomes never change.
* **Falling back.** After ``FAILING_AFTER`` outcomes in a row whose deliveries
  all failed the endpoint is ``failing``: it leaves the wake path (the owner is
  given the "check back" notice again) and ``doctor`` warns. One successful
  delivery, or a new ``test`` and ``confirm``, makes it healthy again.

The URL is half of a credential: it is registered with the redactor whenever
it is read, and outputs show only its host.
"""

from __future__ import annotations

import base64
import datetime as dt
import hashlib
import hmac
import ipaddress
import json
import os
import re
import secrets
import time
import urllib.error
import urllib.request
import uuid
from pathlib import Path
from typing import Any, Callable
from urllib.parse import urlsplit

import yaml

from . import redact
from .data import YamlError, load_yaml
from .locks import file_lock
from .packet import EngineError

WAKE_FILE = "wake.yaml"
WAKE_LOCK = ".wake.lock"
FORMAT = "baton-wake/1"
AUTH_MODES = ("bearer", "standard-webhooks")
#: Tries after the first, each after a longer pause.
RETRIES = 3
#: Outcomes in a row whose deliveries all failed before an endpoint is ``failing``.
FAILING_AFTER = 3
REQUEST_TIMEOUT_S = 10.0
NAME = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._-]{0,63}$")
HEADER = "# Wake endpoints Directors registered on this machine (§8.7). Machine-only: never commit it.\n"


class WakeError(EngineError):
    """A wake call Baton refuses (exit code 1, like any problem)."""


def _now() -> str:
    return dt.datetime.now(dt.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def backoff_s() -> float:
    """The first pause between tries; each later one doubles. ``BATON_WAKE_BACKOFF_S`` shortens it for tests."""
    raw = os.environ.get("BATON_WAKE_BACKOFF_S")
    try:
        return float(raw) if raw else 2.0
    except ValueError:  # expected: a bad value means the default pause
        return 2.0


def secret_name(name: str) -> str:
    return f"wake-{name}"


def default_name(director_id: str) -> str:
    s = re.sub(r"[^A-Za-z0-9._-]+", "-", director_id).strip("-._") or "director"
    return s[:64]


# ---------------------------------------------------------------------------
# The file
# ---------------------------------------------------------------------------


def path(home: Path) -> Path:
    return Path(home) / WAKE_FILE


def _lock(home: Path) -> Any:
    return file_lock(Path(home) / WAKE_LOCK)


def load(home: Path) -> dict[str, dict[str, Any]]:
    """name -> entry. Missing file: none. Raises ``WakeError`` for a file that does not read."""
    p = path(home)
    if not p.is_file():
        return {}
    try:
        raw = load_yaml(p) or {}
    except YamlError as e:
        raise WakeError("wake.config_invalid", f"{p}: {e}") from e
    eps = raw.get("endpoints") if isinstance(raw, dict) else None
    if eps is None:
        return {}
    if not isinstance(eps, dict) or not all(isinstance(v, dict) and isinstance(v.get("url"), str) for v in eps.values()):
        raise WakeError("wake.config_invalid", f"{p}: `endpoints` must map each name to an entry with a url")
    for e in eps.values():
        redact.register(e["url"])
    return {str(k): dict(v) for k, v in eps.items()}


def _save(home: Path, eps: dict[str, dict[str, Any]]) -> None:
    from .store import atomic_write

    p = path(home)
    p.parent.mkdir(parents=True, exist_ok=True)
    atomic_write(p, (HEADER + yaml.safe_dump({"endpoints": eps}, sort_keys=False)).encode("utf-8"))
    if os.name == "posix":
        os.chmod(p, 0o600)


# ---------------------------------------------------------------------------
# State
# ---------------------------------------------------------------------------


def has_key(home: Path, name: str) -> bool:
    from .profiles import secret_places

    return bool(secret_places(secret_name(name), home))


def state(home: Path, name: str, entry: dict[str, Any]) -> str:
    """``needs_key``, ``unverified``, ``failing`` or ``verified``."""
    if not has_key(home, name):
        return "needs_key"
    if not entry.get("verified"):
        return "unverified"
    if int(entry.get("failed_outcomes") or 0) >= FAILING_AFTER:
        return "failing"
    return "verified"


def host_of(url: str) -> str:
    return urlsplit(url).hostname or "?"


def describe(home: Path, name: str, entry: dict[str, Any]) -> dict[str, Any]:
    """What may be shown about an endpoint: never its URL or key."""
    out: dict[str, Any] = {
        "name": name, "director": entry.get("director"), "host": host_of(entry["url"]), "auth": entry.get("auth", "bearer"),
        "state": state(home, name, entry), "key": has_key(home, name), "registered_at": entry.get("registered"),
        "verified": entry.get("verified"), "failed_outcomes": int(entry.get("failed_outcomes") or 0),
    }
    if entry.get("harness"):
        out["harness"] = entry["harness"]
    if entry.get("last_delivery"):
        out["last_delivery"] = entry["last_delivery"]
    return out


def endpoint_for(home: Path, director_id: str | None) -> tuple[str, dict[str, Any]] | None:
    """The endpoint registered for this Director identity, or None."""
    if not director_id:
        return None
    for name, e in load(home).items():
        if e.get("director") == director_id:
            return name, e
    return None


def wake_path(home: Path, director_id: str | None) -> str | None:
    """The name of this Director's endpoint when it counts as a wake path (verified, with its key, not failing)."""
    try:
        found = endpoint_for(home, director_id)
    except WakeError as e:
        from . import diag

        diag.note("wake.config_invalid", "wake:wake_path", error=str(e))
        return None
    if found is None:
        return None
    name, entry = found
    return name if state(home, name, entry) == "verified" else None


# ---------------------------------------------------------------------------
# Director and owner calls
# ---------------------------------------------------------------------------


def check_url(url: str) -> None:
    """``https``, or ``http`` to a loopback address. Raises ``WakeError``."""
    try:
        parts = urlsplit(url)
    except ValueError as e:
        raise WakeError("wake.bad_url", f"not a URL: {e}") from e
    host = parts.hostname
    if parts.scheme == "https" and host:
        return
    if parts.scheme == "http" and host:
        try:
            if host == "localhost" or ipaddress.ip_address(host).is_loopback:
                return
        except ValueError:  # expected: a host name, not an address: not loopback
            pass
    raise WakeError("wake.bad_url", "a wake endpoint must be an https URL (plain http only to this computer's loopback address)")


def key_command(name: str) -> str:
    return f"baton wake key {name}"


def owner_message(name: str) -> str:
    """The words the Director relays, after saying in its own words where the key is copied from."""
    return (f"To let me be woken when work finishes, Baton needs the key for this wake. Copy it from where I said, "
            f"then on the computer running Baton run `{key_command(name)}` and paste it when asked. "
            "Baton keeps it on that computer and never shows it to me.")


def register(home: Path, director_id: str, url: str, *, auth: str = "bearer", name: str | None = None,
             harness: str | None = None) -> dict[str, Any]:
    """Record this Director's endpoint (one per Director). The same URL again updates it and asks nothing."""
    if auth not in AUTH_MODES:
        raise WakeError("wake.bad_auth", f"auth must be one of {', '.join(AUTH_MODES)}")
    url = url.strip()
    check_url(url)
    redact.register(url)
    name = name or default_name(director_id)
    if not NAME.match(name):
        raise WakeError("wake.bad_name", "a wake endpoint's name is letters, digits, '.', '_' and '-' (at most 64), starting with a letter or digit")
    from .profiles import delete_secret

    with _lock(home):
        eps = load(home)
        other = eps.get(name)
        if other is not None and other.get("director") != director_id:
            raise WakeError("wake.name_taken", f"{name!r} is another Director's wake endpoint; choose another --name")
        replaced = []
        for n in [n for n, e in eps.items() if e.get("director") == director_id and n != name]:
            del eps[n]
            delete_secret(secret_name(n), home)
            replaced.append(n)
        entry = dict(other or {})
        new_url = entry.get("url") != url
        if new_url and other is not None:
            delete_secret(secret_name(name), home)  # a new endpoint has a new key
        if new_url:
            entry = {"registered": _now()}
        entry.update({"url": url, "auth": auth, "director": director_id})
        if harness:
            entry["harness"] = harness
        eps[name] = {"url": entry.pop("url"), **entry}
        _save(home, eps)
        out = {"registered": name, "updated": not new_url, **describe(home, name, eps[name])}
    if replaced:
        out["replaced"] = replaced
    out["needs_owner"] = out["state"] == "needs_key"
    if out["needs_owner"]:
        out["owner_command"] = key_command(name)
        out["message"] = owner_message(name)
    return out


def require(home: Path, name: str) -> dict[str, Any]:
    """The entry named ``name``. Raises ``WakeError`` when there is none."""
    eps = load(home)
    if name not in eps:
        raise WakeError("wake.unknown", f"no wake endpoint named {name!r} (`baton wake list` shows them)")
    return eps[name]


def store_key(home: Path, name: str, key: str) -> dict[str, Any]:
    """Keep the endpoint's key in the secret store: the owner's approval of it (Decision 0225, item 3)."""
    from .profiles import SetupError, store_secret

    key = (key or "").strip()
    with _lock(home):
        eps = load(home)
        if name not in eps:
            raise WakeError("wake.unknown", f"no wake endpoint named {name!r} (`baton wake list` shows them)")
        if not key:
            raise WakeError("wake.no_key", "no key was given; nothing was stored")
        redact.register(key)
        try:
            where = store_secret(secret_name(name), key, home)
        except SetupError as e:
            raise WakeError("wake.bad_key", str(e)) from e
        eps[name]["key_stored"] = _now()
        _save(home, eps)
        return {"stored": name, "stored_in": where, "state": state(home, name, eps[name])}


DIALOG_TITLE = "Baton: key for waking your assistant"
DIALOG_WHY = "Baton keeps it on this computer and never shows it again, not even to your assistant."


def _fallback(name: str, outcome: str, reason: str | None) -> str:
    """The plain words the Director relays when the dialog did not store a key (Decision 0226, item 3)."""
    then = f"Nothing was kept. If you'd rather type it, on the computer running Baton run `{key_command(name)}` and paste the key when asked."
    if outcome == "cancelled":
        return "The box was closed without a key. " + then
    if outcome == "timed_out":
        return "Nobody answered the box in time, so it closed. " + then
    return (f"Baton couldn't open a box on the screen of the computer running it ({reason}). Instead, on that computer, "
            f"run `{key_command(name)}` and paste the key when asked.")


def key_by_dialog(home: Path, name: str, *, where: str | None = None, timeout_s: int | None = None,
                  asker: Callable[..., Any] | None = None) -> dict[str, Any]:
    """The owner gives the key in a native dialog (``wake key --gui``): only the outcome comes back, never the value.

    ``stored``; or ``cancelled``, ``timed_out``, ``unavailable`` with ``needs_owner``, the words to relay and the
    terminal command (Decision 0226).
    """
    from . import owner_dialog

    require(home, name)
    asker = asker or owner_dialog.ask_secret
    where = " ".join((where or "").split())[:120]
    message = "Paste the key for waking your assistant" + (f" (from {where})" if where else "") + "."
    answer = asker(DIALOG_TITLE, message, DIALOG_WHY, **({"timeout_s": timeout_s} if timeout_s else {}))
    if answer.outcome == "answered" and (answer.value or "").strip():
        stored = store_key(home, name, answer.value)
        return {"key": name, "outcome": "stored", "stored_in": stored["stored_in"], "state": stored["state"], "needs_owner": False}
    outcome = "cancelled" if answer.outcome == "answered" else answer.outcome  # OK on an empty field keeps nothing
    out: dict[str, Any] = {"key": name, "outcome": outcome, "needs_owner": True, "owner_command": key_command(name),
                           "message": _fallback(name, outcome, answer.reason)}
    if answer.reason:
        out["reason"] = answer.reason
    return out


def list_endpoints(home: Path) -> dict[str, Any]:
    return {"endpoints": [describe(home, n, e) for n, e in sorted(load(home).items())]}


def remove(home: Path, name: str) -> dict[str, Any]:
    from .profiles import delete_secret

    with _lock(home):
        eps = load(home)
        if name not in eps:
            raise WakeError("wake.unknown", f"no wake endpoint named {name!r} (`baton wake list` shows them)")
        del eps[name]
        _save(home, eps)
        removed = delete_secret(secret_name(name), home)
    return {"removed": name, "key_removed_from": removed}


# ---------------------------------------------------------------------------
# Sending
# ---------------------------------------------------------------------------


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, *args: Any, **kw: Any) -> None:  # a redirect is a failed delivery, never followed
        return None


def _signing_key(key: str) -> bytes:
    """Standard Webhooks: the key is the base64-decoded part after ``whsec_``; a key without it is used as its bytes."""
    raw = key[len("whsec_"):] if key.startswith("whsec_") else None
    if raw is not None:
        try:
            return base64.b64decode(raw, validate=True)
        except ValueError:  # expected: not base64 after whsec_: the key is used as its bytes
            pass
    return key.encode("utf-8")


def headers(auth: str, key: str, body: bytes, msg_id: str, ts: int) -> dict[str, str]:
    h = {"Content-Type": "application/json", "User-Agent": "baton-wake/1"}
    if auth == "standard-webhooks":
        sig = hmac.new(_signing_key(key), f"{msg_id}.{ts}.".encode() + body, hashlib.sha256).digest()
        h.update({"webhook-id": msg_id, "webhook-timestamp": str(ts), "webhook-signature": "v1," + base64.b64encode(sig).decode()})
    else:
        h["Authorization"] = f"Bearer {key}"
    return h


def post(url: str, body: bytes, hdrs: dict[str, str], timeout: float = REQUEST_TIMEOUT_S) -> int:
    """POST once; the HTTP status (an error status is returned, not raised). Raises ``OSError`` for a network error."""
    req = urllib.request.Request(url, data=body, headers=hdrs, method="POST")
    opener = urllib.request.build_opener(_NoRedirect)
    try:
        with opener.open(req, timeout=timeout) as r:
            return int(r.status)
    except urllib.error.HTTPError as e:
        return int(e.code)


def send(home: Path, name: str, entry: dict[str, Any], payload: dict[str, Any], *,
         sender: Callable[[str, bytes, dict[str, str]], int] | None = None, sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Deliver one body, retrying ``RETRIES`` times with backoff. ``{ok, tries, status?, error?, duration_s}``; never the URL or key."""
    from .profiles import SetupError, resolve_secret

    sender = sender or post
    started = time.monotonic()
    try:
        key = resolve_secret(secret_name(name), home)
    except SetupError:  # expected: no key is a failed delivery, reported in the result
        return {"ok": False, "tries": 0, "error": "no key stored for this endpoint", "duration_s": 0.0}
    body = json.dumps(payload, sort_keys=True, separators=(",", ":")).encode("utf-8")
    msg_id = "msg_" + uuid.uuid4().hex  # the same on every try (Standard Webhooks)
    out: dict[str, Any] = {"ok": False, "tries": 0}
    pause = backoff_s()
    for n in range(RETRIES + 1):
        if n:
            sleep(pause)
            pause *= 2
        out["tries"] = n + 1
        try:
            status = sender(entry["url"], body, headers(entry.get("auth", "bearer"), key, body, msg_id, int(time.time())))
        except (OSError, ValueError) as e:  # network error, timeout, refused
            out.pop("status", None)
            out["error"] = redact.redact_text(f"{type(e).__name__}: {e}")[:300]
            continue
        out["status"] = status
        if 200 <= status < 300:
            out["ok"] = True
            out.pop("error", None)
            break
        out["error"] = f"HTTP {status}"
    out["duration_s"] = round(time.monotonic() - started, 3)
    return out


def _payload(info: dict[str, Any], director_id: str, project_name: str | None) -> dict[str, Any]:
    return {
        "format": FORMAT, "run": info.get("run_id") or None, "step": info.get("step_path") or None, "outcome": info["outcome"],
        "classification": info.get("classification"), "step_state": info.get("step_state"), "dispatch_id": info.get("dispatch_id"),
        "director": director_id, "project": project_name, "sent": _now(),
    }


def _note_delivery(home: Path, name: str, result: dict[str, Any], *, count: bool) -> None:
    with _lock(home):
        eps = load(home)
        if name not in eps:
            return  # removed while it was sending
        e = eps[name]
        e["last_delivery"] = {"at": _now(), "ok": result["ok"], **({"status": result["status"]} if "status" in result else {}),
                              **({"error": result["error"]} if result.get("error") else {})}
        if result["ok"]:
            e["failed_outcomes"] = 0
        elif count:
            e["failed_outcomes"] = int(e.get("failed_outcomes") or 0) + 1
        _save(home, eps)


def deliver(home: Path, info: dict[str, Any], director_id: str | None, project_name: str | None, *,
            sender: Callable[[str, bytes, dict[str, str]], int] | None = None, sleep: Callable[[float], None] = time.sleep) -> list[dict[str, Any]]:
    """Wake the Director holding the run for one outcome: event data for ``completion_hook_fired`` / ``_failed`` (no URL)."""
    try:
        found = endpoint_for(home, director_id)
    except WakeError as e:
        return [{"hook": "webhook", "source": "webhook", "outcome": info["outcome"], "dispatch_id": info.get("dispatch_id"),
                 "ok": False, "error": redact.redact_text(str(e))[:300]}]
    if found is None:
        return []
    name, entry = found
    if not entry.get("verified") or not has_key(home, name):
        return []  # an endpoint counts only once it has woken its Director (``confirm``)
    result = send(home, name, entry, _payload(info, director_id or "", project_name), sender=sender, sleep=sleep)
    _note_delivery(home, name, result, count=True)
    data = {"hook": "webhook", "source": f"webhook:{name}", "outcome": info["outcome"], "dispatch_id": info.get("dispatch_id"),
            "ok": result["ok"], "tries": result["tries"], "duration_s": result["duration_s"]}
    if "status" in result:
        data["status"] = result["status"]
    if not result["ok"]:
        data["message"] = result.get("error", "")
    return [data]


def test(home: Path, name: str, *, project_name: str | None = None,
         sender: Callable[[str, bytes, dict[str, str]], int] | None = None, sleep: Callable[[float], None] = time.sleep) -> dict[str, Any]:
    """Send a test event carrying a one-time code; the endpoint is verified only by ``confirm`` with that code."""
    eps = load(home)
    if name not in eps:
        raise WakeError("wake.unknown", f"no wake endpoint named {name!r} (`baton wake list` shows them)")
    entry = eps[name]
    if not has_key(home, name):
        raise WakeError("wake.needs_key", f"the owner has not given this endpoint's key yet: {owner_message(name)}")
    code = secrets.token_hex(4)
    with _lock(home):
        eps = load(home)
        if name not in eps:
            raise WakeError("wake.unknown", f"no wake endpoint named {name!r}")
        eps[name]["test"] = {"code_sha256": hashlib.sha256(code.encode()).hexdigest(), "sent": _now()}
        _save(home, eps)
    payload = {"format": FORMAT, "run": None, "step": None, "outcome": "test", "director": entry.get("director"), "project": project_name,
               "sent": _now(), "code": code,
               "message": f"Baton test wake. Confirm it with: baton wake confirm {name} {code}"}
    result = send(home, name, entry, payload, sender=sender, sleep=sleep)
    _note_delivery(home, name, result, count=False)
    if not result["ok"]:
        raise WakeError("wake.not_delivered", f"the test event to {name} was not delivered after {result['tries']} tries "
                        f"({result.get('error', 'unknown error')}); it is not your wake path")
    out: dict[str, Any] = {"tested": name, "sent": True, "tries": result["tries"], "status": result.get("status"),
                           "next": f"when the test event wakes you, call wake_confirm with its code (`baton wake confirm {name} <code>`)"}
    return out


def confirm(home: Path, name: str, code: str) -> dict[str, Any]:
    """Verify the endpoint with the code its latest test event carried."""
    with _lock(home):
        eps = load(home)
        if name not in eps:
            raise WakeError("wake.unknown", f"no wake endpoint named {name!r} (`baton wake list` shows them)")
        e = eps[name]
        pending = (e.get("test") or {}).get("code_sha256")
        if not pending or not hmac.compare_digest(pending, hashlib.sha256((code or "").strip().encode()).hexdigest()):
            raise WakeError("wake.wrong_code", "that is not the code of this endpoint's latest test event; run `wake test` again")
        e.pop("test", None)
        e["verified"] = _now()
        e["failed_outcomes"] = 0
        _save(home, eps)
        return {"confirmed": name, "state": state(home, name, e)}
