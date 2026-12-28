"""Pydantic models for Baton's formats.

The recipe models *are* the definition of ``baton-recipe/1``: the published
JSON Schema (``formats/``) is generated from them (§15.3). Rules a schema
cannot express (cross-references, files, vocabulary, neutrality) live in
``recipe.py``.
"""

from __future__ import annotations

from typing import Annotated, Any, Literal, Union

from pydantic import BaseModel, ConfigDict, Discriminator, Field, PrivateAttr, StringConstraints, Tag, field_validator, model_validator

STEP_ID = r"^[a-z][a-z0-9_]*$"
RECIPE_ID = r"^[a-z][a-z0-9-]*$"

Tier = str  # checked against the vocabulary's tiers, not a fixed enum
Level = str  # checked against the recipe's declared complexity levels
# A list of levels (one-axis form) or a map from axis to values (axes form); OR across and within (§5.5).
AppliesTo = list[Level] | dict[str, list[Level]]
Severity = Literal["critical", "high", "medium", "low"]
SEVERITIES: tuple[str, ...] = ("critical", "high", "medium", "low")


class _Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", populate_by_name=True)


# --------------------------------------------------------------------------
# Issues (validation results)
# --------------------------------------------------------------------------


class Issue(BaseModel):
    """One validation problem. ``code`` is stable and machine-checkable."""

    code: str
    where: str = ""
    message: str
    severity: Literal["error", "warning"] = "error"

    def __str__(self) -> str:
        prefix = "ERROR" if self.severity == "error" else "WARNING"
        loc = f" {self.where}" if self.where else ""
        return f"{prefix}{loc}: [{self.code}] {self.message}"


# --------------------------------------------------------------------------
# Recipe format: baton-recipe/1
# --------------------------------------------------------------------------


#: How hard a step's worker thinks, lowest first (§5.2; Decision 0242). Not ``effort``, which is a step's time limit.
REASONING_LEVELS: tuple[str, ...] = ("low", "medium", "high", "max")
ReasoningLevel = Literal["low", "medium", "high", "max"]


class Requires(_Strict):
    capabilities: list[str] = Field(default_factory=list)
    tier: Tier | None = None
    min_context_tokens: int | None = Field(default=None, ge=1)
    #: Absent: ``medium``. Never decides who may do the step (``reasoning.py``).
    reasoning: ReasoningLevel | None = None


class Independence(_Strict):
    from_step: str | list[str]  # one step, or several: the worker must meet the level against each (Decision 0200, item 10)
    level: Literal["different_profile", "different_model", "different_vendor"]

    @field_validator("from_step")
    @classmethod
    def _steps_listed_once(cls, v: str | list[str]) -> str | list[str]:
        if isinstance(v, list) and (not v or len(set(v)) != len(v)):
            raise ValueError("independence.from_step as a list names one or more steps, each once")
        return v

    @property
    def steps(self) -> list[str]:
        """The steps the worker must be independent of, in order."""
        return [self.from_step] if isinstance(self.from_step, str) else list(self.from_step)

    def named(self) -> str:
        """The steps for a message: ``design``, or ``examples and guided_examples``."""
        s = self.steps
        return s[0] if len(s) == 1 else ", ".join(s[:-1]) + " and " + s[-1]


class Input(_Strict):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")
    from_: str = Field(alias="from")
    required: bool = True


class Publish(_Strict):
    to: str


class Artifact(_Strict):
    name: str = Field(pattern=r"^[A-Za-z][A-Za-z0-9_-]*$")
    required: bool = True
    media_type: str | None = None
    publish: Publish | None = None


class Protect(_Strict):
    paths: list[str] = Field(min_length=1)
    on_violation: Literal["warn", "fail"] = "warn"


class _GateBase(_Strict):
    advisory: bool = False
    applies_to: AppliesTo | None = None
    when_unbound: list[str] | None = Field(default=None, min_length=1)  # roles; applies only if one had no document (§5.5)
    for_: list[str] | None = Field(default=None, min_length=1, alias="for")  # optional records; applies only if one is active (§5.5)


class SchemaGate(_GateBase):
    type: Literal["schema"]


class ScriptGate(_GateBase):
    type: Literal["script"]
    run: str = Field(min_length=1)
    cwd: str | None = None
    timeout_s: int | None = Field(default=None, ge=1)


class ReviewGate(_GateBase):
    type: Literal["review"]
    reviewer_requires: Requires
    rubric: str
    independence: Independence | None = None
    block_on: list[Severity] | None = None


class FindingsGate(_GateBase):
    type: Literal["findings"]
    block_on: list[Severity] | None = None


class ProgramVerdictGate(_GateBase):
    """A program's structured verdict on the work it checks, made binding (§5.9, §9.1; Decisions 0229, 0232, 0234).

    The selectors name required top-level fields of the program step's report. ``subject`` names one of the
    step's own inputs: the pinned work the verdict covers. The loader checks the rest.
    """

    type: Literal["program_verdict"]
    subject: str = Field(min_length=1)
    passed: str = Field(min_length=1)  # a boolean: every examined item passed
    defects: str | None = None  # an array of {id, description, ...}: the confirmed defects
    unresolved: str | None = None  # an array of {id, description, ...}: items the program could not settle
    resolve_with: Literal["owner", "reviewer"] | None = None  # who settles unresolved items
    reviewer_requires: Requires | None = None  # resolve_with: reviewer only, as for a review gate
    rubric: str | None = None
    independence: Independence | None = None
    waivable: bool = False  # the owner may make a reasoned exception for one held result (Decision 0232, Q6)

    def selectors(self) -> dict[str, str]:
        """The report fields the gate reads, by role."""
        return {k: v for k, v in (("passed", self.passed), ("defects", self.defects), ("unresolved", self.unresolved)) if v is not None}


class Interaction(_Strict):
    """How a step's or human gate's interaction request may be shown: a hints file in the package (§5.3; Decision 0170, item 8)."""

    hints: str = Field(min_length=1)  # recipe-relative YAML or JSON file, checked at load against the step's output schema


class HumanGateLabels(_Strict):
    """A recipe's own plain-language labels for a human gate's options (§13.8)."""

    approve: str | None = Field(default=None, min_length=1)
    reject: str | None = Field(default=None, min_length=1)


class HumanGate(_GateBase):
    type: Literal["human"]
    prompt: str = Field(min_length=1)
    labels: HumanGateLabels | None = None
    interaction: Interaction | None = None  # hints for showing the gated step's output (§5.3)
    locks: list[str] | Protect | None = None  # files the owner's approval locks for the rest of the run (§9.4; Decision 0173)

    def lock_globs(self) -> list[str]:
        if self.locks is None:
            return []
        return list(self.locks) if isinstance(self.locks, list) else list(self.locks.paths)

    def lock_mode(self) -> str:
        return self.locks.on_violation if isinstance(self.locks, Protect) else "warn"


Gate = Annotated[
    Union[SchemaGate, ScriptGate, ReviewGate, FindingsGate, HumanGate, ProgramVerdictGate],
    Field(discriminator="type"),
]
GATE_TYPES: tuple[str, ...] = ("schema", "script", "review", "findings", "human", "program_verdict")
IMPLICIT_GATE_TYPES: tuple[str, ...] = ("provenance", "protected", "locked")


class Wait(_Strict):
    """A program step that waits for a condition (§5.9): its program is a check, run again until it is met.

    Durations are strings such as ``30m``, ``12h`` or ``14d``; the loader checks them.
    """

    until: str  # how long to wait at most, from the first check that found the condition not met
    every: str | None = None  # advice for the scheduler's interval; Baton enforces none (Decision 0165, item 4)
    on_expire: Literal["escalate", "skip"] = "escalate"  # skip: the owner may go on without it (item 9)


