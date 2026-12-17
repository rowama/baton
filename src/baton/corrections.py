"""Bounded corrections: declared routes and limits (§5.4; Decisions 0227, 0228, 0231, 0235).

A recipe's ``corrections:`` names, for each rule, the outcome that calls for correction (a step's gate and the
outcome that gate reports), where the work goes back to, what is counted, whose work shares the limit, the bound,
and the owner's choices when the bound is reached. This module resolves those declarations against the recipe:

* ``problems`` is the loader's check: references that are unknown or ambiguous, outcomes a gate cannot report,
  destinations that cannot produce replacement work for the source, subjects that cannot be identified, routes a
  rating or an owner's answer can leave without a destination, and cycles whose count could escape the limit.
* ``describe`` is the effective rule for inspection before a run (``plan``, MCP ``plan``, the recipe explorer).

Nothing here reads a run; the engine counts from the event log.

**Boundedness.** The forward dependencies form a DAG (the loader checks it). Declared returns add back edges. A
return consumes the rule's allowance on its subject, so its edge is bounded when the subject keeps its identity
around the cycle and the cycle passes the rule's charging point. Group repeats are bounded by ``max_iterations``.
A route is refused when it can skip its charging point (a review round counted on a writer the return never
reaches), or mint a fresh subject on every pass (a per-item rule returning to work that rebuilds the item list).
Only an explicit owner decision adds permission, so no route can renew its own allowance.
"""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterator

from . import tailoring
from .models import CORRECTION_OUTCOMES, Correction, CorrectionTo, Group, Recipe, Step

#: Gate types a waiver may cover (§9.3), besides a program verdict the recipe declares ``waivable``.
_WAIVABLE = ("script", "review", "findings")

UNIT_TEXT = {
    "review_round": "rounds of review of one submitted draft",
    "gate_failure": "failed checks",
    "owner_send_back": "times the owner sends the work back",
    "rejected_case": "rejected examples per item and case",
}


@dataclass
class _At:
    node: Step | Group
    chain: tuple[Group, ...]  # enclosing groups, outermost first
    siblings: dict[str, Step | Group]


class Index:
    """Every node of a recipe by id (ids are unique in a recipe), with its enclosing groups and its upstream set."""

    def __init__(self, recipe: Recipe):
        self.recipe = recipe
        self.at: dict[str, _At] = {}

        def visit(nodes: list[Any], chain: tuple[Group, ...]) -> None:
            sib = {n.id: n for n in nodes}
            for n in nodes:
                self.at.setdefault(n.id, _At(n, chain, sib))
                if isinstance(n, Group):
                    visit(n.steps, chain + (n,))

        visit(recipe.steps, ())
        self._ups: dict[str, set[str]] = {}

    def node(self, node_id: str) -> Step | Group | None:
        a = self.at.get(node_id)
        return a.node if a else None

    def top(self, node_id: str) -> str:
        a = self.at[node_id]
        return a.chain[0].id if a.chain else node_id

    def ups(self, node_id: str) -> set[str]:
        """Every node this one waits for: its dependencies' closure in its own list, and its enclosing groups'."""
        if node_id in self._ups:
            return self._ups[node_id]
        a = self.at[node_id]
        out: set[str] = set()
        todo = list(a.node.depends_on)
        while todo:
            d = todo.pop()
            if d in out or d not in a.siblings:
                continue
            out.add(d)
            todo += list(a.siblings[d].depends_on)
        for g in a.chain:
            out |= self.ups(g.id)
        self._ups[node_id] = out
        return out

    def downstream(self, node_id: str) -> set[str]:
        """Top-level nodes that wait for this one (directly or not)."""
        return {t.id for t in self.recipe.steps if node_id in self.ups(t.id)}

    def gates_applies(self, node_id: str, gate: Any, ratings: dict[str, str] | None) -> bool:
        a = self.at[node_id]
        nodes = (*a.chain, a.node)
        return all(tailoring.applies(n.applies_to, ratings) for n in nodes) and (gate is None or tailoring.applies(gate.applies_to, ratings))

    def only_ifs(self, node_id: str) -> set[str]:
        a = self.at[node_id]
        return {n.only_if for n in (*a.chain, a.node) if n.only_if}


