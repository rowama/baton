from __future__ import annotations
import json, re, sys, zipfile, zlib
from pathlib import Path, PurePosixPath
import yaml
_QUOTES = str.maketrans({"\u201c": '"', "\u201d": '"', "\u201e": '"', "\u201f": '"', "\u2018": "'", "\u2019": "'", "\u201a": "'", "\u201b": "'"})
_FIELDS = ("idea", "context", "research", "profile_answers", "intake_answers", "approval_answers", "design_answers")
_EXPRESSIBLE = {"stop", "retry_with_guidance", "accept_risk"}  # "simplify" has no setting; "extend" is not a design word
_RULES = ("binding", "rating_condition", "loop_limit", "independence", "quote", "obligation")
class GiveUp(Exception): pass
def main(argv: list[str]) -> None:
    if len(argv) != 3:
        print("usage: conformance_check.py <inputs.json> <output folder>", file=sys.stderr)
        raise SystemExit(1)
    try:
        raw = json.loads(Path(argv[1]).read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError) as err:
        print(f"the inputs file cannot be read as JSON: {err}", file=sys.stderr)
        raise SystemExit(1) from err
    if not isinstance(raw, dict):
        print("the inputs must be a JSON object", file=sys.stderr)
        raise SystemExit(1)
    try:
        report = check(raw, Path.cwd())
    except GiveUp as err:
        print(str(err), file=sys.stderr)
        raise SystemExit(1) from err
    out = Path(argv[2])
    out.mkdir(parents=True, exist_ok=True)
    (out / "output.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
def check(inputs: dict, base: Path) -> dict:
    design = _design(inputs.get("design"))
    stages, ledger = _stages(design), _ledger(design)
    combinations, sources = _combinations(inputs.get("combinations")), _sources(inputs.get("sources"))
    package_rel = inputs.get("package")
    if not _project_path(package_rel):
        raise GiveUp("package must be a project-relative path of the draft package folder")
    pack = _open_pack(inputs, package_rel, base)
    try:
        try:
            manifest = yaml.safe_load(pack.read("recipe.yaml", sig=True) or "")
        except (OSError, UnicodeError, yaml.YAMLError, ValueError) as err:
            raise GiveUp(f"the package manifest cannot be read: {err}") from err
        if not isinstance(manifest, dict) or not isinstance(manifest.get("steps"), list):
            raise GiveUp("the package manifest has no steps list")
        leaves = _leaves(manifest["steps"])
        bound, extras = _bind(stages, leaves)
        corrections = _corrections(manifest, leaves)
        docs, seen = _Documents(inputs, sources, base), _values(combinations)
        bad: dict[str, list] = {rule: [] for rule in _RULES}
        skipped: list[str] = []
        for stage, leaf in zip(stages, bound):
            if leaf is None:
                bad["binding"].append(_item("binding", stage["id"], None, f"a package step for {stage['package_step'] or stage['id']}", "no step matches it", "recipe.yaml: steps"))
        for leaf in extras:
            bad["binding"].append(_item("binding", None, None, "a design stage for every package step", f"no stage matches the step {leaf['id']}", _where(leaf["chain"])))
        for stage, leaf in zip(stages, bound):
            if leaf is None:
                continue
            _ratings(bad, stage, leaf, combinations, seen)
            _loop(bad, skipped, stage, leaf, manifest, corrections, stages, bound)
            _independence(bad, stage, leaf, stages, bound)
        by_id = {entry["id"]: entry for entry in ledger}
        for entry in ledger:
            if entry.get("status") == "stated":
                _quote(bad, docs, None, entry.get("id"), entry.get("source"), entry.get("quote"))
        for stage, leaf in zip(stages, bound):
            for duty in stage["obligations"]:
                _quote(bad, docs, stage["id"], duty.get("ledger_id"), duty.get("source"), duty.get("quote"))
                _obligation(bad, pack, stage, leaf, duty, by_id.get(duty.get("ledger_id")))
        ordered = [item for rule in _RULES for item in bad[rule]]
        passed = not ordered
        quotes = sum(1 for entry in ledger if entry.get("status") == "stated") + sum(len(stage["obligations"]) for stage in stages)
        return {"passed": passed, "complete": passed and not skipped, "not_checked": skipped, "mismatches": ordered,
                "defects": [_defect(n, item) for n, item in enumerate(ordered, start=1)],
                "checked": {"bindings": len(stages), "loop_limits": sum(1 for stage in stages if stage["loop"] is not None),
                            "rating_conditions": len(stages), "independence": sum(1 for stage in stages if stage["independent_of"]),
                            "quotes": quotes, "obligations": sum(len(stage["obligations"]) for stage in stages)}}
    finally:
        pack.close()
def _project_path(ref: object) -> bool:
    return isinstance(ref, str) and bool(ref) and not ref.startswith("/") and "\\" not in ref and ".." not in PurePosixPath(ref).parts
def _design(value: object) -> dict:
    if isinstance(value, list):
        if not value or not isinstance(value[-1], dict):
            raise GiveUp("the design rounds are empty")
        outputs = value[-1].get("outputs")
        value = outputs.get("design") if isinstance(outputs, dict) else None
    if not isinstance(value, dict):
        raise GiveUp("the design cannot be read")
    return value
def _as_list(value: object, sid: str, what: str, allow_none: bool = True) -> list:
    if value is None and allow_none:
        return []
    if not isinstance(value, list):
        raise GiveUp(f"the stage {sid} has {what} that is not a list")
    return value
def _stages(design: dict) -> list[dict]:
    raw = design.get("stages")
    if not isinstance(raw, list) or not raw:
        raise GiveUp("the design has no stages")
    stages = []
    for item in raw:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            raise GiveUp("a design stage has no id")
        sid = item["id"]
        if "package_step" in item and not isinstance(item.get("package_step"), str):
            raise GiveUp(f"the stage {sid} names a package step that is not text")
        if "loop" in item and not isinstance(item.get("loop"), dict):
            raise GiveUp(f"the stage {sid} has a loop that is not an object")
        indep = _as_list(item.get("independent_of"), sid, "independent_of")
        if not all(isinstance(x, str) for x in indep):
            raise GiveUp(f"the stage {sid} names independent_of that is not a list of stages")
        duties = _as_list(item.get("obligations"), sid, "obligations")
        if any(not isinstance(duty, dict) for duty in duties):
            raise GiveUp(f"the stage {sid} has an obligation that is not an object")
        stages.append({"id": sid, "applies_to": item.get("applies_to"), "independent_of": list(indep), "obligations": list(duties),
                       "package_step": item.get("package_step") if isinstance(item.get("package_step"), str) else None,
                       "loop": item.get("loop") if isinstance(item.get("loop"), dict) else None})
    return stages
def _ledger(design: dict) -> list[dict]:
    raw = design.get("ledger")
    if not isinstance(raw, list):
        raise GiveUp("the design has no ledger")
    entries = []
    for entry in raw:
        if not isinstance(entry, dict) or not isinstance(entry.get("id"), str) or not entry["id"]:
            raise GiveUp("a ledger entry has no text id")
        if not isinstance(entry.get("status"), str) or not entry["status"]:
            raise GiveUp(f"the ledger entry {entry['id']} has no text status")
        entries.append(entry)
    return entries
def _combinations(value: object) -> list[dict]:
    if not isinstance(value, list) or not value or not all(isinstance(item, dict) for item in value):
        raise GiveUp("combinations must list every valid rating combination")
    for item in value:
        for axis, rating in item.items():
            if not isinstance(rating, str) or not rating:
                raise GiveUp(f"a rating combination's {axis} is not text")
    return value
def _sources(value: object) -> dict:
    if not isinstance(value, dict):
        raise GiveUp("sources must be an object mapping each cited name to a document")
    for name, ref in value.items():
        if not _project_path(ref):
            raise GiveUp(f"a cited document's path is not inside the project ({name})")
    return value
def _values(combinations: list[dict]) -> dict[str, set]:
    seen: dict[str, set] = {}
    for combo in combinations:
        for axis, rating in combo.items():
            seen.setdefault(str(axis), set()).add(rating)
    return seen
def _leaves(steps: list, chain: tuple[str, ...] = (), ancestors: tuple = ()) -> list[dict]:
    found = []
    for item in steps:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str) or not item["id"]:
            raise GiveUp("a package step has no text id")
        here, inner, line = chain + (item["id"],), item.get("steps"), ancestors + (item,)
        found.extend(_leaves(inner, here, line) if isinstance(inner, list) else [{"id": item["id"], "chain": here, "node": item, "lineage": list(line)}])
    return found
