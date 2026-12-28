"""Interaction requests (``baton-interaction/1``): everything Baton asks the owner, as data (Decisions 0169, 0170).

A request is built from a pending owner act, never stored: every pending
decision ``status`` and ``board`` list (``engine.pending_decisions``), each
blocked step's questions among them. It says what is asked, the shape of the
answer, what to show for context and the choices with their effects; it says
nothing about how it is drawn and carries no script. Any client renders it in
its own way (the Director in conversation, an answer file, a page); every
answer comes back through ``answer``, which records it through the same path as
``decide`` would, stamped with the request's id and the renderer (``via``).

**Ids** (Decision 0170, item 10). A request's id is derived from the run, the
ref, the kind, the sequence number of the event that opened or last changed the
act, and what the request asks (its prompt, reasons, questions, signals,
choices, and for a file the owner may edit, its current hash). So it is stable
while nothing about the ask changes, and changes when anything does; an answer
to an old id is refused as stale (``interaction.stale``).

Call-time confirmations that return ``needs_owner`` (push, permissions,
vendoring, policy, the list's edits, bind, attest) are not requests: they have
no pending state, and the Director asks for them at the moment (item 9).
"""

from __future__ import annotations

import contextlib
import hashlib
import json
from typing import Any, Iterator

from jsonschema import Draft202012Validator

from .packet import EngineError

FORMAT = "baton-interaction/1"

#: The renderer an answer names when none is given: the Director, in conversation.
DEFAULT_VIA = "conversation"

#: The words recorded when a renderer other than conversation gives no note (Decision 0170, item 1).
CONFIRMED_IN = "confirmed in {via}"

#: A short title per kind of request, in the owner's terms. The message is the pending decision's own prompt.
TITLES: dict[str, str] = {
    "gate": "Your approval is needed",
    "triage": "Is this the right size for the work?",
    "protected": "A change to files that are protected",
    "locked": "A change to files you approved",
    "locked_change": "Files you approved were changed",
    "bundle_edited": "Files kept together were changed outside the work",
    "frame": "Which parts to start",
    "escalation": "Some work stopped and needs you",
    "blocked": "Questions for you",
    "wait_expired": "Something being waited for did not happen in time",
    "late_finding": "A serious problem was found late",
    "iteration_limit": "A repeated piece of work has not settled",
    "correction_limit": "Work sent back for correction has used its allowance",
    "baseline": "The starting picture of your project",
    "skip_notice": "Something was skipped outside the process",
    "rating_signal": "The work may need re-sizing",
    "publish_conflict": "A file is already where the work wants to write",
    "acceptance_conflict": "A file is in the way of work you approved",
    "drift": "A delivered file was changed afterwards",
    "backlog_item": "You changed something this work is about",
    "person_step": "Your part of the work",
    "open_questions": "Choices to confirm",
    "verdict_items": "A check left items for you to decide",
}

#: The message of an ``open_questions`` request (Decision 0184).
OPEN_QUESTIONS_MESSAGE = ("While doing this part, the work made these choices on a best guess. Confirm or correct any of them; "
                          "nothing waits for your answers.")

_VOLATILE = ("first", "before_choosing", "request_id", "web_advice", "incident", "ideas", "waits")


# ---------------------------------------------------------------------------
# Kinds and ids
# ---------------------------------------------------------------------------


def kind_of(ctx: Any, p: dict[str, Any]) -> str:
    """The request kind of a pending decision: the label kind of its options (``labels.yaml``)."""
    k = p.get("kind")
    if k == "gate":
        opened = ctx.record().last("human_gate_opened", p["ref"], p.get("attempt"))
        gate = opened.data.get("gate") if opened else None
        return {"triage": "triage", "protected": "protected", "locked": "locked", "select": "frame"}.get(gate, "gate") if isinstance(gate, str) else "gate"
    if k == "escalation":
        return {"blocked": "blocked", "wait_expired": "wait_expired", "late_finding": "late_finding"}.get(p.get("reason") or "", "escalation")
    return str(k)


def _opened_seq(ctx: Any, p: dict[str, Any]) -> int | None:
    """The sequence number of the event that opened or last changed the act, where one event does."""
    k, ref = p.get("kind"), p.get("ref")
    if k in ("gate", "verdict_items"):
        ev = ctx.record().last("human_gate_opened", ref, p.get("attempt"))
    elif k == "escalation":
        ev = ctx.record().last("step_escalated", ref)
    elif k == "iteration_limit":
        ev = next((e for e in reversed(ctx.log.events()) if e.type == "iteration_limit_reached" and e.step_path == ref), None)
    elif k == "correction_limit":
        return p.get("held_seq")
    elif k == "rating_signal":
        seqs = [s.get("seq") for s in p.get("signals") or [] if isinstance(s.get("seq"), int)]
        return max(seqs) if seqs else None
    elif k == "skip_notice":
        return int(str(ref).split(":", 1)[1])
    elif k == "open_questions":
        return p.get("seq")
    else:
        return None
    return ev.seq if ev is not None else None


def _file_sha(ctx: Any, p: dict[str, Any]) -> str | None:
    """The current hash of a file the owner may edit while the act is pending (the adoption baseline)."""
    if p.get("kind") != "baseline" or not p.get("path"):
        return None
    f = ctx.store.root / p["path"]
    return hashlib.sha256(f.read_bytes()).hexdigest() if f.is_file() else None


def _asked(p: dict[str, Any]) -> dict[str, Any]:
    """What a pending decision asks, without what is computed from elsewhere (``next``, advice, incidents)."""
    out = {k: v for k, v in p.items() if k not in _VOLATILE}
    out["options"] = [{k: v for k, v in o.items() if k != "next"} for o in p.get("options") or []]
    return out


def _open_asked(ctx: Any, p: dict[str, Any], kind: str) -> list[Any]:
    """The open questions a pending decision's choices offer (Decision 0184): part of what it asks, so a change to them
    gives a new id. Empty (and left out of the id) when there are none, so other ids are unchanged."""
    if not any(k == kind for k, _d in _WITH_OPEN_ANSWERS) or not p.get("ref"):
        return []
    from .questions import open_questions

    ref = p["ref"]
    return [[o["step_path"], o["seq"], [q["id"] for q in o["questions"]]] for o in open_questions(ctx.recipe, ctx.log.events())
            if o["step_path"] == ref or o["step_path"].startswith(ref + "/")]


