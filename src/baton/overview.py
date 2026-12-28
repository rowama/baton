"""The project's shape at the depth the owner wants (§13.1, §11.6; Decision 0254): ``overview`` and ``news``.

Built from the record with no model: the goals framing divided, their pieces and where each stands, what was worked out,
what the owner decided, what is only proposed, what is open and what waits for them. The summary holds to
``SUMMARY_LIMIT`` words by leaving out whole entries ("and 4 more"), never by cutting one.
"""

from __future__ import annotations

from typing import Any

from . import briefing, labels
from .packet import EngineError

SUMMARY_LIMIT = 150
#: Where a piece stands, in the owner's words (`standing` in the data).
STANDINGS = {
    "proposed": "proposed", "could_not_start": "chosen, could not start", "under_way": "under way", "waiting_for_you": "waiting for you",
    "finished": "finished", "set_aside": "set aside", "for_later": "for later",
}
STATUS = {briefing.PROPOSED: "proposed", briefing.DECIDED: "decided", briefing.OTHERWISE: "you decided otherwise"}
#: Standings that leave nothing to do for a piece.
_CLOSED = ("finished", "set_aside")


# ---------------------------------------------------------------------------
# What the record says
# ---------------------------------------------------------------------------


def _contexts(api: Any) -> list[Any]:
    """Every run that can be read, oldest start first. ``check`` reports one whose recipe no longer loads."""
    out = []
    for rid in api.project.store.run_ids():
        try:
            ctx = api._ctx(rid)
        except EngineError:  # expected: an unreadable run says nothing about the shape; the board and `check` name it
            continue
        if ctx.log.events():
            out.append(ctx)
    return sorted(out, key=lambda c: (c.log.events()[0].ts, c.run_id))


def _questions(ctx: Any) -> list[dict[str, Any]]:
    """The questions of each step's standing completed result, with the owner's answer where there is one."""
    from .models import recorded_questions
    from .questions import step_key

    events = ctx.log.events()
    answers: dict[tuple[str, str], dict[str, Any]] = {}
    for e in events:
        if e.type == "human_decision" and e.data.get("kind") == "answers" and e.step_path:
            for a in e.data.get("answers") or []:
                answers[(step_key(ctx.recipe, e.step_path), a.get("id"))] = a
    out = []
    for ev in briefing.results(ctx.recipe, events):
        if ev.data.get("status") != "completed":
            continue
        names = briefing.part_labels(ctx, ev) if ev.data.get("questions") else {}
        for q in recorded_questions(ev.data.get("questions") or []):
            a = answers.get((step_key(ctx.recipe, ev.step_path), q["id"]))
            about = q.get("about") or []
            out.append({"id": q["id"], "ask": q["ask"], "why": q.get("why"), "about": [names.get(x, x) for x in about], "parts": [x for x in about if x in names],
                        "settles": q.get("settles") or [], **({"answer": a["answer"], "owner_words": a.get("owner_words")} if a else {})})
    return out


def _run_standing(ctx: Any) -> str:
    from .engine import pending_decisions

    state = ctx.log.state().state
    if state != "active":
        return "finished" if state == "completed" else "set_aside"
    return "waiting_for_you" if pending_decisions(ctx) else "under_way"


