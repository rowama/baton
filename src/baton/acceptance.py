"""Deferred acceptance of records: the declaration and its validation (§5.1; Decisions 0230, 0233, 0238).

A ``project_outputs`` entry with ``accept`` is handed on only once the recipe's authorization step accepts the checked
version. Until then the producing run keeps a recoverable draft. This module resolves the declaration against the
recipe:

* ``problems`` is the loader's check. References must resolve. The order must run from the producer through the
  amending writers and the final checks to the authorization step. Each check must block and read the saved draft
  (``candidate.<role>``). The owner's gate must be a blocking human gate on the authorization step. Outputs accepted
  together must share the authorization and the owner requirement and be active together. Whenever a writer can update
  the record, under any rating, record selection, owner's answer, missing record or expiring wait, its checks and
  approval must run too. A draft's path may not be shared with a record handed on at once.
* ``describe`` is the effective declaration for inspection before a run (``plan``).

Nothing here reads a run; the engine works from the event log.
"""

from __future__ import annotations

import itertools
from pathlib import Path
from typing import Any, Iterator

from . import refs, tailoring
from .corrections import Index, _cx_combinations, resolve_gate
from .models import Group, ProjectOutput, Recipe, Step

#: More optional records than this are checked at every selection of one record and its requirements, and at all of them.
_MAX_EXHAUSTIVE = 10


def producer_of(out: ProjectOutput) -> str:
    """The top-level step an output names in ``from``."""
    return out.from_.removeprefix("steps.").split(".", 1)[0]


def is_workspace(out: ProjectOutput) -> bool:
    return out.from_.endswith(".workspace")


def writers(recipe: Recipe, out: ProjectOutput) -> list[str]:
    """The steps that may change a deferred record before its final checks: its producer, then ``amend_by``."""
    return [producer_of(out)] + [a for a in out.amend_by if a != producer_of(out)]


def sets(recipe: Recipe) -> dict[str, list[ProjectOutput]]:
    """The deferred outputs by acceptance set: a ``together`` key holds its members; an independent output is its own
    set, keyed by its role."""
    out: dict[str, list[ProjectOutput]] = {}
    for o in recipe.deferred_outputs():
        assert o.accept is not None
        out.setdefault(o.accept.together or o.role, []).append(o)
    return out


def set_at(recipe: Recipe, key: str) -> str | None:
    """The step a set is accepted at."""
    members = sets(recipe).get(key) or []
    return members[0].accept.at if members and members[0].accept else None


def set_of(recipe: Recipe, role: str) -> tuple[str, list[ProjectOutput]] | None:
    for key, members in sets(recipe).items():
        if any(m.role == role for m in members):
            return key, members
    return None


# ---------------------------------------------------------------------------
# Conditions: when a node or gate applies
# ---------------------------------------------------------------------------


def _selections(recipe: Recipe) -> list[set[str]]:
    """Every selection of optional records a workstream can keep: closed under ``requires``."""
    optional = sorted(recipe.optional_roles())

    def closed(s: set[str]) -> bool:
        return all(set(recipe.record_requires(r)) <= s for r in s)

    if len(optional) <= _MAX_EXHAUSTIVE:
        cands = [set(c) for n in range(len(optional) + 1) for c in itertools.combinations(optional, n)]
    else:  # too many to enumerate: none, all, and each record with what it requires
        cands = [set(), set(optional)]
        for r in optional:
            s, todo = set(), [r]
            while todo:
                x = todo.pop()
                if x not in s:
                    s.add(x)
                    todo += recipe.record_requires(x)
            cands.append(s)
    return [s for s in cands if closed(s)]


def _chain(ix: Index, node_id: str) -> tuple[Any, ...]:
    a = ix.at[node_id]
    return (*a.chain, a.node)


def _applies(ix: Index, node_id: str, gate: Any, ratings: dict[str, str] | None, selection: set[str], intrinsic: set[str]) -> bool:
    """Whether a node (and its gate) applies at these ratings and this record selection."""
    if not ix.gates_applies(node_id, gate, ratings):
        return False
    active = selection | intrinsic
    fors = [n.for_ for n in _chain(ix, node_id) if n.for_] + ([gate.for_] if gate is not None and gate.for_ else [])
    return all(any(r in active for r in lst) for lst in fors)


def _when_unbound(ix: Index, node_id: str, gate: Any = None) -> list[set[str]]:
    out = [set(n.when_unbound) for n in _chain(ix, node_id) if n.when_unbound]
    if gate is not None and gate.when_unbound:
        out.append(set(gate.when_unbound))
    return out


def _may_expire(ix: Index, node_id: str) -> bool:
    node = ix.node(node_id)
    return isinstance(node, Step) and node.wait is not None and node.wait.on_expire == "skip"


def _reads(step: Step, kind: str, role: str) -> tuple[bool, bool]:
    """``(reads it, reads it as a required input)`` for ``candidate.<role>`` or ``project.<role>``."""
    found = required = False
    for inp in step.inputs:
        try:
            ref = refs.parse(inp.from_)
        except refs.RefSyntaxError:  # expected: the loader already reported the malformed reference
            continue
        if ref.kind == kind and ref.name == role:
            found = True
            required = required or inp.required
    return found, required


# ---------------------------------------------------------------------------
# The loader's check
# ---------------------------------------------------------------------------


def problems(recipe: Recipe) -> Iterator[tuple[str, str, str]]:
    """``(code, where, message)`` for every problem with the recipe's deferred records."""
    marked = [(i, o) for i, o in enumerate(recipe.project_outputs) if o.accept is not None or o.amend_by]
    if not marked and not _candidate_readers(recipe):
        return
    ix = Index(recipe)
    combos = _cx_combinations(recipe)
    selections = _selections(recipe)
    intrinsic = recipe.intrinsic_roles()
    for i, o in marked:
        yield from _output_problems(ix, recipe, o, f"project_outputs[{i}]", combos, selections, intrinsic)
    yield from _set_problems(recipe, selections, intrinsic)
    yield from _reader_problems(ix, recipe)
    yield from _path_problems(recipe)


