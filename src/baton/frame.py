"""Framing new work (§11.6): an owner's goal becomes work items they choose from.

The selection is not framing's alone (Decision 0152): any recipe step that declares
``proposes_runs`` (output ``baton-proposals/1``) gets the same implicit ``select`` gate,
starts, gaps, process plan and ``start --from-plan``. Framing is its first user; the
events keep framing's names (``framing_selected``, ``framing_started_later``,
``run_started.framing``) and mean "a proposing step's selection".

A **framing run** is a run of the built-in recipe ``baton-frame@1``. Its one step,
``frame``, proposes ``parts`` (``baton-frame/1``); once its declared gates pass, an
implicit human gate ``select`` waits on the owner. ``decide <run> frame select
--items <ids> --note "<words>"`` records the decision, starts one run per selected
part with its proposed recipe and inputs (``run_started.framing {run, part}``),
and records ``framing_selected``; the framing run then completes. A part whose
recipe is shipped with the runtime but not vendored here has it vendored on
selection: the owner's selection is the approval (a shipped recipe is as trusted
as the runtime). A proposal that cannot start is a gap, never a run.
"""

from __future__ import annotations

from typing import Any

from jsonschema import Draft202012Validator

from . import diag, tailoring
from .packet import EngineError
from .models import role_listing as _role_listing

FRAME_RECIPE = "baton-frame@7"  # new framing runs; a run started on an earlier version keeps it
FRAME_STEP = "frame"
SELECT_GATE = "select"
FRAME_DECISIONS = ("select", "reject")
FIT_CHECK = "fit-check"
FRAME_ID = "baton-frame"
PROPOSALS_REF = "baton:proposals"
#: Built-in recipes that predate ``proposes_runs``, with their proposing step (a pinned run's recipe hash cannot change).
LEGACY_PROPOSING: dict[str, str] = {"baton-frame@1": FRAME_STEP}


def is_framing(events: list[Any]) -> bool:
    """A run ``baton frame`` started (``work_item.kind: framing``)."""
    return bool(events) and events[0].type == "run_started" and events[0].data.get("kind") == "framing"


def proposing_step(loaded: Any) -> str | None:
    """The id of the recipe's step that proposes runs (§5.1; Decision 0152), or ``None``."""
    r = loaded.recipe
    for s in r.steps:
        if not s.is_group and s.proposes_runs:
            return s.id
    return LEGACY_PROPOSING.get(r.ref)


def proposer(ctx: Any) -> str | None:
    """The proposing step of the run's recipe, or ``None``."""
    return proposing_step(ctx.recipe)


def selected(events: list[Any]) -> bool:
    return any(e.type == "framing_selected" for e in events)


def awaiting_selection(ctx: Any, events: list[Any]) -> bool:
    """Whether a run with a proposing step still waits for the owner's selection to be applied (it completes only then)."""
    step = proposer(ctx)
    if step is None or selected(events):
        return False
    return ctx.log.state().step(step).state != "skipped"


def proposal_errors(out: Any) -> list[str]:
    """Where a proposing step's output does not fit ``baton-proposals/1``; empty when it fits."""
    from .versions import proposals_json_schema

    v = Draft202012Validator(proposals_json_schema(), format_checker=Draft202012Validator.FORMAT_CHECKER)
    errors = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in v.iter_errors(out)]
    ids = [p.get("id") for p in (out.get("parts") or []) if isinstance(p, dict)] if isinstance(out, dict) else []
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        errors.append(f"parts: ids are repeated: {', '.join(map(str, dupes))}")
    return errors


# ---------------------------------------------------------------------------
# Run inputs
# ---------------------------------------------------------------------------


def _summary(loaded: Any, vendored: bool, with_scope: bool = False, with_axes: bool = True, mark_retired: bool = False,
             with_outputs: bool = False) -> dict[str, Any]:
    r = loaded.recipe
    schema = loaded.schemas[r.run_inputs.schema_] if r.run_inputs is not None else None
    out = {
        "id": r.id, "version": r.version, "description": r.description or "",
        "levels": list(r.complexity.levels) if r.complexity and r.complexity.levels else [], "run_inputs": schema, "vendored": vendored,
    }
    if with_axes and tailoring.is_multi(r.complexity):  # a recipe that rates work on axes (§5.5)
        from .adopt import axes_summary

        out["axes"] = axes_summary(r.complexity)
    if with_scope:  # the `catalog.summaries` input (§5.2) also carries what the recipe covers (§5.1)
        out["scope"] = r.scope.model_dump(mode="json") if r.scope is not None else None
        if mark_retired and r.retired is not None:  # never proposed: its replacement is (§5.3; Decision 0173)
            out["retired"] = {"replaced_by": r.retired.replaced_by, "note": f"Retired: propose {r.retired.replaced_by} instead."}
        if r.project_inputs:  # and the project documents it can build on, by role (Decisions 0142, 0148)
            out["project_inputs"] = [_role_listing(p) for p in r.project_inputs]
        if with_outputs and r.continuity is not None:  # what it hands on (§5.2; Decision 0195)
            out["continuity"] = r.continuity
        if with_outputs and r.project_outputs:
            out["project_outputs"] = [
                {"role": o.role, "description": o.description, **({"media_type": o.media_type} if o.media_type else {}),
                 "standing": r.is_standing(o), **({"format": o.format} if o.format is not None else {})}
                for o in r.project_outputs
            ]
    return out


def recipe_listing(project: Any, with_scope: bool = False, governing: list[dict[str, str]] | None = None,
                   with_axes: bool = True, retired: str = "mark", with_outputs: bool = False) -> list[dict[str, Any]]:
    """Every recipe a part may propose: each vendored recipe (its newest version), then each shipped one not vendored.

    Also the ``catalog.summaries`` input of an ordinary step (§5.2; Decision 0106), which adds each recipe's ``scope``,
    and ``governs`` (the kinds of work the project policy's ``governing`` gives it, §13.7) for a recipe that has some.
    ``with_axes=False`` leaves out a recipe's ``axes``, for ``baton-frame@1``, whose published schema predates them.
    ``retired``: ``omit`` leaves retired recipes out (framing's listing, whose published schemas have no place for the
    mark, and which must not propose them); ``mark`` keeps them with ``retired {replaced_by, note}`` (``catalog.summaries``).
    ``with_outputs`` adds ``continuity`` and ``project_outputs`` (``catalog.summaries`` only: ``baton-frame@2``'s published
    listing schema has no place for them; Decision 0196).
    """
    from .project import catalog

    from .packet import EngineError

    out: dict[str, dict[str, Any]] = {}
    try:
        vendored = project.vendored()
    except EngineError as e:  # a bare store with no lockfile (a test or an unadopted directory) vendors nothing
        if e.code != "project.no_lock":
            raise
        vendored = []
    for ref in vendored:
        loaded = project.recipe(ref)
        prev = out.get(loaded.recipe.id)
        if prev is None or loaded.recipe.version > prev["version"]:
            out[loaded.recipe.id] = _summary(loaded, True, with_scope, with_axes, retired == "mark", with_outputs)
    shipped = catalog()
    for rid, loaded in shipped.items():
        if rid not in out:
            out[rid] = _summary(loaded, False, with_scope, with_axes, retired == "mark", with_outputs)
    from .project import retirement

    for rid in list(out):
        ret = retirement(project, rid, shipped)  # the newest known version decides: the catalog may retire an earlier vendored one
        if ret is None:
            continue
        if retired == "omit":
            del out[rid]
        else:
            out[rid]["retired"] = {"replaced_by": ret["replaced_by"], "note": f"Retired: propose {ret['replaced_by']} instead."}
    for g in governing or []:
        if g["recipe"] in out:
            out[g["recipe"]].setdefault("governs", []).append(g["work"])
    return [out[k] for k in sorted(out)]


def rubric(project: Any) -> str | None:
    """fit-check's rubric: from the vendored fit-check (newest version), else the shipped one."""
    from .project import catalog

    for ref in reversed(project.vendored()):
        if ref.split("@", 1)[0] == FIT_CHECK:
            p = project.recipe(ref).root / "static" / "rubric.md"
            if p.is_file():
                return p.read_text(encoding="utf-8-sig")
    shipped = catalog().get(FIT_CHECK)
    if shipped is not None and (shipped.root / "static" / "rubric.md").is_file():
        return (shipped.root / "static" / "rubric.md").read_text(encoding="utf-8-sig")
    return None


