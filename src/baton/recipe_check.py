"""``baton recipe check``: the deterministic ledger and instance-leak rules for a generated recipe (§5.3; Decision 0108).

A script gate runs it, so the rules are code, not prompting (§0 rule 2). It judges nothing: whether a design meets its
goals is ``audit``'s work. It reads a requirements ledger (the recipe-builder's, §recipe-builder change doc) and a
recipe package, and returns one line per problem.
"""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

STATUSES = ("confirmed", "stated", "researched", "inferred", "open", "excluded")  # stated: recipe-builder@12 (Decision 0193)
SCOPES = ("class", "instance")
#: An instance value shorter than this (after normalizing) is not searched for: it would match ordinary words.
MIN_LEAK_CHARS = 8
#: Package folders whose text must hold no instance value (the run inputs carry them instead).
SCANNED_DIRS = ("prompts", "static")


def _entries(raw: Any) -> list[Any] | None:
    if isinstance(raw, list):
        return raw
    if isinstance(raw, dict):
        for key in ("ledger", "entries"):
            if isinstance(raw.get(key), list):
                return raw[key]
    return None


def _norm(text: str) -> str:
    return re.sub(r"\s+", " ", text).strip().lower()


def ledger_problems(raw: Any) -> list[str]:
    """Problems in a ledger: malformed entries, ``open`` entries, ``confirmed`` entries without the owner's words,
    ``stated`` entries without their input and quote."""
    entries = _entries(raw)
    if entries is None:
        return ["ledger: expected a list of entries, or an object with a `ledger` list"]
    out: list[str] = []
    seen: set[str] = set()
    for n, e in enumerate(entries):
        where = f"ledger[{n}]"
        if not isinstance(e, dict):
            out.append(f"{where}: an entry must be an object")
            continue
        eid = e.get("id")
        if not isinstance(eid, str) or not eid:
            out.append(f"{where}: `id` must be a non-empty string")
        else:
            where = f"ledger entry {eid}"
            if eid in seen:
                out.append(f"{where}: duplicate id")
            seen.add(eid)
        if not isinstance(e.get("statement"), str) or not e["statement"].strip():
            out.append(f"{where}: `statement` must be a non-empty string")
        if e.get("scope") not in SCOPES:
            out.append(f"{where}: `scope` must be one of {list(SCOPES)}")
        status = e.get("status")
        if status not in STATUSES:
            out.append(f"{where}: `status` must be one of {list(STATUSES)}")
        elif status == "open":
            out.append(f"{where}: is still open; resolve it, or have the owner exclude it, before generating")
        elif status == "confirmed" and not (isinstance(e.get("owner_words"), str) and e["owner_words"].strip()):
            out.append(f"{where}: is confirmed but carries no `owner_words`")
        elif status == "stated" and not (_text(e.get("source")) and _text(e.get("quote"))):
            out.append(f"{where}: is stated but does not name the input (`source`) and quote the owner's words in it (`quote`)")
    return out


def _instance_values(raw: Any) -> list[tuple[str, str]]:
    """(entry id, normalized text) for each searchable text an ``instance`` entry holds."""
    out: list[tuple[str, str]] = []
    for e in _entries(raw) or []:
        if not isinstance(e, dict) or e.get("scope") != "instance":
            continue
        for key in ("statement", "value", "owner_words"):
            v = e.get(key)
            if isinstance(v, str) and len(_norm(v)) >= MIN_LEAK_CHARS:
                out.append((str(e.get("id")), _norm(v)))
    return out


def leak_problems(raw: Any, package: Path) -> list[str]:
    """Problems where an ``instance`` entry's text appears in the package's prompts or static files."""
    values = _instance_values(raw)
    if not values:
        return []
    out: list[str] = []
    for d in SCANNED_DIRS:
        base = package / d
        if not base.is_dir():
            continue
        for f in sorted(p for p in base.rglob("*") if p.is_file()):
            try:
                text = _norm(f.read_text(encoding="utf-8-sig", errors="replace"))
            except OSError as e:  # pragma: no cover - unreadable file
                out.append(f"{f.relative_to(package).as_posix()}: cannot be read: {e}")
                continue
            for eid, value in values:
                if value in text:
                    out.append(
                        f"{f.relative_to(package).as_posix()}: holds the text of instance entry {eid}; "
                        "a fact about this one job belongs in a run input, not in the recipe"
                    )
    return out


TIMINGS = ("before_design", "in_generated_recipe", "settled", "not_needed")
TARGET_STATUSES = ("none", "firm_constraint", "preference", "example")


def _text(v: Any) -> bool:
    return isinstance(v, str) and bool(v.strip())


def _discovery_list(raw: Any) -> list[Any] | None:
    if isinstance(raw, dict) and isinstance(raw.get("discovery"), list):
        return raw["discovery"]
    return None


def discovery_problems(raw: Any, package: Path, require: bool = False) -> list[str]:
    """Problems in the ledger file's ``discovery`` records (Decision 0141): form, owner authority and handoff.

    Mechanical only: whether a comparison is adequate or relevant is the independent audit's judgment. With ``require``
    the records must be present, so discovery cannot be dropped silently.
    """
    records = _discovery_list(raw)
    if records is None:
        return ["discovery: the ledger file must be an object with a `discovery` list of records"] if require else []
    if require and not records:
        return ["discovery: at least one record is required, even if only to say no implementation choice is material"]
    ledger = {e.get("id"): e for e in _entries(raw) or [] if isinstance(e, dict)}
    out: list[str] = []
    seen: set[str] = set()
    recipe: dict[str, Any] | None = None
    for n, r in enumerate(records):
        where = f"discovery[{n}]"
        if not isinstance(r, dict):
            out.append(f"{where}: a record must be an object")
            continue
        rid = r.get("id")
        if _text(rid):
            where = f"discovery {rid}"
            if rid in seen:
                out.append(f"{where}: duplicate id")
            seen.add(rid)
        else:
            out.append(f"{where}: `id` must be a non-empty string")
        for key in ("question", "timing_reason"):
            if not _text(r.get(key)):
                out.append(f"{where}: `{key}` must be a non-empty string")
        if r.get("target_status") not in TARGET_STATUSES:
            out.append(f"{where}: `target_status` must be one of {list(TARGET_STATUSES)}")
        timing = r.get("timing")
        if timing not in TIMINGS:
            out.append(f"{where}: `timing` must be one of {list(TIMINGS)}")
        elif timing == "before_design":
            out += _decided_problems(where, r, ledger)
        elif timing == "in_generated_recipe":
            if recipe is None:
                recipe = _load_recipe_yaml(package)
            out += _generated_problems(where, r, recipe)
    return out