def request_id(ctx: Any, p: dict[str, Any]) -> str:
    """The request id of a pending decision (Decision 0170, item 10)."""
    kind = kind_of(ctx, p)
    basis = [ctx.run_id, p.get("ref"), kind, _opened_seq(ctx, p), _file_sha(ctx, p), _asked(p)]
    if p.get("accepts"):  # the exact drafts an approval hands on (§10.4; Decision 0238)
        basis.append(p["accepts"])
    open_ = _open_asked(ctx, p, kind)
    if open_:
        basis.append(open_)
    raw = json.dumps(basis, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return "ir_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


#: What a listed choice of parts says about the questions beside it (Decision 0254, criterion 3).
BEFORE_CHOOSING = ("Not yet: first give the owner the briefing, then take them through the requests in `first`, one question at a time; "
                   "any may be left open. If they question one instead of answering, call `discuss` with their words. Then offer the choice.")


def stamp(ctx: Any, pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give each pending decision its ``request_id`` (``status``, ``board`` and every mutating call's ``pending_decisions``)."""
    for p in pending:
        p["request_id"] = request_id(ctx, p)
        if kind_of(ctx, p) == "frame" and (first := _asked_first(ctx, p["ref"])):  # said here too: a Director may never open the request
            p["first"], p["before_choosing"] = first, BEFORE_CHOOSING
    return pending


# ---------------------------------------------------------------------------
# Building a request
# ---------------------------------------------------------------------------


def _text(cid: str, label: str, text: str) -> dict[str, Any]:
    return {"id": cid, "kind": "text", "label": label, "text": text}


def _context(p: dict[str, Any]) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    reasons = [str(r) for r in p.get("reasons") or [] if str(r).strip()]
    if reasons:
        out.append(_text("reasons", "Why", "\n".join(reasons)))
    if p.get("signals"):
        out.append({"id": "signals", "kind": "table", "label": "What was suggested", "columns": ["from", "suggests", "because"],
                    "rows": [[s.get("step_path"), s.get("suggested"), s.get("reason")] for s in p["signals"]]})
    if p.get("late_findings"):  # what a review missed until a late round (§9.2; Decision 0244)
        out.append({"id": "late_findings", "kind": "table", "label": "Found late, and not fixed", "columns": ["how serious", "problem", "where"],
                    "rows": [[f.get("severity"), f.get("title"), f.get("location") or ""] for f in p["late_findings"]]})
    if p.get("path"):
        out.append(_text("path", "File", str(p["path"])))
    if p.get("handing_on"):  # what an approval hands on, and what other work uses meanwhile (§10.4; Decision 0238)
        out.append(_text("handing_on", "What approving hands on", "\n".join(p["handing_on"])))
    for cid, label in (("closed", "Done on the list"), ("left_open", "Left open on the list"), ("added", "Added to the list for later")):
        if rows := (p.get("list_update") or {}).get(cid):  # what the job did to its body of work's list (§10.4; Decision 0252)
            out.append({"id": f"list_{cid}", "kind": "table", "label": label, "columns": ["item", "why"], "rows": [[r["item"], r.get("why") or ""] for r in rows]})
    if p.get("limits"):  # a correction limit: what was counted, how much is used and left (§13.8)
        out.append({"id": "limits", "kind": "table", "label": "What was counted", "columns": ["limit", "used", "allowed", "left"],
                    "rows": [[x.get("rule"), x.get("used"), x.get("ceiling"), x.get("remaining")] for x in p["limits"]]})
    if p.get("cases"):  # an approval answered case by case
        out.append({"id": "cases", "kind": "table", "label": "Cases shown", "columns": ["program", "case"],
                    "rows": [[x.get("program"), x.get("case")] for x in p["cases"]]})
    pieces = [q for o in p.get("options") or [] if o["decision"] == "select" for q in o.get("next") or [] if isinstance(q, dict)]
    if any(q.get("produces") for q in pieces):  # what each proposed piece leaves behind (§11.6; Decision 0254)
        out.append({"id": "pieces", "kind": "table", "label": "The pieces", "columns": ["piece", "what it produces", "what choosing it starts"],
                    "rows": [[q.get("label"), q.get("produces") or "", q.get("next") or ""] for q in pieces]})
    if any(q.get("will_settle") for q in pieces):
        out.append({"id": "will_settle", "kind": "table", "label": "Questions the pieces will settle themselves", "columns": ["question", "settled by", "why"],
                    "rows": [[w["ask"], q.get("label"), w["why"]] for q in pieces for w in q.get("will_settle") or []]})
    if p.get("ideas"):  # a breakdown's account of the project's list (§11.6; Decision 0249)
        covers = [[q.get("label"), "\n".join(i["item"] for i in q["ideas"])] for o in p.get("options") or [] if o["decision"] == "select"
                  for q in o.get("next") or [] if q.get("ideas")]
        for cid, label, columns, rows in (
                ("ideas_covered", "What each part covers from your list", ["part", "items"], covers),
                ("ideas_requirements", "What the work will treat as musts", ["item", "why"], [[i["item"], i["why"]] for i in p["ideas"]["requirements"]]),
                ("ideas_unplaced", "On your list, in none of the parts", ["item", "why"], [[i["item"], i["why"]] for i in p["ideas"]["unplaced"]])):
            if rows:
                out.append({"id": cid, "kind": "table", "label": label, "columns": columns, "rows": rows})
    c = p.get("check")
    if c and "execution" in c:  # a program verdict's three answers, from the recorded occurrence (§13.8)
        rows = [["Ran", c["execution"]], ["Report", c["report"]], ["Verdict", c["verdict"]], ["Clearance", c["clearance"]]]
        rows += [["Problem", d] for d in c.get("defects") or []] + [["Still open", i] for i in c.get("open_items") or []]
        if c.get("exception"):
            rows.append(["Exception", ", ".join(c["exception"]["covers"]) or "made"])
        out.append({"id": "check", "kind": "table", "label": "What the check found", "columns": ["", ""], "rows": rows})
    return out


def question_hints(questions: list[dict[str, Any]], names: dict[str, str] | None = None) -> dict[str, Any]:
    """The hints of the fields built from workers' questions (§13.1; Decision 0198, items 1 and 2): per field, its
    ``detail`` (the brief, or ``None`` when the worker gave none, for the expert to write), its ``options`` with what
    each ``means`` and its ``pros`` and ``cons``, the ``recommended`` answer (the worker's best guess) with why and what it
    gives up, and the question's reach: ``about`` (parts by their label, from ``names``), ``decides`` and ``change_later``
    (Decision 0254). Empty for no questions."""
    fields: dict[str, Any] = {}
    for q in questions:
        h: dict[str, Any] = {"detail": str(q["brief"]) if str(q.get("brief") or "").strip() else None}
        if q.get("options"):
            h["options"] = [{"id": o.get("id"), "label": o.get("label"), **{k: o[k] for k in ("means", "pros", "cons") if o.get(k)}}
                            for o in q["options"]]
        if q.get("best_guess"):
            h["recommended"] = q["best_guess"]
        if q.get("about") is not None:
            h["about"] = [(names or {}).get(a, a) for a in q["about"]]
        h.update({k: q[k] for k in ("decides", "change_later", "why_recommended", "gives_up") if q.get(k)})
        fields[q["id"]] = h
    return {"fields": fields} if fields else {}


def merge_hints(base: dict[str, Any], extra: dict[str, Any]) -> dict[str, Any]:
    """``base`` with ``extra``'s field hints added; a field ``base`` already hints keeps its own keys."""
    if not extra.get("fields"):
        return base
    fields = dict(base.get("fields") or {})
    for name, h in extra["fields"].items():
        fields[name] = {**h, **(fields.get(name) or {})}
    return {**base, "fields": fields}


def questions_schema(questions: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]]:
    """A blocked step's questions as an answer schema and its prefill (best guesses).

    One field per question, named by its id: a string, or for a multi-select question a list of strings. A
    question's options are suggestions (``examples``); the owner's answer may differ, as in conversation.
    """
    props: dict[str, Any] = {}
    prefill: dict[str, Any] = {}
    for q in questions:
        labels = [str(o.get("label")) for o in q.get("options") or [] if o.get("label")]
        if q.get("multi_select"):
            f: dict[str, Any] = {"type": "array", "items": {"type": "string", "minLength": 1, **({"examples": labels} if labels else {})}, "minItems": 1}
        else:
            f = {"type": "string", "minLength": 1, **({"examples": labels} if labels else {})}
        f["title"] = q.get("ask") or q["id"]
        if q.get("why"):
            f["description"] = q["why"]
        props[q["id"]] = f
        if q.get("best_guess"):
            prefill[q["id"]] = [q["best_guess"]] if q.get("multi_select") else q["best_guess"]
    required = [q["id"] for q in questions if q.get("priority", "needed") == "needed"]
    return {"type": "object", "properties": props, "required": required, "additionalProperties": False}, prefill


def _single_questions(entries: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The open questions of ``entries`` whose id no other asking step also asks: those are answered on their own step's request."""
    ids = [q["id"] for o in entries for q in o["questions"]]
    return [q for o in entries for q in o["questions"] if ids.count(q["id"]) == 1]


def open_questions_schema(entries: list[dict[str, Any]]) -> tuple[dict[str, Any], dict[str, Any]] | None:
    """Open questions (Decision 0184) as an answer schema with nothing required, and its prefill; ``None`` when there are none.

    A question id that two asking steps both ask is left out: it is answered on its own step's request."""
    qs = _single_questions(entries)
    if not qs:
        return None
    schema, prefill = questions_schema(qs)
    schema["required"] = []
    return schema, prefill


def open_questions_id(ctx: Any, entry: dict[str, Any]) -> str:
    """The request id of one asking step's open questions: its run, step, result and what is still asked."""
    basis = [ctx.run_id, entry["step_path"], "open_questions", entry["seq"], entry["questions"]]
    raw = json.dumps(basis, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)
    return "ir_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def build_open_questions(ctx: Any, entry: dict[str, Any]) -> dict[str, Any]:
    """The request for one asking step's open questions (``kind: open_questions``): one choice, ``answer``, whose
    fields are the questions, none required, best guesses prefilled. Not a pending decision: nothing waits for it."""
    from . import briefing, labels

    schema, prefill = open_questions_schema([entry]) or ({"type": "object", "properties": {}, "required": [], "additionalProperties": False}, {})
    return {
        "format": FORMAT,
        "id": open_questions_id(ctx, entry),
        "run": ctx.run_id,
        "ref": entry["step_path"],
        "step_path": entry["step_path"],
        "attempt": entry["attempt"],
        "kind": "open_questions",
        "title": TITLES["open_questions"],
        "message": OPEN_QUESTIONS_MESSAGE,
        "briefing": briefing.build(ctx, "open_questions", entry["step_path"], entry["attempt"]),
        "context": [],
        "choices": [{**labels.option("open_questions", "answer"), "answer": {"schema": schema, "prefill": prefill, "renderable": True}}],
        "hints": question_hints(_single_questions([entry]), briefing.names_for(ctx, entry["step_path"], entry["attempt"])),
        "extensions": {},
        "needs_confirmation": True,
    }


#: Choices that may carry answers to the open questions under their ref (Decision 0184, item 3).
_WITH_OPEN_ANSWERS = {("iteration_limit", "retry"), ("escalation", "retry"), ("gate", "reject")}


def _choice_answer(api: Any, ctx: Any, p: dict[str, Any], kind: str, decision: str) -> dict[str, Any] | None:
    """The fields a choice needs besides itself, as ``{schema, prefill, renderable}``, or ``None``."""
    if kind == "blocked" and decision == "retry" and p.get("questions"):
        schema, prefill = questions_schema(p["questions"])
        return {"schema": schema, "prefill": prefill, "renderable": True, "hints": question_hints(p["questions"])}  # nothing is divided yet: `about` is words
    if (kind, decision) in _WITH_OPEN_ANSWERS and p.get("ref"):
        from . import briefing
        from .questions import open_questions

        ref = p["ref"]
        entries = [o for o in open_questions(ctx.recipe, ctx.log.events()) if o["step_path"] == ref or o["step_path"].startswith(ref + "/")]
        built = open_questions_schema(entries)
        names = {k: v for o in entries for k, v in briefing.names_for(ctx, o["step_path"], o["attempt"]).items()}
        if built is not None:
            return {"schema": built[0], "prefill": built[1], "renderable": True, "hints": question_hints(_single_questions(entries), names)}
    if kind == "gate" and p.get("cases") and decision in ("approve", "reject"):  # one answer per case shown (§8.5)
        cases = p["cases"]
        return {"schema": {"type": "object", "required": ["cases"], "additionalProperties": False, "properties": {
            "cases": {"type": "array", "minItems": len(cases), "maxItems": len(cases), "title": "Each case", "items": {
                "type": "object", "required": ["program", "case", "outcome"], "additionalProperties": False, "properties": {
                    "program": {"type": "string", "enum": sorted({c["program"] for c in cases})}, "case": {"type": "string"},
                    "outcome": {"type": "string", "enum": ["approve", "reject"]}}}}}},
                "prefill": {"cases": [{**c, "outcome": "approve"} for c in cases]}, "renderable": True}
    if kind == "correction_limit" and decision == "extend":
        qs = [q for q in p.get("quantities") or [] if q > 1]
        return {"schema": {"type": "object", "required": ["rounds"], "additionalProperties": False, "properties": {
            "rounds": {"type": "integer", "enum": qs, "title": "How many more",
                       "description": "The numbers this process allows at once; we ask again if the work still doesn't pass after the last"}}},
                "prefill": {}, "renderable": True}
    if kind == "iteration_limit" and decision == "extend":
        top = int((p.get("rounds") or {}).get("extend_max") or 2)
        return {"schema": {"type": "object", "required": ["rounds"], "additionalProperties": False, "properties": {
            "rounds": {"type": "integer", "minimum": 2, "maximum": top, "title": "How many more rounds",
                       "description": f"From 2 to {top}; the work is checked after each, and we ask again if it still needs changes after the last"}}},
                "prefill": {}, "renderable": True}
    if kind == "frame" and decision == "select":
        from .frame import frame_output, run_ideas

        shown = frame_output(ctx, p["attempt"])
        parts = shown.get("parts") or []
        ids = [q.get("id") for q in parts]
        ideas = run_ideas(ctx)
        musts = {"requirements": {"type": "array", "uniqueItems": True, "title": "What the work must do or respect, from your list",
                                  "items": {"type": "string", "oneOf": [{"const": i, "title": x["item"]} for i, x in ideas.items()]}}} if ideas else {}
        from .questions import unused_answers

        unused = unused_answers(ctx.recipe, ctx.log.events(), p["ref"], p["attempt"])
        if unused:  # the owner redoes the breakdown with them, or says to go on without (Decision 0254, criterion 13)
            musts["without_answers"] = {"type": "boolean", "title": "Go on without the answers this was not built on?",
                                        "description": "You answered after this was worked out: " + " ".join(f"{u['ask']} ({_said(u['answer'])})" for u in unused)
                                        + " To use them, have it redone instead."}
        return {"schema": {"type": "object", "required": ["items"], "additionalProperties": False, "properties": {
            "items": {"type": "array", "uniqueItems": True, "title": "Parts to include",
                      "items": {"type": "string", "oneOf": [{"const": q.get("id"), "title": q.get("label") or q.get("id")} for q in parts]
                                if ids else {"enum": []}}}, **musts}},
                "prefill": {"items": [], **({"requirements": [r["id"] for r in shown.get("requirements") or []]} if ideas else {})}, "renderable": True}
    if kind == "verdict_items" and decision == "resolve":
        # One conclusion per open item (§9.1): satisfied, or a problem the work must fix, each with its evidence.
        props = {x["id"]: {"type": "object", "title": x["id"], "description": x.get("description", ""), "required": ["outcome", "evidence"],
                           "additionalProperties": False,
                           "properties": {"outcome": {"title": "Is it satisfied?", "oneOf": [
                               {"const": "satisfied", "title": "Yes, it's fine"}, {"const": "defect", "title": "No, the work must fix it"}]},
                               "evidence": {"type": "string", "minLength": 1, "title": "Why"}}}
                 for x in p.get("items") or []}
        return {"schema": {"type": "object", "required": sorted(props), "additionalProperties": False, "properties": props},
                "prefill": {}, "renderable": True}
    if kind == "publish_conflict" and decision == "alternate":
        return {"schema": {"type": "object", "additionalProperties": False, "properties": {
            "path": {"type": "string", "minLength": 1, "title": "Where to save the new one",
                     "description": "A path in the project; left out, a name next to the existing file is chosen"}}},
                "prefill": {}, "renderable": True}
    return None


def _said(answer: Any) -> str:
    return ", ".join(map(str, answer)) if isinstance(answer, list) else str(answer)


def unsent_answers(ctx: Any, step_path: str) -> dict[str, list[str]]:
    """The open questions of a step whose answers are kept as a draft and not recorded: ``{request id: [question, ...]}``."""
    from .questions import open_questions

    out = {}
    for o in open_questions(ctx.recipe, ctx.log.events()):
        if o["step_path"] == step_path and (draft := draft_for(ctx.run_dir, req := build_open_questions(ctx, o))):
            asks = {q["id"]: q["ask"] for q in o["questions"]}
            out[req["id"]] = [asks.get(k, k) for k in draft["values"]]
    return out


def _asked_first(ctx: Any, step_path: str) -> list[str]:
    """The requests to offer the owner before a choice of parts: the proposing step's unanswered questions (Decision 0254).
    The choice never waits for them."""
    from .questions import open_questions

    return [open_questions_id(ctx, o) for o in open_questions(ctx.recipe, ctx.log.events()) if o["step_path"] == step_path]


def build(api: Any, ctx: Any, p: dict[str, Any]) -> dict[str, Any]:
    """The full request for one pending decision (with its ``request_id``)."""
    from . import briefing

    kind = kind_of(ctx, p)
    extra_context, hints = gate_context(ctx, p) if kind == "gate" else ([], {})
    choices = []
    for o in p.get("options") or []:
        c = {k: o[k] for k in ("decision", "label", "effect", "next", "harder") if k in o}
        ans = _choice_answer(api, ctx, p, kind, o["decision"])
        if ans is not None:
            hints = merge_hints(hints, ans.pop("hints", {}))  # field hints live on the request (Decision 0170, item 3)
            c["answer"] = ans
        choices.append(c)
    return {
        "format": FORMAT,
        "id": p.get("request_id") or request_id(ctx, p),
        "run": ctx.run_id,
        "ref": p.get("ref"),
        "step_path": p.get("step_path"),
        **({"attempt": p["attempt"]} if p.get("attempt") is not None else {}),
        "kind": kind,
        "title": TITLES.get(kind, "Your decision is needed"),
        "message": p.get("prompt") or "; ".join(str(r) for r in p.get("reasons") or []) or TITLES.get(kind, ""),
        **({"briefing": briefing.build(ctx, kind, p["ref"], p.get("attempt"))} if kind in briefing.KINDS else {}),
        **({"first": first} if kind == "frame" and (first := _asked_first(ctx, p["ref"])) else {}),
        "context": _context(p) + extra_context,
        "choices": choices,
        "hints": hints,
        "extensions": {},
        "needs_confirmation": True,
    }


def summary(req: dict[str, Any]) -> dict[str, Any]:
    """A request in a listing."""
    return {k: req[k] for k in ("id", "run", "ref", "kind", "title", "message", "first") if k in req}


# ---------------------------------------------------------------------------
# Answering
# ---------------------------------------------------------------------------


@contextlib.contextmanager
def answering(request: str, via: str) -> Iterator[None]:
    """Stamp every ``human_decision`` recorded inside with ``request_id`` and ``via`` (§8.2)."""
    from . import store

    token = store.DECISION_STAMP.set({"request_id": request, "via": via})
    try:
        yield
    finally:
        store.DECISION_STAMP.reset(token)


def words_for(note: str, via: str) -> str:
    """The owner's words to record: the note, or a fixed phrase naming the renderer (Decision 0170, item 1).

    In conversation the Director always has the owner's own words, so a note is required there.
    """
    if note.strip():
        return note
    if via == DEFAULT_VIA:
        raise EngineError("answer.note_required", "--note is required: the owner's words, including their confirmation")
    return CONFIRMED_IN.format(via=via)


def _asked_of(req: dict[str, Any], field: str) -> dict[str, Any] | None:
    """What a request's question field offers, as a question's ``options`` and ``best_guess``; ``None`` for a field that
    is no question."""
    h = ((req.get("hints") or {}).get("fields") or {}).get(field)
    return {"options": h.get("options") or [], "best_guess": h.get("recommended")} if isinstance(h, dict) and "detail" in h else None


def answer_rows(req: dict[str, Any], ans: dict[str, Any], words: str, via: str) -> list[dict[str, Any]]:
    """An answer's values as ``decide`` takes them: ``[{id, answer, owner_words, confirmed?, short?}]``. Outside the
    conversation the owner wrote the answer themselves, so an answer in their own terms is its own words (criterion 14)."""
    from .questions import is_offered

    per, said = ans.get("words") or {}, ans.get("confirmed") or {}
    rows = []
    for field, value in (ans.get("values") or {}).items():
        own = via != DEFAULT_VIA and not is_offered(_asked_of(req, field) or {}, value)
        typed = "; ".join(map(str, value)) if isinstance(value, list) else str(value)
        rows.append({"id": field, "answer": value, "owner_words": per.get(field) or (typed if own else words),
                     **({"confirmed": said[field]} if said.get(field) else {}), **({"short": True} if own or ans.get("short") else {})})
    return rows


def bare_answers(req: dict[str, Any], rows: list[dict[str, Any]]) -> list[str]:
    """The question fields whose answer came with too few of the owner's words (:func:`questions.bare`)."""
    from .questions import bare

    return [r["id"] for r in rows if (q := _asked_of(req, r["id"])) is not None and bare(q, r["answer"], r["owner_words"], r.get("short"))]


def _overlaps(d: dict[str, Any], about: list[str]) -> bool:
    return not d["about"] or not about or bool(set(d["about"]) & set(about))


def discussion(api: Any, ctx: Any, req: dict[str, Any], question: str | None) -> dict[str, Any]:
    """What a talk about a request needs, from the record (Decision 0254, criteria 15 and 16): the briefing, the question
    in full, what was worked out about the same pieces with its reasons, the points an "if" would turn on with where each
    stands, and which expert to ask for the rest. ``shown`` is the question as Baton gave it, for the record."""
    from . import briefing

    schemas = [c["answer"]["schema"] for c in req["choices"] if c.get("answer")] + ([req["answer"]["schema"]] if req.get("answer") else [])
    fields = {k: v for s in schemas for k, v in (s.get("properties") or {}).items()}
    if question is not None and question not in fields:
        raise EngineError("discuss.unknown_question", f"{question!r} is not a question of this request; it asks: {', '.join(fields) or 'nothing by name'}")
    asked = {k: {"id": k, "ask": v.get("title") or k, **({"why": v["description"]} if v.get("description") else {}), **((req["hints"].get("fields") or {}).get(k) or {})}
             for k, v in fields.items() if _asked_of(req, k) is not None or k == question}
    one = asked.get(question or "") or (next(iter(asked.values())) if len(asked) == 1 else None)
    known = briefing.determinations(ctx)
    origin = (ctx.log.events()[0].data.get("framing") or {})
    if origin.get("run") in ctx.store.run_ids():  # what the breakdown that proposed this work said about it
        known = [d for d in briefing.determinations(api._ctx(origin["run"])) if not d["parts"] or origin.get("part") in d["parts"]] + known
    about = (one or {}).get("about") or []
    settles = {i for e in ctx.log.events() for q in (e.data.get("questions") or []) if isinstance(q, dict) and one and q.get("id") == one["id"] for i in q.get("settles") or []}
    points = [{k: d[k] for k in ("id", "what", "why", "about", "change_later", "status") if k in d} for d in known if _overlaps(d, about) or d["id"] in settles]
    shown = one["ask"] + (f" {one['detail']}" if one.get("detail") else "") if one else " ".join([req["message"], *(q["ask"] for q in asked.values())]).strip()
    return {
        "briefing": req.get("briefing"),
        **({"question": one} if one else {"questions": [{"id": q["id"], "ask": q["ask"]} for q in asked.values()]}),
        "determinations": points,
        "turns_on": [{k: d[k] for k in ("id", "what", "status")} for d in points if d["about"] or d["id"] in settles or not about],
        "ask": {"project": "ask_sme project: what it means for the work itself, and anything not said here",
                "process": "ask_sme process: how Baton or this process works"},
        "shown": shown or req["title"],
    }


def check_values(schema: dict[str, Any], values: Any, *, partial: bool = False) -> None:
    """Check an answer's values against the choice's or request's schema; raises ``answer.invalid``."""
    if partial:
        schema = {**schema, "required": []}
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '(answer)'}: {e.message}"
              for e in Draft202012Validator(schema).iter_errors(values)]
    if errors:
        raise EngineError("answer.invalid", "the answer does not fit the request: " + "; ".join(errors))


# ---------------------------------------------------------------------------
# Drafts (Decision 0198, item 4): confirmed answers kept on an open request without deciding it
# ---------------------------------------------------------------------------

DRAFTS_DIR = "drafts"


def draft_schema(req: dict[str, Any], choice: str | None) -> tuple[str | None, dict[str, Any]]:
    """The choice a draft is for and the schema its values fit: a person's step's answer, else the named choice, else
    the one choice that takes fields. Raises ``answer.invalid`` when the request takes no fields to draft."""
    if req.get("answer"):
        return None, req["answer"]["schema"]
    with_fields = [c for c in req.get("choices") or [] if c.get("answer")]
    if choice is not None:
        hit = next((c for c in req.get("choices") or [] if c["decision"] == choice), None)
        if hit is None:
            raise EngineError("answer.invalid", f"choice must be one of {[c['decision'] for c in req.get('choices') or []]}, got {choice!r}")
        if not hit.get("answer"):
            raise EngineError("answer.invalid", f"{choice!r} takes no values, so there is nothing to keep as a draft")
        return choice, hit["answer"]["schema"]
    if len(with_fields) != 1:
        raise EngineError("answer.invalid", "this request takes no values to keep as a draft" if not with_fields
                          else f"name the choice the draft is for: one of {[c['decision'] for c in with_fields]}")
    return with_fields[0]["decision"], with_fields[0]["answer"]["schema"]


def _titles(schema: dict[str, Any]) -> dict[str, str]:
    return {k: str(f.get("title") or k) for k, f in (schema.get("properties") or {}).items() if isinstance(f, dict)}


def drafts_dir(run_dir: Any) -> Any:
    return run_dir / DRAFTS_DIR


def read_draft(run_dir: Any, request_id: str) -> dict[str, Any] | None:
    path = drafts_dir(run_dir) / f"{request_id}.json"
    try:
        got = json.loads(path.read_text(encoding="utf-8"))
    except FileNotFoundError:  # expected: most requests have no draft
        return None
    except (OSError, ValueError):  # expected: a damaged draft is treated as none; the owner's answers are asked again
        return None
    return got if isinstance(got, dict) else None


def save_draft(run_dir: Any, req: dict[str, Any], ans: dict[str, Any], note: str, via: str, ts: str,
               clear: list[str] | None = None) -> dict[str, Any]:
    """Merge ``ans``'s values into the request's draft, less the fields in ``clear``, and write it; with nothing left,
    remove it.
    Checked against the schema with nothing required. Records no event (Decision 0198, item 4)."""
    choice, schema = draft_schema(req, ans.get("choice"))
    old = read_draft(run_dir, req["id"]) or carried_draft(run_dir, req) or {}
    values = {**(old.get("values") or {}), **(ans.get("values") or {})}
    values = {k: v for k, v in values.items() if v is not None and k not in (clear or [])}
    check_values(schema, values, partial=True)
    words_given = words_for(note, via) if ans.get("values") else (note or "")
    per = {**(old.get("words") or {}), **{k: v for k, v in (ans.get("words") or {}).items() if v}}
    for k in ans.get("values") or {}:
        if k in values and k not in (ans.get("words") or {}):
            per[k] = words_given  # each value keeps the owner's words it was confirmed with
    per = {k: v for k, v in per.items() if k in values}
    said = {k: v for k, v in {**(old.get("confirmed") or {}), **(ans.get("confirmed") or {})}.items() if k in values and v}
    path = drafts_dir(run_dir) / f"{req['id']}.json"
    for stale in drafts_dir(run_dir).glob("*.json") if drafts_dir(run_dir).is_dir() else []:
        if stale != path and (read_draft(run_dir, stale.stem) or {}).get("ref") == req["ref"]:
            stale.unlink(missing_ok=True)  # carried over into this request's draft
    if not values:
        path.unlink(missing_ok=True)
        return {"request": req["id"], "ref": req["ref"], "values": {}, "words": {}, "cleared": True}
    titles = _titles(schema)
    draft = {"request": req["id"], "ref": req["ref"], "kind": req["kind"], **({"choice": choice} if choice else {}),
             "values": values, "words": per, **({"confirmed": said} if said else {}), "asks": {k: titles.get(k, k) for k in values}, "via": via, "saved": ts}
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(draft, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return draft


def carried_draft(run_dir: Any, req: dict[str, Any]) -> dict[str, Any] | None:
    """A draft for ``req`` carried over from the newest draft of a changed request with the same ref: the answers whose
    field is still asked, with the same question (Decision 0198, item 4). ``None`` when there is none."""
    d = drafts_dir(run_dir)
    if not d.is_dir():
        return None
    olds = [x for x in (read_draft(run_dir, p.stem) for p in d.glob("*.json")) if x and x.get("ref") == req["ref"] and x.get("request") != req["id"]]
    if not olds:
        return None
    old = max(olds, key=lambda x: str(x.get("saved") or ""))
    try:
        choice, schema = draft_schema(req, old.get("choice"))
    except EngineError:  # expected: the changed request takes no such fields; nothing carries over
        return None
    titles = _titles(schema)
    keep = {k: v for k, v in (old.get("values") or {}).items() if k in titles and titles[k] == (old.get("asks") or {}).get(k)}
    if not keep:
        return None
    return {"request": req["id"], "ref": req["ref"], "kind": req["kind"], **({"choice": choice} if choice else {}),
            "values": keep, "words": {k: v for k, v in (old.get("words") or {}).items() if k in keep},
            **({"confirmed": c} if (c := {k: v for k, v in (old.get("confirmed") or {}).items() if k in keep}) else {}),
            "asks": {k: titles[k] for k in keep}, "via": old.get("via"), "saved": old.get("saved"), "carried_from": old.get("request")}


def draft_for(run_dir: Any, req: dict[str, Any]) -> dict[str, Any] | None:
    """The request's draft, or one carried over from a changed request; ``None`` when there is none."""
    return read_draft(run_dir, req["id"]) or carried_draft(run_dir, req)


def clear_drafts(run_dir: Any, ref: str, answered: Any = None) -> None:
    """After an answer for ``ref``: take the answered fields out of its drafts (every field when ``answered`` is
    ``None``), and remove a draft left empty, so only what is still unanswered carries over."""
    d = drafts_dir(run_dir)
    for p in d.glob("*.json") if d.is_dir() else []:
        got = read_draft(run_dir, p.stem) or {}
        if got.get("ref") != ref:
            continue
        left = {k: v for k, v in (got.get("values") or {}).items() if answered is not None and k not in answered}
        if not left:
            p.unlink(missing_ok=True)
            continue
        got = {**got, "values": left, "words": {k: v for k, v in (got.get("words") or {}).items() if k in left},
               "asks": {k: v for k, v in (got.get("asks") or {}).items() if k in left}}
        p.write_text(json.dumps(got, ensure_ascii=False, indent=2), encoding="utf-8")


ANSWER_KEYS = {"choice", "values", "words", "confirmed", "short", "partial", "via", "artifacts", "harder"}


def parse_answer(answer: Any) -> dict[str, Any]:
    """An answer: ``{choice?, values?, words?, confirmed?, short?, partial?, harder?, via?}``."""
    if not isinstance(answer, dict):
        raise EngineError("answer.invalid", "an answer is an object {choice, values, words, partial}")
    extra = sorted(set(answer) - ANSWER_KEYS)
    if extra:
        raise EngineError("answer.invalid", f"unknown keys in the answer: {', '.join(extra)}")
    if answer.get("artifacts") is not None and not (isinstance(answer["artifacts"], dict)
                                                    and all(v is None or (isinstance(v, str) and v) for v in answer["artifacts"].values())):
        raise EngineError("answer.invalid", "artifacts must map a file's name to its path")
    if not isinstance(answer.get("harder", False), (bool, type(None))):
        raise EngineError("answer.invalid", "harder must be true or false")
    if answer.get("values") is not None and not isinstance(answer["values"], dict):
        raise EngineError("answer.invalid", "values must be an object of field values")
    if isinstance(answer.get("values"), dict):  # a field left empty in an answer file is not given
        answer = {**answer, "values": {k: v for k, v in answer["values"].items() if v is not None}}
    if isinstance(answer.get("artifacts"), dict):
        answer = {**answer, "artifacts": {k: v for k, v in answer["artifacts"].items() if v}}
    if answer.get("words") is not None and not (isinstance(answer["words"], dict)
                                                and all(isinstance(v, str) for v in answer["words"].values())):
        raise EngineError("answer.invalid", "words must map a field to the owner's words for it")
    if answer.get("confirmed") is not None and not (isinstance(answer["confirmed"], dict) and all(isinstance(v, str) for v in answer["confirmed"].values())):
        raise EngineError("answer.invalid", "confirmed must map a field to the owner's reply when you read it back")
    if not isinstance(answer.get("short", False), (bool, type(None))):
        raise EngineError("answer.invalid", "short must be true or false")
    return answer


# ---------------------------------------------------------------------------
# The format (formats/baton-interaction-1.schema.json)
# ---------------------------------------------------------------------------

_ANSWER_SPEC = {
    "type": "object",
    "description": "The fields an answer gives: a JSON Schema in the renderable subset, its prefilled values, and whether it is in the subset",
    "required": ["schema", "prefill", "renderable"],
    "properties": {"schema": {"type": "object"}, "prefill": {"type": "object"}, "renderable": {"type": "boolean"}},
    "additionalProperties": False,
}


def json_schema() -> dict[str, Any]:
    """``baton-interaction/1``: one request (Decisions 0169, 0170)."""
    from .versions import DRAFT_2020_12

    return {
        "$schema": DRAFT_2020_12,
        "title": FORMAT,
        "type": "object",
        "required": ["format", "id", "run", "ref", "kind", "title", "message", "context", "choices", "hints", "extensions",
                     "needs_confirmation"],
        "properties": {
            "format": {"const": FORMAT},
            "id": {"type": "string", "pattern": "^ir_[0-9a-f]{20}$"},
            "run": {"type": "string", "minLength": 1},
            "ref": {"type": "string", "minLength": 1, "description": "What is decided: as decide names it"},
            "step_path": {"type": ["string", "null"]},
            "attempt": {"type": "integer", "minimum": 1},
            "kind": {"type": "string", "description": "The kind of ask, as defaults/labels.yaml keys it, or person_step"},
            "title": {"type": "string", "minLength": 1},
            "message": {"type": "string"},
            "briefing": {
                "type": ["object", "null"],
                "description": "What has been worked out that this request rests on, shown before what it asks; null when none was given. "
                               "Absent on a request that rests on no worker's output",
                "required": ["where", "summary", "worked_out", "standing"],
                "properties": {
                    "where": {"type": "string"}, "summary": {"type": "string"},
                    "worked_out": {"type": "array", "items": {
                        "type": "object", "required": ["id", "what", "why", "about", "status"],
                        "properties": {"id": {"type": "string"}, "what": {"type": "string"}, "why": {"type": "string"},
                                       "about": {"type": "array", "items": {"type": "string"}}, "change_later": {"type": "object"},
                                       "status": {"enum": ["proposed", "decided", "decided_otherwise"]}}}},
                    "standing": {"type": "object"},
                },
                "additionalProperties": False,
            },
            "first": {"type": "array", "items": {"type": "string", "pattern": "^ir_[0-9a-f]{20}$"},
                      "description": "Requests to offer before this one, after its briefing: a breakdown's open questions. Any may stay open"},
            "context": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["id", "kind", "label"],
                    "properties": {
                        "id": {"type": "string", "minLength": 1},
                        "kind": {"enum": ["text", "table", "document", "image"]},
                        "label": {"type": "string"},
                        "text": {"type": "string"},
                        "columns": {"type": "array", "items": {"type": "string"}},
                        "rows": {"type": "array", "items": {"type": "array"}},
                        "ref": {"type": "string", "description": "Fetched through interaction(id, item)"},
                        "media_type": {"type": "string"},
                    },
                },
            },
            "choices": {
                "type": "array",
                "items": {
                    "type": "object",
                    "required": ["decision", "label", "effect"],
                    "properties": {
                        "decision": {"type": "string", "minLength": 1},
                        "label": {"type": "string", "minLength": 1},
                        "effect": {"type": "string"},
                        "next": {},
                        "harder": {
                            "type": "object",
                            "description": "This choice may also ask for more thinking on the tries it allows (the answer's harder: true)",
                            "required": ["label", "effect"],
                            "properties": {"label": {"type": "string", "minLength": 1}, "effect": {"type": "string"}},
                            "additionalProperties": False,
                        },
                        "answer": _ANSWER_SPEC,
                    },
                    "additionalProperties": False,
                },
            },
            "answer": _ANSWER_SPEC,
            "files": {
                "type": "array",
                "description": "A person's step: the files it declares, given by path in the answer (artifacts: {name: path})",
                "items": {"type": "object", "required": ["name", "required"], "additionalProperties": False,
                          "properties": {"name": {"type": "string"}, "required": {"type": "boolean"}, "media_type": {"type": "string"}}},
            },
            "hints": {"type": "object"},
            "draft": {"type": "object", "description": "Answers the owner confirmed but has not decided yet (answer --draft): "
                      "{request, ref, kind, choice?, values, words, asks, via, saved, carried_from?}; a renderer starts from them"},
            "extensions": {"type": "object", "description": "extensions.<renderer kind>: ignored by every other renderer"},
            "needs_confirmation": {"type": "boolean"},
        },
        "additionalProperties": False,
    }