class Step(_Strict):
    """A leaf step: one unit of work done by one worker or program per attempt.

    A worker step has ``requires`` and ``prompt``; a program step has ``program``
    instead (§5.9). The loader checks that a step has one or the other.
    """

    id: str = Field(pattern=STEP_ID)
    title: str | None = None
    depends_on: list[str] = Field(default_factory=list)
    applies_to: AppliesTo | None = None
    #: Project document roles: the node applies only when one of them had no document at the run's start, ANDed with
    #: ``applies_to`` (§5.5; Decision 0196, Q2). How a continuing recipe establishes a missing record.
    when_unbound: list[str] | None = Field(default=None, min_length=1)
    #: Optional records (§5.1): the node applies only when one of them is active in the run's workstream, ANDed with the
    #: other conditions (§5.5; Decisions 0205, 0208 Q6). Work done only for a record.
    for_: list[str] | None = Field(default=None, min_length=1, alias="for")
    #: ``steps.<id>.output[.<path>]`` of a person's step or the triage step: the node runs only when that value is truthy
    #: (§5.5; Decision 0201). One reference, no expressions.
    only_if: str | None = None
    requires: Requires | None = None
    prompt: str | None = None
    program: str | None = Field(default=None, pattern=STEP_ID)  # programs/<id>/ in the package (§5.9)
    max_attempts: int | None = Field(default=None, ge=1)  # a program step only: its attempts (default 1; Decision 0156, item 4)
    wait: Wait | None = None  # a program step only: wait for a condition its program checks (§5.9; Decision 0165)
    #: The author's word that the step can run again from the same packet: one automatic restart after its worker
    #: stopped with no result or ran out of time, on a clean working tree (§8.8; Decisions 0231 Q4, 0236).
    restart: Literal["once"] | None = None
    inputs: list[Input] = Field(default_factory=list)
    output_schema: str | None = None  # recipe-relative path, "baton:findings" or "baton:proposals"
    artifacts: list[Artifact] = Field(default_factory=list)
    gates: list[Gate] = Field(default_factory=list)
    workspace: Literal["none", "read", "write"] = "none"
    protect: list[str] | Protect | None = None
    effort: Literal["S", "M", "L"] | None = None
    effort_from: str | None = None
    independence: Independence | None = None
    doc_template: str | None = None
    #: ``required``: its completed result must say what it worked out (``summary`` and ``determinations``, §7.2; Decision 0254).
    determinations: Literal["required"] | None = None
    proposes_runs: bool = False  # its output proposes runs the owner chooses from (§5.1, §11.6; Decision 0152)
    tool_calls: int | None = Field(default=None, ge=1)  # the tool-call limit when Baton's API runner offers tools (§5.6; Decision 0168, item 5)
    interaction: Interaction | None = None  # hints for a person's step's interaction request (§5.3; Decision 0170, item 8)
    #: What the step's work may do beyond its result (§5.1; Decision 0179, item 2): ``none``, ``reversible`` or
    #: ``irreversible``. Undeclared means unknown: such a step is never tried on a candidate model.
    effect: Literal["none", "reversible", "irreversible"] | None = None
    #: The step, with its gates, is safe to evaluate more than once (§5.1; Decision 0179, item 6): a shadow attempt may
    #: shadow it. A read-only workspace alone does not make it so.
    repeatable: bool = False

    @property
    def is_group(self) -> bool:
        return False

    def protect_paths(self) -> list[str]:
        if self.protect is None:
            return []
        return list(self.protect) if isinstance(self.protect, list) else list(self.protect.paths)


# --------------------------------------------------------------------------
# Programs: programs/<id>/program.yaml in a recipe package (§5.9; Decisions 0154, 0156, 0158)
# --------------------------------------------------------------------------


class ProgramRuntime(_Strict):
    kind: str  # "python" only, for now (Decision 0156, item 2); checked by the loader
    version: str | None = None  # a version specifier, e.g. ">=3.11"


class ProgramDependencies(_Strict):
    lock: str  # program-relative path of a requirements file with exact versions and hashes


class ProgramReach(_Strict):
    """What a program may touch: shown at vendoring, recorded, enforced where the machine can (§15.2)."""

    workspace: Literal["none", "read", "write"] = "none"
    network: bool = False
    secrets: list[str] = Field(default_factory=list)


class ProgramSpec(_Strict):
    id: str = Field(pattern=STEP_ID)
    description: str = Field(min_length=1)
    runtime: ProgramRuntime
    entry: list[str] = Field(min_length=1)  # one word each; no shell runs it
    dependencies: ProgramDependencies
    reach: ProgramReach = Field(default_factory=ProgramReach)


class Group(_Strict):
    """A step containing steps: a sub-process (§5.4)."""

    id: str = Field(pattern=STEP_ID)
    title: str | None = None
    depends_on: list[str] = Field(default_factory=list)
    applies_to: AppliesTo | None = None
    #: Project document roles: the node applies only when one of them had no document at the run's start, ANDed with
    #: ``applies_to`` (§5.5; Decision 0196, Q2). How a continuing recipe establishes a missing record.
    when_unbound: list[str] | None = Field(default=None, min_length=1)
    for_: list[str] | None = Field(default=None, min_length=1, alias="for")  # as a step's (Decisions 0205, 0208 Q6)
    only_if: str | None = None  # as a step's (Decision 0201)
    foreach: str | None = None
    foreach_if_source_skipped: Literal["once", "skip"] | None = None
    concurrency: int = Field(default=1, ge=1)
    repeat_until: str | None = None
    repeat_from: str | None = None
    max_iterations: int | None = None  # range checked by the loader for a specific error
    steps: list[AnyStep] = Field(min_length=1)

    @property
    def is_group(self) -> bool:
        return True


def _step_kind(value: Any) -> str | None:
    if isinstance(value, dict):
        return "group" if "steps" in value else "step"
    if isinstance(value, Group):
        return "group"
    if isinstance(value, Step):
        return "step"
    return None


AnyStep = Annotated[
    Union[Annotated[Step, Tag("step")], Annotated[Group, Tag("group")]],
    Discriminator(_step_kind),
]
Group.model_rebuild()


class RunInputs(_Strict):
    schema_: str = Field(alias="schema")


class Defaults(_Strict):
    max_attempts: int = Field(default=3, ge=1)


class Axis(_Strict):
    """One rating axis in its map form: an ordered scale, optionally guarding its lowest value (Decision 0147)."""

    scale: list[Level] = Field(min_length=1)
    confirm_lowest: bool = False


class Complexity(_Strict):
    """One scale (``levels``) or several axes (``axes``), never both (§5.5; Decision 0147).

    The loader reports a block that has neither or both, with its own codes.
    """

    levels: list[Level] | None = Field(default=None, min_length=1)
    axes: dict[str, list[Level] | Axis] | None = Field(default=None, min_length=1)
    triage_step: str


class SmeRequirements(_Strict):
    project: Requires | None = None
    platform: Requires | None = None
    process: Requires | None = None
    spec: Requires | None = None


class ScopeNotFor(_Strict):
    """A near miss: a job this recipe is not for, and the recipe that is (§5.1)."""

    job: str = Field(min_length=1)
    use: str | None = Field(default=None, pattern=RECIPE_ID)


class Scope(_Strict):
    """What a recipe covers, in the owner's terms. Read by discovery, never by a run (§5.1; Decision 0105)."""

    covers: list[str] = Field(min_length=1)
    not_for: list[ScopeNotFor] = Field(default_factory=list)
    varies_by: list[str] = Field(default_factory=list)


class Retired(_Strict):
    """This recipe is retired: new work goes to ``replaced_by`` (§5.3; Decisions 0149, 0173). Pinned copies keep working."""

    replaced_by: str = Field(pattern=RECIPE_ID)


class Parent(_Strict):
    """The recipe this one was built from (§5.1; Decision 0103). No runtime effect."""

    id: str = Field(pattern=RECIPE_ID)
    version: int = Field(ge=1)


def role_listing(entry: Any) -> dict[str, Any]:
    """A ``project_inputs`` or ``project_outputs`` entry as listings show it: an intrinsic record's lists stay as they
    were before optional records (Decision 0205), bundles and renames, so ``optional``, ``requires``, ``bundle`` and
    ``renamed_from`` appear only when set."""
    out = entry.model_dump(mode="json", exclude_none=True, by_alias=True)
    for k in ("optional", "requires", "bundle", "renamed_from"):
        if not out.get(k):
            out.pop(k, None)
    return out


class ProjectInput(_Strict):
    """A project document the recipe would like, by role (§5.1; Decisions 0142, 0146, 0148).

    Steps reference it as ``project.<role>``. A run binds the role to a project
    document with the owner's confirmation; ``many`` roles take one or more.
    """

    role: str = Field(pattern=STEP_ID)
    description: str = Field(min_length=1)
    media_type: str | None = None
    required: bool = True
    many: bool = False
    #: An optional record (§5.1; Decision 0205): active only where the run's workstream selects it. Absent or false: intrinsic.
    optional: bool = False
    default: Literal["active", "inactive"] | None = None  # an optional record's recommendation to the Director, never applied
    default_reason: str | None = None  # why, in the owner's terms
    requires: list[str] = Field(default_factory=list)  # optional records this one is active only together with
    #: A bundle (§2, §5.1; Decisions 0207, 0210): a directory of files accepted together as one record, read at a version.
    bundle: bool = False
    file: str | None = None  # a bundle role only: one identified file of the bundle, relative to its directory
    #: The record formats this role reads (§5.1; Decision 0214 U1). Absent: a standing record's own output's format,
    #: else 1.
    formats: list[int] | None = None
    #: The role's earlier names (§5.1; Decision 0213 Q5): old pins, bindings and history resolve through them.
    renamed_from: list[str] = Field(default_factory=list)

    @field_validator("renamed_from", mode="before")
    @classmethod
    def _one_or_many(cls, v: Any) -> Any:
        return [v] if isinstance(v, str) else v

    def reads(self, own_format: int | None = None) -> list[int]:
        """The formats this role reads: as declared, else the standing record's own ``own_format``, else 1 (U1)."""
        if self.formats is not None:
            return list(self.formats)
        return [own_format or 1]


