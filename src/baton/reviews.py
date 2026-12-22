"""Reviews (L4, §9): review steps, findings and dispositions, waivers, protected files.

Nothing here appends to a log; ``engine.py`` turns what this module computes
into events.

**Review steps.** A ``type: review`` gate is done by a separate reviewer. When
intake reaches the gate, the step stays ``verifying`` and the runtime readies a
review at ``<step_path>~review`` (``~review.<gate index>`` when the step has
several review gates). The review is an ordinary step to the state machine:
the Director picks a reviewer from ``eligible`` (the gate's
``reviewer_requires`` and ``independence``) and dispatches it. Its packet holds
the step's inputs, the result under review and the rubric; it returns
``baton:findings``. Its findings then decide the step's gate.

**Lines.** The findings of one review, evaluated again and again (attempts of
a step, iterations of a loop), form a *line*: ``<step path>#<gate>`` at top
level, ``<instance path>/<step id>#<gate>`` inside a group (the same across
iterations). A finding is identified by its line and the id the reviewer gave
it; reviewers are asked to reuse the id of a finding they still see.

**Statuses** (§9.2, §18 #12). At each evaluation every reported finding is
``open``, except one the owner accepted as a risk at the previous evaluation
(``accepted-risk``, carried while it is re-reported). ``fixed`` and
``rejected`` never close a finding at a gate: they are claims the next review
confirms (by not re-reporting the id) or refutes (by reporting it again).
A previous finding the next review does not report is ``resolved``.

**Rounds** (§9.2; Decision 0244). A line's evaluations are its rounds. The first
finds everything; from the second on, a finding the line has not seen says where
it came from (``origin``), checked at intake (``origin_problems``). One missed
until round ``LATE_FROM`` or later is ``late``: it stays on record and does not
send the work back, unless the owner asks for the fix. ``review_restarted``
starts the rounds over; what was reported before stays known.

**Waivers** (§9.3). One owner decision covers one gate occurrence: a failed
occurrence the step still holds, or else the next occurrence (``scope:
next``), consumed by the next evaluation of that gate (an event carrying
``waiver_seq``).
"""

from __future__ import annotations

import hashlib
import os
import re
from pathlib import Path
from typing import Any

from .models import FindingsGate, ProgramVerdictGate, ReviewGate, SchemaGate, Step

REVIEW_MARK = "~review"
#: The runtime-made step where a reviewer settles the items a program verdict left open (§9.1).
SETTLE_MARK = "~settle"
FINDINGS_REF = "baton:findings"
RESOLUTIONS_REF = "baton:resolutions"
#: Gate names that are not declared gates (§9.3).
IMPLICIT_WAIVABLE = ("independence", "protected", "record_format")
WORKER_DISPOSITIONS = ("fixed", "rejected")
DISPOSITIONS = ("fixed", "rejected", "accepted-risk")
#: Declared gate types a waiver may cover; human gates are decided, schema failures are rejections.
WAIVABLE_TYPES = ("script", "review", "findings")
#: From this round on, a finding that was simply missed before is ``late`` (§9.2; Decision 0244).
LATE_FROM = 3
#: Severities of a late finding the owner must hear about before accepting the work, when the gate blocks on them.
LATE_SERIOUS = ("critical", "high")
#: The field that carries each origin's evidence (§9.2; Decision 0244).
_ORIGIN_EVIDENCE = {"revision": "caused_by", "new_information": "answer", "missed": "shown_by"}


# ---------------------------------------------------------------------------
# Review steps
# ---------------------------------------------------------------------------


def review_gate_indices(step: Step) -> list[int]:
    return [i for i, g in enumerate(step.gates) if isinstance(g, ReviewGate)]


def review_suffix(step: Step, gate_index: int) -> str:
    return REVIEW_MARK if len(review_gate_indices(step)) == 1 else f"{REVIEW_MARK}.{gate_index}"


def review_path(parent_path: str, step: Step, gate_index: int) -> str:
    return parent_path + review_suffix(step, gate_index)


def split_review(path: str) -> tuple[str, str] | None:
    """``(parent path, suffix)`` for a review path, else ``None``."""
    head, _, last = path.rpartition("/")
    if "~" not in last:
        return None
    base, suffix = last.split("~", 1)
    return (f"{head}/{base}" if head else base), "~" + suffix


