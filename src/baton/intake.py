"""Intake: result validation and gates (§8.10, §9.1).

Intake *evaluates*; ``engine.py`` turns each evaluation into events. Nothing
here appends to a log.

``read_result`` checks, in order, and collects every problem it finds:

1. the packet is intact and is the one the runtime built for this attempt;
2. ``result.json`` exists, parses and matches the result envelope (§7.2);
3. ``protocol`` and the echoed ``packet_sha256`` match;
4. a ``completed`` result's ``output`` validates against the step's output
   schema (Draft 2020-12, format checks on);
5. **provenance:** every listed artifact is declared by the step, listed once,
   and is a regular file inside the result directory; it is ingested into the
   run's CAS. Every required artifact is present. Files not listed in
   ``result.json`` are never registered.

Gates that need work beyond the result run separately: ``script`` here, and
``human`` through the engine's decision call.
"""

from __future__ import annotations

import json
import os
import re
import subprocess
import time
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any

import jinja2
from jsonschema import Draft202012Validator
from pydantic import ValidationError

from . import tailoring
from .data import read_text
from .models import INFORMED, LAYERED, Result, ScriptGate, Step, determination_problems, informed_problems, layered_problems, name_the_recommended_option
from .packet import PROTOCOL, RunContext, output_schema_for, verify_packet
from .redact import redact_bytes
from .store import canonical_json
from .supervisor import kill_tree

#: Variables a script gate's command keeps from the runtime's environment.
#: Gates run under the runtime's own reduced environment, never a worker profile's.
#: BATON_HOME: a `baton` command a gate runs (`programs test`) uses the runtime's home, not the default one.
GATE_ENV_ALLOW = ("PATH", "HOME", "USERPROFILE", "LANG", "LC_ALL", "TERM", "SYSTEMROOT", "TEMP", "TMP", "TMPDIR", "BATON_HOME")
FEEDBACK_TAIL_LINES = 40
DEFAULT_SCRIPT_TIMEOUT_S = 900


@dataclass
class Submission:
    """What intake made of one attempt's result directory."""

    result_sha256: str | None = None
    status: str | None = None
    output: Any = None
    output_sha256: str | None = None
    #: A blocked result's partial output, kept for the retry after the owner's answers; never a result (Decision 0181).
    blocked_output_sha256: str | None = None
    artifacts: dict[str, dict[str, Any]] = field(default_factory=dict)
    notes: str = ""
    questions: list[dict[str, Any]] = field(default_factory=list)
    summary: str | None = None  # what was worked out, for the owner (§7.2; Decision 0254)
    determinations: list[dict[str, Any]] = field(default_factory=list)
    process_feedback: list[Any] = field(default_factory=list)
    dispositions: list[Any] = field(default_factory=list)
    rating_signal: dict[str, str] | None = None
    unchanged: list[dict[str, str]] = field(default_factory=list)  # standing records declared unchanged (§7.2)
    problems: list[str] = field(default_factory=list)
    #: ``passed`` / ``failed`` when the step's output schema was checked; ``None`` when not (0087).
    output_schema: str | None = None

    def registered(self) -> dict[str, Any]:
        """The hashes downstream steps may consume once the step passes."""
        return {"output_sha256": self.output_sha256, "artifacts": self.artifacts,
                **({"blocked_output_sha256": self.blocked_output_sha256} if self.blocked_output_sha256 else {}),
                **({"unchanged": self.unchanged} if self.unchanged else {})}


def _schema_errors(schema: dict[str, Any], value: Any) -> list[str]:
    validator = Draft202012Validator(schema, format_checker=Draft202012Validator.FORMAT_CHECKER)
    out = []
    for err in sorted(validator.iter_errors(value), key=lambda e: list(map(str, e.absolute_path))):
        loc = "/".join(str(p) for p in err.absolute_path) or "(root)"
        out.append(f"output {loc}: {err.message}")
    return out