def _decided_problems(where: str, r: dict[str, Any], ledger: dict[Any, Any]) -> list[str]:
    out: list[str] = []
    if r.get("status") != "decided":
        return [f"{where}: a choice that shapes the process is still `{r.get('status')}`; the owner must decide it before generating"]
    cmp_ = r.get("comparison")
    if not isinstance(cmp_, dict):
        return [f"{where}: a decided choice carries no `comparison`"]
    options = cmp_.get("options")
    if not isinstance(options, list) or not options:
        out.append(f"{where}: the comparison lists no option")
    sources = [s for o in options or [] if isinstance(o, dict) for s in (o.get("sources") or [])]
    if not sources and not _text(cmp_.get("uncertainty")):
        out.append(f"{where}: the comparison cites no source and states no uncertainty")
    for s in sources:
        if not isinstance(s, dict) or not _text(s.get("title")) or not _text(s.get("read_on")):
            out.append(f"{where}: every source needs a `title` and the date it was read (`read_on`)")
            break
    if not _text(cmp_.get("recommendation")):
        out.append(f"{where}: the comparison makes no recommendation")
    d = r.get("decision")
    entry = ledger.get(d.get("ledger_id")) if isinstance(d, dict) else None
    if entry is None:
        out.append(f"{where}: `decision.ledger_id` names no ledger entry")
    elif entry.get("kind") != "decision" or not _owners_word(entry):
        out.append(f"{where}: the decision entry {entry.get('id')} must be a `decision` the owner confirmed (with their words) or stated "
                   "in an input (with the input and a quote); a recommendation is not the owner's choice")
    return out


def _load_recipe_yaml(package: Path) -> dict[str, Any] | None:
    import yaml

    try:
        data = yaml.safe_load((package / "recipe.yaml").read_text(encoding="utf-8-sig"))
    except (OSError, yaml.YAMLError):  # expected: no readable recipe.yaml is reported as a problem by the caller
        return None
    return data if isinstance(data, dict) else None


def _walk_steps(steps: Any) -> dict[str, dict[str, Any]]:
    found: dict[str, dict[str, Any]] = {}
    for s in steps if isinstance(steps, list) else []:
        if isinstance(s, dict):
            if isinstance(s.get("id"), str):
                found[s["id"]] = s
            found.update(_walk_steps(s.get("steps")))
    return found


def _generated_problems(where: str, r: dict[str, Any], recipe: dict[str, Any] | None) -> list[str]:
    g = r.get("generated")
    if not isinstance(g, dict):
        return [f"{where}: discovery deferred to the recipe needs `generated`: the research step, the decision step and the steps that use the choice"]
    if recipe is None:
        return [f"{where}: the package has no readable recipe.yaml to carry the deferred discovery"]
    steps = _walk_steps(recipe.get("steps"))
    research, decide = g.get("research_step"), g.get("decision_step")
    consumers = g.get("consumers")
    out: list[str] = []
    rs, ds = steps.get(research), steps.get(decide)  # type: ignore[arg-type]
    if rs is None:
        out.append(f"{where}: the recipe has no research step `{research}`")
    elif "web_access" not in ((rs.get("requires") or {}).get("capabilities") or []):
        out.append(f"{where}: research step `{research}` must require `web_access`; current external claims need a research-capable worker")
    if ds is None:
        out.append(f"{where}: the recipe has no decision step `{decide}`")
    else:
        if not any(isinstance(x, dict) and x.get("type") == "human" for x in ds.get("gates") or []):
            out.append(f"{where}: decision step `{decide}` needs a human gate; the owner's approval cannot be assumed")
        if rs is not None and not _takes(ds, research, required=True):
            out.append(f"{where}: decision step `{decide}` must take the findings of `{research}` as a required input")
    if not isinstance(consumers, list) or not consumers:
        out.append(f"{where}: no step is named as using the choice; a deferred choice that nothing consumes is not handed on")
    else:
        for c in consumers:
            cs = steps.get(c)
            if cs is None:
                out.append(f"{where}: the recipe has no consuming step `{c}`")
            elif ds is not None and not _takes(cs, decide, required=True):
                out.append(f"{where}: step `{c}` must take the output of `{decide}` as a required input, or the choice never reaches it")
    return out


def _takes(step: dict[str, Any], source: Any, required: bool) -> bool:
    for i in step.get("inputs") or []:
        ref = i.get("from") if isinstance(i, dict) else None
        if isinstance(ref, str) and ref.startswith(f"steps.{source}.") and (i.get("required") is True or not required):
            return True
    return False


#: Lines of code across an engineered program's files above which the design must say why it is still one program (Decision 0164, item 6).
PROGRAM_SIZE_CAP = 600
#: What does not count toward a program's size: its examples, its own tests and its declarations.
_NOT_CODE_DIRS = ("examples", "tests", "__pycache__")


def _canon_pkg(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name).lower()


def program_lines(program_dir: Path, skip: set[str]) -> int:
    """Lines across a program's text files, leaving out its examples, its tests and the files named in ``skip``."""
    n = 0
    for f in sorted(p for p in program_dir.rglob("*") if p.is_file()):
        rel = f.relative_to(program_dir)
        if rel.parts[0] in _NOT_CODE_DIRS or rel.as_posix() in skip:
            continue
        try:
            n += len(f.read_text(encoding="utf-8").splitlines())
        except (UnicodeDecodeError, OSError):  # expected: a binary file is not code to count
            continue
    return n