def _bind(stages: list[dict], leaves: list[dict]) -> tuple[list, list]:
    used: set[int] = set()
    chosen: list = [None] * len(stages)
    def find(token: str) -> int | None:
        full = [i for i, leaf in enumerate(leaves) if "/".join(leaf["chain"]) == token]
        if len(full) == 1:
            return full[0]
        last = [i for i, leaf in enumerate(leaves) if leaf["id"] == token]
        return last[0] if len(last) == 1 else None
    for index, stage in enumerate(stages):
        token = stage["package_step"] if stage["package_step"] is not None else stage["id"]  # id only when package_step is absent
        at = find(token)
        if at is not None:
            chosen[index] = leaves[at]; used.add(at)
    return chosen, [leaf for i, leaf in enumerate(leaves) if i not in used]
def _where(chain: tuple[str, ...], *tail: str) -> str:
    parts = ["steps"]
    for i, name in enumerate(chain):
        parts += ["steps", name] if i else [name]
    return "recipe.yaml: " + ".".join((*parts, *tail))
def _holds(applies_to: object, combo: dict) -> bool:
    if applies_to is None or applies_to == {} or applies_to == []:
        return True
    if isinstance(applies_to, list):
        return combo.get("level") in applies_to
    if not isinstance(applies_to, dict):
        return True
    return any(combo.get(axis) in values for axis, values in applies_to.items() if isinstance(values, list))