#: A process's continuity (§5.1; Decision 0195): its output is used and done, feeds other processes, or is a standing
#: body of work each run builds on. Absent means ``terminal``.
Continuity = Literal["terminal", "feeder", "continuing"]


class AcceptCheck(_Strict):
    """A blocking gate that must clear a deferred record's saved draft (§5.1; Decision 0238 Q1): a step and its gate by
    zero-based index, or by type when the step has exactly one gate of that type, as in §5.4."""

    step: str = Field(pattern=STEP_ID)
    gate: int | str


class Accept(_Strict):
    """When a record is ready to hand on (§5.1; Decisions 0230, 0233, 0238): the later top-level step that authorizes
    the checked version (``at``), the checks it needs, the owner's gate on ``at`` where the owner decides, and the set of
    outputs accepted together. Absent on an output: it is handed on when its producer passes, as before."""

    at: str = Field(pattern=STEP_ID)
    checks: list[AcceptCheck] = Field(default_factory=list)
    owner_gate: int | str | None = None
    together: str | None = Field(default=None, pattern=STEP_ID)


class ProjectOutput(_Strict):
    """A record the recipe hands on, by role (§5.1; Decisions 0195, 0196).

    ``from`` is ``steps.<id>.artifacts.<name>`` (a top-level step's published artifact) or ``steps.<id>.workspace``
    (a file a top-level workspace step commits, at ``path``). A *standing* role is one living document at a fixed
    path that every run updates; it is the default in a continuing recipe, and must also be read as a project input.
    """

    role: str = Field(pattern=STEP_ID)
    description: str = Field(min_length=1)
    media_type: str | None = None
    from_: str = Field(alias="from")
    path: str | None = None  # a workspace source's file, a template over paths.* and project.*
    standing: bool | None = None  # absent: true in a continuing recipe, else false
    concurrency: Literal["reconcile", "serialize", "append"] | None = None  # a standing role only; absent: reconcile
    optional: bool = False  # as a project input's; must agree with the project_inputs entry of the same role (§5.3)
    default: Literal["active", "inactive"] | None = None
    default_reason: str | None = None
    requires: list[str] = Field(default_factory=list)
    #: A bundle (§5.1; Decisions 0207, 0210): ``path`` is a directory a workspace step commits, accepted as one git tree;
    #: always standing and ``serialize``.
    bundle: bool = False
    #: The version of the record's format and meaning (§5.1; Decision 0213 Q4), raised by the author when a reader
    #: written for the old one could misread the new. Absent: 1.
    format: int | None = None
    renamed_from: list[str] = Field(default_factory=list)  # the role's earlier names, as a project input's
    #: Deferred acceptance (§5.1; Decisions 0230, 0238): the record is handed on only when ``accept.at`` authorizes the
    #: checked version; until then the producing run keeps a recoverable draft.
    accept: Accept | None = None
    #: A workspace record's other writers (Decision 0238 Q2): the steps, at any depth, that may change it after its
    #: producer and before its final checks.
    amend_by: list[str] = Field(default_factory=list)

    @field_validator("renamed_from", mode="before")
    @classmethod
    def _one_or_many(cls, v: Any) -> Any:
        return [v] if isinstance(v, str) else v

    @property
    def deferred(self) -> bool:
        return self.accept is not None

    @property
    def format_version(self) -> int:
        return self.format or 1


# --------------------------------------------------------------------------
# Bounded corrections (§5.4; Decisions 0227, 0228, 0231, 0235)
# --------------------------------------------------------------------------

#: What a correction rule counts: rounds of late review of one writer's submissions, completed failures of a named
#: gate, the owner's rejections per subject, and rejected example rows per subject and case.
CORRECTION_UNITS = ("review_round", "gate_failure", "owner_send_back", "rejected_case")
#: The outcome a source gate reports when it calls for correction, by gate type.
CORRECTION_OUTCOMES = {"findings": "blocking", "review": "blocking", "program_verdict": "defect", "human": "rejected",
                       "script": "failed", "schema": "failed"}


class CorrectionSubject(_Strict):
    """Whose work shares the limit: one step's body of work, or each item of a ``foreach`` group by its id."""

    step: str | None = Field(default=None, pattern=STEP_ID)
    group: str | None = Field(default=None, pattern=STEP_ID)


class CorrectionWhen(_Strict):
    """The outcome that calls for correction: a step's gate (by index, or by type when the step has one of it)."""

    step: str = Field(pattern=STEP_ID)
    gate: int | str
    outcome: Literal["blocking", "defect", "rejected", "failed"]


class CorrectionTo(_Strict):
    """Where the correction goes: an earlier top-level step, or a group's entry."""

    step: str | None = Field(default=None, pattern=STEP_ID)
    group_entry: str | None = Field(default=None, pattern=STEP_ID)


class CorrectionRoute(_Strict):
    when: CorrectionWhen
    to: list[CorrectionTo] = Field(min_length=1)


class CorrectionRows(_Strict):
    """For ``rejected_case``: the input of the approval whose rows are the cases, and the row fields naming the subject
    item and the case."""

    input: str = Field(min_length=1)
    subject_id: str = Field(min_length=1)
    case_id: str = Field(min_length=1)


class CorrectionWaive(_Strict):
    step: str = Field(pattern=STEP_ID)
    gate: int | str


class CorrectionChoice(_Strict):
    """One choice at the limit besides ``stop``: an extension by one of the listed quantities, a waiver of a named
    check, or a fresh allowance for the owner's new guidance (Decision 0235, item 3). Exactly one is given."""

    extend: list[int] | None = Field(default=None, min_length=1)
    waive: CorrectionWaive | None = None
    fresh_guidance: int | None = Field(default=None, ge=1)


class Correction(_Strict):
    id: str = Field(pattern=STEP_ID)
    subject: CorrectionSubject
    count: Literal["review_round", "gate_failure", "owner_send_back", "rejected_case"]
    limit: int = Field(ge=1)
    routes: list[CorrectionRoute] = Field(min_length=1)
    rows: CorrectionRows | None = None
    at_limit: list[Literal["stop"] | CorrectionChoice] = Field(min_length=1)