_NODES: dict[tuple[int, str], Step] = {}
_TARGETS: dict[int, tuple[Step, int]] = {}


def settle_gate_indices(step: Step) -> list[int]:
    return [i for i, g in enumerate(step.gates) if isinstance(g, ProgramVerdictGate) and g.resolve_with == "reviewer"]


def settle_path(parent_path: str, step: Step, gate_index: int) -> str:
    return parent_path + (SETTLE_MARK if len(settle_gate_indices(step)) == 1 else f"{SETTLE_MARK}.{gate_index}")


def _settle_node(parent: Step, suffix: str) -> Step | None:
    """The runtime-made step where a reviewer settles a verdict's open items: the gate's ``reviewer_requires``,
    ``rubric`` and ``independence``, the inspector's inputs, ``baton:resolutions`` out."""
    idxs = settle_gate_indices(parent)
    if suffix == SETTLE_MARK and len(idxs) == 1:
        gi = idxs[0]
    else:
        m = re.fullmatch(re.escape(SETTLE_MARK) + r"\.([0-9]+)", suffix)
        if m is None or len(idxs) < 2 or int(m.group(1)) not in idxs:
            return None
        gi = int(m.group(1))
    key = (id(parent), suffix)
    if key not in _NODES:
        gate = parent.gates[gi]
        assert isinstance(gate, ProgramVerdictGate) and gate.reviewer_requires is not None
        node = Step.model_construct(
            id=parent.id + suffix, title=f"Settle open items: {parent.title or parent.id}", depends_on=[], applies_to=None,
            requires=gate.reviewer_requires, prompt=gate.rubric, inputs=list(parent.inputs), output_schema=RESOLUTIONS_REF,
            artifacts=[], gates=[SchemaGate(type="schema")], workspace="none", protect=None, effort=None, effort_from=None,
            independence=gate.independence, doc_template=None,
        )
        _NODES[key] = node
        _TARGETS[id(node)] = (parent, gi)
    return _NODES[key]


def is_settle(node: Any) -> bool:
    """A runtime-made step that settles a program verdict's open items."""
    return isinstance(node, Step) and node.output_schema == RESOLUTIONS_REF


def review_node(parent: Step, suffix: str) -> Step | None:
    """The runtime-made step that does ``parent``'s review gate named by ``suffix``, or settles a verdict's open items."""
    if suffix.startswith(SETTLE_MARK):
        return _settle_node(parent, suffix)
    idxs = review_gate_indices(parent)
    if suffix == REVIEW_MARK and len(idxs) == 1:
        gi = idxs[0]
    else:
        m = re.fullmatch(re.escape(REVIEW_MARK) + r"\.([0-9]+)", suffix)
        if m is None or len(idxs) < 2 or int(m.group(1)) not in idxs:
            return None
        gi = int(m.group(1))
    key = (id(parent), suffix)
    if key not in _NODES:
        gate = parent.gates[gi]
        assert isinstance(gate, ReviewGate)
        caps = gate.reviewer_requires.capabilities
        node = Step.model_construct(
            id=parent.id + suffix,
            title=f"Review: {parent.title or parent.id}",
            depends_on=[],
            applies_to=None,
            requires=gate.reviewer_requires,
            prompt=gate.rubric,
            inputs=list(parent.inputs),
            output_schema=FINDINGS_REF,
            artifacts=[],
            gates=[SchemaGate(type="schema")],
            workspace="read" if "workspace_read" in caps else "none",
            protect=None,
            effort=None,
            effort_from=None,
            independence=gate.independence,
            doc_template=None,
        )
        _NODES[key] = node
        _TARGETS[id(node)] = (parent, gi)
    return _NODES[key]


def review_target(node: Step) -> tuple[Step, int] | None:
    """``(parent step, gate index)`` when ``node`` is a review step, else ``None``."""
    return _TARGETS.get(id(node))


def is_reviewer(node: Any) -> bool:
    """Steps whose output is findings: review steps and steps with ``output_schema: baton:findings``."""
    return isinstance(node, Step) and node.output_schema == FINDINGS_REF


# ---------------------------------------------------------------------------
# Lines, statuses, dispositions
# ---------------------------------------------------------------------------