# ---------------------------------------------------------------------------
# The renderable subset of JSON Schema (Decision 0170, item 2)
# ---------------------------------------------------------------------------

_META = {"title", "description", "default", "examples", "$comment", "$schema", "$id"}
_STRING = _META | {"type", "enum", "const", "oneOf", "format", "minLength", "maxLength", "pattern"}
_NUMBER = _META | {"type", "enum", "minimum", "maximum", "exclusiveMinimum", "exclusiveMaximum", "multipleOf"}
_BOOLEAN = _META | {"type"}
_ARRAY = _META | {"type", "items", "minItems", "maxItems", "uniqueItems"}
_OBJECT = _META | {"type", "properties", "required", "additionalProperties"}
_FORMATS = {"date", "date-time", "time", "email", "uri"}


def _choice_list(one_of: Any) -> bool:
    """``oneOf`` as labelled choices: ``[{const, title?}]``."""
    return isinstance(one_of, list) and bool(one_of) and all(
        isinstance(o, dict) and "const" in o and set(o) <= {"const", "title", "description"} for o in one_of)


def subset_problems(schema: Any, where: str = "(answer)", depth: int = 0) -> list[str]:
    """Where a schema leaves the renderable subset; empty when it is inside.

    Objects with named fields; strings (choices as ``enum`` or labelled ``oneOf`` consts, suggestions as
    ``examples``, a ``format``); numbers and integers with bounds; booleans; lists of choices; lists of objects (a
    table, whose cells are not lists or objects); nested objects (a group). No ``$ref``, conditions or computed
    fields; one type per field.
    """
    if not isinstance(schema, dict):
        return [f"{where}: not a schema object"]
    t = schema.get("type")
    if not isinstance(t, str):
        return [f"{where}: needs exactly one type"]
    allowed = {"string": _STRING, "number": _NUMBER, "integer": _NUMBER, "boolean": _BOOLEAN, "array": _ARRAY, "object": _OBJECT}.get(t)
    if allowed is None:
        return [f"{where}: type {t!r} is not renderable"]
    out = [f"{where}: {k!r} is outside the renderable subset" for k in sorted(set(schema) - allowed)]
    if t == "string":
        if "oneOf" in schema and not _choice_list(schema["oneOf"]):
            out.append(f"{where}: oneOf is only for labelled choices [{{const, title}}]")
        if "format" in schema and schema["format"] not in _FORMATS:
            out.append(f"{where}: format {schema['format']!r} is not renderable")
    elif t == "object":
        if schema.get("additionalProperties") not in (None, False):
            out.append(f"{where}: additionalProperties may only be false")
        props = schema.get("properties") or {}
        if not props:
            out.append(f"{where}: an object needs named fields")
        if depth >= 3:
            out.append(f"{where}: nested too deeply")
        for k, sub in props.items():
            out += subset_problems(sub, f"{where}.{k}" if where != "(answer)" else k, depth + 1)
    elif t == "array":
        items = schema.get("items")
        if not isinstance(items, dict):
            out.append(f"{where}: a list needs one items schema")
        elif items.get("type") == "object":  # a table: one row per item
            for k, cell in (items.get("properties") or {}).items():
                if isinstance(cell, dict) and cell.get("type") in ("object", "array"):
                    out.append(f"{where}[].{k}: a table's cells are not lists or groups")
            out += subset_problems(items, f"{where}[]", depth + 1)
        elif items.get("type") == "string" and ("enum" in items or "oneOf" in items or "examples" in items):
            out += subset_problems(items, f"{where}[]", depth + 1)  # several choices
        elif items.get("type") in ("string", "number", "integer"):
            out += subset_problems(items, f"{where}[]", depth + 1)
        else:
            out.append(f"{where}: a list holds choices, values or table rows")
    return out


