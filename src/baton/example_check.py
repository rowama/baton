"""``baton programs examples``: an engineered program's examples are enough, and the owner's are exact copies (§5.9; Decision 0164).

Recipe builder's ``examples`` step places each engineered program's examples
before anything is implemented: the owner's files copied byte for byte, and
any example the owner chose not to supply drafted for their approval. Each
example says where it came from in ``about.json`` (``programs.load_examples``).
This check is the step's gate, so the rules are code (§0 rule 2):

- an engineered program (one with ``contract.json``) has at least
  ``MIN_EXAMPLES`` examples, one of them marked ``awkward``, each with
  ``about.json``;
- an example from the owner has every file under ``inputs/`` and
  ``expected/`` listed in ``from``, and each listed file is byte-identical to
  the document of that path the run bound to the role (the sha256 the
  binding recorded, §8.6).

It reports, for the owner's approval gate, the examples that were drafted, the
guided ones (written from the owner's answers and already confirmed by them,
Decision 0200), and the owner's examples whose JSON (``expected.json``, ``input.json``) was
written from their words rather than copied. It judges nothing else; whether an example is good is the
owner's call.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import PurePosixPath
from typing import Any

from .programs import EXAMPLE_ARTIFACTS, EXAMPLE_EXPECTED, EXAMPLE_INPUTS, LoadedProgram, file_sha256

#: The fewest examples an engineered program is built to (Decision 0164, item 2).
MIN_EXAMPLES = 3
ROLE = "examples"


@dataclass
class ExamplesReport:
    program: str
    examples: int = 0
    problems: list[str] = field(default_factory=list)
    drafted: list[str] = field(default_factory=list)  # for the owner to approve
    guided: list[str] = field(default_factory=list)  # written from the owner's answers and confirmed by them (Decision 0200)
    stated: list[str] = field(default_factory=list)  # the owner's examples with JSON (expected.json, input.json) written from their words

    @property
    def ok(self) -> bool:
        return not self.problems

    def as_dict(self) -> dict[str, Any]:
        return {"program": self.program, "ok": self.ok, "examples": self.examples, "problems": self.problems,
                "drafted": self.drafted, "guided": self.guided, "stated": self.stated}


def bound_documents(events: list[Any], role: str = ROLE) -> dict[str, str] | None:
    """``{path: sha256}`` of the documents the run last bound to ``role``, or ``None`` when it bound none."""
    found = None
    for e in events:
        if e.type == "project_input_bound" and e.data.get("role") == role:
            found = e
    if found is None:
        return None
    return {_norm(d["path"]): d["sha256"] for d in found.data.get("documents", [])}


def _norm(path: str) -> str:
    return PurePosixPath(path.replace("\\", "/")).as_posix()


def check_examples(programs: dict[str, LoadedProgram], bound: dict[str, str] | None, *, only: str | None = None,
                   guided: "GuidedRecord | None" = None) -> list[ExamplesReport]:
    """A report per engineered program (or ``only`` that program); ``bound`` from ``bound_documents``, ``None`` when
    unknown; ``guided`` from ``guided_record``, to prove each guided example's `rests_on` and confirmation."""
    if only is not None and only not in programs:
        raise KeyError(only)
    guided_rec = guided
    out: list[ExamplesReport] = []
    for tid, program in sorted(programs.items()):
        if (only is not None and tid != only) or (only is None and not program.engineered):
            continue
        rep = ExamplesReport(tid, len(program.examples))
        out.append(rep)
        if not program.engineered:
            rep.problems.append(f"program {tid!r} has no contract.json: this check is for engineered programs")
            continue
        if len(program.examples) < MIN_EXAMPLES:
            rep.problems.append(f"{len(program.examples)} example{'s' if len(program.examples) != 1 else ''}; "
                                f"at least {MIN_EXAMPLES} are needed: the owner's, guided, or drafted and approved")
        if program.examples and not any((ex.about or {}).get("awkward") for ex in program.examples):
            rep.problems.append("no example is marked awkward (\"awkward\": true in about.json)")
        for ex in program.examples:
            where = f"example {ex.name!r}"
            about = ex.about
            if about is None:
                rep.problems.append(f"{where}: no about.json saying where it came from")
                continue
            if about.get("source") == "drafted":
                rep.drafted.append(ex.name)
                continue
            guided = about.get("source") == "guided"
            copied = {k: _norm(v) for k, v in (about.get("from") or {}).items()}
            if guided:  # written from the owner's answers; any file copied from a real one of theirs is still proved
                rep.guided.append(ex.name)
                if guided_rec is not None:
                    rep.problems += [f"{where}: {p.split(': ', 1)[1]}" for p in answer_problems(
                        [{"subject": tid, "name": ex.name, "rests_on": about.get("rests_on")}], guided_rec.answers)]
                    said = (about.get("confirmed") or {})
                    if not any(said.get("owner_words") == a["owner_words"] and said.get("request", a["request"]) in (a["request"], None, "")
                               for a in guided_rec.approvals):
                        rep.problems.append(f"{where}: `confirmed` is not an approval the owner gave of the guided examples")
            elif EXAMPLE_EXPECTED not in copied or ex.values:  # JSON written from the owner's words
                rep.stated.append(ex.name)
            files = sorted(f"{d}/{p.name}" for d in (EXAMPLE_INPUTS, EXAMPLE_ARTIFACTS) if (ex.root / d).is_dir()
                           for p in (ex.root / d).iterdir() if p.is_file())
            for rel in files:
                if not guided and rel not in copied:
                    rep.problems.append(f"{where}: {rel} is not listed in about.json `from`; the owner's files are copied, never written")
            for rel, src in sorted(copied.items()):
                if bound is None:
                    rep.problems.append(f"{where}: cannot prove {rel} is the owner's file without the run's binding of "
                                        f"'{ROLE}' (pass --run, or bind the owner's files first)")
                    break
                if src not in bound:
                    rep.problems.append(f"{where}: {rel} names {src}, which is not a document bound to '{ROLE}'")
                elif file_sha256(ex.root / rel) != bound[src]:
                    rep.problems.append(f"{where}: {rel} differs from the bound document {src}; the owner's files are copied byte for byte")
    return out