def _enabled(conds: list, combinations: list[dict]) -> list[dict]:
    return [combo for combo in combinations if all(_holds(cond, combo) for cond in conds)]
def _pairs(applies_to: object) -> list[tuple[str, str]]:
    rows = [("level", applies_to)] if isinstance(applies_to, list) else list(applies_to.items()) if isinstance(applies_to, dict) else []
    pairs: list[tuple[str, str]] = []
    for axis, values in rows:
        if not isinstance(values, list):
            continue
        for value in values:
            if not isinstance(value, str):
                raise GiveUp(f"the rating condition for {axis} names a value that is not text")
            pairs.append((str(axis), value))
    return pairs
def _ratings(bad: dict, stage: dict, leaf: dict, combinations: list[dict], seen: dict[str, set]) -> None:
    conds = [stage["applies_to"]] + [node.get("applies_to") for node in leaf["lineage"]]
    unknown: list[str] = []
    for cond in conds:
        for axis, value in _pairs(cond):
            name = f"{axis}={value}"
            if value not in seen.get(axis, ()) and name not in unknown:
                unknown.append(name)
    where = _where(leaf["chain"], "applies_to")
    if unknown:
        bad["rating_condition"].append(_item("rating_condition", stage["id"], None, "every value named in the condition appears in the combinations", f"{', '.join(unknown)} is in no combination", where))
    design_on, package_on = _enabled([stage["applies_to"]], combinations), _enabled([node.get("applies_to") for node in leaf["lineage"]], combinations)
    design_keys, package_keys = {_key(combo) for combo in design_on}, {_key(combo) for combo in package_on}
    missing = [combo for combo in design_on if _key(combo) not in package_keys]
    extra = [combo for combo in package_on if _key(combo) not in design_keys]
    if missing or extra:
        bad["rating_condition"].append(_item("rating_condition", stage["id"], None, "switched on by the design and not by the package: " + _combos(missing), "switched on by the package and not by the design: " + _combos(extra), where))
def _key(combo: dict) -> tuple:
    return tuple(sorted((str(k), v) for k, v in combo.items()))
def _combos(combos: list[dict]) -> str:
    return "none" if not combos else "; ".join(", ".join(f"{axis}={value}" for axis, value in combo.items()) or "(no ratings)" for combo in combos)