def line_of(loc: Any, gate: int) -> str:
    """The line of findings recorded on the step at ``loc`` (a ``groups.Located``) by gate ``gate``."""
    f = loc.frame
    base = f"{f.instance_path}/{loc.node.id}" if f is not None else loc.path
    return f"{base}#{gate}"


def reviewer_line(recipe: Any, node: Step, loc: Any) -> str | None:
    """The line the reviewer ``node`` at ``loc`` evaluates: its step's review gate, or its own first findings gate."""
    from . import groups

    target = review_target(node)
    if target is None:
        gi = next((i for i, g in enumerate(node.gates) if isinstance(g, FindingsGate)), None)
        return None if gi is None else line_of(loc, gi)
    split = split_review(loc.path)
    assert split is not None
    ploc = groups.locate(recipe, split[0])
    assert ploc is not None
    return line_of(ploc, target[1])


def evaluations(events: list[Any], line: str) -> list[Any]:
    return [e for e in events if e.type == "findings_recorded" and e.data.get("line") == line]


def round_of(events: list[Any], line: str) -> int:
    """The round the next evaluation of ``line`` will be, from 1 since the review last started over (§9.2; Decision 0244)."""
    since = next((e.seq for e in reversed(events) if e.type == "review_restarted" and e.data.get("line") == line), 0)
    return sum(1 for e in evaluations(events, line) if e.seq > since) + 1


def reported(events: list[Any], line: str) -> dict[str, dict[str, Any]]:
    """Every finding ``line`` has reported, by id, as last reported, with the round that did."""
    out: dict[str, dict[str, Any]] = {}
    for n, e in enumerate(evaluations(events, line), start=1):
        for f in e.data.get("findings") or []:
            out[f["id"]] = {**f, "round": e.data.get("round", n)}
    return out


def to_fix(events: list[Any], line: str) -> set[str]:
    """Late findings of ``line`` the owner asked to have fixed: they block again while they are reported."""
    return {i for e in events if e.type == "human_decision" and e.data.get("kind") == "late_finding" and e.data.get("line") == line
            and e.data.get("decision") == "fix" for i in e.data.get("findings") or []}


def misses(events: list[Any]) -> list[dict[str, Any]]:
    """What the reviews of one run missed (§12.4; Decision 0244): each finding first reported as ``missed``, with its
    ``line``, ``seq`` and ``round``, and the round before it that missed it: its reviewer and coverage notes. Those from
    before a review started over because Baton or the recipe was at fault are left out."""
    fault = {e.data["line"]: e.seq for e in events if e.type == "review_restarted" and e.data.get("cause") == "process_fault"}
    worker = {(e.step_path, e.attempt): e.data.get("profile") for e in events if e.type == "dispatched"}
    before: dict[str, Any] = {}
    out = []
    for e in events:
        if e.type != "findings_recorded":
            continue
        line, prev = e.data.get("line"), before.get(e.data.get("line"))
        before[line] = e
        if prev is None or e.seq < fault.get(line, 0):
            continue
        for f in e.data.get("findings") or []:
            if f.get("origin") == "missed":
                out.append({**{k: f[k] for k in ("id", "severity", "title", "location", "shown_by", "would_block") if k in f},
                            "line": line, "seq": e.seq, "round": e.data.get("round"), "step_path": e.step_path,
                            "serious_late": f["id"] in (e.data.get("late") or []),
                            "missed_by": prev.data.get("reviewer") or worker.get((prev.step_path, prev.attempt)) or "?",
                            "notes": prev.data.get("coverage_notes") or "", "partial": bool(prev.data.get("partial"))})
    return out


def new_information(events: list[Any], after_seq: int) -> list[dict[str, str]]:
    """What the owner said after ``after_seq``: each answer by its question's id, any other decision with words by its
    decision id. Decisions about a finding or a waiver say nothing new about the work."""
    out = []
    for e in events:
        if e.type != "human_decision" or e.seq <= after_seq or e.data.get("kind") in ("finding", "waiver"):
            continue
        if e.data.get("kind") == "answers":
            for a in e.data.get("answers") or []:
                ans = a.get("answer")
                out.append({"id": str(a.get("id")), "text": ", ".join(map(str, ans)) if isinstance(ans, list) else str(ans or "")})
        elif e.data.get("decision_id") and str(e.data.get("note") or "").strip():
            out.append({"id": str(e.data["decision_id"]), "text": str(e.data["note"])})
    return out