class Recipe(_Strict):
    id: str = Field(pattern=RECIPE_ID)
    version: int = Field(ge=1)
    format: str
    capabilities_vocab: str
    description: str | None = None
    scope: Scope | None = None
    parent: Parent | None = None  # null = built from scratch; absent = predates the field (see ``provenance``)
    retired: Retired | None = None  # new work goes to its replacement (§5.3)
    run_inputs: RunInputs | None = None
    defaults: Defaults = Field(default_factory=Defaults)
    complexity: Complexity | None = None
    sme: SmeRequirements | None = None
    project_inputs: list[ProjectInput] = Field(default_factory=list)
    continuity: Continuity | None = None  # absent: terminal (§5.1; Decision 0195)
    project_outputs: list[ProjectOutput] = Field(default_factory=list)
    steps: list[AnyStep] = Field(min_length=1)
    corrections: list[Correction] = Field(default_factory=list)  # bounded corrections (§5.4; Decision 0227)

    def role(self, name: str) -> ProjectInput | None:
        return next((r for r in self.project_inputs if r.role == name), None)

    @property
    def continuity_kind(self) -> Continuity:
        return self.continuity or "terminal"

    def is_standing(self, out: ProjectOutput) -> bool:
        """Whether a produced role is standing: as declared, else true exactly in a continuing recipe (Decision 0196, Q5)."""
        if out.bundle:  # a bundle is always standing (§5.1; the loader refuses standing: false)
            return True
        return out.standing if out.standing is not None else self.continuity_kind == "continuing"

    def standing_outputs(self) -> list[ProjectOutput]:
        return [o for o in self.project_outputs if self.is_standing(o)]

    @property
    def continuing(self) -> bool:
        """Whether runs build on a standing record (Decision 0205: continuity is derived): one is declared and, in a run's
        view of the recipe (``with_records``), active."""
        return bool(self.standing_outputs())

    def with_records(self, active: set[str]) -> "Recipe":
        """This recipe as one run sees it: only the ``project_outputs`` of its ``active`` records (§5.1; Decision 0205).
        An inactive record is owed by no one, so the handoff contract never sees it. ``project_inputs`` keep every role,
        so a reference to an inactive one stays valid and is simply unbound."""
        return self.model_copy(update={"project_outputs": [o for o in self.project_outputs if o.role in active]})

    def optional_roles(self) -> set[str]:
        """The records a workstream may leave inactive (§5.1; Decision 0205): every role marked optional, input or output."""
        return {r.role for r in self.project_inputs if r.optional} | {o.role for o in self.project_outputs if o.optional}

    def intrinsic_roles(self) -> set[str]:
        """The records every run of this recipe keeps active: every declared role not marked optional (Decision 0208, Q3)."""
        return ({r.role for r in self.project_inputs} | {o.role for o in self.project_outputs}) - self.optional_roles()

    def record_requires(self, role: str) -> list[str]:
        """The optional records ``role`` is active only together with (its input's and output's ``requires``, merged)."""
        out: list[str] = []
        for entry in [*(r for r in self.project_inputs if r.role == role), *(o for o in self.project_outputs if o.role == role)]:
            out += [x for x in entry.requires if x not in out]
        return out

    def output_concurrency(self, out: ProjectOutput) -> str:
        if out.bundle:  # one writer at a time (Decision 0210, Q3)
            return "serialize"
        return out.concurrency or "reconcile"

    def deferred_outputs(self) -> list[ProjectOutput]:
        """The records handed on only once accepted (§5.1; Decision 0230)."""
        return [o for o in self.project_outputs if o.accept is not None]

    def bundle_outputs(self) -> list[ProjectOutput]:
        return [o for o in self.project_outputs if o.bundle]

    @property
    def ref(self) -> str:
        return f"{self.id}@{self.version}"

    @property
    def provenance(self) -> Literal["parent", "scratch", "unrecorded"]:
        """Whether the recipe names a parent, was built from nothing (``parent: null``), or predates the field."""
        if "parent" not in self.model_fields_set:
            return "unrecorded"
        return "scratch" if self.parent is None else "parent"


# --------------------------------------------------------------------------
# Crosswalks: baton-crosswalk/1 (§11.3)
# --------------------------------------------------------------------------

CROSSWALK_FORMATS: tuple[str, ...] = ("baton-crosswalk/1",)


class CrosswalkMap(_Strict):
    """One rule: files matching ``match`` hold a step's artifact, output or gate evidence in the prior process."""

    match: str = Field(min_length=1)  # glob relative to the project root; each * / ** is a capture
    step: str = Field(pattern=r"^[a-z][a-z0-9-]*@[0-9]+/[a-z][a-z0-9_]*(?:/[a-z][a-z0-9_]*)?$")  # qualified step id (§5.8)
    artifact: str | None = None
    output: bool = False
    gate: int | None = Field(default=None, ge=0)
    work_item: str = Field(min_length=1)  # template over the captures, e.g. "{1}"
    item: str | None = None  # in a foreach group: the item's key in the prior process


class Crosswalk(_Strict):
    format: str
    id: str = Field(pattern=RECIPE_ID)
    prior_process: str = Field(min_length=1)
    description: str | None = None
    maps: list[CrosswalkMap] = Field(min_length=1)


# --------------------------------------------------------------------------
# Findings: the runtime-owned schema "baton:findings" (§9.2)
# --------------------------------------------------------------------------


class Finding(_Strict):
    id: str = Field(min_length=1)
    severity: Severity
    location: str = ""
    title: str = Field(min_length=1)
    detail: str = ""
    suggested_fix: str = ""
    #: Where a finding new to this review came from, required from its second round on (§9.2; Decision 0244).
    origin: Literal["revision", "new_information", "missed"] | None = None
    caused_by: str = ""  # revision: the earlier finding whose fix caused it
    answer: str = ""  # new_information: the owner's answer or decision, by its id
    shown_by: str = ""  # missed: where the previous version already showed it


class Coverage(_Strict):
    complete: bool
    notes: str = ""


class Findings(_Strict):
    findings: list[Finding]
    coverage: Coverage


# --------------------------------------------------------------------------
# Results: what a worker returns (§7.2, baton-packet/1)
# --------------------------------------------------------------------------


class ResultArtifact(_Strict):
    name: str = Field(min_length=1)
    path: str = Field(min_length=1)  # relative to the result directory


class ResultDisposition(_Strict):
    """A worker's claim about an earlier finding (§9.2, §18 #12): provisional until a review confirms it."""

    step: str = Field(min_length=1)  # the step (id or path) whose review recorded the finding
    finding: str = Field(min_length=1)
    disposition: Literal["fixed", "rejected"]
    evidence: str = ""


#: Word limits a worker is told (§7.2; Decision 0254). Baton refuses only a text over :func:`word_ceiling`, since a
#: refusal repeats the whole step.
SUMMARY_WORDS = 45
WHAT_WORDS = 25
WHY_WORDS = 40
POINT_WORDS = 15  # one pro or con, or why something is easy or hard to change
REASON_WORDS = 30  # why a guess is recommended, or what taking it gives up
MAX_POINTS = 3  # pros, or cons, of one option
MAX_DETERMINATIONS = 12


def word_ceiling(limit: int) -> int:
    """The most words Baton accepts where a worker is told ``limit``: half as many again (Decision 0254, item 13)."""
    return limit * 3 // 2


def _too_long(what: str, text: Any, limit: int) -> list[str]:
    n = len(str(text or "").split())
    return [f"{what} is {n} words; keep it to {limit}"] if n > word_ceiling(limit) else []


class ChangeLater(_Strict):
    """How hard something is to change later, and why, in the owner's terms."""

    how: Literal["easy", "costly", "hard"]
    why: str = Field(min_length=1)


class Determination(_Strict):
    """Something the worker worked out that shapes the project or a later question (§7.2; Decision 0254)."""

    id: str = Field(min_length=1)
    what: str = Field(min_length=1)
    why: str = Field(min_length=1)
    about: list[str] = Field(default_factory=list)  # empty: the whole goal or job
    change_later: ChangeLater | None = None


class QuestionOption(_Strict):
    id: str = Field(min_length=1)
    label: str = Field(min_length=1)
    means: str | None = None  # what choosing it leads to, in the owner's terms (Decision 0198, item 1)
    pros: list[str] | None = None  # short phrases (Decision 0254, item 8)
    cons: list[str] | None = None


class Question(_Strict):
    """One structured question for the owner (§7.2): material for the Director's conversation."""

    id: str = Field(min_length=1)
    ask: str = Field(min_length=1)
    why: str = ""
    brief: str | None = None  # the executive summary in the owner's terms (Decision 0198, item 1)
    best_guess: str | None = None
    options: list[QuestionOption] = Field(default_factory=list)
    multi_select: bool = False
    priority: Literal["needed", "helpful"] = "needed"
    # How far the answer reaches, and why the guess is recommended (Decision 0254)
    about: list[str] | None = None  # the pieces concerned; empty: the whole goal or job
    decides: Literal["first_version", "lasting"] | None = None
    change_later: ChangeLater | None = None
    settles: list[str] | None = None  # ids of determinations in the same result
    why_recommended: str | None = None
    gives_up: str | None = None  # with no options: what taking the guess would cost


def normalize_questions(raw: Any) -> list[dict[str, Any]]:
    """Normalize ``questions_for_human`` (§7.2): a bare string becomes ``{id: q<n>, ask, why: ""}``.

    Raises ``ValueError`` for an entry that is neither a string nor a valid question, or for
    duplicated ids. Also used to read questions recorded before Phase 17 (plain strings).
    """
    if raw is None:
        return []
    if not isinstance(raw, list):
        raise ValueError("questions_for_human must be a list")
    out: list[dict[str, Any]] = []
    for n, q in enumerate(raw, start=1):
        if isinstance(q, str):
            if not q.strip():
                raise ValueError(f"question {n} is an empty string")
            out.append({"id": f"q{n}", "ask": q, "why": "", "options": [], "multi_select": False, "priority": "needed"})
        elif isinstance(q, dict):
            out.append(Question.model_validate(q).model_dump(exclude_none=True))
        else:
            raise ValueError(f"question {n} is neither a string nor a question object")
    ids = [q["id"] for q in out]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        raise ValueError(f"question ids are not unique: {', '.join(dupes)}")
    for q in out:
        opt_ids = [o["id"] for o in q.get("options", [])]
        if len(set(opt_ids)) != len(opt_ids):
            raise ValueError(f"question {q['id']}: option ids are not unique")
    return out