def renderable(schema: Any) -> bool:
    return isinstance(schema, dict) and schema.get("type") == "object" and not subset_problems(schema)


# ---------------------------------------------------------------------------
# Hints (Decision 0170, items 3 and 8)
# ---------------------------------------------------------------------------

WIDGETS = ("radio", "dropdown", "checkboxes", "textarea", "table", "slider")
HINT_KEYS = {"order", "groups", "fields", "summary"}
FIELD_HINT_KEYS = {"widget", "help", "label", "detail"}  # detail: Decision 0198


def _field_names(schema: Any, prefix: str = "") -> set[str]:
    """Every field a hint may name: top-level fields and, dotted, the fields of groups and table rows."""
    out: set[str] = set()
    if not isinstance(schema, dict):
        return out
    for k, sub in (schema.get("properties") or {}).items():
        name = f"{prefix}{k}"
        out.add(name)
        if isinstance(sub, dict) and sub.get("type") == "object":
            out |= _field_names(sub, f"{name}.")
        elif isinstance(sub, dict) and sub.get("type") == "array" and isinstance(sub.get("items"), dict):
            out |= _field_names(sub["items"], f"{name}.")
    return out


def hint_problems(hints: Any, schema: dict[str, Any] | None) -> list[str]:
    """Where a hints file is malformed or names a field the schema does not have; empty when it is good."""
    if not isinstance(hints, dict):
        return ["hints must be a mapping of order, groups, fields and summary"]
    out = [f"unknown hint {k!r} (the hints are {', '.join(sorted(HINT_KEYS))})" for k in sorted(set(hints) - HINT_KEYS)]
    names = _field_names(schema or {})

    def known(name: Any, where: str) -> None:
        if not isinstance(name, str) or name not in names:
            out.append(f"{where}: {name!r} is not a field of the output schema ({', '.join(sorted(names)) or 'none'})")

    for key in ("order", "summary"):
        if key in hints:
            if not isinstance(hints[key], list):
                out.append(f"{key} must be a list of field names")
            else:
                for n in hints[key]:
                    known(n, key)
    if "groups" in hints:
        if not isinstance(hints["groups"], list):
            out.append("groups must be a list of {title, fields}")
        for i, g in enumerate(hints.get("groups") or [] if isinstance(hints.get("groups"), list) else []):
            if not isinstance(g, dict) or set(g) != {"title", "fields"} or not isinstance(g.get("title"), str) or not isinstance(g.get("fields"), list):
                out.append(f"groups[{i}] must be {{title, fields}}")
                continue
            for n in g["fields"]:
                known(n, f"groups[{i}]")
    if "fields" in hints:
        if not isinstance(hints["fields"], dict):
            out.append("fields must map a field name to {widget, help, label, detail}")
        else:
            for n, h in hints["fields"].items():
                known(n, f"fields.{n}")
                if not isinstance(h, dict):
                    out.append(f"fields.{n} must be {{widget, help, label, detail}}")
                    continue
                out += [f"fields.{n}: unknown hint {k!r}" for k in sorted(set(h) - FIELD_HINT_KEYS)]
                if "widget" in h and h["widget"] not in WIDGETS:
                    out.append(f"fields.{n}.widget must be one of {', '.join(WIDGETS)}, got {h['widget']!r}")
                for k in ("help", "label", "detail"):
                    if k in h and not (isinstance(h[k], str) and h[k].strip()):
                        out.append(f"fields.{n}.{k} must be text")
    return out