def _goal(api: Any, ctx: Any, runs: dict[str, Any]) -> dict[str, Any]:
    """One framing run: its goal, its pieces and where each stands, what was worked out and what was asked."""
    from . import frame

    events, st = ctx.log.events(), ctx.log.state()
    results = [e for e in briefing.results(ctx.recipe, events) if e.step_path == frame.proposer(ctx) and e.data.get("status") == "completed"]
    out = frame.frame_output(ctx, results[-1].attempt) if results else {}
    sel = next((e for e in events if e.type == "framing_selected"), None)
    gaps = {g["part"]: g["reason"] for g in (sel.data.get("gaps") or [])} if sel else {}
    started = frame.started_parts(events)
    pieces = []
    for p in out.get("parts") or []:
        run = (started.get(p["id"]) or {}).get("run")
        if run is not None:
            standing = _run_standing(runs[run]) if run in runs else "under_way"
        elif sel is None:
            standing = "set_aside" if st.state == "abandoned" else "proposed"
        else:
            standing = "could_not_start" if p["id"] in gaps else "for_later"
        first_look = run is not None and "fit_check" in (p.get("proposal") or {})
        pieces.append({"ref": f"{ctx.run_id}/{p['id']}", "id": p["id"], "label": p.get("label") or p["id"], "description": p.get("description") or "",
                       "standing": standing, **({"first_look": True} if first_look else {}), **({"run": run} if run else {}),
                       **({"produces": labels.produces(p["produces"])} if p.get("produces") else {}),
                       **({"will_settle": p["will_settle"]} if p.get("will_settle") else {}),
                       **({"reason": gaps[p["id"]]} if p["id"] in gaps and run is None else {})})
    keep = ("id", "what", "why", "about", "parts", "change_later", "status")
    return {"run": ctx.run_id, "goal": out.get("goal") or frame.run_words(ctx) or "", "worked_out_yet": bool(out),
            "state": "set_aside" if st.state == "abandoned" else "chosen" if sel is not None else "proposed" if out else "being_worked_out",
            "pieces": pieces, "worked_out": [{k: d[k] for k in keep if k in d} for d in briefing.determinations(ctx)], "questions": _questions(ctx),
            **({"plan": sel.data["plan"]["path"]} if sel is not None and sel.data.get("plan") else {})}


def collect(api: Any) -> dict[str, Any]:
    """The overview's content as data: ``{goals, other_work, waiting, list_open}``, the newest goal first."""
    from . import frame

    ctxs = _contexts(api)
    runs = {c.run_id: c for c in ctxs}
    goals = [_goal(api, c, runs) for c in reversed(ctxs) if frame.is_framing(c.log.events())]
    goals.sort(key=lambda g: g["state"] == "set_aside")  # one set aside is never what the project is about while another is not
    in_goals = {p["run"] for g in goals for p in g["pieces"] if p.get("run")} | {g["run"] for g in goals}
    other = [{"run": c.run_id, "title": c.log.events()[0].data.get("title") or c.run_id, "standing": s,
              "worked_out": [{k: d[k] for k in ("id", "what", "why", "about", "change_later", "status") if k in d} for d in briefing.determinations(c)]}
             for c in ctxs if c.run_id not in in_goals and (s := _run_standing(c)) != "set_aside"]
    waiting = [{"request": r["id"], "title": r["title"], "run": r["run"], "kind": r["kind"]} for r in api.interactions()["requests"]]
    return {"goals": goals, "other_work": other, "waiting": waiting, "list_open": len(frame.idea_listing(api.project))}


# ---------------------------------------------------------------------------
# The summary, held to its limit
# ---------------------------------------------------------------------------


def words(text: str) -> int:
    return len(text.split())


def _sentence(text: str) -> str:
    text = " ".join(str(text).split())
    return text if text.endswith((".", "!", "?")) else text + "."


def _stands(p: dict[str, Any]) -> str:
    text = STANDINGS[p["standing"]]
    return f"first look {text}" if p.get("first_look") and p["standing"] != "set_aside" else text


class _List:
    """One line of the summary: a lead and entries, of which the last may be left out and counted."""

    def __init__(self, lead: str, entries: list[str], noun: tuple[str, str], floor: int = 0, sep: str = "; ") -> None:
        self.lead, self.entries, self.noun, self.floor, self.sep, self.shown = lead, entries, noun, floor, sep, len(entries)

    def text(self) -> str:
        n = len(self.entries)
        if not n:
            return ""
        left = n - self.shown
        if not self.shown:
            return f"{self.lead}: {n} {self.noun[0] if n == 1 else self.noun[1]}."
        body = self.sep.join(self.entries[:self.shown])
        return _sentence(f"{self.lead}: {body}" + (f"{self.sep}and {left} more" if left else ""))