#: The question format a packet asks for in its manifest's ``questions`` field (§7.1; Decision 0198, item 7).
LAYERED = "layered"


def layered_problems(questions: list[dict[str, Any]]) -> list[str]:
    """Where normalized questions miss what a ``layered`` packet asks for: a ``brief`` on each, ``means`` on each option."""
    out = []
    for q in questions:
        if not str(q.get("brief") or "").strip():
            out.append(f"questions_for_human {q['id']}: `brief` is required: what the answer decides, what each option "
                       "means in practice, what each costs, and which you recommend and why, in the owner's terms")
        missing = [o["id"] for o in q.get("options") or [] if not str(o.get("means") or "").strip()]
        if missing:
            out.append(f"questions_for_human {q['id']}: options {', '.join(missing)} need `means`: what choosing it leads to")
    return out


#: The format since Decision 0254: layered, plus each question's reach and each option's pros and cons.
INFORMED = "informed"


def name_the_recommended_option(questions: list[dict[str, Any]]) -> None:
    """Give a ``best_guess`` that names an option by its id, or in other capitals, the option's label: what was meant is
    plain, and refusing it would repeat the whole step."""
    for q in questions:
        guess = " ".join(str(q.get("best_guess") or "").split()).casefold()
        if guess and not q.get("multi_select"):
            hits = [o["label"] for o in q.get("options") or [] if guess in (o["id"].casefold(), " ".join(o["label"].split()).casefold())]
            if len(hits) == 1:
                q["best_guess"] = hits[0]


def informed_problems(questions: list[dict[str, Any]], determinations: list[dict[str, Any]], parts: list[str] | None = None) -> list[str]:
    """Where normalized questions miss what an ``informed`` packet asks for, beyond :func:`layered_problems`. ``parts``:
    the ids ``about`` must come from, for a completed result that proposes parts."""
    out = []
    known = {d["id"] for d in determinations}
    for q in questions:
        w = f"questions_for_human {q['id']}"
        for key, says in (("about", "the pieces it concerns, or [] for the whole goal or job"),
                          ("decides", "first_version, or lasting"), ("change_later", "{how: easy | costly | hard, why}")):
            if q.get(key) is None:
                out.append(f"{w}: `{key}` is required: {says}")
        out += _about_problems(w, q.get("about"), parts)
        out += _too_long(f"{w}: change_later.why", (q.get("change_later") or {}).get("why"), POINT_WORDS)
        for o in q.get("options") or []:
            for key in ("pros", "cons"):
                points = [str(x) for x in o.get(key) or [] if str(x).strip()]
                if not 1 <= len(points) <= MAX_POINTS:
                    out.append(f"{w}: option {o['id']} needs one to {MAX_POINTS} `{key}`, short phrases" + (' ("None found" is a valid con)' if key == "cons" else ""))
                for x in points:
                    out += _too_long(f"{w}: a `{key}` entry of option {o['id']}", x, POINT_WORDS)
        guess = str(q.get("best_guess") or "").strip()
        if guess and q.get("options") and not q.get("multi_select") and guess not in [o["label"] for o in q["options"]]:
            out.append(f"{w}: `best_guess` must be the label of one of its options, word for word")
        if guess and not str(q.get("why_recommended") or "").strip():
            out.append(f"{w}: `why_recommended` is required with a `best_guess`")
        if guess and not q.get("options") and not str(q.get("gives_up") or "").strip():
            out.append(f"{w}: `gives_up` is required with a `best_guess` that has no options: what taking it would cost the owner")
        for key in ("why_recommended", "gives_up"):
            out += _too_long(f"{w}: `{key}`", q.get(key), REASON_WORDS)
        strange = [i for i in q.get("settles") or [] if i not in known]
        if strange:
            out.append(f"{w}: `settles` names {', '.join(strange)}, not among this result's determinations")
        if q.get("settles") and not guess:
            out.append(f"{w}: a question that `settles` a determination gives it as its `best_guess`")
    return out


def _about_problems(where: str, about: Any, parts: list[str] | None) -> list[str]:
    strange = [a for a in about or [] if parts is not None and a not in parts]
    return [f"{where}: `about` names {', '.join(strange)}; use the ids of your parts ({', '.join(parts or [])}), or [] for the whole goal"] if strange else []


def determination_problems(summary: str | None, determinations: list[dict[str, Any]], parts: list[str] | None = None) -> list[str]:
    """Where a result's ``summary`` and ``determinations`` break their limits (§7.2)."""
    out = _too_long("summary", summary, SUMMARY_WORDS)
    ids = [d["id"] for d in determinations]
    dupes = sorted({i for i in ids if ids.count(i) > 1})
    if dupes:
        out.append(f"determinations: ids are not unique: {', '.join(dupes)}")
    if len(ids) > MAX_DETERMINATIONS:
        out.append(f"determinations: {len(ids)} given; keep the {MAX_DETERMINATIONS} that matter most to the owner")
    for d in determinations:
        w = f"determinations {d['id']}"
        out += _too_long(f"{w}: `what`", d["what"], WHAT_WORDS) + _too_long(f"{w}: `why`", d["why"], WHY_WORDS)
        out += _too_long(f"{w}: change_later.why", (d.get("change_later") or {}).get("why"), POINT_WORDS)
        out += _about_problems(w, d.get("about"), parts)
    return out


def recorded_questions(raw: Any) -> list[dict[str, Any]]:
    """Questions as recorded in an event, normalized; tolerant of anything malformed (never raises)."""
    try:
        return normalize_questions(raw)
    except (ValueError, TypeError):
        return [{"id": f"q{n}", "ask": str(q), "why": ""} for n, q in enumerate(raw or [], start=1)]


class RatingSignal(_Strict):
    """A worker's structured signal that a rating looks wrong (§7.2; Decision 0147 #3)."""

    axis: str = Field(min_length=1)
    suggested: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class UnchangedRecord(_Strict):
    """A producing step's declaration that it left a standing record as it was (§7.2; Decision 0196, Q3)."""

    role: str = Field(min_length=1)
    reason: str = Field(min_length=1)


class Result(_Strict):
    protocol: str
    packet_sha256: str
    status: Literal["completed", "blocked", "failed"]
    output: Any = None
    artifacts: list[ResultArtifact] = Field(default_factory=list)
    notes: str = ""
    questions_for_human: list[dict[str, Any]] = Field(default_factory=list)
    process_feedback: list[Any] = Field(default_factory=list)
    dispositions: list[ResultDisposition] = Field(default_factory=list)
    rating_signal: RatingSignal | None = None
    unchanged: list[UnchangedRecord] = Field(default_factory=list)  # standing records left as they were (§7.2)
    summary: str | None = None  # what was worked out, in brief, for the owner (Decision 0254)
    determinations: list[Determination] = Field(default_factory=list)

    @field_validator("questions_for_human", mode="before")
    @classmethod
    def _normalize_questions(cls, v: Any) -> list[dict[str, Any]]:
        return normalize_questions(v)


# --------------------------------------------------------------------------
# Worker profiles (§6.1) and routing preferences (§8.4)
# --------------------------------------------------------------------------


class ProfileAuth(_Strict):
    mode: Literal["api_key", "cli_login", "none"]
    env: dict[str, str] = Field(default_factory=dict)
    config_home: str | None = None


class ProfilePath(_Strict):
    search: list[str] = Field(default_factory=list)
    prepend: list[str] = Field(default_factory=list)


class ProfileArgs(_Strict):
    """Adapter args per workspace mode (§6.1). ``None`` keeps the adapter's built-in default for that mode."""

    write: list[str] | None = None
    read: list[str] | None = None
    none: list[str] | None = None


#: A canonical model identity (0075): ``<creator>/<name>``, lower case.
MODEL_ID = r"^[a-z0-9][a-z0-9._-]*/[a-z0-9][a-z0-9._:@+-]*$"