def _loop(bad, skipped, stage, leaf, manifest, corrections, stages, bound) -> None:
    loop = stage["loop"]
    if loop is None:
        return
    shared = loop.get("shared_with") or []
    if not isinstance(shared, list) or not all(isinstance(item, str) for item in shared):
        raise GiveUp(f"the stage {stage['id']} shares its loop with something that is not a list of stages")
    limit = loop.get("limit")
    if type(limit) is not int or limit < 1:
        raise GiveUp(f"the stage {stage['id']} has a loop limit that is not a whole number of at least 1")
    members = [stage["id"], *shared]
    by_id = {one["id"]: got for one, got in zip(stages, bound)}
    wanted: set[str] | None = set()
    for sid in members:
        target = by_id.get(sid)
        if target is None:
            wanted = None
            break
        wanted.add("/".join(target["chain"]))  # stages on one step count as one member
    cands = _candidates(leaf, manifest, corrections)
    exact = [item for item in cands if wanted is not None and set(item["members"]) == wanted]
    tier = next(([item for item in exact if item.get("kind") == kind] for kind in ("rule", "group", "attempts") if any(item.get("kind") == kind for item in exact)), [])
    multi = len({item["limit"] for item in tier}) > 1
    found = next((item for item in tier if item["limit"] == limit), tier[0]) if multi else (min(tier, key=lambda item: (0 if item["expressible"] else 1, -item.get("depth", 0), item["limit_where"])) if tier else _nearest(cands, wanted))
    if multi:
        _extras(bad, stage, tier, limit, members, _limits(stages, bound, wanted))
    else:
        got_limit = None if found is None else found["limit"]
        same = found is not None and wanted is not None and set(found["members"]) == wanted
        if found is None or not same or got_limit != limit:
            if found is None or got_limit is None:
                got, where = "no limit", "recipe.yaml: corrections" if found is None else (found["limit_where"] if same else found["members_where"])
            elif not same:
                got, where = f"at most {got_limit} rounds, shared by {', '.join(found['members'])}", found["members_where"]
            else:
                got, where = f"at most {got_limit} rounds, shared by {', '.join(members)}", found["limit_where"]
            bad["loop_limit"].append(_item("loop_limit", stage["id"], None, f"at most {limit} rounds, shared by {', '.join(members)}", got, where))
    _at_limit(bad, skipped, stage, found, loop)
def _at_limit(bad, skipped, stage, found, loop) -> None:
    at_limit = loop.get("at_limit")
    if at_limit is None:
        return
    if not isinstance(at_limit, list) or not all(isinstance(item, str) for item in at_limit):
        raise GiveUp(f"the stage {stage['id']} offers a limit choice that is not text")
    if not at_limit:
        return
    if found is None or not found["expressible"] or any(item not in _EXPRESSIBLE for item in at_limit):
        skipped.append(f"{stage['id']}: at_limit ({', '.join(at_limit)})")
        return
    offered, fresh_ok = list(found["offered"]), found.get("count") == "review_round"
    comparable = [item for item in at_limit if item != "retry_with_guidance" or fresh_ok]
    got = [item for item in offered if item != "extend" and (item != "retry_with_guidance" or fresh_ok)]
    if set(comparable) != set(got):
        bad["loop_limit"].append(_item("loop_limit", stage["id"], None, f"at the limit: {', '.join(comparable)}", f"at the limit: {', '.join(got) or 'nothing'}", found["at_where"]))
    if "extend" in offered or (not fresh_ok and "retry_with_guidance" in at_limit):
        skipped.append(f"{stage['id']}: at_limit ({', '.join(at_limit)})")
def _nearest(cands: list[dict], wanted: set[str] | None) -> dict | None:
    if not cands:
        return None
    blank: set[str] = set() if wanted is None else wanted
    return min(cands, key=lambda item: (len(blank.symmetric_difference(item["members"])), 0 if item["expressible"] else 1, -item.get("depth", 0)))
def _limits(stages: list[dict], bound: list, wanted: set[str]) -> set:
    by_id = {one["id"]: got for one, got in zip(stages, bound)}
    found: set = set()
    for stage in stages:
        loop, shared = stage["loop"] or {}, (stage["loop"] or {}).get("shared_with") or []
        if type(loop.get("limit")) is not int or not isinstance(shared, list):
            continue
        paths = ["/".join(by_id[sid]["chain"]) if isinstance(sid, str) and by_id.get(sid) else None for sid in (stage["id"], *shared)]
        if None not in paths and set(paths) == wanted:
            found.add(loop["limit"])
    return found