def resolve_gate(step: Step, spec: int | str) -> tuple[int | None, str | None]:
    """``(index, problem)``: a gate by index, or by type when the step declares exactly one of that type."""
    if isinstance(spec, int) and not isinstance(spec, bool):
        if 0 <= spec < len(step.gates):
            return spec, None
        return None, f"{step.id} has {len(step.gates)} gate(s); there is no gate {spec}"
    s = str(spec).strip()
    if s.isdigit():
        return resolve_gate(step, int(s))
    hits = [i for i, g in enumerate(step.gates) if g.type == s]
    if len(hits) == 1:
        return hits[0], None
    if not hits:
        return None, f"{step.id} declares no {s!r} gate"
    return None, f"{step.id} declares {len(hits)} {s!r} gates: name one by its index ({', '.join(map(str, hits))})"


def _dest_id(t: CorrectionTo) -> str | None:
    return t.step or t.group_entry


def _cx_combinations(recipe: Recipe) -> list[dict[str, str] | None]:
    cx = recipe.complexity
    if cx is None or (cx.levels is None) == (cx.axes is None):
        return [None]
    return list(tailoring.combinations(cx))


def problems(recipe: Recipe) -> Iterator[tuple[str, str, str]]:
    """``(code, where, message)`` for every problem with the recipe's correction rules."""
    if not recipe.corrections:
        return
    ix = Index(recipe)
    seen: set[str] = set()
    combos = _cx_combinations(recipe)
    for k, rule in enumerate(recipe.corrections):
        w = f"corrections[{k}]"
        if rule.id in seen:
            yield "corrections.duplicate_id", f"{w}.id", f"correction rule id {rule.id!r} is used more than once"
        seen.add(rule.id)
        yield from _rule_problems(ix, rule, w, combos)