def _output_problems(ix: Index, recipe: Recipe, o: ProjectOutput, w: str, combos: list[dict[str, str] | None],
                     selections: list[set[str]], intrinsic: set[str]) -> Iterator[tuple[str, str, str]]:
    producer = producer_of(o)
    if not isinstance(ix.node(producer), Step) or ix.at[producer].chain:
        return  # the loader reported the bad source
    if o.amend_by and o.accept is None:
        yield "acceptance.amend_without_accept", f"{w}.amend_by", f"record {o.role!r} is handed on when {producer} passes; " \
                                                                  "only a record with accept can name other writers"
    if o.amend_by and not is_workspace(o):
        yield "acceptance.amend_not_workspace", f"{w}.amend_by", f"record {o.role!r} is a returned artifact: revise its producer " \
                                                                 "to replace it; only a workspace record names amend_by"
    good_writers = [producer]
    for k, a in enumerate(o.amend_by):
        aw = f"{w}.amend_by[{k}]"
        node = ix.node(a)
        if a in o.amend_by[:k] or a == producer:
            yield "acceptance.amend_duplicate", aw, f"{a!r} is already a writer of {o.role!r}"
        elif not isinstance(node, Step):
            yield "acceptance.unknown_step", aw, f"amend_by names {a!r}, which is not a step of this recipe"
        elif node.workspace != "write":
            yield "acceptance.amend_not_writer", aw, f"step {a!r} does not write the workspace (workspace: write), so it cannot change {o.role!r}"
        elif producer not in ix.ups(a):
            yield "acceptance.order", aw, f"step {a!r} does not come after {producer!r}, which produces {o.role!r}"
        else:
            good_writers.append(a)
    acc = o.accept
    if acc is None:
        return
    at = ix.node(acc.at)
    if at is None:
        yield "acceptance.unknown_step", f"{w}.accept.at", f"accept.at names {acc.at!r}, which is not a step of this recipe"
        return
    if isinstance(at, Group) or ix.at[acc.at].chain:
        yield "acceptance.at_not_top_step", f"{w}.accept.at", f"{acc.at!r} is " + (
            "a group" if isinstance(at, Group) else "inside a group") + ": a record is accepted at one top-level step, answered once"
        return
    if producer not in ix.ups(acc.at):
        yield "acceptance.order", f"{w}.accept.at", f"{acc.at!r} does not come after {producer!r}, which produces {o.role!r}"
        return
    required: list[tuple[str, Any, str]] = []  # (step, gate, where) that must run whenever a writer can update the record
    for k, c in enumerate(acc.checks):
        cw = f"{w}.accept.checks[{k}]"
        node = ix.node(c.step)
        if not isinstance(node, Step):
            yield "acceptance.unknown_step", f"{cw}.step", f"a check names {c.step!r}, which is not a step of this recipe"
            continue
        gi, why = resolve_gate(node, c.gate)
        if gi is None:
            yield ("acceptance.ambiguous_gate" if why and "gates: name one" in why else "acceptance.unknown_gate"), f"{cw}.gate", why or ""
            continue
        gate = node.gates[gi]
        if gate.advisory:
            yield "acceptance.check_advisory", f"{cw}.gate", f"gate {gi} of {c.step} is advisory: it never holds the work, so it cannot clear {o.role!r}"
            continue
        if ix.at[c.step].chain:
            yield "acceptance.check_in_group", f"{cw}.step", f"{c.step!r} is inside a group: a final check is a top-level step that reads the finished draft"
            continue
        late = [x for x in good_writers if ix.top(x) not in ix.ups(c.step)]
        if late:
            yield "acceptance.order", f"{cw}.step", f"{c.step!r} does not come after {', '.join(late)}, which can still change {o.role!r}"
            continue
        if c.step != acc.at and c.step not in ix.ups(acc.at):
            yield "acceptance.order", f"{cw}.step", f"{c.step!r} does not come before {acc.at!r}, which accepts {o.role!r}"
            continue
        reads, req = _reads(node, "candidate", o.role)
        if not req:
            old, _ = _reads(node, "project", o.role)
            why = (f"reads candidate.{o.role} only as an optional input" if reads else
                   f"reads project.{o.role}, the version before this run's work, not candidate.{o.role}" if old else
                   f"does not read candidate.{o.role}")
            yield "acceptance.check_not_on_candidate", f"{cw}.step", (
                f"{c.step!r} {why}: a final check takes the saved draft as a required input, so it checks what will be handed on")
            continue
        required.append((c.step, gate, cw))
    if acc.owner_gate is not None:
        gi, why = resolve_gate(at, acc.owner_gate)
        if gi is None:
            yield ("acceptance.ambiguous_gate" if why and "gates: name one" in why else "acceptance.unknown_gate"), f"{w}.accept.owner_gate", why or ""
        else:
            gate = at.gates[gi]
            if gate.type != "human" or gate.advisory:
                yield "acceptance.owner_gate_not_human", f"{w}.accept.owner_gate", (
                    f"gate {gi} of {acc.at} is " + ("advisory" if gate.type == "human" else f"a {gate.type} gate") +
                    ": the owner's approval is a blocking human gate on the step that accepts the record")
            else:
                required.append((acc.at, gate, f"{w}.accept.owner_gate"))
    if not acc.checks and acc.owner_gate is None:
        yield "acceptance.nothing_checks", f"{w}.accept", f"record {o.role!r} names no check and no owner's approval; " \
                                                          "omit accept to hand it on when its producer passes"
    required.append((acc.at, None, f"{w}.accept.at"))
    yield from _coverage(ix, o, good_writers, required, combos, selections, intrinsic)


def _coverage(ix: Index, o: ProjectOutput, writers_: list[str], required: list[tuple[str, Any, str]],
              combos: list[dict[str, str] | None], selections: list[set[str]], intrinsic: set[str]) -> Iterator[tuple[str, str, str]]:
    """Whenever a writer can update the record, every required check, the owner's gate and the authorization run."""
    reported: set[str] = set()
    for step, gate, where in required:
        what = f"{step}" + (f" ({gate.type} gate)" if gate is not None else "")
        if _may_expire(ix, step):
            yield "acceptance.check_can_skip", where, f"{what} waits and may be skipped when its wait expires; an update to {o.role!r} could then go unchecked"
            continue
        for wr in writers_:
            extra = ix.only_ifs(step) - ix.only_ifs(wr)
            if extra:
                yield "acceptance.coverage", where, f"{what} runs only when the owner answers {', '.join(sorted(extra))}, but {wr} " \
                                                    f"can update {o.role!r} without it"
                break
            theirs = _when_unbound(ix, wr)
            if any(not any(t <= mine for t in theirs) for mine in _when_unbound(ix, step, gate)):
                yield "acceptance.coverage", where, f"{what} runs only while a record is missing, but {wr} can update {o.role!r} when it is there"
                break
            bad = next(((rt, sel) for rt in combos for sel in selections
                        if (o.role in sel or o.role in intrinsic) and _applies(ix, wr, None, rt, sel, intrinsic)
                        and not _applies(ix, step, gate, rt, sel, intrinsic)), None)
            if bad is not None and where not in reported:
                rt, sel = bad
                at = ", ".join(x for x in (f"at {tailoring.describe(rt)}" if rt else "", f"with records {', '.join(sorted(sel))}"
                                           if sel != set() and len(sel) < len(ix.recipe.optional_roles()) else "") if x) or "in some runs"
                yield "acceptance.coverage", where, f"{at}, {wr} can update {o.role!r} but {what} is skipped"
                reported.add(where)
                break


def _set_problems(recipe: Recipe, selections: list[set[str]], intrinsic: set[str]) -> Iterator[tuple[str, str, str]]:
    index = {o.role: i for i, o in enumerate(recipe.project_outputs)}
    for key, members in sets(recipe).items():
        if len(members) < 2:
            continue
        first = members[0].accept
        assert first is not None
        for m in members[1:]:
            assert m.accept is not None
            if m.accept.at != first.at or str(m.accept.owner_gate) != str(first.owner_gate):
                yield "acceptance.together_mismatch", f"project_outputs[{index[m.role]}].accept", (
                    f"{m.role!r} and {members[0].role!r} are accepted together ({key}): they share the step that accepts them "
                    "and the owner's approval")
        for sel in selections:
            active = [m.role for m in members if m.role in sel or m.role in intrinsic]
            if active and len(active) < len(members):
                rest = [m.role for m in members if m.role not in active]
                yield "acceptance.together_partial", f"project_outputs[{index[members[0].role]}].accept.together", (
                    f"set {key!r} can be partly active: a workstream may keep {', '.join(active)} without {', '.join(rest)}; "
                    "records accepted together are kept together (requires)")
                break


def _candidate_readers(recipe: Recipe) -> list[tuple[Step, str, str]]:
    """``(step, input name, role)`` for each input that reads ``candidate.<role>``."""
    out = []

    def walk(nodes: list[Any]) -> None:
        for n in nodes:
            if isinstance(n, Group):
                walk(n.steps)
                continue
            for inp in n.inputs:
                try:
                    ref = refs.parse(inp.from_)
                except refs.RefSyntaxError:  # expected: reported by the loader
                    continue
                if ref.kind == "candidate":
                    out.append((n, inp.name, ref.name or ""))

    walk(recipe.steps)
    return out


def _reader_problems(ix: Index, recipe: Recipe) -> Iterator[tuple[str, str, str]]:
    """A draft is read only after every one of its writers has finished."""
    for step, name, role in _candidate_readers(recipe):
        o = next((x for x in recipe.deferred_outputs() if x.role == role), None)
        if o is None:
            continue  # ref.unknown_candidate
        ups = ix.ups(step.id)
        late = [x for x in writers(recipe, o) if x in ix.at and ix.top(x) not in ups]
        if late:
            yield "acceptance.candidate_too_early", f"{step.id}.inputs.{name}", (
                f"{step.id!r} reads candidate.{role} before {', '.join(late)} has finished writing it; depend on "
                + ("its group" if any(ix.at[x].chain for x in late) else "it"))