def _extras(bad, stage, founds, limit, members, accounted) -> None:
    expect = f"at most {limit} rounds, shared by {', '.join(members)}"
    pkg = {item["limit"] for item in founds}
    show = [item for item in founds if item["limit"] not in accounted] or ([] if limit in pkg else founds)
    for item in show:
        got = "no limit" if item["limit"] is None else f"at most {item['limit']} rounds, shared by {', '.join(members)}"
        bad["loop_limit"].append(_item("loop_limit", stage["id"], None, expect, got, item["limit_where"]))
def _candidates(leaf, manifest, corrections) -> list[dict]:
    found = []
    for depth, (node, chain) in enumerate(_groups(manifest.get("steps") or [], leaf["chain"])):
        limit = node.get("max_iterations") if isinstance(node.get("max_iterations"), int) else None
        found.append(_record(limit, node.get("_member_steps") or [], _where(chain, "max_iterations"), _where(chain, "steps"), False, [], _where(chain), None) | {"depth": depth, "kind": "group"})
    named = set(leaf["chain"]) | {"/".join(leaf["chain"])}
    found += [rule for rule in corrections if rule["raw"] & named]
    path, own = "/".join(leaf["chain"]), leaf["node"].get("max_attempts")
    defaults = manifest.get("defaults") if isinstance(manifest.get("defaults"), dict) else {}
    where = _where(leaf["chain"], "max_attempts")
    if not isinstance(own, int):
        own, where = (defaults.get("max_attempts"), "recipe.yaml: defaults.max_attempts") if isinstance(defaults.get("max_attempts"), int) else (None, where)
    found.append(_record(own if isinstance(own, int) or own is None else None, [path], where, where, False, [], where, None) | {"kind": "attempts"})
    return found
def _record(limit, members, limit_where, members_where, expressible, offered, at_where, count) -> dict:
    return {"limit": limit, "members": list(members), "limit_where": limit_where, "members_where": members_where, "expressible": expressible, "offered": offered, "at_where": at_where, "count": count, "depth": 0}
def _groups(steps: list, chain: tuple[str, ...]) -> list[tuple[dict, tuple[str, ...]]]:
    found, cursor, walked = [], steps, ()
    for name in chain[:-1]:
        node = next((item for item in cursor if isinstance(item, dict) and item.get("id") == name), None)
        if node is None:
            break
        walked = walked + (name,)
        if isinstance(node.get("max_iterations"), int) or isinstance(node.get("repeat_until"), str):
            found.append((node, walked))
        inner = node.get("steps")
        cursor = inner if isinstance(inner, list) else []
    return found
def _corrections(manifest: dict, leaves: list[dict]) -> list[dict]:
    rules = manifest.get("corrections") or []
    if not isinstance(rules, list):
        raise GiveUp("the package corrections are not a list")
    def steps_for(token: str) -> list[str]:
        exact = [leaf for leaf in leaves if leaf["id"] == token or "/".join(leaf["chain"]) == token]
        return ["/".join(leaf["chain"]) for leaf in (exact or [leaf for leaf in leaves if token in leaf["chain"]])]
    _stamp(manifest.get("steps") or [], (), leaves)
    built = []
    for rule in rules:
        if not isinstance(rule, dict) or not isinstance(rule.get("id"), str) or not rule["id"]:
            raise GiveUp("a correction rule has no id")
        routes = rule.get("routes") or []
        if not isinstance(routes, list):
            raise GiveUp(f"the correction rule {rule.get('id')} has routes that are not a list")
        raw: set[str] = set()
        members: list[str] = []
        def add(token: object) -> None:
            if isinstance(token, str):
                raw.add(token)
                members.extend(steps_for(token))
        subject = rule.get("subject") if isinstance(rule.get("subject"), dict) else {}
        add(subject.get("step"))
        add(subject.get("group"))
        for route in routes:
            if not isinstance(route, dict):
                continue
            when = route.get("when") if isinstance(route.get("when"), dict) else {}
            add(when.get("step"))
            dests = route.get("to") or []
            if not isinstance(dests, list):
                raise GiveUp(f"the correction rule {rule['id']} has a route whose destination is not a list")
            for dest in dests:
                if isinstance(dest, dict):
                    add(dest.get("step"))
                    add(dest.get("group_entry"))
        ident = rule["id"]
        built.append(_record(rule.get("limit") if isinstance(rule.get("limit"), int) else None, list(dict.fromkeys(members)),
                             f"recipe.yaml: corrections.{ident}.limit", f"recipe.yaml: corrections.{ident}", True, _offered(rule.get("at_limit")),
                             f"recipe.yaml: corrections.{ident}.at_limit", rule.get("count") if isinstance(rule.get("count"), str) else None) | {"raw": raw, "kind": "rule"})
    return built
