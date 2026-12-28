"""Recipe loading, validation (§5.3), neutrality lint, and per-level plans.

``load_recipe`` either returns a fully checked recipe or raises ``RecipeError``
carrying *every* problem found, each with a stable ``code``. Checks run in
stages; a stage that fails stops the later ones only when they could not
produce meaningful results (e.g. no structural checks on an unparsable file).
"""

from __future__ import annotations

import copy
import hashlib
import json
import re
from dataclasses import dataclass, field
from pathlib import Path, PurePosixPath
from typing import Any, Iterable, Iterator

import jinja2
from jinja2 import meta as jinja_meta
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError
from pydantic import ValidationError

from . import refs, schema_instance, tailoring, programs, versions
from . import vocab as vocab_mod
from .data import YamlError, load_yaml, read_text
from .models import (
    IMPLICIT_GATE_TYPES,
    FindingsGate,
    Group,
    HumanGate,
    Issue,
    ProgramVerdictGate,
    Plan,
    PlanAxis,
    PlanAxisValue,
    PlanGate,
    PlanLevel,
    PlanStep,
    Recipe,
    Requires,
    ReviewGate,
    ScriptGate,
    Step,
    ProgramSpec,
)
from .vocab import Vocabulary

RECIPE_FILE = "recipe.yaml"
FINDINGS_SCHEMA_REF = "baton:findings"
FORBIDDEN_KEYS = frozenset({"worker", "model", "adapter", "provider", "profile", "api_key", "auth"})
PUBLISH_VARIABLES = frozenset({"paths", "run", "project"})
MAX_GROUP_DEPTH = 2  # a group may contain a group, but no deeper (§5.4)
DRAFT_2020_12 = "https://json-schema.org/draft/2020-12/schema"
_TEXT_DIRS = ("prompts", "templates", "schemas", "static", programs.PROGRAMS_DIR)
# Ids name roles, never positions (§5.8): "step1", "s2", "phase_3", "step01_design", "review_2".
AXIS_NAME = re.compile(r"^[a-z][a-z0-9_]*$")
POSITIONAL_ID = re.compile(r"^(?:step|stage|phase|part|task)_?\d+(?:_|$)|^[sp]_?\d+$|_\d+$")

Node = Step | Group


class RecipeError(Exception):
    def __init__(self, issues: list[Issue]):
        self.issues = issues
        errors = [i for i in issues if i.severity == "error"]
        super().__init__("\n".join(str(i) for i in errors) or "recipe invalid")

    def codes(self) -> set[str]:
        return {i.code for i in self.issues if i.severity == "error"}


@dataclass
class LoadedRecipe:
    recipe: Recipe
    root: Path
    sha256: str
    vocab: Vocabulary
    warnings: list[Issue] = field(default_factory=list)
    schemas: dict[str, dict] = field(default_factory=dict)  # recipe-relative path -> schema
    programs: dict[str, programs.LoadedProgram] = field(default_factory=dict)  # program id -> checked program (§5.9)
    hints: dict[str, dict] = field(default_factory=dict)  # recipe-relative path -> checked interaction hints (§5.3)


def load_recipe(root: str | Path) -> LoadedRecipe:
    loaded, issues = validate_recipe(root)
    if loaded is None or any(i.severity == "error" for i in issues):
        raise RecipeError(issues)
    return loaded


def validate_recipe(root: str | Path) -> tuple[LoadedRecipe | None, list[Issue]]:
    checker = _Checker(Path(root))
    loaded = checker.run()
    return loaded, checker.issues


def inspect_recipe(root: str | Path) -> tuple[LoadedRecipe | None, list[Issue]]:
    """``validate_recipe`` for a reader, never for a run: a recipe with errors is still returned when its steps were
    read and their links make sense (Decision 0222, item 2). Anything that runs or vendors uses ``load_recipe``."""
    checker = _Checker(Path(root))
    loaded = checker.run()
    if loaded is None and checker.steps_readable:
        loaded = checker.loaded()
    return loaded, checker.issues


# ---------------------------------------------------------------------------
# Scopes: the step lists a step id can be resolved in
# ---------------------------------------------------------------------------


@dataclass
class _Scope:
    """One list of sibling steps (the top level, or one group's steps)."""

    group: Group | None
    nodes: dict[str, Node]
    ancestors: dict[str, set[str]] = field(default_factory=dict)


@dataclass
class _Place:
    """Where a node sits: its scope and its chain of enclosing groups (outermost first)."""

    scope: _Scope
    chain: tuple[Group, ...]

    @property
    def path(self) -> str:
        return "/".join(g.id for g in self.chain)


