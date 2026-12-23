"""Record acceptance (change 2026-12-record-acceptance; Decisions 0230, 0233, 0238): a record handed on only once the
checked version is accepted."""

from __future__ import annotations

import copy
import json
from pathlib import Path
from typing import Any, Callable

import pytest
import yaml

from baton.recipe import RecipeError, build_plan, load_recipe, render_plan

_SCHEMA = "https://json-schema.org/draft/2020-12/schema"
_LEVELS = ["minor", "major"]
_SCHEMAS = {
    "obj.json": {"type": "object"},
    "triage.json": {"type": "object", "required": ["level"], "properties": {"level": {"enum": _LEVELS}}},
    "package.json": {"type": "object", "required": ["programs"], "properties": {"programs": {"type": "array", "items": {"type": "object", "properties": {"id": {"type": "string"}}}}}},
}
FINDINGS = {"type": "findings", "block_on": ["critical", "high"]}
WS = {"workspace": "write", "requires": {"capabilities": ["structured_output", "repo_workspace"]}}
ACCEPT = {"at": "accept", "checks": [{"step": "inspect", "gate": 0}], "owner_gate": "human", "together": "draft"}


def builder_steps() -> list[dict]:
    """triage -> generate -> examples [major] -> build_programs (foreach implement) -> inspect -> accept; notes aside."""
    return [
        {"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
        {"id": "generate", "depends_on": ["triage"], "output_schema": "schemas/package.json", **WS},
        {"id": "examples", "depends_on": ["generate"], "applies_to": ["major"], **WS},
        {"id": "build_programs", "depends_on": ["examples"], "foreach": "steps.generate.output.programs", "steps": [
            {"id": "implement", "inputs": [{"name": "program", "from": "item", "required": True}], **WS}]},
        {"id": "inspect", "depends_on": ["build_programs"], "output_schema": "baton:findings",
         "inputs": [{"name": "package", "from": "candidate.package", "required": True},
                    {"name": "ledger", "from": "candidate.ledger", "required": True}],
         "gates": [FINDINGS, {**FINDINGS, "advisory": True}]},
        {"id": "accept", "depends_on": ["inspect"], "gates": [{"type": "human", "prompt": "Use this process?"}]},
        {"id": "notes", "depends_on": ["triage"], "artifacts": [{"name": "log", "publish": {"to": "notes/{{ run.id }}.md"}}]},
    ]


def builder_records() -> tuple[list[dict], list[dict]]:
    inputs = [{"role": "package", "description": "The recipe folder", "bundle": True, "required": False},
              {"role": "ledger", "description": "The requirements ledger", "required": False}]
    outputs = [
        {"role": "package", "description": "The recipe folder", "from": "steps.generate.workspace", "path": "{{ paths.draft }}",
         "bundle": True, "amend_by": ["examples", "implement"], "accept": copy.deepcopy(ACCEPT)},
        {"role": "ledger", "description": "The requirements ledger", "from": "steps.generate.workspace",
         "path": "{{ paths.draft }}.ledger.json", "standing": True, "accept": copy.deepcopy(ACCEPT)},
    ]
    return inputs, outputs


def write_builder(root: Path, change: Callable[[dict], None] | None = None) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    (root / "prompts").mkdir(exist_ok=True)
    (root / "schemas").mkdir(exist_ok=True)
    for name, schema in _SCHEMAS.items():
        (root / "schemas" / name).write_text(json.dumps({"$schema": _SCHEMA, **schema}), encoding="utf-8")
    inputs, outputs = builder_records()
    doc: dict[str, Any] = {"id": "builder", "version": 1, "format": "baton-recipe/1", "capabilities_vocab": "baton-capabilities/1",
                           "complexity": {"levels": _LEVELS, "triage_step": "triage"}, "steps": builder_steps(),
                           "project_inputs": inputs, "project_outputs": outputs}
    if change is not None:
        change(doc)

    def fill(nodes: list[dict]) -> None:
        for s in nodes:
            if "steps" in s:
                fill(s["steps"])
                continue
            s.setdefault("requires", {"capabilities": ["structured_output"]})
            s.setdefault("prompt", f"prompts/{s['id']}.md")
            s.setdefault("output_schema", "schemas/obj.json")
            (root / s["prompt"]).write_text(f"Do the {s['id']} step.\n", encoding="utf-8")

    fill(doc["steps"])
    (root / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    return root


def _step(doc: dict, sid: str) -> dict:
    def walk(nodes: list[dict]) -> dict | None:
        for n in nodes:
            if n["id"] == sid:
                return n
            if "steps" in n and (hit := walk(n["steps"])) is not None:
                return hit
        return None

    found = walk(doc["steps"])
    assert found is not None, sid
    return found


def _out(i: int, **kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        for k, v in kv.items():
            if v is None:
                doc["project_outputs"][i].pop(k, None)
            else:
                doc["project_outputs"][i][k] = v
    return change


def _acc(i: int, **kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        for k, v in kv.items():
            if v is None:
                doc["project_outputs"][i]["accept"].pop(k, None)
            else:
                doc["project_outputs"][i]["accept"][k] = v
    return change


def _both(**kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        _acc(0, **kv)(doc)
        _acc(1, **kv)(doc)
    return change


def _set_step(sid: str, **kv: Any) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        s = _step(doc, sid)
        for k, v in kv.items():
            if v is None:
                s.pop(k, None)
            else:
                s[k] = v
    return change


def _all(*changes: Callable[[dict], None]) -> Callable[[dict], None]:
    def change(doc: dict) -> None:
        for c in changes:
            c(doc)
    return change


def _no_candidate_inputs(sid: str = "inspect", keep: list[dict] | None = None) -> Callable[[dict], None]:
    return _set_step(sid, inputs=keep or [])


# ---------------------------------------------------------------------------
# Slice 1: declare and validate the acceptance point (criteria 1 and 7)
# ---------------------------------------------------------------------------


@pytest.mark.not_slow("loads a recipe in process")
def test_the_builder_declaration_loads_and_plan_shows_where_each_record_is_accepted(tmp_path):
    loaded = load_recipe(write_builder(tmp_path / "r"))
    r = loaded.recipe
    assert [o.role for o in r.deferred_outputs()] == ["package", "ledger"]
    plan = build_plan(loaded)
    pkg, ledger = plan.acceptance
    assert pkg == {"role": "package", "producer": "generate", "amend_by": ["examples", "implement"],
                   "checks": [{"step": "inspect", "gate": 0, "gate_type": "findings"}], "at": "accept", "owner_gate": 0,
                   "together": "draft", "members": ["package", "ledger"], "bundle": True, "text": pkg["text"]}
    assert ledger["members"] == ["package", "ledger"] and ledger["amend_by"] == []
    text = render_plan(plan)
    assert "Handed on once accepted:" in text
    assert ("  package: written by generate, then examples, implement; checked by inspect gate 0 (findings); handed on at accept "
            "with the owner's approval (gate 0), together with ledger") in text


@pytest.mark.not_slow("loads a recipe in process")
def test_an_automatic_handoff_ends_at_its_inspector(tmp_path):
    """No owner gate: the record is accepted once its checks clear, on the inspecting step itself."""
    change = _both(at="inspect", owner_gate=None)
    plan = build_plan(load_recipe(write_builder(tmp_path / "r", change)))
    assert plan.acceptance[0]["at"] == "inspect" and plan.acceptance[0]["owner_gate"] is None
    assert plan.acceptance[0]["text"].endswith("handed on at inspect once its checks pass, together with ledger")


@pytest.mark.not_slow("loads a recipe in process")
def test_a_recipe_without_accept_is_unchanged(tmp_path):
    def immediate(doc: dict) -> None:
        for o in doc["project_outputs"]:
            o.pop("accept"), o.pop("amend_by", None)
        for s in ("inspect",):
            _step(doc, s)["inputs"] = []
    loaded = load_recipe(write_builder(tmp_path / "r", immediate))
    assert loaded.recipe.deferred_outputs() == [] and build_plan(loaded).acceptance == []
    assert "Handed on once accepted:" not in render_plan(build_plan(loaded))


def _drop_owner(doc: dict) -> None:
    _step(doc, "accept")["gates"] = [{"type": "human", "prompt": "Use?", "advisory": True}]


@pytest.mark.parametrize("change, code", [
    # references
    (_both(at="nowhere"), "acceptance.unknown_step"),
    (_both(at="build_programs"), "acceptance.at_not_top_step"),
    (_both(at="implement"), "acceptance.at_not_top_step"),
    (_both(at="generate"), "acceptance.order"),  # not after the producer
    (_both(checks=[{"step": "nowhere", "gate": 0}]), "acceptance.unknown_step"),
    (_both(checks=[{"step": "inspect", "gate": 7}]), "acceptance.unknown_gate"),
    (_both(checks=[{"step": "inspect", "gate": "findings"}]), "acceptance.ambiguous_gate"),  # two findings gates
    (_both(checks=[{"step": "inspect", "gate": 1}]), "acceptance.check_advisory"),
    (_both(owner_gate=3), "acceptance.unknown_gate"),
    (_drop_owner, "acceptance.owner_gate_not_human"),
    (_all(_set_step("accept", gates=[{"type": "schema"}]), _both(owner_gate=0)), "acceptance.owner_gate_not_human"),
    (_both(checks=[], owner_gate=None), "acceptance.nothing_checks"),
    # order: producer, amending writers, final checks, authorization
    (_out(0, amend_by=["examples", "examples"]), "acceptance.amend_duplicate"),
    (_out(0, amend_by=["generate"]), "acceptance.amend_duplicate"),
    (_out(0, amend_by=["ghost"]), "acceptance.unknown_step"),
    (_out(0, amend_by=["notes"]), "acceptance.amend_not_writer"),
    (_all(_set_step("notes", **WS), _out(0, amend_by=["notes"])), "acceptance.order"),  # not after generate
    (_all(_set_step("inspect", depends_on=["examples"]), _set_step("build_programs", depends_on=["examples"])), "acceptance.order"),
    (_all(_set_step("inspect", depends_on=["build_programs"]), _set_step("accept", depends_on=["build_programs"])), "acceptance.order"),
    (_out(0, accept=None), "acceptance.amend_without_accept"),
    (_out(1, amend_by=["examples"]), None),  # a workspace record may name writers
    # the final check reads the saved draft
    (_no_candidate_inputs(), "acceptance.check_not_on_candidate"),
    (_no_candidate_inputs(keep=[{"name": "package", "from": "project.package", "required": True},
                                {"name": "ledger", "from": "candidate.ledger", "required": True}]), "acceptance.check_not_on_candidate"),
    (_no_candidate_inputs(keep=[{"name": "package", "from": "candidate.package", "required": False},
                                {"name": "ledger", "from": "candidate.ledger", "required": True}]), "acceptance.check_not_on_candidate"),
    (_set_step("build_programs", steps=[{"id": "implement", "inputs": [{"name": "program", "from": "item", "required": True},
                                                                       {"name": "pkg", "from": "candidate.package", "required": True}], **WS}]),
     "acceptance.candidate_too_early"),
    (_set_step("notes", inputs=[{"name": "p", "from": "candidate.ledger", "required": True}]), "acceptance.candidate_too_early"),
    (_set_step("notes", inputs=[{"name": "p", "from": "candidate.notes", "required": True}]), "ref.unknown_candidate"),
    # coverage across ratings, owner's answers, missing records and waits
    (_set_step("inspect", applies_to=["major"]), "acceptance.coverage"),  # generate writes at minor too
    (_set_step("accept", applies_to=["major"]), "acceptance.coverage"),
    (_set_step("inspect", gates=[{**FINDINGS, "applies_to": ["major"]}, {**FINDINGS, "advisory": True}]), "acceptance.coverage"),
    (_set_step("inspect", when_unbound=["ledger"]), "acceptance.coverage"),
    # sets accepted together
    (_acc(1, at="inspect", owner_gate=None), "acceptance.together_mismatch"),
    # paths
    (_out(1, path="notes/x.md"), None),
    (_out(1, path="{{ paths.draft }}/ledger.json"), None),  # inside the bundle, but both are deferred
])
@pytest.mark.not_slow("loads a recipe in process")
def test_a_declaration_that_cannot_be_enforced_is_refused_at_load(tmp_path, change, code):
    root = write_builder(tmp_path / "r", change)
    if code is None:
        load_recipe(root)
        return
    with pytest.raises(RecipeError) as e:
        load_recipe(root)
    assert code in e.value.codes(), [str(i) for i in e.value.issues]


@pytest.mark.not_slow("loads a recipe in process")
def test_an_artifact_record_names_no_other_writer_and_a_draft_path_is_its_own(tmp_path):
    def artifact(doc: dict) -> None:
        _step(doc, "generate")["artifacts"] = [{"name": "ledger", "publish": {"to": "notes/ledger.json"}}]
        doc["project_outputs"][1] = {"role": "ledger", "description": "The requirements ledger", "from": "steps.generate.artifacts.ledger",
                                     "standing": True, "amend_by": ["examples"], "accept": copy.deepcopy(ACCEPT)}
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "a", artifact))
    assert "acceptance.amend_not_workspace" in e.value.codes()

    def shared(doc: dict) -> None:
        artifact(doc)
        doc["project_outputs"][1].pop("amend_by")
        _step(doc, "notes")["artifacts"] = [{"name": "log", "publish": {"to": "notes/ledger.json"}}]
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "b", shared))
    assert "acceptance.path_shared" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_a_writer_for_one_record_selection_needs_its_checks_there_too(tmp_path):
    def optional(doc: dict) -> None:
        doc["project_inputs"].append({"role": "manual", "description": "A user manual", "required": False, "optional": True})
        doc["steps"].insert(2, {"id": "manual_pages", "depends_on": ["generate"], "for": ["manual"], **WS})
        _step(doc, "examples")["depends_on"] = ["manual_pages"]
        doc["project_outputs"][0]["amend_by"] = ["manual_pages", "examples", "implement"]
    load_recipe(write_builder(tmp_path / "ok", optional))

    def unchecked(doc: dict) -> None:
        optional(doc)
        _step(doc, "inspect")["for"] = ["manual"]  # skipped whenever the manual is not kept, though generate still writes
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "bad", unchecked))
    assert "acceptance.coverage" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_records_accepted_together_are_kept_together(tmp_path):
    def partial(doc: dict) -> None:
        for e in (*doc["project_inputs"], *doc["project_outputs"]):
            if e["role"] == "ledger":
                e["optional"] = True
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "r", partial))
    assert "acceptance.together_partial" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_a_check_that_can_be_skipped_by_an_owners_answer_or_an_expiring_wait_is_refused(tmp_path):
    def only_if(doc: dict) -> None:
        doc["steps"].insert(1, {"id": "ask", "depends_on": ["triage"], "requires": {"capabilities": ["human_judgment"]},
                                "output_schema": "schemas/obj.json"})
        _step(doc, "generate")["depends_on"] = ["ask"]
        _step(doc, "inspect")["only_if"] = "steps.ask.output.inspect"
    with pytest.raises(RecipeError) as e:
        load_recipe(write_builder(tmp_path / "r", only_if))
    assert "acceptance.coverage" in e.value.codes()


