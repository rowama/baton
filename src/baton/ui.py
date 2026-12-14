"""The optional local setup page (§13.9; Decisions 0121, 0122, 0125).

``baton ui`` serves a small JSON API and a static front end on port 47474 of
``127.0.0.1`` (so it can be bookmarked) and runs until closed, unless an idle timeout is set. Running it
again closes the old one first. It is a client over the one core:
every route calls the function the matching CLI command calls, and nothing here
holds state of its own. No runtime module imports this one.

Every request is checked for: the per-launch token (cookie or header, constant
time), the ``Host`` header (DNS rebinding), a same-origin ``Origin`` and, for
state changes, the ``X-Baton-UI`` header and a JSON body. No CORS header is ever
sent. A stored key is never in a response: responses are built from
``workers status``, which holds secret references only.
"""

from __future__ import annotations

import http.server
import json
import os
import re
import secrets
import shutil
import signal
import subprocess
import sys
import threading
import time
from dataclasses import dataclass
from http import HTTPStatus
from pathlib import Path
from typing import Any, Callable
from urllib.parse import parse_qs, unquote, urlsplit

from . import accounts
from . import prefs as prefs_mod
from . import data as data_mod
from . import diag
from . import manual as manual_mod

COOKIE = "baton_ui"
DEFAULT_IDLE = 900.0
DEFAULT_PORT = 47474  # the page's usual address, so it can be bookmarked (`baton ui --port N` changes it)
TOKEN_FILE = "ui-token"
UI_FILE = "ui.json"
#: Which folder each project name on this page is (Decision 0171, item 2): kept across restarts so a bookmark works.
PROJECTS_FILE = "ui-projects.yaml"
#: How a request's answer names its renderer (Decision 0170, item 1).
VIA = "local_page"
#: The files the front end may serve, by URL path: nothing else on disk is ever reachable.
STATIC = {"/": ("index.html", "text/html; charset=utf-8"), "/app.js": ("app.js", "text/javascript; charset=utf-8"),
          "/app.css": ("app.css", "text/css; charset=utf-8"), "/render.js": ("render.js", "text/javascript; charset=utf-8"),
          "/manual.js": ("manual.js", "text/javascript; charset=utf-8"), "/help.js": ("help.js", "text/javascript; charset=utf-8"),
          "/requests.js": ("requests.js", "text/javascript; charset=utf-8"),
          "/explore.js": ("explore.js", "text/javascript; charset=utf-8")}
#: The manual reader's pages are one shell; the script reads the path (`/manual/<part>/<slug>#anchor`).
MANUAL_PAGES = "/manual"
#: A project's request pages are the same shell: `/p/<name>/requests` and `/p/<name>/requests/<id>`.
PROJECT_PAGES = "/p/"
#: The recipe explorer's page (§13.9; Decisions 0216, 0217, 0222) is the same shell.
RECIPE_PAGE = "/recipes"
MAX_BODY = 64 * 1024
#: A file the owner gives a person's step through the page (Decision 0171, item 6).
MAX_UPLOAD = 100 * 1024 * 1024
#: Context the page shows inline as an image; any other kind but text is a download (an SVG can carry script).
INLINE_IMAGES = {"image/png", "image/jpeg", "image/gif", "image/webp"}


class UiError(Exception):
    """A refusal the page shows: an HTTP status, a code and a message in plain words."""

    def __init__(self, status: int, code: str, message: str, problems: list[dict[str, str]] | None = None) -> None:
        super().__init__(message)
        self.status, self.code, self.message = status, code, message
        self.problems = problems  # each thing wrong with a recipe the explorer could not open


#: Tests replace discovery (it runs the harness CLIs); the page otherwise uses the real one.
_discover: Callable[..., Any] | None = None

Route = Callable[[Path, dict[str, Any], dict[str, str]], Any]


def assets_dir() -> Path | None:
    """The front-end files, or None when this install has none (the API still works)."""
    d = data_mod.path("ui")
    return d if (d / "index.html").is_file() else None


# --------------------------------------------------------------------------
# Routes: each calls the core function the CLI calls
# --------------------------------------------------------------------------


def _state(home: Path, _body: dict[str, Any], _args: dict[str, str]) -> Any:
    from . import known_workers as kw
    from . import resources, vocab

    try:
        out = resources.status(home) if _discover is None else resources.status(home, discover_fn=_discover)
        try:
            known = kw.load_with_overlay(vocab.load(vocab.DEFAULT), home)  # the overlay adds models only; providers are the shipped ones
        except kw.KnownWorkersError:  # expected: an invalid overlay; setup reports it, and here only shipped models count as rated
            known = kw.load(vocab.load(vocab.DEFAULT))
    except Exception as e:  # noqa: BLE001 - the page shows the problem in words instead of a stack trace
        from .known_workers import KnownWorkersError
        from .resources import ResourcesError

        if isinstance(e, (ResourcesError, KnownWorkersError)):
            raise UiError(HTTPStatus.CONFLICT, "configuration.resources", str(e)) from e
        raise
    for d in out["detected"]:
        d["step"] = harness_step(d)
    out["models"] = _models(home, out)
    judged = set(known.models)
    for m in out["models"]:
        m["judged"] = bool(m["model_id"]) and m["model_id"] in judged
    out["researchers"] = [m["profile"] for m in out["models"]
                          if m["tier"] == "strong" and {"web_access", "file_write"} <= set(m["capabilities"]) and m["capabilities"].get("web_access") != "absent"]
    out["preferences"] = _prefs_core(lambda: prefs_mod.as_dict(prefs_mod.load(home)))
    for m in out["models"]:
        m["enabled"] = m["profile"] not in out["preferences"]["exclude"]
    out["accounts"] = {n: accounts.account_info(home, n) for n in out["declared"]}
    out["directory"] = {n: {"kind": p.kind, "display_name": p.display_name or n, "signup_url": p.signup_url, "base_url": p.base_url}
                        for n, p in sorted(known.providers.items()) if p.kind != "harness"}
    return out


def _models(home: Path, status: dict[str, Any]) -> list[dict[str, Any]]:
    """Every generated profile as one row: what the page's table shows (read from the files; no secrets are in them)."""
    from . import resources

    rows = []
    for name, (_path, body) in sorted(resources.read_generated_dir(home).items()):
        if not isinstance(body, dict):
            continue
        g = status["generated"].get(name, {})
        price = body.get("price") if isinstance(body.get("price"), dict) else None
        rows.append({
            "profile": name, "provider": body.get("provider"), "resource": body.get("resource"), "creator": body.get("creator"),
            "model_id": body.get("model_id"), "tier": body.get("tier"), "context_tokens": body.get("context_tokens"),
            "price": ({"free": bool(price.get("free")), "input": price.get("input"), "output": price.get("output")} if price else None),
            "subscription": (body.get("auth") or {}).get("mode") == "cli_login",
            "capabilities": g.get("capabilities", {}), "verified": g.get("verified"), "flag": g.get("flag"), "ownership": g.get("ownership"),
            "capability_check": g.get("capability_check"),
            "track_record": g.get("track_record"),
            "put_back": sorted(t for t, r in ((g.get("track_record") or {}).get("by_tier") or {}).items() if r.get("standing") == "put_back"),
            "listed": bool(g.get("listed")),
            "search_billed_per_search": bool((g.get("web_access") or {}).get("billed_per_search")),
        })
    return rows