def document_listing(project: Any) -> list[dict[str, Any]]:
    """The project documents a proposal may bind (§8.6): path, kind, media type and state, never contents. Deleted ones are left out."""
    from .documents import list_documents

    return [{k: d.get(k) for k in ("path", "kind", "media_type", "state")} for d in list_documents(project.store) if d["state"] != "deleted"]


def workstream_listing(project: Any) -> list[dict[str, Any]]:
    """The project's named bodies of work a part may belong to (§11.6; Decision 0208): id, name, recipe, the optional
    records each keeps and its derived summary. Empty when there are none (then framing's inputs leave them out)."""
    from . import workstreams

    in_force = project.workstream_state().in_force
    if not in_force:
        return []
    described = workstreams.describe(in_force, project.recipe)
    return [{"id": wid, "name": w["name"], "recipe": w["recipe"], "records": list(w["records"]),
             **({"summary": described[wid]["summary"]} if wid in described else {})} for wid, w in in_force.items()]


def idea_listing(project: Any) -> list[dict[str, Any]]:
    """The open items of the project's list, as accepted now (§10.4; Decision 0249): id, words, kind, about, comment."""
    from . import backlog

    table = backlog.accepted_table(project.store, backlog.path_of(project))
    rows = [table.describe(r) for r in table.items()] if table else []
    return [{k: r[k] for k in ("id", "item", "kind", "about", "comment") if r.get(k)} for r in rows if r["status"] == "open"]


def inputs_for(project: Any, words: str, ref: str | None = None) -> dict[str, Any]:
    """A framing run's inputs: the owner's words, every recipe and fit-check's rubric; for ``baton-frame@2`` (the default)
    each recipe also carries its scope and roles, and the project's documents are listed. ``@5`` adds the open items of the
    project's list, when it has any."""
    title = " ".join(words.split())
    version = int((ref or FRAME_RECIPE).split("@")[1])
    v2, v3 = version >= 2, version >= 3
    out: dict[str, Any] = {
        "title": "Frame: " + (title if len(title) <= 60 else title[:57].rstrip() + "..."),
        "words": words, "recipes": recipe_listing(project, with_scope=v2, with_axes=v2, retired="omit"),
    }
    if v2:
        out["documents"] = document_listing(project)
    if v3 and (ws := workstream_listing(project)):
        out["workstreams"] = ws
    if version >= 5 and (ideas := idea_listing(project)):
        out["ideas"] = ideas
    rb = rubric(project)
    if rb is not None:
        out["rubric"] = rb
    return out


# ---------------------------------------------------------------------------
# The implicit select gate
# ---------------------------------------------------------------------------


def frame_output(ctx: Any, n: int) -> dict[str, Any]:
    """The proposing step's output at attempt ``n``."""
    import json

    sub = next((e for e in reversed(ctx.record().attempt_events(proposer(ctx) or FRAME_STEP, n)) if e.type == "result_submitted"), None)
    sha = (sub.data.get("output_sha256") if sub else None)
    return json.loads(ctx.log.cas.read(sha)) if sha else {}


def run_ideas(ctx: Any) -> dict[str, dict[str, Any]]:
    """The items a framing run was given, by id; empty for a run without any (``baton-frame@1`` to ``@4``, or no list)."""
    import json

    if not _is_frame(ctx):
        return {}
    inputs = json.loads(ctx.log.cas.read(ctx.record().started["inputs_sha256"]))
    return {i["id"]: i for i in inputs.get("ideas") or []}


def idea_errors(ideas: dict[str, dict[str, Any]], out: dict[str, Any]) -> list[str]:
    """Where a breakdown does not account for every item it was given, exactly once: in parts, or unplaced (§11.6)."""
    covered = {i: p.get("id") for p in out.get("parts") or [] for i in p.get("ideas") or []}
    unplaced = [u["id"] for u in out.get("unplaced") or []]
    musts = [r["id"] for r in out.get("requirements") or []]

    def named(ids: list[str]) -> str:
        return "; ".join(f"{i} ({' '.join(ideas[i]['item'].split())[:80]})" if i in ideas else i for i in ids)

    checks = [
        ([i for i in ideas if i not in covered and i not in unplaced], "in no part and not in unplaced: {}. Put each in the ideas of a part that covers it, or in unplaced with why"),
        (sorted({i for i in [*covered, *unplaced, *musts] if i not in ideas}), "not on the owner's list: {}"),
        (sorted(set(covered) & set(unplaced)), "both in a part and in unplaced: {}"),
        (sorted({i for ids in (unplaced, musts) for i in ids if ids.count(i) > 1}), "listed twice in unplaced or requirements: {}"),
        ([i for i, x in ideas.items() if x.get("kind") == "requirement" and i not in musts], "marked as requirements by the owner but not in requirements: {}"),
    ]
    return [f"items {text.format(named(ids))}" for ids, text in checks if ids]


def _flat(text: Any) -> str:
    return " ".join(str(text or "").split()).casefold()


def _texts(value: Any) -> list[str]:
    if isinstance(value, dict):
        return [t for v in value.values() for t in _texts(v)]
    if isinstance(value, list):
        return [t for v in value for t in _texts(v)]
    return [_flat(value)] if isinstance(value, str) else []


def settle_errors(out: dict[str, Any], asked: list[dict[str, Any]]) -> list[str]:
    """Where a question a part will settle itself would be lost, or is also asked of the owner (§11.6; Decision 0254).
    The work that starts sees only its proposal, so the question has to be in it."""
    owners = {_flat(q.get("ask")) for q in asked}
    errors = []
    for p in out.get("parts") or []:
        texts = _texts(p.get("proposal") or {})
        for w in p.get("will_settle") or []:
            ask = _flat(w["ask"])
            if not any(ask in t for t in texts):
                errors.append(f"part {p.get('id')}: its proposal does not hold the question it will settle, word for word: {w['ask']}")
            if ask in owners:
                errors.append(f"part {p.get('id')} will settle a question that is also asked of the owner; leave it out of questions_for_human: {w['ask']}")
    return errors


def _said(ideas: dict[str, dict[str, Any]], ids: Any) -> list[dict[str, Any]]:
    return [{k: v for k, v in ideas[i].items() if k in ("id", "item", "kind")} for i in ids if i in ideas]


def idea_view(ideas: dict[str, dict[str, Any]], out: dict[str, Any]) -> dict[str, Any]:
    """What the owner is shown beside the parts: what the work treats as musts, and what no part covers, musts first."""
    musts = [r["id"] for r in out.get("requirements") or []]

    def rows(key: str) -> list[dict[str, Any]]:
        return [{**_said(ideas, [x["id"]])[0], "why": x["why"]} for x in out.get(key) or [] if x["id"] in ideas]

    return {"requirements": rows("requirements"), "unplaced": sorted(rows("unplaced"), key=lambda r: r["id"] not in musts)}


def _is_frame(ctx: Any) -> bool:
    """A framing recipe, which keeps its own wording (§11.6)."""
    return ctx.recipe.recipe.id == FRAME_ID


def select_prompt(ctx: Any, out: dict[str, Any]) -> str:
    listing = "; ".join(str(p.get("label")) for p in out.get("parts") or [])
    if _is_frame(ctx):
        return (f"Goal: {out.get('goal', '')} Parts: {listing}. Which should be included now? "
                "Each chosen part starts what its option's next says, usually a first look rather than the work itself. "
                "(Select any or all; selecting none ends framing. Reject: the breakdown is redone with your note.)")
    lead = f"{out['goal']} " if out.get("goal") else ""
    return (f"{lead}Proposed: {listing}. Which should start now? Each chosen one starts what its option's next says. "
            "(Select any or none; selecting none starts nothing. Reject: the proposals are redone with your note.)")


def reject_next(ctx: Any) -> str:
    return REJECT_NEXT if _is_frame(ctx) else "the proposals are redone with what you said"