def budget_problems(package: Path) -> list[str]:
    """The program budget's mechanical rules for each engineered program (one with ``contract.json``; Decisions 0155, 0164).

    Reach as the contract declares it; every package the contract names is
    pinned in the lock; at most ``PROGRAM_SIZE_CAP`` lines of code unless the
    contract says why it is still one program (``size_reason``). One entry command
    and inputs in, outputs out are the shape of ``program.yaml`` itself (§5.9),
    and a process left running is caught by the program runner. Whether the program
    is within the budget otherwise is the audit's judgment.
    """
    import yaml

    from . import programs as programs_mod

    base = package / programs_mod.PROGRAMS_DIR
    if not base.is_dir():
        return []
    out: list[str] = []
    for d in sorted(p for p in base.iterdir() if p.is_dir() and (p / programs_mod.CONTRACT_FILE).exists()):
        where = f"{programs_mod.PROGRAMS_DIR}/{d.name}"
        contract, problems = programs_mod.load_contract(d)
        if problems:
            out += [f"{where}/{w}: {m}" for _c, w, m in problems]
            continue
        assert contract is not None
        try:
            spec = yaml.safe_load((d / programs_mod.PROGRAM_FILE).read_text(encoding="utf-8-sig"))
        except (OSError, yaml.YAMLError) as e:
            out.append(f"{where}/{programs_mod.PROGRAM_FILE}: cannot be read: {e}")
            continue
        spec = spec if isinstance(spec, dict) else {}
        declared = spec.get("reach") or {}
        reach = {"workspace": declared.get("workspace", "none"), "network": declared.get("network", False),
                 "secrets": sorted(declared.get("secrets") or [])}
        want = contract["reach"]
        want = {"workspace": want.get("workspace", "none"), "network": want.get("network", False),
                "secrets": sorted(want.get("secrets") or [])}
        for key in ("workspace", "network", "secrets"):
            if reach[key] != want[key]:
                out.append(f"{where}: program.yaml reach.{key} is {reach[key]!r}, but the contract declares {want[key]!r}")
        lock_name = (spec.get("dependencies") or {}).get("lock", "requirements.lock")
        try:
            reqs, _ = programs_mod.parse_lock((d / lock_name).read_text(encoding="utf-8-sig"))
        except OSError:  # expected: a missing lock is the loader's file.missing
            reqs = []
        pinned = {_canon_pkg(r.name) for r in reqs}
        for pkg in contract["packages"]:
            if _canon_pkg(pkg["name"]) not in pinned:
                out.append(f"{where}: the contract names package {pkg['name']!r}, which is not pinned in {lock_name}")
        lines = program_lines(d, {programs_mod.PROGRAM_FILE, programs_mod.CONTRACT_FILE, lock_name})
        if lines > PROGRAM_SIZE_CAP and not contract.get("size_reason"):
            out.append(f"{where}: {lines} lines of code, over the {PROGRAM_SIZE_CAP}-line cap for one program; the design must say "
                       "why it is still one program (contract size_reason), or the work is a separate software project")
    return out


#: How much of a guessed entry's statement a problem line quotes.
GUESS_QUOTE_CHARS = 200


def _owners_word(entry: dict[str, Any]) -> bool:
    """A ledger entry that is the owner's word: ``confirmed`` with ``owner_words``, or ``stated`` with ``source`` and
    ``quote`` (Decision 0193)."""
    if entry.get("status") == "confirmed":
        return bool(_text(entry.get("owner_words")))
    return entry.get("status") == "stated" and bool(_text(entry.get("source")) and _text(entry.get("quote")))


def guessed_choices(raw: Any) -> list[str]:
    """One problem per ``decision`` entry still ``inferred``: a choice that is the owner's, guessed
    (``baton recipe check-guesses``; Decision 0186). A guess of any other kind is not a problem here: the design
    may ask the owner to confirm it without blocking (Decision 0184), and the audit judges whether it matters."""
    entries = _entries(raw)
    if entries is None:
        return ["ledger: expected a list of entries, or an object with a `ledger` list"]
    out: list[str] = []
    for n, e in enumerate(entries):
        if not isinstance(e, dict):
            out.append(f"ledger[{n}]: an entry must be an object")
            continue
        if e.get("kind") != "decision" or e.get("status") not in ("inferred", "stated"):
            continue
        eid = e.get("id") if isinstance(e.get("id"), str) and e["id"] else f"[{n}]"
        if e["status"] == "stated":  # the owner's word only with the input and the quote (Decision 0193)
            if not _owners_word(e):
                out.append(f"ledger entry {eid}: is `stated` but does not name the input the owner said it in (`source`) "
                           f"and quote their words there (`quote`); without them it is a guess")
            continue
        statement = re.sub(r"\s+", " ", str(e.get("statement") or "")).strip()
        if len(statement) > GUESS_QUOTE_CHARS:
            statement = statement[: GUESS_QUOTE_CHARS - 1].rstrip() + "…"
        out.append(
            f"ledger entry {eid}: a choice that is the owner's is still a guess (`inferred`): \"{statement}\". "
            f"Do not design on it: return `blocked` with a question for it in `questions_for_human` "
            f"(id {eid}, ask, why, best_guess, options), or, when the owner has answered it, record it `confirmed` "
            f"with their words, or, when the owner said it in an input, record it `stated` with the input and a quote")
    return out


def check_guesses_file(ledger_file: Path) -> list[str]:
    """``guessed_choices`` of a ledger file (a list, or an object with a ``ledger`` list)."""
    try:
        raw = json.loads(ledger_file.read_text(encoding="utf-8-sig"))
    except OSError as e:
        return [f"{ledger_file}: cannot be read: {e}"]
    except ValueError as e:
        return [f"{ledger_file}: is not valid JSON: {e}"]
    return guessed_choices(raw)