def _rule_problems(ix: Index, rule: Correction, w: str, combos: list[dict[str, str] | None]) -> Iterator[tuple[str, str, str]]:
    # -- subject ------------------------------------------------------------------
    subj = rule.subject
    subject_node: Step | Group | None = None
    if (subj.step is None) == (subj.group is None):
        yield "corrections.bad_subject", f"{w}.subject", "subject names exactly one of step or group"
    elif subj.step is not None:
        subject_node = ix.node(subj.step)
        if not isinstance(subject_node, Step):
            yield "corrections.unknown_step", f"{w}.subject.step", f"subject names unknown step {subj.step!r}"
            subject_node = None
    else:
        subject_node = ix.node(subj.group or "")
        if not isinstance(subject_node, Group):
            yield "corrections.unknown_step", f"{w}.subject.group", f"subject names unknown group {subj.group!r}"
            subject_node = None
        elif not subject_node.foreach:
            yield ("corrections.subject_unidentifiable", f"{w}.subject.group",
                   f"group {subject_node.id!r} has no foreach: its items have no ids to count against; name a step instead")
            subject_node = None
    if rule.count == "review_round" and subj.group is not None:
        yield "corrections.bad_subject", f"{w}.subject", "review_round counts one writer's drafts: its subject is that writer's step"
    if rule.count == "rejected_case" and subj.step is not None:
        yield "corrections.bad_subject", f"{w}.subject", "rejected_case counts per item: its subject is the foreach group of the items"
    if rule.rows is not None and rule.count != "rejected_case":
        yield "corrections.rows_not_used", f"{w}.rows", "rows are only for rejected_case"
    if rule.count == "rejected_case" and rule.rows is None:
        yield ("corrections.subject_unidentifiable", f"{w}.rows",
               "rejected_case needs rows: the approval's input whose rows are the cases, and their subject_id and case_id fields")

    # -- routes ---------------------------------------------------------------------
    for r, route in enumerate(rule.routes):
        rw = f"{w}.routes[{r}]"
        src = ix.node(route.when.step)
        if not isinstance(src, Step):
            yield "corrections.unknown_step", f"{rw}.when.step", f"when names unknown step {route.when.step!r}"
            continue
        gi, why = resolve_gate(src, route.when.gate)
        if gi is None:
            yield ("corrections.ambiguous_gate" if why and "gates: name one" in why else "corrections.unknown_gate", f"{rw}.when.gate", why or "")
            continue
        gate = src.gates[gi]
        want = CORRECTION_OUTCOMES.get(gate.type)
        if want != route.when.outcome:
            yield ("corrections.outcome_mismatch", f"{rw}.when.outcome",
                   f"gate {gi} of {src.id} is a {gate.type} gate, which reports {want!r}, not {route.when.outcome!r}")
        if gate.advisory:
            yield "corrections.source_cannot_block", f"{rw}.when.gate", f"gate {gi} of {src.id} is advisory: it never holds the work"
        if rule.count == "review_round" and gate.type not in ("findings", "review", "program_verdict"):
            yield ("corrections.unit_mismatch", f"{rw}.when", f"review_round counts late reviews; gate {gi} of {src.id} is a {gate.type} gate")
        if rule.count in ("owner_send_back", "rejected_case") and gate.type != "human":
            yield ("corrections.unit_mismatch", f"{rw}.when", f"{rule.count} counts the owner's rejections; gate {gi} of {src.id} is a {gate.type} gate")
        if rule.count == "rejected_case" and rule.rows is not None and rule.rows.input not in {i.name for i in src.inputs}:
            yield ("corrections.rows_unknown_input", f"{w}.rows.input",
                   f"{src.id} has no input {rule.rows.input!r}; the rows must be one of the approval's inputs")
        src_ups = ix.ups(src.id)
        src_chain = {g.id for g in ix.at[src.id].chain}
        if isinstance(subject_node, Group) and subject_node.id not in src_chain and rule.count != "rejected_case":
            yield ("corrections.subject_unidentifiable", f"{rw}.when",
                   f"{src.id} is outside {subject_node.id!r}, so its outcome names no item; count rejected_case with rows instead")

        # destinations
        good: list[str] = []
        for d, to in enumerate(route.to):
            tw = f"{rw}.to[{d}]"
            if (to.step is None) == (to.group_entry is None):
                yield "corrections.bad_destination", tw, "a destination names exactly one of step or group_entry"
                continue
            dest = ix.node(_dest_id(to) or "")
            if to.step is not None:
                if not isinstance(dest, Step):
                    yield "corrections.unknown_step", f"{tw}.step", f"destination names unknown step {to.step!r}"
                    continue
                if ix.at[dest.id].chain:
                    yield ("corrections.bad_destination", f"{tw}.step",
                           f"{dest.id!r} is inside a group: return to the group's entry (group_entry) instead (Decision 0034)")
                    continue
                if dest.id not in src_ups:
                    yield ("corrections.unreachable_destination", f"{tw}.step",
                           f"{dest.id!r} is not earlier than {src.id!r}: running it again produces no replacement for what {src.id} checked")
                    continue
            else:
                if not isinstance(dest, Group):
                    yield "corrections.unknown_step", f"{tw}.group_entry", f"destination names unknown group {to.group_entry!r}"
                    continue
                if dest.id not in src_ups and dest.id not in src_chain:
                    yield ("corrections.unreachable_destination", f"{tw}.group_entry",
                           f"group {dest.id!r} is neither earlier than {src.id!r} nor encloses it")
                    continue
                if dest.foreach and not (isinstance(subject_node, Group) and subject_node.id == dest.id):
                    yield ("corrections.ambiguous_instance", f"{tw}.group_entry",
                           f"group {dest.id!r} has one instance per item: return to it only from a rule whose subject is that group")
                    continue
            # boundedness: the subject keeps its identity around the cycle, and the cycle passes the charging point
            if isinstance(subject_node, Group) and subject_node.foreach:
                parts = subject_node.foreach.split(".")
                source = parts[1] if parts[0] == "steps" and len(parts) > 1 else None
                if source in ix.at and dest.id != subject_node.id and (dest.id == source or dest.id in ix.ups(source)):
                    yield ("corrections.unbounded", tw,
                           f"returning to {dest.id!r} rebuilds the items of {subject_node.id!r}, so each pass could count against a fresh item")
                    continue
            if rule.count == "review_round" and isinstance(subject_node, Step):
                writer = subject_node.id
                passes = writer == dest.id or dest.id in ix.ups(writer) or dest.id in {g.id for g in ix.at[writer].chain}
                if not passes:
                    yield ("corrections.skips_charge", tw,
                           f"returning to {dest.id!r} never runs {writer!r} again, so the round counted on its drafts is never charged")
                    continue
                if writer not in src_ups:
                    yield ("corrections.skips_charge", f"{w}.subject.step", f"{src.id!r} does not review {writer!r}'s work: {writer} is not earlier than it")
                    continue
            good.append(dest.id)
        if not good:
            continue
        # every configuration in which the source can hold the work has a destination that runs
        for ratings in combos:
            if not ix.gates_applies(src.id, gate, ratings):
                continue
            if not any(ix.gates_applies(d, None, ratings) for d in good):
                at = tailoring.describe(ratings) if ratings else "every rating"
                yield ("corrections.route_skipped", rw,
                       f"at {at}, {src.id} can hold the work but every destination ({', '.join(good)}) is skipped")
                break
        else:
            src_if = ix.only_ifs(src.id)
            if all(ix.only_ifs(d) - src_if for d in good):
                yield ("corrections.route_skipped", rw,
                       f"every destination ({', '.join(good)}) runs only on an owner's answer that {src.id} does not need")
        if rule.count == "review_round" and isinstance(subject_node, Step):
            for ratings in combos:
                if ix.gates_applies(src.id, gate, ratings) and not ix.gates_applies(subject_node.id, None, ratings):
                    yield ("corrections.route_skipped", rw, f"at {tailoring.describe(ratings)}, {src.id} runs but the writer {subject_node.id} is skipped")
                    break

    # -- at the limit ------------------------------------------------------------------
    sources = {(rt.when.step, resolve_gate(ix.node(rt.when.step), rt.when.gate)[0]) for rt in rule.routes
               if isinstance(ix.node(rt.when.step), Step)}
    for c, choice in enumerate(rule.at_limit):
        cw = f"{w}.at_limit[{c}]"
        if choice == "stop":
            continue
        given = [k for k in ("extend", "waive", "fresh_guidance") if getattr(choice, k) is not None]
        if len(given) != 1:
            yield "corrections.bad_choice", cw, "a choice is stop, or names exactly one of extend, waive or fresh_guidance"
            continue
        if choice.extend is not None:
            if any(q < 1 for q in choice.extend) or len(set(choice.extend)) != len(choice.extend):
                yield "corrections.bad_choice", f"{cw}.extend", "extend lists distinct positive quantities"
        elif choice.fresh_guidance is not None:
            if rule.count != "review_round":
                yield "corrections.bad_choice", f"{cw}.fresh_guidance", "a fresh allowance for new guidance is for review_round rules"
        elif choice.waive is not None:
            step = ix.node(choice.waive.step)
            if not isinstance(step, Step):
                yield "corrections.unknown_step", f"{cw}.waive.step", f"waive names unknown step {choice.waive.step!r}"
                continue
            gi, why = resolve_gate(step, choice.waive.gate)
            if gi is None:
                yield "corrections.unknown_gate", f"{cw}.waive.gate", why or ""
                continue
            if (step.id, gi) not in sources:
                yield "corrections.bad_choice", f"{cw}.waive", f"gate {gi} of {step.id} is not one of this rule's checks"
            g = step.gates[gi]
            if not (g.type in _WAIVABLE or (g.type == "program_verdict" and getattr(g, "waivable", False))):
                yield ("corrections.waiver_not_permitted", f"{cw}.waive",
                       f"gate {gi} of {step.id} is a {g.type} gate{' the recipe allows no exception to' if g.type == 'program_verdict' else ''}: it cannot be waived")