class _Checker:
    def __init__(self, root: Path):
        self.root = root
        self.issues: list[Issue] = []
        self.schemas: dict[str, dict] = {}
        self.hints: dict[str, dict] = {}
        self.recipe: Recipe
        self.vocab: Vocabulary
        self.places: dict[str, _Place] = {}
        self.top: _Scope
        self.programs: dict[str, programs.LoadedProgram | None] = {}  # None: named but not loadable
        self.steps_readable = False  # the steps were read and their links resolve, whatever else is wrong

    # -- reporting -------------------------------------------------------

    def error(self, code: str, where: str, message: str) -> None:
        self.issues.append(Issue(code=code, where=where, message=message))

    def warn(self, code: str, where: str, message: str) -> None:
        self.issues.append(Issue(code=code, where=where, message=message, severity="warning"))

    def has_errors(self) -> bool:
        return any(i.severity == "error" for i in self.issues)

    def where(self, node: Node) -> str:
        place = self.places.get(node.id)
        prefix = place.path + "/" if place and place.path else ""
        return f"{prefix}{node.id}"

    # -- driver ----------------------------------------------------------

    def run(self) -> LoadedRecipe | None:
        raw = self._read()
        if raw is not None:
            raw = self._bring_current(raw)
        if raw is None or not self._check_versions(raw):
            return None
        stripped = self._lint_neutrality(raw, RECIPE_FILE)
        try:
            self.recipe = Recipe.model_validate(stripped)
        except ValidationError as e:
            self._translate(e, stripped)
            return None
        n_before = len(self.issues)
        self._index()
        if any(i.severity == "error" for i in self.issues[n_before:]):
            return None
        n_graph = len(self.issues)
        self._check_graph()
        self.steps_readable = not any(i.severity == "error" for i in self.issues[n_graph:])
        self._check_run_inputs()
        self._check_project_inputs()
        self._check_project_outputs()
        self._check_record_formats()
        self._check_when_unbound()
        self._check_records()
        if self.recipe.retired is not None and self.recipe.retired.replaced_by == self.recipe.id:
            self.error("recipe.retired_by_itself", "retired.replaced_by", "a recipe cannot be replaced by itself")
        for node, place in self._walk():
            if node.only_if is not None:
                self._check_only_if(node, place)
            if isinstance(node, Group):
                self._check_group(node, place)
            else:
                self._check_step(node, place)
        self._check_proposing()
        if self.steps_readable:
            from . import acceptance, corrections

            for code, where, message in corrections.problems(self.recipe):
                self.error(code, where, message)
            for code, where, message in acceptance.problems(self.recipe):
                self.error(code, where, message)
        self._check_program_dirs()
        self._check_sme()
        self._check_complexity()
        self._lint_crosswalks()
        self._lint_text_files()
        if self.has_errors():
            return None
        return self.loaded()

    def loaded(self) -> LoadedRecipe:
        return LoadedRecipe(
            recipe=self.recipe,
            root=self.root,
            sha256=package_sha256(self.root),
            vocab=self.vocab,
            warnings=[i for i in self.issues if i.severity == "warning"],
            schemas=self.schemas,
            programs={k: v for k, v in self.programs.items() if v is not None},
            hints=self.hints,
        )

    def _read(self) -> Any:
        path = self.root / RECIPE_FILE
        if not path.is_file():
            self.error("file.missing", RECIPE_FILE, f"no {RECIPE_FILE} in {self.root}")
            return None
        try:
            raw = load_yaml(path)
        except YamlError as e:
            code = "yaml.duplicate_key" if "duplicate key" in str(e) else "yaml.invalid"
            self.error(code, RECIPE_FILE, str(e))
            return None
        if not isinstance(raw, dict):
            self.error("recipe.not_a_mapping", RECIPE_FILE, "recipe.yaml must be a YAML mapping")
            return None
        return raw

    def _bring_current(self, raw: dict) -> dict:
        """The recipe in the current format: the previous one upcast in memory; an older one from its
        migrated copy (``migrate``, §14.2). Anything else is left for ``_check_versions`` to refuse."""
        status = versions.classify("recipe", raw.get("format"))
        if status == "needs_migration":
            copy_ = migrated_recipe(self.root)
            if copy_ is not None:
                raw, status = copy_, versions.classify("recipe", copy_.get("format"))
        if status == "readable":
            raw = versions.upcast("recipe", raw)
        return raw

    def _check_versions(self, raw: dict) -> bool:
        ok = True
        fmt = raw.get("format")
        problem = versions.format_problem("recipe", fmt, "this recipe")
        if problem is not None:
            code, message = problem
            # Too new or unknown keeps its Phase 1 code (the message names the launcher); too old names migrate.
            self.error(code if code == "format.needs_migration" else "format.unsupported", "format", message)
            ok = False
        vocab_id = raw.get("capabilities_vocab")
        try:
            self.vocab = vocab_mod.load(str(vocab_id))
        except vocab_mod.UnknownVocabulary:
            self.error(
                "vocab.unsupported",
                "capabilities_vocab",
                f"capability vocabulary {vocab_id!r} is not known "
                f"(supported: {', '.join(vocab_mod.supported())})",
            )
            ok = False
        return ok

    # -- neutrality ------------------------------------------------------

    def _lint_neutrality(self, raw: dict, filename: str) -> dict:
        """Report vendor-specific keys and values; return a copy without forbidden keys."""
        stripped = copy.deepcopy(raw)

        def visit(value: Any, where: str) -> Any:
            if isinstance(value, dict):
                out = {}
                for k, v in value.items():
                    key = str(k)
                    loc = f"{where}.{key}" if where else key
                    if key in FORBIDDEN_KEYS:
                        self.error(
                            "neutrality.forbidden_key",
                            f"{filename}:{loc}",
                            f"key {key!r} is not allowed in a recipe; recipes declare capabilities, "
                            "never workers, models or vendors",
                        )
                        continue
                    self._vendor_value(key, f"{filename}:{loc}")
                    out[k] = visit(v, loc)
                return out
            if isinstance(value, list):
                return [visit(v, f"{where}[{i}]") for i, v in enumerate(value)]
            if isinstance(value, str):
                self._vendor_value(value, f"{filename}:{where}")
            return value

        return visit(stripped, "")

    def _vendor_value(self, text: str, where: str) -> None:
        hit = self.vocab.find_vendor_string(text)
        if hit:
            self.error(
                "neutrality.vendor_string",
                where,
                f"{text!r} contains vendor string {hit!r}; recipes must be model-neutral",
            )

    def _lint_crosswalks(self) -> None:
        cw_dir = self.root / "crosswalks"
        if not cw_dir.is_dir():
            return
        for f in sorted(cw_dir.glob("*.yaml")):
            rel = f.relative_to(self.root).as_posix()
            try:
                data = load_yaml(f)
            except YamlError as e:
                self.error("yaml.invalid", rel, str(e))
                continue
            if isinstance(data, (dict, list)):
                self._lint_neutrality(data if isinstance(data, dict) else {"_": data}, rel)
            for issue in crosswalk_issues(data, self.recipe, rel):
                self.issues.append(issue)

    def _lint_text_files(self) -> None:
        for d in _TEXT_DIRS:
            base = self.root / d
            if not base.is_dir():
                continue
            for f in sorted(p for p in base.rglob("*") if p.is_file()):
                try:
                    text = read_text(f)
                except (UnicodeDecodeError, OSError):  # expected: binary or vanished files hold no references
                    continue
                hit = self.vocab.find_vendor_string(text)
                if hit:
                    self.warn(
                        "neutrality.vendor_mention",
                        f.relative_to(self.root).as_posix(),
                        f"mentions vendor string {hit!r} (allowed in prose, but check it is not an instruction)",
                    )

    # -- pydantic errors -------------------------------------------------

    def _translate(self, exc: ValidationError, raw: dict) -> None:
        for err in exc.errors():
            where = _readable_loc(raw, err["loc"])
            etype = err["type"]
            ctx = err.get("ctx") or {}
            if etype == "union_tag_invalid" and "type" in str(ctx.get("discriminator", "")):
                tag = ctx.get("tag")
                if tag in IMPLICIT_GATE_TYPES:
                    self.error(
                        "gate.implicit_type",
                        where,
                        f"gate type {tag!r} is implicit and enforced automatically; do not declare it",
                    )
                else:
                    self.error(
                        "gate.unknown_type",
                        where,
                        f"unknown gate type {tag!r} (known: {ctx.get('expected_tags')})",
                    )
            elif etype == "extra_forbidden" and str(err["loc"][-1]) == "tool":
                # Renamed outright, with no alias (Decision 0166): say the new name.
                self.error("recipe.renamed_key", where, "`tool:` is now `program:`: a step names its program with `program: <id>`")
            elif etype == "extra_forbidden":
                self.error("recipe.unknown_key", where, f"unknown key {str(err['loc'][-1])!r}")
            elif etype == "missing":
                self.error("recipe.missing_key", where, f"required key {str(err['loc'][-1])!r} is missing")
            else:
                self.error("recipe.invalid_value", where, err["msg"])

    # -- index and graph -------------------------------------------------

    def _index(self) -> None:
        self.top = self._scope(None, self.recipe.steps, ())

    def _scope(self, group: Group | None, nodes: list[Node], chain: tuple[Group, ...]) -> _Scope:
        scope = _Scope(group=group, nodes={})
        for node in nodes:
            if node.id in self.places:
                self.error("step.duplicate_id", node.id, f"step id {node.id!r} is used more than once")
                continue
            scope.nodes[node.id] = node
            self.places[node.id] = _Place(scope=scope, chain=chain)
            if POSITIONAL_ID.search(node.id):
                self.error(
                    "step.positional_id",
                    self.where(node),
                    f"step id {node.id!r} looks positional; ids name a role (e.g. 'design', 'code_review') "
                    "so that inserting or reordering steps never renumbers or reuses them (§5.8)",
                )
        for node in nodes:
            if isinstance(node, Group):
                inner = chain + (node,)
                if len(inner) > MAX_GROUP_DEPTH:
                    self.error(
                        "group.too_deep",
                        self.where(node),
                        f"groups nest at most one level; {self.where(node)!r} is nested {len(inner) - 1} levels deep",
                    )
                    continue
                self._scope(node, node.steps, inner)
        return scope

    def _walk(self) -> Iterator[tuple[Node, _Place]]:
        def visit(nodes: list[Node]) -> Iterator[tuple[Node, _Place]]:
            for n in nodes:
                place = self.places.get(n.id)
                if place is None or place.scope.nodes.get(n.id) is not n:
                    continue
                yield n, place
                if isinstance(n, Group) and len(place.chain) < MAX_GROUP_DEPTH:
                    yield from visit(n.steps)

        return visit(self.recipe.steps)

    def _scopes(self) -> Iterator[_Scope]:
        seen = {id(self.top)}
        yield self.top
        for _, place in self._walk():
            if id(place.scope) not in seen:
                seen.add(id(place.scope))
                yield place.scope

    def _check_graph(self) -> None:
        for scope in self._scopes():
            for node in scope.nodes.values():
                for dep in node.depends_on:
                    if dep == node.id:
                        self.error("graph.cycle", self.where(node), f"{node.id!r} depends on itself")
                    elif dep not in scope.nodes:
                        hint = (
                            " (inside a group, depends_on names sibling steps)"
                            if scope.group is not None
                            else (" (it is inside a group; depend on the group)" if dep in self.places else "")
                        )
                        self.error(
                            "graph.unknown_dependency",
                            self.where(node),
                            f"depends_on names unknown step {dep!r}{hint}",
                        )
            self._find_cycles(scope)
            for node_id in scope.nodes:
                scope.ancestors[node_id] = self._closure(scope, node_id)

    def _find_cycles(self, scope: _Scope) -> None:
        state: dict[str, int] = {}  # 1 = visiting, 2 = done
        reported: set[frozenset[str]] = set()

        def dfs(nid: str, stack: list[str]) -> None:
            state[nid] = 1
            stack.append(nid)
            for dep in scope.nodes[nid].depends_on:
                if dep not in scope.nodes or dep == nid:
                    continue
                if state.get(dep) == 1:
                    cycle = stack[stack.index(dep):] + [dep]
                    key = frozenset(cycle)
                    if key not in reported:
                        reported.add(key)
                        self.error(
                            "graph.cycle",
                            self.where(scope.nodes[dep]),
                            "dependency cycle: " + " -> ".join(cycle),
                        )
                elif state.get(dep) is None:
                    dfs(dep, stack)
            stack.pop()
            state[nid] = 2

        for nid in scope.nodes:
            if nid not in state:
                dfs(nid, [])

    @staticmethod
    def _closure(scope: _Scope, node_id: str) -> set[str]:
        seen: set[str] = set()
        todo = list(scope.nodes[node_id].depends_on)
        while todo:
            d = todo.pop()
            if d in seen or d not in scope.nodes or d == node_id:
                continue
            seen.add(d)
            todo.extend(scope.nodes[d].depends_on)
        return seen

    def _top_ancestors(self, place: _Place, node: Node) -> set[str]:
        """Top-level ancestors of a node (via its outermost enclosing group if nested)."""
        top_id = place.chain[0].id if place.chain else node.id
        return self.top.ancestors.get(top_id, set())

    # -- files and schemas -----------------------------------------------

    def _file(self, rel: str, where: str, what: str) -> Path | None:
        p = PurePosixPath(rel.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts:
            self.error("file.outside_recipe", where, f"{what} {rel!r} must be a path inside the recipe")
            return None
        full = self.root / p
        if not full.is_file():
            self.error("file.missing", where, f"{what} {rel!r} does not exist")
            return None
        return full

    def _schema(self, rel: str, where: str) -> dict | None:
        owned = versions.runtime_schema(rel)
        if owned is not None:
            return owned
        if rel in self.schemas:
            return self.schemas[rel]
        full = self._file(rel, where, "schema")
        if full is None:
            return None
        try:
            schema = json.loads(read_text(full))
        except json.JSONDecodeError as e:
            self.error("schema.invalid_json", where, f"{rel}: not valid JSON ({e})")
            return None
        if not isinstance(schema, dict):
            self.error("schema.invalid", where, f"{rel}: a schema must be a JSON object")
            return None
        declared = schema.get("$schema")
        if declared is not None and declared.rstrip("#") != DRAFT_2020_12:
            self.error("schema.wrong_draft", where, f"{rel}: declares {declared!r}; schemas must be JSON Schema 2020-12")
            return None
        try:
            Draft202012Validator.check_schema(schema)
        except SchemaError as e:
            self.error("schema.invalid", where, f"{rel}: not a valid JSON Schema 2020-12 ({e.message})")
            return None
        self.schemas[rel] = schema
        return schema

    def _check_instance(self, schema: dict, rel: str, where: str) -> None:
        """Warn about an output schema no output can satisfy (§5.3; Decision 0190): a warning, never a refusal."""
        found, _ = schema_instance.find_instance(schema)
        if not found:
            self.warn("schema.no_instance", where,
                      f"{rel}: no output this schema accepts was found, so a worker may be unable to pass the step; "
                      "check the schema's rules against each other and against the step's prompt")

    # -- requirements ----------------------------------------------------

    def _check_requires(self, req: Requires, where: str) -> None:
        for cap in req.capabilities:
            if cap not in self.vocab.capabilities:
                self.error(
                    "vocab.unknown_capability",
                    where,
                    f"capability {cap!r} is not in {self.vocab.id}",
                )
        if req.tier is not None and req.tier not in self.vocab.tiers:
            self.error(
                "vocab.unknown_tier",
                where,
                f"tier {req.tier!r} is not one of {self.vocab.tiers}",
            )
        if req.tier == "strong" and req.reasoning == "low":  # Decision 0242, item 4
            self.warn("requires.strong_but_low", where,
                      "asks for a strong model that thinks as little as it can: if the work needs a strong model it probably needs "
                      "reasoning medium or higher, and if it does not, a lower tier is cheaper")

    def _check_independence(self, node: Step, place: _Place, from_step: str, where: str) -> None:
        named = place.scope.nodes.get(from_step) or self.top.nodes.get(from_step)
        if isinstance(named, Group):  # routing finds no worker for a group, so the rule would constrain nothing (Decision 0201)
            self.error("independence.names_group", where, f"independence.from_step {from_step!r} is a group; name a step")
            return
        if from_step == node.id or from_step in place.scope.ancestors.get(node.id, set()):
            return
        if place.chain and from_step in self._top_ancestors(place, node):
            return  # a top-level step the enclosing group depends on (Decision 0164): that step's one result
        scope_hint = " in the same group, or a top-level ancestor of its group" if place.chain else ""
        self.error(
            "independence.bad_from_step",
            where,
            f"independence.from_step {from_step!r} must name this step or one of its ancestors{scope_hint}",
        )

    # -- references ------------------------------------------------------

    def _check_ref(
        self,
        raw: str,
        node: Node,
        place: _Place,
        where: str,
        allowed: Iterable[str] | None = None,
    ) -> refs.Ref | None:
        try:
            ref = refs.parse(raw)
        except refs.RefSyntaxError as e:
            self.error("ref.invalid", where, str(e))
            return None
        if allowed is not None and ref.kind not in allowed:
            return ref  # caller reports a context-specific error
        if ref.kind in refs.GROUP_ONLY and not place.chain:
            code = "ref.item_outside_group" if ref.kind == "item" else "ref.group_outside_group"
            self.error(code, where, f"{raw!r} is only valid inside a group")
            return None
        if ref.kind == "item" and not any(g.foreach for g in place.chain):
            self.error("ref.item_outside_foreach", where, f"{raw!r} needs an enclosing group with foreach")
        elif ref.kind == "previous_findings" and not any(g.repeat_until for g in place.chain):
            self.error(
                "ref.previous_iteration_outside_repeat",
                where,
                f"{raw!r} needs an enclosing group with repeat_until",
            )
        elif ref.kind in ("previous_step_output", "previous_step_artifact"):
            self._check_previous_step_ref(ref, place, where)
        elif ref.kind in ("step_output", "step_artifact", "group_outputs", "human_revision", "step_approvals", "step_answers"):
            self._check_steps_ref(ref, node, place, where)
        elif ref.kind in ("sibling_output", "sibling_artifact"):
            self._check_sibling_ref(ref, node, place, where)
        elif ref.kind == "run_input":
            self._check_run_input_ref(ref, where)
        elif ref.kind == "static":
            self._file(f"static/{ref.name}", where, "static file")
        elif ref.kind == "candidate" and not any(o.role == ref.name and o.deferred for o in self.recipe.project_outputs):
            deferred = ", ".join(o.role for o in self.recipe.deferred_outputs()) or "none"
            self.error("ref.unknown_candidate", where, f"{raw!r}: a draft is read only of a record this recipe hands on once accepted "
                                                       f"(project_outputs with accept; declared: {deferred})")
        elif ref.kind == "project" and self.recipe.role(ref.name or "") is None:
            declared = ", ".join(r.role for r in self.recipe.project_inputs) or "none"
            self.error("ref.unknown_role", where, f"{raw!r}: the recipe declares no project_inputs role {ref.name!r} (declared: {declared})")
        return ref

    def _check_steps_ref(self, ref: refs.Ref, node: Node, place: _Place, where: str) -> None:
        target_id = ref.step or ""
        if target_id not in self.top.nodes:
            if target_id in self.places:
                self.error(
                    "ref.not_ancestor",
                    where,
                    f"{ref.raw!r}: step {target_id!r} is inside a group; refer to the group's "
                    "outputs (steps.<group>.outputs) or, from a sibling, group.steps.<id>",
                )
            else:
                self.error("ref.unknown_step", where, f"{ref.raw!r}: no step {target_id!r}")
            return
        if target_id not in self._top_ancestors(place, node):
            self.error(
                "ref.not_ancestor",
                where,
                f"{ref.raw!r}: {target_id!r} is not an ancestor of {self.where(node)!r} via depends_on",
            )
            return
        self._check_target(ref, self.top.nodes[target_id], where)

    def _check_sibling_ref(self, ref: refs.Ref, node: Node, place: _Place, where: str) -> None:
        target_id = ref.step or ""
        if target_id not in place.scope.nodes:
            self.error("ref.unknown_step", where, f"{ref.raw!r}: no step {target_id!r} in this group")
            return
        if target_id not in place.scope.ancestors.get(node.id, set()):
            self.error(
                "ref.not_ancestor",
                where,
                f"{ref.raw!r}: {target_id!r} is not an ancestor of {node.id!r} within the group",
            )
            return
        self._check_target(ref, place.scope.nodes[target_id], where)

    def _check_previous_step_ref(self, ref: refs.Ref, place: _Place, where: str) -> None:
        """``group.previous_iteration.steps.<id>``: a step of the enclosing ``repeat_until`` group (Decision 0193)."""
        if not place.chain[-1].repeat_until:
            self.error("ref.previous_iteration_outside_repeat", where, f"{ref.raw!r} needs its own group to have repeat_until")
            return
        target = place.scope.nodes.get(ref.step or "")
        if target is None:
            self.error("ref.unknown_step", where, f"{ref.raw!r}: no step {ref.step!r} in this group")
            return
        self._check_target(ref, target, where)

    def _check_target(self, ref: refs.Ref, target: Node, where: str) -> None:
        if ref.kind in ("step_approvals", "step_answers"):  # a step's or a group's: everything at or under it (Decisions 0200, 0203)
            return
        if ref.kind == "group_outputs":
            if not isinstance(target, Group):
                self.error("ref.not_a_group", where, f"{ref.raw!r}: {target.id!r} is not a group; use .output")
            return
        if isinstance(target, Group):
            self.error("ref.group_has_no_output", where, f"{ref.raw!r}: {target.id!r} is a group; use steps.{target.id}.outputs")
            return
        if ref.kind in ("step_artifact", "sibling_artifact", "human_revision", "previous_step_artifact"):
            art = next((a for a in target.artifacts if a.name == ref.name), None)
            if art is None:
                self.error("ref.unknown_artifact", where, f"{ref.raw!r}: step {target.id!r} declares no artifact {ref.name!r}")
            elif ref.kind == "human_revision" and art.publish is None:
                self.error(
                    "ref.unpublished_artifact",
                    where,
                    f"{ref.raw!r}: artifact {ref.name!r} is not published, so it cannot have a human revision",
                )
            return
        if ref.path and target.output_schema:
            schema = self.schemas.get(target.output_schema) or versions.runtime_schema(target.output_schema)
            if schema is not None:
                status, key, _ = _subschema(schema, ref.path)
                if status == "missing":
                    self.warn(
                        "ref.unknown_output_field",
                        where,
                        f"{ref.raw!r}: {target.id!r} output schema declares no property {key!r}",
                    )
                elif status == "forbidden":
                    self.error(
                        "ref.unknown_output_field",
                        where,
                        f"{ref.raw!r}: {target.id!r} output schema does not allow property {key!r}",
                    )

    def _check_run_input_ref(self, ref: refs.Ref, where: str) -> None:
        ri = self.recipe.run_inputs
        if ri is None:
            self.error("ref.no_run_inputs", where, f"{ref.raw!r}: the recipe declares no run_inputs")
            return
        schema = self.schemas.get(ri.schema_)
        if schema is None:
            return  # reported when the schema itself is checked
        props = schema.get("properties")
        if isinstance(props, dict) and ref.name not in props:
            self.error("ref.unknown_run_input", where, f"{ref.raw!r}: run_inputs schema has no property {ref.name!r}")

    # -- steps -----------------------------------------------------------

    def _check_step(self, step: Step, place: _Place) -> None:
        w = self.where(step)
        if step.program is not None:
            self._check_program_step(step, w)
            if step.determinations is not None:
                self.error("step.determinations_needs_worker", f"{w}.determinations",
                           "a program works nothing out for the owner; only a worker's step can be required to give determinations (§7.2)")
            if step.tool_calls is not None:
                self.error("step.tool_calls_needs_worker", f"{w}.tool_calls",
                           "tool_calls limits the tools Baton's API runner offers a model; a program step has no model (§5.9)")
        else:
            if step.wait is not None:
                self.error("step.wait_needs_program", f"{w}.wait",
                           "only a program step can wait: its program is the check that is run until the condition is met (§5.9)")
            if step.max_attempts is not None:
                self.error("step.max_attempts_needs_program", f"{w}.max_attempts",
                           "max_attempts on a step is for a program step only; other steps use the recipe's defaults.max_attempts")
            if step.repeatable and step.workspace == "write":
                self.error("step.repeatable_writes", f"{w}.repeatable",
                           "a step that writes to the workspace cannot be evaluated again safely: only read and none steps are shadowed (§5.1; Decision 0179, item 6)")
            if step.repeatable and step.effect != "none":
                self.error("step.repeatable_needs_no_effect", f"{w}.repeatable",
                           "repeatable needs effect: none: a step that may change something is not run a second time to grade a candidate (§5.1)")
            for key in ("requires", "prompt"):
                if getattr(step, key) is None:
                    self.error("recipe.missing_key", f"{w}.{key}", f"required key {key!r} is missing (or name a program with 'program')")
            if step.prompt is not None:
                self._file(step.prompt, f"{w}.prompt", "prompt")
            if step.requires is not None:
                self._check_requires(step.requires, f"{w}.requires")
        if step.doc_template:
            self._file(step.doc_template, f"{w}.doc_template", "doc template")
        if step.output_schema:
            schema = self._schema(step.output_schema, f"{w}.output_schema")
            if schema is not None and versions.runtime_schema(step.output_schema) is None:
                self._check_instance(schema, step.output_schema, f"{w}.output_schema")
        if step.interaction is not None:
            self._check_hints(step, step.interaction.hints, f"{w}.interaction.hints")

        _dupes(self, [i.name for i in step.inputs], "step.duplicate_input", f"{w}.inputs", "input")
        _dupes(self, [a.name for a in step.artifacts], "step.duplicate_artifact", f"{w}.artifacts", "artifact")
        for inp in step.inputs:
            self._check_ref(inp.from_, step, place, f"{w}.inputs.{inp.name}")

        for art in step.artifacts:
            if art.publish is not None:
                self._check_publish(art.publish.to, f"{w}.artifacts.{art.name}.publish.to")
                if place.chain:
                    self.error(
                        "publish.in_group",
                        f"{w}.artifacts.{art.name}.publish",
                        "publish is not allowed inside a group: its target cannot vary per instance (§10.4)",
                    )

        if step.protect is not None and step.workspace != "write":
            self.error(
                "step.protect_requires_write",
                f"{w}.protect",
                f"protect is only allowed on workspace: write steps (this step is workspace: {step.workspace})",
            )
        for gi, g in enumerate(step.gates):
            if isinstance(g, HumanGate) and g.locks is not None:
                for k, glob in enumerate(g.lock_globs()):
                    norm = glob.replace("\\", "/")
                    if not glob.strip() or norm.startswith("/") or (len(norm) > 1 and norm[1] == ":") or ".." in norm.split("/"):
                        self.error("gate.lock_path", f"{w}.gates[{gi}].locks[{k}]",
                                   f"{glob!r} must be a glob relative to the project root, inside it (§9.4)")
                    elif norm.split("/")[0] in (".git", ".baton"):
                        self.error("gate.lock_path", f"{w}.gates[{gi}].locks[{k}]",
                                   f"{glob!r} is under {norm.split('/')[0]}, which a lock never matches (§9.4)")
        if step.effort is not None and step.effort_from is not None:
            self.error("step.effort_conflict", w, "declare effort or effort_from, not both")
        if step.effort_from is not None:
            ref = self._check_ref(step.effort_from, step, place, f"{w}.effort_from")
            if ref is not None and ref.kind == "project":
                self.error("step.effort_from_project", f"{w}.effort_from", "effort_from must name a value, not a project document")
        if step.independence is not None:
            for from_step in step.independence.steps:
                self._check_independence(step, place, from_step, f"{w}.independence")

        for i, gate in enumerate(step.gates):
            self._check_gate(step, place, gate, f"{w}.gates[{i}]")

    # -- programs (§5.9) -----------------------------------------------------

    def _check_program_step(self, step: Step, w: str) -> None:
        both = [k for k in ("requires", "prompt") if getattr(step, k) is not None]
        if both:
            self.error(
                "step.program_and_worker",
                w,
                f"a step done by a program has no {' or '.join(repr(k) for k in both)}: "
                "the program is its one executor (remove them, or remove 'program')",
            )
        assert step.program is not None
        program = self._program(step.program, f"{w}.program")
        if program is not None and step.workspace != program.spec.reach.workspace:
            self.error(
                "step.program_workspace_mismatch",
                f"{w}.workspace",
                f"the step is workspace: {step.workspace}, but program {program.id!r} declares reach.workspace: "
                f"{program.spec.reach.workspace}; they must match",
            )

        if step.wait is not None:
            self._check_wait(step, w)

    def _check_wait(self, step: Step, w: str) -> None:
        """A waiting step's durations, and its reach: a check looks and changes nothing (§5.9; Decision 0165)."""
        from .models import duration_seconds

        assert step.wait is not None
        for key in ("until", "every"):
            value = getattr(step.wait, key)
            if value is None:
                continue
            try:
                ok = duration_seconds(value) > 0
            except ValueError:  # expected: not a duration; reported just below
                ok = False
            if not ok:
                self.error("step.bad_wait_duration", f"{w}.wait.{key}", f"{value!r} is not a positive duration (use e.g. 30m, 12h, 14d)")
        if step.workspace == "write":
            self.error("step.wait_workspace_write", f"{w}.workspace",
                       "a waiting step's check may look at the working tree but not change it: use workspace: read or none")

    def _program(self, program_id: str, where: str) -> programs.LoadedProgram | None:
        if program_id not in self.programs:
            self.programs[program_id] = self._load_program(program_id, where)
        return self.programs[program_id]

    def _load_program(self, program_id: str, where: str) -> programs.LoadedProgram | None:
        base = self.root / programs.PROGRAMS_DIR / program_id
        rel = f"{programs.PROGRAMS_DIR}/{program_id}/{programs.PROGRAM_FILE}"
        if not (base / programs.PROGRAM_FILE).is_file():
            self.error("program.unknown", where, f"no program {program_id!r}: {rel} does not exist")
            return None
        try:
            raw = load_yaml(base / programs.PROGRAM_FILE)
        except YamlError as e:
            self.error("yaml.duplicate_key" if "duplicate key" in str(e) else "yaml.invalid", rel, str(e))
            return None
        if not isinstance(raw, dict):
            self.error("yaml.invalid", rel, f"{rel} must be a mapping")
            return None
        n_before = len(self.issues)
        stripped = self._lint_neutrality(raw, rel)
        try:
            spec = ProgramSpec.model_validate(stripped)
        except ValidationError as e:
            for err in e.errors():
                loc = ".".join(str(x) for x in err["loc"])
                at = f"{rel}:{loc}" if loc else rel
                if err["type"] == "extra_forbidden":
                    self.error("recipe.unknown_key", at, f"unknown key {str(err['loc'][-1])!r}")
                elif err["type"] == "missing":
                    self.error("recipe.missing_key", at, f"required key {str(err['loc'][-1])!r} is missing")
                else:
                    self.error("recipe.invalid_value", at, err["msg"])
            return None
        if spec.id != program_id:
            self.error("program.id_mismatch", f"{rel}:id", f"id {spec.id!r} does not match its folder {program_id!r}")
        if spec.runtime.kind not in programs.RUNTIME_KINDS:
            self.error(
                "program.unknown_runtime",
                f"{rel}:runtime.kind",
                f"runtime {spec.runtime.kind!r} is not supported (supported: {', '.join(programs.RUNTIME_KINDS)})",
            )
        if spec.runtime.version is not None and not programs.valid_version_spec(spec.runtime.version):
            self.error(
                "program.bad_runtime_version",
                f"{rel}:runtime.version",
                f"{spec.runtime.version!r} is not a version specifier such as '>=3.11' or '>=3.11,<3.14'",
            )
        contract, contract_problems = programs.load_contract(base)
        for code, c_where, message in contract_problems:
            self.error(code, f"{programs.PROGRAMS_DIR}/{program_id}/{c_where}", message)
        built = self._check_entry(spec, base, rel, engineered=contract is not None or bool(contract_problems))
        for i, name in enumerate(spec.reach.secrets):
            if not re.match(r"^[A-Za-z][A-Za-z0-9_]*$", name):
                self.error("program.bad_secret_name", f"{rel}:reach.secrets[{i}]", f"{name!r} is not a secret name (letters, digits, _)")
        lock = self._program_file(base, spec.dependencies.lock, f"{rel}:dependencies.lock", "lock file")
        reqs: list[programs.LockedRequirement] = []
        if lock is not None:
            try:
                text = read_text(lock)
            except (UnicodeDecodeError, OSError) as e:
                self.error("program.lock_unreadable", f"{rel}:dependencies.lock", f"{spec.dependencies.lock}: {e}")
                text = None
            if text is not None:
                reqs, problems = programs.parse_lock(text)
                lock_rel = f"{programs.PROGRAMS_DIR}/{program_id}/{spec.dependencies.lock}"
                for p in problems:
                    self.error(p.code, f"{lock_rel}:{p.line}", p.message)
        examples, example_problems = programs.load_examples(base)
        for code, ex_where, message in example_problems:
            self.error(code, f"{programs.PROGRAMS_DIR}/{program_id}/{ex_where}", message)
        if any(i.severity == "error" for i in self.issues[n_before:]) or lock is None:
            return None
        return programs.LoadedProgram(
            spec=spec,
            root=base,
            sha256=package_sha256(base),
            lock_sha256=programs.file_sha256(lock),
            requirements=reqs,
            examples=examples,
            contract=contract,
            built=built,
        )

    def _check_entry(self, spec: ProgramSpec, base: Path, rel: str, *, engineered: bool = False) -> bool:
        """Check the entry command; ``False`` when an engineered program's entry file is not written yet.

        An engineered program is placed by recipe builder before it is built
        (Decision 0164): its missing entry file is a warning (``program.unbuilt``),
        and vendoring refuses it. For any other program it is ``file.missing``.
        """
        if not programs.is_bare_command(spec.entry[0]):
            self.error(
                "program.bad_entry_command",
                f"{rel}:entry[0]",
                f"{spec.entry[0]!r} must be a bare command name found in the program's environment (such as 'python')",
            )
        seen: set[str] = set()
        built = True
        for i, word in enumerate(spec.entry):
            names = programs.placeholders(word)
            for name in names:
                if name not in programs.PLACEHOLDERS:
                    self.error(
                        "program.unknown_placeholder",
                        f"{rel}:entry[{i}]",
                        f"{{{name}}} is not a placeholder (known: {', '.join('{' + p + '}' for p in sorted(programs.PLACEHOLDERS))})",
                    )
            seen.update(names)
            if word.startswith("{program}/"):
                entry_rel = word[len("{program}/"):]
                if engineered and self._inside(entry_rel) and not (base / entry_rel).exists():
                    self.warn("program.unbuilt", f"{rel}:entry[{i}]",
                              f"entry file {entry_rel!r} is not written yet: the program is not built (it cannot be vendored or run)")
                    built = False
                else:
                    self._program_file(base, entry_rel, f"{rel}:entry[{i}]", "entry file")
        if "output" not in seen:
            self.error("program.entry_needs_output", f"{rel}:entry", "the entry command must pass {output}, where the program writes output.json")
        if "workspace" in seen and spec.reach.workspace == "none":
            self.error(
                "program.workspace_placeholder",
                f"{rel}:entry",
                "{workspace} is passed but reach.workspace is none: declare read or write, or drop {workspace}",
            )
        return built

    @staticmethod
    def _inside(rel: str) -> bool:
        p = PurePosixPath(rel.replace("\\", "/"))
        return bool(p.parts) and not p.is_absolute() and ".." not in p.parts

    def _program_file(self, base: Path, rel: str, where: str, what: str) -> Path | None:
        p = PurePosixPath(rel.replace("\\", "/"))
        if p.is_absolute() or ".." in p.parts or not p.parts:
            self.error("file.outside_recipe", where, f"{what} {rel!r} must be a path inside the program's folder")
            return None
        full = base / p
        if not full.is_file():
            self.error("file.missing", where, f"{what} {rel!r} does not exist in {base.relative_to(self.root).as_posix()}/")
            return None
        return full

    def _check_program_dirs(self) -> None:
        old = self.root / "tools"  # the spelling before Decision 0166, renamed outright with no alias
        for f in sorted(old.glob("*/tool.yaml")) if old.is_dir() else []:
            self.error("recipe.renamed_folder", f"tools/{f.parent.name}",
                       f"`tools/<id>/tool.yaml` is now `{programs.PROGRAMS_DIR}/<id>/{programs.PROGRAM_FILE}`: move it to "
                       f"{programs.PROGRAMS_DIR}/{f.parent.name}/{programs.PROGRAM_FILE}")
        base = self.root / programs.PROGRAMS_DIR
        if not base.is_dir():
            return
        for d in sorted(p for p in base.iterdir() if p.is_dir() and p.name != "__pycache__"):
            if d.name not in self.programs:
                self.warn("program.unused", f"{programs.PROGRAMS_DIR}/{d.name}", f"no step uses program {d.name!r}")

    def _check_proposing(self) -> None:
        """``proposes_runs`` (§5.1; Decision 0152): one top-level step whose output is a ``baton-proposals/1`` list."""
        found = [(n, place) for n, place in self._walk() if isinstance(n, Step) and n.proposes_runs]
        for step, place in found:
            w = self.where(step)
            if place.chain:
                self.error("step.proposes_runs_in_group", f"{w}.proposes_runs",
                           "a step that proposes runs is a top-level step: its selection starts runs for the whole run, not per instance")
            if not step.output_schema:
                self.error("step.proposes_runs_needs_schema", f"{w}.proposes_runs",
                           "a step that proposes runs needs output_schema: baton:proposals, or a schema of its own with a parts list")
            elif step.output_schema == FINDINGS_SCHEMA_REF:
                self.error("step.proposes_runs_needs_schema", f"{w}.proposes_runs", "a review step (baton:findings) cannot propose runs")
            elif versions.runtime_schema(step.output_schema) is None:
                schema = self.schemas.get(step.output_schema)
                parts = ((schema or {}).get("properties") or {}).get("parts") if isinstance(schema, dict) else None
                if schema is not None and not (isinstance(parts, dict) and parts.get("type") == "array"):
                    self.error("step.proposes_runs_needs_schema", f"{w}.output_schema",
                               f"{step.output_schema} declares no parts array; a step that proposes runs returns baton-proposals/1")
        if len(found) > 1:
            self.error("recipe.several_proposing_steps", "steps",
                       "only one step may propose runs: " + ", ".join(repr(s.id) for s, _ in found))

    def _check_hints(self, step: Step, rel: str, where: str) -> None:
        """An ``interaction: {hints}`` file: readable, and naming only fields of the step's output schema (§5.3)."""
        from . import interactions

        if not step.output_schema:
            self.error("interaction.needs_output_schema", where, "interaction hints describe the step's output: declare output_schema")
            return
        full = self._file(rel, where, "hints file")
        if full is None:
            return
        try:
            hints = interactions.load_hints(full)
        except (YamlError, ValueError, UnicodeDecodeError) as e:
            self.error("interaction.bad_hints", where, f"{rel}: not readable YAML or JSON ({e})")
            return
        problems = interactions.hint_problems(hints, self._schema(step.output_schema, where))
        for p in problems:
            self.error("interaction.bad_hints", where, f"{rel}: {p}")
        if not problems:
            self.hints[rel] = hints

    def _check_gate(self, step: Step, place: _Place, gate: Any, where: str) -> None:
        if isinstance(gate, HumanGate) and gate.interaction is not None:
            self._check_hints(step, gate.interaction.hints, f"{where}.interaction.hints")
        if gate.type == "schema" and not step.output_schema:
            self.error("gate.schema_without_output_schema", where, "a schema gate needs the step to declare output_schema")
        if isinstance(gate, FindingsGate) and step.output_schema != FINDINGS_SCHEMA_REF:
            self.error(
                "gate.findings_needs_findings_schema",
                where,
                f"a findings gate needs output_schema: {FINDINGS_SCHEMA_REF}",
            )
        if isinstance(gate, (FindingsGate, ReviewGate)) and not gate.advisory and not gate.block_on:
            self.error("gate.missing_block_on", where, f"a blocking {gate.type} gate needs block_on severities (or advisory: true)")
        if isinstance(gate, ReviewGate):
            self._file(gate.rubric, f"{where}.rubric", "rubric")
            self._check_requires(gate.reviewer_requires, f"{where}.reviewer_requires")
            if gate.independence is not None:
                for from_step in gate.independence.steps:
                    self._check_independence(step, place, from_step, f"{where}.independence")
        if isinstance(gate, ProgramVerdictGate):
            self._check_verdict_gate(step, place, gate, where)
        if isinstance(gate, ScriptGate):
            try:
                _jinja.parse(gate.run)
            except jinja2.TemplateSyntaxError as e:
                self.error("gate.bad_template", f"{where}.run", f"template syntax error: {e.message}")

    def _check_verdict_gate(self, step: Step, place: _Place, gate: ProgramVerdictGate, where: str) -> None:
        """A ``program_verdict`` gate (§5.9; Decisions 0229, 0232, 0234): on a program step, about one of its pinned inputs,
        reading required top-level fields of its report whose types the loader can establish."""
        if step.program is None:
            self.error("gate.verdict_needs_program", where, "a program_verdict gate reads a program's report: put it on a program step")
        if gate.advisory:
            self.error("gate.verdict_advisory", f"{where}.advisory",
                       "a program_verdict gate is binding; a program whose report is only collected needs no gate (remove the gate or advisory)")
        if step.workspace != "none":
            self.error("gate.verdict_reads_workspace", f"{where}.subject",
                       f"the step is workspace: {step.workspace}; a verdict covers only pinned inputs (Decision 0234, item 3): "
                       "give the program what it compares as inputs, and use workspace: none")
        self._check_verdict_subject(step, gate, where)
        self._check_verdict_clearance(step, place, gate, where)
        roles = gate.selectors()
        for role, field in roles.items():
            if not _TOP_LEVEL_NAME.match(field):
                self.error("gate.verdict_bad_selector", f"{where}.{role}", f"{field!r} must name a top-level field of the report")
        seen: dict[str, str] = {}
        for role, field in roles.items():
            if field in seen:
                self.error("gate.verdict_repeated_selector", f"{where}.{role}", f"{field!r} is already the gate's {seen[field]}")
            seen.setdefault(field, role)
        if gate.unresolved is not None and gate.resolve_with is None:
            self.error("gate.verdict_needs_resolver", f"{where}.unresolved",
                       "unresolved items need someone to settle them: add resolve_with: owner or resolve_with: reviewer")
        if gate.resolve_with is not None and gate.unresolved is None:
            self.error("gate.verdict_resolver_without_unresolved", f"{where}.resolve_with", "resolve_with is meaningful only with an unresolved selector")
        reviewer = [k for k in ("reviewer_requires", "rubric", "independence") if getattr(gate, k) is not None]
        if gate.resolve_with == "reviewer":
            for k in ("reviewer_requires", "rubric"):
                if getattr(gate, k) is None:
                    self.error("gate.verdict_reviewer_incomplete", where, f"resolve_with: reviewer needs {k}, as a review gate does")
            if gate.rubric is not None:
                self._file(gate.rubric, f"{where}.rubric", "rubric")
            if gate.reviewer_requires is not None:
                self._check_requires(gate.reviewer_requires, f"{where}.reviewer_requires")
            if gate.independence is not None:
                for from_step in gate.independence.steps:
                    self._check_independence(step, place, from_step, f"{where}.independence")
        elif reviewer:
            self.error("gate.verdict_reviewer_settings", f"{where}.{reviewer[0]}", f"{', '.join(reviewer)} only apply with resolve_with: reviewer")
        self._check_verdict_report(step, gate, where, roles)

    def _check_verdict_clearance(self, step: Step, place: _Place, gate: ProgramVerdictGate, where: str) -> None:
        """Work that depends on the inspector needs its clearance (§8.10): the inspector and its gate run whenever that
        work does, and a wait that ends in a skip would hand on no verdict."""
        if step.wait is not None and step.wait.on_expire == "skip":
            self.error("gate.verdict_skippable", f"{self.where(step)}.wait.on_expire",
                       "a check whose verdict is binding cannot be skipped when its wait ends: use on_expire: escalate")
        mine: dict[str, set[Any]] = {}
        for key, attr in (("applies_to", "applies_to"), ("when_unbound", "when_unbound"), ("for", "for_")):
            a, b = getattr(step, attr), getattr(gate, attr)
            if a is not None and b is not None:
                self.error("gate.verdict_conditions", f"{where}.{key}",
                           f"both the step and its verdict gate set {key}, so when the verdict applies cannot be checked against "
                           "the work that depends on it: set it on one of them")
                return
            if a is not None or b is not None:
                mine[key] = _condition_set(key, a if a is not None else b)
        if step.only_if is not None:
            mine["only_if"] = {step.only_if}
        if not mine:
            return
        for node in place.scope.nodes.values():
            if step.id not in node.depends_on:
                continue
            for key, values in mine.items():
                raw = getattr(node, {"for": "for_"}.get(key, key), None)
                theirs = _condition_set(key, raw) if raw is not None else None
                covered = theirs == values if key == "only_if" else theirs is not None and theirs <= values
                if not covered:
                    self.error("gate.verdict_clearance_conditions", f"{self.where(node)}.depends_on",
                               f"{node.id!r} needs the clearance of {step.id!r}, but could run when its verdict does not apply "
                               f"({key} differs): give {node.id!r} the same {key}, or narrower")
                    break

    def _check_verdict_subject(self, step: Step, gate: ProgramVerdictGate, where: str) -> None:
        inp = next((i for i in step.inputs if i.name == gate.subject), None)
        if inp is None:
            names = ", ".join(repr(i.name) for i in step.inputs) or "none"
            self.error("gate.verdict_unknown_subject", f"{where}.subject", f"{gate.subject!r} is not an input of this step (its inputs: {names})")
            return
        if not inp.required:
            self.error("gate.verdict_optional_subject", f"{where}.subject",
                       f"input {gate.subject!r} is optional; the work a verdict covers must be a required input")
        try:
            kind = refs.parse(inp.from_).kind
        except refs.RefSyntaxError:  # expected: the bad reference is reported where the input is checked
            return
        if kind not in VERDICT_SUBJECT_KINDS:
            self.error("gate.verdict_subject_kind", f"{where}.subject",
                       f"input {gate.subject!r} comes from {inp.from_!r}, which is not work the run produced or was given; "
                       "the subject is a step's output or artifact, a project document or a run input")

    def _check_verdict_report(self, step: Step, gate: ProgramVerdictGate, where: str, roles: dict[str, str]) -> None:
        if not step.output_schema or versions.runtime_schema(step.output_schema) is not None:
            self.error("gate.verdict_needs_schema", where, "a program_verdict gate needs the step's own output_schema declaring the fields it reads")
            return
        schema = self._schema(step.output_schema, f"{self.where(step)}.output_schema")
        if schema is None:
            return
        for role, field in roles.items():
            if not _TOP_LEVEL_NAME.match(field):
                continue
            problem = _verdict_field_problem(schema, field, role)
            if problem:
                self.error("gate.verdict_schema", f"{where}.{role}", f"{step.output_schema}: {problem}")

    def _check_publish(self, template: str, where: str) -> None:
        try:
            names = jinja_meta.find_undeclared_variables(_jinja.parse(template))
        except jinja2.TemplateSyntaxError as e:
            self.error("publish.bad_template", where, f"template syntax error: {e.message}")
            return
        bad = sorted(names - PUBLISH_VARIABLES)
        if bad:
            self.error(
                "publish.bad_variable",
                where,
                f"publish.to may use only {sorted(PUBLISH_VARIABLES)} variables; found {bad}",
            )

    # -- groups ----------------------------------------------------------

    def _check_group(self, group: Group, place: _Place) -> None:
        w = self.where(group)
        child_ids = {s.id for s in group.steps}

        if group.foreach is not None:
            self._check_foreach(group, place, w)
        elif group.foreach_if_source_skipped is not None:
            self.error("group.option_without_foreach", f"{w}.foreach_if_source_skipped", "only valid with foreach")

        if group.repeat_until is not None:
            try:
                for sid in refs.parse_condition(group.repeat_until):
                    if sid not in child_ids:
                        self.error(
                            "group.bad_repeat_until",
                            f"{w}.repeat_until",
                            f"condition refers to {sid!r}, which is not a step of this group",
                        )
            except refs.RefSyntaxError as e:
                self.error("group.bad_repeat_until", f"{w}.repeat_until", str(e))
            if group.max_iterations is None:
                self.error("group.missing_max_iterations", w, "repeat_until requires max_iterations (1-10)")
            elif not 1 <= group.max_iterations <= 10:
                self.error("group.max_iterations_range", f"{w}.max_iterations", f"max_iterations must be 1-10, got {group.max_iterations}")
            if group.repeat_from is not None and group.repeat_from not in child_ids:
                self.error("group.bad_repeat_from", f"{w}.repeat_from", f"{group.repeat_from!r} is not a step of this group")
            elif group.repeat_from is not None:
                # Iterations after the first rerun repeat_from and every step listed after it (§5.4).
                ids = [s.id for s in group.steps]
                repeated = set(ids[ids.index(group.repeat_from):])
                try:
                    judged = refs.parse_condition(group.repeat_until)
                except refs.RefSyntaxError:  # expected: a bad condition is reported by the load-time validation of the same recipe
                    judged = []
                for sid in judged:
                    if sid in child_ids and sid not in repeated:
                        self.error(
                            "group.judge_not_repeated",
                            f"{w}.repeat_until",
                            f"{sid!r} is listed before repeat_from {group.repeat_from!r}, so later iterations would never judge again",
                        )
                for s in group.steps:
                    if s.id not in repeated:
                        for dep in s.depends_on:
                            if dep in repeated:
                                self.error(
                                    "group.depends_on_repeated",
                                    f"{self.where(s)}.depends_on",
                                    f"{s.id!r} runs only in the first iteration (it is listed before repeat_from "
                                    f"{group.repeat_from!r}) but depends on {dep!r}, which repeats",
                                )
        else:
            if group.max_iterations is not None:
                self.error("group.option_without_repeat", f"{w}.max_iterations", "only valid with repeat_until")
            if group.repeat_from is not None:
                self.error("group.option_without_repeat", f"{w}.repeat_from", "only valid with repeat_until")

    def _check_foreach(self, group: Group, place: _Place, w: str) -> None:
        where = f"{w}.foreach"
        ref = self._check_ref(group.foreach or "", group, place, where, allowed=())
        if ref is None:
            return
        allowed = ("step_output",) if not place.chain else ("step_output", "sibling_output")
        if ref.kind not in allowed:
            self.error(
                "group.bad_foreach_source",
                where,
                f"foreach must name an array in an ancestor step's output (steps.<id>.output.<path>); got {ref.raw!r}",
            )
            return
        n_before = len(self.issues)
        if ref.kind == "step_output":
            self._check_steps_ref(ref, group, place, where)
            source = self.top.nodes.get(ref.step or "")
        else:
            self._check_sibling_ref(ref, group, place, where)
            source = place.scope.nodes.get(ref.step or "")
        if len(self.issues) > n_before or not isinstance(source, Step):
            if not any(i.code == "group.bad_foreach_source" for i in self.issues[n_before:]):
                self.error("group.bad_foreach_source", where, f"{ref.raw!r} is not a usable foreach source (see errors above)")
            return
        if not source.output_schema:
            self.error("group.bad_foreach_source", where, f"{source.id!r} declares no output_schema, so {ref.raw!r} cannot be checked to be an array")
            return
        schema = self._schema(source.output_schema, f"{self.where(source)}.output_schema")
        if schema is None:
            return
        status, key, sub = _subschema(schema, ref.path)
        if status != "found" or not _is_array(sub):
            self.error(
                "group.bad_foreach_source",
                where,
                f"{ref.raw!r} must be declared as an array in {source.output_schema}"
                + (f" (no property {key!r})" if key else ""),
            )
            return
        # Instance ids are runtime-assigned; workers only echo them on revision (§5.8).
        items = _resolve_local_ref(schema, sub.get("items")) if isinstance(sub, dict) else None
        props = items.get("properties") if isinstance(items, dict) else None
        id_schema = _resolve_local_ref(schema, props.get("id")) if isinstance(props, dict) else None
        if not (isinstance(id_schema, dict) and id_schema.get("type") == "string"):
            self.error(
                "group.foreach_items_need_id",
                where,
                f"items of {ref.raw!r} must be objects declaring an optional string 'id' property in "
                f"{source.output_schema}; the runtime assigns it and workers echo it on revision (§5.8)",
            )
        elif "id" in (items.get("required") or []):
            self.error(
                "group.foreach_id_required",
                where,
                f"items of {ref.raw!r} must not require 'id' in {source.output_schema}: instance ids are "
                "assigned by the runtime, and new items arrive without one (§5.8)",
            )
        # A source that can be skipped needs an explicit policy.
        if group.foreach_if_source_skipped is None and self._skippable(source):
            self.error(
                "group.foreach_source_skippable",
                w,
                f"foreach source {source.id!r} is skipped at some complexity levels; "
                "declare foreach_if_source_skipped: once | skip",
            )

    def _skippable(self, node: Node) -> bool:
        cx = self.recipe.complexity
        if cx is None or (cx.levels is None) == (cx.axes is None):
            return False
        chain = self.places[node.id].chain
        return any(not all(tailoring.applies(n.applies_to, r) for n in (*chain, node)) for r in tailoring.combinations(cx))

    # -- run inputs and sme ----------------------------------------------

    def _check_run_inputs(self) -> None:
        if self.recipe.run_inputs is not None:
            self._schema(self.recipe.run_inputs.schema_, "run_inputs.schema")

    def _check_project_inputs(self) -> None:
        """Roles are unique and never name another recipe or its steps, so a recipe stays shareable (Decision 0142)."""
        roles = self.recipe.project_inputs
        _dupes(self, [r.role for r in roles], "project_inputs.duplicate_role", "project_inputs", "role")
        for i, r in enumerate(roles):
            if r.role in ("policy", "summary"):  # `project.policy` is the project policy, `project.summary` its state (§5.2)
                self.error("project_inputs.reserved_role", f"project_inputs[{i}].role",
                           f"the role name {r.role!r} is reserved: `project.{r.role}` is the project's "
                           + ("policy" if r.role == "policy" else "summary"))
        for i, r in enumerate(roles):  # bundles (§5.1; Decisions 0207, 0212): a whole tree, or one identified file of it
            where = f"project_inputs[{i}]"
            if r.file is not None and not r.bundle:
                self.error("project_inputs.file_not_bundle", f"{where}.file", "file names one file of a bundle; this role is not a bundle")
            elif r.file is not None and not _relative_file(r.file):
                self.error("project_inputs.bad_file", f"{where}.file",
                           f"{r.file!r}: a file of the bundle is a relative path inside it (no leading /, no .., no backslash)")
            if r.bundle and r.many:
                self.error("project_inputs.bundle_many", f"{where}.many", "a bundle role binds one bundle; it may not be many")
        if not roles:
            return
        others = sorted(known_recipe_ids() - {self.recipe.id}, key=len, reverse=True)
        for i, r in enumerate(roles):
            where = f"project_inputs[{i}]"
            for field_, text in (("role", r.role), ("description", r.description)):
                hit = _names_recipe(text, others)
                if hit:
                    self.error(
                        "neutrality.role_names_recipe",
                        f"{where}.{field_}",
                        f"{text!r} names {hit}; a role says what document it needs, never which recipe or step made it",
                    )

    def _check_project_outputs(self) -> None:
        """The records a recipe hands on (§5.1, §5.3; Decisions 0195, 0196): each comes from a top-level step, and a
        standing one lives at a fixed path and is read back as a project input, so the next run starts from it."""
        r = self.recipe
        outs = r.project_outputs
        _dupes(self, [o.role for o in outs], "project_outputs.duplicate_role", "project_outputs", "role")
        if outs and r.continuity == "terminal":  # declared so; absent, continuity is derived from the records (Decision 0205)
            self.error("project_outputs.terminal", "project_outputs",
                       "a terminal recipe hands nothing on; declare continuity: feeder or continuing (§5.1)")
        others = sorted(known_recipe_ids() - {r.id}, key=len, reverse=True) if outs else []
        for i, o in enumerate(outs):
            where = f"project_outputs[{i}]"
            if o.role in ("policy", "summary"):
                self.error("project_inputs.reserved_role", f"{where}.role", f"the role name {o.role!r} is reserved")
            for field_, text in (("role", o.role), ("description", o.description)):
                hit = _names_recipe(text, others)
                if hit:
                    self.error("neutrality.role_names_recipe", f"{where}.{field_}",
                               f"{text!r} names {hit}; a role says what document it holds, never which recipe made it")
            standing = r.is_standing(o)
            target = self._output_target(o, f"{where}")
            if standing and target is not None and "run" in target[1]:
                self.error("project_outputs.standing_path_varies", target[0],
                           f"standing role {o.role!r} is one living document, so its path may not use run.* (§10.4)")
            if standing and r.role(o.role) is None:
                self.error("project_outputs.standing_not_read", f"{where}.role",
                           f"standing role {o.role!r} must also be a project_inputs role, so each run reads what the last left")
            elif standing and r.role(o.role).many:
                self.error("project_outputs.standing_many", f"{where}.role",
                           f"standing role {o.role!r} is one living document; its project_inputs role may not be many")
            if o.bundle:
                self._check_bundle_output(o, where)
            if o.concurrency is not None and not standing:
                self.error("project_outputs.concurrency_not_standing", f"{where}.concurrency",
                           "concurrency applies only to a standing role")
        if r.continuity_kind == "continuing" and not r.standing_outputs():
            self.warn("continuity.no_standing_role", "continuity",
                         "a continuing recipe hands on no standing record; declare one in project_outputs")

    def _check_record_formats(self) -> None:
        """A record's format, the formats a role reads, and a role's earlier names (§5.1, §5.3; Decisions 0213, 0214)."""
        r = self.recipe
        for i, o in enumerate(r.project_outputs):
            where = f"project_outputs[{i}]"
            if o.format is not None and o.format < 1:
                self.error("project_outputs.bad_format", f"{where}.format", f"{o.format!r}: a record's format is a whole number from 1")
            inp = r.role(o.role)
            if inp is None or not r.is_standing(o):
                continue
            if inp.formats is not None and o.format_version not in inp.formats:
                self.error("project_outputs.format_mismatch", f"{where}.format",
                           f"standing record {o.role!r} is format {o.format_version}, but its project_inputs role reads "
                           f"{inp.formats}: a run must read what the last one left")
            if sorted(inp.renamed_from) != sorted(o.renamed_from):
                self.error("project_outputs.renamed_mismatch", f"{where}.renamed_from",
                           f"standing record {o.role!r} is one role: its project_inputs and project_outputs entries "
                           "give the same renamed_from")
        for i, inp in enumerate(r.project_inputs):
            if inp.formats is not None and (not inp.formats or any(n < 1 for n in inp.formats)):
                self.error("project_inputs.bad_formats", f"project_inputs[{i}].formats",
                           f"{inp.formats!r}: the formats a role reads are a non-empty list of whole numbers from 1")
        roles = {e.role for e in (*r.project_inputs, *r.project_outputs)}
        claimed: dict[str, set[str]] = {}
        for kind, entries in (("project_inputs", r.project_inputs), ("project_outputs", r.project_outputs)):
            for i, e in enumerate(entries):
                for old in e.renamed_from:
                    where = f"{kind}[{i}].renamed_from"
                    if old == e.role:
                        self.error("recipe.renamed_from", where, f"role {e.role!r} cannot be renamed from itself")
                    elif old in roles:
                        self.error("recipe.renamed_from", where,
                                   f"role {e.role!r} says it was {old!r}, but this recipe still declares {old!r}")
                    claimed.setdefault(old, set()).add(e.role)
        for old, by in sorted(claimed.items()):
            if len(by) > 1:
                self.error("recipe.renamed_from", "renamed_from",
                           f"{old!r} is claimed as an earlier name by {', '.join(sorted(by))}; one old name becomes one role")

    def _check_bundle_output(self, o: Any, where: str) -> None:
        """A bundle (§5.1; Decisions 0207, 0210): a directory a workspace step commits, standing, one writer at a time,
        and read back whole as a bundle role of the same name."""
        if o.standing is False:
            self.error("project_outputs.bundle_not_standing", f"{where}.standing",
                       f"bundle {o.role!r} is one living set of files that each run carries on; it is always standing")
        if o.concurrency not in (None, "serialize"):
            self.error("project_outputs.bundle_concurrency", f"{where}.concurrency",
                       f"bundle {o.role!r} has one writer at a time: its concurrency is serialize (Decision 0210)")
        if not o.from_.endswith(".workspace"):
            self.error("project_outputs.bundle_from_workspace", f"{where}.from",
                       f"bundle {o.role!r} is a directory a step writes in the workspace: from steps.<id>.workspace, with its path")
        inp = self.recipe.role(o.role)
        if inp is not None and (not inp.bundle or inp.file is not None):
            self.error("project_inputs.bundle_mismatch", f"{where}.role",
                       f"bundle {o.role!r} is read back whole: its project_inputs role says bundle: true and names no file")

    def _output_target(self, o: Any, where: str) -> tuple[str, set[str]] | None:
        """Check a produced role's ``from``; the target's location and template variables, or None when unchecked."""
        m = re.fullmatch(r"steps\.([a-z][a-z0-9_]*)\.(?:artifacts\.([A-Za-z][A-Za-z0-9_-]*)|(workspace))", o.from_)
        if m is None:
            self.error("project_outputs.bad_from", f"{where}.from",
                       f"{o.from_!r}: expected steps.<id>.artifacts.<name> or steps.<id>.workspace")
            return None
        sid, art_name, ws = m.groups()
        node = self.top.nodes.get(sid)
        if node is None:
            nested = sid in self.places
            self.error("project_outputs.from_in_group" if nested else "project_outputs.from_unknown", f"{where}.from",
                       f"{o.from_!r}: " + ("a record comes from a top-level step, not one inside a group" if nested
                                           else f"no step {sid!r}"))
            return None
        if isinstance(node, Group):
            self.error("project_outputs.from_unknown", f"{where}.from", f"{o.from_!r}: {sid!r} is a group, not a step")
            return None
        if ws:
            if node.workspace != "write":
                self.error("project_outputs.not_workspace", f"{where}.from",
                           f"{o.from_!r}: step {sid!r} does not write the workspace (workspace: write)")
            if o.path is None:
                self.error("project_outputs.path_required", f"{where}.path", "a workspace source names the file's path")
                return None
            return f"{where}.path", self._template_vars(o.path, f"{where}.path")
        if o.path is not None:
            self.error("project_outputs.path_with_artifact", f"{where}.path",
                       "an artifact's path is its publish.to; path is only for a workspace source")
        art = next((a for a in node.artifacts if a.name == art_name), None)
        if art is None or art.publish is None:
            self.error("project_outputs.not_published", f"{where}.from",
                       f"{o.from_!r}: step {sid!r} " + ("has no such artifact" if art is None else "does not publish it"))
            return None
        loc = f"{self.where(node)}.artifacts.{art.name}.publish.to"
        return loc, self._template_vars(art.publish.to, loc, report=False)

    def _template_vars(self, template: str, where: str, report: bool = True) -> set[str]:
        try:
            names = set(jinja_meta.find_undeclared_variables(_jinja.parse(template)))
        except jinja2.TemplateSyntaxError as e:
            if report:
                self.error("publish.bad_template", where, f"template syntax error: {e.message}")
            return set()
        bad = sorted(names - PUBLISH_VARIABLES)
        if bad and report:
            self.error("publish.bad_variable", where, f"a path may use only {sorted(PUBLISH_VARIABLES)} variables; found {bad}")
        return names

    def _check_when_unbound(self) -> None:
        """``when_unbound`` names declared project_inputs roles (§5.5); the triage step always runs."""
        declared = {p.role for p in self.recipe.project_inputs}
        triage = self.recipe.complexity.triage_step if self.recipe.complexity else None
        for node, _place in self._walk():
            uses = [(self.where(node), node.when_unbound)]
            if not isinstance(node, Group):
                uses += [(f"{self.where(node)}.gates[{i}]", g.when_unbound) for i, g in enumerate(node.gates)]
            for where, roles in uses:
                if roles is None:
                    continue
                for role in roles:
                    if role not in declared:
                        self.error("when_unbound.unknown_role", f"{where}.when_unbound",
                                   f"{role!r} is not a project_inputs role (declared: {', '.join(sorted(declared)) or 'none'})")
            if node.id == triage and node.when_unbound is not None:
                self.error("when_unbound.on_triage", f"{node.id}.when_unbound", "the triage step must always run")

    # -- optional records and for: (§5.1, §5.3, §5.5; Decisions 0205, 0208) --------------------------------

    def _record_closure(self, role: str) -> set[str]:
        """``role`` and every optional record it is active only together with, transitively (``requires``)."""
        out, todo = set(), [role]
        while todo:
            r = todo.pop()
            if r not in out:
                out.add(r)
                todo += self.recipe.record_requires(r)
        return out

    def _fors(self, node: Node) -> list[list[str]]:
        """The ``for`` lists that condition a node: its own and its enclosing groups'. It applies when each has an active record."""
        place = self.places.get(node.id)
        chain = place.chain if place is not None else ()
        return [list(n.for_) for n in (*chain, node) if n.for_]

    def _covered(self, reader: list[list[str]], source: list[list[str]]) -> bool:
        """Whether a node conditioned by ``reader`` applies only where one conditioned by ``source`` does: for each source
        list, some reader list whose every record brings (itself or through ``requires``) a record of the source list."""
        return all(any(all(self._record_closure(r) & set(s) for r in rl) for rl in reader) for s in source)

    def _check_records(self) -> None:
        """Each optional record is self-contained (criterion 6): its input and output agree, its ``requires`` and every
        ``for`` name optional records, no unconditioned node needs it, and its producer runs whenever it is active."""
        r = self.recipe
        optional = r.optional_roles()
        declared = {p.role for p in r.project_inputs} | {o.role for o in r.project_outputs}
        for i, o in enumerate(r.project_outputs):
            inp = r.role(o.role)
            if inp is not None and inp.optional != o.optional:
                self.error("records.optional_mismatch", f"project_outputs[{i}].optional",
                           f"record {o.role!r} is {'optional' if o.optional else 'intrinsic'} as an output but "
                           f"{'optional' if inp.optional else 'intrinsic'} as an input; mark both the same (§5.1)")
        entries = [(f"project_inputs[{i}]", p) for i, p in enumerate(r.project_inputs)] + \
                  [(f"project_outputs[{i}]", o) for i, o in enumerate(r.project_outputs)]
        for where, e in entries:
            for req in e.requires:
                if req not in optional or req == e.role:
                    self.error("records.requires_unknown", f"{where}.requires",
                               f"{req!r} is not another optional record (optional: {', '.join(sorted(optional - {e.role})) or 'none'})")
            if not e.optional and (e.requires or e.default is not None or e.default_reason is not None):
                self.error("records.requires_unknown" if e.requires else "records.default_not_optional", where,
                           f"record {e.role!r} is intrinsic (always active); requires, default and default_reason are for an optional record")
        triage = r.complexity.triage_step if r.complexity else None
        for node, _place in self._walk():
            uses = [(self.where(node), node.for_)]
            if not isinstance(node, Group):
                uses += [(f"{self.where(node)}.gates[{i}]", g.for_) for i, g in enumerate(node.gates)]
            for where, roles in uses:
                for role in roles or []:
                    if role not in declared:
                        self.error("for.unknown_role", f"{where}.for",
                                   f"{role!r} is not a record this recipe declares (declared: {', '.join(sorted(declared)) or 'none'})")
                    elif role not in optional:
                        self.error("for.not_optional", f"{where}.for",
                                   f"{role!r} is intrinsic, always active; for names optional records (mark it optional: true)")
            if node.id == triage and node.for_ is not None:
                self.error("for.on_triage", f"{node.id}.for", "the triage step must always run")
        if not optional:
            return
        for node, place in self._walk():
            if isinstance(node, Group):
                continue
            mine = self._fors(node)
            for inp in node.inputs:
                if not inp.required:
                    continue
                try:
                    ref = refs.parse(inp.from_)
                except refs.RefSyntaxError:  # expected: _check_ref already reported the malformed reference
                    continue
                if ref.kind == "project":
                    role = r.role(ref.name or "")
                    if role is not None and role.optional and role.required and not self._covered(mine, [[role.role]]):
                        self.error("records.unconditioned_reader", f"{self.where(node)}.inputs.{inp.name}",
                                   f"{inp.from_!r} is optional record {role.role!r}, which may be inactive; condition this "
                                   f"step on it (for: [{role.role}]) or make the input required: false")
                    continue
                src = self.top.nodes.get(ref.step or "") if ref.kind in (
                    "step_output", "step_artifact", "group_outputs", "human_revision", "step_approvals", "step_answers") else (
                    place.scope.nodes.get(ref.step or "") if ref.kind in ("sibling_output", "sibling_artifact") else None)
                theirs = self._fors(src) if src is not None else []
                if theirs and not self._covered(mine, theirs):
                    self.error("records.unconditioned_reader", f"{self.where(node)}.inputs.{inp.name}",
                               f"{inp.from_!r} comes from {src.id!r}, which runs only for record(s) "
                               f"{' and '.join(', '.join(f) for f in theirs)}; condition this step the same way or make the input required: false")
        for i, o in enumerate(r.project_outputs):
            if not o.optional:
                continue
            sid = o.from_.removeprefix("steps.").split(".", 1)[0]
            node = self.top.nodes.get(sid)
            if node is None or isinstance(node, Group):
                continue
            theirs = self._fors(node)
            if theirs and not self._covered([[o.role]], theirs):
                self.error("records.producer_unconditioned", f"project_outputs[{i}].from",
                           f"step {sid!r} runs only for record(s) {' and '.join(', '.join(f) for f in theirs)}, so it may not run "
                           f"when {o.role!r} is active; add {o.role!r} to its for")
            elif not theirs and not o.from_.endswith(".workspace"):
                self.error("records.producer_unconditioned", f"project_outputs[{i}].from",
                           f"step {sid!r} produces optional record {o.role!r} but runs for every workstream; condition it "
                           f"(for: [{o.role}]). Only shared workspace work may produce an optional record unconditioned")

    def _check_only_if(self, node: Node, place: _Place) -> None:
        """``only_if`` names one ancestor's output, of a step the owner answers: a person's step or the triage step
        (§5.5; Decision 0201), so a worker's output never switches a step off. The triage step always runs."""
        from .routing import is_person_step

        where = f"{self.where(node)}.only_if"
        triage = self.recipe.complexity.triage_step if self.recipe.complexity else None
        if node.id == triage and not place.chain:
            self.error("only_if.on_triage", where, "the triage step must always run")
            return
        ref = self._check_ref(node.only_if or "", node, place, where, allowed=("step_output",))
        if ref is None:
            return
        if ref.kind != "step_output":
            self.error("only_if.bad_ref", where, f"{node.only_if!r}: only_if names one step's output, steps.<id>.output[.<path>]")
            return
        source = self.top.nodes.get(ref.step or "")
        if source is None or isinstance(source, Group):
            return  # reported by the reference check
        if not (is_person_step(source) or source.id == triage):
            self.error("only_if.source_not_owner", where,
                       f"{node.only_if!r}: only_if may read only a person's step (requires human_judgment) or the triage step, "
                       "so an AI worker's output never switches a step off")

    def _check_sme(self) -> None:
        if self.recipe.sme is None:
            return
        for subject in ("project", "platform", "process", "spec"):
            req = getattr(self.recipe.sme, subject)
            if req is not None:
                self._check_requires(req, f"sme.{subject}")

    # -- complexity ------------------------------------------------------

    def _check_complexity(self) -> None:
        cx = self.recipe.complexity
        nodes = [n for n, _ in self._walk()]
        gate_levels = [
            (f"{self.where(n)}.gates[{i}]", g.applies_to)
            for n in nodes
            if isinstance(n, Step)
            for i, g in enumerate(n.gates)
            if g.applies_to is not None
        ]
        uses = [(self.where(n), n.applies_to) for n in nodes if n.applies_to is not None] + gate_levels

        if cx is None:
            for where, _ in uses:
                self.error("complexity.applies_to_without_levels", where, "applies_to needs a complexity: block with levels or axes")
            return
        if cx.levels is not None and cx.axes is not None:
            self.error("complexity.levels_and_axes", "complexity", "declare complexity.levels or complexity.axes, not both")
            return
        if cx.levels is None and cx.axes is None:
            self.error("complexity.no_scale", "complexity", "complexity needs levels (one scale) or axes (several)")
            return
        if cx.axes is None:
            self._check_levels(cx, uses)
        else:
            self._check_axes(cx, uses)
        if self.has_errors():
            return
        self._check_reachable(cx)
        if self.has_errors():
            return
        if cx.axes is None:
            signatures: dict[str, str] = {}
            for lv in cx.levels:
                sig = json.dumps(_level_signature(self.recipe, {tailoring.LEVEL_AXIS: lv}), sort_keys=True)
                for other, other_sig in signatures.items():
                    if other_sig == sig:
                        self.warn(
                            "complexity.levels_identical",
                            "complexity.levels",
                            f"levels {other!r} and {lv!r} run the same steps and gates; keep levels visibly different",
                        )
                signatures[lv] = sig
        else:
            used = {a for _, applies in uses for a in (tailoring.conditions(applies) or {})}
            for axis in cx.axes:
                if axis not in used:
                    self.warn(
                        "complexity.axis_unused",
                        f"complexity.axes.{axis}",
                        f"no step or gate applies by axis {axis!r}; its rating changes nothing",
                    )

    def _check_levels(self, cx: Any, uses: list[tuple[str, Any]]) -> None:
        levels = cx.levels
        if len(set(levels)) != len(levels):
            self.error("complexity.duplicate_level", "complexity.levels", f"levels must be unique: {levels}")
        for where, applies in uses:
            if isinstance(applies, dict):
                self.error(
                    "complexity.applies_to_by_axis",
                    f"{where}.applies_to",
                    "this recipe declares levels, so applies_to is a list of levels; a map by axis needs complexity.axes",
                )
                continue
            unknown = [lv for lv in applies if lv not in levels]
            if unknown:
                self.error("complexity.unknown_level", f"{where}.applies_to", f"unknown level(s) {unknown}; declared: {levels}")
        triage = self._triage_step(cx)
        if triage is None:
            return
        schema = self.schemas.get(triage.output_schema or "")
        level_schema = (schema or {}).get("properties", {}).get("level") if schema else None
        enum = level_schema.get("enum") if isinstance(level_schema, dict) else None
        required = (schema or {}).get("required") or []
        if enum is None or set(enum) != set(levels) or "level" not in required:
            self.error(
                "complexity.level_enum_mismatch",
                f"{triage.id}.output_schema",
                f"the triage output schema must require 'level' with enum exactly {levels} (found enum {enum})",
            )

    def _check_axes(self, cx: Any, uses: list[tuple[str, Any]]) -> None:
        sc = tailoring.scales(cx)
        for axis, scale in sc.items():
            where = f"complexity.axes.{axis}"
            if not AXIS_NAME.match(axis):
                self.error("complexity.bad_axis_name", where, f"axis name {axis!r} must match {AXIS_NAME.pattern}")
            elif axis == tailoring.LEVEL_AXIS:
                self.error("complexity.reserved_axis", where, "'level' names the single axis of a recipe with levels; choose another name")
            if len(set(scale)) != len(scale):
                self.error("complexity.duplicate_level", where, f"values on an axis must be unique: {scale}")
        for where, applies in uses:
            if not isinstance(applies, dict):
                self.error(
                    "complexity.applies_to_list",
                    f"{where}.applies_to",
                    f"this recipe declares axes, so applies_to maps an axis to its values (e.g. {{{next(iter(sc))}: [...]}})",
                )
                continue
            if not applies:
                self.error("complexity.applies_to_empty", f"{where}.applies_to", "applies_to names no axis; leave it out to always apply")
            for axis, values in applies.items():
                if axis not in sc:
                    self.error("complexity.unknown_axis", f"{where}.applies_to", f"unknown axis {axis!r}; declared: {list(sc)}")
                    continue
                unknown = [v for v in values if v not in sc[axis]]
                if unknown or not values:
                    self.error(
                        "complexity.unknown_level",
                        f"{where}.applies_to.{axis}",
                        f"undeclared value(s) {unknown} on axis {axis!r}; declared: {sc[axis]}" if unknown else f"axis {axis!r} lists no values",
                    )
        triage = self._triage_step(cx)
        if triage is None:
            return
        problem = _ratings_schema_problem(self.schemas.get(triage.output_schema or ""), sc)
        if problem:
            self.error(
                "complexity.ratings_schema_mismatch",
                f"{triage.id}.output_schema",
                "the triage output schema must require 'ratings', an object that requires every axis, each an object "
                f"requiring 'value' (enum exactly its scale) and a non-empty string 'reason': {problem}",
            )

    def _triage_step(self, cx: Any) -> Step | None:
        triage = self.top.nodes.get(cx.triage_step)
        if not isinstance(triage, Step):
            self.error(
                "complexity.missing_triage_step",
                "complexity.triage_step",
                f"triage_step {cx.triage_step!r} must name a top-level (non-group) step",
            )
            return None
        if triage.applies_to is not None:
            self.error("complexity.triage_has_applies_to", f"{triage.id}.applies_to", "the triage step must run at every level")
        return triage

    def _check_reachable(self, cx: Any) -> None:
        """A nested step cannot apply at ratings where an enclosing group is skipped (every combination)."""
        combos = list(tailoring.combinations(cx))
        for node, place in self._walk():
            if node.applies_to is None:
                continue
            for g in place.chain:
                if g.applies_to is None:
                    continue
                dead = [r for r in combos if tailoring.applies(node.applies_to, r) and not tailoring.applies(g.applies_to, r)]
                if not dead:
                    continue
                if cx.axes is None:
                    lvls = [r[tailoring.LEVEL_AXIS] for r in dead]
                    msg = f"{self.where(node)!r} applies to {lvls}, but its group {g.id!r} does not run at those levels"
                else:
                    msg = (f"{self.where(node)!r} applies at {tailoring.describe(dead[0])}"
                           + (f" (and {len(dead) - 1} other combination(s))" if len(dead) > 1 else "")
                           + f", but its group {g.id!r} does not run there")
                self.error("complexity.unreachable", f"{self.where(node)}.applies_to", msg)


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_jinja = jinja2.Environment(autoescape=False)


_RECIPE_REF = re.compile(r"(?<![a-z0-9-])[a-z][a-z0-9-]*@[0-9]+(?:/[a-z][a-z0-9_]*)?")
_STEP_REF = re.compile(r"(?<![A-Za-z0-9_.])(?:steps|group\.steps)\.[a-z][a-z0-9_]*")


def known_recipe_ids() -> set[str]:
    """The ids of the recipes shipped with the runtime and built into it: names a role must not use."""
    from . import data

    out: set[str] = set()
    for base in (data.path("examples") / "recipes", data.path("builtin")):
        if not base.is_dir():
            continue
        for d in base.iterdir():
            f = d / RECIPE_FILE
            if f.is_file():
                try:
                    raw = load_yaml(f)
                except YamlError:  # expected: a broken package is reported when it is itself loaded
                    continue
                if isinstance(raw, dict) and isinstance(raw.get("id"), str):
                    out.add(raw["id"])
    return out


def _relative_file(path: str) -> bool:
    """A file inside a bundle: a relative POSIX path that stays inside it."""
    if not path or path.startswith("/") or "\\" in path or re.match(r"^[A-Za-z]:", path):
        return False
    return all(part not in ("", ".", "..") for part in path.split("/"))


def _names_recipe(text: str, recipe_ids: list[str]) -> str | None:
    """What in ``text`` names a recipe or a step of one: a qualified reference, a step reference, or a known recipe id."""
    m = _RECIPE_REF.search(text) or _STEP_REF.search(text)
    if m:
        return repr(m.group(0))
    norm = text.lower().replace("_", "-")
    for rid in recipe_ids:
        if re.search(rf"(?<![a-z0-9]){re.escape(rid)}(?![a-z0-9])", norm):
            return f"recipe {rid!r}"
    return None


def _dupes(checker: _Checker, names: list[str], code: str, where: str, what: str) -> None:
    seen: set[str] = set()
    for n in names:
        if n in seen:
            checker.error(code, where, f"{what} name {n!r} is used more than once")
        seen.add(n)


def _readable_loc(raw: Any, loc: tuple) -> str:
    """Render a pydantic error location using step ids where possible."""
    parts: list[str] = []
    cur = raw
    for item in loc:
        if isinstance(cur, list) and isinstance(item, int) and 0 <= item < len(cur):
            cur = cur[item]
            ident = cur.get("id") if isinstance(cur, dict) else None
            if ident is not None and parts and parts[-1] == "steps":
                parts[-1] = f"steps/{ident}"
            else:
                parts.append(f"[{item}]")
        elif isinstance(cur, dict) and item in cur:
            cur = cur[item]
            parts.append(str(item))
        elif isinstance(cur, dict) and not isinstance(item, int) and item not in ("step", "group") and item not in _GATE_TAGS:
            parts.append(str(item))  # a missing or extra key
        # else: a union tag; skip it
    text = ""
    for p in parts:
        text += p if p.startswith("[") or not text else "." + p
    return text


_GATE_TAGS = frozenset({"schema", "script", "review", "findings", "human", "program_verdict"})


def _condition_set(key: str, value: Any) -> set[Any]:
    """A node's condition as the set of alternatives any one of which makes it run (they are ORed, §5.5)."""
    if key == "applies_to":
        return {(axis, v) for axis, vs in (tailoring.conditions(value) or {}).items() for v in vs}
    return set(value) if isinstance(value, list) else {value}


_TOP_LEVEL_NAME = re.compile(r"^[A-Za-z_][A-Za-z0-9_-]*$")
#: Where a program verdict's subject may come from: work the run produced or was given (§5.9; Decision 0234, item 3).
VERDICT_SUBJECT_KINDS = frozenset({"step_output", "step_artifact", "sibling_output", "sibling_artifact", "item", "project", "run_input",
                                   "human_revision"})


def _schema_alternatives(root: dict) -> list[dict]:
    """Each top-level shape a report can take: the root, or each ``oneOf``/``anyOf`` branch with the root's own
    ``properties`` and ``required`` (and every ``allOf`` part) merged in."""
    def merge(parts: list[Any]) -> dict:
        props: dict[str, Any] = {}
        required: set[str] = set()
        for part in parts:
            part = _resolve_local_ref(root, part)
            if not isinstance(part, dict):
                continue
            for sub in [part, *(part.get("allOf") or [])]:
                sub = _resolve_local_ref(root, sub)
                if isinstance(sub, dict):
                    props.update(sub.get("properties") or {})
                    required.update(sub.get("required") or [])
        return {"properties": props, "required": sorted(required)}

    base = _resolve_local_ref(root, root)
    if not isinstance(base, dict):
        return [{}]
    branches = base.get("oneOf") or base.get("anyOf")
    if not isinstance(branches, list) or not branches:
        return [merge([base])]
    own = {k: v for k, v in base.items() if k not in ("oneOf", "anyOf")}
    return [merge([own, b]) for b in branches]


def _schema_type(root: dict, sub: Any) -> str | None:
    """The one JSON type ``sub`` allows, or ``None`` when the schema does not establish one."""
    sub = _resolve_local_ref(root, sub)
    if not isinstance(sub, dict):
        return None
    t = sub.get("type")
    if isinstance(t, list):
        t = t[0] if len(t) == 1 else None
    if isinstance(t, str):
        return t
    if "const" in sub and isinstance(sub["const"], bool):
        return "boolean"
    return None


def _verdict_field_problem(root: dict, field: str, role: str) -> str | None:
    """Why ``field`` cannot be a verdict's ``role`` selector in this report schema, or ``None``."""
    for alt in _schema_alternatives(root):
        if field not in alt.get("required", []):
            return f"{field!r} must be a required top-level property" + (" in every alternative" if len(_schema_alternatives(root)) > 1 else "")
        prop = alt["properties"].get(field)
        t = _schema_type(root, prop)
        if role == "passed":
            if t != "boolean":
                return f"{field!r} must be declared type: boolean (the verdict)"
            continue
        if t != "array":
            return f"{field!r} must be declared type: array of items with an id and a description"
        items = _resolve_local_ref(root, prop.get("items"))
        props = items.get("properties") if isinstance(items, dict) else None
        need = set(items.get("required") or []) if isinstance(items, dict) else set()
        if not (isinstance(props, dict) and _schema_type(root, items) == "object"
                and all(_schema_type(root, props.get(k)) == "string" and k in need for k in ("id", "description"))):
            return f"items of {field!r} must be objects requiring string 'id' and 'description' properties"
    return None


def _resolve_local_ref(root: dict, schema: Any) -> Any:
    seen = 0
    while isinstance(schema, dict) and isinstance(schema.get("$ref"), str) and schema["$ref"].startswith("#/") and seen < 20:
        target: Any = root
        for part in schema["$ref"][2:].split("/"):
            target = target.get(part) if isinstance(target, dict) else None
        schema = target
        seen += 1
    return schema


def _subschema(root: dict, path: tuple[str, ...]) -> tuple[str, str | None, Any]:
    """Walk ``path`` through a JSON schema.

    Returns (status, key, subschema): ``found``; ``unknown`` (the schema does not
    say); ``missing`` (properties are declared but not this one); ``forbidden``
    (missing and additionalProperties is false).
    """
    cur: Any = _resolve_local_ref(root, root)
    for seg in path:
        if not isinstance(cur, dict):
            return "unknown", None, None
        props = cur.get("properties")
        if isinstance(props, dict) and seg in props:
            cur = _resolve_local_ref(root, props[seg])
        elif seg.isdigit() and _is_array(cur):
            cur = _resolve_local_ref(root, cur.get("items"))
        elif isinstance(props, dict):
            return ("forbidden" if cur.get("additionalProperties") is False else "missing"), seg, None
        else:
            return "unknown", None, None
    return "found", None, cur


def _is_array(schema: Any) -> bool:
    if not isinstance(schema, dict):
        return False
    t = schema.get("type")
    return t == "array" or (isinstance(t, list) and t == ["array"])


def _included(node: Node, ratings: dict[str, str] | None, enclosing: bool = True) -> bool:
    return enclosing and tailoring.applies(node.applies_to, ratings)


def _level_signature(recipe: Recipe, ratings: dict[str, str]) -> list:
    sig: list = []

    def visit(nodes: list[Node], enclosing: bool) -> None:
        for n in nodes:
            inc = _included(n, ratings, enclosing)
            gates = []
            if isinstance(n, Step):
                gates = [i for i, g in enumerate(n.gates) if inc and tailoring.applies(g.applies_to, ratings)]
            sig.append((n.id, inc, gates))
            if isinstance(n, Group):
                visit(n.steps, inc)

    visit(recipe.steps, True)
    return sig


def _ratings_schema_problem(schema: dict | None, sc: dict[str, list[str]]) -> str:
    """Why a triage output schema does not constrain every axis and require a reason for each; ``""`` when it does."""
    if not isinstance(schema, dict):
        return "no output schema"
    if "ratings" not in (schema.get("required") or []):
        return "'ratings' is not required"
    rs = (schema.get("properties") or {}).get("ratings")
    if not isinstance(rs, dict) or not isinstance(rs.get("properties"), dict):
        return "'ratings' declares no properties"
    missing = [a for a in sc if a not in (rs.get("required") or [])]
    if missing:
        return f"'ratings' does not require {missing}"
    extra = [a for a in rs["properties"] if a not in sc]
    if extra:
        return f"'ratings' declares undeclared axes {extra}"
    if rs.get("additionalProperties", True) is not False:
        return "'ratings' must set additionalProperties: false"
    for axis, scale in sc.items():
        ax = rs["properties"].get(axis)
        if not isinstance(ax, dict) or not isinstance(ax.get("properties"), dict):
            return f"axis {axis!r} declares no properties"
        req = ax.get("required") or []
        if "value" not in req or "reason" not in req:
            return f"axis {axis!r} must require 'value' and 'reason'"
        enum = (ax["properties"].get("value") or {}).get("enum")
        if not isinstance(enum, list) or set(enum) != set(scale) or len(enum) != len(scale):
            return f"axis {axis!r} value enum {enum} is not exactly {scale}"
        reason = ax["properties"].get("reason") or {}
        if reason.get("type") != "string" or not isinstance(reason.get("minLength"), int) or reason["minLength"] < 1:
            return f"axis {axis!r} reason must be a string with minLength >= 1"
    return ""


def migrated_recipe_path(root: Path) -> Path:
    """Where ``migrate`` writes a vendored recipe's upcast copy: beside the package, outside its hash."""
    return root.parent / f"{root.name}.migrated.json"


def migrated_recipe(root: Path) -> dict | None:
    """The migrated copy of ``root``'s recipe.yaml, if one exists for exactly these bytes."""
    import json

    p = migrated_recipe_path(root)
    if not p.is_file():
        return None
    try:
        doc = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):  # expected: an absent or unreadable file is no manifest
        return None
    src = root / RECIPE_FILE
    if not src.is_file() or doc.get("source_sha256") != hashlib.sha256(src.read_bytes()).hexdigest():
        return None  # stale: recipe.yaml is not the file that was migrated
    rec = doc.get("recipe")
    return rec if isinstance(rec, dict) else None