def origin_problems(events: list[Any], line: str, output: Any) -> list[str]:
    """Why a review result's new findings are not accounted for (§9.2; Decision 0244); empty in the first round."""
    prev = latest_evaluation(events, line)
    if prev is None or round_of(events, line) == 1 or not isinstance(output, dict):
        return []
    known = reported(events, line)
    said = {x["id"] for x in new_information(events, prev.seq)}
    out = []
    for f in output.get("findings") or []:
        if not isinstance(f, dict) or f.get("id") in known:
            continue
        who, origin = f"finding {f.get('id')!r} is new in round {round_of(events, line)}", f.get("origin")
        if origin == "revision":
            if f.get("caused_by") not in known:
                out.append(f"{who}: origin revision needs caused_by, the id of an earlier finding of this review whose fix caused it; got {f.get('caused_by')!r}")
        elif origin == "new_information":
            if f.get("answer") not in said:
                out.append(f"{who}: origin new_information needs answer, the id of something the owner said since the previous round "
                           f"({', '.join(sorted(said)) or 'nothing was'}); got {f.get('answer')!r}")
        elif origin == "missed":
            if not str(f.get("shown_by") or "").strip():
                out.append(f"{who}: origin missed needs shown_by, where the version reviewed last time already showed the problem")
        else:
            out.append(f"{who}: it needs an origin, one of revision, new_information, missed")
    return out


def latest_evaluation(events: list[Any], line: str) -> Any | None:
    evs = evaluations(events, line)
    return evs[-1] if evs else None


def dispositions_after(events: list[Any], line: str, after_seq: int) -> dict[str, Any]:
    """Latest ``finding_dispositioned`` per finding id on ``line`` after ``after_seq``."""
    out: dict[str, Any] = {}
    for e in events:
        if e.type == "finding_dispositioned" and e.data.get("line") == line and e.seq > after_seq:
            out[e.data["finding"]] = e
    return out


def effective(events: list[Any], evaluation: Any) -> list[dict[str, Any]]:
    """The findings of one evaluation with their current status and disposition."""
    disp = dispositions_after(events, evaluation.data["line"], evaluation.seq)
    out = []
    for f in evaluation.data.get("findings") or []:
        f = dict(f)
        d = disp.get(f["id"])
        if d is not None:
            f["disposition"] = {k: d.data.get(k) for k in ("disposition", "evidence", "by", "provisional", "decision_id") if d.data.get(k) is not None}
            if d.data["disposition"] == "accepted-risk":
                f["status"] = "accepted-risk"
            elif not d.data.get("provisional"):
                # Closed by the Director relaying evidence; a later review reporting it again reopens it.
                f["status"] = d.data["disposition"]
        out.append(f)
    return out