def _fit(fixed: list[str], lists: list[_List], after: list[str]) -> str:
    """The lines within ``SUMMARY_LIMIT`` words. Entries go from the least important list first (the last of ``lists``),
    down to each list's floor, then below it."""
    def text() -> str:
        return "\n".join(x for x in [*fixed, *(s.text() for s in lists), *after] if x)

    for floors in (True, False):
        for s in reversed(lists):
            while words(text()) > SUMMARY_LIMIT and s.shown > (s.floor if floors else 0):
                s.shown -= 1
    return text()


def _short(text: str, limit: int, otherwise: str) -> str:
    """``text`` when it is short enough, else its whole first sentence, else ``otherwise``: never a cut sentence."""
    import re

    text = _sentence(text)
    if words(text) <= limit:
        return text
    first = re.split(r"(?<=[.!?])\s", text)[0]
    return first if words(first) <= limit else otherwise


def summary_text(data: dict[str, Any]) -> str:
    goals, other = data["goals"], [o for o in data["other_work"] if o["standing"] not in _CLOSED]
    waiting = _List("Waiting for you", [w["title"] for w in data["waiting"]], ("request", "requests"), floor=1)
    work = _List("Other work", [f"{o['title']} ({STANDINGS[o['standing']]})" for o in other], ("piece of work", "pieces of work"))
    listed = f"Your list has {data['list_open']} open item{'' if data['list_open'] == 1 else 's'}." if data["list_open"] else ""
    if not goals:
        lead = "Nothing has been worked out yet." if not data["other_work"] else "No goal has been broken into pieces."
        return _fit([lead], [waiting, work], [listed])
    g = goals[0]
    goal = "Goal: " + _short(g["goal"], 40, "it is long; ask for the full overview.")
    if not g["worked_out_yet"]:
        lead = ["This goal was set aside before it was worked out." if g["state"] == "set_aside" else "The pieces of work are still being worked out."]
    elif g["state"] == "proposed":
        lead = [labels.where("breakdown")]
    else:
        lead = ["This breakdown was set aside."] if g["state"] == "set_aside" else []
    points = sorted(g["worked_out"], key=lambda d: bool(d["about"]))  # what holds for the whole goal comes first
    covered = {d["id"] for d in g["worked_out"]}
    answers = [f"{q['ask']} {q['answer'] if not isinstance(q['answer'], list) else ', '.join(map(str, q['answer']))}"
               for q in g["questions"] if "answer" in q and not set(q["settles"]) & covered]

    def what(status: str) -> list[str]:
        return [d["what"].rstrip(".") for d in points if d["status"] == status]

    older = []
    for o in goals[1:]:
        left = [p for p in o["pieces"] if p["standing"] not in _CLOSED]
        if o["state"] != "set_aside" and (left or not o["worked_out_yet"]):
            older.append(f"{_short(o['goal'], 25, 'an earlier goal').rstrip('.')} ({len(left)} of {len(o['pieces'])} pieces not finished)")
    lists = [
        _List("Pieces", [f"{p['label']} ({_stands(p)})" for p in g["pieces"]], ("piece", "pieces"), floor=3),
        waiting,
        _List("Decided", [*what(briefing.DECIDED), *answers], ("point", "points"), floor=1),
        _List("You decided otherwise than proposed on", what(briefing.OTHERWISE), ("point", "points"), floor=1),
        _List("Only proposed", what(briefing.PROPOSED), ("point", "points"), floor=1),
        _List("Open", [q["ask"] for q in g["questions"] if "answer" not in q], ("question", "questions"), floor=1, sep=" "),
        _List("Earlier goals", older, ("goal", "goals")), work,
    ]
    return _fit([goal, *lead], lists, [listed])