def package_sha256(root: Path) -> str:
    """SHA-256 over a recipe package: each file's POSIX relative path and content hash, sorted."""
    h = hashlib.sha256()
    files = sorted(
        (p for p in root.rglob("*") if p.is_file() and "__pycache__" not in p.parts),
        key=lambda p: p.relative_to(root).as_posix(),
    )
    for p in files:
        rel = p.relative_to(root).as_posix()
        h.update(rel.encode("utf-8") + b"\0" + hashlib.sha256(p.read_bytes()).hexdigest().encode() + b"\n")
    return h.hexdigest()


# ---------------------------------------------------------------------------
# Plans
# ---------------------------------------------------------------------------


def build_plan(loaded: LoadedRecipe, level: str | None = None, ratings: dict[str, str] | None = None) -> Plan:
    """The structured step and gate table; renderers sit on top (§15.3).

    One scale: a table per level, or the one ``level`` given. Axes: with
    ``ratings`` (every axis), the table for that combination; without, the
    steps and gates that always run plus, per axis and value, what that
    rating adds (§5.5).
    """
    recipe = loaded.recipe
    cx = recipe.complexity
    multi = tailoring.is_multi(cx)
    if cx is None:
        if level is not None or ratings:
            raise ValueError(f"{recipe.ref} declares no complexity levels")
        combos: list[tuple[str | None, dict[str, str] | None]] = [(None, None)]
    elif not multi:
        if ratings:
            raise ValueError(f"{recipe.ref} declares levels, not axes: give a level instead of ratings")
        if level is not None and level not in cx.levels:
            raise ValueError(f"unknown level {level!r}; declared: {cx.levels}")
        combos = [(lv, {tailoring.LEVEL_AXIS: lv}) for lv in ([level] if level is not None else cx.levels)]
    else:
        if level is not None:
            raise ValueError(f"{recipe.ref} declares axes, not levels: give a rating for each axis (axis=value)")
        if ratings:
            sc = tailoring.scales(cx)
            bad = [f"{a}={v}" for a, v in ratings.items() if a not in sc or v not in sc[a]]
            if bad:
                raise ValueError(f"unknown rating(s) {bad}; axes: " + "; ".join(f"{a} ({', '.join(s)})" for a, s in sc.items()))
            missing = [a for a in sc if a not in ratings]
            if missing:
                raise ValueError(f"give a rating for every axis; missing: {', '.join(missing)}")
            combos = [(None, {a: ratings[a] for a in sc})]
        else:
            combos = [(None, None)]

    by_id: dict[str, Node] = {}

    def index(nodes: list[Node]) -> None:
        for n in nodes:
            by_id[n.id] = n
            if isinstance(n, Group):
                index(n.steps)

    index(recipe.steps)
    per_axis = multi and combos == [(None, None)]

    plan_levels = []
    for lv, rt in combos:
        rows: list[PlanStep] = []
        # The per-axis view marks as included only what always runs.
        look = tailoring.NEVER if per_axis else rt

        def visit(nodes: list[Node], depth: int, prefix: str, enclosing: bool) -> None:
            for n in nodes:
                inc = _included(n, look, enclosing)
                reason = ""
                if not inc:
                    reason = "group skipped" if not enclosing else f"applies to {tailoring.describe_conditions(n.applies_to)}"
                path = f"{prefix}{n.id}"
                if isinstance(n, Group):
                    rows.append(
                        PlanStep(
                            path=path,
                            title=n.title or n.id,
                            kind="group",
                            depth=depth,
                            included=inc,
                            reason=reason,
                            group=_group_details(n, look, by_id),
                            only_if=n.only_if,
                        )
                    )
                    visit(n.steps, depth + 1, path + "/", inc)
                else:
                    rows.append(
                        PlanStep(
                            path=path,
                            title=n.title or n.id,
                            kind="step",
                            depth=depth,
                            included=inc,
                            reason=reason,
                            requires=n.requires,
                            program=n.program,
                            workspace=n.workspace,
                            gates=_plan_gates(n, look, inc, recipe, per_axis=per_axis),
                            only_if=n.only_if,
                        )
                    )

        visit(recipe.steps, 0, "", True)
        plan_levels.append(PlanLevel(level=lv, steps=rows, ratings=rt if multi else None))

    from . import acceptance, corrections

    return Plan(
        corrections=corrections.describe(recipe),
        acceptance=acceptance.describe(recipe),
        recipe=recipe.ref,
        format=recipe.format,
        capabilities_vocab=recipe.capabilities_vocab,
        recipe_sha256=loaded.sha256,
        description=recipe.description,
        levels=plan_levels,
        axes=_plan_axes(recipe) if per_axis else None,
        warnings=loaded.warnings,
    )


