"""Bundles (change 2026-12-bundles; Decisions 0207, 0210, 0212): a directory accepted together as one record."""

from __future__ import annotations

from pathlib import Path

import pytest
import yaml

from runkit import OBJ, make_recipe

NOTE = "As the owner said."
PROFILE = """\
owner:
  adapter: manual
  vendor: human
  person: owner
  capabilities: [human_judgment, structured_output, long_form_writing, technical_reasoning, file_write, repo_workspace]
  tier: strong
"""
IN = {"role": "manuscript", "description": "The book's outline and chapters", "required": False, "bundle": True}
OUT = {"role": "manuscript", "description": "The book's outline and chapters", "from": "steps.write.workspace",
       "path": "{{ paths.book }}", "bundle": True}


def _book(root: Path, outputs: list[dict] | None = None, inputs: list[dict] | None = None, **top) -> Path:
    """write (workspace: write) keeps the manuscript, a directory, as a bundle."""
    step = {"id": "write", "output_schema": "schemas/out.json", "workspace": "write",
            "requires": {"capabilities": ["structured_output", "repo_workspace"]}}
    return make_recipe(root, [step], schemas={"out.json": OBJ}, id="book",
                       project_inputs=[IN] if inputs is None else inputs, project_outputs=[OUT] if outputs is None else outputs,
                       run_inputs={"type": "object", "properties": {"title": {"type": "string"}}}, **top)


def _errors(root: Path) -> set[str]:
    from baton.recipe import validate_recipe

    _, issues = validate_recipe(root)
    return {i.code for i in issues if i.severity == "error"}


# ---------------------------------------------------------------------------
# Slice 1: bundle roles, snapshots and the register (criteria 1, 2, 10)
# ---------------------------------------------------------------------------


@pytest.mark.not_slow("loads a recipe in process")
def test_a_bundle_is_standing_and_has_one_writer(tmp_path):
    from baton.recipe import load_recipe

    r = load_recipe(_book(tmp_path / "r")).recipe
    (out,) = r.project_outputs
    assert out.bundle and r.is_standing(out) and r.output_concurrency(out) == "serialize"
    assert r.bundle_outputs() == [out] and r.role("manuscript").bundle


@pytest.mark.parametrize("outputs, inputs, code", [
    ([{**OUT, "standing": False}], None, "project_outputs.bundle_not_standing"),
    ([{**OUT, "concurrency": "reconcile"}], None, "project_outputs.bundle_concurrency"),
    ([{**OUT, "from": "steps.write.artifacts.x", "path": None}], None, "project_outputs.bundle_from_workspace"),
    (None, [{**IN, "bundle": False}], "project_inputs.bundle_mismatch"),
    (None, [{**IN, "file": "outline.md"}], "project_inputs.bundle_mismatch"),
    ([], [{**IN, "bundle": False, "file": "outline.md"}], "project_inputs.file_not_bundle"),
    ([], [{**IN, "file": "../outline.md"}], "project_inputs.bad_file"),
    ([], [{**IN, "file": "/outline.md"}], "project_inputs.bad_file"),
    ([], [{**IN, "many": True}], "project_inputs.bundle_many"),
])
@pytest.mark.not_slow("loads a recipe in process")
def test_the_loader_refuses_bad_bundle_roles(tmp_path, outputs, inputs, code):
    if outputs and outputs[0].get("path", "") is None:
        outputs = [{k: v for k, v in outputs[0].items() if k != "path"}]
    assert code in _errors(_book(tmp_path / "r", outputs, inputs))


@pytest.mark.not_slow("loads a recipe in process")
def test_a_recipe_without_bundles_loads_as_before(tmp_path):
    from baton.recipe import load_recipe

    r = load_recipe(_book(tmp_path / "r", [], [{k: v for k, v in IN.items() if k != "bundle"}])).recipe
    assert r.bundle_outputs() == [] and not r.role("manuscript").bundle
    assert "bundle" not in yaml.safe_load((tmp_path / "r" / "recipe.yaml").read_text(encoding="utf-8"))["project_inputs"][0]