def describe(recipe: Recipe) -> list[dict[str, Any]]:
    """Each rule as it resolves: what it counts, whose work, the checks, where work goes back and what runs again,
    the bound and the owner's choices at it. For ``plan`` and the recipe explorer (§5.4)."""
    if not recipe.corrections:
        return []
    ix = Index(recipe)
    combos = _cx_combinations(recipe)
    out = []
    for rule in recipe.corrections:
        subject = {"step": rule.subject.step} if rule.subject.step else {"group": rule.subject.group}
        checks, dests = [], []
        for route in rule.routes:
            src = ix.node(route.when.step)
            if not isinstance(src, Step):
                continue  # a damaged rule: the loader names the problem; the explorer still shows the rest (Decision 0222)
            gi = resolve_gate(src, route.when.gate)[0]
            gate = src.gates[gi] if gi is not None else None
            conditional = any(not ix.gates_applies(route.when.step, gate, r) for r in combos if r is not None) or bool(ix.only_ifs(route.when.step))
            entry = {"step": route.when.step, "gate": gi, "gate_type": gate.type if gate else None, "outcome": route.when.outcome,
                     "conditional": conditional, "to": []}
            for to in route.to:
                did = _dest_id(to) or ""
                again = sorted(({did} | (ix.downstream(did) & (ix.ups(ix.top(route.when.step)) | {ix.top(route.when.step)})))
                               if did in ix.at and not ix.at[did].chain else {did})
                d = {("step" if to.step else "group_entry"): did, "runs_again": again}
                entry["to"].append(d)
                if d not in dests:
                    dests.append(d)
            checks.append(entry)
        choices: list[dict[str, Any]] = []
        for c in rule.at_limit:
            if c == "stop":
                choices.append({"choice": "stop"})
            elif c.extend is not None:
                choices.append({"choice": "extend", "quantities": list(c.extend)})
            elif c.waive is not None:
                choices.append({"choice": "waive", "step": c.waive.step, "gate": c.waive.gate})
            elif c.fresh_guidance is not None:
                choices.append({"choice": "fresh_guidance", "rounds": c.fresh_guidance})
        d = {"id": rule.id, "count": rule.count, "unit": UNIT_TEXT[rule.count], "subject": subject, "limit": rule.limit,
             "checks": checks, "destinations": dests, "choices": choices}
        if rule.rows is not None:
            d["rows"] = rule.rows.model_dump()
        d["text"] = sentence(d)
        out.append(d)
    return out


