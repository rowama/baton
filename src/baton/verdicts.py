"""Program verdicts: three answers for one inspection (§8.10; Decisions 0229, 0232, 0234).

A ``program_verdict`` gate (§5.9) makes a program's structured verdict on the work it checks binding. Intake keeps three
answers apart, each from its own evidence:

- **execution**: did the program run to a clean end? From the supervisor's record of the runner (its exit, a time
  limit) and the runner's own ``execution.json`` (§7.2), checked against this attempt's packet; never from anything the
  program writes. ``succeeded``, ``failed``, ``timed_out`` or ``unknown``.
- **report**: is its report usable under the declared contract? ``valid``, ``missing``, ``invalid`` or ``untrusted``
  (the run itself is not trusted, so neither is what it wrote).
- **verdict**: what the program found. ``passed`` (every examined item passed), ``failed`` or ``unknown``.

``clearance`` follows: ``complete`` when the verdict passed with nothing left open, ``pending`` when items remain for
the designated resolver, ``blocked`` on a failed verdict, ``none`` when there is no trustworthy verdict.

Nothing here appends to a log: the engine records what :func:`assess` returns as ``verdict_recorded``.
"""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from .models import ProgramVerdictGate, Step

#: The runner's own record (written by ``program_runner``).
from .program_runner import EXECUTION_FILE, EXECUTION_FORMAT


def verdict_gates(step: Step) -> list[tuple[int, ProgramVerdictGate]]:
    """The step's declared verdict gates, with their indexes."""
    return [(i, g) for i, g in enumerate(step.gates) if isinstance(g, ProgramVerdictGate)]


def read_execution(result_dir: Path, packet_sha256: str) -> dict[str, Any] | None:
    """The runner's record for this attempt, or ``None`` when absent, unreadable or for another packet."""
    try:
        body = json.loads((result_dir / EXECUTION_FILE).read_text(encoding="utf-8"))
    except (OSError, ValueError):  # expected: no record (not run by the runner, or it died first); execution is then unknown
        return None
    if not isinstance(body, dict) or body.get("format") != EXECUTION_FORMAT or body.get("packet_sha256") != packet_sha256:
        return None
    child, report = body.get("child"), body.get("report")
    if not isinstance(child, dict) or not isinstance(report, dict) or not isinstance(child.get("exit_code"), int):
        return None
    return body


def _items(value: Any, field: str, problems: list[str]) -> list[dict[str, Any]]:
    if not isinstance(value, list):
        problems.append(f"{field} must be a list")
        return []
    out, seen = [], set()
    for k, item in enumerate(value):
        if not isinstance(item, dict):
            problems.append(f"{field}[{k}] must be an object with an id and a description")
            continue
        ident, desc = item.get("id"), item.get("description")
        if not isinstance(ident, str) or not ident.strip():
            problems.append(f"{field}[{k}] has no id")
            continue
        if not isinstance(desc, str):
            problems.append(f"{field}[{k}] ({ident}) has no description")
            continue
        if ident in seen:
            problems.append(f"{field} lists {ident!r} more than once")
            continue
        seen.add(ident)
        out.append(item)
    return out


def report_problems(gate: ProgramVerdictGate, output: Any) -> tuple[list[str], dict[str, Any]]:
    """Why a report is unusable under the gate's contract, even when the step's schema accepts it; and what it says.

    The verdict is a boolean. With a defects field, a false verdict lists at least one defect and a true one none.
    Item ids are nonempty and unique, and a defect and an open item never share one.
    """
    problems: list[str] = []
    if not isinstance(output, dict):
        return ["the report is not a JSON object"], {}
    passed = output.get(gate.passed)
    if not isinstance(passed, bool):
        problems.append(f"{gate.passed} must be true or false")
    defects = _items(output.get(gate.defects), gate.defects, problems) if gate.defects else []
    unresolved = _items(output.get(gate.unresolved), gate.unresolved, problems) if gate.unresolved else []
    if gate.defects and isinstance(passed, bool):
        if passed and defects:
            problems.append(f"{gate.passed} is true but {gate.defects} lists {len(defects)} defect(s)")
        if not passed and not defects and isinstance(output.get(gate.defects), list):
            problems.append(f"{gate.passed} is false but {gate.defects} lists no defect")
    both = sorted({d["id"] for d in defects} & {u["id"] for u in unresolved})
    if both:
        problems.append(f"{', '.join(both)} is both a defect and an open item")
    return problems, {"passed": passed if isinstance(passed, bool) else None, "defects": defects, "unresolved": unresolved}