def _plan_axes(recipe: Recipe) -> list[PlanAxis]:
    """Per axis and value, the steps and gates whose own ``applies_to`` lists that rating (§5.5)."""
    cx = recipe.complexity
    out = []
    for axis, scale in tailoring.scales(cx).items():
        values = []
        for v in scale:
            adds: list[str] = []

            def visit(nodes: list[Node], prefix: str) -> None:
                for n in nodes:
                    path = f"{prefix}{n.id}"
                    if v in (tailoring.conditions(n.applies_to) or {}).get(axis, []):
                        adds.append(f"{'group' if isinstance(n, Group) else 'step'} {path}")
                    if isinstance(n, Step):
                        for i, g in enumerate(n.gates):
                            if v in (tailoring.conditions(g.applies_to) or {}).get(axis, []):
                                adds.append(f"{g.type} gate on {path}")
                    else:
                        visit(n.steps, path + "/")

            visit(recipe.steps, "")
            values.append(PlanAxisValue(value=v, adds=adds))
        out.append(PlanAxis(name=axis, scale=scale, confirm_lowest=tailoring.confirm_lowest(cx, axis), values=values))
    return out


def verdict_note(g: ProgramVerdictGate) -> str:
    """One line on what a program verdict gate blocks (the plan, CLI and MCP; §5.9)."""
    bits = [f"blocks dependents unless the report's {g.passed} is true for input {g.subject}"]
    if g.defects:
        bits.append(f"defects in {g.defects}")
    if g.unresolved:
        bits.append(f"open items in {g.unresolved} settled by the {g.resolve_with}")
    bits.append("owner may make an exception" if g.waivable else "no exceptions")
    return "; ".join(bits)