def rating_signal_problems(ctx: RunContext, signal: dict[str, str]) -> list[str]:
    """A ``rating_signal`` names a declared axis (``level`` for one scale) and a value on it (§8.10)."""
    sc = tailoring.scales(ctx.recipe.recipe.complexity)
    if not sc:
        return [f"rating_signal: {ctx.recipe.recipe.ref} rates no complexity"]
    axis, value = signal["axis"], signal["suggested"]
    if axis not in sc:
        return [f"rating_signal axis {axis!r} is not declared; axes: {', '.join(sc)}"]
    if value not in sc[axis]:
        return [f"rating_signal suggested {value!r} is not on axis {axis!r} ({', '.join(sc[axis])})"]
    return []


def _asked_for(packet_dir: Path) -> tuple[str | None, bool, bool]:
    """What the packet asked of the result (§7.1): its question format (``None``: a packet from before there was one), and
    whether determinations, and whether a summary, are required."""
    try:
        manifest = json.loads(read_text(packet_dir / "manifest.json"))
    except (OSError, ValueError):  # expected: verify_packet has already reported a missing or unreadable manifest
        return None, False, False
    if not isinstance(manifest, dict):
        return None, False, False
    required = manifest.get("determinations") == "required"
    return manifest.get("questions"), required, required or manifest.get("summary") == "required"


def _informed(step: Step, sub: Submission, packet_dir: Path, result: Result) -> list[str]:
    """The rules for what the owner is told and asked (§7.2; Decisions 0198, 0254), as far as the packet asked for them."""
    fmt, required, summary = _asked_for(packet_dir)
    parts = None
    if step.proposes_runs and result.status == "completed":
        listed = result.output.get("parts") if isinstance(result.output, dict) else None
        parts = [p["id"] for p in listed or [] if isinstance(p, dict) and isinstance(p.get("id"), str)]
    out = determination_problems(sub.summary, sub.determinations, parts)
    if result.status == "completed":
        if summary and not (sub.summary or "").strip():
            out.append("summary is required: what you worked out, for the owner, in 45 words or fewer")
        if required and not sub.determinations:
            out.append("determinations is required: what you worked out that shapes the project or a later question")
    if fmt in (LAYERED, INFORMED):  # a packet from before asked for none (Decision 0198, item 7)
        out += layered_problems(sub.questions)
    if fmt == INFORMED:
        name_the_recommended_option(sub.questions)
        out += informed_problems(sub.questions, sub.determinations, parts)
    return out


def read_result(ctx: RunContext, step: Step, result_dir: Path, packet_dir: Path, expected_packet_sha256: str) -> Submission:
    sub = Submission()
    recorded, problems = verify_packet(packet_dir)
    sub.problems += problems
    if recorded is not None and recorded != expected_packet_sha256:
        sub.problems.append("the packet on disk is not the one the runtime recorded for this attempt")

    rpath = result_dir / "result.json"
    if not rpath.is_file() or rpath.is_symlink():
        sub.problems.append("result/result.json is missing")
        return sub
    raw = rpath.read_bytes()
    sub.result_sha256 = ctx.log.cas.put(raw)
    try:
        obj = json.loads(read_text(rpath))
        result = Result.model_validate(obj)
    except json.JSONDecodeError as e:
        sub.problems.append(f"result.json is not valid JSON ({e})")
        return sub
    except ValidationError as e:
        for err in e.errors():
            loc = ".".join(str(x) for x in err["loc"]) or "(root)"
            sub.problems.append(f"result.json {loc}: {err['msg']}")
        return sub

    sub.status = result.status
    sub.notes = result.notes
    sub.questions = list(result.questions_for_human)
    sub.summary = result.summary
    sub.determinations = [d.model_dump(exclude_none=True) for d in result.determinations]
    sub.problems += _informed(step, sub, packet_dir, result)
    sub.process_feedback = list(result.process_feedback)
    sub.dispositions = list(result.dispositions)
    sub.unchanged = [u.model_dump() for u in result.unchanged]
    if result.rating_signal is not None:
        sub.rating_signal = result.rating_signal.model_dump()
        sub.problems += rating_signal_problems(ctx, sub.rating_signal)
    if result.protocol != PROTOCOL:
        sub.problems.append(f"protocol is {result.protocol!r}; expected {PROTOCOL!r}")
    if result.packet_sha256 != expected_packet_sha256:
        sub.problems.append("packet_sha256 does not match this attempt's packet")
    if result.status != "completed":
        if result.status == "blocked" and result.output not in (None, {}, []):
            # Kept, never validated or consumed: the retry after the owner's answers builds on it (Decision 0181, item 3).
            try:
                sub.blocked_output_sha256 = ctx.log.cas.put(canonical_json(result.output).encode("utf-8"))
            except (TypeError, ValueError):  # expected: never, as json.loads only yields JSON values; the retry then has no prior output
                pass
        return sub

    if step.output_schema:
        errors = _schema_errors(output_schema_for(ctx.recipe, step), result.output)
        sub.problems += errors
        sub.output_schema = "failed" if errors else "passed"
    try:
        sub.output_sha256 = ctx.log.cas.put(canonical_json(result.output).encode("utf-8"))
    except (TypeError, ValueError) as e:  # pragma: no cover - json.loads only yields JSON values
        sub.problems.append(f"output is not JSON ({e})")
    sub.output = result.output
    _ingest_artifacts(ctx, step, result, result_dir, sub)
    return sub