@pytest.mark.not_slow("loads a recipe in process")
def test_the_format_refuses_unknown_fields(tmp_path):
    for change in (_acc(0, by="accept"), _out(0, amend_by="examples"), _acc(0, checks=[{"step": "inspect"}])):
        with pytest.raises(RecipeError):
            load_recipe(write_builder(tmp_path / "r", change))


# -- an older runtime refuses a project that may hold deferred handoff -----------------------------------------------


@pytest.mark.not_slow("reads and writes a lockfile in process")
def test_a_new_runtime_writes_a_lockfile_an_older_one_refuses_at_open(tmp_path, monkeypatch):
    from baton import versions
    from baton.packet import EngineError
    from baton.project import read_lock

    lock = versions.new_lock()
    assert lock["format"] == "baton-lock/2"
    path = tmp_path / "baton.lock"
    path.write_text(versions.dump_lock(lock), encoding="utf-8")
    old = versions.Family("lock", "baton-lock", 1, "lockfile")
    monkeypatch.setitem(versions.FAMILIES, "lock", old)
    with pytest.raises(EngineError) as e:
        read_lock(path)
    assert e.value.code == "format.too_new"


@pytest.mark.not_slow("reads a lockfile in process")
def test_a_version_1_lockfile_is_still_read(tmp_path):
    from baton import versions
    from baton.project import read_lock

    lock = {**versions.new_lock(), "format": "baton-lock/1"}
    path = tmp_path / "baton.lock"
    path.write_text(versions.dump_lock(lock), encoding="utf-8")
    assert read_lock(path)["format"] == "baton-lock/2"