def sentence(d: dict[str, Any]) -> str:
    """One plain line per rule: "package_review: at most 3 rounds of review of one submitted draft of write_package; …"."""
    who = f"of {d['subject']['step']}" if "step" in d["subject"] else f"per item of {d['subject']['group']}"
    checks = "; ".join(
        f"{c['step']} gate {c['gate']} ({c['gate_type']}) {c['outcome']}" + (" [conditional]" if c["conditional"] else "")
        + " -> " + " or ".join(next(iter(t.values())) if "step" in t else f"entry of {t['group_entry']}" for t in c["to"])
        for c in d["checks"])
    choices = ", ".join(
        c["choice"] if c["choice"] == "stop" else
        f"extend by {'/'.join(map(str, c['quantities']))}" if c["choice"] == "extend" else
        f"waive {c['step']} gate {c['gate']}" if c["choice"] == "waive" else f"fresh guidance ({c['rounds']} rounds)"
        for c in d["choices"])
    return f"{d['id']}: at most {d['limit']} {d['unit']} {who}; {checks}; at the limit: {choices}"


# ---------------------------------------------------------------------------------------------------
# At run time: counts and permissions, derived from the run's events (§8.5; Decisions 0227, 0235)
# ---------------------------------------------------------------------------------------------------
#
# Events (§8.2), each on the source step's path:
#
# * ``correction_authorized``: one durable authorization of a return. ``rules`` (ids), ``subject`` (the subject's
#   key: a step id, or ``<group>/<item>``), ``submission`` (the writer's ``step_passed`` seq the return replaces),
#   ``cause`` (the ``gate_failed`` seq), ``source``, ``attempt``, ``gate``, ``outcome``, ``to`` (the destination's id),
#   ``counts`` ``{rule: {used, ceiling, unit}}``, ``reasons``, ``findings`` and, after the owner's grant, ``decision``.
# * ``correction_evidence``: a later blocking outcome on a submission whose return is already authorized:
#   ``correction`` (the authorization's seq), ``cause``, ``source``, ``attempt``, ``gate``, ``outcome``, ``reasons``,
#   ``findings``. It adds no unit to a review round.
# * ``correction_held``: a limit holds the return. ``rules`` ``[{rule, used, ceiling, unit}]`` (the exhausted ones),
#   and the rest as for an authorization. The source escalates (``reason: correction_limit``).
# * ``correction_applied``: the authorization's effects are done (``correction``): the sources' results kept, the
#   destination reopened, its dependents stale. Until then dispatch of the affected work is held.