def check_guesses_result(root: Path, run_id: str, step_path: str) -> list[str]:
    """``guessed_choices`` of the ``ledger`` in the output of the latest result submitted for ``step_path``, read
    from the run's record: what a script gate runs (``baton recipe check-guesses --result``), as
    ``guides check --artifact`` reads its artifact."""
    output, _events, problems = _latest_output(root, run_id, step_path)
    if problems:
        return problems
    if not isinstance(output, dict) or "ledger" not in output:
        return [f"{step_path} of run {run_id}: its result's output has no `ledger`"]
    return guessed_choices(output["ledger"])


def handoff_problems(output: Any, software: str | None = None) -> list[str]:
    """What the schema can't see in a design's handoff (``baton recipe check-handoff``; recipe-builder@16, Decisions
    0205, 0209): each record's producer is one of the design's stages, and a stage conditioned on records (`for`) does
    not produce an intrinsic record or another record's; role names are unique; `default`, `default_reason` and
    `requires` belong to optional records, `requires` and a stage's `for` name the design's optional records, with no
    cycle, and a record active by default requires none inactive by default; a `program` truth check is a program, so
    not at `software: none`; an owner's choice of truth level or concurrency names a `decision` ledger entry. A design
    from recipe-builder@15 also carries `continuity`, whose ledger entry is checked (Decision 0203). Whether an entry
    is still a guess is ``guessed_choices``'s concern."""
    if not isinstance(output, dict):
        return ["the design's output is not an object"]
    entries = _entries(output.get("ledger")) or []
    decisions = {e.get("id") for e in entries if isinstance(e, dict) and e.get("kind") == "decision"}
    out: list[str] = []
    cont = output.get("continuity")
    if isinstance(cont, dict) and cont.get("ledger_id") not in decisions:  # recipe-builder@15
        out.append(f"continuity: ledger_id {cont.get('ledger_id')!r} names no `decision` entry in the ledger; "
                   "carry the profile's continuity entry, with the owner's answer")
    handoff = output.get("handoff")
    stage_list = [s for s in output.get("stages") or [] if isinstance(s, dict)]
    stages = {s.get("id"): s for s in stage_list}
    records = [r for r in (handoff.get("records") or []) if isinstance(r, dict)] if isinstance(handoff, dict) else []
    reads = [r for r in (handoff.get("reads") or []) if isinstance(r, dict)] if isinstance(handoff, dict) else []
    optional = {r.get("role"): r for r in records + reads if r.get("optional") is True}
    for s in stage_list:
        for role in s.get("for") or []:
            if role not in optional:
                out.append(f"stage {s.get('id')}: `for` names {role!r}, which is not an optional record of this design")
    seen: set[str] = set()
    for kind, items in (("handoff record", records), ("handoff read", reads)):
        for n, r in enumerate(items):
            role = r.get("role") or f"[{n}]"
            where = f"{kind} {role}"
            if role in seen:
                out.append(f"{where}: the role is named twice; each record has its own role")
            seen.add(role)
            if r.get("optional") is not True:
                extra = [k for k in ("default", "default_reason", "requires") if r.get(k)]
                if extra:
                    out.append(f"{where}: is intrinsic (always kept), so it has no {', '.join(extra)}; "
                               "mark it optional, or leave them out")
            for dep in r.get("requires") or []:
                if dep == role or dep not in optional:
                    out.append(f"{where}: requires {dep!r}, which is not another optional record of this design")
                elif r.get("default") == "active" and optional[dep].get("default") == "inactive":
                    out.append(f"{where}: is kept by default but requires {dep!r}, which is not; "
                               "make their defaults agree")
            if kind == "handoff read":
                continue
            stage = stages.get(r.get("produced_by"))
            if stage is None:
                out.append(f"{where}: produced_by {r.get('produced_by')!r} is not a stage of this design")
            elif stage.get("for"):
                if r.get("optional") is not True:
                    out.append(f"{where}: is intrinsic, but stage {stage.get('id')!r} runs only for "
                               f"{', '.join(stage['for'])}; an intrinsic record's producer runs in every job")
                elif role not in stage["for"]:
                    out.append(f"{where}: stage {stage.get('id')!r} runs only for {', '.join(stage['for'])}; "
                               f"add {role!r} to its `for`, or produce it in shared work")
            truth = r.get("truth") if isinstance(r.get("truth"), dict) else {}
            if truth.get("level") == "program" and software == "none":
                out.append(f"{where}: a `program` truth check is a program, and this run's software limit is "
                           "`none`; use `review`, and suggest raising the limit (a `rating_signal`)")
            if truth.get("ledger_id") and truth["ledger_id"] not in decisions:
                out.append(f"{where}: truth.ledger_id {truth['ledger_id']!r} names no `decision` entry in the ledger")
            conc = r.get("concurrency") if isinstance(r.get("concurrency"), dict) else {}
            if conc.get("decided_by") == "owner" and conc.get("ledger_id") not in decisions:
                out.append(f"{where}: the owner chose its concurrency, but ledger_id {conc.get('ledger_id')!r} "
                           "names no `decision` entry in the ledger")
    out += _requires_cycles(optional)
    return out


def _requires_cycles(optional: dict[Any, dict[str, Any]]) -> list[str]:
    """A cycle in the optional records' `requires`, named once from its first role."""
    out: list[str] = []
    done: set[Any] = set()

    def visit(role: Any, path: list[Any]) -> None:
        if role in path:
            cycle = path[path.index(role):] + [role]
            out.append(f"handoff: the records require each other in a circle ({' -> '.join(map(str, cycle))}); "
                       "records that only exist together are one record, or one requires the other")
            return
        if role in done or role not in optional:
            return
        for dep in optional[role].get("requires") or []:
            visit(dep, path + [role])
        done.add(role)

    for role in optional:
        if role not in done and not out:
            visit(role, [])
    return out