def reject_reasons(ctx: Any, note: str) -> list[str]:
    """Why a ``select`` gate failed when the owner rejected the proposals."""
    what = "the breakdown" if _is_frame(ctx) else "the proposals"
    return [f"the owner did not accept {what}: {note}" if note else f"the owner did not accept {what}"]


def open_select_gate(ctx: Any, step_path: str, n: int) -> Any:
    """After a proposing step's declared gates pass: the owner chooses parts (§11.6). ``None`` when not applicable."""
    from .engine import Outcome, _failed

    if step_path != proposer(ctx):
        return None
    if any(e.type == "gate_passed" and e.data.get("gate") == SELECT_GATE for e in ctx.record().attempt_events(step_path, n)):
        return None
    out = frame_output(ctx, n)
    # deterministic: selection reads ids, labels and proposals (§0 rule 2), and the owner is told where each item went
    reasons = [f"the output is not a baton-proposals/1 list: {e}" for e in proposal_errors(out)]
    if not reasons and _is_frame(ctx) and ctx.recipe.recipe.version >= 5:
        reasons = [f"the breakdown does not account for the owner's list: {e}" for e in idea_errors(run_ideas(ctx), out)]
    if not reasons:
        sub = next((e for e in reversed(ctx.record().attempt_events(step_path, n)) if e.type == "result_submitted"), None)
        reasons = settle_errors(out, (sub.data.get("questions") or []) if sub else [])
    if reasons:
        ctx.log.append("gate_failed", step_path=step_path, attempt=n,
                       data={"gate": "proposals", "type": "schema", "implicit": True, "reasons": reasons})
        return _failed(ctx, step_path, n, reasons)
    parts = out.get("parts") or []
    prompt = select_prompt(ctx, out)
    ctx.log.append("human_gate_opened", step_path=step_path, attempt=n, data={
        "gate": SELECT_GATE, "type": SELECT_GATE, "implicit": True, "advisory": False, "prompt": prompt, "ref": step_path,
        "parts": [{"id": p.get("id"), "label": p.get("label")} for p in parts],
    })
    return Outcome(step_path, n, "needs_human", [prompt])


# ---------------------------------------------------------------------------
# Selection
# ---------------------------------------------------------------------------


def _plan_part(api: Any, part: dict[str, Any], active: int) -> tuple[dict[str, Any] | None, str | None]:
    """``(plan, None)``: what to start for one selected part; ``(None, reason)``: a gap."""
    from . import publish
    from .project import catalog

    project = api.project
    prop = part.get("proposal") or {}
    if "fit_check" in prop:
        rid = FIT_CHECK
        fc = prop["fit_check"]
        inputs: Any = {"title": fc.get("title") or part.get("label") or part.get("id"), "idea": fc["idea"]}
    else:
        rid = str(prop.get("recipe") or "")
        inputs = prop.get("inputs")
    want_id, _, want_ver = rid.partition("@")
    entry = None
    wid = part.get("workstream")
    if wid:  # a part in a named body of work starts in it, as `start --workstream` does (§8.6, §11.6)
        entry = project.workstream_state().in_force.get(wid)
        if entry is None:
            return None, f"the project has no body of work {wid!r}"
        if "fit_check" in prop or want_id != entry["recipe"].split("@", 1)[0]:
            return None, f"{entry['name']} uses {entry['recipe']}, so a part in it must propose that"
        rid = entry["recipe"]
        want_id, _, want_ver = rid.partition("@")
    loaded = None
    vendor_from = None
    try:
        loaded = project.recipe(project.resolve_ref(rid))
    except EngineError:
        shipped = catalog().get(want_id)
        if shipped is not None and (not want_ver or int(want_ver) == shipped.recipe.version):
            loaded, vendor_from = shipped, shipped.root
    if loaded is None:
        return None, f"the proposed process {rid!r} is neither in this project nor shipped with Baton"
    from .project import retired_text, retirement

    ret = retirement(project, loaded.recipe.id)
    if ret is not None:  # deterministic: a retired recipe is never started from a proposal (§5.3; Decision 0173)
        return None, f"{retired_text(loaded.recipe.id, ret)}: propose {ret['replaced_by']} for this part"
    if not isinstance(inputs, dict):
        return None, f"no starting details were proposed for {loaded.recipe.ref}"
    if loaded.recipe.run_inputs is not None:
        v = Draft202012Validator(loaded.schemas[loaded.recipe.run_inputs.schema_], format_checker=Draft202012Validator.FORMAT_CHECKER)
        errors = [f"{'/'.join(map(str, e.absolute_path)) or '(root)'}: {e.message}" for e in v.iter_errors(inputs)]
        if errors:
            return None, f"the proposed starting details do not fit {loaded.recipe.ref}: " + "; ".join(errors)
    from . import workstreams
    from .documents import check_binding

    variables = project.variables()
    variables["paths"] = workstreams.paths_for(variables["paths"], entry)
    missing = publish.missing_path_keys(loaded.recipe, variables["paths"])
    if missing:
        return None, (f"{loaded.recipe.ref} delivers files to paths.{', paths.'.join(missing)}, which project.yaml does not map "
                      "(add them under paths:)")
    active_recs = workstreams.active_records(loaded.recipe, entry)
    bind, why = _check_bind(project, loaded, part.get("bind") or {}, active_recs)
    if why is not None:
        return None, why
    standing: list[Any] = []
    try:
        api._check_start_paths(wid, entry, loaded)  # separate histories (criterion 7), as `start` checks them
        api._check_start_bundles(wid, entry, loaded)  # a kept set of files needs its body of work (0212 B2), here as at `start`
        if entry is not None:
            for role, b in (entry.get("bind") or {}).items():
                if "documents" in b and role not in (part.get("bind") or {}):
                    standing.append((*check_binding(project.store, loaded.recipe, role, list(b["documents"]), active_recs), None))
            standing += api._bound_from(entry, part.get("bind") or {}, loaded)
    except EngineError as e:
        return None, str(e)
    from .backlog import job_items

    try:
        inputs, unsettled = job_items(project, wid, entry, loaded, inputs)
    except EngineError as e:
        return None, str(e)
    if unsettled.get("touches"):
        return None, f"the owner edited {', '.join(unsettled['touches'])}, which it takes on, and has not confirmed the edit (`baton backlog --list {wid}`)"
    limit = project.config.limits.active_runs
    if limit is not None and active >= limit:
        return None, f"project.yaml limits.active_runs is {limit} and that many pieces of work are already active"
    return {"part": part["id"], "recipe": loaded, "vendor_from": vendor_from, "inputs": inputs,
            "title": inputs.get("title") or part.get("label"), "bind": bind,
            **({"workstream": (wid, entry), "variables": variables, "standing": standing} if entry is not None else {})}, None


def _check_bind(project: Any, loaded: Any, bind: dict[str, list[str]],
                active: set[str] | None = None) -> tuple[list[tuple[Any, list[dict[str, Any]]]], str | None]:
    """A proposal's ``bind``, checked like ``start --bind`` (§8.6): ``(checked bindings, None)`` or ``([], reason)``."""
    from .documents import check_binding

    out = []
    for role, paths in bind.items():
        try:
            out.append(check_binding(project.store, loaded.recipe, role, list(paths), active if active is not None else loaded.recipe.intrinsic_roles()))
        except EngineError as e:
            return [], f"the proposed document for {role} ({', '.join(paths)}) cannot be used: {e}"
    return out, None


PLAN_ARTIFACT = "process_plan"
#: Folders used when project.yaml maps no ``paths.process_plans`` (Decision 0069).
DEFAULT_PATHS = {"process_plans": "docs"}


SLUG_MAX = 40
# Words an opening request starts with before it names the goal: a subject pronoun, wanting or
# asking verbs, an action verb, an article ("I want to start a", "help me build a", "I need a").
LEAD_WORDS = frozenset(
    "i we me us my our you im d m ll ve s please can could would will shall should let lets "
    "want wanna wants need needs like love hope help plan planning going gonna try trying "
    "to start starting begin build create make launch open set up get run figure out "
    "write develop design do a an the".split()
)
# Common words dropped, anywhere, when the goal still does not fit.
COMMON_WORDS = frozenset(
    "a an the and or but nor of in on at to for with by from as into onto about over so "
    "my our your their its his her this that these those some few is are be been will "
    "it them then than once just very".split()
)