def _ingest_artifacts(ctx: RunContext, step: Step, result: Result, result_dir: Path, sub: Submission) -> None:
    declared = {a.name: a for a in step.artifacts}
    root = result_dir.resolve()
    for item in result.artifacts:
        if item.name not in declared:
            sub.problems.append(f"artifact {item.name!r} is not declared by this step")
            continue
        if item.name in sub.artifacts:
            sub.problems.append(f"artifact {item.name!r} is listed more than once")
            continue
        rel = PurePosixPath(item.path.replace("\\", "/"))
        target = result_dir / rel
        if rel.is_absolute() or ".." in rel.parts:
            sub.problems.append(f"artifact {item.name!r}: path {item.path!r} must be inside the result directory")
            continue
        if target.is_symlink() or not target.resolve().is_relative_to(root):
            sub.problems.append(f"artifact {item.name!r}: {item.path!r} is a link; artifacts must be regular files in the result directory")
            continue
        if not target.is_file():
            sub.problems.append(f"artifact {item.name!r}: {item.path!r} does not exist")
            continue
        sha = ctx.log.cas.put_file(target)
        entry: dict[str, Any] = {"sha256": sha, "filename": rel.name}
        if declared[item.name].media_type:
            entry["media_type"] = declared[item.name].media_type
        sub.artifacts[item.name] = entry
    from .handoff import standing_role_for

    for name, a in declared.items():
        if standing_role_for(ctx.recipe.recipe, step.id, name) is not None:
            continue  # a standing record: returned or declared unchanged, which the handoff check enforces (§8.7)
        if a.required and name not in sub.artifacts and not any(i.name == name for i in result.artifacts):
            sub.problems.append(f"required artifact {name!r} is missing")


# ---------------------------------------------------------------------------
# Script gates
# ---------------------------------------------------------------------------


@dataclass
class GateOutcome:
    passed: bool
    reasons: list[str] = field(default_factory=list)
    data: dict[str, Any] = field(default_factory=dict)
    configuration_error: bool = False  # retrying cannot help; the owner must fix configuration


def _gate_env(ctx: RunContext, step_path: str) -> dict[str, str]:
    env = {k: os.environ[k] for k in GATE_ENV_ALLOW if k in os.environ}
    env.update({"BATON_RUN_ID": ctx.run_id, "BATON_STEP_PATH": step_path})
    return env


#: An ``item`` value a gate command may hold: the shell runs the command, so nothing it could read as syntax.
_SAFE_ITEM_TEXT = re.compile(r"^[A-Za-z0-9._@:+/-]*$")


class _UnsafeItemText:
    """An ``item`` string a gate command must not hold; rendering it fails the render, so the command never runs."""

    def __init__(self, text: str):
        self.text = text

    def __str__(self) -> str:
        raise jinja2.TemplateError(f"item value {self.text!r} is not safe in a command (letters, digits and ._@:+/- only)")