# ---------------------------------------------------------------------------
# Slice 2: hold handoff and save the draft (criteria 2 and 3)
# ---------------------------------------------------------------------------

NOTE = "As the owner said."
PROFILE = """\
owner:
  adapter: manual
  vendor: human
  person: owner
  capabilities: [human_judgment, structured_output, long_form_writing, technical_reasoning, file_write, repo_workspace]
  tier: strong
"""
BOOK_IN = [{"role": "manuscript", "description": "The book's outline and chapters", "required": False, "bundle": True},
           {"role": "notes", "description": "The editor's notes", "required": False}]
BOOK_ACCEPT = {"at": "approve", "checks": [{"step": "check", "gate": 0}], "owner_gate": 1, "together": "draft"}


def _book(root: Path, version: int, *, deferred: bool) -> Path:
    """write (workspace) keeps the manuscript (a bundle) and the notes beside it; check reads the draft; approve asks."""
    from runkit import OBJ, make_recipe

    outs = [{"role": "manuscript", "description": "The book's outline and chapters", "from": "steps.write.workspace",
             "path": "{{ paths.book }}", "bundle": True},
            {"role": "notes", "description": "The editor's notes", "from": "steps.write.workspace", "path": "{{ paths.book }}-notes.md",
             "standing": True}]
    reads = []
    if deferred:
        for o in outs:
            o["accept"] = copy.deepcopy(BOOK_ACCEPT)
        reads = [{"name": "manuscript", "from": "candidate.manuscript", "required": True},
                 {"name": "notes", "from": "candidate.notes", "required": True}]
    steps = [
        {"id": "write", "output_schema": "schemas/out.json", **WS},
        {"id": "check", "depends_on": ["write"], "output_schema": "schemas/out.json", "inputs": reads, "gates": [{"type": "schema"}]},
        {"id": "approve", "depends_on": ["check"], "output_schema": "schemas/out.json",
         "gates": [{"type": "schema"}, {"type": "human", "prompt": "Hand this draft on?"}]},
    ]
    return make_recipe(root, steps, schemas={"out.json": OBJ}, id="book", version=version, project_inputs=copy.deepcopy(BOOK_IN),
                       project_outputs=outs, run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


def _reader(root: Path) -> Path:
    from runkit import OBJ, make_recipe

    step = {"id": "read", "output_schema": "schemas/out.json",
            "inputs": [{"name": "manuscript", "from": "project.manuscript"}, {"name": "outline", "from": "project.outline"}]}
    return make_recipe(root, [step], schemas={"out.json": OBJ}, id="reader",
                       project_inputs=[{"role": "manuscript", "description": "The book to edit", "bundle": True},
                                       {"role": "outline", "description": "Its outline", "bundle": True, "file": "outline.md"}],
                       run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


def _project(tmp_path: Path):
    from baton.engine import Api
    from baton.project import init
    from projectkit import git, make_git_project, make_home
    from runkit import Clock

    root = make_git_project(tmp_path / "proj")
    (root / "README.md").write_text("# A book\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    init(root)
    py = root / ".baton" / "project.yaml"
    cfg = yaml.safe_load(py.read_text(encoding="utf-8"))
    cfg.setdefault("paths", {})["book"] = "book"
    py.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "baton")
    api = Api.open(root, director_id="alice@host1", home=make_home(tmp_path / "home", PROFILE), clock=Clock())
    api.vendor(str(_reader(tmp_path / "reader")))
    return api, root


def _do(api, root: Path, run: str, step: str, files: dict[str, str] | None = None, *, unchanged: list | None = None) -> dict:
    from projectkit import git, packet_dir, write_result

    n = api.dispatch(run, step, "owner")["attempt"]
    for rel, text in (files or {}).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if files:
        git(root, "add", "--", *files)
        git(root, "commit", "-q", "-m", f"{run}: {step}")
    write_result(packet_dir(root, run, step, n), {}, **({"unchanged": unchanged} if unchanged is not None else {}))
    out = api.submit(run, step)
    out["attempt"] = n
    return out


def _events(root: Path, run: str, etype: str) -> list[dict]:
    lines = (root / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["type"] == etype]


def _packet(root: Path, run: str, step: str, n: int) -> Path:
    from projectkit import packet_dir

    return packet_dir(root, run, step, n)


V1 = {"book/outline.md": "# Outline v1\n", "book/ch1.md": "# One v1\n", "book-notes.md": "Notes v1\n"}
V2 = {"book/outline.md": "# Outline v2, unfinished\n", "book/ch1.md": "# One v2\n", "book-notes.md": "Notes v2\n"}


def _accepted_v1(tmp_path: Path):
    """A writing body of work on book@1 (handed on at once) accepts version 1; then it moves to book@2 (deferred)."""
    from projectkit import git

    api, root = _project(tmp_path)
    api.vendor(str(_book(tmp_path / "book1", 1, deferred=False)))
    api.workstream_set("writing", NOTE, name="the writing", recipe="book@1")
    one = api.start(None, {"title": "Draft one"}, workstream="writing")["run_id"]
    assert _do(api, root, one, "write", V1)["outcome"] == "passed"
    _do(api, root, one, "check")
    _do(api, root, one, "approve")
    api.decide(one, "approve", "approve", NOTE)
    assert api.status(one)["state"] == "completed"
    tree1 = git(root, "rev-parse", "HEAD:book").strip()
    api.vendor(str(_book(tmp_path / "book2", 2, deferred=True)), approved=True, note=NOTE)
    api.workstream_set("writing", NOTE, recipe="book@2", approved=True)
    return api, root, tree1


def _reader_sees(api, root: Path, label: str) -> tuple[str, str, int]:
    """A new consumer binds the manuscript and its outline: (ch1.md and outline.md in its packet, bound version)."""
    rd = api.start("reader", {"title": label})["run_id"]
    whole = api.bind(rd, "manuscript", ["book"], NOTE)
    api.bind(rd, "outline", ["book"], NOTE)
    n = api.dispatch(rd, "read", "owner")["attempt"]
    p = _packet(root, rd, "read", n)
    return (p / "inputs/manuscript/ch1.md").read_text(encoding="utf-8"), (p / "inputs/outline.md").read_text(encoding="utf-8"), \
        whole["bundle"]["version"]


def _continuing_binds(api, root: Path, label: str) -> dict[str, Any]:
    run = api.start(None, {"title": label}, workstream="writing")["run_id"]
    out = {}
    for e in _events(root, run, "project_input_bound"):
        d = e["data"]
        out[d["role"]] = d["bundle"]["version"] if d.get("bundle") else d["documents"][0]["version"]
    api.abandon(run, NOTE)
    return out


@pytest.mark.slow
def test_readers_keep_the_accepted_version_while_a_draft_is_written_checked_and_awaiting_approval(tmp_path):
    """Criteria 2, 3: from writing through the owner's pending answer, a new consumer and a continuing run bind version 1,
    whole and one file; the producing run's check reads its own draft; nothing is published and the run cannot finish."""
    from baton import bundles
    from projectkit import git

    api, root, tree1 = _accepted_v1(tmp_path)
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    assert _do(api, root, two, "write", V2)["outcome"] == "passed"
    cands = {c["data"]["role"]: c["data"] for c in _events(root, two, "record_candidate")}
    tree2 = git(root, "rev-parse", "HEAD:book").strip()
    assert cands["manuscript"]["tree"] == tree2 and cands["manuscript"]["changed"] and cands["manuscript"]["base"]["version"] == 1
    assert git(root, "rev-parse", cands["manuscript"]["ref"]).strip() == cands["manuscript"]["commit"]
    assert cands["notes"]["changed"] and cands["notes"]["base"]["version"] == 1 and cands["notes"]["path"] == "book-notes.md"
    assert _events(root, two, "bundle_accepted") == [] and _events(root, two, "artifact_published") == []
    (b,) = bundles.listing(api.project.store)
    assert b["versions"] == 1 and b["accepted"]["tree"] == tree1
    assert {d["path"]: d["version"] for d in api.documents()["documents"]} == {"book-notes.md": 1}

    assert _reader_sees(api, root, "after writing") == ("# One v1\n", "# Outline v1\n", 1)
    assert _continuing_binds(api, root, "after writing") == {"manuscript": 1, "notes": 1}

    n = _do(api, root, two, "check")["attempt"]
    p = _packet(root, two, "check", n)
    assert (p / "inputs/manuscript/outline.md").read_text(encoding="utf-8") == "# Outline v2, unfinished\n"
    assert (p / "inputs/notes.md").read_text(encoding="utf-8") == "Notes v2\n"
    src = {i["name"]: i["source"] for i in json.loads((p / "manifest.json").read_text(encoding="utf-8"))["inputs"]}
    assert src["manuscript"]["kind"] == "candidate" and src["manuscript"]["tree"] == tree2

    assert _reader_sees(api, root, "after the check") == ("# One v1\n", "# Outline v1\n", 1)
    assert _do(api, root, two, "approve")["outcome"] != "passed"  # the owner's answer is pending
    assert _reader_sees(api, root, "awaiting the owner") == ("# One v1\n", "# Outline v1\n", 1)
    assert _continuing_binds(api, root, "awaiting the owner") == {"manuscript": 1, "notes": 1}
    assert _events(root, two, "bundle_accepted") == [] and _events(root, two, "artifact_published") == []


@pytest.mark.slow
def test_with_no_accepted_version_a_draft_leaves_the_record_missing(tmp_path):
    """Criterion 3: the first draft is no version: a consumer finds no bundle, a continuing run establishes it."""
    from baton.packet import EngineError

    api, root = _project(tmp_path)
    api.vendor(str(_book(tmp_path / "book2", 2, deferred=True)))
    api.workstream_set("writing", NOTE, name="the writing", recipe="book@2")
    one = api.start(None, {"title": "Draft one"}, workstream="writing")["run_id"]
    assert _do(api, root, one, "write", V1)["outcome"] == "passed"
    (c,) = [e["data"] for e in _events(root, one, "record_candidate") if e["data"]["role"] == "manuscript"]
    assert c["base"] is None and c["changed"] and _events(root, one, "bundle_established") == []
    assert api.bundles()["bundles"] == [] and api.documents()["documents"] == []
    rd = api.start("reader", {"title": "Too soon"})["run_id"]
    with pytest.raises(EngineError) as e:
        api.bind(rd, "manuscript", ["book"], NOTE)
    assert e.value.code == "bind.not_a_bundle"
    again = api.start(None, {"title": "Draft one again"}, workstream="writing")["run_id"]
    assert _events(root, again, "project_input_bound") == []
    (started,) = _events(root, again, "run_started")
    assert set(started["data"]["roles_to_establish"]) == {"manuscript", "notes"}


@pytest.mark.slow
def test_a_returned_artifact_is_held_in_the_run_until_accepted(tmp_path):
    """Criterion 2: a deferred artifact stays in the run's store; its publication path is left alone."""
    from runkit import OBJ, make_recipe

    api, root = _project(tmp_path)
    steps = [
        {"id": "draft", "output_schema": "schemas/out.json", "artifacts": [{"name": "plan", "required": True, "publish": {"to": "docs/plan.md"}}]},
        {"id": "check", "depends_on": ["draft"], "output_schema": "schemas/out.json",
         "inputs": [{"name": "plan", "from": "candidate.plan", "required": True}], "gates": [{"type": "schema"}]},
    ]
    accept = {"at": "check", "checks": [{"step": "check", "gate": 0}]}
    make_recipe(tmp_path / "plan", steps, schemas={"out.json": OBJ}, id="planner",
                project_outputs=[{"role": "plan", "description": "The plan", "from": "steps.draft.artifacts.plan", "accept": accept}],
                run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})
    api.vendor(str(tmp_path / "plan"))
    run = api.start("planner", {"title": "A plan"})["run_id"]
    from projectkit import packet_dir, write_result

    n = api.dispatch(run, "draft", "owner")["attempt"]
    pdir = packet_dir(root, run, "draft", n)
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "plan.md").write_text("# The plan, draft\n", encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "plan", "path": "artifacts/plan.md"}])
    assert api.submit(run, "draft")["outcome"] == "passed"
    assert not (root / "docs" / "plan.md").exists() and api.documents()["documents"] == []
    (c,) = _events(root, run, "record_candidate")
    assert c["data"]["changed"] and c["data"]["path"] == "docs/plan.md"
    m = api.dispatch(run, "check", "owner")["attempt"]
    assert (_packet(root, run, "check", m) / "inputs/plan.md").read_text(encoding="utf-8") == "# The plan, draft\n"