def goal_slug(words: str) -> str:
    """The goal slug of a process plan's file name (Decision 0073).

    Accents are folded, then: at most ``SLUG_MAX`` characters it is kept whole; otherwise the
    request's lead-in words are cut; if still too long, common words are dropped and the rest is
    cut at the last whole word that fits. Never summarized."""
    import unicodedata

    from .project import slugify

    folded = "".join(c for c in unicodedata.normalize("NFKD", str(words)) if not unicodedata.combining(c))
    slug = slugify(folded, 10_000)
    if len(slug) <= SLUG_MAX:
        return slug
    parts = slug.split("-")
    i = 0
    while i < len(parts) and parts[i] in LEAD_WORDS:
        i += 1
    if i < len(parts):
        parts = parts[i:]
    if len("-".join(parts)) > SLUG_MAX:
        parts = [w for w in parts if w not in COMMON_WORDS] or parts
    slug = "-".join(parts)
    if len(slug) > SLUG_MAX:
        cut = slug[: SLUG_MAX + 1]
        slug = cut[: cut.rfind("-")] if "-" in cut else slug[:SLUG_MAX]
    return slug


def plan_target(paths: dict[str, Any] | None, words: str) -> str:
    """Where a framing run's process plan goes: ``<paths.process_plans>/<goal-slug>-process-plan.md`` (Decisions 0069, 0073)."""
    folder = str((paths or {}).get("process_plans") or DEFAULT_PATHS["process_plans"]).replace("\\", "/").rstrip("/")
    return f"{folder}/{goal_slug(words) or 'goal'}-process-plan.md"


def plan_path(ctx: Any, paths: dict[str, Any] | None, out: dict[str, Any]) -> str:
    """Where a proposing run's process plan goes: framing's from the goal (Decision 0073); any other proposing run's
    ``<paths.process_plans>/<recipe id>-<run id>-process-plan.md``, so repeated reviews never share a file."""
    if _is_frame(ctx):
        return plan_target(paths, run_words(ctx) or out.get("goal") or ctx.run_id)
    folder = str((paths or {}).get("process_plans") or DEFAULT_PATHS["process_plans"]).replace("\\", "/").rstrip("/")
    return f"{folder}/{ctx.recipe.recipe.id}-{ctx.run_id}-process-plan.md"


def started_parts(events: list[Any]) -> dict[str, dict[str, Any]]:
    """Every part of a framing run that has a run, ``{part: {part, run, recipe}}``, from the record."""
    out: dict[str, dict[str, Any]] = {}
    for e in events:
        if e.type == "framing_selected":
            for r in e.data.get("runs") or []:
                out[r["part"]] = r
        elif e.type == "framing_started_later":
            out[e.data["part"]] = {k: e.data[k] for k in ("part", "run", "recipe")}
    return out


def render_plan(api: Any, run_id: str, out: dict[str, Any], started: dict[str, dict[str, Any]], gaps: dict[str, dict[str, Any]],
                framing: bool = True, ideas: dict[str, Any] | None = None, left_open: list[dict[str, Any]] | None = None,
                standing: str | None = None, worked_out: list[dict[str, Any]] | None = None, unused: list[dict[str, Any]] | None = None) -> str:
    """The process plan (Decisions 0064, 0068, 0069): every part, what choosing it starts, and where it stands.

    Rendered from the record, never by a worker. Framing's lists and never orders. Any other proposing step's (a project
    review the owner chose, Decision 0150) also gives each part's reasons and, where it suggests them, its place in a
    suggested order and what it waits on: advice, never a schedule. ``ideas`` (:func:`plan_ideas`) adds the items of the
    project's list each part covers, and those none does. ``left_open``: the questions the owner had not answered when they
    chose (Decision 0253), which the finished run no longer offers. ``standing``: ``proposed`` before the owner has chosen,
    ``set_aside`` when the run was abandoned (Decision 0254), ``None`` once they chose. ``worked_out``: what the breakdown
    settled, with its reasons (:func:`briefing.determinations`). ``unused``: the owner's answers it was not built on."""
    from . import labels as labels_mod

    said = (ideas or {}).get("items") or {}
    musts = (ideas or {}).get("requirements") or []

    def item_line(i: str, why: str = "") -> str:
        words = " ".join(said[i]["item"].split()) if i in said else ""
        return f"  - {i}" + (f": {words}" if words else "") + (" (a requirement)" if i in musts else "") + (f". Why: {why}" if why else "")

    active = _active_others(api, run_id)
    parts = out.get("parts") or []
    labels = {p.get("id"): p.get("label") or p.get("id") for p in parts}
    ordered = not framing and any(p.get("position") or p.get("waits_on") for p in parts)
    intro = ("The parts of this goal, what choosing each one starts, and where each stands. "
             "Nothing here is scheduled: a part starts only when you choose it.") if framing else (
             "The recommended pieces of work, why each is recommended, what choosing each one starts, and where each stands. "
             + ("The order suggested is advice, with its reasons. " if ordered else "")
             + "Nothing here is scheduled: a piece starts only when you choose it.")
    lines = [f"# Process plan: {out.get('goal') or ''}".rstrip(), "", *([f"**{PLAN_STANDING[standing]}**", ""] if standing else []), intro, ""]
    if worked_out:
        words = {"proposed": "proposed", "decided": "decided", "decided_otherwise": "you decided otherwise"}
        lines += ["## What was worked out", "", *(f"- {d['what'].rstrip('.')} ({words[d['status']]}). {d['why'].rstrip('.')}." for d in worked_out), ""]
    for p in parts:
        pid = p.get("id")
        lines += [f"## {p.get('label') or pid}", ""]
        if (p.get("description") or "").strip():
            lines += [str(p["description"]).strip(), ""]
        if not framing:
            reasons = [str(r).strip() for r in p.get("reasons") or [] if str(r).strip()]
            if reasons:
                lines.append("- **Why:** " + " ".join(r if r.endswith((".", "!", "?")) else r + "." for r in reasons))
            if p.get("position"):
                lines.append(f"- **Suggested order:** {p['position']['rank']}: {p['position']['reason']}")
            for w in p.get("waits_on") or []:
                lines.append(f"- **Waits on:** {labels.get(w['on'], w['on'])}: {w['reason']}")
        if p.get("workstream"):  # a part in a named body of work (baton-frame@3, other proposing steps), by its name
            ws = api.project.workstream_state().in_force.get(p["workstream"])
            lines.append(f"- **Body of work:** {ws['name'] if ws else p['workstream']}")
        if p.get("bind"):  # only a proposal that builds on project documents (baton-frame@2, other proposing steps)
            lines.append("- **Builds on:** " + "; ".join(f"{', '.join(f'`{x}`' for x in paths)} ({role})" for role, paths in p["bind"].items()))
        if p.get("produces"):  # baton-frame@7, other proposing steps (Decision 0254)
            lines.append(f"- **Produces:** {labels_mod.produces(p['produces'])}")
        if p.get("will_settle"):
            lines += ["- **Will settle itself:**", *("  - " + " ".join(f"{w['ask']} {w['why']}".split()) for w in p["will_settle"])]
        if p.get("ideas"):  # only with a list (baton-frame@5, other proposing steps)
            lines += ["- **From your list:**", *(item_line(i) for i in p["ideas"])]
        if pid in started:
            r = started[pid]
            lines.append(f"- **Status:** started ({str(r['recipe']).split('@')[0]}, run {r['run']})")
        else:
            if pid in gaps:
                lines.append(f"- **Status:** chosen, but it could not start: {gaps[pid].get('reason')}")
            else:
                lines.append(f"- **Status:** {({'proposed': 'proposed', 'set_aside': 'set aside'}).get(standing or '', 'for later')}")
            lines.append(f"- **Choosing it starts:** {part_next(api, p, active)}")
        lines += [f"- **Ref:** `{run_id}/{pid}`", ""]
    if (ideas or {}).get("unplaced"):
        lines += ["## On your list, in none of these parts", "", "They stay open on the list.", "",
                  *(item_line(u["id"], u["why"])[2:] for u in ideas["unplaced"]), ""]  # type: ignore[index]
    if left_open:
        lines += ["## Left open", "", "Not settled yet. You can answer before you choose, or leave them open." if standing else
                  "Not settled when you chose. An answer goes on your list; work already started does not see it.", ""]
        lines += ["- " + " ".join(f"{q['ask']} {q.get('why') or ''}".split()) for q in left_open] + [""]
    if unused:
        lines += ["## Not used in this breakdown", "", "You answered these after it was worked out, and chose to go on without them." if not standing else
                  "You answered these after it was worked out. Have it redone to use them.", ""]
        lines += [f"- {u['ask']} {', '.join(u['answer']) if isinstance(u['answer'], list) else u['answer']}" for u in unused] + [""]
    return "\n".join(lines).rstrip() + "\n"