def _safe_item(value: Any) -> Any:
    if isinstance(value, dict):
        return {k: _safe_item(v) for k, v in value.items()}
    if isinstance(value, list):
        return [_safe_item(v) for v in value]
    if isinstance(value, str) and not _SAFE_ITEM_TEXT.match(value):
        return _UnsafeItemText(value)
    return value


def render_command(ctx: RunContext, template: str, step_path: str | None = None) -> str:
    """Substitute ``project.*``, ``paths.*``, ``run.id`` / ``run.slug`` and, for a step in a ``foreach`` instance,
    ``item.*`` in a gate command. Undefined names raise.

    ``run.slug`` is the value ``publish.to`` gets (Decision 0107); a slug is lower-case words joined by hyphens, so it is
    safe in a shell command. ``item`` is the instance's current item (§5.2; Decision 0164): a text value is allowed only
    when it holds nothing a shell could read as syntax, since an item comes from a step's output.
    """
    env = jinja2.Environment(undefined=jinja2.StrictUndefined, autoescape=False, keep_trailing_newline=False)
    variables: dict[str, Any] = {
        "project": ctx.project.get("project", {}),
        "paths": ctx.project.get("paths", {}),
        "run": {"id": ctx.run_id, "slug": ctx.record().started.get("slug") or ctx.run_id},
    }
    if step_path is not None and "item" in template:
        from . import groups
        from .packet import view_of

        loc = groups.locate(ctx.recipe, step_path)
        if loc is not None and loc.frame is not None:
            try:
                variables["item"] = _safe_item(view_of(ctx).item_value(loc))
            except LookupError:  # expected: no enclosing foreach; `item` stays undefined and the render says so
                pass
    return env.from_string(template).render(**variables)


def run_script_gate(ctx: RunContext, gate: ScriptGate, step_path: str, root: Path | None = None) -> GateOutcome:
    """Run the command in the project root (or ``cwd`` inside it) under a reduced environment.

    ``root``: another folder to run it in instead, a scratch copy of the project for a shadow attempt (§8.7).
    """
    try:
        command = render_command(ctx, gate.run, step_path)
    except jinja2.TemplateError as e:
        return GateOutcome(False, [f"script gate command {gate.run!r} cannot be rendered: {e}"], {"command": gate.run}, True)
    root = (root or ctx.store.root).resolve()
    cwd = (root / gate.cwd).resolve() if gate.cwd else root
    if not cwd.is_relative_to(root) or not cwd.is_dir():
        return GateOutcome(False, [f"script gate cwd {gate.cwd!r} is not a directory inside the project"], {"command": command}, True)
    timeout = gate.timeout_s or DEFAULT_SCRIPT_TIMEOUT_S
    started = time.monotonic()
    proc = subprocess.Popen(
        command,
        shell=True,
        cwd=cwd,
        env=_gate_env(ctx, step_path),
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        start_new_session=os.name == "posix",
    )
    timed_out = False
    try:
        out, _ = proc.communicate(timeout=timeout)
    except subprocess.TimeoutExpired:
        timed_out = True
        kill_tree(proc)
        out, _ = proc.communicate()
    duration = round(time.monotonic() - started, 3)
    # Output enters the run's record, so it is redacted first (§15.2).
    out = redact_bytes(out or b"")
    output_sha = ctx.log.cas.put(out)
    data = {"command": command, "exit_code": proc.returncode, "duration_s": duration, "output_sha256": output_sha}
    if timed_out:
        data["timed_out"] = True
        return GateOutcome(False, [f"`{command}` did not finish within {timeout} s"] + _tail(out), data)
    if proc.returncode != 0:
        return GateOutcome(False, [f"`{command}` exited {proc.returncode}"] + _tail(out), data)
    return GateOutcome(True, [], data)


def _tail(out: bytes | None) -> list[str]:
    text = (out or b"").decode("utf-8", errors="replace").rstrip()
    if not text:
        return []
    lines = text.splitlines()[-FEEDBACK_TAIL_LINES:]
    return ["output (last lines):\n" + "\n".join(lines)]