# ---------------------------------------------------------------------------
# Slice 3: accept the exact checked version (criteria 4 and 5)
# ---------------------------------------------------------------------------


def _through_approval(api, root: Path, run: str, files: dict[str, str] | None, *, unchanged: list | None = None) -> str:
    """write, check and approve up to the owner's answer; the open request's id."""
    assert _do(api, root, run, "write", files, unchanged=unchanged)["outcome"] == "passed"
    assert _do(api, root, run, "check")["outcome"] == "passed"
    _do(api, root, run, "approve")
    (p,) = [p for p in api.status(run)["pending_decisions"] if p["ref"] == "approve"]
    return p["request_id"]


@pytest.mark.slow
def test_the_owners_approval_hands_on_the_checked_pair_together(tmp_path):
    """Criteria 4, 5: one records_accepted makes version 2 of both records available; new readers bind it, a reader
    pinned earlier keeps version 1 and sees a newer one exists; the run completes."""
    from projectkit import git

    api, root, tree1 = _accepted_v1(tmp_path)
    early = api.start("reader", {"title": "Pinned early"})["run_id"]
    api.bind(early, "manuscript", ["book"], NOTE)
    api.bind(early, "outline", ["book"], NOTE)
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    _through_approval(api, root, two, V2)
    (pending,) = [p for p in api.status(two)["pending_decisions"] if p["ref"] == "approve"]
    assert [m["role"] for m in pending["accepts"][0]["members"]] == ["manuscript", "notes"]
    api.decide(two, "approve", "approve", NOTE)
    tree2 = git(root, "rev-parse", "HEAD:book").strip()
    (acc,) = _events(root, two, "records_accepted")
    members = {m["role"]: m for m in acc["data"]["members"]}
    assert (members["manuscript"]["kept"], members["manuscript"]["version"], members["manuscript"]["tree"]) == ("changed", 2, tree2)
    assert (members["notes"]["kept"], members["notes"]["version"]) == ("changed", 2)
    assert [e["step"] for e in acc["data"]["evidence"]] == ["check"] and acc["data"]["owner"]["step"] == "approve"
    assert api.status(two)["state"] == "completed"
    assert git(root, "rev-parse", "refs/baton/bundles/manuscript/v2").strip() == members["manuscript"]["commit"]
    assert {d["path"]: d["version"] for d in api.documents()["documents"]} == {"book-notes.md": 2}
    assert _reader_sees(api, root, "after acceptance") == ("# One v2\n", "# Outline v2, unfinished\n", 2)
    assert _continuing_binds(api, root, "after acceptance") == {"manuscript": 2, "notes": 2}
    changes = {c["role"]: c for c in api.status(early)["upstream_changes"]}
    assert (changes["manuscript"]["bound_version"], changes["manuscript"]["current_version"]) == (1, 2)
    n = api.dispatch(early, "read", "owner")["attempt"]
    assert (_packet(root, early, "read", n) / "inputs/manuscript/ch1.md").read_text(encoding="utf-8") == "# One v1\n"