class WorkerProfile(_Strict):
    """One worker (§6.1). Identity and route are separate fields (Decision 0075):

    ``creator`` made the model (``different_vendor``); ``model_id`` is its
    canonical identity across routes (``different_model``; absent = unknown);
    ``provider`` is the access provider; ``model`` is the invocation
    identifier the adapter passes on; ``resource`` the machine resource.
    ``vendor`` is read as a legacy alias for ``creator``.
    """

    adapter: str
    creator: str
    model_id: str | None = Field(default=None, pattern=MODEL_ID)
    provider: str | None = None
    resource: str | None = None
    model: str | None = None
    person: str | None = None
    capabilities: list[str] = Field(default_factory=list)
    tier: Tier | None = None
    context_tokens: int | None = Field(default=None, ge=1)
    #: Price per million tokens (``input``, ``output``; ``free``) with its ``source`` and ``date`` (0115). A fact, never a capability.
    price: dict[str, Any] | None = None
    auth: ProfileAuth = Field(default_factory=lambda: ProfileAuth(mode="none"))
    env_mode: Literal["clean", "allowlist", "inherit"] | None = None
    env_allow: list[str] = Field(default_factory=list)
    env_deny: list[str] = Field(default_factory=list)
    executable: str | None = None
    path: ProfilePath | None = None
    args: ProfileArgs | None = None
    #: The owner's own level for this worker; it wins over the recipe's (Decision 0242, item 5). Setup never writes it.
    reasoning: ReasoningLevel | None = None
    isolation: Literal["none", "user", "container"] = "none"
    command: str | None = None  # for the `command` adapter
    #: Non-secret adapter options (e.g. ``base_url``, ``temperature`` for ``litellm_api``).
    options: dict[str, Any] = Field(default_factory=dict)
    #: Set only by ``baton workers setup`` (§6.4, 0079): ``by``, ``known_workers_sha256``,
    #: ``content_sha256``, ``availability``, ``verified``. Not part of the profile's hash.
    generated: dict[str, Any] | None = None
    #: Capability states recorded on this machine (0084), attached by ``Project.profiles``:
    #: capability -> ``CapabilityState``. Never read from or written to a profile file, never hashed.
    _capability_states: dict[str, Any] = PrivateAttr(default_factory=dict)
    #: When this route's exhausted quota resets (``quota.py``, 0114); attached by ``Project.profiles``, never stored in a profile.
    _quota_until: Any = PrivateAttr(default=None)
    #: When a route whose model was at capacity is tried again (``quota.py``, 0243); attached the same way.
    _busy_until: Any = PrivateAttr(default=None)
    #: True when the owner switched this route's resource off (``resources.yaml`` ``enabled: false``, 0113); attached by ``Project.profiles``.
    _switched_off: bool = PrivateAttr(default=False)
    #: True for Baton's built-in profile for a person (``Project.people_profiles``, Decision 0174); never in a file, never hashed.
    _builtin_person: bool = PrivateAttr(default=False)
    #: Capabilities Baton's API runner provides for this profile (``runner_tools.provided``): capability -> evidence.
    #: Facts about Baton's code, attached by ``Project.profiles``; never in a profile file, never hashed.
    _provided: dict[str, str] = PrivateAttr(default_factory=dict)
    #: How the runner searches for this profile: ``provider``, a declared search provider's name, or ``None``.
    _search_via: str | None = PrivateAttr(default=None)

    @model_validator(mode="before")
    @classmethod
    def _legacy_vendor(cls, data: Any) -> Any:
        """``vendor`` (the field before 0075) is ``creator``; both, differing, is an error."""
        if isinstance(data, dict) and "vendor" in data:
            data = dict(data)
            vendor = data.pop("vendor")
            if "creator" in data and data["creator"] != vendor:
                raise ValueError(f"vendor {vendor!r} and creator {data['creator']!r} differ; vendor is the old name for creator, give only creator")
            data.setdefault("creator", vendor)
        return data

    @model_validator(mode="after")
    def _model_id_matches_creator(self) -> "WorkerProfile":
        if self.model_id is not None and self.model_id.split("/", 1)[0] != self.creator.lower():
            raise ValueError(f"model_id {self.model_id!r} must start with its creator, {self.creator.lower()}/")
        return self

    @property
    def vendor(self) -> str:
        """The legacy name for ``creator``."""
        return self.creator

    def claims(self, capability: str) -> bool:
        """The profile has ``capability``: claimed in its file, or provided by Baton's runner.

        A ``litellm_api`` profile never has a tooling capability its runner does not
        provide, whatever its file claims: the runner writes nothing, runs no command
        and executes no code (change 2026-11-step-tool-harness, criterion 2).
        """
        if capability in self._provided:
            return True
        if self.adapter == "litellm_api" and capability in ("shell", "code_exec", "repo_workspace", "file_write", "web_access", "workspace_read"):
            return False
        return capability in self.capabilities

    def provided_by_runner(self, capability: str) -> bool:
        return capability in self._provided

    def capability_state(self, capability: str) -> str:
        """``likely`` (the default for a claimed capability), ``verified`` or ``absent`` (0084)."""
        st = self.capability_record(capability)
        return st.state if st is not None else "likely"

    def capability_record(self, capability: str) -> Any:
        """The recorded state; for a runner-provided capability with none recorded, ``verified`` on Baton's basis (0088)."""
        st = self._capability_states.get(capability)
        if st is None and capability in self._provided:
            from .capability_states import CapabilityState

            return CapabilityState(state="verified", by="baton_runner", evidence=self._provided[capability])
        return st

    def with_provided(self, provided: dict[str, str], search_via: str | None = None) -> "WorkerProfile":
        """A copy carrying the capabilities Baton's runner provides for it, and how it searches."""
        out = self._copy_private()
        out._provided = dict(provided)
        out._search_via = search_via if "web_access" in provided else None
        return out

    def search_via(self) -> str | None:
        return self._search_via

    def _copy_private(self) -> "WorkerProfile":
        out = self.model_copy()
        out._capability_states = dict(self._capability_states)
        out._quota_until = self._quota_until
        out._busy_until = self._busy_until
        out._switched_off = self._switched_off
        out._builtin_person = self._builtin_person
        out._provided = dict(self._provided)
        out._search_via = self._search_via
        return out

    def with_capability_states(self, states: dict[str, Any]) -> "WorkerProfile":
        """A copy carrying the recorded states of the capabilities it claims."""
        out = self._copy_private()
        out._capability_states = {c: s for c, s in states.items() if c in self.capabilities or c in self._provided}
        return out

    def with_quota(self, until: Any) -> "WorkerProfile":
        out = self._copy_private()
        out._quota_until = until
        return out

    def quota_until(self) -> Any:
        return self._quota_until

    def with_busy(self, until: Any) -> "WorkerProfile":
        out = self._copy_private()
        out._busy_until = until
        return out

    def busy_until(self) -> Any:
        return self._busy_until

    def with_switched_off(self, off: bool) -> "WorkerProfile":
        out = self._copy_private()
        out._switched_off = off
        return out

    def switched_off(self) -> bool:
        return self._switched_off

    def as_builtin_person(self) -> "WorkerProfile":
        out = self._copy_private()
        out._builtin_person = True
        return out

    def builtin_person(self) -> bool:
        """Baton's own profile for a person: it does only the steps for a person (Decision 0174)."""
        return self._builtin_person

    def canonical_model(self) -> str | None:
        """The canonical model identity: ``model_id``; for a ``manual`` profile, ``human/<person>`` (0075)."""
        if self.model_id is not None:
            return self.model_id
        if self.adapter == "manual" and self.person:
            return f"{self.creator.lower()}/{self.person.lower()}"
        return None


class PreferOrder(_Strict):
    by_step: dict[str, list[str]] = Field(default_factory=dict)
    by_capability: dict[str, list[str]] = Field(default_factory=dict)


class AssessmentSettings(_Strict):
    """Trial routing and shadow attempts (§6.4, §8.4; Decisions 0176, 0179, 0182): machine-level only, both off by default."""

    trials: bool = False
    shadows: bool = False
    #: US dollars a day that trials and shadows may reserve (0179, item 4). 0: free models only (0182, item 4).
    daily_limit_usd: float = Field(default=0.0, ge=0)
    #: Proven at a tier after this many passes with no failure in the last ``window`` (0176, item 5).
    proven_after: int = Field(default=5, ge=1)
    #: Put back after this many failures in the last ``window`` (0176, item 5; 0182, item 2).
    put_back_after: int = Field(default=2, ge=1)
    window: int = Field(default=5, ge=1)


class SelfImprovementSettings(_Strict):
    """The off-baseline detector (§12.4; change 2026-11-self-improvement, D5): machine-level only."""

    #: A measure above ``factor`` times its baseline median opens a case.
    factor: float = Field(default=2.0, gt=1)
    #: A baseline median is compared only with at least this many samples.
    min_samples: int = Field(default=3, ge=1)