def load_hints(path: Any) -> Any:
    """A hints file: YAML (or JSON, which YAML reads)."""
    from .data import load_yaml

    return load_yaml(path)


# ---------------------------------------------------------------------------
# A person's step (Decision 0170, items 2, 3, 8 and 11)
# ---------------------------------------------------------------------------

#: Text shown inline in a context item, at most; longer material is fetched through ``interaction(id, item)``.
INLINE_LIMIT = 4000


def person_steps(ctx: Any) -> list[tuple[str, int, int]]:
    """``(step path, attempt, seq of its dispatch)`` for each step a person is doing now (a ``manual`` dispatch)."""
    rs = ctx.log.state()
    last: dict[tuple[str, int], Any] = {}
    for e in ctx.log.events():
        if e.type == "dispatched":
            last[(e.step_path, e.attempt)] = e
    out = []
    for path, st in sorted(rs.steps.items()):
        ev = last.get((path, st.attempt))
        if st.state == "running" and ev is not None and ev.data.get("adapter") == "manual":
            out.append((path, st.attempt, ev.seq))
    return out


def _packet(ctx: Any, path: str, attempt: int) -> tuple[Any, dict[str, Any], dict[str, Any]]:
    pdir = ctx.attempt_dir(path, attempt) / "packet"
    manifest = json.loads((pdir / "manifest.json").read_text(encoding="utf-8"))
    sfile = pdir / "output_schema.json"
    schema = json.loads(sfile.read_text(encoding="utf-8")) if sfile.is_file() else {}
    return pdir, manifest, schema