@pytest.mark.slow
def test_a_changed_draft_needs_a_fresh_answer(tmp_path):
    """Criterion 4: the approval request names the exact drafts; after the work changes, the earlier request is stale and
    what is accepted is the draft the owner answered."""
    from baton.packet import EngineError
    from projectkit import git

    api, root, _ = _accepted_v1(tmp_path)
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    first = _through_approval(api, root, two, V2)
    api.decide(two, "approve", "reject", "The outline is unfinished.")
    api.revise(two, "write", "The outline is unfinished.")
    v3 = {**V2, "book/outline.md": "# Outline v2, finished\n"}
    second = _through_approval(api, root, two, v3)
    assert second != first
    with pytest.raises(EngineError) as e:
        api.interaction(first)
    assert e.value.code == "interaction.stale"
    api.decide(two, "approve", "approve", NOTE)
    (acc,) = _events(root, two, "records_accepted")
    assert {m["role"]: m["tree"] for m in acc["data"]["members"] if m.get("tree")} == {"manuscript": git(root, "rev-parse", "HEAD:book").strip()}
    assert _reader_sees(api, root, "after acceptance")[1] == "# Outline v2, finished\n"


@pytest.mark.slow
def test_an_unchanged_member_is_carried_and_an_unchanged_set_makes_no_version(tmp_path):
    """Decision 0238 Q3: the unchanged manuscript is carried at version 1 beside notes version 2; a job that changes
    neither hands on no version and completes."""
    from baton import bundles

    api, root, tree1 = _accepted_v1(tmp_path)
    two = api.start(None, {"title": "Notes only"}, workstream="writing")["run_id"]
    _through_approval(api, root, two, {"book-notes.md": "Notes v2\n"}, unchanged=[{"role": "manuscript", "reason": "No change to the text."}])
    api.decide(two, "approve", "approve", NOTE)
    (acc,) = _events(root, two, "records_accepted")
    members = {m["role"]: m for m in acc["data"]["members"]}
    assert (members["manuscript"]["kept"], members["manuscript"]["version"], members["manuscript"]["tree"]) == ("carried", 1, tree1)
    assert members["notes"]["kept"] == "changed" and members["notes"]["version"] == 2
    assert [b["versions"] for b in bundles.listing(api.project.store)] == [1]
    assert api.status(two)["state"] == "completed"

    three = api.start(None, {"title": "Nothing"}, workstream="writing")["run_id"]
    same = [{"role": "manuscript", "reason": "No change."}, {"role": "notes", "reason": "No change."}]
    assert _do(api, root, three, "write", unchanged=same)["outcome"] == "passed"
    _do(api, root, three, "check")
    _do(api, root, three, "approve")
    api.decide(three, "approve", "approve", NOTE)
    assert _events(root, three, "records_accepted") == []
    assert {e["data"]["role"] for e in _events(root, three, "output_unchanged")} == {"manuscript", "notes"}
    assert api.status(three)["state"] == "completed"
    assert {d["path"]: d["version"] for d in api.documents()["documents"]} == {"book-notes.md": 2}


def _rated(tmp_path: Path):
    """book@3 rates its work first: at ``minor`` everything that writes, checks and accepts the draft is skipped."""
    from runkit import OBJ, make_recipe

    api, root, _ = _accepted_v1(tmp_path)
    base = yaml.safe_load((tmp_path / "book2" / "recipe.yaml").read_text(encoding="utf-8"))
    steps = [{"id": "triage", "output_schema": "schemas/triage.json", "gates": [{"type": "schema"}]},
             *({**s, "applies_to": ["major"], "depends_on": s.get("depends_on", ["triage"])} for s in base["steps"]),
             {"id": "wrap", "depends_on": ["approve"], "output_schema": "schemas/out.json", "gates": [{"type": "schema"}]}]
    make_recipe(tmp_path / "book3", steps, schemas={"out.json": OBJ, "triage.json": _SCHEMAS["triage.json"]}, id="book", version=3,
                complexity={"levels": _LEVELS, "triage_step": "triage"}, project_inputs=base["project_inputs"],
                project_outputs=base["project_outputs"], run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})
    api.vendor(str(tmp_path / "book3"), approved=True, note=NOTE)
    api.workstream_set("writing", NOTE, recipe="book@3", approved=True)
    return api, root


def _rate(api, root: Path, run: str, level: str) -> None:
    """Pass triage at ``level``, with the owner's agreement where it is asked for."""
    from projectkit import packet_dir, write_result

    n = api.dispatch(run, "triage", "owner")["attempt"]
    write_result(packet_dir(root, run, "triage", n), {"level": level})
    if api.submit(run, "triage")["outcome"] == "needs_human":
        api.decide(run, "triage", "approve", NOTE)