def _plan_gates(step: Step, ratings: dict[str, str] | None, included: bool, recipe: Recipe, *, per_axis: bool = False) -> list[PlanGate]:
    out = []
    for g in step.gates:
        inc = included and tailoring.applies(g.applies_to, ratings)
        note = ""
        if isinstance(g, HumanGate):
            note = g.prompt + (f" (approval locks {', '.join(g.lock_globs())}, {g.lock_mode()})" if g.locks is not None else "")
        elif isinstance(g, ScriptGate):
            note = g.run
        elif isinstance(g, ReviewGate):
            bits = [f"reviewer tier {g.reviewer_requires.tier}" if g.reviewer_requires.tier else "reviewer"]
            if g.independence:
                bits.append(g.independence.level.replace("_", " "))
            if g.block_on:
                bits.append("blocks on " + "/".join(g.block_on))
            note = ", ".join(bits)
        elif isinstance(g, FindingsGate) and g.block_on:
            note = "blocks on " + "/".join(g.block_on)
        elif isinstance(g, ProgramVerdictGate):
            note = verdict_note(g)
        if not inc and g.applies_to is not None and per_axis:
            note = (note + "; " if note else "") + f"applies to {tailoring.describe_conditions(g.applies_to)}"
        out.append(PlanGate(type=g.type, blocking=not g.advisory, included=inc, note=note))
    if step.protect is not None:
        mode = step.protect.on_violation if not isinstance(step.protect, list) else "warn"
        out.append(
            PlanGate(
                type="protected",
                blocking=True,
                included=included,
                implicit=True,
                note=f"{mode}: {', '.join(step.protect_paths())}",
            )
        )
    cx = recipe.complexity
    if cx is None or step.id != cx.triage_step:
        return out
    if not tailoring.is_multi(cx):
        level = (ratings or {}).get(tailoring.LEVEL_AXIS)
        # §18 #8 (decided): triage auto-accepts at the lowest level; above it the owner approves.
        if level is not None and level != cx.levels[0]:
            out.append(
                PlanGate(
                    type="human",
                    blocking=True,
                    included=included,
                    implicit=True,
                    note=f"approve triage result (levels above {cx.levels[0]})",
                )
            )
        return out
    guarded = [a for a in cx.axes if tailoring.confirm_lowest(cx, a)]
    if per_axis:
        note = "approve the ratings unless every axis is at its lowest"
        if guarded:
            note = f"approve the ratings unless every axis is at its lowest (the lowest {', '.join(guarded)} also asks)"
        out.append(PlanGate(type="human", blocking=True, included=included, implicit=True, note=note))
    elif ratings is not None and not tailoring.auto_approves(cx, ratings):
        out.append(PlanGate(type="human", blocking=True, included=included, implicit=True, note="approve the ratings"))
    return out


