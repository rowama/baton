"""The MCP server (§13.2): the Director API (§13.1) as MCP tools.

One tool per API call, with the CLI's names (``-`` becomes ``_``) and
arguments. Every call opens the project afresh and closes it, exactly like one
CLI invocation: the server holds no state, so stopping it loses nothing and
work it dispatched carries on under its supervisors (§8.7).

Results are the same JSON the CLI prints with ``--json`` (plus ``ok: true``).
A refusal is a tool error whose text is that JSON with ``ok: false``, ``error``,
``message`` and ``exit_code`` (the CLI's exit code: 1 problem, 3 lease held
elsewhere). ``needs_owner: true`` in a result is the CLI's exit code 4.

Transports:

* **stdio** (``baton mcp``): the harness starts it as a child process for its
  session and talks over stdin/stdout.
* **HTTP** (``baton mcp --http``): streamable HTTP for a Director without a
  shell, started and stopped by the owner in the foreground, never detached or
  restarted by Baton. It binds a loopback address only (no TLS yet: remote
  access goes through a TLS proxy or tunnel of the owner's choice) and requires
  ``Authorization: Bearer <token>``, the token coming from the machine-local
  ``~/.baton/mcp.yaml`` (``token: secret:<name>``, resolved like profile
  secrets, §6.1). Without a token it refuses to start.

The Director's identity is ``--director`` / ``BATON_DIRECTOR`` of the server
process (default ``<user>@<host>``), its harness ``BATON_HARNESS``.
"""

from __future__ import annotations

import hmac
import ipaddress
import json
from pathlib import Path
from typing import Any, Callable

from mcp.server.mcpserver import MCPServer
from mcp.server.mcpserver.exceptions import ToolError

from . import __version__, engine
from .packet import EngineError

INSTRUCTIONS = (
    "Baton's Director API. You coordinate: never do step work, never write packets, results or "
    "anything under .baton/, never answer subject or platform questions yourself (ask_sme). "
    "Record only the owner's actual words. Follow the baton-director skill and .baton/communication.md."
)


class Tools:
    """The tool functions, bound to one project root and Director identity."""

    def __init__(self, project: str | Path | None, director: str | None):
        self.project = project
        self.director = director

    def call(self, fn: Callable[[engine.Api], Any]) -> dict[str, Any]:
        from .cli import error_payload

        try:
            api = engine.Api.open(self.project, director_id=self.director)
        except Exception as e:  # noqa: BLE001 - mapped below
            self._raise(e, error_payload)
        try:
            out = fn(api)
        except Exception as e:  # noqa: BLE001
            self._raise(e, error_payload)
        finally:
            api.close()
        if isinstance(out, dict):
            return {"ok": True, **out}
        return {"ok": True, "result": out}

    @staticmethod
    def _raise(e: Exception, error_payload: Callable[[BaseException], Any]) -> None:
        mapped = error_payload(e)
        if mapped is None:
            raise e
        code, payload = mapped
        raise ToolError(json.dumps({"ok": False, "exit_code": code, **payload}, ensure_ascii=False, default=str)) from e