def _skips(root: Path, run: str) -> list[tuple[str, str]]:
    return [(e["data"]["role"], e["data"]["reason"]) for e in _events(root, run, "output_unchanged")]


BOTH_SKIPPED = [("manuscript", "skipped"), ("notes", "skipped")]


@pytest.mark.slow
def test_a_run_whose_ratings_skip_the_records_work_completes_with_them_unchanged(tmp_path):
    """Decision 0247: nothing was produced, so nothing waits for acceptance and no version is made."""
    from baton import bundles

    api, root = _rated(tmp_path)
    run = api.start(None, {"title": "Small"}, workstream="writing")["run_id"]
    _rate(api, root, run, "minor")
    assert _skips(root, run) == BOTH_SKIPPED
    assert _do(api, root, run, "wrap")["outcome"] == "passed"
    assert api.status(run)["state"] == "completed"
    assert _skips(root, run) == BOTH_SKIPPED  # once per skip, not once per refresh
    assert _events(root, run, "records_accepted") == []
    assert [b["versions"] for b in bundles.listing(api.project.store)] == [1]


@pytest.mark.slow
def test_work_a_retriage_brings_back_is_still_accepted_and_holds_the_run_until_then(tmp_path):
    """Decision 0247: the earlier "unchanged" settles nothing about a draft written after it."""
    api, root = _rated(tmp_path)
    run = api.start(None, {"title": "Grows"}, workstream="writing")["run_id"]
    _rate(api, root, run, "minor")
    assert _skips(root, run) == BOTH_SKIPPED
    api.retriage(run, "It grew.")
    _rate(api, root, run, "major")
    _through_approval(api, root, run, V2)
    (root / "book-notes.md").write_text("Someone else's notes\n", encoding="utf-8")  # in the way of the accepted file
    api.decide(run, "approve", "approve", NOTE)
    assert _do(api, root, run, "wrap")["outcome"] == "passed"
    assert _events(root, run, "records_accepted") == [] and _events(root, run, "acceptance_held")
    assert api.status(run)["state"] == "active"
    (root / "book-notes.md").write_text(V2["book-notes.md"], encoding="utf-8")
    _next_call(api, run)
    (acc,) = _events(root, run, "records_accepted")
    assert {m["role"]: m["version"] for m in acc["data"]["members"]} == {"manuscript": 2, "notes": 2}
    assert api.status(run)["state"] == "completed"


@pytest.mark.slow
def test_work_a_retriage_skips_before_it_starts_leaves_the_records_unchanged(tmp_path):
    api, root = _rated(tmp_path)
    run = api.start(None, {"title": "Shrinks"}, workstream="writing")["run_id"]
    _rate(api, root, run, "major")
    assert _skips(root, run) == []
    api.retriage(run, "It is only a small change.")
    _rate(api, root, run, "minor")
    assert _skips(root, run) == BOTH_SKIPPED
    assert _do(api, root, run, "wrap")["outcome"] == "passed"
    assert api.status(run)["state"] == "completed"


# ---------------------------------------------------------------------------
# Slice 4: protect draft paths and one consistent view (criteria 3 and 5)
# ---------------------------------------------------------------------------


def _annotator(root: Path) -> Path:
    from runkit import OBJ, make_recipe

    step = {"id": "read", "output_schema": "schemas/out.json", "inputs": [{"name": "notes", "from": "project.notes"}]}
    return make_recipe(root, [step], schemas={"out.json": OBJ}, id="annotator",
                       project_inputs=[{"role": "notes", "description": "Notes to annotate"}],
                       run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


@pytest.mark.slow
def test_naming_a_drafts_path_binds_the_accepted_copy_and_it_cannot_be_attested(tmp_path):
    """Decision 0238 Q4: from the writer's dispatch until acceptance, an explicit binding of the notes takes version 1's
    bytes and says a draft is in progress; attesting the draft is refused. After acceptance both see version 2."""
    from baton.packet import EngineError
    from projectkit import packet_dir, write_result

    api, root, _ = _accepted_v1(tmp_path)
    api.vendor(str(_annotator(tmp_path / "annotator")))
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    n = api.dispatch(two, "write", "owner")["attempt"]
    (prot,) = [e["data"] for e in _events(root, two, "draft_protected") if e["data"]["role"] == "notes"]
    assert prot["path"] == "book-notes.md" and prot["base"]["version"] == 1
    (root / "book-notes.md").write_text("Notes v2, half written\n", encoding="utf-8")  # mid-write, nothing saved yet

    def bound_notes(label: str) -> tuple[str, dict]:
        rd = api.start("annotator", {"title": label})["run_id"]
        out = api.bind(rd, "notes", ["book-notes.md"], NOTE)
        m = api.dispatch(rd, "read", "owner")["attempt"]
        words = (_packet(root, rd, "read", m) / "INSTRUCTIONS.md").read_text(encoding="utf-8")
        assert ("A newer draft is being checked by other work" in words) == ("draft_in_progress" in out["documents"][0])
        return (_packet(root, rd, "read", m) / "inputs/notes.md").read_text(encoding="utf-8"), out["documents"][0]

    text, doc = bound_notes("mid-write")
    assert text == "Notes v1\n" and doc["version"] == 1 and doc["draft_in_progress"] == {"run": two, "role": "notes"}
    assert not doc["edited_since_accepted"]
    with pytest.raises(EngineError) as e:
        api.attest("book-notes.md", NOTE)
    assert e.value.code == "attest.draft_in_progress"
    with pytest.raises(EngineError) as e:
        api.attest("book/ch1.md", NOTE)  # inside the bundle being drafted
    assert e.value.code == "attest.draft_in_progress"

    from projectkit import git

    (root / "book-notes.md").write_text("Notes v2\n", encoding="utf-8")
    for rel, body in V2.items():
        (root / rel).write_text(body, encoding="utf-8")
    git(root, "add", "--", *V2)
    git(root, "commit", "-q", "-m", "draft two")
    write_result(packet_dir(root, two, "write", n), {})
    assert api.submit(two, "write")["outcome"] == "passed"
    assert bound_notes("after writing")[0] == "Notes v1\n"
    _do(api, root, two, "check")
    _do(api, root, two, "approve")
    assert bound_notes("awaiting the owner")[0] == "Notes v1\n"
    api.decide(two, "approve", "approve", NOTE)
    text, doc = bound_notes("after acceptance")
    assert text == "Notes v2\n" and doc["version"] == 2 and "draft_in_progress" not in doc
    assert _events(root, two, "draft_protected") and api.status(two)["state"] == "completed"


@pytest.mark.slow
def test_another_run_cannot_publish_over_a_draft(tmp_path):
    """Decision 0238 Q4: a deliverable another run would publish at a draft's path is a publish conflict naming it."""
    from runkit import OBJ, make_recipe

    api, root, _ = _accepted_v1(tmp_path)
    steps = [{"id": "jot", "output_schema": "schemas/out.json", "artifacts": [{"name": "n", "required": True, "publish": {"to": "book-notes.md"}}]}]
    make_recipe(tmp_path / "jotter", steps, schemas={"out.json": OBJ}, id="jotter",
                run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})
    api.vendor(str(tmp_path / "jotter"))
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    assert _do(api, root, two, "write", V2)["outcome"] == "passed"
    jot = api.start("jotter", {"title": "A note"})["run_id"]
    from projectkit import packet_dir, write_result

    n = api.dispatch(jot, "jot", "owner")["attempt"]
    pdir = packet_dir(root, jot, "jot", n)
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "n.md").write_text("Overwritten\n", encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "n", "path": "artifacts/n.md"}])
    api.submit(jot, "jot")
    (conflict,) = [p for p in api.status(jot)["pending_decisions"] if p["kind"] == "publish_conflict"]
    assert f"a draft run {two} is still checking (notes)" in conflict["reasons"][0]
    assert (root / "book-notes.md").read_text(encoding="utf-8") == "Notes v2\n"