#: The line that heads a plan the owner has not chosen from (Decision 0254).
PLAN_STANDING = {"proposed": "Proposed: nothing here is decided or started.", "set_aside": "Set aside: this breakdown was not taken further."}


def _has_proposed_plan(ctx: Any) -> bool:
    """Whether this run writes its plan while it is proposed: framing, from ``baton-frame@7`` on."""
    return _is_frame(ctx) and ctx.recipe.recipe.version >= 7


def _unused(ctx: Any, n: int) -> list[dict[str, Any]]:
    """The answers a breakdown was not built on, for its plan."""
    from .questions import unused_answers

    return unused_answers(ctx.recipe, ctx.log.events(), proposer(ctx) or FRAME_STEP, n)


def _worked_out(ctx: Any) -> list[dict[str, Any]] | None:
    """What a breakdown settled, for its plan: only for a run that writes its plan while proposed."""
    from .briefing import determinations

    return determinations(ctx) if _has_proposed_plan(ctx) else None


def proposed_text(store: Any, path: str, sha: str | None) -> bool:
    """Whether ``sha`` is a plan Baton wrote at ``path`` while it was only proposed: not a project document, and Baton's to
    replace (§10.4)."""
    return sha is not None and any(e.type == "process_plan_proposed" and e.data.get("path") == path and e.data.get("sha256") == sha
                                   for r in store.run_ids() for e in store.run(r).events())


def _proposed_target(api: Any, ctx: Any, out: dict[str, Any], sha: str) -> tuple[str, str | None]:
    """Where the proposed plan goes, and why it can't be written there (``None``: it can)."""
    from . import publish

    path = plan_path(ctx, api.project.config.paths, out)
    try:
        target = publish.check_target(publish.project_root(ctx), path)
    except EngineError as e:
        return path, str(e)
    return target, publish.conflict_reason(ctx, FRAME_STEP, target, sha)


def _proposed_render(api: Any, ctx: Any) -> tuple[dict[str, Any], str] | None:
    """The breakdown and its proposed (or set-aside) plan's text; ``None`` when there is none to write now."""
    if not _has_proposed_plan(ctx) or selected(ctx.log.events()):
        return None
    st = ctx.log.state()
    if st.state == "abandoned":
        last = ctx.record().last("process_plan_proposed")
        if last is None:
            return None
        standing, n = "set_aside", last.data["attempt"]
    elif st.step(FRAME_STEP).state == "awaiting_human":
        standing, n = "proposed", st.step(FRAME_STEP).attempt
    else:
        return None
    out = frame_output(ctx, n)
    text = render_plan(api, ctx.run_id, out, {}, {}, ideas=plan_ideas(api, ctx, out, [r["id"] for r in out.get("requirements") or []]),
                       left_open=_left_open(ctx), standing=standing, worked_out=_worked_out(ctx), unused=_unused(ctx, n))
    return out, text


def propose_plan(api: Any, ctx: Any) -> list[Any]:
    """Keep the process plan's file current while the breakdown is only proposed (§11.6; Decision 0254): written once it
    passes its checks, rewritten when it is redone or a question is answered, marked set aside when the run is abandoned.
    Recorded as ``process_plan_proposed``, never as a published artifact, so no work can be bound to it. A file that is
    not free is left alone and is no question for the owner: ``frame`` says why. Returns the paths to commit."""
    from . import publish

    rendered = _proposed_render(api, ctx)
    if rendered is None:
        return []
    out, text = rendered
    root = publish.project_root(ctx)
    sha = ctx.log.cas.put(text.encode("utf-8"))
    target, why = _proposed_target(api, ctx, out, sha)
    if why is not None:
        return []
    aside = ctx.log.state().state == "abandoned"
    if aside and publish.file_sha(root / target) is None:
        return []  # the owner removed it; there is nothing to mark
    if publish.file_sha(root / target) == sha and proposed_text(ctx.store, target, sha):
        return []
    n = ctx.record().last("process_plan_proposed").data["attempt"] if aside else ctx.log.state().step(FRAME_STEP).attempt
    ctx.log.append("process_plan_proposed", data={"path": target, "sha256": sha, "attempt": n, **({"set_aside": True} if aside else {})})
    publish.write_file(root / target, text.encode("utf-8"))
    return [root / target]


def proposed_plan(api: Any, ctx: Any) -> dict[str, Any]:
    """Where the proposed plan's file is, or why it was not written, for ``frame``'s status; empty when neither applies."""
    from . import publish

    rendered = _proposed_render(api, ctx)
    if rendered is None or ctx.log.state().state == "abandoned":
        return {}
    out, text = rendered
    target, why = _proposed_target(api, ctx, out, publish.hashlib.sha256(text.encode("utf-8")).hexdigest())
    return {"proposed_plan": {"path": target, **({"not_written": why} if why else {})}}


def _left_open(ctx: Any) -> list[dict[str, Any]]:
    from .questions import open_questions

    return [q for o in open_questions(ctx.recipe, ctx.log.events()) for q in o["questions"]] if _is_frame(ctx) else []


def plan_ideas(api: Any, ctx: Any, out: dict[str, Any], confirmed: list[str] | None) -> dict[str, Any] | None:
    """What :func:`render_plan` says about the project's list: ``None`` when no part names an item and none is unplaced."""
    if not (out.get("unplaced") or any(p.get("ideas") for p in out.get("parts") or [])):
        return None
    items = run_ideas(ctx) or {i["id"]: i for i in idea_listing(api.project)}
    return {"items": items, "requirements": confirmed or [], "unplaced": out.get("unplaced") or []}


def idea_parts(api: Any) -> dict[str, list[dict[str, Any]]]:
    """The parts of every finished selection's process plan that cover each item of the project's list, by item id."""
    out: dict[str, list[dict[str, Any]]] = {}
    for rid in sorted(api.project.store.run_ids()):
        events = api.project.store.run(rid).events()
        if not selected(events):
            continue
        try:
            ctx = api._ctx(rid)
        except EngineError:  # expected: a run whose recipe no longer loads; the board and `check` say so
            continue
        started = started_parts(events)
        for p in frame_output(ctx, ctx.log.state().step(proposer(ctx) or FRAME_STEP).attempt).get("parts") or []:
            for i in p.get("ideas") or []:
                out.setdefault(i, []).append({"ref": f"{rid}/{p['id']}", "label": p.get("label"), **({"workstream": w} if (w := (p.get("proposal") or {}).get("workstream")) else {}),
                                              **({"run": started[p["id"]]["run"]} if p["id"] in started else {})})
    return out


def plan_due(ctx: Any, events: list[Any], done: set[Any]) -> list[Any]:
    """A proposing run's process plan, when its latest rendering is not yet published (§10.4; Decision 0068)."""
    from . import publish

    step = proposer(ctx)
    if step is None:
        return []
    ev = next((e for e in reversed(events) if e.type in ("framing_selected", "framing_started_later") and e.data.get("plan")), None)
    if ev is None or ev.type != "framing_selected" or (step, PLAN_ARTIFACT, ev.seq) in done:
        return []  # a later rendering belongs to the run that start began (plan_due_started)
    plan = ev.data["plan"]
    try:
        target = publish.check_target(publish.project_root(ctx), plan["path"])
    except EngineError as e:
        return [publish.Due(step, PLAN_ARTIFACT, ev, plan["sha256"], None, str(e), True)]
    return [publish.Due(step, PLAN_ARTIFACT, ev, plan["sha256"], target, publish.conflict_reason(ctx, step, target, plan["sha256"]))]