#: The step whose answers and approval a guided example rests on (recipe builder, Decision 0200).
GUIDED_STEP = "guided_examples"


@dataclass
class GuidedRecord:
    """What a run recorded for a guided step: the ids of the owner's confirmed answers, and their approvals."""

    answers: set[str] = field(default_factory=set)
    approvals: list[dict[str, Any]] = field(default_factory=list)  # {request, owner_words}


def guided_record(events: list[Any], step: str = GUIDED_STEP) -> GuidedRecord:
    """The owner's confirmed answers to ``step`` (any attempt) and their approvals of its human gates."""
    rec = GuidedRecord()
    for e in events:
        if e.type != "human_decision" or e.step_path != step:
            continue
        if e.data.get("kind") == "answers":
            rec.answers |= {a.get("id") for a in e.data.get("answers") or [] if a.get("id")}
        elif e.data.get("kind") == "gate" and e.data.get("decision") == "approve":
            rec.approvals.append({"request": e.data.get("request_id"), "owner_words": e.data.get("note") or ""})
    return rec


def answer_problems(examples: list[dict[str, Any]], answers: set[str]) -> list[str]:
    """Every guided example's expected result rests on at least one answer (``rests_on``), and each is one the owner
    confirmed (Decision 0200: the expert writes the spec, the owner makes the decisions)."""
    out = []
    for ex in examples:
        name = f"{ex.get('subject')}/{ex.get('name')}"
        rests_on = ex.get("rests_on") or []
        if not rests_on:
            out.append(f"example {name}: its expected result rests on none of the owner's answers; every result must follow from them")
        for r in rests_on:
            if r not in answers:
                out.append(f"example {name}: {r!r} is not an answer the owner confirmed to this step; ask it, never assume it")
    return out


def check_answers_result(root: Any, run_id: str, step_path: str) -> list[str]:
    """``baton programs check-answers --result``: the answers check on the latest result of ``step_path``, in a script gate."""
    import json
    from pathlib import Path

    from .store import Store, StoreError

    try:
        log = Store(Path(root)).run(run_id)
    except (StoreError, ValueError) as e:
        return [f"no run {run_id!r} in this project: {e}"]
    events = log.events()
    sub = next((e for e in reversed(events) if e.type == "result_submitted" and e.step_path == step_path), None)
    sha = sub.data.get("result_sha256") if sub is not None else None
    if not sha:
        return [f"{step_path} of run {run_id} has no submitted result"]
    try:
        result = json.loads(log.cas.read(sha).decode("utf-8-sig"))
    except (OSError, ValueError) as e:
        return [f"{step_path} of run {run_id}: its result cannot be read: {e}"]
    output = result.get("output") if isinstance(result, dict) else None
    if not isinstance(output, dict) or not isinstance(output.get("examples"), list):
        return [f"{step_path} of run {run_id}: its result's output has no `examples`"]
    return answer_problems(output["examples"], guided_record(events, step_path).answers)