def _offered(at_limit: object) -> list[str]:
    if at_limit is None:
        return []
    if not isinstance(at_limit, list):
        raise GiveUp("a correction rule's at_limit is not a list")
    offered: list[str] = []
    labels = (("fresh_guidance", "retry_with_guidance"), ("waive", "accept_risk"), ("extend", "extend"))
    for item in at_limit:
        name = "stop" if item == "stop" else None
        if isinstance(item, dict):
            name = next((label for key, label in labels if item.get(key) not in (None, False)), None)
        if name and name not in offered:
            offered.append(name)
    return offered
def _stamp(steps: list, chain: tuple[str, ...], leaves: list[dict]) -> None:
    for item in steps:
        if not isinstance(item, dict) or not isinstance(item.get("id"), str):
            continue
        here, inner = chain + (item["id"],), item.get("steps")
        if isinstance(inner, list):
            _stamp(inner, here, leaves)
            under = [leaf for leaf in leaves if leaf["chain"][: len(here)] == here]
            item["_member_steps"] = list(dict.fromkeys("/".join(leaf["chain"]) for leaf in under))
def _independence(bad, stage, leaf, stages, bound) -> None:
    required = stage["independent_of"]
    if not required:
        return
    blocks, declared = _blocks(leaf["node"]), set()
    for block in blocks:
        declared |= _froms(block)
    by_id = {one["id"]: got for one, got in zip(stages, bound)}
    missing, weak = False, []
    for sid in required:
        target = by_id.get(sid)
        names = set() if target is None else {target["id"], "/".join(target["chain"])}
        hits = [block for block in blocks if names & _froms(block)]
        if target is None or not hits:
            missing = True
        elif not any(block.get("level") == "different_vendor" for block in hits):
            weak.append(sid)
    where = _where(leaf["chain"], "independence")
    if missing:
        found = "not declared" if not declared else "declared " + ", ".join(sorted(declared))
        bad["independence"].append(_item("independence", stage["id"], None, "independent of " + ", ".join(required), found, where))
    elif weak:
        bad["independence"].append(_item("independence", stage["id"], None, "independent of " + ", ".join(required) + " from a different vendor", "declared " + ", ".join(weak) + " at another level", where))
def _blocks(node: dict) -> list[dict]:
    found = [node["independence"]] if isinstance(node.get("independence"), dict) else []
    gates = node.get("gates") or []
    if not isinstance(gates, list):
        raise GiveUp(f"the step {node.get('id')} has gates that are not a list")
    found += [gate["independence"] for gate in gates if isinstance(gate, dict) and isinstance(gate.get("independence"), dict)]
    return found
def _froms(block: dict) -> set[str]:
    source = block.get("from_step")
    return {item for item in (source if isinstance(source, list) else [source]) if isinstance(item, str)}
class _Documents:
    def __init__(self, inputs: dict, sources: dict, base: Path):
        self.inputs, self.sources, self.base, self._cache = inputs, sources, base, {}
    def known(self, name: object) -> bool:
        return isinstance(name, str) and isinstance(self.sources.get(name), str)
    def open(self, name: object) -> list[str] | None:
        if not self.known(name):
            return None
        ref = self.sources[name]
        if ref not in self._cache:
            self._cache[ref] = self._load(ref)
        return self._cache[ref]
    def _load(self, ref: str) -> list[str] | None:
        numbered = re.fullmatch(r"context/([1-9][0-9]*)", ref)
        if numbered:
            value, number = self.inputs.get("context"), int(numbered.group(1))
            if isinstance(value, list):
                value = value[number - 1] if 1 <= number <= len(value) else None
            elif number != 1:
                value = None
            return _pieces(value)
        if ref in _FIELDS and ref in self.inputs:
            return _pieces(self.inputs[ref])
        if not _project_path(ref):
            raise GiveUp(f"a cited document's path is not inside the project ({ref})")
        path = self.base / ref
        if not path.is_file():
            return None
        try:
            return [path.read_text(encoding="utf-8")]
        except (OSError, UnicodeError) as err:
            raise GiveUp(f"a cited document cannot be read ({ref}): {err}") from err