def subject_version(manifest: dict[str, Any], subject: str) -> list[dict[str, Any]]:
    """The pinned version of the subject input: each packet entry's source and hash (§7.1)."""
    out = []
    for e in sorted((e for e in manifest.get("inputs") or [] if e.get("name") == subject), key=lambda e: e.get("index") or 0):
        out.append({k: e[k] for k in ("from", "kind", "sha256", "source", "index") if e.get(k) is not None})
    return out


def execution_of(evidence: dict[str, Any] | None, worker_exit: dict[str, Any] | None) -> str:
    """``succeeded``, ``failed``, ``timed_out`` or ``unknown`` (see the module doc)."""
    if worker_exit is not None and worker_exit.get("timed_out"):
        return "timed_out"
    if worker_exit is None or evidence is None or worker_exit.get("exit_code") != 0:
        return "unknown"  # no supervisor record of the run, or the runner itself did not end cleanly
    child = evidence["child"]
    if child.get("exit_code") != 0 or child.get("left_running"):
        return "failed"
    return "succeeded"


def assess(
    gate: ProgramVerdictGate, index: int, *, execution: str, evidence: dict[str, Any] | None, status: str | None, output: Any,
    intake_problems: list[str],
) -> dict[str, Any]:
    """The three answers, the clearance they give, the items and the diagnostics, for one verdict gate on one attempt."""
    rec: dict[str, Any] = {"gate": index, "execution": execution, "report": "untrusted", "verdict": "unknown", "clearance": "none",
                           "defects": [], "unresolved": [], "problems": []}
    if execution != "succeeded":
        return rec
    state = ((evidence or {}).get("report") or {}).get("state")
    if state != "read" or status != "completed":
        rec["report"] = "missing" if state == "missing" else "invalid"
        err = ((evidence or {}).get("report") or {}).get("error")
        rec["problems"] = [err] if err else [f"the runner could not read the report ({state or 'no record'})"]
        return rec
    if intake_problems:  # the schema or provenance check already says why; the contract checks would repeat it
        rec["report"], rec["problems"] = "invalid", list(intake_problems)
        return rec
    problems, said = report_problems(gate, output)
    if problems:
        rec["report"], rec["problems"] = "invalid", problems
        return rec
    rec["report"] = "valid"
    rec["defects"], rec["unresolved"] = said["defects"], said["unresolved"]
    if not said["passed"]:
        rec["verdict"], rec["clearance"] = "failed", "blocked"
    else:
        rec["verdict"] = "passed"
        rec["clearance"] = "pending" if said["unresolved"] else "complete"
    return rec


def describe(rec: dict[str, Any]) -> str:
    """One sentence for the owner: what the check did and what it means for the work (§13.8)."""
    ex, rep, ver = rec.get("execution"), rec.get("report"), rec.get("verdict")
    if ex == "timed_out":
        return "The check did not finish in time, so there is no verdict yet."
    if ex == "failed":
        return "The check itself failed before it could judge the work, so there is no verdict yet."
    if ex == "unknown":
        return "Baton has no record that the check ran, so its report is not trusted."
    if rep == "missing":
        return "The check ran but produced no report. The work is waiting for a usable check."
    if rep != "valid":
        return "The check ran but its report is not usable. The work is waiting for a usable check."
    if ver == "failed":
        found = "; ".join(d["description"] for d in rec.get("defects") or []) or "a problem"
        return f"The check ran and found: {found}. The work needs correction."
    if rec.get("clearance") == "pending":
        n = len(rec.get("unresolved") or [])
        return f"The check ran and found no problem, but {n} item{'s' if n != 1 else ''} still need{'s' if n == 1 else ''} a decision."
    return "The check ran and the work passed."


#: A resolver's conclusion on an open item (§9.1; Decision 0232, Q5; Decision 0234, item 2).
OUTCOMES = ("satisfied", "defect")