def _framing_ctx(ctx: Any, run_id: str) -> Any:
    """The context of the run whose plan a later start re-publishes (its own pinned recipe)."""
    from .packet import RunContext
    from .project import Project

    return RunContext(ctx.store, run_id, Project.over_store(ctx.store).recipe_for_run(run_id), ctx.project)


def plan_due_started(ctx: Any, events: list[Any]) -> list[Any]:
    """For a run started later from a process plan: the plan's re-publication, while it is due (Decision 0072).

    The publication is recorded on the framing run (it stays the plan's publisher); a conflict is
    this run's pending decision and holds its completion."""
    from . import publish

    if not events or events[0].type != "run_started":
        return []
    origin = events[0].data.get("framing") or {}
    fr = origin.get("run")
    if not fr or fr not in ctx.store.run_ids():
        return []
    fevents = ctx.store.run(fr).events()
    ev = next((e for e in reversed(fevents) if e.type in ("framing_selected", "framing_started_later") and e.data.get("plan")), None)
    if ev is None or ev.type != "framing_started_later" or ev.data.get("run") != ctx.run_id:
        return []
    if any(e.type == "artifact_published" and e.data.get("artifact") == PLAN_ARTIFACT and e.data.get("passed_seq") == ev.seq for e in fevents):
        return []
    octx = _framing_ctx(ctx, fr)
    step = proposer(octx) or FRAME_STEP
    plan = ev.data["plan"]
    try:
        target = publish.check_target(publish.project_root(ctx), plan["path"])
    except EngineError as e:
        return [publish.Due(step, PLAN_ARTIFACT, ev, plan["sha256"], None, str(e), True, owner=octx)]
    return [publish.Due(step, PLAN_ARTIFACT, ev, plan["sha256"], target,
                        publish.conflict_reason(octx, step, target, plan["sha256"]), owner=octx)]


FIT_CHECK_NEXT = "a fit check: a few questions and a recommendation, no commitment"
REJECT_NEXT = "the breakdown is redone with what you said"


def _active_others(api: Any, run_id: str) -> int:
    store = api.project.store
    return sum(1 for r in store.run_ids() if r != run_id and store.run(r).state().state == "active")


def part_next(api: Any, part: dict[str, Any], active: int) -> str:
    """What choosing one part triggers, in process-neutral words (§11.6; Decision 0071)."""
    plan, why = _plan_part(api, part, active)
    if plan is None:
        return f"can't start yet: {why}"
    r = plan["recipe"].recipe
    if r.id == FIT_CHECK and "fit_check" in (part.get("proposal") or {}):
        return FIT_CHECK_NEXT
    text = f"starts {r.id}: {r.description or ''}".rstrip(": ")
    paths = [p for ps in (part.get("bind") or {}).values() for p in ps]
    text += f", building on {', '.join(paths)}" if paths else ""
    hints = _hints(api, plan, part)
    if hints:  # another process hands on what this one reads: a hint to propose, never a binding (Decision 0196, Q10)
        from .handoff import hint_text

        text += f"; not yet given, but available to propose: {hint_text(hints)}"
    for f in program_flags_for(api, plan):  # choosing the part approves the program, so the owner hears what it is first (§5.9)
        text += f"; it brings a program that runs on this computer ({f['program']}): {f['does']} It needs {f['needs']}; it {f['touches']}"
    return text


def _hints(api: Any, plan: dict[str, Any], part: dict[str, Any]) -> list[dict[str, Any]]:
    from .handoff import producer_hints
    from .workstreams import active_records

    try:
        ws = plan.get("workstream")
        bound = set((part.get("bind") or {}).keys()) | {r.role for r, _, _ in plan.get("standing") or []}
        return producer_hints(api.project, plan["recipe"], bound, workstream=ws[0] if ws else None,
                              active=active_records(plan["recipe"].recipe, ws[1]) if ws else None)
    except Exception as e:  # noqa: BLE001 - a hint never stops framing
        diag.note("frame.hints_unavailable", "frame:_hints", error=f"{type(e).__name__}: {e}")
        return []


def part_hints(api: Any, part: dict[str, Any], active: int) -> list[dict[str, Any]]:
    """Producer hints for one part (§11.6): empty for a gap."""
    plan, _why = _plan_part(api, part, active)
    return _hints(api, plan, part) if plan is not None else []


def program_flags_for(api: Any, plan: dict[str, Any]) -> list[dict[str, Any]]:
    """The programs a part's shipped recipe brings that this project has not approved (§5.9; criterion 10)."""
    if plan.get("vendor_from") is None:
        return []
    from .project import program_flags

    return program_flags(api.project.lock(), plan["recipe"])


def _web_advice(api: Any, parts: list[dict[str, Any]], active: int) -> dict[str, Any] | None:
    """When the proposed parts' recipes have web steps no worker here can do: which parts, and how to get one (§11.6, §13.4)."""
    from .routing import WEB_ADVICE, web_advice

    try:
        profiles = api.project.profiles()
    except Exception as e:  # noqa: BLE001 - advice never stops framing
        diag.note("frame.profiles_unreadable", "frame:_web_advice", error=f"{type(e).__name__}: {e}")
        return None
    hit = []
    for q in parts:
        plan, _why = _plan_part(api, q, active)
        if plan is not None and web_advice(plan["recipe"].recipe, profiles) is not None:
            hit.append({"part": q.get("id"), "label": q.get("label"), "recipe": plan["recipe"].recipe.ref})
    return {"parts": hit, "advice": WEB_ADVICE} if hit else None