def _pieces(value: object, top: bool = True, answers: bool = False) -> list[str] | None:
    if value is None:
        return None if top else []
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict) and isinstance(value.get("path"), str) and "media_type" in value:
        file = Path(value["path"])
        if not file.is_file():
            return None
        try:
            return [file.read_text(encoding="utf-8")]
        except (OSError, UnicodeError) as err:
            raise GiveUp(f"a cited document cannot be read ({file.name}): {err}") from err
    if isinstance(value, dict) and "ask" in value:  # one answer record: the owner's words, never the question or an option id
        parts = [value["owner_words"]] if isinstance(value.get("owner_words"), str) else []
        options = {opt if isinstance(opt, str) else opt.get("id") for opt in value.get("options") or [] if isinstance(opt, (str, dict))}
        if isinstance(value.get("answer"), str) and value["answer"] not in options:
            parts.append(value["answer"])
        return parts
    if not isinstance(value, (list, dict)):
        return []
    parts: list[str] = []
    pairs = enumerate(value) if isinstance(value, list) else value.items()
    for key, item in pairs:
        if isinstance(value, dict) and answers and key == "question":
            continue
        got = _pieces(item, False, answers if isinstance(value, list) else key == "answers")
        if got is None:
            return None
        parts.extend(got)
    return parts
def normalize(text: str) -> str:
    return re.sub(r"[ \t\n]+", " ", text.replace("\r\n", "\n").replace("\r", "\n").translate(_QUOTES)).strip()
def _quote(bad, docs: _Documents, stage, ledger_id, source, quote) -> None:
    lid = ledger_id if isinstance(ledger_id, str) else None
    if not isinstance(quote, str):
        bad["quote"].append(_item("quote", stage, lid, f"the quote in {source}", "the entry names no quote", str(source)))
        return
    shown = f'the quote "{quote}" in {source}'
    pieces = docs.open(source) if docs.known(source) else None
    if not docs.known(source):
        bad["quote"].append(_item("quote", stage, lid, shown, f"{source} is not among the sources given", str(source)))
    elif pieces is None:
        bad["quote"].append(_item("quote", stage, lid, shown, "the document was not given", str(source)))
    elif not any(normalize(quote) in normalize(part) for part in pieces):
        bad["quote"].append(_item("quote", stage, lid, shown, "the quote is not in the document", str(source)))
def _obligation(bad, pack: "Pack", stage: dict, leaf: dict | None, duty: dict, entry: dict | None) -> None:
    lid = duty.get("ledger_id")
    if not isinstance(lid, str):
        return
    sid = stage["id"]
    if entry is None:
        bad["obligation"].append(_item("obligation", sid, lid, f"{lid} in the ledger", f"no ledger entry {lid}", "ledger"))
        return
    status = entry.get("status")
    same = entry.get("source") == duty.get("source") and normalize(str(entry.get("quote") or "")) == normalize(str(duty.get("quote") or ""))
    if status == "stated" and not same:
        bad["obligation"].append(_item("obligation", sid, lid, f"{lid}'s source and quote equal the ledger entry", "the source or the quote differs from the ledger entry", "ledger"))
    if status == "confirmed":
        words = entry.get("owner_words") if isinstance(entry.get("owner_words"), str) else ""
        if normalize(str(duty.get("quote") or "")) not in normalize(words):
            bad["obligation"].append(_item("obligation", sid, lid, f'the quote "{duty.get("quote")}" in the owner\'s words for {lid}', "the quote is not in the owner's words", f"ledger.{lid}.owner_words"))
    expect = f"{lid} named in the instructions of {sid}"
    if leaf is None:
        bad["obligation"].append(_item("obligation", sid, lid, expect, "no step is bound for this stage", "recipe.yaml: steps"))
        return
    prompt = leaf["node"].get("prompt")
    if not isinstance(prompt, str):
        bad["obligation"].append(_item("obligation", sid, lid, expect, "the step names no instructions file", _where(leaf["chain"], "prompt")))
        return
    text = pack.read(prompt)
    if text is None or re.search(r"(?<![A-Za-z0-9_])" + re.escape(lid) + r"(?![A-Za-z0-9_])", text) is None:
        bad["obligation"].append(_item("obligation", sid, lid, expect, f"{lid} is not in the file", prompt))