def _group_details(group: Group, ratings: dict[str, str] | None, by_id: dict[str, Node]) -> dict[str, Any]:
    d: dict[str, Any] = {"concurrency": group.concurrency}
    if group.foreach:
        d["foreach"] = group.foreach
        source_id = group.foreach.split(".")[1] if group.foreach.count(".") >= 2 else None
        if group.foreach.startswith("group.steps."):
            source_id = group.foreach.split(".")[2]
        source = by_id.get(source_id or "")
        if source is not None and not _included(source, ratings):
            d["source_skipped"] = group.foreach_if_source_skipped or "skip"
    if group.repeat_until:
        d["repeat_until"] = group.repeat_until
        d["repeat_from"] = group.repeat_from or group.steps[0].id
        d["max_iterations"] = group.max_iterations
    return d


def render_plan(plan: Plan) -> str:
    lines = [f"{plan.recipe}  ({plan.format}, {plan.capabilities_vocab})"]
    if plan.description:
        lines.append(plan.description)
    for lv in plan.levels:
        lines.append("")
        if lv.ratings:
            lines.append("Ratings: " + tailoring.describe(lv.ratings))
        elif plan.axes is not None:
            lines.append("Always runs (when: only at the ratings below that add it):")
        else:
            lines.append(f"Level: {lv.level}" if lv.level is not None else "Steps:")
        width = max(len("  " * r.depth + r.path.rsplit("/", 1)[-1]) for r in lv.steps) + 2
        for r in lv.steps:
            name = "  " * r.depth + r.path.rsplit("/", 1)[-1]
            per_axis = plan.axes is not None
            status = "run " if r.included else ("when" if per_axis else "skip")
            if not r.included:
                detail = f"({'with its group' if per_axis and r.reason == 'group skipped' else r.reason})"
            elif r.kind == "group":
                detail = _render_group(r.group or {})
            else:
                detail = _render_gates(r.gates, "only at some ratings" if per_axis else "not at these ratings" if lv.ratings else "not at this level")
                if r.program is not None:
                    detail = f"by program {r.program}; {detail}"
            if r.included and r.only_if:
                detail = f"only if {r.only_if}; {detail}"
            lines.append(f"  {name.ljust(width)}{status}  {detail}".rstrip())
    for ax in plan.axes or []:
        lines.append("")
        guard = "; its lowest also asks the owner" if ax.confirm_lowest else ""
        lines.append(f"Axis {ax.name} ({', '.join(ax.scale)}{guard}):")
        for v in ax.values:
            lines.append(f"  {v.value}: " + ("adds " + "; ".join(v.adds) if v.adds else "adds nothing"))
    if plan.corrections:
        lines.append("")
        lines.append("Corrections:")
        lines += [f"  {c['text']}" for c in plan.corrections]
    if plan.acceptance:
        lines.append("")
        lines.append("Handed on once accepted:")
        lines += [f"  {a['text']}" for a in plan.acceptance]
    if any(g.implicit for lv in plan.levels for r in lv.steps for g in r.gates):
        lines.append("")
        lines.append("* implicit gate, enforced by the runtime")
    return "\n".join(lines) + "\n"