def _latest_output(root: Path, run_id: str, step_path: str) -> tuple[Any, list[Any], list[str]]:
    """The output of the latest result submitted for ``step_path``, and the run's events; or the problems."""
    from .store import Store, StoreError

    try:
        log = Store(root).run(run_id)
    except (StoreError, ValueError) as e:
        return None, [], [f"no run {run_id!r} in this project: {e}"]
    events = log.events()
    sub = next((e for e in reversed(events) if e.type == "result_submitted" and e.step_path == step_path), None)
    sha = sub.data.get("result_sha256") if sub is not None else None
    if not sha:
        return None, events, [f"{step_path} of run {run_id} has no submitted result"]
    try:
        result = json.loads(log.cas.read(sha).decode("utf-8-sig"))
    except (OSError, ValueError) as e:
        return None, events, [f"{step_path} of run {run_id}: its result cannot be read: {e}"]
    return (result.get("output") if isinstance(result, dict) else None), events, []


def check_handoff_result(root: Path, run_id: str, step_path: str) -> list[str]:
    """``handoff_problems`` of the latest result submitted for ``step_path``, with the run's `software` rating: what
    a script gate runs (``baton recipe check-handoff --result``)."""
    from .packet import RunRecord

    output, events, problems = _latest_output(root, run_id, step_path)
    if problems:
        return problems
    return handoff_problems(output, (RunRecord(events).ratings() or {}).get("software"))


def _nodes(steps: Any) -> list[dict[str, Any]]:
    """Every step and group of a raw recipe, depth first."""
    out: list[dict[str, Any]] = []
    for s in steps if isinstance(steps, list) else []:
        if isinstance(s, dict):
            out.append(s)
            out += _nodes(s.get("steps"))
    return out


def package_handoff_problems(raw: Any, package: Path, require: bool = False) -> list[str]:
    """The generated recipe against the design's handoff, copied into the ledger file (Decisions 0195, 0196, 0203,
    0205, 0209): the recipe declares no `continuity` (a recipe-builder@15 ledger file carries one, and it must match);
    each record's `optional`, `default`, `default_reason` and `requires` are the design's, its producing step is
    conditioned (`for`) only on it or not at all, and an optional record's truth check is a gate of its own with
    `for: [role]`; each record is a `project_outputs` role from the stage that produces
    it, standing and concurrency as designed, a standing one also read as a `project_inputs` role; nothing else is
    handed on; a standing record has a `when_unbound` node that establishes it (the backlog kit's closing step starts its list itself); a `review` or `program` truth
    check is a `review` or `script` gate on the producing step; a standing record's producer runs in every job
    unless the design says why (0196, Q9); and each record read from another process is a `project_inputs` role.
    The loader checks the format itself (§5.3). With ``require`` the ledger file must carry the handoff."""
    import yaml

    if not isinstance(raw, dict) or not ("handoff" in raw or "continuity" in raw):
        return ["handoff: the ledger file must carry the design's `handoff`"] if require else []
    legacy = "continuity" in raw  # recipe-builder@15: the design also classified the process (Decision 0203)
    cont, handoff = raw.get("continuity"), raw.get("handoff")
    kinds = cont.get("kinds") if isinstance(cont, dict) else None
    if legacy and not isinstance(kinds, list):
        return ["handoff: the ledger file's `continuity` must be the design's, with its `kinds`"]
    try:
        recipe = yaml.safe_load((package / "recipe.yaml").read_text(encoding="utf-8-sig")) or {}
    except (OSError, yaml.YAMLError):  # expected: an unreadable recipe.yaml is the loader's to report
        return []
    if not isinstance(recipe, dict):
        return []
    have = recipe.get("continuity") or "terminal"
    out: list[str] = []
    if legacy:
        want = "continuing" if "continuing" in kinds else "feeder" if "feeder" in kinds else "terminal"
        if have != want:
            out.append(f"continuity: the recipe says {have!r}, the design {want!r}")
    elif recipe.get("continuity"):
        out.append("continuity: the recipe declares it, but it follows from the records each body of work keeps "
                   "(Decision 0205); leave it out and say `standing: true` on each standing record")
    outputs = {o.get("role"): o for o in recipe.get("project_outputs") or [] if isinstance(o, dict)}
    inputs = {r.get("role") for r in recipe.get("project_inputs") or [] if isinstance(r, dict)}
    nodes = _nodes(recipe.get("steps"))
    top = {s.get("id"): s for s in recipe.get("steps") or [] if isinstance(s, dict)}
    records = [r for r in (handoff or {}).get("records") or [] if isinstance(r, dict)] if isinstance(handoff, dict) else []
    for r in records:
        role, where = r.get("role"), f"handoff record {r.get('role')}"
        o = outputs.get(role)
        if o is None:
            out.append(f"{where}: the recipe hands on no `project_outputs` role {role!r}")
            continue
        m = re.match(r"^steps\.([a-z][a-z0-9_]*)\.(?:artifacts\.|workspace$)", str(o.get("from") or ""))
        step_id = m.group(1) if m else None
        if step_id != r.get("produced_by"):
            out.append(f"{where}: comes from step {step_id!r}; the design has stage {r.get('produced_by')!r} produce it "
                       "(keep the stage's id as the step's)")
        standing = o.get("standing", have == "continuing")
        if bool(standing) != bool(r.get("standing")):
            out.append(f"{where}: is {'standing' if standing else 'one per run'} in the recipe, "
                       f"{'standing' if r.get('standing') else 'one per run'} in the design (set `standing`)")
        if r.get("standing"):
            conc = (r.get("concurrency") or {}).get("strategy") if isinstance(r.get("concurrency"), dict) else None
            if conc and o.get("concurrency", "reconcile") != conc:
                out.append(f"{where}: concurrency is {o.get('concurrency', 'reconcile')!r} in the recipe, {conc!r} in the design")
            if role not in inputs:
                out.append(f"{where}: a standing record is also a `project_inputs` role, so each run reads what the last left")
            kept_by_kit = role == "backlog" and str((top.get(step_id) or {}).get("prompt")) == "static/backlog/prompt.md"  # it starts the list itself (§5.9)
            if (not legacy or want == "continuing") and not kept_by_kit and not any(role in (n.get("when_unbound") or []) or
                                                any(role in (g.get("when_unbound") or []) for g in n.get("gates") or [] if isinstance(g, dict))
                                                for n in nodes):
                out.append(f"{where}: nothing establishes it on a project that has none (a step, group or gate with "
                           f"`when_unbound: [{role}]`)")
        if not legacy:
            out += _optional_problems(where, r, o, "project_outputs")
        out += _bundle_record_problems(where, r, o, _input_entry(recipe, role), top.get(step_id) if step_id else None)
        out += _format_record_problems(where, r, o, _input_entry(recipe, role))
        step = top.get(step_id) if step_id else None
        if isinstance(step, dict):
            level = (r.get("truth") or {}).get("level") if isinstance(r.get("truth"), dict) else None
            gates = [g for g in step.get("gates") or [] if isinstance(g, dict)]
            need = {"review": "review", "program": "script"}.get(str(level))
            if need and not legacy and r.get("optional") is True:
                if not any(g.get("type") == need and role in (g.get("for") or []) for g in gates):
                    out.append(f"{where}: its truth level is {level!r}, so step {step_id!r} needs a `{need}` gate of its own "
                               f"with `for: [{role}]`, which checks only the record (never a shared review)")
            elif need and need not in {g.get("type") for g in gates}:
                out.append(f"{where}: its truth level is {level!r}, so step {step_id!r} needs a `{need}` gate that checks it")
            if not legacy and step.get("for"):
                if r.get("optional") is not True:
                    out.append(f"{where}: is intrinsic, but its producer, step {step_id!r}, runs only for "
                               f"{', '.join(map(str, step['for']))}")
                elif role not in step["for"]:
                    out.append(f"{where}: its producer, step {step_id!r}, runs only for {', '.join(map(str, step['for']))}; "
                               f"add {role!r} to its `for`, as the design has it")
            skippable = [k for k in ("applies_to", "only_if", "when_unbound") if step.get(k)]
            if r.get("standing") and skippable and not _text(r.get("skippable_reason")):
                out.append(f"{where}: its only producer, step {step_id!r}, does not run in every job ({', '.join(skippable)}); "
                           "the design must say why that is acceptable (`skippable_reason`)")
    designed = {r.get("role") for r in records}
    for role in outputs:
        if role not in designed:
            out.append(f"project_outputs {role}: the design hands on no such record")
    input_entries = {r.get("role"): r for r in recipe.get("project_inputs") or [] if isinstance(r, dict)}
    for rd in (handoff or {}).get("reads") or [] if isinstance(handoff, dict) else []:
        if isinstance(rd, dict) and rd.get("role") not in inputs:
            out.append(f"handoff read {rd.get('role')}: the recipe declares no `project_inputs` role {rd.get('role')!r}")
        elif isinstance(rd, dict) and not legacy:
            out += _optional_problems(f"handoff read {rd.get('role')}", rd, input_entries[rd.get("role")], "project_inputs")
            out += _bundle_read_problems(f"handoff read {rd.get('role')}", rd, input_entries[rd.get("role")])
            want, have = sorted(rd.get("formats") or [1]), sorted(input_entries[rd.get("role")].get("formats") or [1])
            if want != have:
                out.append(f"handoff read {rd.get('role')}: reads formats {have} in the recipe, {want} in the design (set `formats`)")
    return out