def evaluate(events: list[Any], line: str, output: dict[str, Any], block_on: list[str] | None) -> dict[str, Any]:
    """``findings_recorded`` data for a new evaluation of ``line`` (gate pass/fail is ``blocking == []``)."""
    findings = [f for f in output.get("findings") or [] if isinstance(f, dict)]
    coverage = output.get("coverage") or {}
    prev = latest_evaluation(events, line)
    prior = {f["id"]: f for f in effective(events, prev)} if prev is not None else {}
    known = reported(events, line)
    n, wanted = round_of(events, line), to_fix(events, line)
    block = set(block_on or [])
    rows: list[dict[str, Any]] = []
    counts: dict[str, int] = {}
    for f in findings:
        sev = f.get("severity", "?")
        counts[sev] = counts.get(sev, 0) + 1
        row = {k: f.get(k) for k in ("id", "severity", "title", "location") if f.get(k)}
        row["status"] = "open"
        if n > 1 and f.get("id") not in known and f.get("origin"):
            row.update({k: f[k] for k in ("origin", _ORIGIN_EVIDENCE[f["origin"]]) if f.get(k)})
            if f["origin"] == "missed":
                row["would_block"] = f.get("severity") in block  # a hit on the review's quality, whatever this round lets block
            if n >= LATE_FROM and f["origin"] == "missed":
                row["status"] = "late"
        elif n > 1 and known.get(f.get("id"), {}).get("status") == "late" and f.get("id") not in wanted:
            row.update({"status": "late", "carried": True})
        before = prior.get(f.get("id"))
        if before is not None:
            disp = before.get("disposition") or {}
            if before.get("status") == "accepted-risk":
                row["status"] = "accepted-risk"
                row["carried"] = True
                if disp.get("decision_id") or before.get("decision_id"):
                    row["decision_id"] = disp.get("decision_id") or before.get("decision_id")
            elif disp.get("disposition") in WORKER_DISPOSITIONS:
                row["reopened"] = disp["disposition"]  # the review still sees it: the claim is refuted
        rows.append(row)
    ids = {f.get("id") for f in findings}
    resolved = []
    for fid, before in prior.items():
        if fid in ids:
            continue
        r = {"id": fid, "severity": before.get("severity"), "title": before.get("title")}
        disp = (before.get("disposition") or {}).get("disposition") or (before["status"] if before.get("status") == "accepted-risk" else None)
        if disp:
            r["disposition"] = disp
            r["confirmed"] = disp in WORKER_DISPOSITIONS
        resolved.append(r)
    open_ = [r for r in rows if r["status"] == "open"]
    blocking = [r for r in open_ if r.get("severity") in block]
    data: dict[str, Any] = {
        "line": line,
        "round": n,
        "findings": rows,
        "counts": counts,
        "open": [r["id"] for r in open_],
        "blocking": [r["id"] for r in blocking],
        "partial": coverage.get("complete") is False,
    }
    late = [r["id"] for r in rows if r["status"] == "late" and r.get("severity") in block and r.get("severity") in LATE_SERIOUS]
    if late:
        data["late"] = late
    if prev is not None:
        data["previous_seq"] = prev.seq
        data["resolved"] = resolved
    if coverage.get("notes"):
        data["coverage_notes"] = coverage["notes"]
    return data


def late_reasons(findings: list[dict[str, Any]]) -> list[str]:
    return [f"late {f.get('severity')} finding {f['id']}: {f.get('title')}" + (f" ({f['location']})" if f.get("location") else "") for f in findings]


def blocking_reasons(data: dict[str, Any]) -> list[str]:
    out = []
    for r in data["findings"]:
        if r["id"] in data["blocking"]:
            again = f" (reported again after it was marked {r['reopened']})" if r.get("reopened") else ""
            out.append(f"open {r.get('severity')} finding {r['id']}: {r.get('title')}" + (f" ({r['location']})" if r.get("location") else "") + again)
    return out


def prior_findings(events: list[Any], line: str) -> dict[str, Any] | None:
    """What a reviewer is told about the previous evaluation of its line (``prior_findings``)."""
    prev = latest_evaluation(events, line)
    if prev is None:
        return None
    now = {f["id"] for f in prev.data.get("findings") or []}
    earlier = [f for fid, f in reported(events, line).items() if fid not in now]
    said = new_information(events, prev.seq)
    return {"evaluated_at": prev.step_path, "attempt": prev.attempt, "round": round_of(events, line), "findings": effective(events, prev),
            **({"earlier": [{k: f[k] for k in ("id", "severity", "title", "location", "round") if f.get(k)} for f in earlier]} if earlier else {}),
            **({"new_information": said} if said else {}),
            **({"reviewed_commit": prev.data["reviewed_commit"]} if prev.data.get("reviewed_commit") else {})}


# ---------------------------------------------------------------------------
# Evidence (§9.2)
# ---------------------------------------------------------------------------

_COMMIT = re.compile(r"^[0-9a-f]{7,40}$")
_FILE_LINE = re.compile(r"^(?P<path>[^:\s][^:]*):(?P<line>[1-9][0-9]*)(?:-(?P<end>[1-9][0-9]*))?$")
_TEST = re.compile(r"^(?P<path>[^:\s][^:]*)::(?P<name>[^:\s]+(?:::[^:\s]+)*)$")


def _git_file(root: Path, commit: str, rel: str) -> str | None:
    from . import gitops

    try:
        proc = gitops.git(root, "show", f"{commit}:{rel}", check=False)
    except gitops.GitError:  # expected: git is not usable here: the file is absent (pragma: no cover)
        return None
    return proc.stdout if proc.returncode == 0 else None