def _render_gates(gates: list[PlanGate], off_label: str = "not at this level") -> str:
    on = []
    off = []
    for g in gates:
        label = g.type
        if g.implicit:
            label += "*"
        if not g.blocking:
            label += " (advisory)"
        if g.note:
            label += f": {g.note}"
        (on if g.included else off).append(label)
    text = "gates: " + ("; ".join(on) if on else "none")
    if off:
        text += f"  | {off_label}: " + "; ".join(g.split(":")[0] for g in off)
    return text


def _render_group(d: dict[str, Any]) -> str:
    bits = []
    if "foreach" in d:
        fe = f"for each {d['foreach']}"
        if "source_skipped" in d:
            fe += " (source skipped: " + ("one instance from run inputs" if d["source_skipped"] == "once" else "group skipped") + ")"
        bits.append(fe)
        bits.append(f"{d['concurrency']} at a time")
    if "repeat_until" in d:
        bits.append(f"repeat from {d['repeat_from']} until {d['repeat_until']}, max {d['max_iterations']}")
    return "group: " + "; ".join(bits) if bits else "group"


# ---------------------------------------------------------------------------
# Crosswalks (§11.3)
# ---------------------------------------------------------------------------


def _capture_count(glob: str) -> int:
    return len(re.findall(r"\*\*|\*", glob))