def _input_entry(recipe: dict[str, Any], role: Any) -> dict[str, Any] | None:
    return next((r for r in recipe.get("project_inputs") or [] if isinstance(r, dict) and r.get("role") == role), None)


def _bundle_record_problems(where: str, designed: dict[str, Any], declared: dict[str, Any], read: dict[str, Any] | None,
                            step: dict[str, Any] | None) -> list[str]:
    """A record the design keeps as a bundle (recipe-builder@17; change 2026-12-bundles) is one in the recipe: `bundle:
    true` on its `project_outputs` entry and on its `project_inputs` entry, written by the workspace of a step that
    writes the project's files (`from: steps.<id>.workspace`, `workspace: write`) to a folder (`path`). A record the
    design does not keep as a bundle is not one in the recipe. Standing and `serialize` are checked as for any record."""
    want, have = designed.get("bundle") is True, declared.get("bundle") is True
    if want != have:
        return [f"{where}: is {'a bundle' if have else 'not a bundle'} in the recipe's `project_outputs`, "
                f"{'a bundle' if want else 'not a bundle'} in the design (set `bundle`)"]
    if not want:
        return []
    out: list[str] = []
    if read is not None and read.get("bundle") is not True:
        out.append(f"{where}: its `project_inputs` entry must say `bundle: true` too, so each job reads the folder it left")
    if not re.match(r"^steps\.[a-z][a-z0-9_]*\.workspace$", str(declared.get("from") or "")):
        out.append(f"{where}: a bundle is the folder a step writes in the project, so it comes `from: steps.<id>.workspace`")
    elif isinstance(step, dict) and step.get("workspace") != "write":
        out.append(f"{where}: its producer, step {step.get('id')!r}, must work in the project's files (`workspace: write`)")
    if not _text(declared.get("path")):
        out.append(f"{where}: a bundle needs the folder it lives in (`path`, e.g. `{{{{ paths.<name> }}}}`)")
    return out