def _hints_of(ctx: Any, interaction: Any) -> dict[str, Any]:
    return dict(ctx.recipe.hints.get(interaction.hints) or {}) if interaction is not None else {}


def _prefill(schema: dict[str, Any]) -> dict[str, Any]:
    return {k: v["default"] for k, v in (schema.get("properties") or {}).items() if isinstance(v, dict) and "default" in v}


def build_person_step(ctx: Any, path: str, attempt: int, seq: int) -> dict[str, Any]:
    """The request for a person's step: its output schema as the answer, its declared files, its instructions and inputs."""
    from .packet import node_for

    node = node_for(ctx.recipe, path)
    pdir, manifest, schema = _packet(ctx, path, attempt)
    context: list[dict[str, Any]] = []
    if (pdir / "INSTRUCTIONS.md").is_file():
        context.append({"id": "instructions", "kind": "document", "label": "What to do", "ref": "packet/INSTRUCTIONS.md",
                        "media_type": "text/markdown"})
    for i in manifest.get("inputs") or []:
        mt = i.get("media_type") or ""
        context.append({"id": f"input:{i['name']}", "kind": "image" if mt.startswith("image/") else "document",
                        "label": i["name"], "ref": f"packet/{i['path']}", **({"media_type": mt} if mt else {})})
    files = [{"name": a["name"], "required": req, **({"media_type": a["media_type"]} if a.get("media_type") else {})}
             for req, key in ((True, "required_artifacts"), (False, "optional_artifacts")) for a in manifest.get(key) or []]
    answer = {"schema": schema, "prefill": _prefill(schema), "renderable": renderable(schema)}
    asked = {"schema": schema, "files": files, "packet": manifest.get("packet_sha256")}
    raw = json.dumps([ctx.run_id, path, "person_step", seq, asked], sort_keys=True, separators=(",", ":"), default=str)
    title = getattr(node, "title", None) or path
    return {
        "format": FORMAT,
        "id": "ir_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20],
        "run": ctx.run_id, "ref": path, "step_path": path, "attempt": attempt, "kind": "person_step",
        "title": title,
        "message": f"Your part of the work: {title}. Fill in what it asks for" + (", and add the files it needs." if files else "."),
        "context": context, "choices": [], "answer": answer, "files": files,
        "hints": _hints_of(ctx, getattr(node, "interaction", None)), "extensions": {}, "needs_confirmation": True,
    }