def _tree_file(root: Path, rel: str) -> str | None:
    p = (root / rel).resolve()
    try:
        p.relative_to(root.resolve())
    except ValueError:  # expected: outside the project: not a project file
        return None
    if not p.is_file():
        return None
    return p.read_text(encoding="utf-8", errors="replace")


def _file_at(root: Path, rel: str, commit: str | None) -> tuple[str | None, str]:
    rel = rel.replace("\\", "/")
    if rel.startswith("./"):
        rel = rel[2:]
    if commit:
        return _git_file(root, commit, rel), f"at commit {commit[:12]}"
    return _tree_file(root, rel), "in the working tree"


def _check_file_line(root: Path, m: re.Match[str], commit: str | None) -> str | None:
    text, where = _file_at(root, m["path"], commit)
    if text is None:
        return f"{m['path']} does not exist {where}"
    n = len(text.splitlines())
    last = int(m["end"] or m["line"])
    if last > n:
        return f"{m['path']} has {n} lines {where}; line {last} does not exist"
    return None


def check_evidence(root: Path, disposition: str, evidence: str | None, *, reviewed_commit: str | None) -> list[str]:
    """Problems with a ``fixed`` / ``rejected`` disposition's evidence (empty: valid).

    ``fixed``: a commit that exists, or a ``file:line`` in the working tree as
    it is now, uncommitted files included: a worker's own result (a design
    round's new document) and a workspace step's uncommitted change are what
    the fix is, and Baton commits them only after intake.
    ``rejected``: a ``file:line`` that exists at the reviewed commit (the
    working tree when there is none), or a test reference ``path::name`` whose
    file exists now, in the working tree, and contains the name.
    """
    ev = (evidence or "").strip()
    if not ev:
        return [f"{disposition} needs evidence: " + ("a commit or file:line" if disposition == "fixed" else "a file:line at the reviewed commit, or a test reference path::name")]
    if disposition == "fixed":
        if _COMMIT.match(ev):
            from . import gitops

            try:
                ok = gitops.is_repo(root) and gitops.git(root, "cat-file", "-e", f"{ev}^{{commit}}", check=False).returncode == 0
            except gitops.GitError:  # expected: git is not usable here: the commit is not known (pragma: no cover)
                ok = False
            return [] if ok else [f"commit {ev} does not exist in this repository"]
        m = _FILE_LINE.match(ev)
        if m:
            p = _check_file_line(root, m, None)
            return [p] if p else []
        return [f"evidence {ev!r} for fixed is neither a commit nor file:line"]
    if disposition == "rejected":
        m = _FILE_LINE.match(ev)
        if m:
            p = _check_file_line(root, m, reviewed_commit)
            return [p] if p else []
        t = _TEST.match(ev)
        if t:
            text, where = _file_at(root, t["path"], None)
            if text is None:
                return [f"test file {t['path']} does not exist {where}"]
            missing = [part for part in t["name"].split("::") if not re.search(rf"\b{re.escape(part.split('[')[0])}\b", text)]
            return [f"{t['path']} {where} has no {', '.join(missing)}"] if missing else []
        return [f"evidence {ev!r} for rejected is neither file:line nor a test reference path::name"]
    return [f"unknown disposition {disposition!r}"]


def repo_head(root: Path) -> str | None:
    from . import gitops

    try:
        if not gitops.is_repo(root):
            return None
        return gitops.git(root, "rev-parse", "--verify", "-q", "HEAD", check=False).stdout.strip() or None
    except gitops.GitError:  # expected: git is not usable here: there is no head (pragma: no cover)
        return None


# ---------------------------------------------------------------------------
# Gates by name, waivers
# ---------------------------------------------------------------------------