def rules_for(recipe: Recipe, step_id: str, gate: int, outcome: str) -> list[tuple[Correction, Any]]:
    """``(rule, route)`` for each rule a step's gate outcome sends back."""
    out = []
    for rule in recipe.corrections:
        for route in rule.routes:
            node = None
            if route.when.step == step_id and route.when.outcome == outcome:
                for n in _walk(recipe.steps):
                    if n.id == step_id:
                        node = n
                        break
            if isinstance(node, Step) and resolve_gate(node, route.when.gate)[0] == gate:
                out.append((rule, route))
                break
    return out


def _walk(nodes: list[Any]) -> Iterator[Any]:
    for n in nodes:
        yield n
        if isinstance(n, Group):
            yield from _walk(n.steps)


def accepted_seq(events: list[Any], step_path: str, before: int | None = None) -> int | None:
    """The seq of the step's accepted result current at ``before`` (or now): its last ``step_passed`` or
    ``step_imported`` not since revised."""
    cur = None
    for ev in events:
        if before is not None and ev.seq >= before:
            break
        if ev.step_path != step_path:
            continue
        if ev.type in ("step_passed", "step_imported"):
            cur = ev.seq
        elif ev.type == "step_revised":
            cur = None
    return cur


def inspected(events: list[Any], rule: Correction, writer: str) -> list[int]:
    """The writer's submissions (result seqs) that reached one of the rule's checks, in order: one round each.

    A check's attempt inspected the submission current when it was dispatched, once it handed in a result. A
    retried or recovered attempt on the same submission adds nothing; a skipped check inspects nothing."""
    sources = {r.when.step for r in rule.routes}
    seen: list[int] = []
    dispatched: dict[tuple[str, int], int | None] = {}
    current: int | None = None  # the writer's accepted result as the log goes
    for ev in events:
        if ev.step_path == writer:
            if ev.type in ("step_passed", "step_imported"):
                current = ev.seq
            elif ev.type == "step_revised":
                current = None
        if ev.step_path not in sources or ev.attempt is None:
            continue
        if ev.type == "dispatched":
            dispatched[(ev.step_path, ev.attempt)] = current
        elif ev.type == "result_submitted":
            sub = dispatched.get((ev.step_path, ev.attempt))
            if sub is not None and sub not in seen:
                seen.append(sub)
    return sorted(seen)