#: A harness's exact steps (Decision 0123 leaves starting a login to the owner, 2026-11-10). The install commands are the
#: tools' npm packages and are not run by Baton. [VERIFY against each tool's current install page before relying on one.]
HARNESS_STEPS = {
    "claude_code": {"name": "Claude Code", "install": "npm install -g @anthropic-ai/claude-code", "login": "claude auth login",
                    "docs": "https://docs.claude.com/en/docs/claude-code/setup"},
    "codex": {"name": "Codex", "install": "npm install -g @openai/codex", "login": "codex login", "docs": "https://github.com/openai/codex"},
}


def platform_name() -> str:
    import platform

    if os.name == "nt":
        return "windows"
    if "microsoft" in platform.uname().release.lower():
        return "wsl"
    return "macos" if sys.platform == "darwin" else "linux"


def harness_step(det: dict[str, Any], system: str | None = None) -> dict[str, Any]:
    """What the owner does next for one detected harness: nothing, log in, or install (the page shows the command with a copy button)."""
    system = system or platform_name()
    info = HARNESS_STEPS.get(det.get("provider", ""))
    where = {"windows": "Open PowerShell", "macos": "Open Terminal", "linux": "Open a terminal", "wsl": "Open your Linux (WSL) terminal"}[system]
    if det.get("usable") or info is None:
        return {"kind": "ready"}
    if det.get("found"):
        return {"kind": "login", "command": info["login"], "text": f"{where} and run this, then sign in with your {info['name']} account:"}
    return {"kind": "install", "command": info["install"], "docs": info["docs"], "needs": "Node.js",
            "text": f"{where} and run this (it needs Node.js), then come back and sign in:"}


def _text(body: dict[str, Any], field: str, *, required: bool = True) -> str | None:
    v = body.get(field)
    if v is None or v == "":
        if required:
            raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", f"{field} is missing")
        return None
    if not isinstance(v, str):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", f"{field} must be text")
    return v


def _core(fn: Callable[[], Any]) -> Any:
    """Run a core function; its plain-words refusals become the page's."""
    from .known_workers import KnownWorkersError
    from .resources import ResourcesError

    try:
        return fn()
    except accounts.AccountError as e:
        raise UiError(HTTPStatus.UNPROCESSABLE_ENTITY, e.code, e.message) from e
    except (ResourcesError, KnownWorkersError) as e:
        raise UiError(HTTPStatus.CONFLICT, "configuration.resources", str(e)) from e


def _connect(home: Path, body: dict[str, Any], _args: dict[str, str]) -> Any:
    """``baton workers connect``: the key is read here and goes only to the check and the store."""
    return _core(lambda: accounts.connect(home, _text(body, "provider") or "", _text(body, "key", required=False),
                                          name=_text(body, "name", required=False), base_url=_text(body, "base_url", required=False)))


def _replace_key(home: Path, body: dict[str, Any], args: dict[str, str]) -> Any:
    from . import resources

    def run() -> Any:
        _d, _s, res = resources._inputs(home)
        r = res.workers().get(args["name"])
        if r is None:
            raise accounts.AccountError("accounts.unknown", f"no account named {args['name']!r}")
        return accounts.connect(home, r.provider, _text(body, "key"), name=args["name"])

    return _core(run)


def _disconnect(home: Path, body: dict[str, Any], args: dict[str, str]) -> Any:
    return _core(lambda: accounts.disconnect(home, args["name"], forget_key=body.get("forget_key") is True))


def _prefs_core(fn: Callable[[], Any]) -> Any:
    from . import prefs
    from .routing import PreferencesError

    try:
        return fn()
    except PreferencesError as e:
        raise UiError(HTTPStatus.UNPROCESSABLE_ENTITY, "configuration.preferences", str(e)) from e


def _get_prefs(home: Path, _body: dict[str, Any], _args: dict[str, str]) -> Any:
    from . import prefs

    return _prefs_core(lambda: prefs.as_dict(prefs.load(home)))


def _put_prefs(home: Path, body: dict[str, Any], _args: dict[str, str]) -> Any:
    """``baton workers prefs``: cheapest or most-verified first, and per-capability preferred models."""
    from . import prefs

    cheapest = body.get("cheapest_first")
    if cheapest is not None and not isinstance(cheapest, bool):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "cheapest_first must be true or false")
    by_cap = body.get("prefer_by_capability") or {}
    if not isinstance(by_cap, dict) or not all(isinstance(v, list) and all(isinstance(n, str) for n in v) for v in by_cap.values()):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "prefer_by_capability maps a capability to a list of workers")
    return _prefs_core(lambda: prefs.update(home, cheapest_first=cheapest, prefer=by_cap or None))


def _set_enabled(home: Path, body: dict[str, Any], args: dict[str, str]) -> Any:
    """``baton workers prefs --exclude|--include``: one model on or off for routing."""
    from . import prefs

    on = body.get("enabled")
    if not isinstance(on, bool):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "enabled must be true or false")
    name = args["profile"]
    return _prefs_core(lambda: prefs.update(home, **({"include": [name]} if on else {"exclude": [name]})))


def _put_assessment(home: Path, body: dict[str, Any], _args: dict[str, str]) -> Any:
    """``baton workers assessment``: trials, shadow attempts and the daily limit (§6.4; Decisions 0176 item 6, 0182 item 4)."""
    from . import prefs

    changes: dict[str, Any] = {}
    for key in ("trials", "shadows"):
        if key in body:
            if not isinstance(body[key], bool):
                raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", f"{key} must be true or false")
            changes[key] = body[key]
    if "daily_limit_usd" in body:
        v = body["daily_limit_usd"]
        if isinstance(v, bool) or not isinstance(v, (int, float)) or v < 0:
            raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "daily_limit_usd must be a number of dollars, 0 or more")
        changes["daily_limit_usd"] = float(v)
    return _prefs_core(lambda: prefs.update_assessment(home, **changes))