# ---------------------------------------------------------------------------
# One piece, and everything
# ---------------------------------------------------------------------------


def _point_line(d: dict[str, Any]) -> str:
    later = d.get("change_later")
    return (f"- {_sentence(d['what'])} ({STATUS[d['status']]}) Why: {_sentence(d['why'])}"
            + (f" Changing it later: {_sentence(later['how'] + (', ' + later['why'] if later.get('why') else ''))}" if later else ""))


def _question_line(q: dict[str, Any]) -> str:
    about = f" (about {', '.join(q['about'])})" if q["about"] else ""
    if "answer" not in q:
        return f"- {q['ask']}{about} Not answered."
    said = ", ".join(map(str, q["answer"])) if isinstance(q["answer"], list) else q["answer"]
    return f"- {q['ask']}{about} Your answer: {_sentence(said)}"


def _section(title: str, lines: list[str]) -> list[str]:
    return [f"{title}:", *lines] if lines else []


def _piece_lines(p: dict[str, Any], position: dict[str, Any] | None = None) -> list[str]:
    head = f"{p['label']}: {_stands(p)}."
    if p.get("produces"):
        head += f" Produces: {_sentence(p['produces'])}"
    lines = [head, *([_sentence(p["description"])] if p["description"] else []), *([f"Could not start: {_sentence(p['reason'])}"] if p.get("reason") else [])]
    if position:
        lines.append(f"Its work: {position['done']} of {position['total']} parts done (run {p['run']}).")
    return lines + _section("It will settle itself", [f"- {w['ask']} {w['why']}" for w in p.get("will_settle") or []])


def _of_piece(goal: dict[str, Any], p: dict[str, Any], key: str) -> list[dict[str, Any]]:
    return [x for x in goal[key] if p["id"] in x["parts"]]


def find_piece(data: dict[str, Any], name: str) -> tuple[dict[str, Any], dict[str, Any]]:
    """The goal and piece ``name`` means: ``<run>/<part>``, the run it started, its id or its label. One in a breakdown
    that was set aside is meant only when no other is."""
    want = " ".join(name.split()).casefold()
    every = [(g, p) for g in data["goals"] for p in g["pieces"]]
    exact = [(g, p) for g, p in every if want in (p["ref"].casefold(), str(p.get("run")).casefold())]
    hits = exact or [(g, p) for g, p in every if want in (p["id"].casefold(), " ".join(p["label"].split()).casefold())]
    hits = [h for h in hits if h[0]["state"] != "set_aside"] or hits
    if not hits:
        known = ", ".join(p["label"] for _, p in every) or "none yet"
        raise EngineError("overview.unknown_piece", f"no piece of work is called {name!r}; the pieces are: {known}")
    if len(hits) > 1:
        raise EngineError("overview.ambiguous_piece", f"{name!r} names more than one piece of work: {', '.join(p['ref'] for _, p in hits)}")
    return hits[0]


def piece(api: Any, data: dict[str, Any], name: str) -> dict[str, Any]:
    from .engine import _position

    g, p = find_piece(data, name)
    points, asked = _of_piece(g, p, "worked_out"), _of_piece(g, p, "questions")
    position, later = None, []
    if p.get("run"):
        ctx = api._ctx(p["run"])
        position = _position(api.status(p["run"], with_news=False))
        later = [{k: d[k] for k in ("id", "what", "why", "about", "change_later", "status") if k in d} for d in briefing.determinations(ctx)]
        asked = [*asked, *_questions(ctx)]
    waiting = [w for w in data["waiting"] if w["run"] == p.get("run")]
    lines = [*_piece_lines(p, position), *_section("What was worked out about it", [_point_line(d) for d in points]),
             *_section("What its own work found", [_point_line(d) for d in later]), *_section("Questions about it", [_question_line(q) for q in asked]),
             *_section("Waiting for you", [f"- {w['title']}" for w in waiting])]
    return {"goal": g["goal"], "piece": {**p, **({"position": position} if position else {})}, "worked_out": points, "found": later, "questions": asked,
            "waiting": waiting, "text": "\n".join(lines)}