def grants(events: list[Any], rule_id: str, subject: str) -> list[Any]:
    return [e for e in events if e.type == "human_decision" and e.data.get("kind") == "correction_limit"
            and any(g.get("rule") == rule_id and g.get("subject") == subject for g in e.data.get("grants") or [])]


def ceiling(events: list[Any], rule: Correction, subject: str) -> int:
    """The rule's limit plus every grant the owner made for this subject (Decision 0228)."""
    total = rule.limit
    for e in grants(events, rule.id, subject):
        total += sum(int(g["grant"]) for g in e.data["grants"] if g.get("rule") == rule.id and g.get("subject") == subject)
    return total


def causes(events: list[Any], rule_id: str, subject: str) -> list[int]:
    """The distinct adverse outcomes recorded against a rule and subject (authorized, evidence or held), by cause seq."""
    out: list[int] = []
    auth_rules = {e.seq: e.data.get("rules") or [] for e in events if e.type == "correction_authorized"}
    for e in events:
        if e.type in ("correction_authorized", "correction_held") and e.data.get("subject") == subject:
            ids = e.data.get("rules") or []
            ids = [r if isinstance(r, str) else r.get("rule") for r in ids] + [r.get("rule") for r in e.data.get("permitted") or []]
            if rule_id in ids and e.data.get("cause") not in out:
                out.append(e.data["cause"])
        elif e.type == "correction_evidence" and rule_id in auth_rules.get(e.data.get("correction"), []):
            if e.data.get("cause") not in out:
                out.append(e.data["cause"])
    return out


def used(events: list[Any], rule: Correction, subject: str, submission: int | None, cause: int | None = None, rows: int = 1) -> int:
    """Lifetime use against the rule, in its unit, counting the outcome ``cause`` if it is not recorded yet (``rows``
    rejected cases for a ``rejected_case`` rule: every rejected row counts, even past the limit; Decision 0235)."""
    if rule.count == "rejected_case":
        per: dict[Any, int] = {}
        for e in events:
            if e.type in ("correction_authorized", "correction_held") and e.data.get("subject") == subject and rule.id in _rule_ids(e.data):
                per.setdefault(e.data.get("cause"), len(e.data.get("cases") or []))
        return sum(per.values()) + (rows if cause is not None and cause not in per else 0)
    if rule.count == "review_round":
        subs = inspected(events, rule, subject)
        if submission is not None and submission not in subs:
            subs = sorted([*subs, submission])
        return subs.index(submission) + 1 if submission is not None else len(subs)
    seen = causes(events, rule.id, subject)
    return len(seen) + (1 if cause is not None and cause not in seen else 0)


def _rule_ids(d: dict[str, Any]) -> list[str]:
    ids = d.get("rules") or []
    return [r if isinstance(r, str) else r.get("rule") for r in ids] + [r.get("rule") for r in d.get("permitted") or []]


def expected_cases(packet_dir: Path, rule: Correction) -> list[dict[str, str]]:
    """The cases an approval was shown, from its pinned packet: one ``{program, case}`` per row of the rule's ``rows``
    input (§8.5). An answer must give each exactly once."""
    assert rule.rows is not None
    manifest = json.loads((packet_dir / "manifest.json").read_text(encoding="utf-8"))
    entry = next((i for i in manifest.get("inputs") or [] if i.get("name") == rule.rows.input), None)
    if entry is None:
        return []
    value = json.loads((packet_dir / entry["path"]).read_text(encoding="utf-8"))
    rows = value if isinstance(value, list) else []
    return [{"program": str(r.get(rule.rows.subject_id)), "case": str(r.get(rule.rows.case_id))} for r in rows if isinstance(r, dict)]