def crosswalk_issues(raw: Any, recipe: Recipe, where: str) -> list[Issue]:
    """Validate a ``baton-crosswalk/1`` document against the recipe it maps into."""
    from .models import CROSSWALK_FORMATS, Crosswalk

    out: list[Issue] = []

    def err(code: str, loc: str, msg: str) -> None:
        out.append(Issue(code=code, where=f"{where}:{loc}" if loc else where, message=msg))

    if not isinstance(raw, dict):
        err("crosswalk.invalid", "", "a crosswalk must be a mapping")
        return out
    if raw.get("format") not in CROSSWALK_FORMATS:
        err("crosswalk.unknown_format", "format", f"format must be one of {list(CROSSWALK_FORMATS)}, got {raw.get('format')!r}")
        return out
    try:
        cw = Crosswalk.model_validate(raw)
    except ValidationError as e:
        for x in e.errors():
            err("crosswalk.invalid", ".".join(str(p) for p in x["loc"]), x["msg"])
        return out
    for i, m in enumerate(cw.maps):
        loc = f"maps[{i}]"
        ref, _, path = m.step.partition("/")
        if ref != recipe.ref:
            err("crosswalk.other_recipe", f"{loc}.step", f"{m.step!r} names {ref}, not {recipe.ref}")
            continue
        parts = path.split("/")
        nodes: list[Any] = recipe.steps
        node: Any = None
        group: Any = None
        for k, part in enumerate(parts):
            node = next((n for n in nodes if n.id == part), None)
            if node is None:
                break
            if k < len(parts) - 1:
                if not isinstance(node, Group):
                    node = None
                    break
                group, nodes = node, node.steps
        if node is None or isinstance(node, Group):
            err("crosswalk.unknown_step", f"{loc}.step", f"{recipe.ref} has no step {path!r}")
            continue
        targets = [t for t in (m.artifact is not None, m.output, m.gate is not None) if t]
        if len(targets) != 1:
            err("crosswalk.target", loc, "give exactly one of artifact, output: true, or gate")
        if m.artifact is not None and m.artifact not in {a.name for a in node.artifacts}:
            err("crosswalk.unknown_artifact", f"{loc}.artifact", f"step {path!r} declares no artifact {m.artifact!r}")
        if m.gate is not None and m.gate >= len(node.gates):
            err("crosswalk.unknown_gate", f"{loc}.gate", f"step {path!r} has {len(node.gates)} gate(s); no gate {m.gate}")
        n = _capture_count(m.match)
        for tmpl, key in ((m.work_item, "work_item"), (m.item, "item")):
            for ref_n in re.findall(r"\{(\d+)\}", tmpl or ""):
                if not 1 <= int(ref_n) <= n:
                    err("crosswalk.bad_capture", f"{loc}.{key}", f"{{{ref_n}}} but {m.match!r} has {n} capture(s)")
        if m.item is not None and (group is None or not group.foreach):
            err("crosswalk.item_outside_foreach", f"{loc}.item", f"step {path!r} is not inside a foreach group")
        if group is not None and group.foreach and m.item is None:
            err("crosswalk.item_missing", f"{loc}.item", f"step {path!r} is inside the foreach group {group.id!r}; name the item")
    return out