class Pack:
    def __init__(self, folder: Path | None, archive: zipfile.ZipFile | None, alias: dict[str, str], prefix: str):
        self.folder, self.archive, self.alias, self.prefix = folder, archive, alias, prefix
    def close(self) -> None:
        if self.archive is not None:
            self.archive.close()
    def read(self, rel: str, sig: bool = False) -> str | None:
        pure = PurePosixPath(rel)
        if pure.is_absolute() or ".." in pure.parts or "\\" in rel:
            return None
        key = f"{self.prefix}/{pure.as_posix()}" if self.prefix else pure.as_posix()
        encoding = "utf-8-sig" if sig else "utf-8"
        try:
            if self.archive is not None:
                name = self.alias.get(key)
                return None if name is None else self.archive.read(name).decode(encoding)
            assert self.folder is not None
            path, root = (self.folder / key).resolve(), self.folder.resolve()
            if not path.is_relative_to(root) or not path.is_file():
                return None
            return path.read_text(encoding=encoding)
        except (zipfile.BadZipFile, OSError, RuntimeError, UnicodeError, zlib.error) as err:
            raise GiveUp(f"the package cannot be read ({rel}): {err}") from err
def _open_pack(inputs: dict, package_rel: str, base: Path) -> Pack:
    given = inputs.get("package_files")
    rel = PurePosixPath(package_rel)
    if isinstance(given, dict) and isinstance(given.get("path"), str):
        path = Path(given["path"])
        if path.is_file():
            return _from_zip(path, package_rel)
        if not path.is_dir():
            raise GiveUp("the package files were not given")
        prefix = next((item for item in (rel.as_posix(), rel.name) if (path / item / "recipe.yaml").is_file()), None)
        if prefix is None:
            raise GiveUp(f"the package folder {package_rel} cannot be found")
        return Pack(path, None, {}, prefix)
    folder = base / rel
    if (folder / "recipe.yaml").is_file():
        return Pack(folder, None, {}, "")
    raise GiveUp(f"the package folder {package_rel} cannot be found")
def _from_zip(path: Path, package_rel: str) -> Pack:
    if not zipfile.is_zipfile(path):
        raise GiveUp("the package files are neither a folder nor a zip archive")
    try:
        archive = zipfile.ZipFile(path)
    except (zipfile.BadZipFile, OSError, RuntimeError) as err:
        raise GiveUp(f"the package archive cannot be read: {err}") from err
    try:
        alias: dict[str, str] = {}
        for info in archive.infolist():
            pure = PurePosixPath(info.filename.replace("\\", "/"))
            if pure.is_absolute() or ".." in pure.parts:
                raise GiveUp("the package archive contains a path outside itself")
            alias.setdefault(pure.as_posix(), info.filename)
        rel = PurePosixPath(package_rel)
        prefix = next((item for item in (rel.as_posix(), rel.name) if f"{item}/recipe.yaml" in alias), None)
        if prefix is None:
            raise GiveUp(f"the package folder {package_rel} cannot be found")
        return Pack(None, archive, alias, prefix)
    except Exception:
        archive.close()
        raise
def _item(rule: str, stage: str | None, ledger_id: str | None, expected: str, found: str, where: str) -> dict:
    return {"rule": rule, "stage": stage, "ledger_id": ledger_id, "expected": expected, "found": found, "where": where}
def _defect(number: int, item: dict) -> dict:
    who, head = item["stage"] or item["ledger_id"], item["rule"]
    return {"id": f"M-{number}", "description": f"{(head + ', ' + who) if who else head}: expected {item['expected']}; found {item['found']} ({item['where']})"}
if __name__ == "__main__":
    main(sys.argv)