def _template(recipe: Recipe, o: ProjectOutput) -> str | None:
    if o.path is not None:
        return o.path
    sid, _, name = o.from_.removeprefix("steps.").partition(".artifacts.")
    node = next((n for n in recipe.steps if n.id == sid), None)
    art = next((a for a in getattr(node, "artifacts", []) if a.name == name), None)
    return art.publish.to if art is not None and art.publish is not None else None


def _norm(t: str) -> str:
    return t.replace("\\", "/").strip().strip("/")


def _path_problems(recipe: Recipe) -> Iterator[tuple[str, str, str]]:
    """A draft's path is never a record handed on at once, nor any other published artifact's target."""
    deferred = [(i, o, _template(recipe, o)) for i, o in enumerate(recipe.project_outputs) if o.accept is not None]
    immediate: list[tuple[str, str]] = [(o.role, t) for o in recipe.project_outputs if o.accept is None and (t := _template(recipe, o))]
    own = {(producer_of(o), o.from_.partition(".artifacts.")[2]) for o in recipe.deferred_outputs() if not is_workspace(o)}

    def walk(nodes: list[Any]) -> None:
        for n in nodes:
            if isinstance(n, Group):
                walk(n.steps)
                continue
            for a in n.artifacts:
                if a.publish is not None and (n.id, a.name) not in own:
                    immediate.append((f"{n.id}.{a.name}", a.publish.to))

    walk(recipe.steps)
    for i, o, t in deferred:
        if t is None:
            continue
        mine = _norm(t)
        for what, other in immediate:
            theirs = _norm(other)
            if mine == theirs or mine.startswith(theirs + "/") or theirs.startswith(mine + "/"):
                yield "acceptance.path_shared", f"project_outputs[{i}]", (
                    f"{o.role!r} is kept at {t}, where {what} is published as soon as its step passes; a draft's path is its own")
                break


# ---------------------------------------------------------------------------
# Inspection before a run (plan)
# ---------------------------------------------------------------------------


def describe(recipe: Recipe) -> list[dict[str, Any]]:
    """Each deferred record as it resolves: who writes it, the checks it needs, where it is accepted and with what."""
    out = []
    by_id = {}

    def walk(nodes: list[Any]) -> None:
        for n in nodes:
            by_id[n.id] = n
            if isinstance(n, Group):
                walk(n.steps)

    walk(recipe.steps)
    groups = sets(recipe)
    for o in recipe.deferred_outputs():
        acc = o.accept
        assert acc is not None
        checks = []
        for c in acc.checks:
            node = by_id.get(c.step)
            gi = resolve_gate(node, c.gate)[0] if isinstance(node, Step) else None
            checks.append({"step": c.step, "gate": gi, "gate_type": node.gates[gi].type if gi is not None else None})
        at = by_id.get(acc.at)
        og = resolve_gate(at, acc.owner_gate)[0] if acc.owner_gate is not None and isinstance(at, Step) else None
        key = acc.together or o.role
        d = {"role": o.role, "producer": producer_of(o), "amend_by": list(o.amend_by), "checks": checks, "at": acc.at,
             "owner_gate": og, "together": acc.together, "members": [m.role for m in groups.get(key, [o])],
             **({"bundle": True} if o.bundle else {})}
        d["text"] = sentence(d)
        out.append(d)
    return out


def sentence(d: dict[str, Any]) -> str:
    """One plain line: "package: written by generate, then examples, implement; checked by inspect gate 0
    (program_verdict); handed on at accept with the owner's approval, together with ledger"."""
    by = d["producer"] + (f", then {', '.join(d['amend_by'])}" if d["amend_by"] else "")
    checks = "; ".join(f"{c['step']} gate {c['gate']} ({c['gate_type']})" for c in d["checks"])
    others = [m for m in d["members"] if m != d["role"]]
    return (f"{d['role']}: written by {by}" + (f"; checked by {checks}" if checks else "") + f"; handed on at {d['at']}"
            + (f" with the owner's approval (gate {d['owner_gate']})" if d["owner_gate"] is not None else " once its checks pass")
            + (f", together with {', '.join(others)}" if others else ""))


# ---------------------------------------------------------------------------------------------------
# At run time: the saved draft (§10.4; Decisions 0230, 0233, 0238)
# ---------------------------------------------------------------------------------------------------
#
# Events (§8.2), on the writing step's path:
#
# * ``record_candidate``: one per pass of a writer of a deferred record (its producer or an ``amend_by`` step),
#   recorded before anything reads it. ``role``, ``path``, ``step`` (the writer's path), ``attempt``, ``passed_seq``,
#   ``producer``, ``base`` (the version the run started from: ``{version, sha256}`` or ``{version, tree, commit}``, or
#   ``None`` when it establishes the record), ``predecessor`` (the previous candidate's seq, or ``None``), ``changed``
#   (against the predecessor, else the base), ``format?`` and the content: ``sha256`` (in the run's CAS) for a file,
#   ``tree``, ``commit`` and ``ref`` (``refs/baton/candidates/<run>/<role>/<n>``, kept reachable) for a bundle, or
#   ``absent: true`` when there is nothing yet. ``grant_seq`` names a bundle's write grant.

CANDIDATE_REF = "refs/baton/candidates"


def _step_id(path: str) -> str:
    return path.rsplit("/", 1)[-1]


def candidates(events: list[Any], role: str) -> list[Any]:
    """This run's saved drafts of ``role``, oldest first."""
    return [e for e in events if e.type == "record_candidate" and e.data.get("role") == role]


def latest_candidate(events: list[Any], role: str) -> Any | None:
    found = candidates(events, role)
    return found[-1] if found else None


def record_candidates(ctx: Any) -> int:
    """Save the draft each writer of a deferred record left when it passed, once per pass; the number recorded."""
    recipe = ctx.recipe.recipe
    outs = recipe.deferred_outputs()
    if not outs:
        return 0
    events = ctx.log.events()
    done = {(e.data.get("role"), e.data.get("passed_seq")) for e in events if e.type == "record_candidate"}
    n = 0
    for o in outs:
        ids = set(writers(recipe, o))
        for e in events:
            if e.type == "step_passed" and _step_id(e.step_path) in ids and (o.role, e.seq) not in done:
                _capture(ctx, o, e)
                n += 1
    return n


def base_of(ctx: Any, o: ProjectOutput) -> dict[str, Any] | None:
    """The accepted version this run's draft of ``o`` starts from: the one it bound, else the latest accepted one."""
    from . import bundles
    from .documents import accepted_bytes, collect

    if not o.bundle:  # a merge gave this run a newer version to start from (§8.9 output_held)
        from .handoff import seen

        version, sha = seen(ctx, o.role, _target(ctx, o))
        if sha is not None and any(e.type == "output_held" and e.data.get("role") == o.role for e in ctx.log.events()):
            return {"version": version, "sha256": sha}
    ev = ctx.record().binding(o.role)
    if ev is not None:
        if ev.data.get("bundle"):
            b = ev.data["bundle"]
            return {"version": b.get("version"), "tree": b.get("tree"), "commit": b.get("commit")}
        docs = ev.data.get("documents") or []
        if len(docs) == 1:
            return {"version": docs[0].get("version"), "sha256": docs[0].get("sha256")}
    target = _target(ctx, o)
    if target is None:
        return None
    if o.bundle:
        b = bundles.by_path(bundles.register(ctx.store), target)
        acc = b.accepted if b is not None else None
        return {"version": acc["version"], "tree": acc["tree"], "commit": acc["commit"]} if acc else None
    doc = collect(ctx.store).get(target)
    if doc is None:
        return None
    content = accepted_bytes(ctx.store, doc.latest)
    if content is None:
        return None
    return {"version": len(doc.versions), "sha256": ctx.log.cas.put(content)}


def _target(ctx: Any, o: ProjectOutput) -> str | None:
    """Where a deferred record lives in this project: its workspace path, or its artifact's ``publish.to``, rendered."""
    from .publish import PublishError, render_target

    template = _template(ctx.recipe.recipe, o)
    if template is None:
        return None
    try:
        return render_target(ctx, template)
    except PublishError:  # expected: an unmapped paths key; start's configuration check names it
        return None