def _format_record_problems(where: str, designed: dict[str, Any], declared: dict[str, Any],
                            read: dict[str, Any] | None) -> list[str]:
    """A record's earlier names and format (recipe-builder@18; change 2026-12-upgrade-obligations, Decision 0213) are
    the design's: `renamed_from` on its `project_outputs` entry and on its `project_inputs` entry, `format` on its
    `project_outputs` entry (1 when unstated), and a standing record's own read takes that format."""
    out: list[str] = []
    want = sorted(designed.get("renamed_from") or [])
    for entry, key in ((declared, "project_outputs"), (read, "project_inputs")):
        if entry is None:
            continue
        have = entry.get("renamed_from") or []
        have = sorted([have] if isinstance(have, str) else have)
        if have != want:
            out.append(f"{where}: its `{key}` entry was renamed from {have or 'nothing'} in the recipe, "
                       f"{want or 'nothing'} in the design (set `renamed_from`)")
    fmt, have_fmt = designed.get("format") or 1, declared.get("format") or 1
    if fmt != have_fmt:
        out.append(f"{where}: is format {have_fmt} in the recipe, {fmt} in the design (set `format` on its `project_outputs` entry)")
    elif read is not None and fmt not in (read.get("formats") or [1]):
        out.append(f"{where}: its `project_inputs` entry must read format {fmt} (`formats`), so each job reads what the last left")
    return out


def _bundle_read_problems(where: str, designed: dict[str, Any], declared: dict[str, Any]) -> list[str]:
    """A read the design takes from another process's bundle (whole, or one `file` of it) is declared so."""
    out: list[str] = []
    if (designed.get("bundle") is True) != (declared.get("bundle") is True):
        out.append(f"{where}: is {'a bundle' if declared.get('bundle') is True else 'not a bundle'} in the recipe's "
                   f"`project_inputs`, {'a bundle' if designed.get('bundle') is True else 'not a bundle'} in the design (set `bundle`)")
    if designed.get("file") != declared.get("file"):
        out.append(f"{where}: reads {declared.get('file') or 'the whole folder'!r} in the recipe, "
                   f"{designed.get('file') or 'the whole folder'!r} in the design (set `file`)")
    return out


def _optional_problems(where: str, designed: dict[str, Any], declared: dict[str, Any], key: str) -> list[str]:
    """A record's `optional`, `default` and `requires` in the recipe (``declared``, its ``key`` entry) as the design
    has them (Decision 0205): what the Director recommends and what the record cannot exist without are the design's."""
    out: list[str] = []
    want, have = designed.get("optional") is True, declared.get("optional") is True
    if want != have:
        out.append(f"{where}: is {'optional' if have else 'intrinsic'} in the recipe's `{key}`, "
                   f"{'optional' if want else 'intrinsic'} in the design (set `optional`)")
        return out
    if want and declared.get("default") != designed.get("default"):
        out.append(f"{where}: its default is {declared.get('default')!r} in the recipe, {designed.get('default')!r} in the design")
    if want and not _text(declared.get("default_reason")):
        out.append(f"{where}: the recipe gives no `default_reason`; copy the design's, so the Director can say why it is wanted")
    if set(declared.get("requires") or []) != set(designed.get("requires") or []):
        out.append(f"{where}: requires {sorted(declared.get('requires') or [])} in the recipe, "
                   f"{sorted(designed.get('requires') or [])} in the design")
    return out


def check(package: Path, ledger_file: Path, require_discovery: bool = False, require_handoff: bool = False) -> list[str]:
    """Every problem, in order: the package folder, the ledger file, the ledger rules, discovery, instance leaks, the
    handoff, then the program budget."""
    if not package.is_dir():
        return [f"{package}: is not a recipe folder"]
    try:
        raw = json.loads(ledger_file.read_text(encoding="utf-8-sig"))
    except OSError as e:
        return [f"{ledger_file}: cannot be read: {e}"]
    except ValueError as e:
        return [f"{ledger_file}: is not valid JSON: {e}"]
    problems = ledger_problems(raw)
    if _entries(raw) is not None:
        problems += discovery_problems(raw, package, require_discovery)
        problems += leak_problems(raw, package)
    problems += package_handoff_problems(raw, package, require_handoff)
    problems += kit_problems(package)
    problems += budget_problems(package)
    return problems


#: The manifest of a kit Baton ships for recipes to copy (§5.9; Decision 0200).
KIT_MANIFEST = "kit.json"


def kit_problems(package: Path) -> list[str]:
    """A kit copied into the recipe (``static/<kit>/kit.json``) is unchanged: every file its manifest lists is there
    with that hash, and the folder holds nothing else (``kit.modified``). A recipe never edits its copy of a kit; a
    refresh replaces it whole (Decision 0200, item 1)."""
    import hashlib

    out: list[str] = []
    static = package / "static"
    for manifest in sorted(static.glob(f"*/{KIT_MANIFEST}")) if static.is_dir() else []:
        folder = manifest.parent
        where = folder.relative_to(package).as_posix()
        try:
            kit = json.loads(manifest.read_text(encoding="utf-8"))
            files = dict(kit["files"])
            name = f"{kit['id']}@{kit['version']}"
        except (OSError, ValueError, KeyError, TypeError) as e:
            out.append(f"kit.modified: {where}/{KIT_MANIFEST} cannot be read as a kit manifest: {e}")
            continue
        for rel, sha in sorted(files.items()):
            f = folder / rel
            if not f.is_file():
                out.append(f"kit.modified: {where}/{rel} of kit {name} is missing; copy the kit again, whole")
            elif hashlib.sha256(f.read_bytes()).hexdigest() != sha:
                out.append(f"kit.modified: {where}/{rel} differs from kit {name}; a recipe never edits its copy of a kit")
        for f in sorted(folder.rglob("*")):
            rel = f.relative_to(folder).as_posix()
            if f.is_file() and rel != KIT_MANIFEST and rel not in files:
                out.append(f"kit.modified: {where}/{rel} is not part of kit {name}")
        if kit.get("id") == "spec-by-example":
            out += _spec_by_example_steps(package, where)
        elif kit.get("id") == "backlog":
            out += _backlog_steps(package, where)
    return out