@pytest.mark.not_slow("pure functions")
def test_where_a_bundle_may_live():
    from baton import bundles

    assert bundles.path_problem(".") and bundles.path_problem("") and bundles.path_problem("/")
    assert bundles.path_problem(".baton/x") and bundles.path_problem("book/.baton") and bundles.path_problem(".git")
    assert bundles.path_problem("book") is None and bundles.path_problem("books/novel/") is None
    assert bundles.overlaps("book", "book/ch1") and bundles.overlaps("book/", "book") and not bundles.overlaps("book", "books")
    assert bundles.inside("book/ch1.md", "book") and not bundles.inside("book", "book") and not bundles.inside("books/x", "book")


def _api(tmp_path: Path):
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
    api.vendor(str(_book(tmp_path / "book")))
    return api, root


def _write(api, root: Path, run: str, files: dict[str, str] | None = None, *, commit: bool = True, unchanged: list | None = None):
    from projectkit import git, packet_dir, write_result

    n = api.dispatch(run, "write", "owner")["attempt"]
    for rel, text in (files or {}).items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if files and commit:
        git(root, "add", "--", *files)
        git(root, "commit", "-q", "-m", f"{run}: write")
    write_result(packet_dir(root, run, "write", n), {}, **({"unchanged": unchanged} if unchanged is not None else {}))
    return api.submit(run, "write")


