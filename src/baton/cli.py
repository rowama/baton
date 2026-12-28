"""The ``baton`` command line (§13.1).

Every command takes ``--json`` for machine-readable output. Exit codes
(§13.1): 0 ok, 1 problem, 2 usage, 3 lease held elsewhere, 4 finished and the
owner is needed now (a success path, not a failure). ``BATON_OWNER_EXIT=0``
makes that case exit 0 instead, ``needs_owner: true`` still in the JSON, for
harnesses that treat any non-zero exit as failure (decision 0057).

Global options (or environment): ``--project`` / ``BATON_PROJECT`` (default:
the nearest directory with ``.baton/project.yaml``), ``--director`` /
``BATON_DIRECTOR`` (the identity leases are held under; default
``<user>@<host>``). Machine-local files are read from ``BATON_HOME``
(default ``~/.baton``).
"""

from __future__ import annotations

import json
import os
import re
import sys
from pathlib import Path
from typing import Annotated, Any, Callable, Optional

import typer

from . import __version__, engine
from .locks import LeaseHeld
from .packet import EngineError, HandoffError
from .recipe import RecipeError, render_plan
from .store import StoreError

EXIT_OK, EXIT_PROBLEM, EXIT_USAGE, EXIT_LEASE, EXIT_OWNER = 0, 1, 2, 3, 4
OWNER_EXIT_VAR = "BATON_OWNER_EXIT"

app = typer.Typer(add_completion=False, no_args_is_help=True, help="Baton process runtime.")

JsonOpt = Annotated[bool, typer.Option("--json", help="Machine-readable output.")]
WaitOpt = Annotated[bool, typer.Option("--wait", help="Block until the worker finishes and its result is recorded.")]


class _Opts:
    project: Optional[Path] = None
    director: Optional[str] = None


_opts = _Opts()


def _thinks(e: dict) -> str:
    """The reasoning level this worker would get, for an eligibility line (§8.4)."""
    level = e.get("reasoning")
    if not level:
        return ""
    return f"; reasoning: {level['passed'] or 'its own'}" + (f" ({level['why']})" if level.get("why") else "")


def _route(e: dict) -> str:
    """``adapter, creator[, model_id][ via provider]`` for an eligibility line (§8.4)."""
    out = f"{e['adapter']}, {e.get('creator', e.get('vendor'))}"
    if e.get("model_id"):
        out += f", {e['model_id']}"
    if e.get("provider"):
        out += f" via {e['provider']}"
    return out


def _version(value: bool) -> None:
    if value:
        typer.echo(__version__)
        raise typer.Exit()


@app.callback()
def _root(
    version: Annotated[
        Optional[bool], typer.Option("--version", callback=_version, is_eager=True, help="Print the runtime version.")
    ] = None,
    project: Annotated[Optional[Path], typer.Option("--project", envvar="BATON_PROJECT", help="Project root.")] = None,
    director: Annotated[Optional[str], typer.Option("--director", envvar="BATON_DIRECTOR", help="Director identity for leases.")] = None,
) -> None:
    _opts.project = project
    _opts.director = director


# ---------------------------------------------------------------------------
# Output and errors
# ---------------------------------------------------------------------------


def _emit(payload: dict, as_json: bool, text: str) -> None:
    if as_json:
        typer.echo(json.dumps(payload, indent=2, ensure_ascii=False))
    elif text:
        typer.echo(text, nl=not text.endswith("\n"))


def _fail(as_json: bool, code: int, error: str, message: str, **extra: Any) -> None:
    _emit({"ok": False, "error": error, "message": message, **extra}, as_json, "")
    if not as_json:
        typer.echo(f"ERROR: {message}", err=True)
    raise typer.Exit(code)


def _api() -> engine.Api:
    return engine.Api.open(_opts.project, director_id=_opts.director)


def error_payload(e: BaseException) -> tuple[int, dict[str, Any]] | None:
    """(exit code, error payload) for a refusal any interface reports the same way; None for a bug."""
    if isinstance(e, LeaseHeld):
        extra: dict[str, Any] = {"lease": e.lease.__dict__}
        if getattr(e, "status", None):
            extra["status"] = e.status  # type: ignore[attr-defined]
        return EXIT_LEASE, {"error": e.code, "message": str(e), **extra}
    if isinstance(e, engine.IntegrityError):
        return EXIT_PROBLEM, {"error": e.code, "message": str(e), "issues": [i.model_dump() for i in e.issues]}
    if isinstance(e, HandoffError):
        missing = [{"name": n, "from": r, "reason": why} for n, r, why in e.missing]
        return EXIT_PROBLEM, {"error": "handoff.missing_inputs", "message": str(e), "missing": missing}
    if isinstance(e, EngineError):
        return EXIT_PROBLEM, {"error": e.code, "message": str(e)}
    if isinstance(e, RecipeError):
        return EXIT_PROBLEM, {"error": "recipe.invalid", "message": str(e), "issues": [i.model_dump() for i in e.issues]}
    if isinstance(e, StoreError):
        return EXIT_PROBLEM, {"error": "store.error", "message": str(e), "issues": [i.model_dump() for i in e.issues]}
    return None


def _owner_exit() -> int:
    """The exit code for "finished, the owner is needed": 4, or 0 under ``BATON_OWNER_EXIT=0`` (decision 0057)."""
    raw = os.environ.get(OWNER_EXIT_VAR, "").strip()
    if raw in ("", "4"):
        return EXIT_OWNER
    if raw == "0":
        return EXIT_OK
    raise ValueError(f"{OWNER_EXIT_VAR} must be 0 or 4, got {raw!r}")


def _call(as_json: bool, fn: Callable[[], Any]) -> Any:
    """Run an API call, mapping refusals to exit codes. A bad ``BATON_OWNER_EXIT`` is refused before any work."""
    try:
        _owner_exit()
    except ValueError as e:
        _fail(as_json, EXIT_USAGE, "usage.owner_exit", str(e))
    try:
        return fn()
    except (LeaseHeld, EngineError, HandoffError, RecipeError, StoreError) as e:
        mapped = error_payload(e)
        assert mapped is not None
        code, payload = mapped
        if not as_json and isinstance(e, engine.IntegrityError):
            for i in e.issues:
                typer.echo(f"ERROR {i.where}: {i.message}", err=True)
        _fail(as_json, code, payload.pop("error"), payload.pop("message"), **payload)


def _checkpoint_note(payload: dict) -> None:
    cp = payload.get("checkpoint")
    if cp and not cp["committed"] and cp["reason"] not in ("nothing to commit", "checkpoint commits are off in project.yaml"):
        typer.echo(f"WARNING: checkpoint not committed: {cp['reason']}", err=True)


def _read_answers(p: Path, as_json: bool) -> Any:
    try:
        return json.loads(p.read_text(encoding="utf-8-sig"))
    except (OSError, ValueError) as e:
        _fail(as_json, EXIT_USAGE, "answers.unreadable", f"cannot read answers file {p}: {e}")


def _names(opts: list) -> list[str]:
    out = []
    for o in opts:
        out.append(o.get("command") or o["decision"] if isinstance(o, dict) else str(o))
        if isinstance(o, dict) and o.get("harder"):
            out.append(f"{o['decision']} --harder")
    return out


def _pending_lines(payload: dict) -> list[str]:
    lines = []
    for p in payload.get("pending_decisions") or []:
        if p["kind"] == "gate":
            cases = f" ({len(p['cases'])} cases, answered one by one with --answers)" if p.get("cases") else ""
            lines.append(f"Owner decision owed on {p['ref']} (attempt {p['attempt']}): {p['prompt']}{cases}  [{' | '.join(_names(p['options']))}]")
        elif p["kind"] == "correction_limit":  # a declared correction used up (§8.5)
            why = "; ".join(p.get("reasons") or [])
            lines.append(f"Owner decision owed on {p['ref']}: {p['subject']} would go back to {p['to']}, but {why}  [{' | '.join(_names(p['options']))}]")
        elif p["kind"] == "baseline":
            lines.append(f"Owner decision owed: {p['prompt']}  [{p['options'][0].get('command') or p['options'][0]['decision']}]")
        elif p["kind"] == "skip_notice":
            lines.append(f"Owner notice {p['ref']}: {p['prompt']}  [acknowledge]")
        elif p["kind"] in ("publish_conflict", "drift", "locked_change", "bundle_edited"):
            lines.append(f"Owner decision owed on {p['ref']}: {p['prompt']}  [{' | '.join(_names(p['options']))}]")
        else:
            why = "; ".join(p.get("reasons") or [f"{q['id']}: {q['ask']}" for q in p.get("questions") or []]) or p.get("reason") or ""
            inc = f" (waits on platform incident {p['incident']})" if p.get("incident") else ""
            lines.append(f"Escalated {p['ref']} ({p.get('reason')}){inc}: {why}  [{' | '.join(_names(p['options']))}]")
    return lines


def _done(payload: dict, as_json: bool, text: str, code: int | None = None) -> None:
    _emit({"ok": True, **payload}, as_json, text)
    if not as_json:
        _checkpoint_note(payload)
    if code is None:
        try:
            code = _owner_exit() if payload.get("needs_owner") else EXIT_OK
        except ValueError:  # expected: the comment says it: a command without an owner-exit option keeps the default (_call refused it before any work; a command without one keeps the default)
            code = EXIT_OWNER
    raise typer.Exit(code)


# ---------------------------------------------------------------------------
# Setup and recipes
# ---------------------------------------------------------------------------