def gate_context(ctx: Any, p: dict[str, Any]) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """For a recipe's human gate: the gated step's output and files to show, and the gate's hints (§5.3)."""
    from .packet import node_for
    from .models import HumanGate

    opened = ctx.record().last("human_gate_opened", p["ref"], p.get("attempt"))
    gate = opened.data.get("gate") if opened else None
    if not isinstance(gate, int):
        return [], {}
    try:
        node = node_for(ctx.recipe, p["ref"])
        g = node.gates[gate]
    except (LookupError, AttributeError):  # expected: a gate the recipe no longer has at that index shows no output
        return [], {}
    items: list[dict[str, Any]] = []
    rdir = ctx.attempt_dir(p["ref"], p["attempt"]) / "result"
    if (rdir / "result.json").is_file():
        items.append({"id": "output", "kind": "document", "label": "What was produced", "ref": "output", "media_type": "application/json"})
        try:
            res = json.loads((rdir / "result.json").read_text(encoding="utf-8"))
        except ValueError:  # expected: an unreadable result was rejected at intake; there is nothing more to show
            res = {}
        for a in res.get("artifacts") or []:
            if isinstance(a, dict) and isinstance(a.get("name"), str) and isinstance(a.get("path"), str):
                img = a["path"].lower().endswith((".png", ".jpg", ".jpeg", ".gif", ".webp"))
                items.append({"id": f"file:{a['name']}", "kind": "image" if img else "document", "label": a["name"], "ref": f"result/{a['path']}"})
        unchanged = [u for u in res.get("unchanged") or [] if isinstance(u, dict) and u.get("role")]
        if unchanged:  # the standing records this step says it left as they were, and why (§8.7; Decision 0196, Q3)
            items.append({"id": "unchanged", "kind": "text", "label": "Records left unchanged",
                          "text": "\n".join(f"{u['role']}: {u.get('reason', '')}" for u in unchanged)})
    return items, _hints_of(ctx, g.interaction) if isinstance(g, HumanGate) else {}