def build_server(project: str | Path | None = None, director: str | None = None) -> MCPServer:
    t = Tools(project, director)
    server = MCPServer(name="baton", version=__version__, instructions=INSTRUCTIONS, log_level="WARNING")

    def tool(fn: Callable[..., dict[str, Any]]) -> Callable[..., dict[str, Any]]:
        server.add_tool(fn, name=fn.__name__, description=(fn.__doc__ or "").strip())
        return fn

    # -- situation ---------------------------------------------------------

    @tool
    def detect() -> dict[str, Any]:
        """The project's situation, each active run's situation and machine readiness."""
        from .adopt import detect as run_detect
        from .locks import Director

        return t.call(lambda api: run_detect(t.project, director=Director.current(t.director)))

    @tool
    def doctor(profile: str | None = None, no_run: bool = False) -> dict[str, Any]:
        """Machine readiness: lockfile, worker profiles (env, executables, no-op runs unless no_run), uncovered steps."""
        return t.call(lambda api: api.doctor(profile, run_noop=not no_run))

    @tool
    def diag(since: str | None = None, code: str | None = None, run: str | None = None, records: bool = False, limit: int = 200) -> dict[str, Any]:
        """What Baton has been working around on this machine: counts per diagnostic code next to the usual rate, unusual first. since: a number of usage days or a YYYY-MM-DD date."""
        return t.call(lambda api: api.diag(since, code, run, records, limit))

    @tool
    def help(topic: str | None = None, search: str | None = None) -> dict[str, Any]:
        """Baton's own manual, read-only. No arguments: the topics. search: find topics by words. topic: one topic, or one section as topic#anchor. Answer questions about using or setting up Baton from this, never from memory."""
        return t.call(lambda api: api.help(topic, search))

    @tool
    def ui(idle_timeout: float | None = None, request: str | None = None) -> dict[str, Any]:
        """Start the optional local page (or find the running one) and return its link. Without request: the setup page (connect accounts, choose models) and requests_url, this project's open requests. With request: url is that request's page, where the owner answers and confirms it themselves. It closes itself when idle."""
        return t.call(lambda api: api.ui(True, idle_timeout, request))

    @tool
    def workers_status() -> dict[str, Any]:
        """This machine's workers: discovered harnesses, declared resources, generated profiles, setup state. Changes nothing."""
        return t.call(lambda api: api.workers_status())

    @tool
    def workers_setup(verify: list[str] | None = None) -> dict[str, Any]:
        """Generate profiles from what this machine has and the owner declared. verify: profiles to live-check ([] = all; costs quota)."""
        return t.call(lambda api: api.workers_setup(verify))

    @tool
    def workers_declare(name: str | None = None, provider: str | None = None, credential: str | None = None, base_url: str | None = None,
                        models: list[str] | None = None, capabilities: list[str] | None = None, note: str | None = None,
                        remove: bool = False, nothing_more: bool | None = None, profile: str | None = None,
                        likely: list[str] | None = None, absent: list[str] | None = None, search: str | None = None) -> dict[str, Any]:
        """Add, change or remove a worker resource (credential only as secret:<name>), or record that there is nothing more to add.
        Or, with profile (and nothing else): reset its capabilities to likely, or declare them absent, on the owner's instruction only.
        Or, with search (a LiteLLM search provider; credential, base_url for searxng, note or remove): the machine's web search service."""
        if search is not None:
            return t.call(lambda api: api.workers_declare(search=search, credential=credential, base_url=base_url, note=note, remove=remove))
        if profile is not None:
            return t.call(lambda api: api.workers_declare(profile=profile, likely=likely, absent=absent))
        return t.call(lambda api: api.workers_declare(name, provider=provider, credential=credential, base_url=base_url, models=models,
                                                      capabilities=capabilities, note=note, remove=remove, nothing_more=nothing_more))

    @tool
    def check(strict: bool = False) -> dict[str, Any]:
        """Repository consistency (hash chains, CAS, lockfile, secrets, drift); ok is false when any error is found."""
        from .check import check as run_check

        def body(api: engine.Api) -> dict[str, Any]:
            issues = run_check(api.project.root, strict=strict)
            return {"clean": not any(i.severity == "error" for i in issues), "issues": [i.model_dump() for i in issues]}

        return t.call(body)

    @tool
    def overview(piece: str | None = None, full: bool = False) -> dict[str, Any]:
        """The project's shape, from the record: a summary of at most 150 words in `text` (the goal, its pieces and where
        each stands, what is decided, only proposed, open, and waiting for the owner), one piece of work (piece: its name,
        id, <run>/<part> or run), or everything with the reasons (full). For "where are we?" and "what's the plan?"."""
        return t.call(lambda api: api.overview(piece, full=full))

    @tool
    def board(needs_me: bool = False) -> dict[str, Any]:
        """Every non-terminal run: position, running and queued work, owner decisions owed, lease holders, open incidents."""
        return t.call(lambda api: api.board(needs_me=needs_me))

    @tool
    def recipes() -> dict[str, Any]:
        """Vendored recipes."""
        return t.call(lambda api: api.recipes())

    @tool
    def plan(recipe: str, level: str | None = None, ratings: dict[str, str] | None = None) -> dict[str, Any]:
        """A vendored recipe's step and gate table: per level, or for a recipe with axes, per axis or for given ratings (every axis)."""
        return t.call(lambda api: {"plan": api.plan(recipe, level=level, ratings=ratings).model_dump(mode="json")})

    # -- runs ----------------------------------------------------------------

    @tool
    def start(recipe: str | None = None, inputs: dict[str, Any] | None = None, title: str | None = None,
              from_plan: str | None = None, bind: dict[str, list[str]] | None = None, note: str | None = None,
              workstream: str | None = None, list_as_accepted: bool = False) -> dict[str, Any]:
        """Start a run (a work item) of a vendored recipe with its run inputs, or a process plan's part as proposed (from_plan); claims its lease.
        bind maps a role the recipe declares to its project document paths, as the owner confirmed (note: their words).
        workstream: the body of work it belongs to (see workstreams; its recipe applies, so recipe may be omitted).
        inputs.backlog_items: the ids of the items of its own list the owner said this job takes on. list_as_accepted: the owner
        chose to start without their unconfirmed edit of one of those items."""
        return t.call(lambda api: api.start(recipe, inputs, title=title, from_plan=from_plan, bind=bind or None, note=note,
                                            workstream=workstream, list_as_accepted=list_as_accepted))

    @tool
    def status(run: str) -> dict[str, Any]:
        """Where a run is: ready and running steps, owner decisions owed, findings, drift, lease."""
        return t.call(lambda api: api.status(run))

    @tool
    def explain(run: str) -> dict[str, Any]:
        """Process facts only: done, current position, what remains at this level and what other levels would change."""
        return t.call(lambda api: api.explain(run))

    @tool
    def eligible(run: str, step: str) -> dict[str, Any]:
        """Workers that may do a step, in preference order, with every exclusion's reasons."""
        return t.call(lambda api: api.eligible(run, step))

    @tool
    def dispatch(run: str, step: str, worker: str, wait: bool = False) -> dict[str, Any]:
        """Build the step's packet and start the worker (one from `eligible`); returns once it started, or with wait when recorded."""
        return t.call(lambda api: api.dispatch(run, step, worker, wait=wait))

    @tool
    def retry(run: str, step: str, worker: str | None = None, guidance: str | None = None, wait: bool = False) -> dict[str, Any]:
        """A new attempt of a step whose previous attempt was not accepted; guidance is additive only."""
        return t.call(lambda api: api.retry(run, step, worker, guidance, wait=wait))

    @tool
    def cancel(run: str, step: str) -> dict[str, Any]:
        """Withdraw a dispatch queued for the working tree."""
        return t.call(lambda api: api.cancel(run, step))

    @tool
    def wait(run: str, dispatch: str | None = None, timeout: float | None = None) -> dict[str, Any]:
        """Block until dispatched work finishes and is recorded (dispatch: one dispatch id; default all of the run's)."""
        return t.call(lambda api: api.wait(run, dispatch, timeout))

    @tool
    def waits_check(run: str | None = None) -> dict[str, Any]:
        """Check each waiting step once (of one run, or every run) and return: met ones are taken in, expired ones go to the owner."""
        return t.call(lambda api: api.waits_check(run))

    @tool
    def waits_schedule(install: bool = False, remove: bool = False) -> dict[str, Any]:
        """The scheduler entry that would run waits_check regularly here; install or remove it only when the owner asked."""
        return t.call(lambda api: api.waits_schedule(install=install, remove=remove))

    @tool
    def wake_register(url: str, auth: str = "bearer", name: str | None = None) -> dict[str, Any]:
        """Register your own inbound wake address (one per Director). needs_owner: relay message after saying where the owner copies the key; never take the key yourself."""
        import os

        from . import wake

        return t.call(lambda api: wake.register(api.project.home, api.director.id, url, auth=auth, name=name,
                                                harness=os.environ.get("BATON_HARNESS")))

    @tool
    def wake_key(name: str, where: str | None = None) -> dict[str, Any]:
        """Open a system dialog on the screen of the computer running Baton for the owner to paste your wake address's key (the CLI's wake key --gui). Tell the owner first to look at that computer's screen. where: a few words on where they copy the key from. Only the outcome returns, never the key: stored, or cancelled/timed_out/unavailable with needs_owner and a message to relay."""
        from . import wake

        return t.call(lambda api: wake.key_by_dialog(api.project.home, name, where=where))

    @tool
    def wake_test(name: str) -> dict[str, Any]:
        """Send a test event with a one-time code to your wake address; when it wakes you, call wake_confirm with the code."""
        from . import wake
        from .supervisor import project_name

        return t.call(lambda api: wake.test(api.project.home, name, project_name=project_name(api.project)))

    @tool
    def wake_confirm(name: str, code: str) -> dict[str, Any]:
        """Prove your wake address with the code its latest test event carried; only then does it wake you."""
        from . import wake

        return t.call(lambda api: wake.confirm(api.project.home, name, code))

    @tool
    def wake_list() -> dict[str, Any]:
        """The wake addresses on this machine: name, Director, host (never the URL), state and last call."""
        from . import wake

        return t.call(lambda api: wake.list_endpoints(api.project.home))

    @tool
    def wake_remove(name: str) -> dict[str, Any]:
        """Remove a wake address and its stored key, when you deleted it on your side."""
        from . import wake

        return t.call(lambda api: wake.remove(api.project.home, name))

    @tool
    def submit(run: str, step: str, result: str | None = None) -> dict[str, Any]:
        """Hand in a manual or external worker's result directory (default: the attempt's result/); intake and gates run now."""
        return t.call(lambda api: api.submit(run, step, result))

    @tool
    def decide(run: str, ref: str, decision: str, note: str = "", path: str | None = None,
               answers: list[dict[str, Any]] | str | None = None, partial: bool = False, items: list[str] | None = None,
               rounds: int | None = None, harder: bool = False, requirements: list[str] | None = None, short: bool = False,
               without_answers: bool = False) -> dict[str, Any]:
        """Record the owner's decision verbatim (note = the owner's words). ref: a step awaiting the owner, an instance path,
        <step>#<finding>, skip:<seq>, publish:<step>.<artifact>, drift:<step>.<artifact> or lock:<step>#<gate>, or a step with open questions, a step not yet started or a loop
        instance (decision answer). answers: the owner's confirmed answers [{id, answer, owner_words}], or the path of a JSON file holding
        them: to a blocked step's questions (retry), a step's open questions or, each with ask (the question as the owner confirmed it), what no question
        asked, for a step not yet started (answer), or the open questions under ref with a
        retry or a reject; partial: a deliberately partial set of a blocked step's answers. items (select, a framing run's frame gate): the chosen part ids.
        requirements (select, when the breakdown read the project's list): the item ids the owner says are musts, only when they correct the reading shown.
        rounds (extend, at an instance's round limit): how many more rounds the owner allows; retry gives exactly one.
        harder (retry or extend, where the option offers it): the owner asked for more thinking on the tries this allows; never your own choice.
        An answer may carry confirmed, the owner's reply when you read it back; owner_words is what they said before that. short: the owner
        really did answer in three words or fewer. without_answers (select): the owner chose to go on without answers newer than the breakdown."""

        def body(api: Any) -> dict[str, Any]:
            parsed: Any = answers
            if isinstance(answers, str):
                try:
                    parsed = json.loads(Path(answers).read_text(encoding="utf-8-sig"))
                except (OSError, ValueError) as e:
                    raise EngineError("answers.unreadable", f"cannot read answers file {answers}: {e}") from e
            return api.decide(run, ref, decision, note, path=path, answers=parsed, partial=partial, items=items, rounds=rounds, harder=harder,
                              requirements=requirements, short=short, without_answers=without_answers)

        return t.call(body)

    @tool
    def interactions(run: str | None = None) -> dict[str, Any]:
        """The open requests for the owner (baton-interaction/1 summaries), of one run or of every active run."""
        return t.call(lambda api: api.interactions(run))

    @tool
    def interaction(request: str, item: str | None = None) -> dict[str, Any]:
        """One open request in full: message, context, choices with their effects, and any fields a choice or a person's
        step needs; with item, one context item's material (text inline, or the file's path)."""
        return t.call(lambda api: api.interaction(request, item))

    @tool
    def answer(request: str, choice: str | None = None, note: str = "", values: dict[str, Any] | None = None,
               words: dict[str, str] | None = None, partial: bool = False, via: str | None = None,
               artifacts: dict[str, str] | None = None, draft: bool = False, clear: list[str] | None = None,
               harder: bool = False, confirmed: dict[str, str] | None = None, short: bool = False) -> dict[str, Any]:
        """Answer an open request after the owner confirmed it (note = the owner's words): the choice (none for a
        person's step), the values its fields take, the owner's words per field (words), a person's step's files as
        {name: path} (artifacts), and the renderer used (via; default conversation). Recorded as decide or submit would
        record it; a stale request (answered, or changed since) is refused. With draft, the confirmed values are kept on the
        request without deciding it (clear names fields to take out); interaction returns them as draft.
        harder: the owner asked for more thinking, with a choice that offers it. words holds what the owner said; confirmed,
        per field, their reply when you read it back. short: they really did answer in three words or fewer."""
        ans: dict[str, Any] = {**({"choice": choice} if choice is not None else {}), **({"values": values} if values else {}),
                               **({"words": words} if words else {}), **({"partial": True} if partial else {}),
                               **({"artifacts": artifacts} if artifacts else {}), **({"harder": True} if harder else {}),
                               **({"confirmed": confirmed} if confirmed else {}), **({"short": True} if short else {})}
        if draft:  # keep the confirmed answers without deciding (Decision 0198, item 4)
            return t.call(lambda api: api.draft(request, ans, note, via=via, clear=clear))
        return t.call(lambda api: api.answer(request, ans, note, via=via))

    @tool
    def discuss(request: str, words: str, question: str | None = None) -> dict[str, Any]:
        """Call this when the owner discusses, questions or objects to a request instead of answering it (words = what they
        said, verbatim; question: which of its questions). Returns the briefing, the question in full, what was worked out
        about the same pieces and why, what a condition ("if ...") would turn on and where each point stands, and which
        expert to ask for the rest. It records that the question was unclear; the request stays open."""
        return t.call(lambda api: api.discuss(request, words, question))

    @tool
    def waive(run: str, step: str, gate: str, reason: str, occurrence: int | None = None) -> dict[str, Any]:
        """Waive one gate occurrence; reason is the owner's decision, verbatim (only with the owner's approval).
        For a program verdict, occurrence is the held verdict's sequence (verdict_seq)."""
        return t.call(lambda api: api.waive(run, step, gate, reason, occurrence))

    @tool
    def disposition(run: str, step: str, finding: str, value: str, evidence: str | None = None) -> dict[str, Any]:
        """Record a finding's disposition (fixed | rejected | accepted-risk) with its evidence."""
        return t.call(lambda api: api.disposition(run, step, finding, value, evidence))

    @tool
    def restart_review(run: str, step: str, cause: str, note: str) -> dict[str, Any]:
        """Start the review of a step over, as a full first review, when the owner asks. cause: work_changed (the owner wants
        the work itself changed) | process_fault (Baton or the recipe caused the trouble: what the review missed is not
        counted). note is the owner's words. It adds no round to a limit."""
        return t.call(lambda api: api.restart_review(run, step, cause, note))

    @tool
    def revise(run: str, step: str, reason: str) -> dict[str, Any]:
        """Correct an earlier step of this run (only with the owner's approval): new attempt, dependents become stale."""
        return t.call(lambda api: api.revise(run, step, reason))

    @tool
    def retriage(run: str, reason: str, axes: list[str] | None = None) -> dict[str, Any]:
        """Rerun triage (reassessing the named axes, if any); the new ratings wait on the owner and apply only to work not yet started."""
        return t.call(lambda api: api.retriage(run, reason, axes))

    @tool
    def ingest_revision(run: str, step: str, artifact: str, note: str, feed: str = "revision_inputs") -> dict[str, Any]:
        """Accept an edited published file as a human revision; note is the owner's words."""
        return t.call(lambda api: api.ingest_revision(run, step, artifact, note, feed=feed))

    @tool
    def abandon(run: str, reason: str) -> dict[str, Any]:
        """Abandon a run."""
        return t.call(lambda api: api.abandon(run, reason))

    @tool
    def release_lease(run: str, role: str, note: str) -> dict[str, Any]:
        """Release a run's lease on a standing record (serialize); note is the owner's words."""
        return t.call(lambda api: api.release_lease(run, role, note))

    # -- continuity and records -------------------------------------------------

    @tool
    def resume(run: str) -> dict[str, Any]:
        """Verify a run, rebuild its cache, reconcile in-flight work and claim its lease."""
        return t.call(lambda api: api.resume(run))

    @tool
    def lease(run: str, action: str, reason: str | None = None) -> dict[str, Any]:
        """Claim, release or take over (only with the owner's approval; reason required) a run's lease."""
        return t.call(lambda api: api.lease(run, action.replace("-", "_"), reason))

    @tool
    def record(run: str, step: str) -> dict[str, Any]:
        """A step's record (markdown)."""
        return t.call(lambda api: {"record": api.record(run, step)})

    @tool
    def summary(run: str) -> dict[str, Any]:
        """The run summary (markdown)."""
        return t.call(lambda api: {"summary": api.summary(run)})

    @tool
    def trace(run: str, limit: int = 20) -> dict[str, Any]:
        """The run's recent events, one line each (limit 0: all)."""
        return t.call(lambda api: {"events": api.trace(run, limit or None)})

    # -- experts, platform, feedback -------------------------------------------------

    @tool
    def ask_sme(subject: str, question: str, refs: list[str] | None = None, run: str | None = None, mode: str = "relay",
                worker: str | None = None, contact: str | None = None, wait: bool = False, timeout: float | None = None) -> dict[str, Any]:
        """Consult an expert by subject (project | platform | process | spec); choose refs by name; the runtime assembles the packet."""
        return t.call(lambda api: api.ask_sme(subject, question, refs or [], run_id=run, mode=mode, worker=worker, contact=contact,
                                              wait=wait, timeout=timeout))

    @tool
    def sme_followup(consultation: str, question: str | None = None, refs: list[str] | None = None, attach: list[str] | None = None,
                     worker: str | None = None, wait: bool = False, timeout: float | None = None) -> dict[str, Any]:
        """The next turn of a consultation: a question, more refs, or files the owner supplies."""
        return t.call(lambda api: api.sme_followup(consultation, question, refs or [], attach or [], worker=worker, wait=wait, timeout=timeout))

    @tool
    def sme(consultation: str, wait: bool = False, timeout: float | None = None) -> dict[str, Any]:
        """A consultation: its turns, the expert's answers and artifacts, and what it waits for."""
        return t.call(lambda api: api.sme_status(consultation, wait=wait, timeout=timeout))

    @tool
    def sme_handoff(consultation: str) -> dict[str, Any]:
        """The runtime-made copy-and-paste prompt to continue with the expert directly (give it to the owner unchanged)."""
        return t.call(lambda api: api.sme_handoff(consultation))

    @tool
    def sme_eligible(subject: str, run: str | None = None) -> dict[str, Any]:
        """Profiles that may answer as this subject's expert, in order."""
        return t.call(lambda api: api.sme_eligible(subject, run))

    @tool
    def promote_sme(consultation: str, target: str, note: str, text: str | None = None, turn: int | None = None,
                    artifact: str | None = None, from_artifact: str | None = None, feed: str = "revision_inputs") -> dict[str, Any]:
        """Bring an expert's answer into the work (decision | fact | lesson | proposal | revision); note is the owner's agreement."""
        return t.call(lambda api: api.promote_sme(consultation, target, note, text=text, turn=turn, artifact=artifact,
                                                  from_artifact=from_artifact, feed=feed))

    @tool
    def platform_fact(text: str, source: str = "owner") -> dict[str, Any]:
        """Record a durable platform fact."""
        return t.call(lambda api: api.platform_fact(text, source))

    @tool
    def platform_incident(action: str = "list", incident: str | None = None, fix: str | None = None) -> dict[str, Any]:
        """Platform incidents: list, show, or resolve with the fix (readies the escalated step once)."""
        return t.call(lambda api: api.platform_incident(action, incident, fix))

    @tool
    def backlog(list_id: str = "project") -> dict[str, Any]:
        """The project's list of ideas and requirements as accepted, the owner's own edits not confirmed yet, and items still waiting to be written. Never rank it or recommend an order."""
        return t.call(lambda api: api.backlog(list_id))

    @tool
    def backlog_add(text: str | None = None, list_id: str = "project", kind: str | None = None, about: str | None = None,
                    from_file: str | None = None, accept_edits: str | None = None, source: str | None = None,
                    confirmed: str | None = None, detail_of: str | None = None) -> dict[str, Any]:
        """Add what the owner asked to have remembered, in their exact words, no confirm-back; the first item creates the list. from_file: a CSV or text file of items, or an old notes.md. kind: requirement, only when the owner said so. accept_edits: the owner's yes to their own unconfirmed edits. held: recorded, and written once the file is free.
        source: talk, when the wording is yours and not theirs; then confirmed, their yes to it, is required. detail_of: the id of the item this one says more about."""
        return t.call(lambda api: api.backlog_add(text, list_id, kind=kind, about=about, from_file=from_file, accept_edits=accept_edits,
                                                  source=source, confirmed=confirmed, detail_of=detail_of))

    @tool
    def backlog_close(item: str, status: str, note: str, list_id: str = "project", accept_edits: str | None = None) -> dict[str, Any]:
        """Mark an item done or dropped, as the owner said; note is their reason, in their words."""
        return t.call(lambda api: api.backlog_close(item, status, note, list_id, accept_edits=accept_edits))

    @tool
    def backlog_mark(items: list[str], requirement: bool, note: str, list_id: str = "project", accept_edits: str | None = None,
                     finished: str | None = None) -> dict[str, Any]:
        """Mark items as requirements, or as not, as the owner said; note is their words. Never ask them to classify an item.
        finished: reopen or leave, the owner's answer when this changes an item an earlier job finished."""
        return t.call(lambda api: api.backlog_mark(items, requirement, note, list_id, accept_edits=accept_edits, finished=finished))

    @tool
    def backlog_accept(note: str, list_id: str = "project", finished: str | None = None) -> dict[str, Any]:
        """Accept the owner's own edits of the list, after you said what changed and they confirmed; note is their words.
        finished: reopen or leave, the owner's answer when an edit changes an item an earlier job finished."""
        return t.call(lambda api: api.backlog_accept(note, list_id, finished=finished))

    @tool
    def backlog_move(items: list[str], to: str, note: str, keep_open: bool = False, accept_edits: str | None = None) -> dict[str, Any]:
        """Move items of the project's list to a body of work's own list (to: its id), as the owner said; note is their words.
        keep_open: a requirement that applies to more than one body of work, which also stays open on the project's list."""
        return t.call(lambda api: api.backlog_move(items, to, note, keep_open=keep_open, accept_edits=accept_edits))

    @tool
    def backlog_decline(note: str, list_id: str = "project", old_notes: bool = False) -> dict[str, Any]:
        """Record that the owner does not want the list you offered (old_notes: not to bring an old notes file in), so it is not offered again."""
        return t.call(lambda api: api.backlog_decline(note, list_id, old_notes=old_notes))

    @tool
    def backlog_talk(answer: str, note: str) -> dict[str, Any]:
        """Record the owner's answer (yes or no) to talking their ideas through before you work out the pieces of work; note is their words.
        A yes returns the guide to that conversation: follow it. Offer once (`backlog` shows talk once answered); they may ask at any time."""
        return t.call(lambda api: api.backlog_talk(answer, note))

    @tool
    def bind(run: str, role: str, paths: list[str], note: str) -> dict[str, Any]:
        """Bind a role of the run's recipe to project documents (paths as `documents` lists them), as the owner
        confirmed; note is the owner's words."""
        return t.call(lambda api: api.bind(run, role, paths, note))

    @tool
    def documents() -> dict[str, Any]:
        """The project's documents (deliverables accepted steps published, and files the owner attested), each
        with its accepted version and whether the file was edited or deleted since."""
        return t.call(lambda api: api.documents())

    @tool
    def obligations(recipe: str | None = None, workstream: str | None = None, source: str | None = None) -> dict[str, Any]:
        """What a recipe version (id@version, or a package path as source) changes for the records each body of work
        keeps, hands on and reads, who reads them, and which jobs on older versions still write them. Read-only: show
        it to the owner before vendoring or changing a body of work's recipe."""
        return t.call(lambda api: api.obligations(recipe, workstream, source))

    @tool
    def bundles() -> dict[str, Any]:
        """The project's bundles (sets of files accepted together): each one's steward, versions, accepted tree and
        commit, and whether its directory still holds that version."""
        return t.call(lambda api: api.bundles())

    @tool
    def grant(bundle: str, action: str, note: str, stopped: bool = False) -> dict[str, Any]:
        """The owner's choice about a bundle's write grant: resume, recover (keep its edits under a recovery ref) or
        revoke (only when the writer has exited, or the owner confirms it stopped: stopped=true). Owner-approved."""
        return t.call(lambda api: api.grant(bundle, action, note, stopped=stopped))

    @tool
    def recovery(ref: str, action: str, note: str) -> dict[str, Any]:
        """Dispose of recovered edits to a bundle: discard, or restore them for the steward's next grant. Owner-approved."""
        return t.call(lambda api: api.recovery(ref, action, note))

    @tool
    def handover(bundle: str, to: str, note: str) -> dict[str, Any]:
        """Hand a bundle's stewardship to another workstream, with the owner's words (owner-approved). Refused while a
        run holds its write grant; afterwards the previous steward's runs cannot write it."""
        return t.call(lambda api: api.handover(bundle, to, note))

    @tool
    def attest(path: str, note: str) -> dict[str, Any]:
        """Record the owner's attestation of a project file (note = their words) so processes can build on it."""
        return t.call(lambda api: api.attest(path, note))

    @tool
    def guides() -> dict[str, Any]:
        """The guidance documents a quick run may follow: the project's own and the shipped ones."""
        return t.call(lambda api: api.guides())

    @tool
    def guides_copy(guide_id: str, note: str) -> dict[str, Any]:
        """Copy a shipped guide into the project's guides/ as the owner attested it (note = their words)."""
        return t.call(lambda api: api.guides_copy(guide_id, note))

    @tool
    def feedback(kind: str, text: str, run: str | None = None, step: str | None = None, gate: str | None = None,
                 informed_owner: bool = False, fix_in: str | None = None, evidence: list[str] | None = None,
                 owner_words: str | None = None, director_harness: str | None = None, director_model: str | None = None,
                 clarified_before: str | None = None, clarified_after: str | None = None, owner_reply: str | None = None,
                 report: str | None = None) -> dict[str, Any]:
        """Record process feedback, a case (friction | skipped_step | waste | confusing | baton_problem); fix_in:
        local_wording | local_preference | local_settings | recipe_shape | upstream; owner_words verbatim."""
        return t.call(lambda api: api.feedback(
            kind, text, run, step, gate, informed_owner, fix_in=fix_in, evidence=evidence, owner_words=owner_words,
            director_harness=director_harness, director_model=director_model, clarified_before=clarified_before,
            clarified_after=clarified_after, owner_reply=owner_reply, report=report))

    @tool
    def report(run: str, step: str | None = None, case: int | None = None, title: str | None = None) -> dict[str, Any]:
        """Write a repro bundle for a Baton problem in a run under .baton/reports/ (records nothing): a report.md to
        complete and the redacted evidence."""
        return t.call(lambda api: api.report(run, step, case, title))

    # -- adoption, setup, permissions -------------------------------------------------

    @tool
    def adopt(recipe: str | None = None, crosswalk: str | None = None, scope: list[str] | None = None) -> dict[str, Any]:
        """Adopt this project with a vendored recipe: start the adoption run, or show the active one. With no recipe,
        nothing starts: the result is state `recipe_needed` and the steps to find or build one."""
        return t.call(lambda api: api.adopt(recipe, crosswalk=crosswalk, scope=scope or None))

    @tool
    def frame(note: str = "", list_as_accepted: bool = False) -> dict[str, Any]:
        """Frame the owner's goal (note = their words, verbatim) into pieces of work they choose from: start the
        framing run, or show the one awaiting its decision. list_as_accepted: the owner chose to go on without their
        unconfirmed edits of the project's list, or items still waiting to be written to it."""
        return t.call(lambda api: api.frame(note, list_as_accepted=list_as_accepted))

    @tool
    def establish_baseline(adoption: str, note: str) -> dict[str, Any]:
        """Apply the reviewed baseline proposal: the owner's one adoption decision, in their words."""
        return t.call(lambda api: api.establish_baseline(adoption, note))

    @tool
    def vendor(recipe_dir: str, approved: bool = False, note: str | None = None) -> dict[str, Any]:
        """Vendor a recipe package directory (or a shipped recipe by id, with the owner's words in note) into .baton/recipes/
        and pin it; changed or reused step ids → needs_owner."""
        return t.call(lambda api: api.vendor(recipe_dir, approved=approved, note=note))

    @tool
    def upgrade(to: str | None = None) -> dict[str, Any]:
        """Pin this runtime's version in baton.lock and re-vendor the skills (another version: run the CLI launcher)."""
        return t.call(lambda api: api.upgrade(to))

    @tool
    def migrate(dry_run: bool = False) -> dict[str, Any]:
        """Bring stored files below the readable format window to the current formats; dry_run changes nothing."""
        return t.call(lambda api: api.migrate(dry_run=dry_run))

    @tool
    def push(approved: bool = False, note: str | None = None) -> dict[str, Any]:
        """Push the current branch under permissions.push; ask → needs_owner: repeat with approved and the owner's words."""
        return t.call(lambda api: api.push(approved=approved, note=note))

    @tool
    def policy() -> dict[str, Any]:
        """The project policy in force (rating floors, governing recipes, permissions), each rule with the decision that
        last changed it; `unconfirmed` when project.yaml was edited by hand or never recorded: ask the owner."""
        return t.call(lambda api: api.policy())

    @tool
    def policy_set(note: str, floors: dict[str, dict[str, str | None]] | None = None, governing: dict[str, str | None] | None = None,
                   permissions: dict[str, str] | None = None, person_steps: str | None = None) -> dict[str, Any]:
        """Change the policy (note = the owner's words). floors {recipe or "*": {axis: value, or null to remove}};
        governing {kind of work: recipe, or null}; permissions {"push.other" | "tag" | ...: allow | ask | deny};
        person_steps: who does the steps for a person, "owner" or the name of the person who will."""
        return t.call(lambda api: api.policy_set(note, floors=floors, governing=governing, permissions=permissions,
                                                 person_steps=person_steps))

    @tool
    def policy_confirm(note: str) -> dict[str, Any]:
        """Record project.yaml's policy, edited by hand or never recorded, as the owner's decision (note = their words)."""
        return t.call(lambda api: api.policy_confirm(note))

    @tool
    def workstreams() -> dict[str, Any]:
        """The project's bodies of work (workstreams): each one's name in the owner's terms, recipe, the optional records it
        keeps, its standing bindings and paths, and the decision that last changed it. Never say "workstream" to the owner."""
        return t.call(lambda api: api.workstreams())

    @tool
    def workstream_set(workstream: str, note: str, name: str | None = None, recipe: str | None = None,
                       records_on: list[str] | None = None, records_off: list[str] | None = None,
                       bind: dict[str, dict[str, Any] | None] | None = None, paths: dict[str, str | None] | None = None,
                       remove: bool = False, from_run: str | None = None, approved: bool = False) -> dict[str, Any]:
        """Create or change one workstream (note = the owner's words, after confirming the change back to them). bind {role:
        {documents: [paths]} | {from: "<workstream>.<role>"} | null}; paths {key: value | null}. Applies from its next job.
        from_run names the work a run belongs to (its earlier jobs join the new workstream). A new recipe version that
        changes its records returns needs_owner with the obligations report: show it, then repeat with approved=true."""
        return t.call(lambda api: api.workstream_set(workstream, note, name=name, recipe=recipe, records_on=records_on,
                                                     records_off=records_off, bind=bind, paths=paths, remove=remove,
                                                     from_run=from_run, approved=approved))

    @tool
    def workstream_confirm(note: str, approved: bool = False) -> dict[str, Any]:
        """Record project.yaml's workstreams, edited by hand, as the owner's decision (note = their words). A hand edit
        that adopts a recipe version changing their records returns needs_owner with the report, as workstream_set does."""
        return t.call(lambda api: api.workstream_confirm(note, approved=approved))

    @tool
    def permission(action: str, detail: str | None = None, approved: bool = False, note: str | None = None) -> dict[str, Any]:
        """Check and record an action taken outside the runtime (tag | merge | deploy | force_push): allow, ask or deny."""
        return t.call(lambda api: api.permission(action.replace("-", "_"), detail, approved=approved, note=note))

    return server