def full_text(data: dict[str, Any]) -> str:
    blocks: list[list[str]] = []
    for g in data["goals"]:
        state = {"proposed": labels.where("breakdown"), "set_aside": "Set aside.", "being_worked_out": "The pieces are still being worked out."}.get(g["state"], "")
        blocks.append([f"Goal: {_sentence(g['goal'])}" + (f" {state}" if state else ""), *([f"Plan: {g['plan']}"] if g.get("plan") else [])])
        blocks.append(_section("What was worked out for the whole of it", [_point_line(d) for d in g["worked_out"] if not d["parts"]]))
        for p in g["pieces"]:
            blocks.append([*_piece_lines(p), *_section("Worked out", [_point_line(d) for d in _of_piece(g, p, "worked_out")])])
        blocks.append(_section("Questions", [_question_line(q) for q in g["questions"]]))
    for o in data["other_work"]:
        blocks.append([f"{o['title']}: {STANDINGS[o['standing']]} (run {o['run']}).", *(_point_line(d) for d in o["worked_out"])])
    blocks.append(_section("Waiting for you", [f"- {w['title']} (run {w['run']})" for w in data["waiting"]]))
    if data["list_open"]:
        blocks.append([f"Open items on your list: {data['list_open']}."])
    return "\n\n".join("\n".join(b) for b in blocks if b) or "Nothing has been worked out yet."


def overview(api: Any, piece_name: str | None = None, full: bool = False) -> dict[str, Any]:
    """``baton overview [<piece>] [--full]`` (§13.1): ``text`` for the owner and the same content as data. Read-only."""
    data = collect(api)
    if piece_name:
        return piece(api, data, piece_name)
    return {**data, "text": full_text(data) if full else summary_text(data)}


# ---------------------------------------------------------------------------
# News: what changed since the owner last decided anything
# ---------------------------------------------------------------------------


def _last_decision(store: Any) -> str:
    """When the owner last decided anything in the project, or ``""``."""
    logs = [store.run(r).events() for r in store.run_ids()] + [store.project_log().events()]
    return max((e.ts for events in logs for e in events if e.type == "human_decision"), default="")


def news(api: Any, run_id: str | None = None) -> list[dict[str, Any]]:
    """Determinations added or changed since the owner's last recorded decision in the project: ``[{run, what, was?, about}]``,
    oldest first, of one run or all. Derived each time, so it can repeat across sessions and is never lost (criterion 11)."""
    from .questions import step_key

    store = api.project.store
    out: list[tuple[str, dict[str, Any]]] = []
    since: str | None = None
    for rid in [run_id] if run_id else store.run_ids():
        if not any(e.type == "result_submitted" and e.data.get("determinations") for e in store.run(rid).events()):
            continue
        try:
            ctx = api._ctx(rid)
        except EngineError:  # expected: an unreadable run; the board and `check` name it
            continue
        if ctx.log.state().state == "abandoned":
            continue
        since = _last_decision(store) if since is None else since
        events = ctx.log.events()
        before = {(step_key(ctx.recipe, ev.step_path), d["id"]): d["what"]
                  for ev in briefing.results(ctx.recipe, [e for e in events if e.ts <= since]) for d in ev.data.get("determinations") or []}
        for ev in briefing.results(ctx.recipe, events):
            if ev.ts <= since:
                continue
            names = briefing.part_labels(ctx, ev)
            for d in ev.data.get("determinations") or []:
                was = before.get((step_key(ctx.recipe, ev.step_path), d["id"]))
                if was != d["what"]:
                    out.append((ev.ts, {"run": rid, "what": d["what"], **({"was": was} if was else {}), "about": [names.get(a, a) for a in d.get("about") or []]}))
    return [n for _, n in sorted(out, key=lambda x: x[0])]