def fetch(ctx: Any, req: dict[str, Any], item: str) -> dict[str, Any]:
    """One context item's material, by the item's id in the request (never by a path from the caller)."""
    import mimetypes


    entry = next((c for c in req.get("context") or [] if c.get("id") == item), None)
    if entry is None:
        raise EngineError("interaction.unknown_item", f"request {req['id']} has no context item {item!r} "
                          f"(its items: {', '.join(c['id'] for c in req.get('context') or []) or 'none'})")
    if "ref" not in entry:
        return {**entry}
    adir = ctx.attempt_dir(req["ref"], req["attempt"])
    if entry["ref"] == "output":
        res = json.loads((adir / "result" / "result.json").read_text(encoding="utf-8"))
        text = json.dumps(res.get("output"), indent=2, ensure_ascii=False)
        return {**entry, "text": text, "size": len(text.encode("utf-8"))}
    f = (adir / entry["ref"]).resolve()
    if adir.resolve() not in f.parents or not f.is_file():
        raise EngineError("interaction.item_missing", f"{entry['ref']} of request {req['id']} is not there")
    out = {**entry, "path": str(f), "size": f.stat().st_size,
           "media_type": entry.get("media_type") or mimetypes.guess_type(f.name)[0] or "application/octet-stream"}
    if not out["media_type"].startswith("image/") and f.stat().st_size <= 1 << 20:
        try:
            out["text"] = f.read_text(encoding="utf-8")
        except UnicodeDecodeError:  # expected: binary material is given by path only
            pass
    return out


def write_result(manifest: dict[str, Any], values: dict[str, Any], files: dict[str, str], declared: list[dict[str, Any]],
                 words: str, into: Any) -> None:
    """A person's answer as a result folder (``result.json`` and ``artifacts/``) that ``submit`` takes in (item 11)."""
    import shutil
    from pathlib import Path

    names = {d["name"] for d in declared}
    unknown = sorted(set(files) - names)
    if unknown:
        raise EngineError("answer.invalid", f"unknown file(s) {', '.join(unknown)}; the step's files are {', '.join(sorted(names)) or 'none'}")
    missing = [d["name"] for d in declared if d["required"] and d["name"] not in files]
    if missing:
        raise EngineError("answer.invalid", f"required file(s) not given: {', '.join(missing)} (--attach <name>=<path>)")
    arts = []
    (Path(into) / "artifacts").mkdir(parents=True, exist_ok=True)
    for name, src in sorted(files.items()):
        s = Path(src).expanduser()
        if not s.is_file():
            raise EngineError("answer.invalid", f"file for {name} not found: {src}")
        rel = f"artifacts/{name}{s.suffix}"
        shutil.copyfile(s, Path(into) / rel)
        arts.append({"name": name, "path": rel})
    result = {"protocol": manifest["protocol"], "packet_sha256": manifest["packet_sha256"], "status": "completed",
              "output": values, "artifacts": arts, "notes": words}
    (Path(into) / "result.json").write_text(json.dumps(result, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


# ---------------------------------------------------------------------------
# The answer file (a renderer with no new software; Decision 0170)
# ---------------------------------------------------------------------------


def _comment(text: str, indent: str = "") -> list[str]:
    return [f"{indent}# {line}".rstrip() for line in str(text).splitlines() or [""]]


def reach_lines(h: dict[str, Any]) -> list[str]:
    """A question's reach in words, from its field hints (Decision 0254); empty when the question gave none."""
    out = []
    if h.get("about") is not None:
        out.append("About: " + (", ".join(h["about"]) if h["about"] else "the whole of it"))
    if h.get("decides"):
        out.append("Decides: " + ("the first version" if h["decides"] == "first_version" else "a lasting choice"))
    if h.get("change_later"):
        out.append(f"Changing it later: {h['change_later']['how']}. {h['change_later']['why']}")
    return out


def _field_lines(schema: dict[str, Any], prefill: dict[str, Any], hints: dict[str, Any]) -> list[str]:
    import yaml

    props = schema.get("properties") or {}
    required = set(schema.get("required") or [])
    order = [n for n in hints.get("order") or [] if n in props] + [n for n in props if n not in (hints.get("order") or [])]
    fh = hints.get("fields") or {}
    out: list[str] = []
    for name in order:
        f = props[name] if isinstance(props[name], dict) else {}
        h = fh.get(name) or {}
        label = h.get("label") or f.get("title") or name
        about = [f"{label} ({'required' if name in required else 'optional'})"]
        if f.get("description"):
            about.append(str(f["description"]))
        if h.get("help"):
            about.append(str(h["help"]))
        if h.get("detail"):
            about.append(str(h["detail"]))  # the brief (Decision 0198)
        about += reach_lines(h)
        for o in h.get("options") or []:
            if o.get("means"):
                about.append(f"- {o.get('label')}: {o['means']}")
            about += [f"    {sign} {x}" for key, sign in (("pros", "+"), ("cons", "-")) for x in o.get(key) or []]
        if h.get("recommended"):
            about.append(f"Recommended: {h['recommended']}" + (f". Why: {h['why_recommended']}" if h.get("why_recommended") else ""))
        if h.get("gives_up"):
            about.append(f"What it gives up: {h['gives_up']}")
        choices = f.get("enum") or [o.get("const") for o in f.get("oneOf") or []]
        items = f.get("items") if isinstance(f.get("items"), dict) else {}
        choices = choices or items.get("enum") or [o.get("const") for o in items.get("oneOf") or []]
        if choices:
            about.append("One of: " + ", ".join(map(str, choices)) if f.get("type") != "array" else "Any of: " + ", ".join(map(str, choices)))
        sugg = f.get("examples") or items.get("examples")
        if sugg:
            about.append("Suggestions (you may write something else): " + "; ".join(map(str, sugg)))
        if f.get("type") == "array" and items.get("type") == "object":
            about.append("A list: one entry per row, each with " + ", ".join(items.get("properties") or {}))
        for a in about:
            out += _comment(a, "  ")
        value = prefill.get(name)
        dumped = yaml.safe_dump({name: value}, allow_unicode=True, default_flow_style=False, sort_keys=False).rstrip("\n")
        out += [f"  {line}" for line in dumped.splitlines()]
    return out


def answer_template(req: dict[str, Any]) -> str:
    """An answer file for ``req``: every field with its prefilled value and a comment from its label and help."""
    lines = _comment(f"Answer for: {req['title']} ({req['id']})") + _comment(req["message"])
    if req.get("briefing"):
        b = req["briefing"]
        lines += ["#"] + _comment(f"{b['where']} {b['summary']}")
    lines += ["#", f"# Fill this in, then: baton answer {req['id']} --file <this file> --note \"<the owner's words>\"",
              "# (or --via answer_file instead of --note when the owner filled it in themselves). Nothing is recorded until then.", ""]
    hints = req.get("hints") or {}
    if req.get("choices"):
        lines += ["# Choices:"]
        for c in req["choices"]:
            lines += _comment(f"  {c['decision']}: {c['label']}. {c['effect']}")
        lines += [f"choice:   # one of: {', '.join(c['decision'] for c in req['choices'])}", ""]
        more = [c for c in req["choices"] if c.get("harder")]
        if more:
            lines += _comment(f"{more[0]['harder']['label']} (with {' or '.join(c['decision'] for c in more)}): {more[0]['harder']['effect']}")
            lines += ["harder: false", ""]
        with_fields = [c for c in req["choices"] if c.get("answer")]
        for c in with_fields:
            lines += _comment(f"values for {c['decision']}:")
            lines += ["values:"] + _field_lines(c["answer"]["schema"], c["answer"].get("prefill") or {}, hints) + [""]
            break  # one choice per request takes fields in this format's kinds; any other is named in its own comment
        for c in with_fields[1:]:
            lines += _comment(f"{c['decision']} takes: {', '.join(c['answer']['schema'].get('properties') or {})}")
    if req.get("answer"):
        if not req["answer"].get("renderable", True):
            lines += _comment("This part asks for more than a simple form can hold: write the values as the step's output, by hand.")
        lines += ["values:"] + _field_lines(req["answer"]["schema"], req["answer"].get("prefill") or {}, hints) + [""]
    if req.get("files"):
        lines += ["artifacts:"]
        for f in req["files"]:
            lines += _comment(f"{f['name']} ({'required' if f['required'] else 'optional'}"
                              + (f", {f['media_type']}" if f.get("media_type") else "") + "): the path of the file", "  ")
            lines.append(f"  {f['name']}:")
        lines.append("")
    return "\n".join(lines) + "\n"