def serve_stdio(project: str | Path | None = None, director: str | None = None) -> None:
    build_server(project, director).run("stdio")


# ---------------------------------------------------------------------------
# HTTP (owner-started, loopback only, bearer token)
# ---------------------------------------------------------------------------


def http_token(home: str | Path | None = None) -> str:
    """The bearer token from ``~/.baton/mcp.yaml`` (``token: secret:<name>``). Raises EngineError when absent."""
    from .data import YamlError, load_yaml
    from .profiles import SetupError, resolve_secret
    from .project import machine_home

    path = Path(home) if home else machine_home()
    cfg_file = path / "mcp.yaml"
    if not cfg_file.is_file():
        raise EngineError("configuration.mcp_token", f"MCP over HTTP needs a bearer token: write {cfg_file} with `token: secret:<name>` "
                                                     "and store the secret (BATON_SECRET_<NAME>, the keyring or ~/.baton/secrets/<name>)")
    try:
        cfg = load_yaml(cfg_file) or {}
    except YamlError as e:
        raise EngineError("configuration.mcp_token", f"{cfg_file}: {e}") from e
    ref = cfg.get("token") if isinstance(cfg, dict) else None
    if not isinstance(ref, str) or not ref.startswith("secret:") or len(ref) <= len("secret:"):
        raise EngineError("configuration.mcp_token", f"{cfg_file}: `token` must be a secret reference, `secret:<name>`")
    try:
        token = resolve_secret(ref[len("secret:"):], home=path)
    except SetupError as e:
        raise EngineError("configuration.mcp_token", str(e)) from e
    if len(token) < 16:
        raise EngineError("configuration.mcp_token", "the MCP bearer token must be at least 16 characters")
    return token