def _set_standing(home: Path, body: dict[str, Any], args: dict[str, str]) -> Any:
    """``baton workers standing``: promote, put back or clear a model at a tier (Decisions 0176 item 5, 0182 item 2)."""
    from . import assessment
    from . import vocab as vocab_mod

    tier, value = body.get("tier"), body.get("standing")
    if tier not in vocab_mod.load(vocab_mod.DEFAULT).tiers:
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "tier must be basic, standard or strong")
    if value not in ("proven", "put_back", None):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "standing must be proven, put_back or null")
    profiles = assessment.machine_profiles(home)
    name = args["profile"]
    if name not in profiles:
        raise UiError(HTTPStatus.NOT_FOUND, "ui.unknown_profile", f"no worker profile {name!r} on this machine")
    try:
        return assessment.set_standing(home, name, profiles[name], tier, value)
    except assessment.AssessmentError as e:
        raise UiError(HTTPStatus.CONFLICT, "configuration.standing", str(e)) from e


def _verify(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    """``baton workers setup --verify <profile>``: the one live check."""
    from . import resources

    out = _core(lambda: resources.setup(home, verify=[args["profile"]]))
    return {"verified": out["verified"], "failed": out["failed"]}


def _check(home: Path, body: dict[str, Any], _args: dict[str, str]) -> Any:
    """``baton workers check``: ``run`` false returns the estimate only; true runs the checks (§6.4)."""
    from . import capability_check as cc

    names = body.get("profiles")
    if not isinstance(names, list) or not names or not all(isinstance(n, str) and n for n in names):
        raise UiError(400, "bad_request", "profiles must list at least one model's short name")
    try:
        return cc.check(home, names, again=bool(body.get("again")), run=bool(body.get("run")))
    except cc.CheckError as e:
        raise UiError(409, "check.set_invalid", str(e)) from e


def _assess(home: Path, body: dict[str, Any], _args: dict[str, str]) -> Any:
    """``baton workers assess <model_id>… --profile <name>``: rate models from published evaluations (§6.4; 0111, 0178)."""
    from . import assess
    from .packet import EngineError

    ids, profile = body.get("models"), body.get("profile")
    if not isinstance(ids, list) or not ids or not all(isinstance(i, str) and i for i in ids) or not isinstance(profile, str) or not profile:
        raise UiError(400, "bad_request", "models must list model ids, and profile must name the worker that does the research")
    try:
        return assess.assess(home, ids, profile)
    except assess.AssessError as e:
        raise UiError(409, "assess.refused", str(e)) from e
    except EngineError as e:
        raise UiError(409, e.code, str(e)) from e


def _quit(_home: Path, _body: dict[str, Any], _args: dict[str, str]) -> Any:
    raise _Quit


class _Quit(Exception):
    pass


def _manual() -> manual_mod.Manual:
    return manual_mod.Manual()


def _manual_tree(_home: Path, _body: dict[str, Any], _args: dict[str, str]) -> Any:
    return {"ok": True, "parts": _manual().tree()}


def _manual_topic(_home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    try:
        return {"ok": True, **_manual().page(unquote(args["id"]), args.get("?anchor"))}
    except KeyError:
        raise UiError(HTTPStatus.NOT_FOUND, "ui.no_topic", "There is no such manual topic.") from None


def _manual_context(_home: Path, _body: dict[str, Any], _args: dict[str, str]) -> Any:
    """Which topic each page control and each refusal opens (context.yaml): the page holds no copy of it."""
    c = manual_mod.context()
    return {"ok": True, "ui": c.get("ui") or {}, "errors": c.get("errors") or {}}


def _manual_search(_home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    return {"ok": True, "results": _manual().search(args.get("?q", "")[:200], limit=12)}


#: (method, path) -> route.
# --------------------------------------------------------------------------
# Projects and their interaction requests (Decisions 0169, 0170, 0171)
# --------------------------------------------------------------------------


def _is_project(folder: Path) -> bool:
    from .project import BATON_DIR, PROJECT_FILE

    return (folder / BATON_DIR / PROJECT_FILE).is_file()


def _read_projects(home: Path) -> dict[str, str]:
    from .data import YamlError, load_yaml

    try:
        doc = load_yaml(Path(home) / PROJECTS_FILE) or {}
    except (OSError, YamlError):  # expected: no project registered yet, or a file being rewritten
        return {}
    got = doc.get("projects") if isinstance(doc, dict) else None
    return {str(k): str(v) for k, v in got.items() if isinstance(v, str)} if isinstance(got, dict) else {}


def _write_projects(home: Path, projects: dict[str, str]) -> None:
    import yaml

    path = Path(home) / PROJECTS_FILE
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(PROJECTS_FILE + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write("# The projects this machine's local page serves: name -> folder (Decision 0171). Written by baton ui.\n")
        f.write(yaml.safe_dump({"projects": dict(sorted(projects.items()))}, sort_keys=False, allow_unicode=True))
    os.replace(tmp, path)


def register_project(home: Path, root: Path) -> str:
    """Make a project known to this machine's page and return its name in the page's addresses (``/p/<name>/``).

    The name is the project's own (``project.name``, else its folder's), kept while the folder is a project with that
    name; a folder that moved takes its name back from the gone one; a second live project of the same name gets ``-2``.
    """
    from .locks import file_lock
    from .project import project_name

    root = Path(root).resolve()
    base = project_name(root)
    home = Path(home)
    home.mkdir(parents=True, exist_ok=True)
    with file_lock(home / (PROJECTS_FILE + ".lock")):
        projects = _read_projects(home)

        def holds(name: str, folder: str) -> bool:
            """Whether ``folder`` still claims ``name``: it is a project, and the name was made from its own."""
            f = Path(folder)
            return _is_project(f) and (name == (b := project_name(f)) or re.fullmatch(re.escape(b) + r"-\d+", name) is not None)

        mine = [n for n, f in projects.items() if Path(f) == root]
        for n in mine:
            if n == base or re.fullmatch(re.escape(base) + r"-\d+", n):
                return n
            del projects[n]  # the project was renamed: its old name is let go
        k = 1
        while True:
            name = base if k == 1 else f"{base}-{k}"
            holder = projects.get(name)
            if holder is None or not holds(name, holder):
                projects[name] = str(root)
                _write_projects(home, projects)
                return name
            k += 1


def project_root(home: Path, name: str) -> Path:
    """The folder a page address names, never a path from the browser."""
    folder = _read_projects(home).get(name)
    if folder is None:
        raise UiError(HTTPStatus.NOT_FOUND, "ui.unknown_project",
                      f"This page does not know a project called {name!r}. Run `baton ui` in the project's folder once.")
    if not _is_project(Path(folder)):
        raise UiError(HTTPStatus.GONE, "ui.project_gone", f"The project {name!r} is no longer at {folder}.")
    return Path(folder)


def _engine_call(home: Path, name: str, fn: Callable[[Any], Any]) -> Any:
    """Open the project as the page (identity ``baton-ui@<host>``, harness ``local_page``), run one core call, close it."""
    import socket

    from .engine import Api
    from .locks import LeaseHeld
    from .packet import EngineError

    root = project_root(home, name)
    try:
        api = Api.open(root, director_id=f"baton-ui@{socket.gethostname()}", harness=VIA, home=home)
    except EngineError as e:
        raise UiError(HTTPStatus.CONFLICT, e.code, str(e)) from e
    try:
        return fn(api)
    except LeaseHeld as e:  # pragma: no cover - the owner's answer needs no lease (Decision 0171, item 7)
        raise UiError(HTTPStatus.CONFLICT, e.code, str(e)) from e
    except EngineError as e:
        status = HTTPStatus.CONFLICT if e.code in ("interaction.stale", "run.closed") else HTTPStatus.UNPROCESSABLE_ENTITY
        raise UiError(status, e.code, str(e)) from e
    finally:
        api.close()


def _projects(home: Path, _body: dict[str, Any], _args: dict[str, str]) -> Any:
    out = []
    for name, folder in sorted(_read_projects(home).items()):
        row: dict[str, Any] = {"name": name, "folder": folder, "gone": not _is_project(Path(folder))}
        if not row["gone"]:
            try:
                row["open"] = len(_engine_call(home, name, lambda api: api.interactions())["requests"])
            except UiError as e:
                row["problem"] = e.message
        out.append(row)
    return {"projects": out}


def _requests(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    return {"project": args["name"], **_engine_call(home, args["name"], lambda api: api.interactions())}


def _request(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    return {"project": args["name"], **_engine_call(home, args["name"], lambda api: api.interaction(args["id"]))}


def _context_item(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    """One context item's material by the request's and the item's ids; its path on disk never leaves the server."""
    out = _engine_call(home, args["name"], lambda api: api.interaction(args["id"], item=args["item"]))
    return {k: v for k, v in out.items() if k != "path"}


def _answer(home: Path, body: dict[str, Any], args: dict[str, str]) -> Any:
    """``baton answer <id> --via local_page``: the owner confirmed it on the page, with an optional note. ``files`` maps a
    file the step asks for to the handle its upload returned; the uploads are removed once the answer is recorded or refused."""
    allowed = {"choice", "values", "words", "partial", "note", "files"}
    extra = sorted(set(body) - allowed)
    if extra:
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", f"unexpected fields: {', '.join(extra)}")
    note = body.get("note") or ""
    if not isinstance(note, str):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "note must be text")
    files = body.get("files") or {}
    if not isinstance(files, dict) or not all(isinstance(v, str) for v in files.values()):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "files maps a file's name to its upload's handle")
    answer = {k: body[k] for k in ("choice", "values", "words", "partial") if body.get(k) is not None}
    try:
        if files:
            answer["artifacts"] = UPLOADS.paths(args["name"], args["id"], files)
        return _engine_call(home, args["name"], lambda api: api.answer(args["id"], answer, note, via=VIA))
    finally:
        UPLOADS.drop(args["name"], args["id"])


def _draft(home: Path, body: dict[str, Any], args: dict[str, str]) -> Any:
    """``baton answer <id> --draft --via local_page``: the answers so far, saved as the owner goes, deciding nothing;
    ``clear`` names fields the owner emptied (Decision 0198, item 4)."""
    extra = sorted(set(body) - {"choice", "values", "clear"})
    if extra:
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", f"unexpected fields: {', '.join(extra)}")
    clear = body.get("clear") or []
    if not isinstance(clear, list) or not all(isinstance(x, str) for x in clear):
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.body", "clear is a list of field names")
    answer = {k: body[k] for k in ("choice", "values") if body.get(k) is not None}
    return _engine_call(home, args["name"], lambda api: api.draft(args["id"], answer, "", via=VIA, clear=clear))


@dataclass
class Raw:
    """A route's answer that is not JSON: bytes with a fixed content type."""

    body: bytes
    ctype: str
    extra: dict[str, str]


def _context_raw(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    """One context item's content as itself: PNG, JPEG, GIF and WebP inline, text as plain text, anything else a download."""
    out = _engine_call(home, args["name"], lambda api: api.interaction(args["id"], item=args["item"]))
    if "path" in out:
        data, media = Path(out["path"]).read_bytes(), str(out.get("media_type") or "application/octet-stream")
    elif "text" in out:
        data, media = str(out["text"]).encode("utf-8"), "text/plain"
    else:
        data, media = json.dumps({k: out.get(k) for k in ("columns", "rows")}, ensure_ascii=False).encode("utf-8"), "text/plain"
    sandbox = {"Content-Security-Policy": "sandbox; default-src 'none'"}
    if media in INLINE_IMAGES:
        return Raw(data, media, sandbox)
    if media.startswith("text/") or media in ("application/json", "application/yaml"):
        return Raw(data, "text/plain; charset=utf-8", sandbox)
    safe = re.sub(r"[^A-Za-z0-9._-]+", "_", Path(str(out.get("ref") or out.get("label") or "file")).name)[:80] or "file"
    return Raw(data, "application/octet-stream", {**sandbox, "Content-Disposition": f'attachment; filename="{safe}"'})


class Uploads:
    """Files the owner chose on the page for a person's step, kept in a private folder until the answer is recorded or
    refused, or the page closes (Decision 0171, item 6). A handle names one; the browser never sees a path."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._root: Path | None = None
        self._items: dict[str, tuple[str, str, str, Path]] = {}  # handle -> (project, request, file name, path)

    def add(self, project: str, request: str, name: str, suffix: str, stream: Any, length: int) -> str:
        import tempfile

        with self._lock:
            if self._root is None or not self._root.is_dir():
                self._root = Path(tempfile.mkdtemp(prefix="baton-ui-uploads-"))  # 0700
            handle = secrets.token_urlsafe(16)
            folder = self._root / handle
            folder.mkdir(mode=0o700)
        path = folder / f"{name}{suffix}"
        left = length
        with open(path, "wb") as f:
            while left > 0:
                chunk = stream.read(min(left, 1 << 20))
                if not chunk:
                    break
                f.write(chunk)
                left -= len(chunk)
        if left:
            shutil.rmtree(folder, ignore_errors=True)
            raise UiError(HTTPStatus.BAD_REQUEST, "ui.upload", "The file did not arrive whole; choose it again.")
        with self._lock:
            self._items[handle] = (project, request, name, path)
        return handle

    def paths(self, project: str, request: str, files: dict[str, str]) -> dict[str, str]:
        out = {}
        with self._lock:
            for name, handle in files.items():
                hit = self._items.get(handle)
                if hit is None or hit[:3] != (project, request, name):
                    raise UiError(HTTPStatus.BAD_REQUEST, "ui.upload", f"The file for {name} is no longer here; choose it again.")
                out[name] = str(hit[3])
        return out

    def drop(self, project: str, request: str) -> None:
        with self._lock:
            gone = [h for h, v in self._items.items() if v[:2] == (project, request)]
            paths = [self._items.pop(h)[3] for h in gone]
        for p in paths:
            shutil.rmtree(p.parent, ignore_errors=True)

    def clear(self) -> None:
        with self._lock:
            root, self._root, self._items = self._root, None, {}
        if root is not None:
            shutil.rmtree(root, ignore_errors=True)


UPLOADS = Uploads()
UPLOAD_ROUTE = "/api/p/<name>/interactions/<id>/files/<file>"


def _upload(home: Path, body: dict[str, Any], args: dict[str, str]) -> Any:
    """One file a person's step asks for, as the raw body; only the step's declared files are taken."""
    req = _engine_call(home, args["name"], lambda api: api.interaction(args["id"]))
    names = [f["name"] for f in req.get("files") or []]
    if args["file"] not in names:
        raise UiError(HTTPStatus.BAD_REQUEST, "ui.upload", f"This step does not ask for a file called {args['file']!r}"
                      + (f" (it asks for: {', '.join(names)})." if names else "; it asks for none."))
    suffix = Path(unquote(body["filename"] or "")).suffix
    suffix = suffix if re.fullmatch(r"\.[A-Za-z0-9]{1,10}", suffix) else ""
    handle = UPLOADS.add(args["name"], args["id"], args["file"], suffix, body["stream"], body["length"])
    return {"file": args["file"], "handle": handle, "size": body["length"]}


def request_url(base_url: str, name: str, request: str | None = None) -> str:
    """The page address of a project's requests (or one request), with the launch token so it opens signed in."""
    parts = urlsplit(base_url)
    token = parse_qs(parts.query).get("t", [""])[0]
    path = f"/p/{name}/requests" + (f"/{request}" if request else "")
    return f"{parts.scheme}://{parts.netloc}{path}" + (f"?t={token}" if token else "")



# --------------------------------------------------------------------------
# The recipe explorer (Decisions 0216, 0217, 0222): read-only, over ``explore.py``
# --------------------------------------------------------------------------


def _explore(fn: Callable[[], Any]) -> Any:
    from . import explore
    from .packet import EngineError

    try:
        return fn()
    except explore.ExploreError as e:
        status = HTTPStatus.NOT_FOUND if e.code in ("explore.no_file", "explore.no_recipe", "explore.not_open") else HTTPStatus.UNPROCESSABLE_ENTITY
        raise UiError(status, e.code, e.message, e.problems) from e
    except EngineError as e:
        raise UiError(HTTPStatus.CONFLICT, e.code, str(e)) from e


def _recipes(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    """What can be opened here: Baton's catalog and, for a project the page knows, its own copies (Decision 0217, item 1)."""
    from . import explore

    known = sorted(n for n, f in _read_projects(home).items() if _is_project(Path(f)))
    name = args.get("?project")
    out: dict[str, Any] = {"projects": known, "project": None, "vendored": [],
                           "catalog": [row for _, row in _explore(explore.catalog_roots).values()]}
    if name in known:
        out["project"] = name
        try:
            out["vendored"] = [row for _, row in _explore(lambda: explore.vendored_roots(project_root(home, name))).values()]
        except UiError as e:  # the catalog stays available whatever is wrong with the project
            out["problem"] = e.message
    return out


class _Snapshots:
    """What the explorer has fetched from GitHub, made on first use and removed when the page closes (Decision 0222, item 4)."""

    def __init__(self) -> None:
        self._lock = threading.Lock()
        self._kept: Any = None

    def get(self) -> Any:
        from .explore_github import Snapshots

        with self._lock:
            if self._kept is None:
                self._kept = Snapshots()
            return self._kept

    def clear(self) -> None:
        with self._lock:
            kept, self._kept = self._kept, None
        if kept is not None:
            kept.clear()


SNAPSHOTS = _Snapshots()


def _recipes_github(_home: Path, body: dict[str, Any], _args: dict[str, str]) -> Any:
    """The recipe packages behind a GitHub link, at one commit; or, from a bookmark, the same commit again."""
    if body.get("commit") is not None:
        repo, commit, path = _text(body, "repo"), _text(body, "commit"), _text(body, "path", required=False)
        return _explore(lambda: SNAPSHOTS.get().reopen(repo, commit, path or ""))
    link = _text(body, "link")
    return _explore(lambda: SNAPSHOTS.get().open(link))


def _package(home: Path, args: dict[str, str]) -> tuple[Path, tuple[str, ...], dict[str, Any]]:
    """The folder of the package an address names, the links left out of it, and how to name its source; never a path
    on disk from the browser."""
    from . import explore

    kind, ref = args.get("?from"), args.get("?recipe", "")
    if kind == "github":
        return _explore(lambda: SNAPSHOTS.get().package(args.get("?repo", ""), args.get("?commit", ""), args.get("?path", "")))
    if kind == "catalog":
        roots, source = _explore(explore.catalog_roots), {"kind": kind, "label": "Baton's catalog"}
    elif kind == "project":
        name = args.get("?project", "")
        root = project_root(home, name)
        roots, source = _explore(lambda: explore.vendored_roots(root, ref)), {"kind": kind, "project": name, "label": f"used by {name}"}
    else:
        raise UiError(HTTPStatus.BAD_REQUEST, "explore.no_recipe", "That address does not name a recipe.")
    if ref not in roots:
        raise UiError(HTTPStatus.NOT_FOUND, "explore.no_recipe", f"{ref or 'That recipe'} is not in {'this project' if kind == 'project' else 'the catalog'} now. "
                      "It may have been replaced by another version.")
    folder, row = roots[ref]
    return folder, (), {**source, **({"problem": row["problem"]} if row.get("problem") else {})}


def _recipe_map(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    from . import explore

    folder, links, source = _package(home, args)
    return {"source": source, **_explore(lambda: explore.open_package(folder, links))}


def _recipe_route(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    """What would run at the ratings chosen: every other query field that starts ``rate.`` names an axis."""
    from . import explore

    folder, _, _ = _package(home, args)
    chosen = {k[len("?rate."):]: v for k, v in args.items() if k.startswith("?rate.")}
    return _explore(lambda: explore.route(folder, chosen))


def _recipe_file(home: Path, _body: dict[str, Any], args: dict[str, str]) -> Any:
    """One file of the open package as text, by its name in the package's own list. ``sha256`` is the package the map
    was drawn from: a package that changed since is refused, so a map never shows another version's file."""
    from . import explore

    folder, links, _ = _package(home, args)
    if args.get("?sha256") and _explore(lambda: explore.open_package(folder, links))["sha256"] != args["?sha256"]:
        raise UiError(HTTPStatus.CONFLICT, "explore.changed", "This recipe's files changed since you opened it. Open it again to see it as it is now.")
    return _explore(lambda: explore.read_file(folder, args.get("?file", ""), links))


ROUTES: dict[tuple[str, str], Route] = {
    ("GET", "/api/state"): _state,
    ("POST", "/api/accounts"): _connect,
    ("POST", "/api/accounts/<name>/key"): _replace_key,
    ("DELETE", "/api/accounts/<name>"): _disconnect,
    ("GET", "/api/preferences"): _get_prefs,
    ("PUT", "/api/preferences"): _put_prefs,
    ("POST", "/api/models/<profile>/enabled"): _set_enabled,
    ("PUT", "/api/assessment"): _put_assessment,
    ("POST", "/api/models/<profile>/standing"): _set_standing,
    ("POST", "/api/models/check"): _check,
    ("POST", "/api/models/assess"): _assess,
    ("POST", "/api/models/<profile>/verify"): _verify,
    ("POST", "/api/quit"): _quit,
    ("GET", "/api/manual/tree"): _manual_tree,
    ("GET", "/api/manual/search"): _manual_search,
    ("GET", "/api/manual/context"): _manual_context,
    ("GET", "/api/manual/topic/<id>"): _manual_topic,
    ("GET", "/api/projects"): _projects,
    ("GET", "/api/p/<name>/interactions"): _requests,
    ("GET", "/api/p/<name>/interactions/<id>"): _request,
    ("GET", "/api/p/<name>/interactions/<id>/context/<item>"): _context_item,
    ("GET", "/api/p/<name>/interactions/<id>/context/<item>/raw"): _context_raw,
    ("POST", UPLOAD_ROUTE): _upload,
    ("POST", "/api/p/<name>/interactions/<id>/answer"): _answer,
    ("POST", "/api/p/<name>/interactions/<id>/draft"): _draft,
    ("GET", "/api/recipes"): _recipes,
    ("GET", "/api/recipes/map"): _recipe_map,
    ("POST", "/api/recipes/github"): _recipes_github,
    ("GET", "/api/recipes/route"): _recipe_route,
    ("GET", "/api/recipes/file"): _recipe_file,
}


# --------------------------------------------------------------------------
# The server
# --------------------------------------------------------------------------


@dataclass
class Launch:
    url: str
    port: int
    token: str


def merge_timeout(current: float | None, requested: float | None) -> tuple[float, bool | None]:
    """The idle timeout a launch ends up with, and whether the requested one was honored.

    ``current`` is the running page's timeout (0 = none; None = no page running); ``requested`` is the launch's
    (None = not given; 0 = none). A launch can only extend a running page's timeout, never shorten it.
    Returns ``(effective, honored)``; ``honored`` is None when none was requested.
    """
    if requested is None:
        return (current or 0.0), None
    if current is None:
        return requested, True
    if current == 0:
        return 0.0, False if requested > 0 else True
    if requested == 0 or requested > current:
        return requested, True
    return current, False


def timeout_note(effective: float, honored: bool | None) -> str | None:
    if honored is False:
        return ("The page already running would stay up " + ("with no timeout" if effective == 0 else f"for {effective / 60:.0f} minutes without use")
                + ", so the timeout you asked for was not applied; a launch can only extend a timeout, never shorten it.")
    return None


def persistent_token(home: Path) -> str:
    """The page's token, kept in a private file so a bookmark and the browser's cookie survive a restart."""
    path = Path(home) / TOKEN_FILE
    try:
        tok = path.read_text(encoding="utf-8").strip()
        if len(tok) >= 32:
            return tok
    except OSError:  # expected: first launch, no token yet
        pass
    tok = secrets.token_urlsafe(32)
    path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(tok)
    return tok


class Server:
    """One launch: a token, a loopback socket and an idle clock."""

    def __init__(self, home: Path, *, port: int = 0, idle_timeout: float = DEFAULT_IDLE, assets: Path | None = None,
                 routes: dict[tuple[str, str], Route] | None = None) -> None:
        self.home = Path(home)
        self.token = persistent_token(self.home)
        self.idle_timeout = idle_timeout
        self.assets = assets if assets is not None else assets_dir()
        self.routes = routes if routes is not None else ROUTES
        self.last_request = time.monotonic()
        self._lock = threading.Lock()
        self.httpd = http.server.ThreadingHTTPServer(("127.0.0.1", port), self._handler())
        self.httpd.daemon_threads = True
        self.port = self.httpd.server_address[1]
        self.launch = Launch(url=f"http://127.0.0.1:{self.port}/?t={self.token}", port=self.port, token=self.token)

    # -- lifecycle ---------------------------------------------------------

    def touch(self) -> None:
        with self._lock:
            self.last_request = time.monotonic()

    def idle_for(self) -> float:
        with self._lock:
            return time.monotonic() - self.last_request

    def serve(self, *, announce: Callable[[Launch], None] | None = None) -> str:
        """Serve until the owner quits or the idle timeout passes; return which. Leaves nothing behind."""
        why = {"v": "quit"}
        stop = threading.Event()

        def watch() -> None:
            while not stop.wait(min(0.2, max(self.idle_timeout / 4, 0.02)) if self.idle_timeout > 0 else 0.5):
                self._refresh_timeout()
                if self.idle_timeout > 0 and self.idle_for() >= self.idle_timeout:
                    why["v"] = "idle"
                    self.httpd.shutdown()
                    return

        # `baton ui` again (or --stop) ends this process with SIGTERM: close in order, so private copies are removed.
        before = None
        if threading.current_thread() is threading.main_thread():
            before = signal.signal(signal.SIGTERM, lambda *_: self.quit())
        self.write_registration()
        t = threading.Thread(target=watch, daemon=True)
        t.start()
        try:
            if announce:
                announce(self.launch)
            self.httpd.serve_forever(poll_interval=0.1)
        finally:
            stop.set()
            self.httpd.server_close()
            self.remove_registration()
            UPLOADS.clear()
            SNAPSHOTS.clear()
            if before is not None:
                signal.signal(signal.SIGTERM, before)
        return why["v"]

    def quit(self) -> None:
        threading.Thread(target=self.httpd.shutdown, daemon=True).start()

    def _refresh_timeout(self) -> None:
        """A later launch may have extended the timeout: it says so in ``ui.json``."""
        try:
            doc = json.loads((self.home / UI_FILE).read_text(encoding="utf-8"))
            if doc.get("pid") == os.getpid() and isinstance(doc.get("idle_timeout"), (int, float)):
                self.idle_timeout = float(doc["idle_timeout"])
        except (OSError, ValueError):  # expected: the file is being rewritten; the next tick reads it
            pass

    def write_registration(self) -> None:
        path = self.home / UI_FILE
        self.home.mkdir(parents=True, exist_ok=True)
        body = json.dumps({"url": self.launch.url, "port": self.port, "pid": os.getpid(), "started": time.time(), "idle_timeout": self.idle_timeout})
        fd = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
        with os.fdopen(fd, "w", encoding="utf-8") as f:
            f.write(body)

    def remove_registration(self) -> None:
        try:
            doc = json.loads((self.home / UI_FILE).read_text(encoding="utf-8"))
            if doc.get("pid") == os.getpid():
                (self.home / UI_FILE).unlink()
        except (OSError, ValueError):  # expected: already gone or unreadable: nothing of ours to remove
            pass

    # -- requests ----------------------------------------------------------

    def _handler(self) -> type[http.server.BaseHTTPRequestHandler]:
        server = self

        class Handler(http.server.BaseHTTPRequestHandler):
            server_version = "baton-ui"
            sys_version = ""

            def log_message(self, *a: Any) -> None:  # request lines and bodies are never logged (a key may be in one)
                return

            def _send(self, status: int, body: bytes, ctype: str, extra: dict[str, str] | None = None) -> None:
                self.send_response(status)
                self.send_header("Content-Type", ctype)
                self.send_header("Content-Length", str(len(body)))
                self.send_header("Cache-Control", "no-store")
                self.send_header("X-Content-Type-Options", "nosniff")
                self.send_header("X-Frame-Options", "DENY")
                self.send_header("Referrer-Policy", "no-referrer")
                self.send_header("Content-Security-Policy", "default-src 'self'; frame-ancestors 'none'")
                for k, v in (extra or {}).items():
                    self.send_header(k, v)
                self.end_headers()
                self.wfile.write(body)

            def _json(self, status: int, payload: Any, extra: dict[str, str] | None = None) -> None:
                self._send(status, json.dumps(payload, ensure_ascii=False, default=str).encode("utf-8"), "application/json", extra)

            def _refuse(self, status: int, code: str, message: str, problems: list[dict[str, str]] | None = None) -> None:
                self._json(status, {"ok": False, "error": code, "message": message, **({"problems": problems} if problems else {})})

            def _allowed_hosts(self) -> set[str]:
                return {f"127.0.0.1:{server.port}", f"localhost:{server.port}"}

            def _token_ok(self) -> bool:
                cookie = ""
                for part in (self.headers.get("Cookie") or "").split(";"):
                    k, _, v = part.strip().partition("=")
                    if k == COOKIE:
                        cookie = v
                given = self.headers.get("X-Baton-Token") or cookie
                return bool(given) and secrets.compare_digest(given.encode(), server.token.encode())

            def _handle(self, method: str) -> None:
                if (self.headers.get("Host") or "").lower() not in self._allowed_hosts():
                    return self._refuse(HTTPStatus.FORBIDDEN, "ui.host", "This page only answers on its own local address.")
                origin = self.headers.get("Origin")
                if origin is not None and origin.lower() not in {f"http://{h}" for h in self._allowed_hosts()}:
                    return self._refuse(HTTPStatus.FORBIDDEN, "ui.origin", "Requests from other pages are refused.")
                if method == "OPTIONS":
                    return self._refuse(HTTPStatus.METHOD_NOT_ALLOWED, "ui.method", "No cross-origin access.")
                url = urlsplit(self.path)
                query = parse_qs(url.query)
                if method == "GET" and (url.path == "/" or _is_page(url.path)) and "t" in query:
                    if not secrets.compare_digest(query["t"][0].encode(), server.token.encode()):
                        return self._refuse(HTTPStatus.UNAUTHORIZED, "ui.token", "That link is not valid. Start the page again.")
                    server.touch()
                    return self._send(HTTPStatus.FOUND, b"", "text/plain", {
                        "Location": url.path, "Set-Cookie": f"{COOKIE}={server.token}; HttpOnly; SameSite=Strict; Path=/; Max-Age=31536000"})
                if not self._token_ok():
                    return self._refuse(HTTPStatus.UNAUTHORIZED, "ui.token", "Open the page with the link Baton gave you.")
                server.touch()
                if method != "GET":
                    ctype = self.headers.get("Content-Type") or ""
                    upload = method == "POST" and _match(UPLOAD_ROUTE, url.path) is not None
                    if self.headers.get("X-Baton-UI") != "1" or ("application/octet-stream" if upload else "application/json") not in ctype:
                        return self._refuse(HTTPStatus.BAD_REQUEST, "ui.header", "Changes must come from the page itself.")
                if method == "GET" and url.path in STATIC:
                    return self._static(url.path)
                if method == "GET" and _is_page(url.path):
                    return self._static("/")
                return self._route(method, url.path, query)

            def _static(self, path: str) -> None:
                name, ctype = STATIC[path]
                if server.assets is None or not (server.assets / name).is_file():
                    return self._refuse(HTTPStatus.NOT_FOUND, "ui.no_front_end", "This install has no page files; the API still works.")
                self._send(HTTPStatus.OK, (server.assets / name).read_bytes(), ctype)

            def _route(self, method: str, path: str, query: dict[str, list[str]]) -> None:
                route, args = None, {}
                for (m, pattern), fn in server.routes.items():
                    if m != method:
                        continue
                    got = _match(pattern, path)
                    if got is not None:
                        route, args = fn, {**got, **{"?" + k: v[0] for k, v in query.items() if v}}
                        break
                if route is None:
                    return self._refuse(HTTPStatus.NOT_FOUND, "ui.not_found", "No such page action.")
                body: dict[str, Any] = {}
                if route is _upload and method == "POST":
                    n = int(self.headers.get("Content-Length") or 0)
                    if n <= 0 or n > MAX_UPLOAD:
                        self.close_connection = True
                        if n <= 0:
                            return self._refuse(HTTPStatus.BAD_REQUEST, "ui.upload", "The file is empty.")
                        return self._refuse(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "ui.too_large", f"A file may be at most {MAX_UPLOAD >> 20} MiB.")
                    body = {"stream": self.rfile, "length": n, "filename": self.headers.get("X-Baton-Filename") or ""}
                elif method != "GET":
                    n = int(self.headers.get("Content-Length") or 0)
                    if n > MAX_BODY:
                        return self._refuse(HTTPStatus.REQUEST_ENTITY_TOO_LARGE, "ui.too_large", "That request is too large.")
                    try:
                        body = json.loads(self.rfile.read(n) or b"{}")
                        if not isinstance(body, dict):
                            raise ValueError
                    except ValueError:
                        return self._refuse(HTTPStatus.BAD_REQUEST, "ui.body", "The request body must be a JSON object.")
                try:
                    out = route(server.home, body, args)
                except _Quit:
                    self._json(HTTPStatus.OK, {"ok": True, "quit": True})
                    return server.quit()
                except UiError as e:
                    return self._refuse(e.status, e.code, e.message, e.problems)
                except Exception as e:  # noqa: BLE001 - a bug in a route must not reveal request contents or stop the page
                    diag.note("ui.route_failed", "ui:_route", error=type(e).__name__, route=f"{method} {path}")
                    return self._refuse(HTTPStatus.INTERNAL_SERVER_ERROR, "ui.failed", "Something went wrong; see `baton diag`.")
                if isinstance(out, Raw):
                    return self._send(HTTPStatus.OK, out.body, out.ctype, out.extra)
                self._json(HTTPStatus.OK, out)

            def do_GET(self) -> None:  # noqa: N802
                self._handle("GET")

            def do_POST(self) -> None:  # noqa: N802
                self._handle("POST")

            def do_PUT(self) -> None:  # noqa: N802
                self._handle("PUT")

            def do_DELETE(self) -> None:  # noqa: N802
                self._handle("DELETE")

            def do_OPTIONS(self) -> None:  # noqa: N802
                self._handle("OPTIONS")

        return Handler


def _is_page(path: str) -> bool:
    """A path the one page shell serves (its script reads the path): the manual reader, the recipe explorer, a project's
    request pages."""
    if path == RECIPE_PAGE or path == MANUAL_PAGES or path.startswith(MANUAL_PAGES + "/"):
        return True
    return _match("/p/<name>/requests", path) is not None or _match("/p/<name>/requests/<id>", path) is not None


def _match(pattern: str, path: str) -> dict[str, str] | None:
    """``/api/accounts/<name>/key`` against a path: the ``<x>`` segments are captured."""
    a, b = pattern.strip("/").split("/"), path.strip("/").split("/")
    if len(a) != len(b):
        return None
    out: dict[str, str] = {}
    for p, s in zip(a, b):
        if p.startswith("<") and p.endswith(">"):
            if not s:
                return None
            out[p[1:-1]] = s
        elif p != s:
            return None
    return out


# --------------------------------------------------------------------------
# Starting it: in the foreground (the CLI) or detached (the Director's action)
# --------------------------------------------------------------------------


def running(home: Path) -> dict[str, Any] | None:
    """The page this machine is already serving, from ``ui.json``, if its process is alive."""
    from .supervisor import pid_alive

    try:
        doc = json.loads((Path(home) / UI_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # expected: no page is running
        return None
    return doc if isinstance(doc, dict) and pid_alive(doc.get("pid")) else None


def open_browser(url: str) -> bool:
    """Open the owner's browser; under WSL ask the Windows side to (its browser is the owner's)."""
    import platform
    import shutil
    import webbrowser

    if "microsoft" in platform.uname().release.lower() and os.name == "posix":
        # explorer.exe is not tried: given a link it can open a File Explorer window instead of the default browser.
        for exe in ("wslview", "powershell.exe", "cmd.exe"):
            found = shutil.which(exe)
            if found:
                argv = {"wslview": [found, url],
                        "powershell.exe": [found, "-NoProfile", "-Command", f"Start-Process '{url}'"]}.get(
                    exe, [found, "/c", "start", "", url.replace("&", "^&")])
                try:
                    subprocess.run(argv, capture_output=True, timeout=15, check=False)
                    return True
                except (OSError, subprocess.SubprocessError):  # expected: try the next opener
                    continue
    try:
        return bool(webbrowser.open(url))
    except webbrowser.Error:  # expected: no browser here; the owner gets the link in words
        return False


def stop(home: Path) -> dict[str, Any]:
    """Close the page this machine is serving (``baton ui --stop``): ends its process and clears ``ui.json``."""
    live = running(home)
    if not live:
        return {"stopped": False, "reason": "no setup page is running"}
    try:
        os.kill(int(live["pid"]), signal.SIGTERM)
    except OSError:  # expected: it ended on its own between the check and the signal
        pass
    try:
        (Path(home) / UI_FILE).unlink()
    except OSError:  # expected: the page already removed its own file
        pass
    return {"stopped": True, "pid": live["pid"]}


def replace_running(home: Path, wait: float = 10.0) -> dict[str, Any] | None:
    """Close the page already running, if any, and wait for it to let go of its port; returns what it was."""
    from .supervisor import pid_alive

    live = running(home)
    if not live:
        return None
    stop(home)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline and pid_alive(live.get("pid")):
        time.sleep(0.1)
    return live


def extend_running(home: Path, live: dict[str, Any], timeout: float) -> None:
    """Tell the running page its new (longer) timeout."""
    doc = {**live, "idle_timeout": timeout}
    path = Path(home) / UI_FILE
    tmp = path.with_name(UI_FILE + ".tmp")
    fd = os.open(tmp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as f:
        f.write(json.dumps(doc))
    os.replace(tmp, path)


def start_detached(home: Path, *, idle_timeout: float | None = None, restart: bool = False, wait: float = 15.0, port: int = DEFAULT_PORT) -> dict[str, Any]:
    """Start the page detached, or find the running one; returns its URL (§13.9).

    ``idle_timeout`` None / 0 means no timeout. With ``restart`` a running page is closed and started again (the owner's
    ``baton ui``); without it the running page is kept (the Director's ``ui``). Either way a timeout can only be extended.
    """
    from .supervisor import _detached

    home = Path(home)
    live = running(home)
    cur = None if live is None else float(live.get("idle_timeout") or 0)
    effective, honored = merge_timeout(cur, idle_timeout)
    note = timeout_note(effective, honored)
    if live and not restart:
        if honored:
            extend_running(home, live, effective)
        return {"url": live["url"], "pid": live["pid"], "started": False, "idle_timeout": effective or None,
                "timeout_honored": honored, **({"note": note} if note else {})}
    if live:
        replace_running(home)
    argv = [sys.executable, "-m", "baton", "ui", "--no-open", "--idle-timeout", str(effective), "--port", str(port)]
    env = {**os.environ, "BATON_HOME": str(home)}
    proc = _detached(argv, stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, env=env)
    deadline = time.monotonic() + wait
    while time.monotonic() < deadline:
        now = running(home)
        if now:
            return {"url": now["url"], "pid": now["pid"], "started": True, "idle_timeout": effective or None,
                    "timeout_honored": honored, **({"note": note} if note else {})}
        if proc.poll() is not None:
            break
        time.sleep(0.1)
    raise RuntimeError("the setup page did not start; run `baton ui` in a terminal to see why")