def _capture(ctx: Any, o: ProjectOutput, passed: Any) -> None:
    from . import bundles
    from .handoff import _commit_sha, format_of, held_leases
    from .publish import project_root

    events = ctx.log.events()
    prev = latest_candidate(events, o.role)
    base = base_of(ctx, o)
    target = _target(ctx, o)
    root = project_root(ctx)
    data: dict[str, Any] = {"role": o.role, "path": target, "step": passed.step_path, "attempt": passed.attempt, "passed_seq": passed.seq,
                            "producer": producer_of(o), "base": base, "predecessor": prev.seq if prev is not None else None,
                            **format_of(o)}
    before = prev.data if prev is not None and not prev.data.get("absent") else base
    if o.bundle:
        reported = _commit_sha(ctx, passed)
        head = bundles.head(root)
        tree = bundles.tree_at(root, head, target) if target else None
        commit = reported if reported and target and bundles.tree_at(root, reported, target) == tree else head
        if tree is None:
            data.update(_carry(before, ("tree", "commit")))
        else:
            data.update(tree=tree, commit=commit, changed=not (before and before.get("tree") == tree))
            if data["changed"]:
                ref = f"{CANDIDATE_REF}/{ctx.run_id}/{o.role}/{len(candidates(events, o.role)) + 1}"
                bundles.write_ref(root, ref, commit)
                data["ref"] = ref
        lease = held_leases(events).get(o.role)
        if lease is not None and lease.data.get("grant"):
            data["grant_seq"] = lease.seq
    elif is_workspace(o):
        full = root / target if target else None
        if full is None or not full.is_file():
            data.update(_carry(before, ("sha256",)))
        else:
            sha = ctx.log.cas.put(full.read_bytes())
            data.update(sha256=sha, changed=not (before and before.get("sha256") == sha))
    else:
        name = o.from_.partition(".artifacts.")[2]
        reg = (passed.data.get("artifacts") or {}).get(name)
        if reg is None or not reg.get("sha256"):  # declared unchanged: the draft stays what it was
            data.update(_carry(before, ("sha256",)))
        else:
            data.update(sha256=reg["sha256"], changed=not (before and before.get("sha256") == reg["sha256"]))
    ctx.log.append("record_candidate", step_path=passed.step_path, data=data)


def _carry(before: dict[str, Any] | None, keys: tuple[str, ...]) -> dict[str, Any]:
    """Nothing new to save: the draft stays the previous one (or the base), unchanged; absent when there is none."""
    if before is None or not all(before.get(k) for k in keys[:1]):
        return {"absent": True, "changed": False}
    return {**{k: before[k] for k in keys if before.get(k)}, "changed": False}


def candidate_input(ctx: Any, name: str, raw: str, role: str) -> Any:
    """``candidate.<role>``: this run's latest saved draft of a deferred record, as a file or a folder (§5.2)."""
    import hashlib
    from pathlib import PurePosixPath

    from . import bundles
    from .packet import EngineError, _Resolved, _Unresolvable

    o = next((x for x in ctx.recipe.recipe.deferred_outputs() if x.role == role), None)
    if o is None:
        raise _Unresolvable(f"{role!r} is not a record this run hands on once accepted")
    events = ctx.log.events()
    ev = latest_candidate(events, role)
    d: dict[str, Any] | None = ev.data if ev is not None and not ev.data.get("absent") else None
    src: dict[str, Any] = {"kind": "candidate", "role": role}
    if d is not None:
        src.update(event=ev.seq, step=d.get("step"), attempt=d.get("attempt"))
    else:
        d = base_of(ctx, o)  # nothing saved in this run: the version it started from (a member carried unchanged)
        if d is None:
            raise _Unresolvable(f"no draft of {role} has been saved yet, and it has no accepted version")
        src.update(base_version=d.get("version"))
    if o.bundle:
        root = ctx.store.root
        if not bundles.has_object(root, d["tree"]):
            raise EngineError("bundle.objects_missing", f"the saved draft of {role} (tree {d['tree']}) is not in this repository")
        src.update(tree=d["tree"], commit=d.get("commit"))
        return _Resolved(name, raw, "dir", name, b"", None, source=src, files=bundles.read_tree(root, d["tree"]))
    content = ctx.log.cas.read(d["sha256"])
    assert hashlib.sha256(content).hexdigest() == d["sha256"]
    src.update(sha256=d["sha256"])
    suffix = PurePosixPath(_target(ctx, o) or "").suffix
    return _Resolved(name, raw, "file", f"{name}{suffix}", content, o.media_type, source=src)


def accepted_roles(events: list[Any]) -> set[str]:
    """The deferred roles a ``records_accepted`` event of this run accepted after their latest draft."""
    out: set[str] = set()
    for e in events:
        if e.type == "record_candidate" and e.data.get("changed"):
            out.discard(e.data["role"])
        elif e.type == "records_accepted":
            out |= {m.get("role") for m in e.data.get("members") or []}
    return out


def unresolved(ctx: Any) -> list[str]:
    """The active deferred records this run still owes a decision on: neither accepted since their latest draft nor
    handed on unchanged. They hold the run's completion (§8.7)."""
    events = ctx.log.events()
    done = accepted_roles(events)
    unchanged: set[Any] = set()
    for e in events:
        if e.type == "record_candidate" and e.data.get("changed"):  # work a re-triage or a revision brought back changed it since
            unchanged.discard(e.data["role"])
        elif e.type == "output_unchanged":
            unchanged.add(e.data.get("role"))
    return [o.role for o in ctx.recipe.recipe.deferred_outputs() if o.role not in done and o.role not in unchanged]


# ---------------------------------------------------------------------------------------------------
# At run time: accepting the exact checked version (§10.4; Decisions 0230, 0233, 0238)
# ---------------------------------------------------------------------------------------------------
#
# * ``human_gate_opened`` on the accepting step's owner gate carries ``accepts [{set, members [{role, draft}]}]``: the
#   exact drafts the owner is asked about. The request id includes it (``interactions.request_id``), so an answer to
#   an earlier draft is stale.
# * ``packet_built`` carries ``candidates {role: draft}`` for a step reading ``candidate.<role>``: what it checked.
# * ``records_accepted``: one per set and authorizing pass. ``set``, ``identity``, ``at``, ``at_passed_seq``,
#   ``members [{role, path, kept (changed | carried), base, draft, sha256 | tree, commit, version, bundle?, established?,
#   format?, standing}]``, ``evidence [{step, gate, attempt, passed_seq}]``, ``owner?`` ``{step, attempt, decision_seq}``.
#   Documents, bundles, continuity and producer hints derive accepted versions from it.
# * ``acceptance_held``: a set whose authorizing step passed but whose evidence does not cover the current drafts:
#   ``set``, ``at_passed_seq``, ``reasons``. Once per pass; the run does not complete.
#
# A *draft* identifies a member's content: ``{"event": <record_candidate seq>}`` for a saved draft, or
# ``{"base_version": <n>}`` for a member this run left as it was.


def _active_sets(recipe: Recipe) -> dict[str, list[ProjectOutput]]:
    return sets(recipe)


def member_draft(ctx: Any, events: list[Any], o: ProjectOutput) -> tuple[dict[str, Any] | None, dict[str, Any] | None]:
    """``(draft id, content)`` of a member now: its latest saved draft, else the version the run started from."""
    ev = latest_candidate(events, o.role)
    if ev is not None and not ev.data.get("absent"):
        return {"event": ev.seq}, ev.data
    base = base_of(ctx, o)
    if base is None:
        return None, None
    return {"base_version": base.get("version")}, base


def opening(ctx: Any, step_path: str, gate: int) -> list[dict[str, Any]]:
    """What the owner gate at ``step_path`` accepts: each set and the exact drafts of its members."""
    if "/" in step_path:
        return []
    events = ctx.log.events()
    out = []
    for key, members in _active_sets(ctx.recipe.recipe).items():
        acc = members[0].accept
        if acc is None or acc.at != step_path or acc.owner_gate is None:
            continue
        node = next((n for n in ctx.recipe.recipe.steps if n.id == step_path), None)
        if not isinstance(node, Step) or resolve_gate(node, acc.owner_gate)[0] != gate:
            continue
        out.append({"set": key, "members": [{"role": m.role, "draft": member_draft(ctx, events, m)[0]} for m in members]})
    return out