class Preferences(_Strict):
    """``.baton/preferences.yaml``: reorder or exclude eligible profiles; never add one (§8.4)."""

    prefer: PreferOrder = Field(default_factory=PreferOrder)
    exclude: list[str] = Field(default_factory=list)
    #: Rank the rest of the eligible set by cost (0115): an included subscription, free, priced cheapest first, unpriced.
    #: The default since Decision 0181; ``false`` keeps the most-verified-first order. Never makes an ineligible profile eligible.
    cheapest_first: bool = True
    #: Trials and shadow attempts: read from the machine's file only (a project's is ignored), §6.4.
    assessment: AssessmentSettings = Field(default_factory=AssessmentSettings)
    #: The off-baseline detector's thresholds: read from the machine's file only, like ``assessment``.
    self_improvement: SelfImprovementSettings = Field(default_factory=SelfImprovementSettings)
    #: Names the machine-level file excludes (0124); set by the merge, never read from a file, so a reason can say which level excluded.
    _machine_exclude: set[str] = PrivateAttr(default_factory=set)

    def excluded_by_machine(self, name: str) -> bool:
        return name in self._machine_exclude


# --------------------------------------------------------------------------
# Plan: the structured per-level step and gate table (§5.3, §15.3)
# --------------------------------------------------------------------------


class PlanGate(BaseModel):
    type: str
    blocking: bool
    included: bool
    implicit: bool = False
    note: str = ""


class PlanStep(BaseModel):
    path: str
    title: str
    kind: Literal["step", "group"]
    depth: int
    included: bool
    reason: str = ""  # why skipped
    requires: Requires | None = None
    program: str | None = None  # a program step: the program that does it (§5.9)
    workspace: str = "none"
    gates: list[PlanGate] = Field(default_factory=list)
    group: dict[str, Any] | None = None  # foreach / repeat details for groups
    only_if: str | None = None  # runs only when this owner's answer holds (Decision 0201)


class PlanLevel(BaseModel):
    level: str | None  # None when the recipe declares no complexity scale, or declares axes
    steps: list[PlanStep]
    ratings: dict[str, str] | None = None  # the combination shown, for a recipe with axes


class PlanAxisValue(BaseModel):
    value: str
    adds: list[str] = Field(default_factory=list)  # steps and gates this rating adds


class PlanAxis(BaseModel):
    name: str
    scale: list[str]
    confirm_lowest: bool = False
    values: list[PlanAxisValue] = Field(default_factory=list)


class Plan(BaseModel):
    recipe: str
    format: str
    capabilities_vocab: str
    recipe_sha256: str
    description: str | None = None
    levels: list[PlanLevel]
    axes: list[PlanAxis] | None = None  # a recipe with axes, shown per axis (no combination given)
    warnings: list[Issue] = Field(default_factory=list)
    corrections: list[dict[str, Any]] = Field(default_factory=list)  # each rule as the loader resolved it (§5.4)
    acceptance: list[dict[str, Any]] = Field(default_factory=list)  # each deferred record as the loader resolved it (§5.1)


# --------------------------------------------------------------------------
# Events: baton-events/1 (§8.2). One envelope for run and project logs.
# --------------------------------------------------------------------------

# Format versions live in versions.FAMILIES (§14.2).

#: Every event type, by area (§8.2). The single list.
EVENT_TYPES_BY_AREA: dict[str, tuple[str, ...]] = {
    "run": ("run_started", "run_completed", "run_abandoned"),
    "leases": ("lease_claimed", "lease_renewed", "lease_taken_over", "lease_released"),
    "steps": (
        "step_ready", "dispatch_queued", "dispatch_dequeued", "worker_selected", "packet_built", "dispatched", "step_running",
        "result_submitted", "verification_started", "result_rejected", "gate_passed",
        "gate_failed", "human_gate_opened", "step_passed", "step_escalated", "step_abandoned",
        "step_timed_out", "attempt_orphaned", "attempt_revoked", "failure_classified", "deadline_extended",
    ),
    "tailoring": ("complexity_set", "step_skipped", "step_unskipped", "retriage_requested", "retriage_applied", "rating_signal_recorded"),
    "waits": ("wait_started", "wait_met", "wait_expired"),
    "groups": ("group_expanded", "iteration_started", "iteration_limit_reached"),
    "corrections": ("step_revised", "step_stale", "correction_authorized", "correction_evidence", "correction_held", "correction_applied"),
    "reviews": ("findings_recorded", "finding_dispositioned", "review_restarted", "gate_waived", "protected_path_modified",
                "files_locked", "locked_path_modified", "bundle_path_modified", "record_format_older",
                "verdict_recorded", "verdict_resolved"),
    "human": ("human_decision", "human_revision_ingested"),
    "project_documents": ("project_input_bound",),
    "deliverables": ("artifact_published", "drift_detected", "output_unchanged", "output_held", "role_lease_acquired", "role_lease_released",
                     "waiting_on_lease", "bundle_established", "bundle_accepted", "bundle_recovered",
                     "grant_revoked", "record_candidate", "records_accepted", "acceptance_held", "draft_protected", "draft_released"),
    "assessment": ("trial_failed", "model_standing_changed", "shadow_dispatched", "shadow_result"),
    "adoption": ("situation_detected", "research_recorded", "step_imported", "baseline_established"),
    "framing": ("framing_selected", "framing_started_later", "process_plan_proposed"),
    "experts": ("sme_requested", "sme_answered", "sme_promoted"),
    "machinery": (
        "completion_hook_fired", "completion_hook_failed", "checkpoint_committed",
        "permission_used", "permission_requested", "migrated",
    ),
    "project_log": (
        "platform_fact_recorded", "platform_incident_opened", "platform_incident_resolved",
        "process_feedback", "step_skip_recorded", "note_recorded", "backlog_held", "backlog_written", "capability_observed", "document_attested",
        "policy_changed", "workstream_set", "bundle_handed_over", "recovery_disposed", "recipe_adopted",
    ),
}
EVENT_TYPES: frozenset[str] = frozenset(t for ts in EVENT_TYPES_BY_AREA.values() for t in ts)
#: Types a run log may hold: everything except project-log records.
RUN_EVENT_TYPES: frozenset[str] = EVENT_TYPES - frozenset(EVENT_TYPES_BY_AREA["project_log"])
#: Types the project log may hold: its own records, expert consultations outside
#: a run, machinery, and owner decisions on project actions (an ``ask`` permission, §13.7).
PROJECT_EVENT_TYPES: frozenset[str] = frozenset(
    EVENT_TYPES_BY_AREA["project_log"] + EVENT_TYPES_BY_AREA["experts"] + EVENT_TYPES_BY_AREA["machinery"] + ("human_decision",)
)

ACTOR = r"^(runtime|human|worker|director)(:[^\s]+)?$"
SHA256_HEX = r"^[0-9a-f]{64}$"


class Event(_Strict):
    """One line of an event log.

    ``sha256`` is the SHA-256 of the event's canonical JSON *without* the
    ``sha256`` key (sorted keys, no whitespace, UTF-8). ``prev_sha256`` is
    the previous event's ``sha256`` (``null`` on the first event). Together
    they make any edit, deletion, insertion or reordering detectable,
    including an edit to the last event.
    """

    format: str
    seq: int = Field(ge=1)
    ts: str
    run_id: str | None  # None in the project log
    step_path: str | None = None
    attempt: int | None = Field(default=None, ge=1)
    type: str
    actor: str = Field(pattern=ACTOR)
    data: dict[str, Any] = Field(default_factory=dict)
    prev_sha256: str | None = Field(default=None, pattern=SHA256_HEX)
    sha256: str = Field(pattern=SHA256_HEX)


class StepStatus(BaseModel):
    state: str
    attempt: int
    last_seq: int


class RunStatus(BaseModel):
    """Process state of one run, derived from its events (§8.3).

    Only steps that have had events are listed; any other step of the recipe
    is ``blocked_on_deps``.
    """

    run_id: str
    state: str
    last_seq: int
    last_sha256: str | None
    steps: dict[str, StepStatus]


# --------------------------------------------------------------------------
# Project configuration: .baton/project.yaml (§4.3, §10.4). Non-secret; the
# loader rejects any ``secret:`` reference (§15.2). Later layers add their
# keys here (hooks, permissions, limits, sme, effort bands).
# --------------------------------------------------------------------------


class LeaseConfig(_Strict):
    minutes: int = Field(default=60, ge=1)  # §18 #5: 1 h, renewed on activity


class CheckpointConfig(_Strict):
    commit: bool = True  # §18 #6: on, to the current branch


class LfsConfig(_Strict):
    threshold_mb: float = Field(default=5, gt=0)  # §18 #7: optional, 5 MB


EFFORTS: tuple[str, ...] = ("S", "M", "L")


def duration_seconds(value: str | int | float) -> float:
    """``"45m"``, ``"2h"``, ``"90s"``, ``"14d"`` or a bare number of seconds."""
    if isinstance(value, (int, float)):
        return float(value)
    import re

    m = re.match(r"^\s*(\d+(?:\.\d+)?)\s*(s|m|h|d)?\s*$", value)
    if not m:
        raise ValueError(f"not a duration: {value!r} (use e.g. 90s, 45m, 2h, 14d)")
    return float(m.group(1)) * {"s": 1, "m": 60, "h": 3600, "d": 86400, None: 1}[m.group(2)]