def annotate_next(api: Any, ctx: Any, pending: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Give a proposing run's select options their ``next``, computed from the record (Decision 0071)."""
    from . import labels

    step = proposer(ctx) if pending else None
    if step is None:
        return pending
    for p in pending:
        if p.get("ref") != step or p.get("kind") != "gate":
            continue
        out = frame_output(ctx, p["attempt"])
        active = _active_others(api, ctx.run_id)
        advice = _web_advice(api, out.get("parts") or [], active)
        if advice is not None:
            p["web_advice"] = advice
        ideas = run_ideas(ctx)
        if ideas:
            p["ideas"] = idea_view(ideas, out)
        for o in p.get("options") or []:
            if o["decision"] == "select":
                o["next"] = [{"part": q.get("id"), "label": q.get("label"), "next": part_next(api, q, active),
                              **({"produces": labels.produces(q["produces"])} if q.get("produces") else {}),
                              **({"will_settle": q["will_settle"]} if q.get("will_settle") else {}),
                              **({"ideas": _said(ideas, q["ideas"])} if ideas and q.get("ideas") else {}),
                              **({"producers": h} if (h := part_hints(api, q, active)) else {})}
                             for q in out.get("parts") or []]
            elif o["decision"] == "reject":
                o["next"] = reject_next(ctx)
    return pending


def start_part(api: Any, framing_run: str, plan: dict[str, Any], paths: list[Any], actor: str = "runtime",
               note: str = "") -> tuple[Any, str, list[str]]:
    """Start one planned part (vendoring a shipped recipe first), binding its proposed documents with the owner's words
    (``note``): ``(run context, recipe ref, recipes vendored)``."""
    from .documents import record_binding
    from .engine import start
    from .project import vendor

    loaded = plan["recipe"]
    vendored: list[str] = []
    if plan["vendor_from"] is not None:
        res = vendor(api.project, plan["vendor_from"])
        if res["needs_owner"]:
            if any(f["code"] != "program" for f in res["flags"]) or not note.strip():
                raise EngineError("frame.vendor_needs_owner", f"{res['recipe']} needs the owner's decision before it is vendored: {res['message']}")
            # The owner chose this part after hearing what its programs do (``part_next``): their words approve them.
            res = vendor(api.project, plan["vendor_from"], decision={"decision_id": _vendor_decision(api, res, note, framing_run), "note": note})
        if res["changed"]:
            vendored.append(res["recipe"])
        loaded = api.project.recipe(res["recipe"])
        paths += [api.project.recipes_dir / res["recipe"], api.project.baton / "baton.lock"]
    inputs = plan["inputs"]
    wctx = start(
        api.project.store, loaded, inputs, title=plan["title"], project=plan.get("variables") or api.project.variables(), actor=actor,
        work_item={"kind": inputs.get("kind"), "slug": api.project.render_slug(inputs, plan["title"]),
                   "branch": api.project.branch(), "framing": {"run": framing_run, "part": plan["part"]}},
        owner_roles={role.role for role, _ in plan.get("bind") or []},
        workstream=plan.get("workstream"), standing=plan.get("standing"),
    )
    for role, entries in plan.get("bind") or []:  # checked when planned; the role is re-read from the recipe vendored now
        role = loaded.recipe.role(role.role) or role
        record_binding(wctx, role, entries, note, recorded_by=api.recorder)
    return wctx, loaded.recipe.ref, vendored


def _vendor_decision(api: Any, res: dict[str, Any], note: str, framing_run: str) -> str:
    """Record the owner's approval of a shipped recipe's programs, given by choosing its part (project log)."""
    from . import sme
    from .locks import project_lock

    with project_lock(api.project.baton):
        decision_id = f"d{len(api.project.store.project_log().events()) + 1}"
    sme.project_append(api.project, "human_decision", {"kind": "vendor", "recipe": res["recipe"], "decision": "approve", "note": note,
                                                       "decision_id": decision_id, "flags": res["flags"], "via": framing_run}, actor="human")
    return decision_id


def find_part(api: Any, ref: str) -> tuple[Any, dict[str, Any]]:
    """``<run>/<part>`` or a part id unique across the process plans of finished selections: ``(that run's context, part)``."""
    store = api.project.store
    fr, _, pid = ref.rpartition("/")
    candidates: list[tuple[str, dict[str, Any]]] = []
    for rid in ([fr] if fr else store.run_ids()):
        if rid not in store.run_ids():
            raise EngineError("frame.unknown_run", f"no run {rid!r}")
        if not selected(store.run(rid).events()):  # only a proposing step's selection records it
            if fr:
                raise EngineError("frame.not_selected", f"run {rid} is not a framing run whose selection was made")
            continue
        fctx = api._ctx(rid)
        step = proposer(fctx)
        if step is None:  # pragma: no cover - framing_selected is recorded only for a proposing step
            continue
        part = next((p for p in frame_output(fctx, fctx.log.state().step(step).attempt).get("parts") or [] if p.get("id") == pid), None)
        if part is not None:
            candidates.append((rid, part))
    if not candidates:
        raise EngineError("frame.unknown_part", f"no framing run's process plan has a part {pid!r}" + (f" (looked in {fr})" if fr else ""))
    if len(candidates) > 1:
        raise EngineError("frame.ambiguous_part", f"part {pid!r} is in more than one process plan; name one of "
                          + ", ".join(f"{r}/{pid}" for r, _ in candidates))
    rid, part = candidates[0]
    return api._ctx(rid), part


def start_from_plan(api: Any, ref: str, paths: list[Any], note: str = "") -> tuple[Any, dict[str, Any]]:
    """``start --from-plan <part>`` (Decision 0066): start a part exactly as its framing run recorded it.

    Reads the proposal from the record, never from the published file. Returns ``(new run context, result)``."""
    from . import docs

    fctx, part = find_part(api, ref)
    log = fctx.log
    if log.state().state != "completed":
        raise EngineError("frame.not_finished", f"framing run {fctx.run_id} is still waiting on the owner; settle that first")
    events = log.events()
    started = started_parts(events)
    pid = part["id"]
    if pid in started:
        raise EngineError("frame.part_started", f"{part.get('label') or pid} was already started, as run {started[pid]['run']}")
    plan, why = _plan_part(api, part, _active_others(api, fctx.run_id))
    if plan is None:
        raise EngineError("frame.gap", f"{part.get('label') or pid} cannot start: {why}")
    if plan["bind"] and not (note or "").strip():
        raise EngineError("bind.note_required", f"{part.get('label') or pid} builds on project documents; binding them is the owner's "
                          "decision: give their words with --note")
    if program_flags_for(api, plan) and not (note or "").strip():
        raise EngineError("vendor.note", f"{part.get('label') or pid} brings a program that runs on this computer; approving it is the "
                          "owner's decision: give their words with --note")
    wctx, recipe_ref, vendored = start_part(api, fctx.run_id, plan, paths, actor=api.recorder, note=note)
    started[pid] = {"part": pid, "run": wctx.run_id, "recipe": recipe_ref}
    sel = next(e for e in events if e.type == "framing_selected")
    out = frame_output(fctx, log.state().step(proposer(fctx) or FRAME_STEP).attempt)
    content = render_plan(api, fctx.run_id, out, started, {g["part"]: g for g in sel.data.get("gaps") or []}, framing=_is_frame(fctx), left_open=_left_open(fctx),
                          worked_out=_worked_out(fctx), unused=_unused(fctx, fctx.log.state().step(proposer(fctx) or FRAME_STEP).attempt),
                          ideas=plan_ideas(api, fctx, out, sel.data.get("requirements")))
    target = (sel.data.get("plan") or {}).get("path") or plan_path(fctx, api.project.config.paths, out)
    plan_ref = {"path": target, "sha256": log.cas.put(content.encode("utf-8"))}
    log.append("framing_started_later", actor=api.recorder, data={
        "part": pid, "run": wctx.run_id, "recipe": recipe_ref, "plan": plan_ref, **({"vendored": vendored} if vendored else {}),
        **({"bound": _bound(plan)} if plan["bind"] else {}),
    })
    docs.write_records(fctx)
    paths.append(fctx.run_dir)
    return wctx, {"framing": fctx.run_id, "part": pid, "recipe": recipe_ref, "plan": target, "vendored": vendored,
                  **({"bound": _bound(plan)} if plan["bind"] else {})}


def _bound(plan: dict[str, Any]) -> list[dict[str, Any]]:
    """What a started part bound, for the proposing run's record: ``[{role, paths}]``."""
    return [{"role": role.role, "paths": [e["info"]["path"] for e in entries]} for role, entries in plan["bind"]]


def _mark_requirements(api: Any, run_id: str, ideas: dict[str, dict[str, Any]], confirmed: list[str], corrected: bool, note: str,
                       paths: list[Any]) -> dict[str, Any]:
    """Mark the confirmed requirements on the project's list; with the owner's own choice (``corrected``), also unmark an
    item they left out. The selection stands whatever happens here: a list that can't take the marks is reported."""
    from . import backlog
    from .locks import project_lock

    lists = backlog.Lists(api.project, api.director.actor)
    with project_lock(api.project.baton):
        now = {i["id"]: i for i in idea_listing(api.project)}
        todo = {True: [i for i in confirmed if i in now and now[i].get("kind") != "requirement"],
                False: [i for i in ideas if corrected and i not in confirmed and i in now and now[i].get("kind") == "requirement"]}
        done: dict[str, Any] = {}
        for value, ids in todo.items():
            if not ids:
                continue
            why = None
            try:
                res = lists.mark(backlog.PROJECT, ids, value, note, framing=run_id)
                why = "the owner edited the list and has not confirmed it" if res["needs_owner"] else None
            except EngineError as e:  # the selection is not undone for a mark; it is reported with how to make it
                why = str(e)
            if why is None:
                done["marked" if value else "unmarked"] = ids
                paths.append(api.project.root / res["path"])
            else:
                done.setdefault("not_marked", []).append({
                    "ids": ids, "why": why, "next": f"once the list is settled: `baton backlog mark {' '.join(ids)} --requirement {'yes' if value else 'no'} "
                                                    "--note \"<the owner's words>\"`"})
    return done


def select(api: Any, ctx: Any, ref: str, decision: str, note: str, items: list[str] | None, paths: list[Any],
           requirements: list[str] | None = None, without_answers: bool = False) -> dict[str, Any]:
    """``decide <run> <proposing step> select --items <ids> --note "<owner's words>"`` (§11.6; Decision 0152).
    ``requirements``: the owner's correction of which list items are musts; ``None`` keeps the reading they were shown.
    Refused while an answer of theirs is newer than the breakdown and differs from what it recommended, unless they said
    to go on without it (``without_answers``; Decision 0254, criterion 13)."""
    from . import docs
    from .engine import _registered, refresh

    log = ctx.log
    step = proposer(ctx)
    if step is None:
        raise EngineError("frame.not_framing", f"run {ctx.run_id} has no step that proposes runs; select is only for such a step's gate")
    if decision != "select":
        raise EngineError("decide.bad_decision", "--items goes with the select decision")
    if ref != step:
        raise EngineError("decide.bad_decision", f"select is decided on {step!r}, got {ref!r}")
    st = log.state().step(step)
    n = st.attempt
    opened = ctx.record().last("human_gate_opened", step, n) if st.state == "awaiting_human" else None
    if opened is None or opened.data.get("gate") != SELECT_GATE:
        raise EngineError("decide.nothing_pending", f"{step} is not waiting on the owner's selection (it is {st.state})")
    if not note.strip():
        raise EngineError("decide.note_required", "--note is required: the owner's words, including their confirmation")
    chosen = list(items or [])
    out = frame_output(ctx, n)
    parts = {p["id"]: p for p in out.get("parts") or []}
    unknown = [i for i in chosen if i not in parts]
    if unknown:
        raise EngineError("frame.unknown_part", f"unknown part(s) {', '.join(unknown)}; the parts are {', '.join(parts)}")
    if len(set(chosen)) != len(chosen):
        raise EngineError("frame.duplicate_part", "a part is selected more than once")
    ideas = run_ideas(ctx)
    strange = [i for i in requirements or [] if i not in ideas]
    if strange or (requirements is not None and not ideas):
        raise EngineError("frame.unknown_item", (f"{', '.join(strange)} is not among the items this breakdown was given ({', '.join(ideas)})" if ideas else
                                                 "this breakdown was given no list of ideas, so there are no requirements to correct"))
    from . import interactions

    confirmed = list(dict.fromkeys(requirements)) if requirements is not None else [r["id"] for r in out.get("requirements") or [] if r["id"] in ideas]

    from .questions import unused_answers

    for rid, asks in interactions.unsent_answers(ctx, step).items():  # an answer kept as a draft would be lost in silence
        raise EngineError("frame.answers_not_recorded", f"the owner's answers to {len(asks)} question(s) are kept but not recorded: {'; '.join(asks)}. "
                          f"Record them first (`baton answer {rid}` with the values in its `draft`), or take them out (`--draft --clear <question>`), then choose")
    unused = unused_answers(ctx.recipe, log.events(), step, n)
    if unused and not without_answers:
        what = "breakdown" if _is_frame(ctx) else "proposal"
        raise EngineError("frame.answers_unused", f"the owner answered after this {what} was worked out, and it does not use: "
                          + "; ".join(f"{u['ask']} ({', '.join(u['answer']) if isinstance(u['answer'], list) else u['answer']})" for u in unused)
                          + f". Ask which they want: have the {what} redone with them (`baton decide {ctx.run_id} {step} reject --note \"<their words>\"`), "
                          "or choose without them (add --without-answers)")

    store = api.project.store
    active = sum(1 for r in store.run_ids() if store.run(r).state().state == "active" and r != ctx.run_id)
    plans: list[dict[str, Any]] = []
    gaps: list[dict[str, Any]] = []
    for pid in chosen:
        plan, why = _plan_part(api, parts[pid], active)
        if plan is None:
            gaps.append({"part": pid, "label": parts[pid].get("label"), "reason": why})
        else:
            plans.append(plan)
            active += 1

    decision_id = f"d{log.state().last_seq + 1}"
    log.append("human_decision", actor="human", step_path=step, attempt=n, data={
        "ref": step, "kind": "frame", "gate": SELECT_GATE, "decision": "select", "items": chosen, "note": note,
        "decision_id": decision_id, "recorded_by": api.recorder, **({"requirements": confirmed} if ideas else {}),
        **({"without_answers": [u["id"] for u in unused]} if unused else {}),
    })
    log.append("gate_passed", step_path=step, attempt=n, data={"gate": SELECT_GATE, "type": SELECT_GATE, "implicit": True, "items": chosen})
    log.append("step_passed", step_path=step, attempt=n, data=_registered(ctx, step, n))

    vendored: list[str] = []
    runs: list[dict[str, Any]] = []
    for plan in plans:
        wctx, ref, changed = start_part(api, ctx.run_id, plan, paths, note=note)
        vendored += changed
        docs.write_records(wctx)
        paths.append(wctx.run_dir)
        runs.append({"part": plan["part"], "run": wctx.run_id, "recipe": ref, **({"bound": _bound(plan)} if plan["bind"] else {})})
    content = render_plan(api, ctx.run_id, out, {r["part"]: r for r in runs}, {g["part"]: g for g in gaps}, framing=_is_frame(ctx), left_open=_left_open(ctx),
                          worked_out=_worked_out(ctx), unused=unused,
                          ideas=plan_ideas(api, ctx, out, confirmed))
    plan_ref = {"path": plan_path(ctx, api.project.config.paths, out),
                "sha256": log.cas.put(content.encode("utf-8"))}
    log.append("framing_selected", actor="human", data={
        "decision_id": decision_id, "selected": chosen, "runs": runs, "gaps": gaps, **({"vendored": vendored} if vendored else {}),
        "plan": plan_ref, **({"requirements": confirmed} if ideas else {}),
    })
    marks = _mark_requirements(api, ctx.run_id, ideas, confirmed, requirements is not None, note, paths) if ideas else {}
    refresh(ctx)  # publishes the process plan, or holds completion on its conflict (§10.4)
    return {"framing": ctx.run_id, "decision_id": decision_id, "selected": chosen, "runs": runs, "gaps": gaps, "vendored": vendored,
            "plan": plan_ref["path"], "state": log.state().state, "outcome": "selected", "step_path": step, "attempt": n,
            **({"requirements": confirmed, **({"list": marks} if marks else {})} if ideas else {})}


def run_words(ctx: Any) -> str | None:
    """The owner's words a framing run (or another proposing run with a ``words`` input) started from."""
    import json

    try:
        return json.loads(ctx.log.cas.read(ctx.record().started["inputs_sha256"])).get("words")
    except Exception:  # expected: informational: the word count is simply not shown (noqa: BLE001 - informational only)
        return None


def status(api: Any, run_id: str) -> dict[str, Any]:
    """Where a framing run stands: the step, the proposed parts once it has them, and what was started."""
    ctx = api._ctx(run_id)
    events = ctx.log.events()
    if not is_framing(events):
        raise EngineError("frame.not_framing", f"run {run_id} is not a framing run")
    st = api.status(run_id)
    step = ctx.log.state().step(FRAME_STEP)
    sel = ctx.record().last("framing_selected")
    out: dict[str, Any] = {
        "framing": run_id, "state": st["state"], "step": step.state, "words": None,
        "pending_decisions": st["pending_decisions"], "needs_owner": st["needs_owner"], "ready": st["ready"],
        **({"news": st["news"]} if st.get("news") else {}), **proposed_plan(api, ctx),
    }
    out["words"] = run_words(ctx)
    if step.state == "awaiting_human" or sel is not None:
        fo = frame_output(ctx, step.attempt)
        out["goal"] = fo.get("goal")
        out["parts"] = fo.get("parts") or []
        out["assumptions"] = fo.get("assumptions") or []
        if ideas := run_ideas(ctx):
            out["ideas"] = idea_view(ideas, fo)
    if sel is not None:
        out.update(selected=sel.data.get("selected"), runs=sel.data.get("runs"), gaps=sel.data.get("gaps"))
        if sel.data.get("plan"):
            out["plan"] = sel.data["plan"]["path"]
        out["next"] = "framing finished"
    elif step.state == "awaiting_human":
        first = (f"tell the owner what was worked out (the choice's `briefing`), then offer the open questions one at a time (any may stay open; "
                 f"`baton decide {run_id} frame answer`), then " if _left_open(ctx) else "tell the owner what was worked out (the choice's `briefing`), then ")
        out["next"] = (f"{first}confirm the goal, let them choose parts, confirm back, then "
                       f"`baton decide {run_id} frame select --items <ids> --note \"<their words>\"`")
    elif step.state == "escalated":
        out["next"] = "the framing step needs the owner (see pending_decisions)"
    else:
        out["next"] = f"dispatch the framing step (`baton eligible {run_id} frame`)"
    return out
