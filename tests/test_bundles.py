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