def checked_drafts(inputs: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
    """For ``packet_built``: the draft each ``candidate.<role>`` input of a packet holds (from its manifest)."""
    out = {}
    for r in inputs:
        s = r.get("source") or {}
        if s.get("kind") == "candidate":
            out[s["role"]] = {"event": s["event"]} if s.get("event") is not None else {"base_version": s.get("base_version")}
    return out


def _last(events: list[Any], etype: str, step_path: str, attempt: int | None = None) -> Any | None:
    return next((e for e in reversed(events) if e.type == etype and e.step_path == step_path
                 and (attempt is None or e.attempt == attempt)), None)


def _job_skipped(ctx: Any, events: list[Any], members: list[ProjectOutput]) -> Any | None:
    """The accepting step's ``step_skipped`` when it and every producer of the set are skipped now, else ``None``."""
    acc = members[0].accept
    assert acc is not None
    states = ctx.log.state()
    if any(states.step(s).state != "skipped" for s in {acc.at, *(producer_of(m) for m in members)}):
        return None
    return _last(events, "step_skipped", acc.at)


def _unchanged_as_skipped(ctx: Any, events: list[Any], key: str, members: list[ProjectOutput], skipped: Any) -> int:
    """Record each member unchanged, once per skip, as for any skipped producer (Decisions 0196 Q9, 0238 item 3, 0247)."""
    if any(e.type == "output_unchanged" and e.data.get("set") == key and e.data.get("skipped_seq") == skipped.seq for e in events):
        return 0
    for m in members:
        ctx.log.append("output_unchanged", step_path=producer_of(m), data={
            "role": m.role, "reason": "skipped", "step": producer_of(m), "set": key, "skipped_seq": skipped.seq,
            **({"path": t} if (t := _target(ctx, m)) else {})})
    return len(members)


def accept_due(ctx: Any) -> int:
    """Accept each set whose authorizing step has passed on evidence covering its current drafts, and record a set whose
    whole job was skipped as unchanged; the events appended."""
    recipe = ctx.recipe.recipe
    groups_ = _active_sets(recipe)
    if not groups_:
        return 0
    n = 0
    for key, members in groups_.items():
        events = ctx.log.events()
        acc = members[0].accept
        assert acc is not None
        if (skipped := _job_skipped(ctx, events, members)) is not None:
            n += _unchanged_as_skipped(ctx, events, key, members, skipped)
            continue
        at_pass = _last(events, "step_passed", acc.at)
        if at_pass is None or any(e.type in ("records_accepted", "output_unchanged") and e.data.get("set") == key
                                  and e.data.get("at_passed_seq") == at_pass.seq for e in events):
            continue  # done for this pass; a held set is checked again each time, as what held it may have been settled
        if any(e.type in ("step_revised", "step_stale") and e.step_path == acc.at and e.seq > at_pass.seq for e in events):
            continue  # the accepting step is to run again
        from .locks import project_lock

        with project_lock(ctx.store.baton):  # one consistent view: no reader starts between the checks and the append
            n += _accept(ctx, key, members, at_pass)
    return n


def _accept(ctx: Any, key: str, members: list[ProjectOutput], at_pass: Any) -> int:
    from . import bundles
    from .documents import collect
    from .handoff import format_of, held_leases, run_workstream
    from .publish import file_sha, project_root

    recipe = ctx.recipe.recipe
    events = ctx.log.events()
    root = project_root(ctx)
    drafts = {m.role: member_draft(ctx, events, m) for m in members}
    changed = []
    for m in members:
        draft, content = drafts[m.role]
        base = base_of(ctx, m)
        same = content is None or (base is not None and ("tree" in content and content.get("tree") == base.get("tree")
                                                          or "sha256" in content and content.get("sha256") == base.get("sha256")))
        if not same:
            changed.append(m.role)
    if not changed:  # nothing to hand on: no version and no decision (Decision 0238 Q3)
        for m in members:
            reason = "unchanged" if drafts[m.role][0] is not None else "not produced"
            ctx.log.append("output_unchanged", step_path=producer_of(m), data={
                "role": m.role, "reason": reason, "step": producer_of(m), "set": key, "at_passed_seq": at_pass.seq,
                **({"path": t} if (t := _target(ctx, m)) else {})})
        return len(members)
    reasons: list[str] = []
    for m in members:
        if drafts[m.role][0] is None:
            reasons.append(f"{m.role} has never been accepted and this work saved no draft of it, so the set cannot be handed on whole")
    # evidence: each check read the current drafts and passed after them
    evidence = []
    checks = {(c.step, resolve_gate(_node(recipe, c.step), c.gate)[0]) for m in members for c in (m.accept.checks if m.accept else [])}
    for step, gate in sorted(checks, key=lambda x: (x[0], x[1] or 0)):
        passed = _last(events, "step_passed", step)
        if passed is None or passed.seq > at_pass.seq:
            reasons.append(f"{step} has not passed on this draft")
            continue
        built = _last(events, "packet_built", step, passed.attempt)
        seen = (built.data.get("candidates") or {}) if built is not None else {}
        stale = [m.role for m in members if m.role in seen and seen[m.role] != drafts[m.role][0]]
        unread = [m.role for m in members if m.accept and any(c.step == step for c in m.accept.checks) and m.role not in seen]
        if stale or unread:
            reasons.append(f"{step} checked " + ("an earlier draft of " + ", ".join(stale) if stale else "without reading " + ", ".join(unread))
                           + "; it must check the current draft")
            continue
        evidence.append({"step": step, "gate": gate, "attempt": passed.attempt, "passed_seq": passed.seq})
    owner = None
    acc = members[0].accept
    assert acc is not None
    if acc.owner_gate is not None:
        gi = resolve_gate(_node(recipe, acc.at), acc.owner_gate)[0]
        opened = next((e for e in reversed(events) if e.type == "human_gate_opened" and e.step_path == acc.at
                       and e.attempt == at_pass.attempt and e.data.get("gate") == gi), None)
        asked = next((a for a in (opened.data.get("accepts") or []) if a.get("set") == key), None) if opened is not None else None
        now = [{"role": m.role, "draft": drafts[m.role][0]} for m in members]
        if asked is None or asked.get("members") != now:
            reasons.append("the owner's approval was given for an earlier draft; the current one needs a fresh answer")
        else:
            dec = next((e for e in events if e.type == "human_decision" and e.step_path == acc.at and e.seq > opened.seq
                        and e.seq < at_pass.seq), None)
            owner = {"step": acc.at, "attempt": at_pass.attempt, **({"decision_seq": dec.seq} if dec is not None else {})}
    from .corrections import unapplied

    if unapplied(events) or any(e.type == "correction_held" for e in events
                                if not any(x.type == "correction_applied" and x.data.get("correction") == e.seq for x in events)):
        reasons.append("a correction of this work is still pending")
    # authority, base, content and the paths it will be handed on at
    out_members = []
    moved: list[tuple[ProjectOutput, dict[str, Any]]] = []
    conflicts: list[dict[str, Any]] = []
    overwrite = {e.data.get("path") for e in events if e.type == "human_decision" and e.data.get("kind") == "acceptance_conflict"
                 and e.data.get("set") == key and e.data.get("at_passed_seq") == at_pass.seq and e.data.get("decision") == "overwrite"}
    reg = bundles.register(ctx.store)
    docs = collect(ctx.store)
    for m in members:
        draft, content = drafts[m.role]
        if content is None:
            continue
        base = base_of(ctx, m)
        target = _target(ctx, m)
        kept = "changed" if m.role in changed else "carried"
        entry: dict[str, Any] = {"role": m.role, "path": target, "kept": kept, "base": base, "draft": draft,
                                 "standing": bool(recipe.is_standing(m)), **format_of(m)}
        if m.bundle:
            b = bundles.by_path(reg, target) if target else None
            current = len(b.versions) if b is not None else None
            if (base or {}).get("version") != current and kept == "changed":
                reasons.append(f"{m.role} moved on to version {current} after this work started from version {(base or {}).get('version')}")
            lease = held_leases(events).get(m.role)
            if kept == "changed" and (lease is None or not lease.data.get("grant")):
                reasons.append(f"this work no longer holds the write grant on {m.role}")
            if b is not None and kept == "changed" and bundles.steward(ctx.store, b) != run_workstream(ctx):
                reasons.append(f"{m.role} is kept by another body of work now")
            if not bundles.has_object(root, content["tree"]):
                reasons.append(f"the saved draft of {m.role} is not in this repository")
            entry.update(tree=content["tree"], commit=content.get("commit"))
            if kept == "changed":
                if b is None:
                    ws = run_workstream(ctx)
                    entry.update(bundle=bundles.new_id(reg, m.role, ws.lstrip("~")), version=1, established={"steward": ws})
                else:
                    entry.update(bundle=b.id, version=len(b.versions) + 1)
            else:
                entry.update(bundle=b.id if b is not None else None, version=(base or {}).get("version"))
        else:
            doc = docs.get(target) if target else None
            current = len(doc.versions) if doc is not None else None
            if kept == "changed" and isinstance(draft, dict) and "event" in draft:
                base = content.get("base")  # what the draft started from, not what is latest now
                entry["base"] = base
            if (base or {}).get("version") != current and kept == "changed":
                reasons.append(f"{m.role} moved on to version {current} after this work started from version {(base or {}).get('version')}")
                if doc is not None and doc.latest.source.get("run") != ctx.run_id:
                    moved.append((m, content))
            if not ctx.log.cas.has(content["sha256"]):
                reasons.append(f"the saved draft of {m.role} is missing from this work's store")
            living = file_sha(root / target) if target else None
            if kept == "changed" and living not in (None, content["sha256"], (base or {}).get("sha256")) and target not in overwrite:
                reasons.append(f"{target} holds other changes than this draft; reconcile them before {m.role} is handed on")
                conflicts.append({"role": m.role, "path": target, "current_sha256": living})
            elif kept == "changed" and target in overwrite:
                entry["overwrote"] = living
            entry.update(sha256=content["sha256"], version=(current or 0) + 1 if kept == "changed" else current)
        out_members.append(entry)
    if reasons and moved:
        return _merge(ctx, key, at_pass, moved, reasons)
    if reasons:
        last = next((e for e in reversed(events) if e.type == "acceptance_held" and e.data.get("set") == key
                     and e.data.get("at_passed_seq") == at_pass.seq), None)
        if last is not None and last.data.get("reasons") == reasons and last.data.get("conflicts") == conflicts:
            return 0
        ctx.log.append("acceptance_held", step_path=acc.at, data={"set": key, "at_passed_seq": at_pass.seq, "reasons": reasons,
                                                                   **({"conflicts": conflicts} if conflicts else {})})
        return 1
    identity = _identity(ctx.run_id, key, at_pass.seq, out_members)
    ctx.log.append("records_accepted", step_path=acc.at, data={
        "set": key, "identity": identity, "at": acc.at, "at_passed_seq": at_pass.seq, "members": out_members, "evidence": evidence,
        **({"owner": owner} if owner else {})})
    finish(ctx)
    return 1


def _node(recipe: Recipe, step_id: str) -> Step:
    def walk(nodes: list[Any]) -> Step | None:
        for n in nodes:
            if n.id == step_id and isinstance(n, Step):
                return n
            if isinstance(n, Group) and (hit := walk(n.steps)) is not None:
                return hit
        return None

    found = walk(recipe.steps)
    assert found is not None, step_id
    return found


def _identity(run_id: str, key: str, at_seq: int, members: list[dict[str, Any]]) -> str:
    import hashlib
    import json

    raw = json.dumps([run_id, key, at_seq, [[m["role"], m.get("sha256") or m.get("tree"), m["kept"]] for m in members]],
                     separators=(",", ":"))
    return "ra_" + hashlib.sha256(raw.encode("utf-8")).hexdigest()[:20]


def finish(ctx: Any) -> int:
    """Carry out what each ``records_accepted`` of this run hands on: a file at its path, a bundle version's ref. Only
    what is missing is done, and a file is written only where it is absent or still holds the draft's base."""
    from . import bundles
    from .publish import file_sha, project_root, write_file

    root = project_root(ctx)
    n = 0
    for e in ctx.log.events():
        if e.type != "records_accepted":
            continue
        for m in e.data.get("members") or []:
            if m.get("kept") != "changed":
                continue
            if m.get("tree"):
                ref = bundles.ref_name(m["bundle"], m["version"])
                if bundles._git(root, "rev-parse", "--verify", "-q", ref).returncode != 0 and m.get("commit"):
                    bundles.write_ref(root, ref, m["commit"])
                    n += 1
            elif m.get("path") and m.get("sha256"):
                full = root / m["path"]
                now = file_sha(full)
                if now == m["sha256"] or not _latest_version(ctx.store, m["path"], m["sha256"]):
                    continue  # done, or a later version is there now: never written over (Decision 0238)
                if now in (None, (m.get("base") or {}).get("sha256"), m.get("overwrote")):
                    write_file(full, ctx.log.cas.read(m["sha256"]))
                    n += 1
    return n


def _merge(ctx: Any, key: str, at_pass: Any, moved: list[tuple[ProjectOutput, dict[str, Any]]], reasons: list[str]) -> int:
    """A competing update (criterion 6): another run handed on a newer version of a file record after this draft started.
    The writer is sent back, not counted, to merge its draft into the newer version (``project.<role>.latest``), and
    the checks after it run again; nothing is handed on meanwhile. A writer inside a group leaves the set held."""
    from . import engine, handoff

    steps = {_step_id(c["step"]) for _m, c in moved}
    if any("/" in c["step"] for _m, c in moved) or len(steps) != 1:
        ctx.log.append("acceptance_held", step_path=at_pass.step_path, data={"set": key, "at_passed_seq": at_pass.seq, "reasons": reasons})
        return 1
    (step,) = steps
    holds = []
    for m, _c in moved:
        h = handoff.moved_on(ctx, m)
        if h is not None:
            holds.append({**h, "step": step, "strategy": ctx.recipe.recipe.output_concurrency(m)})
    if not holds:
        return 0
    for h in holds:
        ctx.log.append("output_held", step_path=step, data={**h, "deferred": True, "set": key})
    reason = "; ".join(handoff.hold_message(h) for h in holds)
    engine._reopen(ctx, step, reason, "runtime", engine._top_dependents(ctx, step), {"after": "output_held", "not_counted": True})
    return 1


def unfinished(ctx: Any) -> list[str]:
    """Paths an accepted set still owes on disk (a copy not yet written, and still the latest version), which hold the
    run's completion until ``finish`` has written them or the owner has settled what is in the way."""
    from . import bundles
    from .publish import file_sha, project_root

    root = project_root(ctx)
    out = []
    for _e, m in accepted_members(ctx.log.events()):
        if m.get("tree"):
            if bundles._git(root, "rev-parse", "--verify", "-q", bundles.ref_name(m["bundle"], m["version"])).returncode != 0:
                out.append(m["path"])
        elif m.get("path") and file_sha(root / m["path"]) != m.get("sha256") and _latest_version(ctx.store, m["path"], m["sha256"]):
            out.append(m["path"])
    return out


def _latest_version(store: Any, path: str, sha: str) -> bool:
    from .documents import collect

    doc = collect(store).get(path)
    return doc is not None and doc.latest.sha256 == sha


def pending(ctx: Any) -> list[dict[str, Any]]:
    """The owner decisions a held set owes: a file in the way of an accepted draft (§10.4; Decision 0238 Q5)."""
    from . import labels

    out = []
    events = ctx.log.events()
    for key, members in _active_sets(ctx.recipe.recipe).items():
        acc = members[0].accept
        at_pass = _last(events, "step_passed", acc.at) if acc is not None else None
        if at_pass is None or any(e.type in ("records_accepted", "output_unchanged") and e.data.get("set") == key
                                  and e.data.get("at_passed_seq") == at_pass.seq for e in events):
            continue
        held = next((e for e in reversed(events) if e.type == "acceptance_held" and e.data.get("set") == key
                     and e.data.get("at_passed_seq") == at_pass.seq), None)
        for c in (held.data.get("conflicts") or []) if held is not None else []:
            out.append({"ref": f"accept:{key}", "step_path": acc.at, "kind": "acceptance_conflict", "path": c["path"], "role": c["role"],
                        "reason": "acceptance_conflict", "reasons": list(held.data.get("reasons") or []),
                        "prompt": f"{c['path']} holds other changes than the {c['role']} you approved. Put it back as it was (then nothing "
                                  "else is needed), or replace it with the approved version?",
                        "options": labels.options("acceptance_conflict", ["overwrite"])})
    return out


def decide(ctx: Any, ref: str, decision: str, note: str, actor: str, extra: dict[str, Any], path: str | None) -> dict[str, Any]:
    """The owner's answer to a held set's conflict: ``overwrite`` the file at its declared path."""
    from .packet import EngineError

    found = [p for p in pending(ctx) if p["ref"] == ref and (path is None or p["path"] == path)]
    if not found:
        raise EngineError("decide.not_pending", f"{ref}: nothing of this set waits for your answer")
    if decision != "overwrite":
        raise EngineError("decide.bad_decision", f"{ref}: the choice is overwrite (or put the file back as it was)")
    if not note.strip():
        raise EngineError("decide.note_required", "replacing a file is the owner's decision; give their words with --note")
    key = ref.removeprefix("accept:")
    at_pass = _last(ctx.log.events(), "step_passed", found[0]["step_path"])
    for p in found:
        ctx.log.append("human_decision", actor=actor, step_path=p["step_path"], data={
            "ref": ref, "kind": "acceptance_conflict", "decision": "overwrite", "set": key, "path": p["path"], "role": p["role"],
            "at_passed_seq": at_pass.seq if at_pass is not None else None, "note": note, **extra})
    return {"path": ", ".join(p["path"] for p in found)}


def accepted_members(events: list[Any]) -> list[tuple[Any, dict[str, Any]]]:
    """``(records_accepted event, member)`` for each member a run's acceptances changed: a new accepted version."""
    return [(e, m) for e in events if e.type == "records_accepted" for m in e.data.get("members") or [] if m.get("kept") == "changed"]


# ---------------------------------------------------------------------------------------------------
# Protected paths (§8.6, §8.9; Decision 0238 Q4)
# ---------------------------------------------------------------------------------------------------
#
# * ``draft_protected``: before a writer of a deferred record is dispatched, under the project lock, once per run and
#   role until the record is accepted or handed on unchanged: ``role``, ``path``, ``bundle`` (whether ``path`` is a
#   directory), ``base``, ``step``, ``attempt``. While it holds, every binding of the path takes the accepted copy,
#   and the path cannot be attested, adopted, ingested or published over by other work.


def _resolved_after(events: list[Any], role: str, seq: int) -> bool:
    return any(e.seq > seq and ((e.type == "records_accepted" and any(m.get("role") == role for m in e.data.get("members") or []))
                                or (e.type == "output_unchanged" and e.data.get("role") == role and e.data.get("set")))
               for e in events)


def protecting(events: list[Any]) -> list[Any]:
    """A run's ``draft_protected`` events still in force (none once the run has ended)."""
    if any(e.type in ("run_completed", "run_abandoned") for e in events):
        return []
    return [e for e in events if e.type == "draft_protected" and not _resolved_after(events, e.data.get("role"), e.seq)]


def protect(ctx: Any, step_path: str, attempt: int) -> int:
    """Protect each deferred record a writer is about to change (the caller holds the project lock)."""
    recipe = ctx.recipe.recipe
    outs = [o for o in recipe.deferred_outputs() if _step_id(step_path) in writers(recipe, o)]
    if not outs:
        return 0
    held = {e.data.get("role") for e in protecting(ctx.log.events())}
    n = 0
    for o in outs:
        if o.role in held:
            continue
        ctx.log.append("draft_protected", step_path=step_path, attempt=attempt, data={
            "role": o.role, "path": _target(ctx, o), "bundle": bool(o.bundle), "base": base_of(ctx, o), "step": step_path})
        n += 1
    return n


def protected(store: Any) -> dict[str, dict[str, Any]]:
    """Every path a draft is in progress at, in the whole project: ``path -> {run, role, bundle}``."""
    out: dict[str, dict[str, Any]] = {}
    for rid in store.run_ids():
        try:
            events = store.run(rid).events()
        except Exception:  # expected: an unreadable run log is reported by check's integrity pass
            continue
        for e in protecting(events):
            if e.data.get("path"):
                out[e.data["path"]] = {"run": rid, "role": e.data.get("role"), "bundle": bool(e.data.get("bundle"))}
    return out


def protected_at(store: Any, rel: str, *, except_run: str | None = None) -> dict[str, Any] | None:
    """The draft in progress at ``rel``, or around it (a bundle's directory), by a run other than ``except_run``."""
    from .bundles import inside, norm

    for path, info in protected(store).items():
        if info["run"] == except_run:
            continue
        if norm(path) == norm(rel) or (info["bundle"] and inside(rel, path)):
            return {"path": path, **info}
    return None


# ---------------------------------------------------------------------------------------------------
# Ending a run with a draft unaccepted (criterion 6; Decision 0238 Q6)
# ---------------------------------------------------------------------------------------------------
#
# * ``draft_released``: when a run ends with a draft still in progress (abandonment, revocation), once per draft:
#   ``role``, ``path``, ``bundle``, ``base``, ``cause``, ``restored`` (the paths put back as accepted), ``uncertain``
#   (why a path was left as it is, for the owner), and for a file ``ref`` (``draft:<run>/<role>``) and ``sha256`` of
#   the edits it saved. A bundle's edits are saved as ``bundle_recovered {cause: draft_released}``.

DRAFT_RECOVERY = "draft:"


def release(ctx: Any, cause: str) -> list[dict[str, Any]]:
    """Save each draft still in progress and put its path back as accepted where that is safe: the writer has stopped,
    and no newer version was handed on since the draft started. Otherwise the path is left and the owner told why."""
    from . import bundles
    from .documents import accepted_bytes, collect
    from .groups import IN_FLIGHT
    from .publish import file_sha, project_root, write_file

    recipe = ctx.recipe.recipe
    events = ctx.log.events()
    root = project_root(ctx)
    state = ctx.log.state()
    out = []
    for e in protecting(events):
        role, path, base = e.data.get("role"), e.data.get("path"), e.data.get("base")
        o = next((x for x in recipe.project_outputs if x.role == role), None)
        if o is None or not path:
            continue
        ids = set(writers(recipe, o))
        busy = sorted(p for p, s in state.steps.items() if s.state in IN_FLIGHT and s.state != "awaiting_human" and _step_id(p) in ids)
        data: dict[str, Any] = {"role": role, "path": path, "bundle": bool(e.data.get("bundle")), "base": base, "cause": cause,
                                "restored": []}
        uncertain = [f"{', '.join(busy)} may still be changing it"] if busy else []
        if e.data.get("bundle"):
            b = bundles.by_path(bundles.register(ctx.store), path)
            if b is None or b.accepted is None:
                data["uncertain"] = ["it has no accepted version to put back; its files are left as they are"]
                ctx.log.append("draft_released", data=data)
                out.append(data)
                continue
            if b.accepted.get("version") != (base or {}).get("version"):
                uncertain.append(f"version {b.accepted.get('version')} was handed on after this draft started")
            edited = bundles.drift(root, b)
            if edited:
                rref = f"{bundles.RECOVERY_PREFIX}/{ctx.run_id}/draft/{role}"
                commit = bundles.save_recovery(root, rref, b, f"baton: {ctx.run_id} draft of {role}, {cause}")
                restored = bundles.restore(root, b) if not uncertain else []
                ctx.log.append("bundle_recovered", data={"bundle": b.id, "ref": rref, "commit": commit, "files": list(edited),
                                                         "base_tree": b.accepted["tree"], "cause": "draft_released", "restored": restored})
                data.update(recovery=rref, restored=restored)
        elif is_workspace(o):
            full = root / path
            living = file_sha(full)
            doc = collect(ctx.store).get(path)
            if (len(doc.versions) if doc is not None else None) != (base or {}).get("version"):
                uncertain.append(f"a newer version of {path} was handed on after this draft started")
            if living is not None and living != (base or {}).get("sha256"):
                data.update(ref=f"{DRAFT_RECOVERY}{ctx.run_id}/{role}", sha256=ctx.log.cas.put(full.read_bytes()))
                if not uncertain:
                    if base is not None and doc is not None:
                        content = accepted_bytes(ctx.store, doc.latest)
                        if content is not None:
                            write_file(full, content)
                            data["restored"] = [path]
                    elif base is None:
                        full.unlink()
                        data["restored"] = [path]
        if uncertain:
            data["uncertain"] = uncertain
        ctx.log.append("draft_released", data=data)
        out.append(data)
    return out


def file_recoveries(store: Any) -> list[dict[str, Any]]:
    """Saved file drafts of ended runs that still wait for the owner (restore or discard), newest last."""
    from .bundles import _project_events, _run_events

    disposed = {e.data.get("ref") for e in _project_events(store) if e.type == "recovery_disposed"}
    out = {}
    for rid, e in _run_events(store):
        if e.type == "draft_released" and e.data.get("ref") and e.data["ref"] not in disposed:
            out[e.data["ref"]] = {"ref": e.data["ref"], "run": rid, "role": e.data.get("role"), "path": e.data.get("path"),
                                  "sha256": e.data.get("sha256"), "cause": e.data.get("cause"), "at": e.ts,
                                  "restored": bool(e.data.get("restored")), "uncertain": e.data.get("uncertain") or []}
    return sorted(out.values(), key=lambda r: r["at"])


def dispose(store: Any, root: Path, ref: str, action: str) -> dict[str, Any]:
    """``restore`` puts a saved file draft back at its path, as work for the next writer to check again (only while no
    draft is in progress there and the file holds its latest accepted version, or is absent); ``discard`` retires it.
    The saved bytes and every record of them are kept. The caller holds the project lock and records the decision."""
    from .documents import collect
    from .packet import EngineError
    from .publish import file_sha, write_file

    rec = next((r for r in file_recoveries(store) if r["ref"] == ref), None)
    if rec is None:
        raise EngineError("recovery.unknown", f"{ref} is not a saved draft waiting for the owner (see `documents`)")
    out: dict[str, Any] = {"path": rec["path"], "run": rec["run"], "role": rec["role"], "sha256": rec["sha256"]}
    if action == "restore":
        draft = protected_at(store, rec["path"])
        if draft is not None:
            raise EngineError("recovery.draft_in_progress", f"run {draft['run']} is drafting {rec['path']} now; restore once it is handed on")
        doc = collect(store).get(rec["path"])
        now = file_sha(root / rec["path"])
        if now is not None and (doc is None or now != doc.latest.sha256):
            raise EngineError("recovery.file_changed", f"{rec['path']} holds changes that are not its accepted version; "
                                                       "put it back as accepted before restoring the saved draft")
        write_file(root / rec["path"], store.run(rec["run"]).cas.read(rec["sha256"]))
        out["written"] = [rec["path"]]
    return out


# ---------------------------------------------------------------------------------------------------
# What the owner sees (§8.2 status; Decision 0238)
# ---------------------------------------------------------------------------------------------------


def view(ctx: Any) -> list[dict[str, Any]]:
    """Each set this run hands on only once accepted: its members (producer, path, the version others use, this run's
    draft), the checks the current draft still needs, the owner's approval, why it is held, and one sentence."""
    from .documents import collect

    recipe = ctx.recipe.recipe
    events = ctx.log.events()
    docs = collect(ctx.store)
    out = []
    for key, members in _active_sets(recipe).items():
        acc = members[0].accept
        if acc is None:
            continue
        rows = []
        for m in members:
            target = _target(ctx, m)
            if m.bundle:
                from . import bundles

                b = bundles.by_path(bundles.register(ctx.store), target) if target else None
                using = b.accepted.get("version") if b is not None and b.accepted else None
            else:
                doc = docs.get(target) if target else None
                using = len(doc.versions) if doc is not None else None
            cand = latest_candidate(events, m.role)
            row: dict[str, Any] = {"role": m.role, "producer": producer_of(m), "path": target, "in_use": using}
            if cand is not None and not cand.data.get("absent"):
                row["draft"] = {"step": cand.data.get("step"), "attempt": cand.data.get("attempt"), "changed": bool(cand.data.get("changed")),
                                "event": cand.seq}
            rows.append(row)
        accepted = [e for e in events if e.type == "records_accepted" and e.data.get("set") == key]
        at_pass = _last(events, "step_passed", acc.at)
        latest_draft = max((r["draft"]["event"] for r in rows if r.get("draft")), default=0)
        remaining = []
        for c in acc.checks:
            p = _last(events, "step_passed", c.step)
            if p is None or p.seq < latest_draft:
                remaining.append({"step": c.step, "gate": c.gate})
        entry: dict[str, Any] = {"set": key, "at": acc.at, "members": rows, "checks_remaining": remaining}
        if acc.owner_gate is not None:
            entry["owner_approval"] = "given" if at_pass is not None and at_pass.seq > latest_draft else "needed"
        if accepted and (not latest_draft or accepted[-1].seq > latest_draft):
            entry["state"] = "accepted"
            entry["accepted"] = [{"role": x.get("role"), "version": x.get("version"), "kept": x.get("kept")}
                                 for x in accepted[-1].data.get("members") or []]
        elif latest_draft:
            entry["state"] = "draft"
        else:
            entry["state"] = "not_started"
        held = next((e for e in reversed(events) if e.type == "acceptance_held" and e.data.get("set") == key), None)
        if held is not None and entry["state"] == "draft" and at_pass is not None and held.data.get("at_passed_seq") == at_pass.seq:
            entry["held"] = list(held.data.get("reasons") or [])
        released = [e.data for e in events if e.type == "draft_released" and e.data.get("role") in {m.role for m in members}]
        if released:
            entry["released"] = [{k: r.get(k) for k in ("role", "path", "restored", "uncertain", "ref", "recovery") if r.get(k)} for r in released]
        entry["text"] = _say(entry)
        out.append(entry)
    return out


def _say(entry: dict[str, Any]) -> str:
    """One sentence for the owner, e.g. "The new package passed inspection. Other jobs still use version 5. ..."."""
    names = [r["role"] for r in entry["members"]]
    what = " and ".join(names) if len(names) < 3 else ", ".join(names[:-1]) + " and " + names[-1]
    using = "; ".join(f"{r['role']} version {r['in_use']}" if r["in_use"] else f"no {r['role']} yet" for r in entry["members"])
    if entry["state"] == "accepted":
        vs = ", ".join(f"{a['role']} version {a['version']}" for a in entry.get("accepted") or [])
        return f"The {what} were checked and handed on together ({vs})." if len(names) > 1 else f"The {what} was checked and handed on ({vs})."
    if entry["state"] == "not_started":
        return f"No new draft of the {what} yet. Other jobs use: {using}."
    parts = []
    if entry["checks_remaining"]:
        parts.append(f"The new draft still needs {', '.join(c['step'] for c in entry['checks_remaining'])}.")
    else:
        parts.append("The new draft passed its checks.")
    parts.append(f"Other jobs still use: {using}.")
    if entry.get("held"):
        parts.append("It is held: " + "; ".join(entry["held"]) + ".")
    elif entry.get("owner_approval") == "needed":
        parts.append(f"Approving this draft at {entry['at']} makes the {what} available" + (" together." if len(names) > 1 else "."))
    if entry.get("released"):
        parts.append("The draft was stopped and saved: " + "; ".join(
            f"{r['path']} " + ("put back as accepted" if r.get("restored") else "left as it is") for r in entry["released"]) + ".")
    return " ".join(parts)