def check_resolutions(requested: list[dict[str, Any]], given: Any) -> tuple[list[dict[str, Any]], list[str]]:
    """The resolver's conclusions, checked as a whole: one per requested item, each with an outcome and its evidence.

    Returns ``(resolutions, problems)``; any problem leaves every item open. An empty answer, an item answered twice,
    one left out, or one that was not asked about is a problem: a resolver cannot clear what it did not examine.
    """
    want = [r["id"] for r in requested]
    if not isinstance(given, list) or not given:
        return [], [f"give a conclusion for each open item: {', '.join(want)}"]
    out, seen, problems = [], set(), []
    for k, r in enumerate(given):
        if not isinstance(r, dict):
            problems.append(f"item {k} must be an object with id, outcome and evidence")
            continue
        ident, outcome, evidence = r.get("id"), r.get("outcome"), r.get("evidence")
        if ident not in want:
            problems.append(f"{ident!r} is not one of the open items ({', '.join(want)})")
            continue
        if ident in seen:
            problems.append(f"{ident!r} is answered more than once")
            continue
        seen.add(ident)
        if outcome not in OUTCOMES:
            problems.append(f"{ident}: outcome must be satisfied or defect")
        if not isinstance(evidence, str) or not evidence.strip():
            problems.append(f"{ident}: give the evidence for the conclusion")
        out.append({"id": ident, "outcome": outcome, "evidence": evidence})
    missing = [i for i in want if i not in seen]
    if missing:
        problems.append(f"no conclusion for {', '.join(missing)}")
    return (out if not problems else []), problems


def checks(events: list[Any], step_path: str) -> list[dict[str, Any]]:
    """Each verdict gate's latest recorded occurrence on a step, as the owner and the Director see it (§13.1, §13.8).

    The three answers, the clearance as it now stands, the defects and the items still open, who settled which item,
    and any exception, all derived from the same recorded occurrence: nothing here is re-read from the report.
    """
    latest: dict[int, Any] = {}
    for e in events:
        if e.type == "verdict_recorded" and e.step_path == step_path:
            latest[e.data["gate"]] = e
    out = []
    for gate, ev in sorted(latest.items()):
        d = ev.data
        settled = [{**r, "by": e.data.get("by")} for e in events if e.type == "verdict_resolved" and e.data.get("verdict_seq") == ev.seq
                   for r in e.data.get("resolutions") or []]
        done = {r["id"] for r in settled}
        defects = [x["id"] for x in d.get("defects") or []] + [r["id"] for r in settled if r["outcome"] == "defect"]
        waiver = next((e for e in reversed(events) if e.type == "gate_waived" and e.data.get("verdict_seq") == ev.seq), None)
        open_items = [u["id"] for u in d.get("unresolved") or [] if u["id"] not in done]
        clearance = d.get("clearance")
        if defects and clearance != "none":
            clearance = "blocked"
        elif clearance == "pending" and not open_items:
            clearance = "complete"
        row: dict[str, Any] = {"gate": gate, "verdict_seq": ev.seq, "attempt": ev.attempt, "execution": d.get("execution"),
                               "report": d.get("report"), "verdict": d.get("verdict"), "clearance": clearance, "defects": defects,
                               "open_items": open_items, "subject": d.get("subject"), "text": describe(d)}
        if d.get("problems"):
            row["problems"] = d["problems"]
        if settled:
            row["settled"] = [{"id": r["id"], "outcome": r["outcome"], "by": r["by"]} for r in settled]
            if any(r["outcome"] == "defect" for r in settled):
                row["text"] = f"{row['text']} A {settled[0]['by']} confirmed a problem in an item it left open: the work needs correction."
            elif not open_items:
                row["text"] = "The check ran and found no problem; every item it left open was settled as satisfied."
        if waiver is not None:
            w = waiver.data
            row["exception"] = {"decision_id": w.get("decision_id"), "covers": w.get("covers") or [], "reason": w.get("reason")}
            row["text"] = f"{row['text']} The owner made an exception for this result ({', '.join(row['exception']['covers']) or 'its problems'}); the verdict stays failed."
        out.append(row)
    return out