CASE_OUTCOMES = ("approve", "reject")


def check_cases(expected: list[dict[str, str]], answers: Any, live: set[str]) -> tuple[list[dict[str, str]], list[str]]:
    """``(rows, problems)``: the owner's answer on each case, checked as a whole (§8.5). Each case shown is answered
    exactly once with ``approve`` or ``reject``; a case not shown, given twice, missing, or of a program no longer in
    the work is refused, and nothing is recorded."""
    if not isinstance(answers, list):
        return [], ["the answer is a list of {program, case, outcome}, one per case shown"]
    want = {(e["program"], e["case"]) for e in expected}
    seen: set[tuple[str, str]] = set()
    rows: list[dict[str, str]] = []
    problems: list[str] = []
    for n, a in enumerate(answers, start=1):
        if not isinstance(a, dict) or set(a) - {"program", "case", "outcome"}:
            problems.append(f"row {n} is not {{program, case, outcome}}")
            continue
        key = (str(a.get("program")), str(a.get("case")))
        if a.get("outcome") not in CASE_OUTCOMES:
            problems.append(f"row {n} ({key[0]}/{key[1]}): outcome must be approve or reject")
        elif key in seen:
            problems.append(f"row {n}: case {key[0]}/{key[1]} is answered twice")
        elif key not in want:
            problems.append(f"row {n}: case {key[0]}/{key[1]} was not shown for this approval")
        elif key[0] not in live:
            problems.append(f"row {n}: program {key[0]} is no longer part of the work")
        else:
            seen.add(key)
            rows.append({"program": key[0], "case": key[1], "outcome": a["outcome"]})
    missing = [f"{p}/{c}" for p, c in sorted(want - seen) if not any(f"({p}/{c})" in x for x in problems)]
    if missing:
        problems.append("no answer for case " + ", ".join(missing))
    return rows, problems


def permits(rule: Correction, n_used: int, cap: int) -> bool:
    """Whether the rule lets this outcome go back for correction (Decision 0235, item 1). A review round limit
    admits a clean last round and holds a blocking one before the writer starts again; a send-back limit allows
    that many returns; a bound on failed checks or rejected cases holds when the outcome reaches it."""
    if rule.count == "owner_send_back":
        return n_used <= cap
    return n_used < cap


def open_authorization(events: list[Any], subject: str, submission: int | None) -> Any | None:
    """The authorization already reserved for this subject's submission, if any (one per subject and submission)."""
    for e in reversed(events):
        if e.type == "correction_authorized" and e.data.get("subject") == subject and e.data.get("submission") == submission:
            return e
    return None


def unapplied(events: list[Any]) -> list[Any]:
    done = {e.data.get("correction") for e in events if e.type == "correction_applied"}
    return [e for e in events if e.type == "correction_authorized" and e.seq not in done]


def evidence(events: list[Any], correction_seq: int) -> list[dict[str, Any]]:
    """What sent the work back under one authorization: its cause and every later outcome attached to it."""
    out = []
    for e in events:
        if (e.type == "correction_authorized" and e.seq == correction_seq) or (e.type == "correction_evidence" and e.data.get("correction") == correction_seq):
            d = e.data
            entry = {"source": d.get("source"), "attempt": d.get("attempt"), "gate": d.get("gate"), "outcome": d.get("outcome"),
                     "reasons": list(d.get("reasons") or []), "cause": d.get("cause")}
            if d.get("findings"):
                entry["findings"] = list(d["findings"])
            if d.get("cases"):
                entry["cases"] = list(d["cases"])
            if e.type == "correction_authorized":
                entry["rules"] = list(d.get("rules") or [])
                entry["counts"] = d.get("counts") or {}
                if d.get("note"):
                    entry["owner_note"] = d["note"]
            out.append(entry)
    return out