@app.command()
def init(
    path: Annotated[Path, typer.Argument(help="Project root (default: current directory).")] = Path("."),
    bare: Annotated[bool, typer.Option("--bare", help="Vendor no starter recipes (fit-check is vendored by default).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Create .baton/ with defaults in a project (and the starter recipes, unless --bare). Existing files are kept."""
    out = _call(as_json, lambda: engine.Api.init(path, bare=bare))
    lines = [f"Initialized Baton in {out['root']}"] + [f"  created {c}" for c in out["created"]] + [f"  note: {n}" for n in out["notes"]]
    _done(out, as_json, "\n".join(lines))


@app.command()
def detect(as_json: JsonOpt = False) -> None:
    """The project's situation, each active run's situation and machine readiness. One line when healthy."""
    from .adopt import detect as run_detect

    out = _call(as_json, lambda: run_detect(_opts.project, director=_director()))
    lines = [out["line"]] if out["ok"] else [f"PROBLEM {p}" for p in out["problems"]]
    lines += _blocking_lines(out)
    lines += [f"WARNING {w}" for w in out["warnings"]]
    _emit(out, as_json, "\n".join(lines))
    raise typer.Exit(EXIT_OK if out["ok"] else EXIT_PROBLEM)


def _blocking_lines(out: dict) -> list[str]:
    """A blocking problem's owner message and options (material for the Director, §13.8)."""
    b = out.get("blocking")
    if not b:
        return []
    return ["", b["message"], "", "Options: " + " | ".join(o["label"] for o in b["options"])]


def _director() -> Any:
    from .locks import Director

    return Director.current(_opts.director)


def _adoption_text(out: dict) -> str:
    if out.get("state") == "recipe_needed":
        return "\n".join(["Adoption needs a recipe; nothing was started.", *[f"  {i}. {t}" for i, t in enumerate(out["steps"], 1)], f"Next: {out['next']}"])
    lines = [f"Adoption {out['adoption']} of {out['recipe']}" + (f" (crosswalk {out['crosswalk']})" if out.get("crosswalk") else "") + f": {out['state']}"]
    lines.append(f"  research: {out['research']}")
    for key, r in out["runs"].items():
        lines.append(f"  {key}: run {r['run_id']} ({r['title']}), triage {r['triage'] or '-'}")
    for g in out.get("gaps") or []:
        lines.append(f"  gap: {g}")
    if out.get("baseline"):
        lines.append(f"  baseline proposal: {out['baseline']}")
    lines.append(f"Next: {out['next']}")
    return "\n".join(lines)


@app.command()
def adopt(
    recipe: Annotated[Optional[str], typer.Argument(help="Recipe ref (vendored) or recipe directory (vendored first). Without one, nothing starts and the steps to find or build it are shown.")] = None,
    crosswalk: Annotated[Optional[str], typer.Option("--crosswalk", help="A crosswalk shipped with the recipe (by name) or a crosswalk file.")] = None,
    scope: Annotated[Optional[list[str]], typer.Option("--scope", help="Limit research to this path (repeatable).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Adopt this project: start the adoption run (research, then triage per work item, then one baseline decision), or show its progress."""
    from .project import find_root

    root = _opts.project or Path.cwd()
    try:
        find_root(root)
    except EngineError:
        engine.Api.init(root, agents_md=False)  # adoption starts with init when .baton/ is missing (§11.1); the baseline proposes AGENTS.md
    out = _call(as_json, lambda: _api().adopt(recipe, crosswalk=crosswalk, scope=scope or None))
    _done(out, as_json, _adoption_text(out))


def _frame_text(out: dict) -> str:
    if not out["framing"]:  # the project's list has to be settled first
        unsettled = out["list"]
        return "\n".join(["Framing not started: the project's list is not settled.", *_edit_lines(unsettled.get("edited") or {}),
                          *("  can't use the file: " + p for p in unsettled.get("problems") or []), *_waiting_item_lines(unsettled), f"  next: {out['next']}"])
    lines = [f"Framing {out['framing']}: {out['state']}" + (" (started)" if out.get("started") else "")]
    if out.get("goal"):
        lines.append(f"  goal: {out['goal']}")
    if plan := out.get("proposed_plan"):
        lines.append(f"  proposed plan: {plan['path']}" + (f" not written: {plan['not_written']}" if plan.get("not_written") else ""))
    for p in out.get("parts") or []:
        prop = p.get("proposal") or {}
        how = prop.get("recipe") or ("fit-check" if "fit_check" in prop else "?")
        lines.append(f"  part {p['id']}: {p['label']} [{p.get('kind') or 'unclear'}; {how}]" + (f" produces {p['produces']}" if p.get("produces") else "") + (f" covers {', '.join(p['ideas'])}" if p.get("ideas") else ""))
    for what, name in (("requirements", "a must"), ("unplaced", "in no part")):
        lines += [f"  {name}: {i['id']} {i['item']} ({i['why']})" for i in (out.get("ideas") or {}).get(what) or []]
    for r in out.get("runs") or []:
        lines.append(f"  started {r['run']} ({r['recipe']}) for {r['part']}")
    for g in out.get("gaps") or []:
        lines.append(f"  gap {g['part']}: {g['reason']}")
    lines.append(f"  next: {out['next']}")
    return "\n".join(lines)


@app.command()
def frame(
    note: Annotated[Optional[str], typer.Option("--note", help="The owner's goal, in their own words (recorded verbatim).")] = None,
    list_as_accepted: Annotated[bool, typer.Option("--list-as-accepted", help="Go on with the project's list as last accepted, when the owner said so: without their unconfirmed edits or items still waiting to be written.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Frame a goal into pieces of work the owner chooses from: start the framing run, or show the one awaiting its decision."""
    out = _call(as_json, lambda: _api().frame(note or "", list_as_accepted=list_as_accepted))
    _done(out, as_json, _frame_text(out))


@app.command("establish-baseline")
def establish_baseline(
    adoption: Annotated[str, typer.Argument(help="The adoption run id.")],
    note: Annotated[str, typer.Option("--note", help="The owner's decision, in their words (recorded verbatim).")],
    as_json: JsonOpt = False,
) -> None:
    """Apply the reviewed baseline: the owner's one adoption decision."""
    out = _call(as_json, lambda: _api().establish_baseline(adoption, note))
    lines = [f"Baseline of {adoption} established ({out['decision_id']})."]
    for key, r in out["runs"].items():
        lines.append(f"  {key}: run {r['run_id']} {r['state']}" + (f"; ready: {', '.join(r['ready'])}" if r["ready"] else ""))
    _done(out, as_json, "\n".join(lines))


def _flag_text(f: dict) -> str:
    if f["code"] == "program":
        return (f"{'changed ' if f.get('changed') else ''}program {f['program']!r}: {f['does']} It needs {f['needs']}; it {f['touches']}.")
    if f["code"] == "signature_changed":
        return f"step id {f['step']!r} keeps its id but changes {', '.join(f['changed'])} (vs version {', '.join(map(str, f['versions']))})"
    return f"step id {f['step']!r} was retired in version {', '.join(map(str, f['retired_in']))} and is reused"


def _obligations_text(obl: dict) -> str:
    from .obligations import text as report_text

    return obl.get("text") or report_text(obl)


@app.command()
def vendor(
    recipe_dir: Annotated[Path, typer.Argument(help="Recipe package directory, or the id of a recipe shipped with Baton (needs --note).")],
    approved: Annotated[bool, typer.Option("--approved", help="The owner approved the flagged step-id changes, programs and changes to records bodies of work rely on.")] = False,
    note: Annotated[Optional[str], typer.Option("--note", help="With --approved, or a shipped recipe's id: the owner's words, recorded verbatim.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Vendor a recipe into .baton/recipes/ and pin it in baton.lock (changed or reused step ids, and new programs, need the owner: exit 4)."""
    out = _call(as_json, lambda: _api().vendor(recipe_dir, approved=approved, note=note))
    obl = out.get("obligations") or {}
    if out["needs_owner"]:
        text = "\n".join([out["message"], *(f"  - {_flag_text(f)}" for f in out["flags"])]
                         + ([_obligations_text(obl)] if obl.get("needs_decision") else []))
    elif out["changed"]:
        text = f"Vendored {out['recipe']} ({out['sha256'][:12]})" + (f"; owner decision {out['decision_id']}" if out.get("decision_id") else "")
        if obl.get("workstreams"):
            text += "\n" + _obligations_text(obl)
    else:
        text = f"{out['recipe']} is already vendored"
    _warn(out, as_json)
    _done(out, as_json, text)


@app.command()
def upgrade(
    to: Annotated[Optional[str], typer.Option("--to", help="Runtime version (default: the launcher's own).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Pin a runtime version in baton.lock and re-vendor the skills; nothing else changes (§14.3)."""
    out = _call(as_json, lambda: _api().upgrade(to))
    if not out["changed"]:
        text = f"Already on Baton {out['runtime']}"
    else:
        replaced = out["skills"]["replaced"] + out["skills"]["created"]
        text = f"Upgraded {out['previous']} -> {out['runtime']}" + (f"; skills re-vendored: {', '.join(replaced)}" if replaced else "")
    if out.get("message"):
        text += f"\nNOTE: {out['message']}"
    _done(out, as_json, text)


@app.command()
def migrate(
    dry_run: Annotated[bool, typer.Option("--dry-run", help="Show what would be migrated; change nothing.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Bring stored files in formats this runtime no longer reads directly to the current formats (§14.2)."""
    out = _call(as_json, lambda: _api().migrate(dry_run=dry_run))
    if not out["items"]:
        text = out.get("message", "nothing to migrate")
    else:
        verb = "Would migrate" if dry_run else "Migrated"
        text = "\n".join([f"{verb} {len(out['items'])} file(s):",
                           *(f"  - {i.get('log') or i.get('recipe') or i['path']}: {', '.join(i['from'])} -> {i['to']} ({i['path']})" for i in out["items"])])
    _done(out, as_json, text)


@app.command()
def recipes(as_json: JsonOpt = False) -> None:
    """List vendored recipes."""
    out = _call(as_json, lambda: _api().recipes())
    lines = [(f"{r['recipe']}  {r.get('description') or ''}" if r["ok"] else f"{r['recipe']}  ERROR: {r['error']}")
             + (f"  [retired: {r['retired']['replaced_by']} replaces it]" if r.get("retired") else "")
             + (f"  [project policy: for {', '.join(r['governs'])}]" if r.get("governs") else "") for r in out["recipes"]]
    lines += [f"Project policy: {g['work']} goes through {g['recipe']} (not vendored yet)" for g in out.get("governing") or []]
    _done(out, as_json, "\n".join(lines) or "No recipes vendored.", EXIT_OK if all(r["ok"] for r in out["recipes"]) else EXIT_PROBLEM)


@app.command()
def plan(
    recipe: Annotated[str, typer.Argument(help="Recipe directory, or a vendored recipe (id or id@version).")],
    level: Annotated[Optional[str], typer.Option(help="Show only this complexity level.")] = None,
    rating: Annotated[Optional[list[str]], typer.Option("--rating", help="For a recipe with axes: one axis=value per axis; prints the table for that combination.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Validate a recipe and print its step and gate table: per level, or for a recipe with axes, what each rating adds."""
    ratings = _parse_ratings(rating or [], as_json)
    try:
        result = (engine.plan(recipe, level=level, ratings=ratings) if Path(recipe).is_dir()
                  else _api().plan(recipe, level=level, ratings=ratings))
    except RecipeError as e:
        errors = [i for i in e.issues if i.severity == "error"]
        _emit({"ok": False, "issues": [i.model_dump() for i in e.issues]}, as_json, "".join(f"{i}\n" for i in errors))
        raise typer.Exit(EXIT_PROBLEM)
    except EngineError as e:
        _fail(as_json, EXIT_PROBLEM, e.code, str(e))
    except ValueError as e:
        _emit({"ok": False, "error": str(e)}, as_json, f"ERROR: {e}\n")
        raise typer.Exit(EXIT_USAGE)
    if not as_json:
        for w in result.warnings:
            typer.echo(str(w), err=True)
    _emit({"ok": True, "plan": result.model_dump(mode="json")}, as_json, render_plan(result))


# ---------------------------------------------------------------------------
# Runs
# ---------------------------------------------------------------------------


def _parse_ratings(raw: list[str], as_json: bool) -> dict[str, str] | None:
    out: dict[str, str] = {}
    for r in raw:
        axis, sep, value = r.partition("=")
        if not sep or not axis.strip() or not value.strip():
            _fail(as_json, EXIT_USAGE, "usage.rating", f"--rating takes axis=value, got {r!r}")
        out[axis.strip()] = value.strip()
    return out or None


def _parse_inputs(raw: str, as_json: bool) -> dict:
    try:
        text = Path(raw[1:]).read_text(encoding="utf-8-sig") if raw.startswith("@") else raw
        value = json.loads(text)
    except (OSError, json.JSONDecodeError) as e:
        _fail(as_json, EXIT_USAGE, "usage.inputs", f"--inputs must be JSON or @file.json: {e}")
    if not isinstance(value, dict):
        _fail(as_json, EXIT_USAGE, "usage.inputs", "--inputs must be a JSON object")
    return value


def _status_text(s: dict) -> str:
    bits = [f"{s['run_id']} {s['recipe']} {s['state']}" + (f" ({s['workstream']['name']})" if s.get("workstream") else "")]
    if s["ready"]:
        bits.append("ready: " + ", ".join(s["ready"]))
    if s["running"]:
        bits.append("running: " + ", ".join(f"{r['step_path']}#{r['attempt']} ({r['profile']})" for r in s["running"]))
    lease = s.get("lease")
    if lease and s["state"] == "active":
        who = "you" if lease["yours"] else lease["director_id"]
        bits.append(f"lease: {who} until {lease['expires_at']}" + (" (expired)" if lease["expired"] else ""))
    lines = [" · ".join(bits)]
    for d in s.get("drafts") or []:  # records handed on only once accepted (Decision 0238)
        lines.append(f"  handed on once accepted ({d['set']}): {d['text']}")
    for gid, g in (s.get("groups") or {}).items() if s["state"] != "completed" else ():  # quiet when done (§13.1)
        lines.append(f"  {gid}: {g['summary']}")
    for r in s["running"]:
        lines.append(f"  {r['step_path']}#{r['attempt']}: packet {r['packet']}; result goes in {r['result']}")
    for w in s.get("waiting") or []:
        lines.append("  " + _waiting_text(w))
    if s.get("waits_notice"):
        lines.append(f"  Note: {s['waits_notice']}")
    for q in s.get("queued") or []:
        lines.append(f"  {q['step_path']}: queued for the working tree (position {q['position']}, worker {q['worker']})")
    for st in s.get("stale") or []:
        how = "dispatch it to re-run, or the owner may `decide ... confirm`" if st["runnable"] else st.get("waiting", "")
        lines.append(f"  {st['step_path']}: stale ({st.get('cause')}{', revised ' + st['revised'] if st.get('revised') else ''}); {how}")
    for u in s.get("upstream_changes") or []:
        what = {"newer_version": f"has a newer version ({u['current_version']})", "edited": "was edited", "deleted": "was deleted"}[u["change"]]
        lines.append(f"  {u['role']}: {u['path']} {what} since version {u['bound_version']} was bound; this run keeps that version unless the owner rebinds")
    for lk in s.get("locks") or []:
        diff = f"; changed: {', '.join(lk['changed'])}" if lk.get("changed") else ""
        lines.append(f"  approved files locked by {lk['step_path']} (gate {lk['gate']}, decision {lk.get('decision_id') or '?'}): "
                     f"{lk['files']} file(s) matching {', '.join(lk['globs'])}, {lk['mode']}{diff}")
    for w in s.get("waiting_on_binding") or []:
        lines.append(f"  {w['step_path']}: waits for a project document for {w['role']} ({w['description']}); bind one with `bind`")
    for w in s.get("waiting_on_item") or []:
        lines.append(f"  {w['step_path']}: waits for the owner's answer about {', '.join(w['items'])}")
    if s.get("policy_outdated"):
        lines.append(f"  {s['policy_outdated']['message']}")
    if s.get("awaiting_baseline"):
        lines.append(f"  waiting for the baseline of adoption {s['adoption']['run']} (only triage runs until then)")
    lines += _pending_lines(s)
    lines += _policy_lines(s)
    return "\n".join(lines)


def _waiting_text(w: dict) -> str:
    """One waiting step in plain words: what it waits for, since when, until when, last checked (§8.7)."""
    checked = f"last checked {w['last_checked']}" if w.get("last_checked") else "not checked since it started waiting"
    failed = f"; {w['failed_checks']} failed check(s) in a row" if w.get("failed_checks") else ""
    since = f" since {w['since']}" if w.get("since") else ""
    return f"{w['step_path']}: waiting for \"{w['waits_for']}\"{since}, until {w['deadline']}; {checked}{failed}"


def _policy_lines(s: dict) -> list[str]:
    p, w = s.get("policy"), s.get("workstreams")
    return ([f"Project policy: {p['message']}; {p['next']}"] if p else []) + ([f"Bodies of work: {w['message']}; {w['next']}"] if w else [])


@app.command()
def overview(
    piece: Annotated[Optional[str], typer.Argument(help="One piece of work: its name, its id, <run>/<part>, or the run it started.")] = None,
    full: Annotated[bool, typer.Option("--full", help="Everything, with the reasons.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """The project's shape: the goal, its pieces and where each stands, what is decided, what is only proposed, and what is open."""
    out = _call(as_json, lambda: _api().overview(piece, full=full))
    _done(out, as_json, out["text"])


@app.command()
def board(
    needs_me: Annotated[bool, typer.Option("--needs-me", help="Only runs waiting on an owner decision.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Every non-terminal run: position, running and queued work, owner decisions owed, lease holder."""
    out = _call(as_json, lambda: _api().board(needs_me=needs_me))
    lines = []
    for r in out["runs"]:
        if "error" in r:
            lines.append(f"{r['run_id']}: ERROR {r['error']}")
            continue
        pos = r["position"]
        bits = [f"{r['run_id']} {r['title'] or ''} [{r['recipe']}{', ' + r['level'] if r.get('level') else ''}]".replace("  ", " ")
                + (f" ({r['workstream']['name']})" if r.get("workstream") else ""),
                f"{pos['done']}/{pos['total']} done"]
        if r["running"]:
            bits.append("running: " + ", ".join(f"{x['step_path']} ({x['profile']})" for x in r["running"]))
        if r["queued"]:
            bits.append("queued: " + ", ".join(q["step_path"] for q in r["queued"]))
        if r["ready"]:
            bits.append("ready: " + ", ".join(r["ready"]))
        lease = r.get("lease")
        if lease:
            bits.append("lease: " + ("you" if lease["yours"] else lease["director_id"]) + (" (expired)" if lease["expired"] else ""))
        if r.get("policy_outdated"):
            bits.append("under an earlier policy")
        lines.append(" · ".join(bits))
        lines += [f"  {g}: {summary}" for g, summary in r["groups"].items()]
        lines += ["  " + _waiting_text({**w, "since": None}) for w in r.get("waiting") or []]
        lines += ["  " + line for line in _pending_lines(r)]
    if not out["runs"]:
        lines.append("No runs need you." if needs_me else "No active runs.")
    for i in out.get("incidents") or []:
        lines.append(f"Open platform incident {i['id']}: {i['class']}/{i['code']} on {i['step_path']} of {i['run']}")
    lines += _waiting_item_lines(out)
    ws = out["workspace"]
    if ws["holder"]:
        lines.append(f"Working tree: held by {ws['holder']['step_path']} of {ws['holder']['run_id']}" + (f"; {ws['queued']} queued" if ws["queued"] else ""))
    if out.get("waits_notice"):
        lines.append(f"Note: {out['waits_notice']}")
    lines += _policy_lines(out)
    _done(out, as_json, "\n".join(lines))


@app.command()
def start(
    recipe: Annotated[Optional[str], typer.Argument(help="Vendored recipe (id or id@version).")] = None,
    inputs: Annotated[Optional[str], typer.Option("--inputs", help="Run inputs: a JSON object, or @file.json.")] = None,
    title: Annotated[Optional[str], typer.Option(help="Work item title (default: inputs.title).")] = None,
    from_plan: Annotated[Optional[str], typer.Option("--from-plan", help="A part of a process plan (<part> or <framing run>/<part>), started as proposed.")] = None,
    bind_: Annotated[Optional[list[str]], typer.Option("--bind", help="<role>=<path>: bind a project document to a role the recipe declares (repeat for each role, and for each document of a role that takes several). Needs --note.")] = None,
    note: Annotated[Optional[str], typer.Option("--note", help="With --bind, or --from-plan for a part that builds on project documents: the owner's confirmation, in their words (recorded verbatim).")] = None,
    workstream: Annotated[Optional[str], typer.Option("--workstream", help="The body of work it belongs to (see `workstreams`): its recipe, records, paths and bindings apply. Without one, the job gets one of its own.")] = None,
    list_as_accepted: Annotated[bool, typer.Option("--list-as-accepted", help="Start on the body of work's list as last accepted, when the owner said so: without their unconfirmed edit of an item this job takes on.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Start a run (a work item) and claim its lease."""
    values = _parse_inputs(inputs, as_json) if inputs is not None else None
    binds = _parse_binds(bind_ or [], as_json)
    out = _call(as_json, lambda: _api().start(recipe, values, title=title, from_plan=from_plan, bind=binds or None, note=note,
                                              workstream=workstream, list_as_accepted=list_as_accepted))
    _warn(out, as_json)
    if not out.get("run_id"):  # the owner has to confirm an edit of an item it takes on first
        _done(out, as_json, "\n".join(["Not started: the list has an edit the owner has not confirmed.", *_edit_lines(out["list"].get("edited") or {}),
                                       *("  can't use the file: " + p for p in out["list"].get("problems") or []), f"  next: {out['next']}"]))
        return
    _done(out, as_json, f"Started {out['run_id']}\n" + _status_text(out))


def _parse_binds(raw: list[str], as_json: bool) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for item in raw:
        role, sep, path = item.partition("=")
        if not sep or not role.strip() or not path.strip():
            _fail(as_json, EXIT_USAGE, "usage.bind", f"--bind takes <role>=<path>, got {item!r}")
        out.setdefault(role.strip(), []).append(path.strip())
    return out


@app.command("bind")
def bind_cmd(
    run: Annotated[str, typer.Argument(help="Run id.")],
    role: Annotated[str, typer.Argument(help="A project document role the run's recipe declares.")],
    paths: Annotated[list[str], typer.Argument(help="The project document(s) to bind, as `documents` lists them; several only for a role that takes several.")],
    note: Annotated[str, typer.Option("--note", help="The owner's confirmation, in their words (recorded verbatim).")],
    as_json: JsonOpt = False,
) -> None:
    """Bind a role of a run's recipe to project documents, as the owner confirmed (owner-approved)."""
    out = _call(as_json, lambda: _api().bind(run, role, paths, note))
    if out.get("was"):  # an earlier name binds the role it became (§5.1; Decision 0213 Q5)
        role = f"{out['role']} (formerly {out['was']})"
    if out.get("bundle"):  # a bundle, pinned at one accepted version (§8.6)
        b = out["bundle"]
        what = f"{b['id']} version {b['version']}" + (f", file {b['file']}" if b.get("file") else "") + f" (tree {b['tree'][:12]})"
        _done(out, as_json, f"{'Rebound' if out.get('rebound') else 'Bound'} {role} to {what}"
              + (f"\nStale: {', '.join(out['stale'])}" if out.get("stale") else ""))
        return
    edited = [d["path"] for d in out["documents"] if d["edited_since_accepted"]]
    _done(out, as_json, f"{'Rebound' if out.get('rebound') else 'Bound'} {role} to {', '.join(d['path'] for d in out['documents'])}"
          + (f" (edited since accepted: {', '.join(edited)})" if edited else "")
          + (f"\nStale: {', '.join(out['stale'])}" if out.get("stale") else ""))


@app.command()
def status(run: Annotated[str, typer.Argument(help="Run id.")], as_json: JsonOpt = False) -> None:
    """Where a run is: ready and running steps, owner decisions owed, lease."""
    out = _call(as_json, lambda: _api().status(run))
    _done(out, as_json, _status_text(out))


@app.command()
def dispatch(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path.")],
    worker: Annotated[str, typer.Option("--worker", help="Worker profile name.")],
    wait: WaitOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Build the step's packet and hand it to the worker; returns once it has started (or, with --wait, finished)."""
    out = _call(as_json, lambda: _api().dispatch(run, step, worker, wait=wait))
    _dispatched(out, as_json)


def _warn(out: dict, as_json: bool) -> None:
    """Text mode: each warning on stderr, so it shows however stdout is captured (JSON keeps them in ``warnings``)."""
    if not as_json:
        for w in out.get("warnings") or []:
            typer.echo(f"WARNING: {w}", err=True)


def _wake_lines(wake: dict | None) -> list[str]:
    if not wake or wake.get("configured") or not wake.get("notice"):
        return []
    return ["No completion hook would wake you when this needs the owner. Before ending your turn, tell the owner:",
            f"   {wake['notice']}"]


def _dispatched(out: dict, as_json: bool) -> None:
    _warn(out, as_json)
    if out.get("queued"):
        started = out.get("started_from_queue")
        if started and started.get("started"):
            _done(out, as_json, f"{out['step_path']}: the working tree was free; started from the queue [{started['dispatch_id']}]")
        h = out.get("holder")
        behind = f"behind {h['step_path']} of {h['run_id']}" if h else "behind earlier requests"
        _done(out, as_json, f"Queued {out['step_path']} for the working tree ({behind}; position {out['position']}) [{out['queue_id']}]\n"
                            f"It starts by itself when the tree is free. Withdraw: baton cancel {out['run_id']} {out['step_path']}")
    if out.get("waiting_on_lease"):  # another run keeps the record this step would write (§8.9); the warning says who
        _done(out, as_json, f"Not started: {out['step_path']} waits for {', '.join(sorted({b['run'] for b in out['waiting_on_lease']}))}")
    head = f"Dispatched {out['step_path']} attempt {out['attempt']} to {out['worker']} ({out['adapter']}) [{out['dispatch_id']}]"
    if "outcome" not in out and out["adapter"] == "manual":  # a person does the work
        _done(out, as_json, f"{head}\n{out['handoff']}\nThen: baton submit {out['run_id']} {out['step_path']}")
    if "outcome" not in out:  # running under its supervisor
        _done(out, as_json, f"{head}\nRunning until {out['deadline']} (effort {out['effort']}); log: {out.get('log')}\nThen: baton wait {out['run_id']} --dispatch {out['dispatch_id']}")
    code = EXIT_PROBLEM if out["outcome"] == "retry" and not out["needs_owner"] else None
    _done(out, as_json, f"{head}\n{_outcome_text(out)}", code)


@app.command()
def cancel(run: Annotated[str, typer.Argument(help="Run id.")], step: Annotated[str, typer.Argument(help="Step path.")], as_json: JsonOpt = False) -> None:
    """Withdraw a dispatch queued for the working tree."""
    out = _call(as_json, lambda: _api().cancel(run, step))
    _done(out, as_json, f"Withdrew the queued dispatch of {step} [{out['queue_id']}]")


@app.command()
def eligible(run: Annotated[str, typer.Argument(help="Run id.")], step: Annotated[str, typer.Argument(help="Step path.")], as_json: JsonOpt = False) -> None:
    """Workers that may do a step, in preference order, with every exclusion's reasons."""
    out = _call(as_json, lambda: _api().eligible(run, step))
    lines = [f"{i}. {e['profile']} ({_route(e)}): {'; '.join(e['reasons'])}{_thinks(e)}" for i, e in enumerate(out["eligible"], 1)]
    if not lines:
        lines.append(f"No eligible worker for {step}." + (" The step is escalated." if out["escalated"] else ""))
    lines += [f"   excluded {e['profile']}: {'; '.join(e['reasons'])}" for e in out["excluded"]]
    lines += _wake_lines(out.get("wake"))
    lines += _pending_lines(out)
    _done(out, as_json, "\n".join(lines))


@app.command()
def retry(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path.")],
    worker: Annotated[Optional[str], typer.Option("--worker", help="Worker profile (default: the previous attempt's).")] = None,
    guidance: Annotated[Optional[str], typer.Option("--guidance", help="Additive guidance for the new attempt.")] = None,
    wait: WaitOpt = False,
    as_json: JsonOpt = False,
) -> None:
    """Start a new attempt of a step whose previous attempt was not accepted."""
    out = _call(as_json, lambda: _api().retry(run, step, worker, guidance, wait=wait))
    _dispatched(out, as_json)


def _outcome_text(out: dict) -> str:
    o = out["outcome"]
    head = {
        "passed": f"{out['step_path']} passed (attempt {out['attempt']})",
        "needs_human": f"{out['step_path']} is waiting for the owner",
        "retry": f"{out['step_path']} attempt {out['attempt']} was not accepted; the step is ready for another attempt",
        "escalated": f"{out['step_path']} escalated",
        "next_iteration": f"{out['step_path']}: the iteration's work is not done; the next iteration starts",
        "iteration_limit": f"{out['step_path']}: the work is not done at the iteration limit; the owner decides",
        "correction": f"{out['step_path']}: the work it checked goes back for correction; its result is kept as the evidence",
        "correction_limit": f"{out['step_path']}: the work it checked has used its corrections; the owner decides",
        "revised": f"{out['step_path']} is ready for a revised attempt",
        "needs_review": f"{out['step_path']} is waiting for its review",
        "recorded": f"{out['step_path']}: recorded",
        "waived": f"{out['step_path']}: the failed gate is waived; the work goes on",
        "waiver_pending": f"{out['step_path']}: waiver recorded",
        "abandoned": f"{out['step_path']} abandoned",
        "running": f"{out['step_path']} is still running",
        "waiting": f"{out['step_path']} is waiting (no process stays running)",
        "skipped": f"{out['step_path']} skipped: the work goes on without it",
        "confirmed": f"{out['step_path']} confirmed unchanged by the owner; its earlier result stands",
        "retriage_requested": f"{out['step_path']} is ready to re-triage; the new level then waits on the owner",
        "retriage_rejected": f"{out['step_path']}: the owner kept the current level; the earlier triage result stands",
        "refused": f"{out['step_path']} attempt {out['attempt']} was refused; nothing of it is accepted",
    }[o]
    lines = [head] + [f"  - {r.splitlines()[0]}" for r in out["reasons"] if o != "needs_human"]
    if out["ready"]:
        lines.append("Ready: " + ", ".join(out["ready"]))
    if out["run_completed"]:
        lines.append(f"Run {out['run_id']} completed.")
    lines += _pending_lines(out)
    return "\n".join(lines)


@app.command("wait")
def wait_cmd(
    run: Annotated[str, typer.Argument(help="Run id.")],
    dispatch_id: Annotated[Optional[str], typer.Option("--dispatch", help="Dispatch id (default: all running work of the run).")] = None,
    timeout: Annotated[Optional[float], typer.Option("--timeout", help="Give up after this many seconds (exit 1).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Block until dispatched work finishes and is recorded (for attached Directors)."""
    out = _call(as_json, lambda: _api().wait(run, dispatch_id, timeout))
    lines = []
    for r in out["results"]:
        lines.append(_outcome_text({**r, "run_id": run, "pending_decisions": []}) if r["outcome"] != "running" else f"{r['step_path']} attempt {r['attempt']} is still running")
    for d in out["waiting_for_submit"]:
        lines.append(f"{d} is done by a person: waiting for `baton submit`")
    if not out["results"] and not out["waiting_for_submit"]:
        lines.append(f"Nothing is running in {run}.")
    lines += _pending_lines(out)
    if out["timed_out"]:
        _done(out, as_json, "\n".join(lines + ["Timed out waiting."]), EXIT_PROBLEM)
    _done(out, as_json, "\n".join(lines))


@app.command()
def submit(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path.")],
    result: Annotated[Optional[Path], typer.Option("--result", help="Result directory to copy in (default: the attempt's result/).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Hand in a manual or external worker's result: intake and gates run now."""
    out = _call(as_json, lambda: _api().submit(run, step, result))
    code = EXIT_PROBLEM if (out["outcome"] == "retry" and not out["needs_owner"]) or out["outcome"] == "refused" else None
    _done(out, as_json, _outcome_text(out), code)


@app.command()
def decide(
    run: Annotated[str, typer.Argument(help="Run id.")],
    ref: Annotated[str, typer.Argument(help="What is being decided: the step path awaiting the owner, an instance path at its iteration limit, a step with open questions, or one not yet started, or a loop instance (answer), <step>#<finding>, skip:<seq>, publish:<step>.<artifact>, drift:<step>.<artifact> or lock:<step>#<gate>.")],
    decision: Annotated[str, typer.Argument(help="approve | reject (gates); retry | abandon (escalations); fix | accept (a serious problem a review found late); retry | extend | abandon (a round limit); answer (with --answers: a step's open questions, or answers to what no question asked, each with its ask); accept-risk (a finding); confirm (a runnable stale step); acknowledge (a skip notice); overwrite | keep | alternate (a publish conflict); leave (drift); resolve (with --answers: a check's open items).")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")] = "",
    path: Annotated[Optional[str], typer.Option("--path", help="alternate: the project path to publish at instead.")] = None,
    answers: Annotated[Optional[Path], typer.Option("--answers", help="A JSON file [{id, answer, owner_words, confirmed?}] of the owner's confirmed answers (confirmed: their reply when you read it back) (keep it outside .baton/): to a blocked step's questions (retry), to a step's open questions or, each with `ask` (the question as the owner confirmed it), to what no question asked, for a step not yet started (answer), or to the open questions under the ref, with a retry or a reject. For resolve: {verdict, items: [{id, outcome: satisfied|defect, evidence}]}.")] = None,
    partial: Annotated[bool, typer.Option("--partial", help="With --answers to a blocked step: record a deliberately partial set (a needed question left open). Answers to open questions may always be partial.")] = False,
    items: Annotated[Optional[str], typer.Option("--items", help="select (a framing run's frame gate): the chosen part ids, comma-separated; empty for none.")] = None,
    requirements: Annotated[Optional[str], typer.Option("--requirements", help="select (a breakdown that read the project's list): the item ids the owner says are musts, comma-separated, when they correct the reading shown; empty for none. Left out, the reading stands.")] = None,
    rounds: Annotated[Optional[int], typer.Option("--rounds", help="extend (a repeated piece of work at its round limit): how many more rounds the owner allows, from 2 to its group's max_iterations. retry gives exactly one.")] = None,
    without_answers: Annotated[bool, typer.Option("--without-answers", help="select: the owner said to choose without the answers they gave after the breakdown was worked out. The plan lists them as not used.")] = False,
    short: Annotated[bool, typer.Option("--short", help="The owner really did answer in a few words. Without it, an answer the question didn't offer is refused when the owner's words for it are three or fewer.")] = False,
    harder: Annotated[bool, typer.Option("--harder", help="retry or extend, where the decision offers it: the owner asked for more thinking, so the tries this allows run one reasoning level higher.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Record the owner's decision, verbatim."""
    parsed = _read_answers(answers, as_json) if answers is not None else None
    chosen = [i.strip() for i in items.split(",") if i.strip()] if items is not None else None
    out = _call(as_json, lambda: _api().decide(run, ref, decision, note, path=path, answers=parsed, partial=partial, items=chosen, rounds=rounds, harder=harder, short=short, without_answers=without_answers,
                                               requirements=[i.strip().upper() for i in requirements.split(",") if i.strip()] if requirements is not None else None))
    if out.get("outcome") == "selected":
        lines = [f"Framing {out['framing']}: selected {', '.join(out['selected']) or 'nothing'} ({out['decision_id']}); {out['state']}"]
        lines += [f"  vendored {r}" for r in out["vendored"]]
        lines += [f"  started {r['run']} ({r['recipe']}) for {r['part']}" for r in out["runs"]]
        lines += [f"  gap {g['part']}: {g['reason']}" for g in out["gaps"]]
        if out.get("requirements"):
            lines.append(f"  requirements: {', '.join(out['requirements'])}")
        lines += [f"  not marked on the list: {', '.join(m['ids'])}: {m['why']}" for m in (out.get("list") or {}).get("not_marked") or []]
        _done(out, as_json, "\n".join(lines))
        return
    _done(out, as_json, _outcome_text(out))


@app.command()
def interactions(
    run: Annotated[Optional[str], typer.Option("--run", help="Only this run's requests.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """List the open requests for the owner (every active run's, or one run's)."""
    out = _call(as_json, lambda: _api().interactions(run))
    lines = [f"{r['id']}  {r['run']} {r['ref']}  {r['title']}: {r['message']}" for r in out["requests"]] or ["Nothing waits on the owner."]
    _done(out, as_json, "\n".join(lines))


@app.command()
def interaction(
    request: Annotated[str, typer.Argument(help="Request id (from interactions, status or board).")],
    item: Annotated[Optional[str], typer.Option("--item", help="One context item's material, by its id in the request.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Show one open request in full (format baton-interaction/1), or one of its context items."""
    if item is not None:
        got = _call(as_json, lambda: _api().interaction(request, item))
        _done(got, as_json, got.get("text") if got.get("text") is not None else f"{got.get('label')}: {got.get('path')}", EXIT_OK)
        return
    out = _call(as_json, lambda: _api().interaction(request))
    lines = [f"{out['title']} ({out['run']} {out['ref']}, {out['kind']})", out["message"]]
    lines += [f"  {c['label']}: {c['text']}" for c in out["context"] if c.get("kind") == "text"]
    for c in out["choices"]:
        fields = f"  (fields: {', '.join(c['answer']['schema'].get('properties', {}))})" if c.get("answer") else ""
        lines.append(f"  [{c['decision']}] {c['label']}: {c['effect']}{fields}")
    if out.get("answer"):
        lines.append(f"  fields: {', '.join(out['answer']['schema'].get('properties', {}))}")
    lines += [f"  file {f['name']} ({'required' if f['required'] else 'optional'})" for f in out.get("files") or []]
    lines += [f"  item {c['id']}: {c['label']}" for c in out["context"] if c.get("ref")]
    _done(out, as_json, "\n".join(lines), EXIT_OK)


def _read_answer_file(p: Path, as_json: bool) -> Any:
    import yaml

    try:
        text = p.read_text(encoding="utf-8-sig")
        return json.loads(text) if p.suffix.lower() == ".json" else yaml.safe_load(text)
    except (OSError, ValueError, yaml.YAMLError) as e:
        _fail(as_json, EXIT_USAGE, "answer.unreadable", f"cannot read answer file {p}: {e}")


@app.command()
def answer(
    request: Annotated[str, typer.Argument(help="Request id (from interactions, status or board).")],
    choice: Annotated[Optional[str], typer.Option("--choice", help="The choice made, one of the request's choices.")] = None,
    file: Annotated[Optional[Path], typer.Option("--file", help="An answer file (YAML or JSON): {choice, values, words, confirmed, short, partial, harder}.")] = None,
    note: Annotated[str, typer.Option("--note", help="The owner's words, including their confirmation, recorded verbatim.")] = "",
    via: Annotated[Optional[str], typer.Option("--via", help="Where the owner answered: conversation (the default, which needs --note), or e.g. answer_file when the owner filled in the file themselves.")] = None,
    attach: Annotated[Optional[list[str]], typer.Option("--attach", help="A person's step: a file it asks for, as <name>=<path> (repeat).")] = None,
    short: Annotated[bool, typer.Option("--short", help="The owner really did answer in a few words. Without it, an answer the question didn't offer is refused when the owner's words for it are three or fewer.")] = False,
    harder: Annotated[bool, typer.Option("--harder", help="With a choice that offers it: the owner asked for more thinking on the tries it allows.")] = False,
    template: Annotated[bool, typer.Option("--template", help="Write an answer file to fill in (answer-<id>.yaml, or --out) and record nothing.")] = False,
    out_path: Annotated[Optional[Path], typer.Option("--out", help="With --template: where to write the answer file.")] = None,
    draft: Annotated[bool, typer.Option("--draft", help="Keep the confirmed answers on the request without deciding it; interaction shows them.")] = False,
    clear: Annotated[Optional[list[str]], typer.Option("--clear", help="With --draft: a field to take out of the draft (repeat).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Answer an open request: checked against it, then recorded as decide or submit would record it."""
    if template:
        from .interactions import answer_template

        req = _call(as_json, lambda: _api().interaction(request))
        target = out_path or Path(f"answer-{request}.yaml")
        if target.exists():
            _fail(as_json, EXIT_USAGE, "answer.template_exists", f"{target} already exists; name another with --out")
        target.write_text(answer_template(req), encoding="utf-8")
        _done({"request_id": request, "template": str(target)}, as_json,
              f"Wrote {target}: fill it in, then: baton answer {request} --file {target} --note \"<the owner's words>\"", EXIT_OK)
        return
    ans: Any = _read_answer_file(file, as_json) if file is not None else {}
    if not isinstance(ans, dict):
        _fail(as_json, EXIT_USAGE, "answer.invalid", f"{file}: an answer file holds an object {{choice, values, words, partial, artifacts}}")
    if choice is not None:
        ans = {**ans, "choice": choice}
    if harder:
        ans = {**ans, "harder": True}
    if short:
        ans = {**ans, "short": True}
    for a in attach or []:
        name, sep, fpath = a.partition("=")
        if not sep or not name or not fpath:
            _fail(as_json, EXIT_USAGE, "answer.invalid", f"--attach takes <name>=<path>, got {a!r}")
        ans = {**ans, "artifacts": {**(ans.get("artifacts") or {}), name: fpath}}

    if draft:
        if attach:
            _fail(as_json, EXIT_USAGE, "answer.invalid", "--draft keeps values only; attach the files with the answer itself")
        got = _call(as_json, lambda: _api().draft(request, ans, note, via=via, clear=clear))
        kept = got["draft"].get("values") or {}
        _done(got, as_json, f"Draft kept for {request}: {', '.join(kept) or 'nothing (cleared)'}. Nothing is recorded until the answer.", EXIT_OK)
        return
    out = _call(as_json, lambda: _api().answer(request, ans, note, via=via))
    if out.get("outcome") == "selected":
        _done(out, as_json, f"Framing {out['framing']}: selected {', '.join(out['selected']) or 'nothing'} ({out['decision_id']}); {out['state']}")
        return
    _done(out, as_json, _outcome_text(out) if "outcome" in out else f"Recorded ({out['request_id']}).")


@app.command()
def discuss(
    request: Annotated[str, typer.Argument(help="Request id (from interactions, status or board).")],
    words: Annotated[str, typer.Option("--words", help="What the owner said about it, verbatim.")] = "",
    question: Annotated[Optional[str], typer.Option("--question", help="Which of the request's questions they are discussing.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """The owner discusses a request instead of answering it: the facts behind it, and a record that it was unclear."""
    out = _call(as_json, lambda: _api().discuss(request, words, question))
    lines = []
    if b := out.get("briefing"):
        lines += [b["where"], b["summary"]]
    if q := out.get("question"):
        lines += [f"Question: {q['ask']}", *([q["detail"]] if q.get("detail") else [])]
    lines += [f"  asks: {q['id']}: {q['ask']}" for q in out.get("questions") or []]
    lines += [f"- {d['what']} ({d['status'].replace('_', ' ')}) {d['why']}" for d in out["determinations"]]
    lines += [f"For the rest: {v}" for v in out["ask"].values()]
    _done(out, as_json, "\n".join(lines))


@app.command()
def waive(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path.")],
    gate: Annotated[str, typer.Argument(help="Gate index, gate type (when the step has one), independence or protected.")],
    reason: Annotated[str, typer.Option("--reason", help="The owner's decision, recorded verbatim.")],
    occurrence: Annotated[Optional[int], typer.Option("--occurrence", help="A program verdict: the sequence of the held verdict the owner is making an exception to.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Waive one gate occurrence (owner decision): the failed one the step holds, else the next."""
    out = _call(as_json, lambda: _api().waive(run, step, gate, reason, occurrence))
    _done(out, as_json, _outcome_text({**out, "run_id": run}))


@app.command()
def disposition(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path whose review recorded the finding.")],
    finding: Annotated[str, typer.Argument(help="Finding id (or <gate>:<id>).")],
    value: Annotated[str, typer.Argument(help="fixed | rejected | accepted-risk")],
    evidence: Annotated[Optional[str], typer.Option("--evidence", help="fixed: commit or file:line; rejected: file:line or path::test; accepted-risk: the owner's decision id.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Record a finding's disposition; it takes effect at the next review of that finding."""
    out = _call(as_json, lambda: _api().disposition(run, step, finding, value, evidence))
    _done(out, as_json, _outcome_text({**out, "run_id": run}))


@app.command("ingest-revision")
def ingest_revision(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path whose published artifact was edited.")],
    artifact: Annotated[str, typer.Argument(help="Artifact name.")],
    note: Annotated[str, typer.Option("--note", help="The owner's decision, in their own words (recorded verbatim).")],
    feed: Annotated[str, typer.Option("--feed", help="revision_inputs (only human_revision.* inputs) | dependents (also not-yet-started dependents' artifact inputs).")] = "revision_inputs",
    as_json: JsonOpt = False,
) -> None:
    """Accept an edited published file as a human revision (§10.5)."""
    out = _call(as_json, lambda: _api().ingest_revision(run, step, artifact, note, feed=feed))
    stale = f"\nPossibly stale (passed before the revision): {', '.join(out['possibly_stale'])}" if out.get("possibly_stale") else ""
    _done(out, as_json, f"Ingested revision {out['revision']} of {artifact} ({step}) as {out['reference']}" + stale)


@app.command("restart-review")
def restart_review(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path of the reviewed step, or of the step that does the review.")],
    cause: Annotated[str, typer.Option("--cause", help="work_changed (the owner wants the work itself changed) | process_fault (Baton or the recipe caused the trouble: what the review missed so far is not counted).")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    as_json: JsonOpt = False,
) -> None:
    """Start a step's review over, when the owner asks: its next round is a full first review. Adds no round to a limit."""
    out = _call(as_json, lambda: _api().restart_review(run, step, cause, note))
    _done(out, as_json, _outcome_text({**out, "run_id": run}))


@app.command()
def revise(
    run: Annotated[str, typer.Argument(help="Run id.")],
    step: Annotated[str, typer.Argument(help="Step path of an accepted step to correct.")],
    reason: Annotated[str, typer.Option("--reason", help="Why the step is being revised (recorded, given to the worker).")],
    as_json: JsonOpt = False,
) -> None:
    """Correct an earlier step of this run (owner-approved): new attempt, dependents become stale."""
    out = _call(as_json, lambda: _api().revise(run, step, reason))
    stale = f"\nStale: {', '.join(out['stale'])}" if out.get("stale") else ""
    _done(out, as_json, _outcome_text({**out, "run_id": run}) + stale)


@app.command()
def retriage(
    run: Annotated[str, typer.Argument(help="Run id.")],
    reason: Annotated[str, typer.Option("--reason", help="Why the work's complexity should be assessed again (recorded, given to the worker).")],
    axis: Annotated[Optional[list[str]], typer.Option("--axis", help="For a recipe with axes: an axis to reassess (repeatable); triage still rates every axis.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Rerun triage; the new level or ratings apply, once the owner approves them, only to work not yet started."""
    out = _call(as_json, lambda: _api().retriage(run, reason, axis or None))
    _done(out, as_json, _outcome_text({**out, "run_id": run}))


@app.command()
def abandon(
    run: Annotated[str, typer.Argument(help="Run id.")],
    reason: Annotated[str, typer.Option("--reason", help="Why the work item is abandoned.")],
    as_json: JsonOpt = False,
) -> None:
    """Abandon a run."""
    out = _call(as_json, lambda: _api().abandon(run, reason))
    _done(out, as_json, f"Run {run} abandoned.")


@app.command("release-lease")
def release_lease(
    run: Annotated[str, typer.Argument(help="The run that holds the lease.")],
    role: Annotated[str, typer.Argument(help="The standing record's role.")],
    note: Annotated[str, typer.Option("--note", help="The owner's words: why the lease is released.")],
    as_json: JsonOpt = False,
) -> None:
    """Release a run's lease on a standing record, so another run can update it; the holder merges before it publishes."""
    out = _call(as_json, lambda: _api().release_lease(run, role, note))
    _done(out, as_json, f"Run {run} no longer holds the lease on {role}; it merges the newer version before it publishes.")


# ---------------------------------------------------------------------------
# Continuity
# ---------------------------------------------------------------------------


@app.command()
def resume(run: Annotated[str, typer.Argument(help="Run id.")], as_json: JsonOpt = False) -> None:
    """Verify a run, rebuild its cache, reconcile in-flight work and claim its lease."""
    out = _call(as_json, lambda: _api().resume(run))
    _done(out, as_json, _status_text(out))


@app.command()
def lease(
    run: Annotated[str, typer.Argument(help="Run id.")],
    action: Annotated[str, typer.Argument(help="claim | release | take-over")],
    reason: Annotated[Optional[str], typer.Option("--reason", help="Why (required for take-over).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Claim, release or take over a run's lease. Take over only with the owner's approval."""
    act = action.replace("-", "_")
    if act not in ("claim", "release", "take_over"):
        _fail(as_json, EXIT_USAGE, "usage.lease", "action must be claim, release or take-over")
    out = _call(as_json, lambda: _api().lease(run, act, reason))
    lease_info = out["lease"]
    text = f"Lease on {run}: " + (f"{lease_info['director_id']} until {lease_info['expires_at']}" if lease_info else "free")
    _done(out, as_json, text, EXIT_OK)


# ---------------------------------------------------------------------------
# Records and checks
# ---------------------------------------------------------------------------


@app.command()
def record(run: Annotated[str, typer.Argument(help="Run id.")], step: Annotated[str, typer.Argument(help="Step path.")], as_json: JsonOpt = False) -> None:
    """Print a step's record."""
    text = _call(as_json, lambda: _api().record(run, step))
    _done({"record": text}, as_json, text, EXIT_OK)


@app.command()
def summary(run: Annotated[str, typer.Argument(help="Run id.")], as_json: JsonOpt = False) -> None:
    """Print the run summary."""
    text = _call(as_json, lambda: _api().summary(run))
    _done({"summary": text}, as_json, text, EXIT_OK)


@app.command()
def trace(
    run: Annotated[str, typer.Argument(help="Run id.")],
    limit: Annotated[int, typer.Option(help="Show the last N events (0: all).")] = 20,
    as_json: JsonOpt = False,
) -> None:
    """Print the run's recent events, one line each."""
    lines = _call(as_json, lambda: _api().trace(run, limit or None))
    _done({"events": lines}, as_json, "\n".join(lines), EXIT_OK)


@app.command()
def check(
    strict: Annotated[bool, typer.Option("--strict", help="Treat drift of published deliverables and an unconfirmed policy as errors.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Repository consistency for pre-commit and CI: one ERROR line per problem, exit 0 when clean."""
    from .check import check as run_check
    from .project import find_root

    root = _call(as_json, lambda: find_root(_opts.project))
    issues = run_check(root, strict=strict)
    errors = [i for i in issues if i.severity == "error"]
    if as_json:
        _emit({"ok": not errors, "issues": [i.model_dump() for i in issues]}, True, "")
    else:
        for i in issues:
            typer.echo(f"{'ERROR' if i.severity == 'error' else 'WARNING'} {i.where}: {i.message}")
    raise typer.Exit(EXIT_PROBLEM if errors else EXIT_OK)


@app.command()
def diag(
    since: Annotated[Optional[str], typer.Option("--since", help="A number of usage days, or a date (YYYY-MM-DD). Default: the last 7 usage days.")] = None,
    code: Annotated[Optional[str], typer.Option("--code", help="Only codes starting with this prefix.")] = None,
    run: Annotated[Optional[str], typer.Option("--run", help="Only records of this run.")] = None,
    records: Annotated[bool, typer.Option("--records", help="Show the raw records, newest last.")] = False,
    limit: Annotated[int, typer.Option("--limit", help="With --records: the newest N (0: all).")] = 200,
    as_json: JsonOpt = False,
) -> None:
    """What Baton has been working around on this machine: counts per code against the usual rate, unusual first."""
    out = _call(as_json, lambda: _api().diag(since, code, run, records, limit))
    lines = []
    for r in out["codes"]:
        mark = "  UNUSUAL" + (f" (first seen {r['first_seen']})" if r.get("first_seen") else "") if r["unusual"] else ""
        lines.append(f"{r['code']}  {r['count']}  (usually {r['baseline_per_day']}/day){mark}")
    if not lines:
        lines.append(f"diagnostics: nothing recorded in the last {out['usage_days']} usage day(s)")
    for rec in out.get("records", []):
        lines.append(json.dumps(rec, sort_keys=True))
    wl = out["worker_logs"]
    if wl["files"]:
        lines.append(f"worker logs: {wl['bytes']} bytes in {wl['files']} file(s), oldest {wl['oldest_age_days']} day(s) old (never deleted)")
    _emit(out, as_json, "\n".join(lines))
    raise typer.Exit(EXIT_OK)


@app.command()
def doctor(
    profile: Annotated[Optional[str], typer.Option("--profile", help="Check only this worker profile.")] = None,
    no_run: Annotated[bool, typer.Option("--no-run", help="Skip the no-op round trips (no model calls).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Machine readiness: lockfile, profiles (env, executables, a no-op run each), uncovered steps. One line when healthy."""
    out = _call(as_json, lambda: _api().doctor(profile, run_noop=not no_run))
    lines = [out["line"]] if out["ok"] else [f"PROBLEM {p}" for p in out["problems"]]
    lines += _blocking_lines(out)
    lines += [f"quota {n}: {q}" for n, q in (out.get("worker_setup") or {}).get("quota", {}).items()]
    if out.get("web_advice"):  # silent when healthy (§1.1): why each API model cannot do the web, only when nothing here can
        lines += [f"web access {n}: no: {w['why_not']}" for n, w in (out.get("api_web_access") or {}).items() if not w["offered"]]
    lines += [f"WARNING {w}" for w in out["warnings"]]
    _emit({**out}, as_json, "\n".join(lines))
    raise typer.Exit(EXIT_OK if out["ok"] else EXIT_PROBLEM)


# ---------------------------------------------------------------------------
# Experts, the platform area and process feedback (§12)
# ---------------------------------------------------------------------------

RefOpt = Annotated[Optional[list[str]], typer.Option("--ref", help="A reference the expert gets, by name (repeatable); see `baton sme-eligible`.")]


def _sme_text(out: dict) -> str:
    lines = [f"Consultation {out['consultation']} ({out.get('subject')}" + (f", run {out['run_id']}" if out.get("run_id") else "") + f"): {out.get('state')}"]
    if out.get("contact"):
        lines.append(f"Consulting through a proxy: {out['contact']}")
    for t in out.get("turns") or []:
        lines.append(f"Turn {t['turn']} ({t.get('worker')}): {t['status']}" + (f" — {t['question']}" if t.get("question") else ""))
        a = t.get("answer")
        if a:
            lines.append(f"  Answer ({a['confidence']} confidence): {a['answer']}")
            if a.get("requested_refs"):
                lines.append("  Requests: " + ", ".join(a["requested_refs"]))
            if a.get("suggests_retriage"):
                lines.append("  The expert suggests re-triage.")
        for name, path in (t.get("artifacts") or {}).items():
            lines.append(f"  Artifact {name}: {path}")
        if t.get("awaiting"):
            lines.append(f"  Waiting on {t['awaiting']['who']}: {t['awaiting']['what']}")
        if t.get("reasons"):
            lines.append("  " + "; ".join(t["reasons"]))
    for h in out.get("handoffs") or []:
        lines.append(f"Handoff: {h['path']}")
    return "\n".join(lines)


def _sme_started(out: dict, as_json: bool) -> None:
    _warn(out, as_json)
    if "turns" in out:
        _done(out, as_json, _sme_text(out))
    _done(out, as_json, f"Asked the {out['subject']} expert ({out['worker']}): consultation {out['consultation']} turn {out['turn']}, due {out['deadline']}")


@app.command("ask-sme")
def ask_sme(
    subject: Annotated[str, typer.Argument(help="project | platform | process | spec")],
    question: Annotated[str, typer.Argument(help="The question, as the owner asked it.")],
    ref: RefOpt = None,
    run: Annotated[Optional[str], typer.Option("--run", help="The run the question is about.")] = None,
    mode: Annotated[str, typer.Option("--mode", help="relay (dispatch and record an answer) | handoff (a prompt to paste elsewhere).")] = "relay",
    worker: Annotated[Optional[str], typer.Option("--worker", help="Expert profile (default: the first eligible).")] = None,
    contact: Annotated[Optional[str], typer.Option("--contact", help="A person consulted through the expert (name, role, how to reach them).")] = None,
    wait: WaitOpt = False,
    timeout: Annotated[Optional[float], typer.Option("--timeout", help="With --wait: seconds to wait at most.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Consult an expert by subject; the runtime assembles what it sees (§12.1)."""
    out = _call(as_json, lambda: _api().ask_sme(subject, question, ref or [], run_id=run, mode=mode, worker=worker, contact=contact, wait=wait, timeout=timeout))
    if out.get("mode") == "handoff":
        _done(out, as_json, out["handoff"] + f"\n\n(Saved to {out['path']}; consultation {out['consultation']}.)")
    _sme_started(out, as_json)


@app.command("sme-followup")
def sme_followup(
    consultation: Annotated[str, typer.Argument(help="Consultation id.")],
    question: Annotated[Optional[str], typer.Option("--question", help="A follow-up question.")] = None,
    ref: RefOpt = None,
    attach: Annotated[Optional[list[str]], typer.Option("--attach", help="A file the owner supplies, e.g. a person's reply (repeatable).")] = None,
    worker: Annotated[Optional[str], typer.Option("--worker", help="Expert profile (default: the previous turn's).")] = None,
    wait: WaitOpt = False,
    timeout: Annotated[Optional[float], typer.Option("--timeout", help="With --wait: seconds to wait at most.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """The next turn of a consultation: earlier turns plus new refs, a question or attachments."""
    out = _call(as_json, lambda: _api().sme_followup(consultation, question, ref or [], attach or [], worker=worker, wait=wait, timeout=timeout))
    _sme_started(out, as_json)


@app.command("sme")
def sme_cmd(
    consultation: Annotated[str, typer.Argument(help="Consultation id.")],
    wait: WaitOpt = False,
    timeout: Annotated[Optional[float], typer.Option("--timeout", help="With --wait: seconds to wait at most.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """A consultation: its turns, the expert's answers and artifacts, and what it waits for."""
    out = _call(as_json, lambda: _api().sme_status(consultation, wait=wait, timeout=timeout))
    _done(out, as_json, _sme_text(out))


@app.command("sme-handoff")
def sme_handoff(consultation: Annotated[str, typer.Argument(help="Consultation id.")], as_json: JsonOpt = False) -> None:
    """Print a copy-and-paste prompt to continue the consultation with the expert directly (refused when that cannot work)."""
    out = _call(as_json, lambda: _api().sme_handoff(consultation))
    _done(out, as_json, out["handoff"] + f"\n\n(Saved to {out['path']}.)")


@app.command("sme-eligible")
def sme_eligible(
    subject: Annotated[str, typer.Argument(help="project | platform | process | spec")],
    run: Annotated[Optional[str], typer.Option("--run", help="The run (its recipe may set the expert's requirements).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Profiles that may answer as this subject's expert, in order."""
    out = _call(as_json, lambda: _api().sme_eligible(subject, run))
    lines = [f"{e['profile']} ({_route(e)}): {'; '.join(e['reasons'])}{_thinks(e)}" for e in out["eligible"]] or ["No eligible profile."]
    lines += [f"  excluded {x['profile']}: {'; '.join(x['reasons'])}" for x in out["excluded"]]
    lines += _wake_lines(out.get("wake"))
    _done(out, as_json, "\n".join(lines))


@app.command("promote-sme")
def promote_sme(
    consultation: Annotated[str, typer.Argument(help="Consultation id.")],
    target: Annotated[str, typer.Argument(help="decision | fact | lesson | proposal | revision")],
    note: Annotated[str, typer.Option("--note", help="The owner's agreement, in their own words (recorded verbatim).")],
    text: Annotated[Optional[str], typer.Option("--text", help="What to promote, if not the answer as given.")] = None,
    turn: Annotated[Optional[int], typer.Option("--turn", help="Which turn's answer (default: the latest answered).")] = None,
    artifact: Annotated[Optional[str], typer.Option("--artifact", help="revision: the published artifact to revise, <step_path>.<name>.")] = None,
    from_artifact: Annotated[Optional[str], typer.Option("--from", help="revision: the expert's artifact to use as the content.")] = None,
    feed: Annotated[str, typer.Option("--feed", help="revision: revision_inputs | dependents.")] = "revision_inputs",
    as_json: JsonOpt = False,
) -> None:
    """Bring an expert's answer into the work, with the owner's agreement (§12.2)."""
    out = _call(as_json, lambda: _api().promote_sme(consultation, target, note, text=text, turn=turn, artifact=artifact, from_artifact=from_artifact, feed=feed))
    where = out.get("reference") or out.get("path") or out.get("entry") or ""
    _done(out, as_json, f"Promoted {consultation} as a {target}" + (f": {where}" if where else ""))


@app.command("platform-fact")
def platform_fact(
    text: Annotated[str, typer.Argument(help="The fact, e.g. 'codex is under nvm v22 on the runtime host'.")],
    source: Annotated[str, typer.Option("--source", help="Where it comes from.")] = "owner",
    as_json: JsonOpt = False,
) -> None:
    """Record a durable platform fact (.baton/platform/facts.md)."""
    out = _call(as_json, lambda: _api().platform_fact(text, source))
    _done(out, as_json, f"Recorded: {out['entry']}")


@app.command("platform-incident")
def platform_incident(
    action: Annotated[str, typer.Argument(help="list | show | resolve")] = "list",
    incident: Annotated[Optional[str], typer.Argument(help="Incident id (show, resolve).")] = None,
    fix: Annotated[Optional[str], typer.Option("--fix", help="With resolve: what was fixed.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Platform incidents: opened automatically for platform and unknown failures; resolving readies the step once."""
    out = _call(as_json, lambda: _api().platform_incident(action, incident, fix))
    if action == "list":
        text = "\n".join(f"{i['id']} [{i['status']}] {i.get('class')}/{i.get('code')} on {i.get('step_path')} of {i.get('run')}: {i.get('message')}"
                         for i in out["incidents"]) or "No platform incidents."
    elif action == "show":
        text = json.dumps(out["incident"], indent=2)
    else:
        text = f"Resolved {out['incident']}" + "".join(f"\n  {r['step_path']} of {r['run']} is ready again" if "not_readied" not in r
                                                      else f"\n  {r['step_path']} of {r['run']} not readied: {r['not_readied']}" for r in out["readied"])
    _done(out, as_json, text)


backlog_app = typer.Typer(invoke_without_command=True, help="The lists of ideas and requirements: the project's, and a body of work's own (§13.1).")
app.add_typer(backlog_app, name="backlog")

ListOpt = Annotated[str, typer.Option("--list", help="Which list: project, the project's own, or the id of a body of work that keeps one.")]
FinishedOpt = Annotated[Optional[str], typer.Option("--finished", help="reopen | leave: the owner's answer when this changes an item an earlier job finished.")]
EditsOpt = Annotated[Optional[str], typer.Option("--accept-edits", help="The owner's yes to using their own edits of the file, in their words.")]


def _edit_lines(edit: dict) -> list[str]:
    if edit.get("deleted"):
        return ["  the file was deleted"]
    lines = [f"  added {i['id']}: {i['item']}" for i in edit.get("added") or []]
    for c in edit.get("changed") or []:
        lines += [f"  {c['id']} {k}: {v['before'] or '(empty)'} -> {v['after'] or '(empty)'}" for k, v in c["fields"].items()]
    lines += [f"  removed {i['id']}: {i['item']}" for i in edit.get("removed") or []]
    lines += [f"  put back: {('column ' + p['column']) if 'id' not in p else p['id'] + ' ' + p['column']}" for p in edit.get("put_back") or []]
    lines += [f"  column {what}: {', '.join(names)}" for what, names in (edit.get("columns") or {}).items()]
    return lines + (["  rows in a different order"] if edit.get("reordered") else []) + (["  other rows changed"] if edit.get("other_rows") else [])


def _waiting_item_lines(out: dict) -> list[str]:
    return [f"Waiting to be added to the {w['list']} list: {w['item']} ({w['why']})" for w in out.get("backlog_waiting") or []]


def _list_change(out: dict, done: str) -> str:
    if out.get("held"):
        return f"Recorded, and waiting to be added: {out['why']}."
    if out.get("finished"):
        return "\n".join(["Nothing changed: an earlier job finished what this changes.",
                          *(f"  {f['id']} {f['item']} (finished by {f['finished_by']}{', ' + f['title'] if f.get('title') else ''})" for f in out["finished"]),
                          "Repeat with --finished reopen, or --finished leave."])
    if out.get("edits"):
        return "\n".join(["Nothing moved: a list was edited since it was last accepted.",
                          *(line for i, e in out["edits"].items() for line in [f"{i}:", *_edit_lines(e)]),
                          'Repeat with --accept-edits "<the owner\'s words>" to use those edits.'])
    if out.get("edited"):
        return "\n".join(["Nothing changed: the list was edited since it was last accepted.", *_edit_lines(out["edited"]),
                          'Repeat with --accept-edits "<the owner\'s words>" to use those edits.'])
    lines = [f"{done}: {i['id']} {i['item']}" for i in out.get("items") or []] or ["Nothing to change."] if not out.get("accepted_edits") or out.get("items") \
        else []
    if out.get("accepted_edits"):
        lines += ["Accepted the owner's edits:", *_edit_lines(out["accepted_edits"])]
    if out.get("written"):
        lines.append(f"Added items that were waiting: {', '.join(out['written'])}")
    if out.get("columns_left_out"):
        lines.append(f"Columns not taken over: {', '.join(out['columns_left_out'])}")
    if out.get("created"):
        lines.append(f"The list is {out['path']}")
    lines += [f"Ask the owner: {r['title'] or r['run']} works from the item as it was: {r['item']} (`baton decide {r['run']} {r['ref']} use|keep`)"
              for r in out.get("raised") or []]
    return "\n".join(lines)


@backlog_app.callback()
def backlog(ctx: typer.Context, list_id: ListOpt = "project", as_json: JsonOpt = False) -> None:
    """Show a list of ideas and requirements, and any edit of it not confirmed yet."""
    if ctx.invoked_subcommand is not None:
        return
    out = _call(as_json, lambda: _api().backlog(list_id))
    lines = [f"{i['id']} [{i['status']}{', requirement' if i.get('kind') else ''}] {i['item']}" + (f" (about: {i['about']})" if i.get("about") else "")
             + (" (worded by the assistant, confirmed by the owner)" if i.get("source") == "talk" else "")
             + (f" (taken on by {i['taken_by']['title'] or i['taken_by']['run']})" if i.get("taken_by") else "")
             for i in out["items"]]
    if not lines:
        lines = ["The owner did not want a list here." if out["state"] == "declined" else "No list yet; the first item creates it."
                 if out["state"] == "none" else "The list has no accepted items yet."]
    lines += ["Can't use the file: " + p for p in out.get("problems") or []]
    if out.get("edited"):
        lines += ["Edited since it was last accepted:", *_edit_lines(out["edited"])]
    lines += _waiting_item_lines(out)
    if out.get("old_notes"):
        lines.append(f"{out['old_notes']['path']} holds {out['old_notes']['notes']} notes that could be brought in (--from).")
    _done(out, as_json, "\n".join(lines))


@backlog_app.command("add")
def backlog_add(
    text: Annotated[Optional[str], typer.Argument(help="The owner's words, verbatim.")] = None,
    to: Annotated[str, typer.Option("--to", help="Which list: project, the project's own, or the id of a body of work that keeps one.")] = "project",
    requirement: Annotated[bool, typer.Option("--requirement", help="The owner said it is a requirement.")] = False,
    about: Annotated[Optional[str], typer.Option("--about", help="The part of the work it concerns.")] = None,
    from_file: Annotated[Optional[str], typer.Option("--from", help="Add every item of a file: a CSV (one per row), a text file (one per line), or an old notes.md (one per note).")] = None,
    source: Annotated[Optional[str], typer.Option("--source", help="talk: the Director worded it, from talking with the owner. Needs --confirmed.")] = None,
    confirmed: Annotated[Optional[str], typer.Option("--confirmed", help="The owner's yes to an item the Director worded, in their words.")] = None,
    detail_of: Annotated[Optional[str], typer.Option("--detail-of", help="The item of the list this one says more about, such as P3.")] = None,
    accept_edits: EditsOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Add an item in the owner's words; the first one creates the list."""
    out = _call(as_json, lambda: _api().backlog_add(text, to, kind="requirement" if requirement else None, about=about, from_file=from_file,
                                                    accept_edits=accept_edits, source=source, confirmed=confirmed, detail_of=detail_of))
    _done(out, as_json, _list_change(out, "Added"))


@backlog_app.command("move")
def backlog_move(
    items: Annotated[list[str], typer.Argument(help="The items' ids on the project's list, such as P3 P5.")],
    to: Annotated[str, typer.Option("--to", help="The body of work whose own list they go to.")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    keep_open: Annotated[bool, typer.Option("--keep-open", help="A requirement that applies to more than one body of work: give it to this one and keep it open on the project's list.")] = False,
    accept_edits: EditsOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Move items of the project's list to a body of work's own list."""
    out = _call(as_json, lambda: _api().backlog_move(items, to, note, keep_open=keep_open, accept_edits=accept_edits))
    lines = [f"{a} is now {b} on the {to} list" for a, b in (out.get("moved") or {}).items()]
    _done(out, as_json, "\n".join([*lines, *(_list_change({**out, "items": out.get("items")}, "Moved").splitlines()[len(lines):] if lines else [_list_change(out, "Moved")])]))


@backlog_app.command("close")
def backlog_close(
    item: Annotated[str, typer.Argument(help="The item's id, such as P3.")],
    status: Annotated[str, typer.Argument(help="done | dropped")],
    note: Annotated[str, typer.Option("--note", help="The owner's reason, recorded verbatim as the item's comment.")],
    list_id: ListOpt = "project",
    accept_edits: EditsOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Mark an item done or dropped."""
    out = _call(as_json, lambda: _api().backlog_close(item, status, note, list_id, accept_edits=accept_edits))
    _done(out, as_json, _list_change(out, status.capitalize()))


@backlog_app.command("mark")
def backlog_mark(
    items: Annotated[list[str], typer.Argument(help="The items' ids, such as P3 P5.")],
    requirement: Annotated[str, typer.Option("--requirement", help="yes | no")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    list_id: ListOpt = "project",
    accept_edits: EditsOpt = None,
    finished: FinishedOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Mark items as requirements, or as not."""
    if requirement not in ("yes", "no"):
        _fail(as_json, EXIT_USAGE, "usage.requirement", f"--requirement is yes or no, not {requirement!r}")
    out = _call(as_json, lambda: _api().backlog_mark(items, requirement == "yes", note, list_id, accept_edits=accept_edits, finished=finished))
    _done(out, as_json, _list_change(out, "A requirement" if requirement == "yes" else "Not a requirement"))


@backlog_app.command("accept")
def backlog_accept(
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    list_id: ListOpt = "project",
    finished: FinishedOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Accept the owner's own edits of the list, once they confirmed them (a deleted row stays, as dropped)."""
    out = _call(as_json, lambda: _api().backlog_accept(note, list_id, finished=finished))
    _done(out, as_json, _list_change(out, "Accepted"))


@backlog_app.command("check")
def backlog_check(
    result: Annotated[bool, typer.Option("--result", help="In a script gate: check the list the step being verified returned (BATON_RUN_ID, BATON_STEP_PATH).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Gate helper: a job's update of its body of work's list closes, explains and adds items as its result says, and changes nothing else (exit 0 when it does)."""
    from .backlog import check_update
    from .launcher import find_project
    from .project import Project

    run_id, step_path = os.environ.get("BATON_RUN_ID"), os.environ.get("BATON_STEP_PATH")
    root = _opts.project or find_project(Path.cwd())
    if not result or not run_id or not step_path or root is None:
        _fail(as_json, EXIT_USAGE, "backlog.check_usage", "--result runs in a script gate, in the project, with BATON_RUN_ID and BATON_STEP_PATH set")
    problems = _call(as_json, lambda: {"problems": check_update(Project.open(Path(root)).context(run_id), step_path)})["problems"]
    _emit({"ok": not problems, "problems": problems}, as_json, "".join(f"ERROR {p}\n" for p in problems) or "The list changed as the result says.")
    raise typer.Exit(EXIT_PROBLEM if problems else EXIT_OK)


@backlog_app.command("talk")
def backlog_talk(
    answer: Annotated[str, typer.Argument(help="yes | no")],
    note: Annotated[str, typer.Option("--note", help="The owner's answer, recorded verbatim.")],
    as_json: JsonOpt = False,
) -> None:
    """Record whether the owner wants to talk their ideas through first; a yes prints the guide to that conversation."""
    out = _call(as_json, lambda: _api().backlog_talk(answer, note))
    _done(out, as_json, out.get("guide") or "Recorded: the owner did not want to talk the ideas through.")


@backlog_app.command("decline")
def backlog_decline(
    note: Annotated[str, typer.Option("--note", help="The owner's answer, recorded verbatim.")],
    list_id: ListOpt = "project",
    old_notes: Annotated[bool, typer.Option("--old-notes", help="The no was to bringing an old notes file into the list.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Record that the owner does not want the list you offered, so nobody offers it again."""
    out = _call(as_json, lambda: _api().backlog_decline(note, list_id, old_notes=old_notes))
    _done(out, as_json, "Recorded. It will not be offered again; the owner can still ask for it.")


def _document_line(d: dict) -> str:
    src = d["source"]
    where = (f"from {src['run']} ({src['step']}.{src['artifact']})" if src["kind"] == "deliverable"
             else f"attested ({src.get('decision_id')})")
    state = {"unchanged": "", "edited": "; edited since accepted", "deleted": "; deleted"}[d["state"]]
    return f"{d['path']}: {d['kind']} v{d['version']}, {where}, accepted {d['accepted_at']}{state}"


@app.command()
def documents(as_json: JsonOpt = False) -> None:
    """The project's documents: deliverables accepted steps published, and files the owner attested."""
    out = _call(as_json, lambda: _api().documents())
    lines = [_document_line(d) for d in out["documents"]] or ["No project documents yet."]
    for s in out.get("saved_drafts") or []:  # drafts of ended runs (Decision 0238 Q6)
        where = "put back as accepted" if s["restored"] else "left as it is: " + "; ".join(s["uncertain"] or ["nothing to put back"])
        lines.append(f"Saved draft of {s['path']} from run {s['run']} ({s['cause']}); {where}. "
                     f"baton recovery {s['ref']} restore|discard --note \"...\"")
    _done(out, as_json, "\n".join(lines))


def _bundle_line(b: dict) -> str:
    who = b["steward"].get("name") or b["steward"]["workstream"]
    acc = b.get("accepted")
    ver = f"version {acc['version']} (tree {acc['tree'][:12]}, commit {acc['commit'][:12]})" if acc else "no version yet"
    lines = [f"{b['id']}: {b['path']}/, kept by {who}; {ver}; {b['state']}"]
    g = b.get("grant")
    if g:
        h = g["holder"]
        at = f"{h['step']} attempt {h['attempt']}" if h.get("attempt") else h["step"]
        lines.append(f"  being written by run {h['run']} ({at}) since {g['since']}; writer {g['writer']}, last active {g['last_activity']}, "
                     f"{len(g['edits_since_accepted'])} file(s) edited" + ("; STALLED: the owner decides (baton grant ...)" if g["stalled"] else ""))
    for r in b.get("recovery") or []:
        lines.append(f"  recovered edits {r['ref']} ({r['cause']}, {len(r['files'])} file(s)): baton recovery <ref> discard|restore")
    if b.get("restore_pending"):
        lines.append(f"  holds the edits put back from {b['restore_pending']}; the next job that writes starts from them")
    return "\n".join(lines)


@app.command()
def obligations(
    recipe: Annotated[str | None, typer.Argument(help="The version to compare: id@version, or an id for its newest.")] = None,
    workstream: Annotated[str | None, typer.Option("--workstream", help="Compare for this body of work, against the version it uses now.")] = None,
    source: Annotated[str | None, typer.Option("--source", help="A recipe package not vendored yet, to see before vendoring it.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """What a recipe version changes for the records each body of work keeps, hands on and reads (read-only)."""
    out = _call(as_json, lambda: _api().obligations(recipe, workstream, source))
    _done(out, as_json, out["text"])


@app.command()
def bundles(as_json: JsonOpt = False) -> None:
    """The project's bundles: sets of files accepted together, who keeps each, and its accepted version."""
    out = _call(as_json, lambda: _api().bundles())
    _done(out, as_json, "\n".join(_bundle_line(b) for b in out["bundles"]) or "No bundles yet.")


@app.command()
def grant(
    bundle: Annotated[str, typer.Argument(help="The bundle, by id or folder (see baton bundles).")],
    action: Annotated[str, typer.Argument(help="resume (the job keeps writing), recover (keep its edits aside) or revoke.")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    stopped: Annotated[bool, typer.Option("--stopped", help="The owner confirms the writer has stopped (needed to revoke when Baton cannot tell).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """The owner's choice about the job writing a bundle (owner-approved): resume, recover its edits, or revoke."""
    out = _call(as_json, lambda: _api().grant(bundle, action, note, stopped=stopped))
    extra = f"; edits kept under {out['recovery_ref']}" if out.get("recovery_ref") else ""
    _done(out, as_json, f"{action.capitalize()}: the grant on {out['bundle']} held by run {out['run_id']} ({out['decision_id']}){extra}.")


@app.command()
def recovery(
    ref: Annotated[str, typer.Argument(help="Recovered edits, as `baton bundles` lists them (refs/baton/recovery/...).")],
    action: Annotated[str, typer.Argument(help="discard, or restore (put them back for the next job that writes the bundle).")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    as_json: JsonOpt = False,
) -> None:
    """Dispose of recovered edits to a bundle (owner-approved): discard them, or restore them for the next job."""
    out = _call(as_json, lambda: _api().recovery(ref, action, note))
    _done(out, as_json, f"{action.capitalize()}d {out['ref']} ({out['decision_id']}).")


@app.command()
def handover(
    bundle: Annotated[str, typer.Argument(help="The bundle, by id or folder (see baton bundles).")],
    to: Annotated[str, typer.Option("--to", help="The body of work that keeps it from now on.")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    as_json: JsonOpt = False,
) -> None:
    """Hand a bundle to another body of work (owner-approved): only its jobs write it from now on."""
    out = _call(as_json, lambda: _api().handover(bundle, to, note))
    extra = f"\n{out['previous_keeps']['notice']}" if out.get("previous_keeps") else ""
    _done(out, as_json, f"Handed {out['bundle']} from {out['from']} to {out['to']} ({out['decision_id']}).{extra}")


@app.command()
def attest(
    path: Annotated[str, typer.Argument(help="A file in the project, relative to its root.")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    as_json: JsonOpt = False,
) -> None:
    """Record the owner's attestation of a project file, so processes can build on it (owner-approved)."""
    out = _call(as_json, lambda: _api().attest(path, note))
    _done(out, as_json, f"Attested {_document_line(out['document'])}")


guides_app = typer.Typer(invoke_without_command=True, help="Guidance documents a quick run follows: shipped and the project's own (§5.7).")
app.add_typer(guides_app, name="guides")


@guides_app.callback()
def guides(ctx: typer.Context, as_json: JsonOpt = False) -> None:
    """List the guides a quick run may follow: the project's own (guides/) and the shipped ones."""
    if ctx.invoked_subcommand is None:
        out = _call(as_json, lambda: _api().guides())
        lines = [f"{g['id']}@{g['version']} ({g['where']}): {g['title']}. Produces {g['produces']}" for g in out["guides"]]
        lines += [f"NOT A GUIDE {p['path']}: {'; '.join(p['problems'])}" for p in out["problems"]]
        _done(out, as_json, "\n".join(lines) or "No guides.")


@guides_app.command("copy")
def guides_copy(
    guide_id: Annotated[str, typer.Argument(help="A shipped guide's id, as `baton guides` lists it.")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    as_json: JsonOpt = False,
) -> None:
    """Copy a shipped guide into the project's guides/ and record the owner's attestation of it (owner-approved)."""
    out = _call(as_json, lambda: _api().guides_copy(guide_id, note))
    _done(out, as_json, f"Copied {guide_id} to {out['guide']['path']}; attested {_document_line(out['document'])}")


@guides_app.command("check")
def guides_check(
    file: Annotated[Optional[Path], typer.Argument(help="A guide file to check.")] = None,
    artifact: Annotated[Optional[str], typer.Option("--artifact", help="In a script gate: check this artifact of the step being verified (BATON_RUN_ID, BATON_STEP_PATH).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Gate helper: a file, or a step's submitted artifact, is a valid guide (front matter, the four sections, no vendor names)."""
    from . import guides as guides_mod
    from .launcher import find_project

    if (file is None) == (artifact is None):
        _fail(as_json, EXIT_USAGE, "guides.check_usage", "give a guide file or --artifact <name>, not both")
    if artifact is not None:
        run_id, step_path = os.environ.get("BATON_RUN_ID"), os.environ.get("BATON_STEP_PATH")
        root = _opts.project or find_project(Path.cwd())
        if not run_id or not step_path or root is None:
            _fail(as_json, EXIT_USAGE, "guides.check_usage", "--artifact runs in a script gate, in the project, with BATON_RUN_ID and BATON_STEP_PATH set")
        c = guides_mod.check_artifact(Path(root), run_id, step_path, artifact)
        where = f"{step_path}.{artifact}"
    else:
        c = guides_mod.check_file(file)
        where = str(file)
    problems = c.problems
    _emit({"ok": not problems, "problems": problems, **({"guide": c.guide.summary()} if c.guide else {})}, as_json,
          "".join(f"ERROR {where}: {p}\n" for p in problems) or f"{where}: a valid guide")
    raise typer.Exit(EXIT_PROBLEM if problems else EXIT_OK)


@app.command()
def feedback(
    kind: Annotated[str, typer.Argument(help="friction | skipped_step | waste | confusing | baton_problem")],
    text: Annotated[str, typer.Argument(help="What happened.")],
    run: Annotated[Optional[str], typer.Option("--run", help="The run it concerns.")] = None,
    step: Annotated[Optional[str], typer.Option("--step", help="The step it concerns.")] = None,
    gate: Annotated[Optional[str], typer.Option("--gate", help="skipped_step: the gate skipped (index or type).")] = None,
    informed_owner: Annotated[bool, typer.Option("--informed-owner", help="skipped_step: the owner was told at the time.")] = False,
    fix_in: Annotated[Optional[str], typer.Option("--fix-in", help="Where the fix lives: local_wording | local_preference | local_settings | recipe_shape | upstream.")] = None,
    evidence: Annotated[Optional[list[str]], typer.Option("--evidence", help="An event seq or attempt path that shows it (repeatable).")] = None,
    owner_words: Annotated[Optional[str], typer.Option("--owner-words", help="What the owner said, verbatim.")] = None,
    director_harness: Annotated[Optional[str], typer.Option("--director-harness", help="About the Director's behaviour: the Director's harness.")] = None,
    director_model: Annotated[Optional[str], typer.Option("--director-model", help="About the Director's behaviour: the Director's model.")] = None,
    clarified_before: Annotated[Optional[str], typer.Option("--clarified-before", help="confusing: the wording that confused the owner.")] = None,
    clarified_after: Annotated[Optional[str], typer.Option("--clarified-after", help="confusing: the rewording that got them unstuck.")] = None,
    owner_reply: Annotated[Optional[str], typer.Option("--owner-reply", help="confusing: the owner's answer to \"Is that clearer?\".")] = None,
    report: Annotated[Optional[str], typer.Option("--report", help="The repro bundle written for it (baton report).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Record process feedback, a case; a skipped blocking gate or approval is surfaced to the owner at once."""
    out = _call(as_json, lambda: _api().feedback(
        kind, text, run, step, gate, informed_owner, fix_in=fix_in, evidence=evidence, owner_words=owner_words,
        director_harness=director_harness, director_model=director_model, clarified_before=clarified_before,
        clarified_after=clarified_after, owner_reply=owner_reply, report=report))
    lines = [f"Recorded feedback (seq {out['seq']})."] + _pending_lines(out)
    _done(out, as_json, "\n".join(lines))


@app.command("report")
def report_cmd(
    run: Annotated[str, typer.Argument(help="The run that hit the problem.")],
    step: Annotated[Optional[str], typer.Argument(help="The step it concerns.")] = None,
    case: Annotated[Optional[int], typer.Option("--case", help="The case (process feedback seq) it reports.")] = None,
    title: Annotated[Optional[str], typer.Option("--title", help="A short title for the report.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Write a repro bundle for a Baton problem under .baton/reports/: a report to complete and the redacted evidence."""
    out = _call(as_json, lambda: _api().report(run, step, case, title))
    _done(out, as_json, f"Wrote {out['report']} and {len(out['files'])} redacted files in {out['path']}/bundle/; complete its sections.")


# ---------------------------------------------------------------------------
# The Director surface: explain, action permissions, MCP (§10.6, §13.2, §13.7)
# ---------------------------------------------------------------------------


@app.command()
def explain(run: Annotated[str, typer.Argument(help="Run id.")], as_json: JsonOpt = False) -> None:
    """Process facts only: what is done, where the run is, what remains at this level and what other levels would change."""
    out = _call(as_json, lambda: _api().explain(run))
    _done(out, as_json, out["text"])


ApprovedOpt = Annotated[bool, typer.Option("--approved", help="The owner approved this `ask` action (with --note).")]
NoteOpt = Annotated[Optional[str], typer.Option("--note", help="With --approved: the owner's words, recorded verbatim.")]


def _permit_text(out: dict, what: str) -> str:
    if not out["granted"]:
        return f"{what}: the owner's approval is needed ({out['action']}, rule ask).\n{out['message']}"
    how = f"approved by the owner ({out['decision_id']})" if out["permission"] == "approved" else "allowed"
    return f"{what}: {how}."


@app.command()
def push(approved: ApprovedOpt = False, note: NoteOpt = None, as_json: JsonOpt = False) -> None:
    """Push the current branch, if project.yaml permissions allow this kind of change (docs only, verified, other)."""
    out = _call(as_json, lambda: _api().push(approved=approved, note=note))
    if out.get("reason") == "nothing to push":
        _done(out, as_json, "Nothing to push.")
    text = _permit_text(out, f"Push of {len(out['commits'])} commit(s) to {out['remote']}/{out['branch']} [{out['category'].replace('_', '-')}]")
    if out.get("pushed"):
        text += "\nPushed."
    _done(out, as_json, text)


@app.command()
def permission(
    action: Annotated[str, typer.Argument(help="tag | merge | deploy | force_push")],
    detail: Annotated[Optional[str], typer.Option("--detail", help="What exactly will be done (recorded).")] = None,
    approved: ApprovedOpt = False,
    note: NoteOpt = None,
    as_json: JsonOpt = False,
) -> None:
    """Check (and record) an action the Director takes outside the runtime: allow, ask (exit 4) or deny (exit 1)."""
    out = _call(as_json, lambda: _api().permission(action.replace("-", "_"), detail, approved=approved, note=note))
    _done(out, as_json, _permit_text(out, action))


# ---------------------------------------------------------------------------
# Project policy (§13.7; Decisions 0143, 0151, 0153)
# ---------------------------------------------------------------------------

policy_app = typer.Typer(invoke_without_command=True, help="The project's policy: rating floors, governing recipes, release authority (permissions).")
app.add_typer(policy_app, name="policy")


def _policy_text(out: dict) -> str:
    lines = []
    if out.get("changes"):
        lines.append(f"Recorded ({out['decision_id']}): " + "; ".join(
            f"{c['key']} {c['before'] if c['before'] is not None else '(none)'} -> {c['after'] if c['after'] is not None else '(removed)'}"
            for c in out["changes"]))
    for r in out["rules"]:
        who = r["decision_id"] or ("set by init" if (r.get("actor") or "").endswith(":init") else "not recorded")
        lines.append(f"{r['key']}: {r['value']}  ({who})")
    un = out.get("unconfirmed")
    if un:
        lines.append(f"NOTE: {un['message']}.")
        lines += [f"  {d['key']}: recorded {d['before']}, file {d['after']}" for d in un.get("differences") or []]
    return "\n".join(lines)


@policy_app.callback()
def policy(ctx: typer.Context, as_json: JsonOpt = False) -> None:
    """Show the policy in force, each rule with the owner's decision that last changed it."""
    if ctx.invoked_subcommand is None:
        out = _call(as_json, lambda: _api().policy())
        _done(out, as_json, _policy_text(out))


def _pairs(as_json: bool, values: list[str], what: str, *, last: bool = False) -> list[tuple[str, str]]:
    out = []
    for v in values:
        k, sep, val = v.rpartition("=") if last else v.partition("=")
        if not sep or not k.strip() or not val.strip():
            _fail(as_json, EXIT_USAGE, "usage.policy", f"{what} takes KEY=VALUE, got {v!r}")
        out.append((k.strip(), val.strip()))
    return out


def _floor_key(as_json: bool, key: str) -> tuple[str, str]:
    recipe, sep, axis = key.partition(".")
    if not sep or not recipe or not axis:
        _fail(as_json, EXIT_USAGE, "usage.policy", f"a floor is RECIPE.AXIS (or *.AXIS), got {key!r}")
    return recipe, axis


@policy_app.command("set")
def policy_set(
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    floor: Annotated[Optional[list[str]], typer.Option("--floor", help="RECIPE.AXIS=VALUE (RECIPE may be *; a one-axis recipe's axis is level).")] = None,
    remove_floor: Annotated[Optional[list[str]], typer.Option("--remove-floor", help="RECIPE.AXIS")] = None,
    governing: Annotated[Optional[list[str]], typer.Option("--governing", help="\"KIND OF WORK=RECIPE\"")] = None,
    remove_governing: Annotated[Optional[list[str]], typer.Option("--remove-governing", help="KIND OF WORK")] = None,
    permission: Annotated[Optional[list[str]], typer.Option("--permission", help="ACTION=allow|ask|deny (push.docs-only, push.after-verified, push.other, tag, force-push, merge, deploy).")] = None,
    person_steps: Annotated[Optional[str], typer.Option("--person-steps", help="Who does the steps for a person: owner, or the name of the person who will.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Change the policy with the owner's words; recorded, written to project.yaml and committed."""
    floors: dict[str, dict[str, str | None]] = {}
    for k, v in _pairs(as_json, floor or [], "--floor"):
        r, a = _floor_key(as_json, k)
        floors.setdefault(r, {})[a] = v
    for k in remove_floor or []:
        r, a = _floor_key(as_json, k)
        floors.setdefault(r, {})[a] = None
    gov: dict[str, str | None] = dict(_pairs(as_json, governing or [], "--governing", last=True))
    gov.update({w: None for w in remove_governing or []})
    perms = {k.replace("-", "_"): v for k, v in _pairs(as_json, permission or [], "--permission")}
    if not (floors or gov or perms or person_steps):
        _fail(as_json, EXIT_USAGE, "usage.policy",
              "nothing to change: give --floor, --remove-floor, --governing, --remove-governing, --permission or --person-steps")
    out = _call(as_json, lambda: _api().policy_set(note, floors=floors or None, governing=gov or None, permissions=perms or None,
                                                   person_steps=person_steps))
    _warn(out, as_json)
    _done(out, as_json, _policy_text(out))


@policy_app.command("confirm")
def policy_confirm(
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    as_json: JsonOpt = False,
) -> None:
    """Record project.yaml's policy, edited by hand or never recorded, as the owner's decision."""
    out = _call(as_json, lambda: _api().policy_confirm(note))
    _warn(out, as_json)
    _done(out, as_json, _policy_text(out))


# ---------------------------------------------------------------------------
# Workstreams (§4.3, §13.1; Decisions 0204, 0205, 0208)
# ---------------------------------------------------------------------------

workstream_app = typer.Typer(help="Change a body of work the project names (a workstream), with the owner's words.")
app.add_typer(workstream_app, name="workstream")


def _workstreams_text(out: dict) -> str:
    lines = []
    if out.get("changes"):
        lines.append(f"Recorded ({out['decision_id']}): " + "; ".join(
            f"{c['workstream']} {c['key']} {c['before'] if c['before'] is not None else '(none)'} -> "
            f"{c['after'] if c['after'] is not None else '(removed)'}" for c in out["changes"]))
    for w in out["workstreams"]:
        lines.append(f"{w['id']}: {w['name']}  [{w['recipe']}]  ({w['decision_id'] or 'not recorded'})")
        if w.get("description"):
            lines.append(f"  {w['description']['summary']}")
        for c in w.get("consumes") or []:
            used, latest = (c.get("used") or {}).get("version"), (c.get("latest") or {}).get("version")
            lines.append(f"  {c['role']} from {c['from']}: used version {used or '-'}, newest {latest or '-'}" + (" (newer available)" if c["newer"] else ""))
        if w["records"]:
            lines.append(f"  keeps: {', '.join(w['records'])}")
        for role, b in w["bind"].items():
            lines.append(f"  {role} from " + (b["from"] if "from" in b else ", ".join(b["documents"])))
        if w["paths"]:
            lines.append("  paths: " + ", ".join(f"{k}={v}" for k, v in w["paths"].items()))
    if not out["workstreams"]:
        lines.append("No workstreams yet: each job keeps to itself until one is named.")
    un = out.get("unconfirmed")
    if un:
        lines.append(f"NOTE: {un['message']}.")
        lines += [f"  {d['workstream']} {d['key']}: recorded {d['before']}, file {d['after']}" for d in un.get("differences") or []]
    return "\n".join(lines)


@app.command("workstreams")
def workstreams_cmd(as_json: JsonOpt = False) -> None:
    """List the project's bodies of work (workstreams), each with the owner's decision that last changed it."""
    out = _call(as_json, lambda: _api().workstreams())
    _done(out, as_json, _workstreams_text(out))


@workstream_app.command("set")
def workstream_set(
    workstream: Annotated[str, typer.Argument(help="The workstream's id, e.g. firmware.")],
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    name: Annotated[Optional[str], typer.Option("--name", help="The owner's own name for this body of work.")] = None,
    recipe: Annotated[Optional[str], typer.Option("--recipe", help="RECIPE or RECIPE@VERSION (a vendored version).")] = None,
    record: Annotated[Optional[list[str]], typer.Option("--record", help="An optional record to keep, from its next job.")] = None,
    no_record: Annotated[Optional[list[str]], typer.Option("--no-record", help="An optional record to stop keeping.")] = None,
    bind: Annotated[Optional[list[str]], typer.Option("--bind", help="ROLE=PATH[,PATH...]: documents bound at each job's start.")] = None,
    bind_from: Annotated[Optional[list[str]], typer.Option("--bind-from", help="ROLE=WORKSTREAM.ROLE: another body of work's record.")] = None,
    unbind: Annotated[Optional[list[str]], typer.Option("--unbind", help="ROLE: remove a standing binding.")] = None,
    path: Annotated[Optional[list[str]], typer.Option("--path", help="KEY=VALUE: overlays paths.KEY for its jobs.")] = None,
    remove_path: Annotated[Optional[list[str]], typer.Option("--remove-path", help="KEY")] = None,
    remove: Annotated[bool, typer.Option("--remove", help="Remove the workstream from the configuration.")] = False,
    from_run: Annotated[Optional[str], typer.Option("--from-run", help="RUN: name the work that run belongs to; its earlier jobs join the new workstream.")] = None,
    approved: Annotated[bool, typer.Option("--approved", help="The owner saw what a new recipe version changes for its records and accepts it.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Create or change a workstream with the owner's words; recorded, written to project.yaml and committed."""
    binds: dict[str, dict | None] = {k: {"documents": [p.strip() for p in v.split(",") if p.strip()]}
                                     for k, v in _pairs(as_json, bind or [], "--bind")}
    binds.update({k: {"from": v} for k, v in _pairs(as_json, bind_from or [], "--bind-from")})
    binds.update({r: None for r in unbind or []})
    paths: dict[str, str | None] = dict(_pairs(as_json, path or [], "--path"))
    paths.update({k: None for k in remove_path or []})
    out = _call(as_json, lambda: _api().workstream_set(workstream, note, name=name, recipe=recipe, records_on=record or None,
                                                       records_off=no_record or None, bind=binds or None, paths=paths or None,
                                                       remove=remove, from_run=from_run, approved=approved))
    _done(out, as_json, _adoption_or(out))


@workstream_app.command("confirm")
def workstream_confirm(
    note: Annotated[str, typer.Option("--note", help="The owner's words, recorded verbatim.")],
    approved: Annotated[bool, typer.Option("--approved", help="The owner saw what a new recipe version changes for its records and accepts it.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Record project.yaml's workstreams, edited by hand, as the owner's decision."""
    out = _call(as_json, lambda: _api().workstream_confirm(note, approved=approved))
    _done(out, as_json, _adoption_or(out))


def _adoption_or(out: dict) -> str:
    """A body of work's change, or, when it would adopt a version that changes its records, the report and what to do."""
    if out.get("needs_owner"):
        return f"{out['message']}\n{_obligations_text(out['obligations'])}"
    text = _workstreams_text(out)
    if out.get("obligations", {}).get("needs_decision"):
        text += "\nAdopted: " + ", ".join(f"{w.get('name') or w['workstream']} now follows {w['to']}" for w in out["obligations"]["workstreams"])
    return text


@app.command()
def mcp(
    http: Annotated[bool, typer.Option("--http", help="Serve streamable HTTP instead of stdio (needs a token in ~/.baton/mcp.yaml).")] = False,
    host: Annotated[str, typer.Option("--host", help="With --http: loopback address to bind.")] = "127.0.0.1",
    port: Annotated[int, typer.Option("--port", help="With --http: port.")] = 8765,
) -> None:
    """Serve the Director API as MCP tools: over stdio (started by the harness), or over HTTP on loopback (started by the owner)."""
    try:
        from . import mcp_server
    except ImportError as e:
        _fail(False, EXIT_PROBLEM, "mcp.missing", f"the MCP server needs the optional extra: pip install 'baton[mcp]' ({e})")
    try:
        if http:
            mcp_server.serve_http(_opts.project, _opts.director, host=host, port=port)
        else:
            mcp_server.serve_stdio(_opts.project, _opts.director)
    except EngineError as e:
        _fail(False, EXIT_PROBLEM, e.code, str(e))


# ---------------------------------------------------------------------------
# The worker resource manager (§6.4, 0077): machine scope, no project needed
# ---------------------------------------------------------------------------

recipe_app = typer.Typer(no_args_is_help=True, help="Checks for a recipe being built (§5.3).")
app.add_typer(recipe_app, name="recipe")


@recipe_app.command("check")
def recipe_check(
    package: Annotated[Path, typer.Argument(help="The recipe folder to check.")],
    ledger: Annotated[Path, typer.Option("--ledger", help="The requirements ledger (JSON).")],
    require_discovery: Annotated[bool, typer.Option("--require-discovery", help="The ledger file must carry `discovery` records (Decision 0141).")] = False,
    require_handoff: Annotated[bool, typer.Option("--require-handoff", help="The ledger file must carry the design's `continuity` and `handoff` (Decision 0203).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Gate helper: no open ledger entry, every confirmed entry has the owner's words, no instance fact in the recipe, discovery recorded and handed on, and the handoff built as designed."""
    from . import recipe_check as rc

    problems = rc.check(package, ledger, require_discovery, require_handoff)
    _emit({"ok": not problems, "problems": problems}, as_json, "".join(f"ERROR {p}\n" for p in problems))
    raise typer.Exit(EXIT_PROBLEM if problems else EXIT_OK)


@recipe_app.command("baselines")
def recipe_baselines(
    package: Annotated[Path, typer.Argument(help="The recipe folder to write baselines.json into.")],
    projects: Annotated[Optional[list[Path]], typer.Option("--project", help="A project whose completed runs of this recipe to use (repeatable; default: this project).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Write the recipe's baselines.json: each step's medians over the completed runs of this recipe (§5.1, §12.4)."""
    import json as _json
    from datetime import date

    from . import baselines
    from .launcher import find_project
    from .recipe import RecipeError, load_recipe
    from .store import Store

    try:
        name = load_recipe(package).recipe.id
    except RecipeError as e:
        _fail(as_json, EXIT_PROBLEM, "recipe.invalid", str(e))
    roots = list(projects or [])
    if not roots:
        here = _opts.project or find_project(Path.cwd())
        if here is None:
            _fail(as_json, EXIT_USAGE, "recipe.baselines_usage", "run it in a project, or name one or more with --project")
        roots = [Path(here)]
    runs = []
    for root in roots:
        if not (Path(root) / ".baton").is_dir():
            _fail(as_json, EXIT_USAGE, "recipe.baselines_usage", f"{root} is not a Baton project")
        with Store(Path(root)) as store:
            for rid in store.run_ids():
                events = store.run(rid).events()
                if events and events[0].type == "run_started" and str(events[0].data.get("recipe") or "").split("@")[0] == name:
                    runs.append((events, Path(store.run_dir(rid))))
    doc = baselines.derive(runs, [Path(r).resolve().name for r in roots], date.today().isoformat())
    out = Path(package) / baselines.BASELINES_FILE
    out.write_text(_json.dumps(doc, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    d = doc["derived"]
    _emit({"ok": True, "path": str(out), "steps": len(doc["steps"]), **d}, as_json,
          f"{out}: {len(doc['steps'])} steps from {d['runs']} completed runs\n")


@recipe_app.command("check-guesses")
def recipe_check_guesses(
    ledger: Annotated[Optional[Path], typer.Argument(help="A requirements ledger (JSON) to check.")] = None,
    result: Annotated[bool, typer.Option("--result", help="In a script gate: check the ledger in the result of the step being verified (BATON_RUN_ID, BATON_STEP_PATH).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Gate helper: no choice that is the owner's is still a guess (no `decision` entry is `inferred`)."""
    from . import recipe_check as rc
    from .launcher import find_project

    if (ledger is None) == (not result):
        _fail(as_json, EXIT_USAGE, "recipe.check_guesses_usage", "give a ledger file or --result, not both")
    if result:
        run_id, step_path = os.environ.get("BATON_RUN_ID"), os.environ.get("BATON_STEP_PATH")
        root = _opts.project or find_project(Path.cwd())
        if not run_id or not step_path or root is None:
            _fail(as_json, EXIT_USAGE, "recipe.check_guesses_usage", "--result runs in a script gate, in the project, with BATON_RUN_ID and BATON_STEP_PATH set")
        problems = rc.check_guesses_result(Path(root), run_id, step_path)
        where = f"{step_path} of {run_id}"
    else:
        problems = rc.check_guesses_file(ledger)
        where = str(ledger)
    _emit({"ok": not problems, "problems": problems}, as_json,
          "".join(f"ERROR {p}\n" for p in problems) or f"{where}: no choice is a guess")
    raise typer.Exit(EXIT_PROBLEM if problems else EXIT_OK)


@recipe_app.command("check-handoff")
def recipe_check_handoff(
    result: Annotated[bool, typer.Option("--result", help="In a script gate: check the handoff in the result of the step being verified (BATON_RUN_ID, BATON_STEP_PATH).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Gate helper: a design's records name real stages and ledger entries, its optional records hang together, and its checks keep to the software limit."""
    from . import recipe_check as rc
    from .launcher import find_project

    run_id, step_path = os.environ.get("BATON_RUN_ID"), os.environ.get("BATON_STEP_PATH")
    root = _opts.project or find_project(Path.cwd())
    if not result or not run_id or not step_path or root is None:
        _fail(as_json, EXIT_USAGE, "recipe.check_handoff_usage", "--result runs in a script gate, in the project, with BATON_RUN_ID and BATON_STEP_PATH set")
    problems = rc.check_handoff_result(Path(root), run_id, step_path)
    _emit({"ok": not problems, "problems": problems}, as_json,
          "".join(f"ERROR {p}\n" for p in problems) or f"{step_path} of {run_id}: the handoff holds together")
    raise typer.Exit(EXIT_PROBLEM if problems else EXIT_OK)


@app.command("help")
def help_command(
    topic: Annotated[Optional[str], typer.Argument(help="A topic, like user.connect-an-account, or one section of it: user.connect-an-account#key-refused.")] = None,
    search: Annotated[Optional[str], typer.Option("--search", help="Find topics that mention these words.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """The manual: list its topics, print one, or search it. Reads the manual that ships with this version (§13.10)."""
    from . import manual

    try:
        out = manual.help_payload(topic, search)
    except manual.NoTopic as e:
        _fail(as_json, EXIT_PROBLEM, "help.no_topic", str(e))
    if "results" in out:
        text = "\n".join(f"{h['id']}{'#' + h['anchor'] if h['anchor'] else ''}  {h['title']}: {h['summary']}" for h in out["results"]) or "No topic matches."
    elif "topics" in out:
        lines = []
        for part in manual.PARTS:
            mine = [r for r in out["topics"] if r["part"] == part]
            if mine:
                lines += [manual.PART_TITLES[part]] + [f"  {r['id']}  {r['title']}" for r in mine] + [""]
        text = "\n".join(lines).rstrip() + "\n\nRead one with: baton help <topic>"
    else:
        shown = re.sub(r"[ \t]*\{#[a-z0-9-]+\}[ \t]*$", "", out["markdown"], flags=re.MULTILINE)
        text = (f"{out['title']}\n{'=' * len(out['title'])}\n\n" if out["anchor"] is None else "") + shown + "\n"
    _emit(out, as_json, text)


@app.command("ui")
def ui_command(
    no_open: Annotated[bool, typer.Option("--no-open", help="Do not open the browser; print the link.")] = False,
    port: Annotated[int, typer.Option("--port", help="A port on 127.0.0.1 (default: 47474, so the page can be bookmarked; 0 picks a free one).")] = 47474,
    idle_timeout: Annotated[Optional[float], typer.Option("--idle-timeout", help="Seconds without a request before the page closes itself (default: none; a running page is only ever extended).")] = None,
    detach: Annotated[bool, typer.Option("--detach", help="Start it in the background and print the link (what a Director does).")] = False,
    stop: Annotated[bool, typer.Option("--stop", help="Close the setup page that is running (for one started with --detach).")] = False,
    request: Annotated[Optional[str], typer.Option("--request", help="Open this project's page for one open request (an id from interactions), to answer it there.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Open the local page: connect accounts and choose the models Baton may use, and, run in a project, answer its open requests (§13.9). Stays on one address you can bookmark; running it again restarts it."""
    from . import ui as ui_mod
    from .project import find_root, machine_home

    home = machine_home()
    if stop:
        out = ui_mod.stop(home)
        _emit(out, as_json, "Setup page closed." if out["stopped"] else out["reason"].capitalize() + ".")
        return
    try:  # run in a project (or with --project), the page also serves its requests (Decision 0171)
        root: Path | None = find_root(_opts.project)
    except EngineError:
        root = None
        if request is not None:
            _fail(as_json, EXIT_USAGE, "project.not_found", "--request needs a project: run it in the project's folder, or give --project")
    if request is not None:
        _call(as_json, lambda: _api().interaction(request))  # refused here if it is not open
    name = ui_mod.register_project(home, root) if root is not None else None

    def page(url: str) -> str:
        return ui_mod.request_url(url, name, request) if request is not None and name is not None else url

    if detach:
        try:
            out = ui_mod.start_detached(home, idle_timeout=idle_timeout, restart=True)
        except RuntimeError as e:
            _fail(as_json, EXIT_PROBLEM, "ui.not_started", str(e))
        if name is not None:
            out = {**out, "project": name, "requests_url": ui_mod.request_url(out["url"], name), "url": page(out["url"])}
        _emit(out, as_json, f"Open this link: {out['url']}" + (f"\n{out['note']}" if out.get("note") else ""))
        return
    old = ui_mod.replace_running(home)  # a page already running is closed, so this one is the current version
    idle_timeout, honored = ui_mod.merge_timeout(None if old is None else float(old.get("idle_timeout") or 0), idle_timeout)
    note = ui_mod.timeout_note(idle_timeout, honored)
    try:
        server = ui_mod.Server(home, port=port, idle_timeout=idle_timeout)
    except OSError as e:
        _fail(as_json, EXIT_PROBLEM, "ui.not_started", f"could not listen on 127.0.0.1:{port} (is something else using it? try --port): {e}")
    if server.assets is None:
        _fail(as_json, EXIT_PROBLEM, "ui.no_front_end", "this install has no page files (baton/_data/ui)")

    def announce(launch: ui_mod.Launch) -> None:
        url = page(launch.url)
        opened = False if no_open else ui_mod.open_browser(url)
        extra = {"project": name, "requests_url": ui_mod.request_url(launch.url, name)} if name is not None else {}
        _emit({"ok": True, "url": url, "port": launch.port, "idle_timeout": idle_timeout, **extra, **({"note": note} if note else {})}, as_json,
              ("Opened the page in your browser. " if opened else "Open this link in your browser: ") + url
              + (f"\nThis project's requests: {extra['requests_url'].split('?')[0]}" if extra else "")
              + (f"\nIt closes by itself after {idle_timeout / 60:.0f} minutes without use; Ctrl-C closes it now." if idle_timeout > 0
               else "\nIt stays up until you close it (Ctrl-C, or Quit on the page). Bookmark: " + launch.url.split("?")[0])
              + (f"\n{note}" if note else ""))

    try:
        why = server.serve(announce=announce)
    except KeyboardInterrupt:  # expected: Ctrl-C is how the owner closes the page from the terminal
        why = "quit"
    if not as_json:
        typer.echo("Setup page closed." if why == "quit" else "Setup page closed after sitting idle.")


workers_app = typer.Typer(no_args_is_help=True, help="This machine's workers: what is found, declared and generated (§6.4).")
app.add_typer(workers_app, name="workers")


def _resources(as_json: bool, fn: Callable[[Path], Any]) -> Any:
    from .known_workers import KnownWorkersError
    from .project import machine_home
    from .resources import ResourcesError

    try:
        return fn(machine_home())
    except (ResourcesError, KnownWorkersError) as e:
        _fail(as_json, EXIT_PROBLEM, "configuration.resources", str(e))


def _not_runnable_lines(out: dict[str, Any]) -> list[str]:
    return [f"found {d['provider']}: not yet usable by Baton ({', '.join(x for x in (d['version'], d['login']) if x)})" for d in out["found_not_runnable"]]


@workers_app.command("status")
def workers_status(as_json: JsonOpt = False) -> None:
    """What is discovered, declared and generated, and whether setup is complete. Changes nothing.

    A coding assistant that is installed but that Baton cannot run yet is listed as not yet usable (`found_not_runnable` in the JSON)."""
    from . import resources

    out = _resources(as_json, lambda h: resources.status(h))
    lines = [f"Machine setup: {'complete' if out['setup_complete'] else 'not done yet (`baton workers setup`)'}",
             f"catalog: {out['catalog']['path']} (sha {out['catalog']['sha256'][:12]})"]
    for d in out["detected"]:
        lines.append(f"found {d['provider']}: " + ("ready" if d["usable"] else d["problem"] or "not usable"))
    lines += _not_runnable_lines(out)
    for n, r in out["declared"].items():
        lines.append(f"declared {n}: {r['provider']}")
    for n, pp in out.get("people", {}).items():
        lines.append(f"{n}: " + ("Baton's own profile for you, for the steps for a person" if pp["builtin"]
                                 else "your own profile in workers.yaml (replaces Baton's), for the steps for a person"))
    for n, e in out.get("providers", {}).items():
        cheap = ", ".join(f"{t}: {c['profile']} ({'free' if c['free'] else c['cost']})" for t, c in sorted(e["cheapest"].items()))
        lines.append(f"{n}{'' if e['enabled'] else ' (SWITCHED OFF)'}: {e['profiles']} profiles, {e['free']} free"
                     + (f", listed {e['listing_fetched']}" if e["listing_fetched"] else "") + (f"; cheapest {cheap}" if cheap else ""))
        if e.get("quota_line"):
            lines.append(f"  quota: {e['quota_line']}")
    for n, g in out["generated"].items():
        if g.get("listed") and g["ownership"] == "untouched" and not g.get("capability_check") and not g.get("track_record"):
            continue  # listing profiles are summarised above, not listed one by one (0113), unless they were checked or used
        state = "yours (edited, never changed)" if g["ownership"] != "untouched" else ("verified " + g["verified"]["date"] if g.get("verified") else "unverified")
        lines.append(f"profile {n}: {state}" + (f"; {g['flag']}" if g.get("flag") else ""))
        observed = {st: [c for c, s in g.get("capabilities", {}).items() if s == st] for st in ("verified", "absent")}
        if any(observed.values()):
            lines.append("  " + "; ".join(f"{st}: {', '.join(cs)}" for st, cs in observed.items() if cs))
        if g.get("provided_by_runner"):
            lines.append(f"  provided by Baton's runner: {', '.join(g['provided_by_runner'])}")
        if g.get("capability_check"):
            lines.append("  " + _check_line(g["capability_check"]))
        if g.get("track_record"):
            lines.append("  " + _track_line(g["track_record"]))
    for n, caps in out.get("capability_states", {}).items():
        if n not in out["generated"]:
            lines.append(f"profile {n}: " + "; ".join(f"{c} {s['state']}" for c, s in caps.items()))
    a = out.get("assessment") or {}
    if a:
        st, b = a["settings"], a["budget"]
        lines.append(f"trials: {'on' if st['trials'] else 'off'}; shadow attempts: {'on' if st['shadows'] else 'off'}; "
                     f"daily limit ${st['daily_limit_usd']:.2f}" + (" (free models only)" if not st["daily_limit_usd"] else "")
                     + f"; reserved or spent today ${b['reserved_or_spent_usd']:.4f}")
        for pb in a.get("put_back") or []:
            lines.append(f"put back: {pb['profile']} at {pb['tier']}" + (" (by you)" if pb["by"] == "owner" else
                         f" after {len(pb['failures'])} failures in its last tries") +
                         f"; `baton workers standing {pb['profile']} --tier {pb['tier']} --promote` restores it")
    if out["available_not_generated"]:
        lines.append("available, not set up yet: " + ", ".join(out["available_not_generated"]) + " (`baton workers setup`)")
    _emit(out, as_json, "\n".join(lines))


waits_app = typer.Typer(no_args_is_help=True, help="Steps that wait for a condition, held with no process running (§8.7).")
app.add_typer(waits_app, name="waits")


@waits_app.command("check")
def waits_check(
    run: Annotated[Optional[str], typer.Option("--run", help="Check only this run's waiting steps (default: every run).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Check each waiting step once and exit: a met condition is taken in now, an expired wait goes to the owner."""
    out = _call(as_json, lambda: _api().waits_check(run))
    if out["busy"]:
        _emit(out, as_json, "Another check is running; nothing was checked.")
        raise typer.Exit(EXIT_OK)
    lines = []
    for c in out["checked"]:
        where = f"{c['run_id']} {c['step_path']}"
        r = c["result"]
        if r == "not_met":
            lines.append(f"{where}: not met yet; waits until {c['deadline']}")
        elif r == "check_failed":
            lines.append(f"{where}: the check failed ({c['failures']} in a row): {c['reasons'][0].splitlines()[0]}")
        elif r == "met":
            lines.append(f"{where}: met; {c['outcome'].replace('_', ' ')}")
        elif r == "expired":
            lines.append(f"{where}: stopped waiting at {c['deadline']}; the owner decides")
        elif r == "escalated":
            lines.append(f"{where}: escalated: {(c.get('reasons') or ['see its record'])[0].splitlines()[0]}")
        else:
            lines.append(f"{where}: already {c.get('state')}")
    _emit(out, as_json, "\n".join(lines) or "No step is waiting.")
    raise typer.Exit(EXIT_OK)


@waits_app.command("schedule")
def waits_schedule(
    install: Annotated[bool, typer.Option("--install", help="Install the entry shown (only when the owner asked for it).")] = False,
    remove: Annotated[bool, typer.Option("--remove", help="Remove this project's entry.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Show the scheduler entry that would run `waits check` regularly on this machine; install or remove it when asked."""
    if install and remove:
        _fail(as_json, EXIT_USAGE, "usage.waits_schedule", "give --install or --remove, not both")
    out = _call(as_json, lambda: _api().waits_schedule(install=install, remove=remove))
    if remove:
        text = (f"Removed from {', '.join(out['removed'])}." if out["removed"] else "No entry for this project was installed.")
        text += "".join(f"\nERROR: {p}" for p in out["problems"])
        _emit(out, as_json, text)
        raise typer.Exit(EXIT_PROBLEM if out["problems"] else EXIT_OK)
    lines = [f"{out['scheduler']} entry ({out['platform']}): it {out['does']}.", f"  {out['entry']}"]
    if install:
        lines.append("Installed." if out["installed"] else f"ERROR: not installed: {out.get('problem')}")
    else:
        lines.append("Installed already." if out["scheduled"] else "Not installed. `baton waits schedule --install` installs it; `--remove` removes it.")
        if out.get("notice") and out["scheduled"] is False and out["platform"] == "wsl":
            lines.append(f"Note: {out['notice']}")
    _emit(out, as_json, "\n".join(lines))
    raise typer.Exit(EXIT_PROBLEM if install and not out["installed"] else EXIT_OK)


wake_app = typer.Typer(no_args_is_help=True, help="Webhooks that wake a Director when work finishes (§8.7).")
app.add_typer(wake_app, name="wake")


def _wake_home() -> Path:
    from .project import machine_home

    return machine_home()


def _wake_director() -> Any:
    from .locks import Director

    return Director.current(_opts.director)


@wake_app.command("register")
def wake_register(
    url: Annotated[str, typer.Option("--url", help="The endpoint Baton POSTs to: https, or http to this computer's loopback address.")],
    auth: Annotated[str, typer.Option("--auth", help="bearer, or standard-webhooks (signed).")] = "bearer",
    name: Annotated[Optional[str], typer.Option("--name", help="The endpoint's name (default: from your Director identity).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Register the calling Director's wake endpoint (one per Director). Until the owner gives its key, the answer is needs_owner."""
    from . import wake

    d = _wake_director()
    out = _call(as_json, lambda: wake.register(_wake_home(), d.id, url, auth=auth, name=name, harness=os.environ.get("BATON_HARNESS")))
    lines = [f"Registered wake endpoint {out['registered']} for {out['director']} ({out['host']}); state: {out['state']}."]
    if out.get("replaced"):
        lines.append(f"It replaces {', '.join(out['replaced'])}: one endpoint per Director.")
    if out["needs_owner"]:
        lines.append(f"Tell the owner where to copy its key from, then: {out['message']}")
        _emit(out, as_json, "\n".join(lines))
        raise typer.Exit(_owner_exit())
    _emit(out, as_json, "\n".join(lines))


@wake_app.command("key")
def wake_key(
    name: Annotated[str, typer.Argument(help="The wake endpoint's name, as `baton wake list` shows it.")],
    key_stdin: Annotated[bool, typer.Option("--key-stdin", help="Read the key from standard input (otherwise it is asked for, hidden).")] = False,
    gui: Annotated[bool, typer.Option("--gui", help="Ask in a system dialog box on this computer's screen instead; only the outcome is printed.")] = False,
    where: Annotated[Optional[str], typer.Option("--from", help="With --gui: where the owner copies the key from, in a few words, shown in the box.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """The owner gives a wake endpoint's key: kept on this computer, never shown, never an argument. Giving it approves the endpoint."""
    import sys

    from . import wake

    home = _wake_home()
    _call(as_json, lambda: wake.require(home, name))  # an unknown name is refused before the owner types anything
    if gui:
        if key_stdin:
            _fail(as_json, EXIT_USAGE, "usage.wake_key", "give --gui or --key-stdin, not both")
        out = _call(as_json, lambda: wake.key_by_dialog(home, name, where=where))
        if out["outcome"] == "stored":
            _emit(out, as_json, f"Kept the key for {name} in the {out['stored_in']}; your assistant can now test it.")
            return
        _emit(out, as_json, f"{out['outcome'].replace('_', ' ')}: {out['message']}")
        raise typer.Exit(_owner_exit())
    key = sys.stdin.readline() if key_stdin else typer.prompt("Key for waking your assistant", hide_input=True, default="", show_default=False, err=True)
    out = _call(as_json, lambda: wake.store_key(home, name, key))
    _emit(out, as_json, f"Kept the key for {name} in the {out['stored_in']}; your assistant can now test it.")


def _wake_project_name() -> str | None:
    """The project's name for a test event, when the command runs in one; outside a project, none."""
    from .project import Project
    from .supervisor import project_name

    try:
        return project_name(Project.open(_opts.project))
    except (EngineError, OSError):  # expected: outside a project, a test event names none
        return None


@wake_app.command("test")
def wake_test(
    name: Annotated[str, typer.Argument(help="The wake endpoint's name.")],
    as_json: JsonOpt = False,
) -> None:
    """Send a test event carrying a one-time code. The endpoint counts only once the Director it woke confirms that code."""
    from . import wake

    out = _call(as_json, lambda: wake.test(_wake_home(), name, project_name=_wake_project_name()))
    _emit(out, as_json, f"Sent a test event to {name}. When it wakes you, confirm its code: baton wake confirm {name} <code>")


@wake_app.command("confirm")
def wake_confirm(
    name: Annotated[str, typer.Argument(help="The wake endpoint's name.")],
    code: Annotated[str, typer.Argument(help="The code the test event that woke you carried.")],
    as_json: JsonOpt = False,
) -> None:
    """Prove the endpoint: the code of its latest test event, which reached you only through the wake."""
    from . import wake

    out = _call(as_json, lambda: wake.confirm(_wake_home(), name, code))
    _emit(out, as_json, f"{name} is verified: Baton wakes you through it when work finishes.")


@wake_app.command("list")
def wake_list(as_json: JsonOpt = False) -> None:
    """Each wake endpoint on this machine: name, Director, host (never the full address), state and last call."""
    from . import wake

    out = _call(as_json, lambda: wake.list_endpoints(_wake_home()))
    lines = []
    for e in out["endpoints"]:
        last = e.get("last_delivery")
        when = f"; last call {last['at']} {'ok' if last['ok'] else 'failed: ' + last.get('error', '')}" if last else ""
        lines.append(f"{e['name']}: {e['director']} at {e['host']} ({e['auth']}); {e['state'].replace('_', ' ')}{when}")
    _emit(out, as_json, "\n".join(lines) or "No wake endpoint is registered on this machine.")


@wake_app.command("remove")
def wake_remove(
    name: Annotated[str, typer.Argument(help="The wake endpoint's name.")],
    as_json: JsonOpt = False,
) -> None:
    """Delete a wake endpoint and its stored key."""
    from . import wake

    out = _call(as_json, lambda: wake.remove(_wake_home(), name))
    _emit(out, as_json, f"Removed {name}" + (" and its key." if out["key_removed_from"] else "."))


programs_app = typer.Typer(no_args_is_help=True, help="Programs the vendored recipes ship: scripts run with no model (§5.9).")
app.add_typer(programs_app, name="programs")


@programs_app.command("setup")
def programs_setup(as_json: JsonOpt = False) -> None:
    """Build each vendored recipe's programs' environments now, instead of at their first use."""
    out = _call(as_json, lambda: _api().programs_setup())
    lines = []
    for t in out["programs"]:
        where = f"{t['program']} ({t['recipe']})"
        if t["status"] in ("built", "reused"):
            lines.append(f"{t['status']} {where}: Python {t['python_version']}")
        else:
            lines.append(f"{'FAILED' if t['status'] == 'failed' else 'NOT READY'} {where}: {t['reason']}")
    _emit(out, as_json, "\n".join(lines) or "No vendored recipe has programs.")
    raise typer.Exit(EXIT_OK if out["ok"] else EXIT_PROBLEM)


@programs_app.command("test")
def programs_test(
    package: Annotated[Path, typer.Argument(help="A recipe package folder (its recipe.yaml and programs/).")],
    require_examples: Annotated[bool, typer.Option("--require-examples", help="A program with no examples fails.")] = False,
    program: Annotated[Optional[str], typer.Option("--program", help="Test only this program.")] = None,
    repeat: Annotated[int, typer.Option("--repeat", min=1, max=10, help="Run each example this many times; the runs must give the same result.")] = 1,
    allow_unbuilt: Annotated[bool, typer.Option("--allow-unbuilt", help="An engineered program not built yet is listed and skipped, not failed.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Run each of a recipe's programs on its worked examples and report any difference (exit 0 when all pass)."""
    from .project import machine_home
    from .recipe import load_recipe
    from .program_test import run_program_examples

    loaded = _call(as_json, lambda: load_recipe(package.resolve()))
    if program is not None and program not in loaded.programs:
        _fail(as_json, EXIT_USAGE, "programs.unknown_program", f"the package has no program {program!r} (it has: {', '.join(sorted(loaded.programs)) or 'none'})")
    results = run_program_examples(loaded.programs, machine_home(), require_examples=require_examples, only=program,
                                repeat=repeat, allow_unbuilt=allow_unbuilt)
    out = {"package": str(package), "ok": all(r.ok for r in results), "repeat": repeat, "programs": [r.as_dict() for r in results]}
    lines = []
    for r in results:
        if r.problem:
            lines.append(f"FAILED {r.program}: {r.problem}")
        elif r.unbuilt:
            lines.append(f"{r.program}: not built yet, skipped")
        elif not r.examples:
            lines.append(f"{r.program}: no examples")
        for e in r.examples:
            lines.append(f"passed {r.program} / {e.example}" if e.ok else f"FAILED {r.program} / {e.example}: {e.difference}")
    _emit(out, as_json, "\n".join(lines) or "This recipe has no programs.")
    raise typer.Exit(EXIT_OK if out["ok"] else EXIT_PROBLEM)


@programs_app.command("examples")
def programs_examples(
    package: Annotated[Path, typer.Argument(help="A recipe package folder (its recipe.yaml and programs/).")],
    run: Annotated[Optional[str], typer.Option("--run", help="The run whose binding of 'examples' the owner's files are checked against (default: $BATON_RUN_ID).")] = None,
    program: Annotated[Optional[str], typer.Option("--program", help="Check only this program.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Check each engineered program's examples: enough of them, one awkward, and the owner's files copied exactly (exit 0 when all pass)."""
    from .example_check import bound_documents, check_examples, guided_record
    from .recipe import load_recipe

    loaded = _call(as_json, lambda: load_recipe(package.resolve()))
    if program is not None and program not in loaded.programs:
        _fail(as_json, EXIT_USAGE, "programs.unknown_program", f"the package has no program {program!r} (it has: {', '.join(sorted(loaded.programs)) or 'none'})")
    run = run or os.environ.get("BATON_RUN_ID") or None
    bound = guided = None
    if run:
        from .launcher import find_project
        from .store import Store, StoreError

        root = _opts.project or find_project(Path.cwd())
        if root is None:
            _fail(as_json, EXIT_USAGE, "programs.examples_usage", "--run reads the run's record: run it in the project")
        try:
            events = Store(Path(root)).run(run).events()
            bound, guided = bound_documents(events), guided_record(events)
        except (StoreError, ValueError) as e:
            _fail(as_json, EXIT_USAGE, "programs.examples_usage", f"no run {run!r} in this project: {e}")
    reports = check_examples(loaded.programs, bound, only=program, guided=guided)
    out = {"package": str(package), "run": run, "ok": all(r.ok for r in reports), "programs": [r.as_dict() for r in reports]}
    lines = []
    for r in reports:
        head = f"{'passed' if r.ok else 'FAILED'} {r.program}: {r.examples} example{'s' if r.examples != 1 else ''}"
        lines.append(head + (f", {len(r.drafted)} drafted for the owner to approve ({', '.join(r.drafted)})" if r.drafted else ""))
        if r.guided:
            lines.append(f"  written from the owner's answers and confirmed by them: {', '.join(r.guided)}")
        if r.stated:
            lines.append(f"  written from the owner's words, for them to confirm: {', '.join(r.stated)}")
        lines += [f"  {p}" for p in r.problems]
    _emit(out, as_json, "\n".join(lines) or "This recipe has no engineered programs.")
    raise typer.Exit(EXIT_OK if out["ok"] else EXIT_PROBLEM)


@programs_app.command("check-answers")
def programs_check_answers(
    result: Annotated[bool, typer.Option("--result", help="In a script gate: check the result of the step being verified (BATON_RUN_ID, BATON_STEP_PATH).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Gate helper: every guided example's expected result cites the owner's answers, and only answers they confirmed (exit 0 when all do)."""
    from .example_check import check_answers_result
    from .launcher import find_project

    run_id, step_path = os.environ.get("BATON_RUN_ID"), os.environ.get("BATON_STEP_PATH")
    root = _opts.project or find_project(Path.cwd())
    if not result or not run_id or not step_path or root is None:
        _fail(as_json, EXIT_USAGE, "programs.check_answers_usage", "--result runs in a script gate, in the project, with BATON_RUN_ID and BATON_STEP_PATH set")
    problems = check_answers_result(Path(root), run_id, step_path)
    _emit({"ok": not problems, "problems": problems}, as_json, "".join(f"ERROR {p}\n" for p in problems) or "Every example rests on the owner's answers.")
    raise typer.Exit(EXIT_PROBLEM if problems else EXIT_OK)


@workers_app.command("setup")
def workers_setup(
    verify: Annotated[Optional[list[str]], typer.Option("--verify", help="Live-check this profile (repeatable; costs one small model call each).")] = None,
    verify_all: Annotated[bool, typer.Option("--verify-all", help="Live-check every generated profile.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Generate profiles for what this machine has and the owner declared; new models appear only here."""
    from . import resources

    which = [] if verify_all else verify
    out = _resources(as_json, lambda h: resources.setup(h, verify=which))
    lines = [f"wrote {n}" for n in out["written"]] + [f"refreshed {n}" for n in out["refreshed"]] + [f"verified {n}" for n in out["verified"]]
    lines += [f"kept {k['profile']}: {k['reason']}" for k in out["kept"]]
    lines += [f"kept {n}: {why}" for n, why in out["not_offered"].items()]
    lines += [f"FAILED {f['profile']}: {f['reason']}" for f in out["failed"]]
    lines += [f"left alone {c['profile']}: {c['reason']}" for c in out["collisions"]]
    lines += _not_runnable_lines(out)
    lines += [f"not available: {s['route']}: {s['reason']}" for s in out["skipped"]]
    lines += [f"not offered by {d['provider']} here: {c} (its --help does not show the flag; a newer version may add it)"
              for d in out["detected"] for c, ok in (d.get("tools") or {}).items() if not ok]
    _emit(out, as_json, "\n".join(lines) or "Nothing new.")
    raise typer.Exit(EXIT_PROBLEM if out["failed"] else EXIT_OK)


@workers_app.command("refresh")
def workers_refresh(as_json: JsonOpt = False) -> None:
    """Fetch the model lists of the declared providers; `baton workers setup` then turns new models into workers (§6.4)."""
    from . import resources

    out = _resources(as_json, resources.refresh_listings)
    lines = [f"{r['provider']}: {r['models']} models listed ({r['fetched']})" for r in out["refreshed"]]
    lines += [f"{q['provider']} quota: {q['line']}" for q in out.get("quota", [])]
    lines += [f"FAILED {f['provider']}: {f['reason']}" for f in out["failed"]]
    _emit(out, as_json, "\n".join(lines) or "No declared provider has a model list to fetch.")


def _switch(name: str, on: bool, as_json: bool) -> None:
    from . import resources

    out = _resources(as_json, lambda h: resources.declare(h, name, enabled=on))
    _emit(out, as_json, f"{name}: routing {'uses its workers again' if on else 'no longer uses its workers; they stay recorded'}")


@workers_app.command("disable")
def workers_disable(name: Annotated[str, typer.Argument(help="A declared resource, e.g. openrouter.")], as_json: JsonOpt = False) -> None:
    """Stop routing to a declared account's workers. Nothing is deleted; `enable` restores them (0113)."""
    _switch(name, False, as_json)


@workers_app.command("enable")
def workers_enable(name: Annotated[str, typer.Argument(help="A declared resource, e.g. openrouter.")], as_json: JsonOpt = False) -> None:
    """Route to a declared account's workers again."""
    _switch(name, True, as_json)
    raise typer.Exit(EXIT_PROBLEM if out["failed"] else EXIT_OK)


@workers_app.command("assess")
def workers_assess(
    models: Annotated[list[str], typer.Argument(help="model_ids to judge (as `baton workers status` lists them).")],
    profile: Annotated[str, typer.Option("--profile", help="Your worker profile that does the research (web_access, file_write, structured_output, technical_reasoning).")],
    timeout: Annotated[Optional[float], typer.Option("--timeout", help="Seconds to wait for the worker.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Judge chosen models into your overlay (fetches the recipe for this version; §6.4)."""
    from . import assess
    from .packet import EngineError

    def run(h: Path) -> Any:
        try:
            return assess.assess(h, models, profile, timeout=timeout)
        except assess.AssessError as e:
            _fail(as_json, EXIT_PROBLEM, "assess.refused", str(e))
        except EngineError as e:
            _fail(as_json, EXIT_PROBLEM, e.code, str(e))

    out = _resources(as_json, run)
    lines = [f"assessed {a['model_id']}: {a['tier']}. {a['summary']}" for a in out["assessed"]]
    lines += [f"not assessed {n['model_id']}: {n['reason']}" for n in out["not_assessed"]]
    lines.append(f"Wrote {out['overlay']}: {out['note']}")
    _emit(out, as_json, "\n".join(lines))


def _money(row: dict[str, Any]) -> str:
    if row.get("cost"):
        return str(row["cost"])
    return "cost unknown" if row.get("cost_usd") is None else ("free" if row["cost_usd"] == 0 else f"${row['cost_usd']:.4f}")


def _check_line(c: dict[str, Any]) -> str:
    got = ", ".join(f"{cap} {r}" for cap, r in c.get("results", {}).items())
    return (f"checked {c.get('date')} (set {c.get('set_version')}): {got}; {_money(c)}, {c.get('seconds', 0):.0f} s"
            + ("" if c.get("complete", True) else "; some checks could not run, so it is due again"))


@workers_app.command("check")
def workers_check(
    profiles: Annotated[Optional[list[str]], typer.Argument(help="Workers to check, as `baton workers status` lists them.")] = None,
    free: Annotated[bool, typer.Option("--free", help="Every free model.")] = False,
    provider: Annotated[Optional[str], typer.Option("--provider", help="Every model of one provider or account.")] = None,
    every: Annotated[bool, typer.Option("--all", help="Every model Baton set up on this machine.")] = False,
    again: Annotated[bool, typer.Option("--again", help="Check models already checked under this check set.")] = False,
    yes: Annotated[bool, typer.Option("--yes", help="Run without asking (the estimate is still shown).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Check what models can do, once: short tasks graded by code, after an estimate of their cost (§6.4)."""
    from . import capability_check as cc

    if not profiles and not (free or provider or every):
        _fail(as_json, EXIT_PROBLEM, "check.nothing_chosen", "name the workers to check, or choose --free, --provider <name> or --all")
    names = list(profiles) if profiles else None

    def go(h: Path, run: bool) -> Any:
        try:
            return cc.check(h, names, free=free, provider=provider, again=again, run=run)
        except cc.CheckError as e:
            _fail(as_json, EXIT_PROBLEM, "check.set_invalid", str(e))

    first = _resources(as_json, lambda h: go(h, False))
    est = first["estimate"]
    lines = [f"{s['profile']}: skipped, {s['reason']}" for s in first["skipped"]]
    if not est["tasks"]:
        _emit(first, as_json, "\n".join(lines + ["Nothing to check."]))
        return
    lines.append(f"{len(est['profiles'])} models, {est['tasks']} tasks, about ${est['cost_usd']:.4f} at list prices"
                 + (f" (no price for {', '.join(est['unknown_price'])})" if est["unknown_price"] else "") + ".")
    interactive = sys.stdin.isatty() and not as_json
    if not yes and not (interactive and typer.confirm("\n".join(lines) + "\nRun the checks?", default=True)):
        first["ran"] = False
        _emit(first, as_json, "\n".join(lines + ["Not run. Add --yes to run them."]) if not interactive else "Not run.")
        return
    out = _resources(as_json, lambda h: go(h, True))
    out["ran"] = True
    lines = []
    for r in out["results"]:
        parts = [f"verified: {', '.join(r['verified'])}" if r["verified"] else "",
                 f"absent: {', '.join(r['absent'])}" if r["absent"] else "",
                 f"could not check: {', '.join(r['not_checked'])}" if r["not_checked"] else "",
                 f"added: {', '.join(r['added'])}" if r["added"] else ""]
        lines.append(f"{r['profile']}: " + "; ".join(x for x in parts if x) + f" ({_money(r)}, {r['seconds']:.0f} s)")
        for cap, row in r["by_capability"].items():
            for f in row.get("failed", []):
                lines.append(f"  {cap}: {f['task']} failed: {f['reasons'][0]}")
            if row.get("error"):
                lines.append(f"  {cap}: {row['error']}")
    _emit(out, as_json, "\n".join(lines))


@workers_app.command("check-overlay")
def workers_check_overlay(file: Annotated[Path, typer.Argument(help="An overlay file to validate.")], as_json: JsonOpt = False) -> None:
    """Say why Baton would refuse an overlay file (the validator `workers assess` gives its worker; §6.4)."""
    from . import assess

    if not file.is_file():
        _fail(as_json, EXIT_PROBLEM, "assess.no_file", f"no file {file}")
    problems = assess.check_overlay_text(file.read_text(encoding="utf-8"))
    _emit({"ok": not problems, "problems": problems}, as_json, "\n".join([*(f"- {p}" for p in problems), "refused" if problems else "accepted"]))
    raise typer.Exit(EXIT_PROBLEM if problems else EXIT_OK)


@workers_app.command("connect")
def workers_connect(
    provider: Annotated[str, typer.Argument(help="The provider, e.g. openrouter, openai, anthropic.")],
    name: Annotated[Optional[str], typer.Option("--name", help="The account's name (default <provider>-main). An existing name replaces its key.")] = None,
    base_url: Annotated[Optional[str], typer.Option("--base-url", help="For an endpoint that speaks the OpenAI API.")] = None,
    key_stdin: Annotated[bool, typer.Option("--key-stdin", help="Read the key from standard input (otherwise it is asked for, hidden).")] = False,
    no_key: Annotated[bool, typer.Option("--no-key", help="A local endpoint that needs no key.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Connect an API account: check the key, keep it in the keyring or an owner-only file, declare it and set up its models (§6.1).
    The key is never an argument; a bad replacement key leaves the working one in place."""
    import sys

    from . import accounts

    key: str | None = None
    if not no_key:
        key = sys.stdin.readline() if key_stdin else typer.prompt(f"{provider} API key", hide_input=True)
    try:
        out = _resources(as_json, lambda h: accounts.connect(h, provider, key, name=name, base_url=base_url))
    except accounts.AccountError as e:
        from . import manual

        ref = manual.for_error(e.code)  # the same pointer the setup page shows (context.yaml, errors)
        _fail(as_json, EXIT_PROBLEM, e.code, e.message + (f"\nMore: baton help {ref}" if ref and not as_json else ""), **({"help": ref} if ref else {}))
    lines = [f"Connected {out['account']} ({out['provider']})" + (f"; its key is kept in the {out['stored_in']}" if out["stored_in"] else ""),
             f"{len(out['setup']['written'])} new workers set up" + (f", {len(out['setup']['refreshed'])} refreshed" if out["setup"]["refreshed"] else "")]
    lines += [f"note: {f.get('reason')}" for f in out["listing"]["failed"]]
    lines += [f"could not set up {f['profile']}: {f['reason']}" for f in out["setup"]["failed"]]
    _emit(out, as_json, "\n".join(lines))


@workers_app.command("disconnect")
def workers_disconnect(
    name: Annotated[str, typer.Argument(help="The account's name, as `baton workers status` lists it.")],
    forget_key: Annotated[bool, typer.Option("--forget-key", help="Also delete the stored key (otherwise it is kept).")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Remove an account. Its workers stay recorded, flagged as no longer offered, and routing stops using them."""
    from . import accounts

    try:
        out = _resources(as_json, lambda h: accounts.disconnect(h, name, forget_key=forget_key))
    except accounts.AccountError as e:
        _fail(as_json, EXIT_PROBLEM, e.code, e.message)
    where = ", ".join(out["key_removed_from"])
    _emit(out, as_json, f"Disconnected {name}. " + (f"Its key was removed from the {where}." if where else "Its stored key was kept (`--forget-key` removes it)."))


def _track_line(rec: dict[str, Any]) -> str:
    parts = []
    for t, row in rec["by_tier"].items():
        counts = ", ".join(f"{k} {v['passed']}/{v['passed'] + v['failed']}" for k, v in row.items() if isinstance(v, dict) and "passed" in v)
        parts.append(f"{t}: {row['standing'].replace('_', ' ')}" + (f" ({counts})" if counts else ""))
    return "track record: " + "; ".join(parts)


@workers_app.command("assessment")
def workers_assessment(
    trials: Annotated[Optional[bool], typer.Option("--trials/--no-trials", help="Try steps below strong on a cheaper model first.")] = None,
    shadows: Annotated[Optional[bool], typer.Option("--shadows/--no-shadows", help="Shadow strong steps with one candidate model.")] = None,
    daily_limit: Annotated[Optional[float], typer.Option("--daily-limit", help="US dollars a day trials and shadows may reserve; 0: free models only.")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Show or change trial routing and shadow attempts on this machine (both off until you turn them on; §6.4)."""
    from . import assessment, prefs
    from .project import machine_home
    from .routing import PreferencesError

    home = machine_home()
    try:
        if trials is not None or shadows is not None or daily_limit is not None:
            out = prefs.update_assessment(home, trials=trials, shadows=shadows, daily_limit_usd=daily_limit)
        else:
            out = {**prefs.as_dict(prefs.load(home)), "path": str(prefs.path(home))}
    except PreferencesError as e:
        _fail(as_json, EXIT_PROBLEM, "configuration.preferences", str(e))
    st = out["assessment"]
    from .models import AssessmentSettings

    out["budget"] = assessment.budget_status(home, AssessmentSettings.model_validate(st))
    lines = [f"trials: {'on' if st['trials'] else 'off'}", f"shadow attempts: {'on' if st['shadows'] else 'off'}",
             f"daily limit: ${st['daily_limit_usd']:.2f}" + (" (free models only)" if not st["daily_limit_usd"] else ""),
             f"reserved or spent today: ${out['budget']['reserved_or_spent_usd']:.4f} (estimates until reconciled; provider charges can be higher)",
             f"proven after {st['proven_after']} passes with no failure in the last {st['window']}; put back after {st['put_back_after']} failures in the last {st['window']}"]
    _emit(out, as_json, "\n".join(lines))


@workers_app.command("standing")
def workers_standing(
    profile: Annotated[str, typer.Argument(help="The worker profile.")],
    tier: Annotated[str, typer.Option("--tier", help="The tier: basic, standard or strong.")],
    promote: Annotated[bool, typer.Option("--promote", help="Treat it as proven at this tier (clears a put back).")] = False,
    put_back: Annotated[bool, typer.Option("--put-back", help="Treat it as below this tier until promoted.")] = False,
    clear: Annotated[bool, typer.Option("--clear", help="Let the evidence decide again.")] = False,
    as_json: JsonOpt = False,
) -> None:
    """Promote or put back a model at a tier by hand (§6.4; Decision 0176, item 5). To turn one off, use `workers prefs --exclude`."""
    from . import assessment
    from . import vocab as vocab_mod
    from .project import machine_home

    if sum([promote, put_back, clear]) != 1:
        _fail(as_json, EXIT_USAGE, "usage.standing", "give exactly one of --promote, --put-back, --clear")
    if tier not in vocab_mod.load(vocab_mod.DEFAULT).tiers:
        _fail(as_json, EXIT_USAGE, "usage.standing", f"unknown tier {tier!r}")
    home = machine_home()
    profiles = assessment.machine_profiles(home)
    if profile not in profiles:
        _fail(as_json, EXIT_PROBLEM, "configuration.unknown_profile", f"no worker profile {profile!r} on this machine")
    try:
        out = assessment.set_standing(home, profile, profiles[profile], tier, "proven" if promote else "put_back" if put_back else None)
    except assessment.AssessmentError as e:
        _fail(as_json, EXIT_PROBLEM, "configuration.standing", str(e))
    _emit(out, as_json, f"{profile} at {tier}: " + {"proven": "promoted", "put_back": "put back", "evidence": "the evidence decides"}[out["standing"]])


@workers_app.command("prefs")
def workers_prefs(
    exclude: Annotated[Optional[list[str]], typer.Option("--exclude", help="Turn this worker off for routing on this machine (repeatable).")] = None,
    include: Annotated[Optional[list[str]], typer.Option("--include", help="Turn it back on (repeatable).")] = None,
    cheapest_first: Annotated[Optional[bool], typer.Option("--cheapest-first/--verified-first", help="Which to rank first among eligible workers.")] = None,
    prefer: Annotated[Optional[list[str]], typer.Option("--prefer", help="CAPABILITY=worker1,worker2: preferred in that order; CAPABILITY= clears it (repeatable).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Show or change this machine's routing preferences (~/.baton/preferences.yaml; a project's own file overrides it; §8.4)."""
    from . import prefs
    from .project import machine_home
    from .routing import PreferencesError

    prefer_map: dict[str, list[str]] = {}
    for item in prefer or []:
        cap, eq, names = item.partition("=")
        if not eq or not cap:
            _fail(as_json, EXIT_USAGE, "usage.prefs", f"--prefer needs CAPABILITY=worker1,worker2, got {item!r}")
        prefer_map[cap] = [n for n in names.split(",") if n]
    home = machine_home()
    try:
        if exclude or include or cheapest_first is not None or prefer_map:
            out = prefs.update(home, exclude=exclude, include=include, cheapest_first=cheapest_first, prefer=prefer_map or None)
        else:
            out = {**prefs.as_dict(prefs.load(home)), "path": str(prefs.path(home))}
    except PreferencesError as e:
        _fail(as_json, EXIT_PROBLEM, "configuration.preferences", str(e))
    lines = [f"order: {'by cost (your subscriptions, then free, then cheapest)' if out['cheapest_first'] else 'most verified first'}",
             "turned off: " + (", ".join(out["exclude"]) or "none")]
    lines += [f"prefer for {c}: {', '.join(n)}" for c, n in out["prefer_by_capability"].items()]
    _emit(out, as_json, "\n".join(lines))


@workers_app.command("declare")
def workers_declare(
    name: Annotated[Optional[str], typer.Argument(help="The resource's name, e.g. openrouter-main.")] = None,
    provider: Annotated[Optional[str], typer.Option("--provider", help="Its provider, e.g. openrouter; `openai_compatible` for any endpoint that speaks the OpenAI API (needs --base-url).")] = None,
    credential: Annotated[Optional[str], typer.Option("--credential", help="secret:<name> (never the key itself, §6.1).")] = None,
    base_url: Annotated[Optional[str], typer.Option("--base-url", help="The endpoint of an `openai_compatible` resource (ends in /v1).")] = None,
    model: Annotated[Optional[list[str]], typer.Option("--model", help="Limit to this model_id (repeatable).")] = None,
    capability: Annotated[Optional[list[str]], typer.Option("--capability", help="A machine-dependent capability it has here (repeatable).")] = None,
    note: Annotated[Optional[str], typer.Option("--note", help="A note kept with the resource.")] = None,
    remove: Annotated[bool, typer.Option("--remove", help="Remove this resource.")] = False,
    nothing_more: Annotated[Optional[bool], typer.Option("--nothing-more/--more", help="Record that there is nothing more to add (or undo that).")] = None,
    profile: Annotated[Optional[str], typer.Option("--profile", help="Set capability states on this profile instead (with --likely / --absent).")] = None,
    likely: Annotated[Optional[list[str]], typer.Option("--likely", help="Reset this capability to likely, so it is tried again (repeatable).")] = None,
    absent: Annotated[Optional[list[str]], typer.Option("--absent", help="Declare this capability absent on the profile (repeatable).")] = None,
    search: Annotated[Optional[str], typer.Option("--search", help="Declare the machine's web search service for API models: a LiteLLM search provider, e.g. tavily, brave, exa_ai or searxng (with --credential, or --base-url for SearXNG; --remove to drop it).")] = None,
    as_json: JsonOpt = False,
) -> None:
    """Add, change or remove a resource discovery cannot find, or say there is nothing more.
    With --profile: reset a capability to likely, or declare it absent (§6.1).
    With --search: the web search service Baton's runner gives API models (§6.4)."""
    from . import resources

    if search is not None:
        if name is not None or profile is not None or any(v not in (None, False) for v in (provider, model, capability, nothing_more, likely, absent)):
            _fail(as_json, EXIT_USAGE, "usage.declare", "--search takes only --credential, --base-url, --note or --remove")
        out = _resources(as_json, lambda h: resources.declare_search(h, search, credential=credential, base_url=base_url, note=note, remove=remove))
        text = ["search service removed"] if out.get("search_removed") else [f"search: {out['search']['provider']}"
                + (f" at {out['search']['base_url']}" if out["search"].get("base_url") else "")
                + (f" (key {out['search']['credential']})" if out["search"].get("credential") else "")]
        _emit(out, as_json, "\n".join(text + [f"saved {out['path']}"]))
        return

    if profile is not None or likely or absent:
        if profile is None or not (likely or absent):
            _fail(as_json, EXIT_USAGE, "usage.declare", "capability states need --profile and at least one --likely or --absent")
        if name is not None or any(v not in (None, False) for v in (provider, credential, base_url, model, capability, note, nothing_more)) or remove:
            _fail(as_json, EXIT_USAGE, "usage.declare", "declare either a resource or capability states on a profile, not both")
        out = _resources(as_json, lambda h: resources.declare_capabilities(h, profile, likely=likely, absent=absent))
        text = [f"{c['capability']}: {c['from']} -> {c['to']}" + ("" if c["changed"] else " (unchanged)") for c in out["capability_states"]]
        _emit(out, as_json, "\n".join(text + [f"saved {out['path']}"]))
        return
    if name is None and nothing_more is None:
        _fail(as_json, EXIT_USAGE, "usage.declare", "name a resource, or pass --nothing-more")
    out = _resources(as_json, lambda h: resources.declare(h, name, provider=provider, credential=credential, base_url=base_url, models=model,
                                                          capabilities=capability, note=note, remove=remove, nothing_more=nothing_more))
    text = [f"{k}: {v}" for k, v in out.items() if k in ("declared", "removed", "nothing_more", "warning")]
    _emit(out, as_json, "\n".join(text + [f"saved {out['path']}"]))


def _point_help_at_the_manual() -> None:
    """Each command's --help ends with the manual topic that explains it (context.yaml, §13.10)."""
    from . import manual

    for info in app.registered_commands:
        name = info.name or (info.callback.__name__.replace("_", "-") if info.callback else "")
        ref = manual.manual_for_command(name)
        if ref and not info.epilog:
            info.epilog = f"Manual: baton help {ref}"
    for g in app.registered_groups:
        ref = manual.manual_for_command(g.name or "")
        if ref and g.typer_instance is not None and not g.typer_instance.info.epilog:
            g.typer_instance.info.epilog = f"Manual: baton help {ref}"


try:
    _point_help_at_the_manual()
except (OSError, ImportError, ValueError):  # expected: a missing manual never stops a command; --help just has no pointer
    pass


def main() -> None:
    """The ``baton`` command: the launcher picks the runtime version first (§14.1)."""
    from . import launcher

    launcher.main()


if __name__ == "__main__":
    main()