class EffortConfig(_Strict):
    """Effort bands (§8.7; §18 #9): the time a worker gets per declared effort."""

    bands: dict[Literal["S", "M", "L"], str | float] = Field(default_factory=dict, validate_default=True)
    extend_once: bool = True
    default: Literal["S", "M", "L"] = "M"  # steps that declare no effort

    @field_validator("bands")
    @classmethod
    def _bands(cls, v: dict[str, str | float]) -> dict[str, str | float]:
        out: dict[str, str | float] = {"S": "45m", "M": "2h", "L": "4h", **v}
        for k, d in out.items():
            if duration_seconds(d) <= 0:
                raise ValueError(f"effort band {k} must be positive")
        return out

    def seconds(self, effort: str) -> float:
        return duration_seconds(self.bands[effort])  # type: ignore[index]


class HooksConfig(_Strict):
    """Completion hooks (§8.7). Shell command lines; empty means not configured."""

    on_complete: str = ""
    on_needs_human: str = ""
    on_platform_failure: str = ""


class WaitsConfig(_Strict):
    """Waiting steps (§8.7; Decision 0165, item 5): the longest any step may wait in this project."""

    max: str | float = "30d"

    @field_validator("max")
    @classmethod
    def _max(cls, v: str | float) -> str | float:
        if duration_seconds(v) <= 0:
            raise ValueError("waits.max must be a positive duration")
        return v

    def max_seconds(self) -> float:
        return duration_seconds(self.max)


class LimitsConfig(_Strict):
    active_runs: int | None = Field(default=None, ge=1)  # §8.9: `start` refuses beyond this many active runs


Rule = Literal["allow", "ask", "deny"]

#: Paths a "docs only" change may touch (§13.7). ``.baton/project/**`` holds project
#: checkpoints' records, which a push of only Baton's own records also carries.
DEFAULT_DOCS_ONLY_GLOBS: tuple[str, ...] = (
    "docs/**", "**/*.md", ".baton/runs/**", ".baton/project/**", ".baton/platform/**", ".baton/process/**",
)


class PushRules(_Strict):
    """``permissions.push`` (§13.7): one rule per kind of change being pushed."""

    docs_only: Rule = "allow"        # every changed path matches docs_only_globs
    after_verified: Rule = "allow"   # every other commit is a checkpoint or a passed step's commit_sha
    other: Rule = "ask"


class PermissionsConfig(_Strict):
    """Action permissions (§13.7): what the runtime and the Director may do to the repo and its remotes."""

    push: PushRules = Field(default_factory=PushRules)
    tag: Rule = "ask"
    force_push: Rule = "deny"
    merge: Rule = "deny"
    deploy: Rule = "deny"


class GoverningRecipe(_Strict):
    """``policy.governing`` (§13.7; Decision 0143): the recipe that governs a kind of work, as advice."""

    work: str = Field(min_length=1)       # a plain description, e.g. "software development"
    recipe: str = Field(pattern=RECIPE_ID)


class PeopleConfig(_Strict):
    """``project.yaml`` ``policy.people`` (§13.7; Decision 0174): who does a run's person steps.

    ``person_steps`` is ``owner`` (the person who starts the run, Decision 0161 item 6) or the
    name of the person the owner named; that person does person steps only, never owner decisions."""

    person_steps: str

    @field_validator("person_steps")
    @classmethod
    def _person(cls, v: str) -> str:
        v = " ".join(v.split())
        if not v or not person_slug(v):
            raise ValueError("person_steps is owner or a person's name")
        return v


def person_slug(name: str) -> str:
    """A person's name as a profile's ``person`` (``human/<slug>``): lower case, words joined by ``-``."""
    import re

    return "-".join(re.findall(r"[a-z0-9]+", name.lower()))


class PolicyConfig(_Strict):
    """``project.yaml`` ``policy`` (§13.7; Decisions 0143, 0151): rules every run follows.

    ``floors`` maps a recipe id (or ``"*"``, every recipe) to the lowest rating allowed per
    axis; ``governing`` names the recipe for a kind of work. Release authority is
    ``permissions`` (0151). Changes are recorded (``policy set``); a hand edit waits for
    the owner's confirmation."""

    floors: dict[str, dict[str, str]] = Field(default_factory=dict)
    governing: list[GoverningRecipe] = Field(default_factory=list)
    people: PeopleConfig | None = None

    @field_validator("floors")
    @classmethod
    def _floors(cls, v: dict[str, dict[str, str]]) -> dict[str, dict[str, str]]:
        import re

        for recipe, axes in v.items():
            if recipe != "*" and not re.match(RECIPE_ID, recipe):
                raise ValueError(f"floor recipe {recipe!r} is not a recipe id (or \"*\" for every recipe)")
            for axis in axes:
                if not re.match(STEP_ID, axis):
                    raise ValueError(f"floor axis {axis!r} of {recipe} is not an axis name")
        return v

    @field_validator("governing")
    @classmethod
    def _governing(cls, v: list[GoverningRecipe]) -> list[GoverningRecipe]:
        seen: set[str] = set()
        for g in v:
            key = " ".join(g.work.lower().split())
            if key in seen:
                raise ValueError(f"the kind of work {g.work!r} is listed twice")
            seen.add(key)
        return v


class SmeSubjectConfig(_Strict):
    """``project.yaml`` ``sme.<subject>`` (§12.1): profiles tried first for this subject."""

    preferred_profiles: list[str] = Field(default_factory=list)


#: A workstream's id: lower-case words joined by ``_`` or ``-``. An implicit workstream's id starts with ``~`` and is never
#: written in project.yaml (Decision 0208, Q2).
WORKSTREAM_ID = r"^[a-z][a-z0-9_-]*$"


class WorkstreamBind(_Strict):
    """A workstream's standing binding of one input role (§8.6; Decision 0208, Q5): project documents, or another
    workstream's output (``from: <workstream>.<role>``), bound at each run's start."""

    documents: list[str] | None = Field(default=None, min_length=1)
    from_: str | None = Field(default=None, alias="from", pattern=r"^[a-z][a-z0-9_-]*\.[a-z][a-z0-9_]*$")

    @model_validator(mode="after")
    def _one(self) -> "WorkstreamBind":
        if (self.documents is None) == (self.from_ is None):
            raise ValueError("a binding names documents or from, not both")
        return self


class WorkstreamConfig(_Strict):
    """One body of work (§4.3; Decisions 0204, 0205, 0208): the recipe it uses, the optional records it keeps, its
    standing bindings and the paths its standing records live under. Changed only by a recorded owner decision."""

    name: str = Field(min_length=1)  # the owner's own term, used by the Director
    recipe: str = Field(pattern=r"^[a-z][a-z0-9-]*(@[1-9][0-9]*)?$")  # an id (the newest vendored) or an approved id@version
    records: list[str] = Field(default_factory=list)  # the optional records it keeps
    bind: dict[str, WorkstreamBind] = Field(default_factory=dict)
    paths: dict[str, str] = Field(default_factory=dict)  # overlays paths.* for its runs


class ProjectConfig(_Strict):
    paths: dict[str, str] = Field(default_factory=dict)
    project: dict[str, Any] = Field(default_factory=dict)
    run_slug: str = "{{ run.inputs.title | slugify }}"
    leases: LeaseConfig = Field(default_factory=LeaseConfig)
    checkpoints: CheckpointConfig = Field(default_factory=CheckpointConfig)
    lfs: LfsConfig = Field(default_factory=LfsConfig)
    contacts: dict[str, str] = Field(default_factory=dict)
    effort: EffortConfig = Field(default_factory=EffortConfig)
    hooks: HooksConfig = Field(default_factory=HooksConfig)
    limits: LimitsConfig = Field(default_factory=LimitsConfig)
    waits: WaitsConfig = Field(default_factory=WaitsConfig)
    sme: dict[Literal["project", "platform", "process", "spec"], SmeSubjectConfig] = Field(default_factory=dict)
    permissions: PermissionsConfig = Field(default_factory=PermissionsConfig)
    policy: PolicyConfig = Field(default_factory=PolicyConfig)
    workstreams: dict[Annotated[str, StringConstraints(pattern=WORKSTREAM_ID)], WorkstreamConfig] = Field(default_factory=dict)
    docs_only_globs: list[str] = Field(default_factory=lambda: list(DEFAULT_DOCS_ONLY_GLOBS))