def _events(root: Path, run: str, etype: str) -> list[dict]:
    import json

    lines = (root / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()
    return [e for e in map(json.loads, lines) if e["type"] == etype]


@pytest.mark.slow
def test_a_bundle_belongs_to_a_named_body_of_work_in_a_directory_of_its_own(tmp_path):
    """B1, B2: never the root, never overlapping another bundle, and only in a named workstream."""
    from baton.packet import EngineError

    api, root = _api(tmp_path)
    with pytest.raises(EngineError) as e:
        api.start("book", {"title": "Draft"})
    assert e.value.code == "bundle.needs_workstream" and "manuscript" in str(e.value)
    with pytest.raises(EngineError) as e:
        api.workstream_set("writing", NOTE, name="the writing", recipe="book", paths={"book": "."})
    assert e.value.code == "bundle.path"
    api.workstream_set("writing", NOTE, name="the writing", recipe="book")
    with pytest.raises(EngineError) as e:
        api.workstream_set("notes", NOTE, name="the notes", recipe="book", paths={"book": "book/notes"})
    assert e.value.code == "bundle.overlap" and "the writing" in str(e.value)
    api.workstream_set("sequel", NOTE, name="the sequel", recipe="book", paths={"book": "sequel"})


@pytest.mark.slow
def test_a_bundle_is_accepted_as_one_tree_and_carried_on(tmp_path):
    """Criteria 1, 2, 10: the first accepted snapshot establishes the bundle; a version is its directory's tree at a
    commit, kept by a ref; an edit elsewhere is not a change; a run that changes nothing says why."""
    from projectkit import git

    api, root = _api(tmp_path)
    api.workstream_set("writing", NOTE, name="the writing", recipe="book")
    one = api.start(None, {"title": "Draft one"}, workstream="writing")["run_id"]

    # Uncommitted work is not a version: commit first (a counted retry).
    out = _write(api, root, one, {"book/outline.md": "# Outline\n", "book/ch1.md": "# One\n"}, commit=False)
    assert out["outcome"] == "retry" and "bundle.uncommitted" in out["reasons"][0]
    git(root, "add", "book")
    git(root, "commit", "-q", "-m", "draft one")
    assert _write(api, root, one)["outcome"] == "passed"
    (est,) = _events(root, one, "bundle_established")
    assert est["data"] == {"bundle": "manuscript", "path": "book", "role": "manuscript", "steward": "writing"}
    (acc,) = _events(root, one, "bundle_accepted")
    tree1 = git(root, "rev-parse", "HEAD:book").strip()
    assert acc["data"]["tree"] == tree1 and acc["data"]["version"] == 1 and "base_tree" not in acc["data"]
    assert git(root, "rev-parse", "refs/baton/bundles/manuscript/v1").strip() == acc["data"]["commit"]
    assert git(root, "rev-parse", f"{acc['data']['commit']}:book").strip() == tree1
    assert api.status(one)["state"] == "completed"
    (b,) = api.bundles()["bundles"]
    assert b["id"] == "manuscript" and b["path"] == "book" and b["steward"] == {"workstream": "writing", "name": "the writing"}
    assert b["versions"] == 1 and b["accepted"]["tree"] == tree1 and b["state"] == "unchanged"
    assert api.documents()["documents"] == []  # a bundle is not a project document

    # An edit elsewhere in the repository is not a change to the bundle; the next run says why it changed nothing.
    (root / "README.md").write_text("# A book, retitled\n", encoding="utf-8")
    git(root, "commit", "-q", "-am", "readme")
    two = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    (bound,) = _events(root, two, "project_input_bound")
    assert bound["data"]["bound_by"] == "continuity" and bound["data"]["bundle"]["tree"] == tree1
    out = _write(api, root, two)
    assert out["outcome"] == "retry" and any("declare it unchanged" in r for r in out["reasons"])
    assert _write(api, root, two, unchanged=[{"role": "manuscript", "reason": "Nothing to revise yet."}])["outcome"] == "passed"
    assert _events(root, two, "bundle_accepted") == [] and _events(root, two, "output_unchanged")[0]["data"]["role"] == "manuscript"

    # A revision is the next version, recorded against the one the run started from.
    three = api.start(None, {"title": "Draft three"}, workstream="writing")["run_id"]
    assert _write(api, root, three, {"book/ch1.md": "# One, revised\n"})["outcome"] == "passed"
    (acc,) = _events(root, three, "bundle_accepted")
    assert acc["data"]["version"] == 2 and acc["data"]["base_tree"] == tree1 and acc["data"]["tree"] != tree1
    assert _events(root, three, "bundle_established") == []
    assert git(root, "rev-parse", "refs/baton/bundles/manuscript/v2").strip() == acc["data"]["commit"]

    # The living directory against the accepted tree.
    (root / "book" / "ch2.md").write_text("# Two\n", encoding="utf-8")
    assert api.bundles()["bundles"][0]["state"] == "edited"


# ---------------------------------------------------------------------------
# Slice 2: consumers pin a version (criteria 3, 11; B7)
# ---------------------------------------------------------------------------

WHOLE = {"role": "manuscript", "description": "The book to edit", "bundle": True}
ONE = {"role": "outline", "description": "The outline approved with it", "bundle": True, "file": "outline.md"}


def _reader(root: Path) -> Path:
    """read (no workspace) reads the whole manuscript and its outline, pinned."""
    step = {"id": "read", "output_schema": "schemas/out.json",
            "inputs": [{"name": "manuscript", "from": "project.manuscript"}, {"name": "outline", "from": "project.outline"}]}
    return make_recipe(root, [step], schemas={"out.json": OBJ}, id="reader", project_inputs=[WHOLE, ONE],
                       run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


def _manifest(root: Path, run: str, step: str, n: int) -> dict:
    import json

    from projectkit import packet_dir

    return json.loads((packet_dir(root, run, step, n) / "manifest.json").read_text(encoding="utf-8"))


@pytest.mark.slow
def test_a_reader_gets_exactly_the_version_it_pinned(tmp_path, monkeypatch):
    """Criterion 3: a whole bundle, or one file of it, bound at an accepted version, reaches the step exactly, from git,
    whatever is being written meanwhile. Criterion 11: a newer version is reported, never applied."""
    from baton import bundles
    from baton.packet import EngineError
    from projectkit import git, packet_dir

    api, root = _api(tmp_path)
    api.vendor(str(_reader(tmp_path / "reader")))
    api.workstream_set("writing", NOTE, name="the writing", recipe="book")
    w1 = api.start(None, {"title": "Draft one"}, workstream="writing")["run_id"]
    assert _write(api, root, w1, {"book/outline.md": "# Outline v1\n", "book/ch1.md": "# One v1\n"})["outcome"] == "passed"
    tree1 = git(root, "rev-parse", "HEAD:book").strip()

    rd = api.start("reader", {"title": "Edit draft one"})["run_id"]
    with pytest.raises(EngineError) as e:
        api.bind(rd, "manuscript", ["book@2"], NOTE)
    assert e.value.code == "bind.bundle_version"
    with pytest.raises(EngineError) as e:
        api.bind(rd, "manuscript", ["nowhere"], NOTE)
    assert e.value.code == "bind.not_a_bundle"
    whole = api.bind(rd, "manuscript", ["book"], "Edit the first draft.")
    assert whole["bundle"]["version"] == 1 and whole["bundle"]["tree"] == tree1
    one = api.bind(rd, "outline", ["manuscript@1"], "Against the outline approved with it.")
    assert one["bundle"]["file"] == "outline.md" and len(one["bundle"]["sha256"]) == 64

    # The writer accepts draft two and is midway through draft three: the reader still gets draft one.
    w2 = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    assert _write(api, root, w2, {"book/ch1.md": "# One v2\n", "book/outline.md": "# Outline v2\n"})["outcome"] == "passed"
    (root / "book" / "ch1.md").write_text("# One, half-way to v3\n", encoding="utf-8")
    n = api.dispatch(rd, "read", "owner")["attempt"]
    pdir = packet_dir(root, rd, "read", n)
    assert (pdir / "inputs/manuscript/ch1.md").read_text(encoding="utf-8") == "# One v1\n"
    assert (pdir / "inputs/manuscript/outline.md").read_text(encoding="utf-8") == "# Outline v1\n"
    assert (pdir / "inputs/outline.md").read_text(encoding="utf-8") == "# Outline v1\n"
    inputs = {i["name"]: i for i in _manifest(root, rd, "read", n)["inputs"]}
    assert inputs["manuscript"]["kind"] == "dir" and inputs["manuscript"]["files"] == 2
    assert inputs["manuscript"]["source"]["tree"] == tree1 and inputs["manuscript"]["source"]["version"] == 1
    assert inputs["outline"]["kind"] == "file" and inputs["outline"]["source"]["file"] == "outline.md"
    text = (pdir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "Folder: `inputs/manuscript/` (2 files)" in text and "this is a copy, and changes to it go nowhere" in text

    changes = {c["role"]: c for c in api.status(rd)["upstream_changes"]}
    assert changes["manuscript"]["change"] == "newer_version" and changes["manuscript"]["bundle"] == "manuscript"
    assert (changes["manuscript"]["bound_version"], changes["manuscript"]["current_version"]) == (1, 2)
    assert changes["outline"]["file"] == "outline.md"
    assert [b["version"] for b in api.status(rd)["project_inputs"][0]["bound"]] == [1]  # reported only

    # A version whose objects this repository lacks is refused, naming the ref to fetch.
    monkeypatch.setattr(bundles, "has_object", lambda root, sha: False)
    rd2 = api.start("reader", {"title": "Again"})["run_id"]
    api.bind(rd2, "manuscript", ["book"], NOTE)
    api.bind(rd2, "outline", ["book"], NOTE)
    with pytest.raises(EngineError) as e:
        api.dispatch(rd2, "read", "owner")
    assert e.value.code == "bundle.objects_missing" and "refs/baton/bundles/manuscript/v2" in str(e.value)


@pytest.mark.slow
def test_a_body_of_work_reads_another_ones_bundle(tmp_path):
    """Criteria 3, 11: a standing binding from the steward's bundle binds its latest version at each start; a newer one
    is shown beside the one used."""
    api, root = _api(tmp_path)
    api.vendor(str(_reader(tmp_path / "reader")))
    api.workstream_set("writing", NOTE, name="the writing", recipe="book")
    w1 = api.start(None, {"title": "Draft one"}, workstream="writing")["run_id"]
    assert _write(api, root, w1, {"book/outline.md": "# Outline v1\n", "book/ch1.md": "# One\n"})["outcome"] == "passed"
    api.workstream_set("editing", NOTE, name="the editing", recipe="reader",
                       bind={"manuscript": {"from": "writing.manuscript"}, "outline": {"from": "writing.manuscript"}})
    ed = api.start(None, {"title": "Edit"}, workstream="editing")["run_id"]
    roles = {r["role"]: r for r in api.status(ed)["project_inputs"]}
    assert roles["manuscript"]["bound_by"] == "workstream" and roles["manuscript"]["bound"][0]["version"] == 1
    assert roles["outline"]["bound"][0]["file"] == "outline.md"
    (consumes, _) = api.workstreams()["workstreams"][0]["consumes"]
    assert consumes["newer"] is False and consumes["latest"]["bundle"] == "manuscript"
    w2 = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    assert _write(api, root, w2, {"book/ch1.md": "# One, revised\n"})["outcome"] == "passed"
    (consumes, _) = api.workstreams()["workstreams"][0]["consumes"]
    assert consumes["newer"] is True and (consumes["used"]["version"], consumes["latest"]["version"]) == (1, 2)


@pytest.mark.slow
def test_doctor_says_when_the_remote_lacks_a_bundle_version(tmp_path):
    """B7: Baton never pushes; `doctor` says what the remote lacks, and the refspec to push it with. `check` needs no
    network (§13.5), so it does not ask."""
    from baton.check import check
    from projectkit import git

    api, root = _api(tmp_path)
    api.workstream_set("writing", NOTE, name="the writing", recipe="book")
    w1 = api.start(None, {"title": "Draft one"}, workstream="writing")["run_id"]
    assert _write(api, root, w1, {"book/ch1.md": "# One\n"})["outcome"] == "passed"
    assert "bundle_refs_unpushed" not in api.doctor(run_noop=False)  # no remote: nothing to say
    bare = tmp_path / "remote.git"
    git(tmp_path, "init", "-q", "--bare", str(bare))
    git(root, "remote", "add", "origin", str(bare))
    out = api.doctor(run_noop=False)
    assert out["bundle_refs_unpushed"] == {"remote": "origin", "refs": ["refs/baton/bundles/manuscript/v1"]}
    assert any("refs/baton/*:refs/baton/*" in w for w in out["warnings"])
    assert not any(i.code.startswith("bundle.") for i in check(root))
    git(root, "push", "-q", "origin", "refs/baton/*:refs/baton/*")
    assert "bundle_refs_unpushed" not in api.doctor(run_noop=False)


@pytest.mark.not_slow("builds messages from a packet on disk")
def test_an_api_worker_reads_each_file_of_a_bundle(tmp_path):
    import json

    from baton.worker_runner import build_messages

    pdir = tmp_path / "packet"
    (pdir / "inputs/manuscript/chapters").mkdir(parents=True)
    (pdir / "inputs/manuscript/outline.md").write_text("# Outline\n", encoding="utf-8")
    (pdir / "inputs/manuscript/chapters/one.md").write_text("# One\n", encoding="utf-8")
    (pdir / "INSTRUCTIONS.md").write_text("Do it.\n", encoding="utf-8")
    (pdir / "manifest.json").write_text(json.dumps({"inputs": [{"name": "manuscript", "kind": "dir", "path": "inputs/manuscript/"}]}), encoding="utf-8")
    user = build_messages(pdir)[1]["content"]
    assert "Contents of `inputs/manuscript/chapters/one.md`" in user and "# Outline" in user


# ---------------------------------------------------------------------------
# Slice 3: one steward, write grants and the bundle gate (criteria 4, 5; B4, B5)
# ---------------------------------------------------------------------------


def _notes(root: Path, publish_to: str | None = None) -> Path:
    """jot (workspace: write) keeps no bundle; it may publish a note."""
    step = {"id": "jot", "output_schema": "schemas/out.json", "workspace": "write",
            "requires": {"capabilities": ["structured_output", "repo_workspace"]}}
    if publish_to:
        step["artifacts"] = [{"name": "note", "publish": {"to": publish_to}}]
    return make_recipe(root, [step], schemas={"out.json": OBJ}, id="notes" if not publish_to else "notes-pub",
                       run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


def _established(tmp_path: Path):
    api, root = _api(tmp_path)
    api.workstream_set("writing", NOTE, name="the writing", recipe="book")
    w1 = api.start(None, {"title": "Draft one"}, workstream="writing")["run_id"]
    assert _write(api, root, w1, {"book/outline.md": "# Outline\n", "book/ch1.md": "# One\n"})["outcome"] == "passed"
    return api, root


@pytest.mark.slow
def test_only_the_steward_writes_a_bundle_under_a_grant(tmp_path):
    """Criterion 4: the steward's run takes a write grant at its first write step; another workstream's run is refused."""
    from baton.packet import EngineError

    api, root = _established(tmp_path)
    w2 = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    api.dispatch(w2, "write", "owner")
    (grant,) = _events(root, w2, "role_lease_acquired")
    assert grant["data"] == {"role": "manuscript", "path": "book", "grant": True, "bundle": "manuscript", "version": 1}
    w3 = api.start(None, {"title": "Draft three"}, workstream="writing")["run_id"]
    out = api.dispatch(w3, "write", "owner")  # one writer at a time
    assert out["waiting_on_lease"][0]["run"] == w2

    api.workstream_set("writing", NOTE, remove=True)
    api.workstream_set("rival", NOTE, name="the rival", recipe="book")
    with pytest.raises(EngineError) as e:
        api.start(None, {"title": "Rewrite"}, workstream="rival")
    assert e.value.code == "bundle.not_steward" and "writing" in str(e.value)


@pytest.mark.slow
def test_a_stray_write_into_a_bundle_is_set_aside(tmp_path):
    """B5: another run's write step that changes the bundle escalates; its change is kept under a recovery ref, and the
    bundle is put back."""
    from projectkit import git, packet_dir, write_result

    api, root = _established(tmp_path)
    api.vendor(str(_notes(tmp_path / "notes")))
    run = api.start("notes", {"title": "Jot"})["run_id"]
    n = api.dispatch(run, "jot", "owner")["attempt"]
    (root / "book" / "ch1.md").write_text("# One, scribbled on\n", encoding="utf-8")
    (root / "scratch.md").write_text("mine\n", encoding="utf-8")
    write_result(packet_dir(root, run, "jot", n), {})
    out = api.submit(run, "jot")
    assert out["outcome"] == "escalated" and "holds no write grant" in out["reasons"][0]
    (mod,) = _events(root, run, "bundle_path_modified")
    assert mod["data"]["changed"] == ["book/ch1.md"]
    (rec,) = _events(root, run, "bundle_recovered")
    ref = rec["data"]["ref"]
    assert ref == f"refs/baton/recovery/{run}/{n}" and rec["data"]["cause"] == "no_grant"
    assert git(root, "show", f"{ref}:book/ch1.md") == "# One, scribbled on\n"
    assert (root / "book" / "ch1.md").read_text(encoding="utf-8") == "# One\n" and (root / "scratch.md").is_file()
    assert api.bundles()["bundles"][0]["state"] == "unchanged"


@pytest.mark.slow
def test_edits_outside_any_grant_wait_for_the_owner(tmp_path):
    """B4: a change to a bundle with no grant covering it holds work that writes until the owner keeps it as a version or
    sets it aside."""
    from baton.packet import EngineError
    from projectkit import git

    api, root = _established(tmp_path)
    (root / "book" / "ch1.md").write_text("# One, edited by hand\n", encoding="utf-8")
    w2 = api.start(None, {"title": "Draft two"}, workstream="writing")["run_id"]
    with pytest.raises(EngineError) as e:
        api.dispatch(w2, "write", "owner")
    assert e.value.code == "dispatch.bundle_edited" and "book/ch1.md" in str(e.value)
    assert _events(root, w2, "role_lease_acquired") == []  # no grant taken
    (p,) = [d for d in api.status(w2)["pending_decisions"] if d["kind"] == "bundle_edited"]
    assert p["ref"] == "bundle:manuscript" and [o["decision"] for o in p["options"]] == ["accept", "set_aside"]

    api.decide(w2, "bundle:manuscript", "set_aside", "Not mine to keep.")
    (rec,) = _events(root, w2, "bundle_recovered")
    assert rec["data"]["ref"] == "refs/baton/recovery/outside/manuscript/1"
    assert git(root, "show", "refs/baton/recovery/outside/manuscript/1:book/ch1.md") == "# One, edited by hand\n"
    assert (root / "book" / "ch1.md").read_text(encoding="utf-8") == "# One\n"

    (root / "book" / "ch2.md").write_text("# Two, by hand\n", encoding="utf-8")
    api.decide(w2, "bundle:manuscript", "accept", "Keep my chapter two.")
    (acc,) = _events(root, w2, "bundle_accepted")
    assert acc["data"]["source"] == "owner" and acc["data"]["version"] == 2
    assert git(root, "rev-parse", "HEAD:book").strip() == acc["data"]["tree"]
    assert api.bundles()["bundles"][0]["versions"] == 2
    api.dispatch(w2, "write", "owner")  # nothing holds it now
    assert _events(root, w2, "role_lease_acquired")[0]["data"]["version"] == 2


@pytest.mark.slow
def test_a_document_inside_a_bundle_has_no_producer_of_its_own(tmp_path):
    """Criterion 5: no publication or record inside a bundle, and no attestation of a file in one."""
    from baton.packet import EngineError

    api, root = _established(tmp_path)
    api.vendor(str(_notes(tmp_path / "notes-pub", "{{ paths.book }}/notes/{{ run.slug }}.md")))
    with pytest.raises(EngineError) as e:
        api.start("notes-pub", {"title": "Margin"})
    assert e.value.code == "bundle.document_inside" and "book/notes/margin.md" in str(e.value)
    with pytest.raises(EngineError) as e:
        api.attest("book/ch1.md", "This chapter is good.")
    assert e.value.code == "attest.in_bundle"