def resolve_gate(step: Step, spec: str) -> int | str:
    """A gate named by index, by type when the step declares exactly one of it, or ``independence`` / ``protected`` /
    ``record_format`` (the implicit gate that holds an older format back, §9.1; Decision 0214 U5)."""
    from .packet import EngineError

    s = str(spec).strip()
    if s == "locked":
        raise EngineError("waive.not_waivable", "an approved set of files is changed only by the owner's decision: approve the change when the step asks (§9.4)")
    if s in IMPLICIT_WAIVABLE:
        if s == "protected" and step.protect is None:
            raise EngineError("waive.unknown_gate", f"{step.id} protects no paths")
        if s == "independence" and step.independence is None:
            raise EngineError("waive.unknown_gate", f"{step.id} declares no independence")
        return s
    if s.isdigit():
        i = int(s)
        if i >= len(step.gates):
            raise EngineError("waive.unknown_gate", f"{step.id} has {len(step.gates)} gates; there is no gate {i}")
    else:
        hits = [i for i, g in enumerate(step.gates) if g.type == s]
        if len(hits) != 1:
            why = "declares no" if not hits else "declares several"
            raise EngineError("waive.unknown_gate", f"{step.id} {why} {s} gate; name it by index (0-{len(step.gates) - 1})")
        i = hits[0]
    g = step.gates[i]
    if isinstance(g, ProgramVerdictGate):
        if not g.waivable:  # an exception is the recipe's to allow (Decision 0232, Q6)
            raise EngineError("waive.not_waivable", f"gate {i} of {step.id} is a program verdict the recipe allows no exception to: the work must be corrected")
        return i
    if step.gates[i].type not in WAIVABLE_TYPES:
        raise EngineError("waive.not_waivable", f"gate {i} of {step.id} is a {step.gates[i].type} gate; waivers cover {', '.join(WAIVABLE_TYPES)}, independence and protected gates")
    return i


def consumed(events: list[Any]) -> set[int]:
    return {e.data["waiver_seq"] for e in events if isinstance(e.data.get("waiver_seq"), int)}


def pending_waiver(events: list[Any], step_path: str, gate: int | str) -> Any | None:
    """The unconsumed ``scope: next`` waiver for this step path and gate, if any."""
    used = consumed(events)
    for e in events:
        if e.type == "gate_waived" and e.step_path == step_path and e.data.get("gate") == gate and e.data.get("scope") == "next" and e.seq not in used:
            return e
    return None


# ---------------------------------------------------------------------------
# Protected files (§9.4)
# ---------------------------------------------------------------------------


def _glob_re(pattern: str) -> re.Pattern[str]:
    p = pattern.replace("\\", "/").lstrip("/")
    out = ""
    i = 0
    while i < len(p):
        if p.startswith("**/", i):
            out += r"(?:.*/)?"
            i += 3
        elif p.startswith("**", i):
            out += r".*"
            i += 2
        elif p[i] == "*":
            out += r"[^/]*"
            i += 1
        elif p[i] == "?":
            out += r"[^/]"
            i += 1
        else:
            out += re.escape(p[i])
            i += 1
    return re.compile(rf"^{out}$")


def matches(path: str, globs: list[str]) -> bool:
    return any(_glob_re(g).match(path) for g in globs)


_SKIP_DIRS = {".git", ".baton"}


def protected_snapshot(root: Path, globs: list[str]) -> dict[str, str]:
    """``{POSIX path: sha256}`` of every file under ``root`` matching one of ``globs`` (``.git`` and ``.baton`` excluded)."""
    pats = [_glob_re(g) for g in globs]
    out: dict[str, str] = {}
    root = Path(root)
    for dirpath, dirnames, filenames in os.walk(root):
        rel_dir = Path(dirpath).relative_to(root).as_posix()
        if rel_dir == ".":
            dirnames[:] = [d for d in dirnames if d not in _SKIP_DIRS]
            rel_dir = ""
        for fn in filenames:
            rel = f"{rel_dir}/{fn}" if rel_dir else fn
            if any(p.match(rel) for p in pats):
                try:
                    out[rel] = hashlib.sha256((Path(dirpath) / fn).read_bytes()).hexdigest()
                except OSError:  # expected: recorded as 'unreadable', which is itself the evidence
                    out[rel] = "unreadable"
    return out


def protected_changes(before: dict[str, str], after: dict[str, str]) -> list[str]:
    out = []
    for path in sorted(set(before) | set(after)):
        b, a = before.get(path), after.get(path)
        if b != a:
            out.append(f"{path} (added)" if b is None else f"{path} (deleted)" if a is None else path)
    return out