def _kit_steps(package: Path, where: str) -> tuple[dict[str, Any], list[tuple[str, dict[str, Any]]]]:
    """The raw recipe, and each step (``group/step``) whose prompt is the kit's."""
    import yaml

    try:
        doc = yaml.safe_load((package / "recipe.yaml").read_text(encoding="utf-8")) or {}
    except (OSError, yaml.YAMLError):  # expected: the loader reports an unreadable recipe.yaml
        return {}, []

    def steps(nodes: Any, prefix: str = "") -> list[tuple[str, dict[str, Any]]]:
        found = []
        for n in nodes or []:
            if isinstance(n, dict):
                found.append((prefix + str(n.get("id")), n))
                found += steps(n.get("steps"), f"{prefix}{n.get('id')}/")
        return found

    return doc, [(p, s) for p, s in steps(doc.get("steps")) if s.get("prompt") == f"{where}/prompt.md"]


def _step_gates(step: dict[str, Any]) -> list[dict[str, Any]]:
    return [g for g in step.get("gates") or [] if isinstance(g, dict)]


def _runs(gates: list[dict[str, Any]], command: str) -> bool:
    return any(g.get("type") == "script" and not g.get("advisory") and str(g.get("run", "")).strip() == command for g in gates)


def _backlog_steps(package: Path, where: str) -> list[str]:
    """The closing step built on the backlog kit keeps its pattern (``kit.step_pattern``; Decisions 0249, 0252): the kit's
    prompt and schema, the ``backlog`` record read and handed on as the kit says, the check of the new version against
    the result, and the owner's acceptance before it counts."""
    doc, steps = _kit_steps(package, where)
    if not steps:
        return []
    if len(steps) > 1:
        return [f"kit.step_pattern: steps {', '.join(p for p, _ in steps)} all use the backlog kit; one closing step updates the list"]
    [(path, step)] = steps
    gates = _step_gates(step)
    reads = {i.get("from") for i in step.get("inputs") or [] if isinstance(i, dict)}
    missing = [f"input {r}" for r in ("project.backlog", "run.inputs.backlog_items", f"{where.replace('static/', 'static.', 1)}/guide.md") if r not in reads]
    if step.get("output_schema") != f"{where}/result.schema.json":
        missing.append(f"output_schema {where}/result.schema.json")
    if step.get("for") != ["backlog"]:
        missing.append("for: [backlog]")
    if not _runs(gates, "baton backlog check --result"):
        missing.append("a script gate running `baton backlog check --result`")
    art = next((a for a in step.get("artifacts") or [] if isinstance(a, dict) and a.get("name") == "backlog"), None)
    if art is None or art.get("required") is not False or (art.get("publish") or {}).get("to") != "{{ paths.backlog }}/backlog.csv":
        missing.append("an artifact backlog, required: false, published to {{ paths.backlog }}/backlog.csv")

    def record(key: str) -> dict[str, Any]:
        return next((r for r in doc.get(key) or [] if isinstance(r, dict) and r.get("role") == "backlog"), {})

    inp, out = record("project_inputs"), record("project_outputs")
    if not inp or inp.get("required") is not False or inp.get("optional") is not True:
        missing.append("a project_inputs role backlog, required: false and optional: true")
    if (out.get("from"), out.get("media_type"), out.get("optional"), out.get("standing"), out.get("concurrency", "reconcile"), out.get("format", 1)) \
            != (f"steps.{path}.artifacts.backlog", "text/csv", True, True, "reconcile", 1):
        missing.append(f"a project_outputs role backlog from steps.{path}.artifacts.backlog: standing, optional, concurrency reconcile, media_type text/csv, format 1")
    accept = out.get("accept")
    if isinstance(accept, dict):
        if accept.get("owner_gate") is None:
            missing.append("accept.owner_gate: the owner accepts the job before its update counts")
    elif not any(g.get("type") == "human" and not g.get("advisory") for g in gates):
        missing.append("accept on the backlog record, naming the step where the owner accepts the job, or a human gate on this step")
    run_inputs = doc.get("run_inputs")
    schema = run_inputs.get("schema") if isinstance(run_inputs, dict) else run_inputs
    try:
        known = json.loads((package / str(schema)).read_text(encoding="utf-8"))["properties"]
    except (OSError, ValueError, KeyError, TypeError):  # expected: no run inputs, or a schema the loader reports
        known = {}
    if "backlog_items" not in known:
        missing.append("a run input backlog_items: the ids of the items this job takes on")
    return [f"kit.step_pattern: step {path} uses the backlog kit but lacks " + "; ".join(missing)] if missing else []


def _spec_by_example_steps(package: Path, where: str) -> list[str]:
    """Each step built on the spec-by-example kit keeps its pattern (``kit.step_pattern``; Decision 0200): the kit's
    prompt and output schema, the answers gate (`baton programs check-answers --result`), a review by another vendor against the kit's rubric, and a human gate
    for the owner's walk-through."""
    out = []
    for path, step in _kit_steps(package, where)[1]:
        gates = _step_gates(step)
        missing = []
        if step.get("output_schema") != f"{where}/result.schema.json":
            missing.append(f"output_schema {where}/result.schema.json")
        if not any(g.get("type") == "script" and str(g.get("run", "")).strip() == "baton programs check-answers --result" for g in gates):
            missing.append("a script gate running `baton programs check-answers --result`")
        if not any(g.get("type") == "review" and g.get("rubric") == f"{where}/review_rubric.md"
                   and (g.get("independence") or {}).get("level") in ("different_model", "different_vendor") for g in gates):
            missing.append(f"a review by another model or vendor with rubric {where}/review_rubric.md")
        if not any(g.get("type") == "human" for g in gates):
            missing.append("a human gate for the owner's walk-through")
        if missing:
            out.append(f"kit.step_pattern: step {path} uses the spec-by-example kit but lacks " + "; ".join(missing))
    return out