# ---------------------------------------------------------------------------
# Slice 5: finish publication after interruption (criterion 5)
# ---------------------------------------------------------------------------


def _planner(tmp_path: Path):
    """draft returns a plan (published at docs/plan.md once accepted); check reads the draft and accepts it."""
    from runkit import OBJ, make_recipe

    api, root = _project(tmp_path)
    steps = [
        {"id": "draft", "output_schema": "schemas/out.json", "artifacts": [{"name": "plan", "required": True, "publish": {"to": "docs/plan.md"}}]},
        {"id": "check", "depends_on": ["draft"], "output_schema": "schemas/out.json",
         "inputs": [{"name": "plan", "from": "candidate.plan", "required": True}], "gates": [{"type": "schema"}]},
    ]
    make_recipe(tmp_path / "plan", steps, schemas={"out.json": OBJ}, id="planner",
                project_outputs=[{"role": "plan", "description": "The plan", "from": "steps.draft.artifacts.plan",
                                  "accept": {"at": "check", "checks": [{"step": "check", "gate": 0}]}}],
                run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})
    api.vendor(str(tmp_path / "plan"))
    run = api.start("planner", {"title": "A plan"})["run_id"]
    from projectkit import packet_dir, write_result

    n = api.dispatch(run, "draft", "owner")["attempt"]
    pdir = packet_dir(root, run, "draft", n)
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "plan.md").write_text("# The plan\n", encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "plan", "path": "artifacts/plan.md"}])
    assert api.submit(run, "draft")["outcome"] == "passed"
    return api, root, run


def _next_call(api, run: str) -> None:
    """What any later mutating call does first: refresh the run."""
    from baton import engine

    with api._run_lock(run):
        engine.refresh(api._ctx(run))


@pytest.mark.slow
def test_an_interruption_after_acceptance_is_finished_without_a_second_version(tmp_path, monkeypatch):
    from baton import acceptance

    api, root, run = _planner(tmp_path)
    monkeypatch.setattr(acceptance, "finish", lambda ctx: 0)  # the process stops after the append, before the copy
    _do(api, root, run, "check")
    assert len(_events(root, run, "records_accepted")) == 1 and not (root / "docs/plan.md").exists()
    assert [d["version"] for d in api.documents()["documents"]] == [1]  # the version exists from the event alone
    assert api.status(run)["state"] == "active"  # the copy it owes holds completion
    monkeypatch.undo()
    _next_call(api, run)
    _next_call(api, run)
    assert (root / "docs/plan.md").read_text(encoding="utf-8") == "# The plan\n"
    assert len(_events(root, run, "records_accepted")) == 1 and api.status(run)["state"] == "completed"
    api.project.store.rebuild_run(run)  # rebuilding the cache publishes nothing
    assert len(_events(root, run, "records_accepted")) == 1


@pytest.mark.slow
def test_an_interruption_before_acceptance_leaves_the_old_version_and_is_retried_once(tmp_path, monkeypatch):
    from baton import acceptance

    api, root, run = _planner(tmp_path)

    def crash(*a, **k):
        raise RuntimeError("power cut")

    monkeypatch.setattr(acceptance, "_identity", crash)
    with pytest.raises(RuntimeError):
        _do(api, root, run, "check")
    assert _events(root, run, "records_accepted") == [] and api.documents()["documents"] == []
    monkeypatch.undo()
    _next_call(api, run)
    _next_call(api, run)
    assert len(_events(root, run, "records_accepted")) == 1 and (root / "docs/plan.md").is_file()


@pytest.mark.slow
def test_a_file_in_the_way_holds_the_set_until_put_back_or_replaced(tmp_path):
    """Decision 0238 Q5: keep and alternate never settle it; putting the file back, or the owner's overwrite, does."""
    from baton.packet import EngineError

    api, root, run = _planner(tmp_path)
    (root / "docs").mkdir()
    (root / "docs/plan.md").write_text("Someone else's plan\n", encoding="utf-8")
    _do(api, root, run, "check")
    (held,) = _events(root, run, "acceptance_held")
    assert held["data"]["conflicts"][0]["path"] == "docs/plan.md"
    (p,) = [p for p in api.status(run)["pending_decisions"] if p["kind"] == "acceptance_conflict"]
    assert [o["decision"] for o in p["options"]] == ["overwrite"] and p["ref"] == "accept:plan"
    with pytest.raises(EngineError):
        api.decide(run, "accept:plan", "keep", NOTE)
    _next_call(api, run)
    assert len(_events(root, run, "acceptance_held")) == 1  # unchanged reasons are not recorded again
    api.decide(run, "accept:plan", "overwrite", "Replace it; that file was a stray copy.")
    assert (root / "docs/plan.md").read_text(encoding="utf-8") == "# The plan\n"
    (acc,) = _events(root, run, "records_accepted")
    assert acc["data"]["members"][0]["overwrote"] and api.status(run)["state"] == "completed"

    api2, root2, run2 = _planner(tmp_path / "again")
    (root2 / "docs").mkdir()
    (root2 / "docs/plan.md").write_text("Someone else's plan\n", encoding="utf-8")
    _do(api2, root2, run2, "check")
    (root2 / "docs/plan.md").unlink()  # put back as it was: absent
    _next_call(api2, run2)
    assert len(_events(root2, run2, "records_accepted")) == 1 and api2.status(run2)["state"] == "completed"


# ---------------------------------------------------------------------------
# Slice 6: rejection, recovery and competing updates (criterion 6)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_a_rejected_then_abandoned_draft_is_saved_and_its_paths_put_back(tmp_path):
    from baton.packet import EngineError

    api, root, tree1 = _accepted_v1(tmp_path)
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    assert _do(api, root, two, "write", V2)["outcome"] == "passed"
    _do(api, root, two, "check")
    _do(api, root, two, "approve")
    api.decide(two, "approve", "reject", "Not yet: chapter one is thin.")
    assert _events(root, two, "records_accepted") == []
    assert [d["version"] for d in api.documents()["documents"] if d["path"] == "book-notes.md"] == [1]
    out = api.abandon(two, "The owner stopped this draft.")
    assert sorted(out["restored"]) == sorted(["book-notes.md", "book/ch1.md", "book/outline.md"])
    for rel, body in V1.items():
        assert (root / rel).read_text(encoding="utf-8") == body
    released = {e["data"]["role"]: e["data"] for e in _events(root, two, "draft_released")}
    assert set(released) == {"manuscript", "notes"} and not any(r.get("uncertain") for r in released.values())
    assert released["notes"]["ref"] == f"draft:{two}/notes"
    (saved,) = api.documents()["saved_drafts"]
    assert saved["ref"] == f"draft:{two}/notes" and saved["restored"] and saved["path"] == "book-notes.md"
    (rec,) = [e["data"] for e in _events(root, two, "bundle_recovered") if e["data"]["cause"] == "draft_released"]
    assert rec["ref"].endswith(f"/{two}/draft/manuscript")
    from projectkit import git

    assert git(root, "status", "--porcelain", "--", "book", "book-notes.md").strip() == ""  # the restore was committed
    assert git(root, "rev-parse", "HEAD:book").strip() == tree1
    assert _reader_sees(api, root, "after abandonment")[2] == 1  # nothing was handed on

    with pytest.raises(EngineError) as e:
        api.recovery(f"draft:{two}/notes", "restore", "")
    assert e.value.code == "recovery.note_required"
    res = api.recovery(f"draft:{two}/notes", "restore", "Keep going from my draft.")
    assert res["written"] == ["book-notes.md"] and (root / "book-notes.md").read_text(encoding="utf-8") == "Notes v2\n"
    with pytest.raises(EngineError) as e:
        api.recovery(f"draft:{two}/notes", "discard", NOTE)  # disposed of once
    assert e.value.code == "recovery.unknown"
    assert api.recovery(rec["ref"], "discard", "Not needed.")["action"] == "discard"
    assert [d["version"] for d in api.documents()["documents"] if d["path"] == "book-notes.md"] == [1]