def check_loopback(host: str) -> None:
    if host == "localhost":
        return
    try:
        if ipaddress.ip_address(host).is_loopback:
            return
    except ValueError:  # expected: not an IP address, so not loopback: refused just below
        pass
    raise EngineError("mcp.not_loopback", f"--host {host} is not a loopback address; without TLS the bearer token would cross the network "
                                          "in the clear. Bind 127.0.0.1 and reach it through a TLS proxy or tunnel")


class BearerAuth:
    """ASGI middleware: every HTTP request must carry ``Authorization: Bearer <token>``."""

    def __init__(self, app: Any, token: str):
        self.app = app
        self.token = token.encode("utf-8")

    async def __call__(self, scope: dict[str, Any], receive: Any, send: Any) -> None:
        if scope["type"] == "http":
            headers = dict(scope.get("headers") or [])
            got = headers.get(b"authorization", b"")
            ok = got.startswith(b"Bearer ") and hmac.compare_digest(got[len(b"Bearer "):].strip(), self.token)
            if not ok:
                body = json.dumps({"error": "unauthorized", "message": "a valid bearer token is required"}).encode("utf-8")
                await send({"type": "http.response.start", "status": 401,
                            "headers": [(b"content-type", b"application/json"), (b"www-authenticate", b"Bearer")]})
                await send({"type": "http.response.body", "body": body})
                return
        await self.app(scope, receive, send)


def http_app(project: str | Path | None, director: str | None, token: str, host: str = "127.0.0.1") -> Any:
    check_loopback(host)
    return BearerAuth(build_server(project, director).streamable_http_app(host=host), token)


def serve_http(project: str | Path | None = None, director: str | None = None, *, host: str = "127.0.0.1", port: int = 8765) -> None:
    import uvicorn

    check_loopback(host)
    app = http_app(project, director, http_token(), host)
    uvicorn.run(app, host=host, port=port, log_level="warning")