@pytest.mark.slow
def test_a_competing_update_is_merged_before_it_is_handed_on(tmp_path):
    """Two runs draft the plan; the second to be accepted merges into the first's version, so neither is lost."""
    from projectkit import packet_dir, write_result

    api, root, a = _planner(tmp_path)
    b = api.start("planner", {"title": "Another plan"})["run_id"]
    n = api.dispatch(b, "draft", "owner")["attempt"]
    pdir = packet_dir(root, b, "draft", n)
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "plan.md").write_text("# B's plan\n", encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "plan", "path": "artifacts/plan.md"}])
    assert api.submit(b, "draft")["outcome"] == "passed"
    _do(api, root, b, "check")
    assert (root / "docs/plan.md").read_text(encoding="utf-8") == "# B's plan\n"

    _do(api, root, a, "check")  # A's draft started before B's version: sent back to merge, nothing handed on
    assert _events(root, a, "records_accepted") == []
    (held,) = _events(root, a, "output_held")
    assert held["data"]["current_version"] == 1 and held["data"]["deferred"]
    assert (root / "docs/plan.md").read_text(encoding="utf-8") == "# B's plan\n"
    n = api.dispatch(a, "draft", "owner")["attempt"]
    pdir = packet_dir(root, a, "draft", n)
    assert "B's plan" in "".join(p.read_text(encoding="utf-8") for p in (pdir / "inputs").rglob("*") if p.is_file())
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "plan.md").write_text("# B's plan\n# and A's\n", encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "plan", "path": "artifacts/plan.md"}])
    assert api.submit(a, "draft")["outcome"] == "passed"
    _do(api, root, a, "check")
    (acc,) = _events(root, a, "records_accepted")
    assert acc["data"]["members"][0]["base"]["version"] == 1
    assert (root / "docs/plan.md").read_text(encoding="utf-8") == "# B's plan\n# and A's\n"
    assert [d["version"] for d in api.documents()["documents"]] == [2] and api.status(a)["state"] == "completed"


# ---------------------------------------------------------------------------
# Slice 7: visibility, upgrades and entry points (criterion 7)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_status_explain_request_and_summary_show_the_same_draft(tmp_path):
    from baton import interactions

    api, root, _ = _accepted_v1(tmp_path)
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    (before,) = api.status(two)["drafts"]
    assert before["state"] == "not_started" and {m["role"]: m["in_use"] for m in before["members"]} == {"manuscript": 1, "notes": 1}
    _do(api, root, two, "write", V2)
    (mid,) = api.status(two)["drafts"]
    assert mid["state"] == "draft" and [c["step"] for c in mid["checks_remaining"]] == ["check"]
    assert mid["owner_approval"] == "needed" and "still needs check" in mid["text"] and "manuscript version 1" in mid["text"]
    _do(api, root, two, "check")
    _do(api, root, two, "approve")
    st = api.status(two)
    (at_gate,) = st["drafts"]
    assert at_gate["checks_remaining"] == [] and "passed its checks" in at_gate["text"]
    assert "Approving this draft at approve makes the manuscript and notes available together." in at_gate["text"]
    (gate,) = [p for p in st["pending_decisions"] if p["kind"] == "gate"]
    assert gate["handing_on"] == [at_gate["text"]]
    req = interactions.build(api, api._ctx(two), gate)
    assert any(c["id"] == "handing_on" and at_gate["text"] in c["text"] for c in req["context"])
    ex = api.explain(two)
    assert ex["drafts"] == st["drafts"] and at_gate["text"] in ex["text"]
    summary = (root / ".baton" / "runs" / two / "docs" / "SUMMARY.md").read_text(encoding="utf-8")
    assert "## Handed on once accepted" in summary and "draft of notes saved" in summary
    api.decide(two, "approve", "approve", NOTE)
    (done,) = api.status(two)["drafts"]
    assert done["state"] == "accepted" and {a["role"]: a["version"] for a in done["accepted"]} == {"manuscript": 2, "notes": 2}
    summary = (root / ".baton" / "runs" / two / "docs" / "SUMMARY.md").read_text(encoding="utf-8")
    assert "handed on after its checks: manuscript version 2, notes version 2" in summary


@pytest.mark.slow
def test_the_cli_status_prints_the_draft(tmp_path):
    from baton.cli import _status_text

    api, root, _ = _accepted_v1(tmp_path)
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    _do(api, root, two, "write", V2)
    text = _status_text(api.status(two))
    assert "handed on once accepted (" in text and "still needs check" in text


def test_changing_how_a_record_is_accepted_is_an_assurance_change(tmp_path):
    from baton.obligations import _acceptance_change
    from baton.recipe import load_recipe

    old = load_recipe(_book(tmp_path / "a", 1, deferred=True)).recipe
    imm = load_recipe(_book(tmp_path / "b", 2, deferred=False)).recipe
    o = {x.role: x for x in old.project_outputs}
    i = {x.role: x for x in imm.project_outputs}
    assert _acceptance_change(old, o["notes"], old, o["notes"]) is None
    assert _acceptance_change(imm, i["notes"], imm, i["notes"]) is None
    assert "now handed on only once accepted at approve" in _acceptance_change(imm, i["notes"], old, o["notes"])
    assert "handed on as soon as it is written" in _acceptance_change(old, o["notes"], imm, i["notes"])


@pytest.mark.slow
def test_a_run_handed_on_at_once_replays_unchanged(tmp_path):
    """Criterion 7: an immediate recipe's run shows no drafts, records none of the new events, and its records
    regenerate byte for byte; its documents are those its own events published."""
    from baton.docs import write_records

    api, root, tree1 = _accepted_v1(tmp_path)
    (one,) = [r for r in (root / ".baton" / "runs").iterdir() if r.is_dir() and (r / "events.jsonl").is_file()
              and "book@1" in (r / "events.jsonl").read_text(encoding="utf-8")]
    st = api.status(one.name)
    assert "drafts" not in st and st["state"] == "completed"
    new = {"record_candidate", "records_accepted", "acceptance_held", "draft_protected", "draft_released"}
    assert not [e for t in new for e in _events(root, one.name, t)]
    before = (one / "docs" / "SUMMARY.md").read_bytes()
    assert write_records(api._ctx(one.name)) == [] and (one / "docs" / "SUMMARY.md").read_bytes() == before
    api.project.store.rebuild_run(one.name)
    assert [d["version"] for d in api.documents()["documents"] if d["path"] == "book-notes.md"] == [1]
