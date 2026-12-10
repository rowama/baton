"""Change 2026-12-bundles, Slice 7: version 2's two trials, end to end over the CLI, on the fixtures
``tests/fixtures/recipes/manuscript`` (a book's outline and chapters kept as one bundle) and
``tests/fixtures/recipes/manuscript-review`` (an editor reading one accepted draft).

- The manuscript: concept development establishes an outline and two chapters and hands them to writing; an editor
  pinned to draft one keeps receiving it while writing accepts a revision, and is told of the newer one.
- The interrupted writer: the writer stops mid-edit; the owner looks at the grant, keeps its edits, revokes it with
  their word that it stopped, and the work goes to the next job; the old job comes back and is refused, and what it
  committed meanwhile is the owner's to decide."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from projectkit import Cli, git, make_git_project, make_home, packet_dir, write_result

pytestmark = pytest.mark.slow

ROOT = Path(__file__).resolve().parents[1]
FIXTURES = ROOT / "tests" / "fixtures" / "recipes"
PROFILE = """\
owner:
  adapter: manual
  vendor: human
  person: owner
  capabilities: [human_judgment, structured_output, long_form_writing, technical_reasoning, file_write, repo_workspace]
  tier: strong
"""


def _project(tmp_path: Path) -> tuple[Cli, Path]:
    root = make_git_project(tmp_path / "novel")
    (root / "README.md").write_text("# A novel\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    cli = Cli(root, make_home(tmp_path / "home", PROFILE))
    cli.run("init", str(root))
    py = root / ".baton" / "project.yaml"
    cfg = yaml.safe_load(py.read_text(encoding="utf-8"))
    cfg.setdefault("paths", {})["book"] = "book"
    py.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    cli.run("vendor", str(FIXTURES / "manuscript"))
    cli.run("vendor", str(FIXTURES / "manuscript-review"))
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "Adopt Baton")
    return cli, root


def _files(root: Path, files: dict[str, str], *, commit: str | None) -> None:
    for rel, text in files.items():
        (root / rel).parent.mkdir(parents=True, exist_ok=True)
        (root / rel).write_text(text, encoding="utf-8")
    if commit:
        git(root, "add", "--", *files)
        git(root, "commit", "-q", "-m", commit)


def _job(cli: Cli, workstream: str, title: str) -> str:
    return cli("start", "--workstream", workstream, "--inputs", json.dumps({"title": title}), expect=None).payload["run_id"]  # 4: owner owed


def _draft(cli: Cli, root: Path, run: str, files: dict[str, str]) -> dict:
    """The writer's job, by hand: take the grant, write and commit the files, hand in the result."""
    n = cli.run("dispatch", run, "draft", "--worker", "owner")["attempt"]
    _files(root, files, commit=f"{run}: draft")
    write_result(packet_dir(root, run, "draft", n), {})
    return cli("submit", run, "draft", expect=None).payload  # exit 4 when the owner must decide


def _refused(cli: Cli, *args: str) -> dict:
    res = cli(*args, expect=None)
    assert res.exit_code != 0, f"baton {' '.join(args)} was not refused: {res.stdout}"
    return res.payload


def _bundle(cli: Cli) -> dict:
    (b,) = cli.run("bundles")["bundles"]
    return b


def _concept_then_writing(cli: Cli, root: Path) -> None:
    """Concept development establishes the outline and two chapters, accepted by the owner, then hands them on."""
    cli.run("workstream", "set", "concept", "--recipe", "manuscript", "--name", "the concept work", "--note", "The book's idea and shape.")
    cli.run("workstream", "set", "writing", "--recipe", "manuscript", "--name", "the writing", "--note", "Drafting the chapters.")
    c1 = _job(cli, "concept", "Concept")
    out = _draft(cli, root, c1, {"book/outline.md": "# Outline\n1. Arrival\n2. The storm\n",
                                 "book/ch1.md": "# Arrival\nDraft one.\n", "book/ch2.md": "# The storm\nDraft one.\n"})
    assert out["outcome"] == "needs_human"  # the owner checks the first outline
    cli.run("decide", c1, "draft", "approve", "--note", "Yes, that's the shape of it.")
    b = _bundle(cli)
    assert (b["id"], b["path"], b["versions"], b["steward"]["name"]) == ("manuscript", "book", 1, "the concept work")
    assert b["accepted"]["tree"] == git(root, "rev-parse", "HEAD:book").strip()
    out = cli.run("handover", "manuscript", "--to", "writing", "--note", "The outline is settled; writing takes it from here.")
    assert (out["from"], out["to"]) == ("concept", "writing")
    assert _bundle(cli)["steward"]["name"] == "the writing"
    assert _refused(cli, "start", "--workstream", "concept", "--inputs", json.dumps({"title": "More concept"}))["error"] == "bundle.not_steward"


def test_the_manuscript_trial(tmp_path):
    cli, root = _project(tmp_path)
    _concept_then_writing(cli, root)
    draft_one = git(root, "rev-parse", "HEAD:book").strip()

    # An editor pinned to draft one: the whole manuscript, and the outline approved with it.
    ed = cli.run("start", "manuscript-review", "--inputs", json.dumps({"title": "Edit draft one"}))["run_id"]
    assert cli.run("bind", ed, "manuscript", "manuscript@1", "--note", "Review the first draft.")["bundle"]["tree"] == draft_one
    assert cli.run("bind", ed, "outline", "manuscript@1", "--note", "Against its outline.")["bundle"]["file"] == "outline.md"

    # Writing accepts a revision, and is half-way through the next.
    w1 = _job(cli, "writing", "Revise chapter one")
    assert _draft(cli, root, w1, {"book/ch1.md": "# Arrival\nDraft two.\n"})["outcome"] == "passed"
    assert _bundle(cli)["versions"] == 2
    (root / "book" / "ch2.md").write_text("# The storm\nHalf-way to draft two.\n", encoding="utf-8")

    n = cli.run("dispatch", ed, "review", "--worker", "owner")["attempt"]
    pdir = packet_dir(root, ed, "review", n)
    assert (pdir / "inputs" / "manuscript" / "ch1.md").read_text(encoding="utf-8") == "# Arrival\nDraft one.\n"
    assert (pdir / "inputs" / "manuscript" / "ch2.md").read_text(encoding="utf-8") == "# The storm\nDraft one.\n"
    assert (pdir / "inputs" / "outline.md").read_text(encoding="utf-8").startswith("# Outline")
    changes = {c["role"]: c for c in cli.run("status", ed)["upstream_changes"]}
    assert (changes["manuscript"]["bound_version"], changes["manuscript"]["current_version"]) == (1, 2)
    write_result(pdir, {"notes": "Chapter two drifts from the outline."})
    assert cli.run("submit", ed, "review")["outcome"] == "passed"
    assert git(root, "rev-parse", "refs/baton/bundles/manuscript/v1^{tree}").strip() != ""  # each version stays reachable


def test_the_interrupted_writer_trial(tmp_path):
    cli, root = _project(tmp_path)
    _concept_then_writing(cli, root)

    # The writer stops mid-edit, with chapter two half rewritten.
    w1 = _job(cli, "writing", "Rewrite the storm")
    cli.run("dispatch", w1, "draft", "--worker", "owner")
    (root / "book" / "ch2.md").write_text("# The storm\nRewritten, half-way.\n", encoding="utf-8")

    # The owner looks: who holds it, what changed, whether the writer can be seen.
    g = _bundle(cli)["grant"]
    assert g["holder"]["run"] == w1 and g["writer"] == "unknown" and g["edits_since_accepted"] == ["book/ch2.md"]
    assert _refused(cli, "grant", "manuscript", "revoke", "--note", "Take it back.")["error"] == "grant.writer_unknown"
    kept = cli.run("grant", "manuscript", "recover", "--note", "Keep a copy of what it has.")["recovery_ref"]
    assert git(root, "show", f"{kept}:book/ch2.md") == "# The storm\nRewritten, half-way.\n"
    out = cli.run("grant", "manuscript", "revoke", "--stopped", "--note", "The writer's session ended; it has stopped.")
    assert out["recovery_ref"] == kept and (root / "book" / "ch2.md").read_text(encoding="utf-8") == "# The storm\nDraft one.\n"
    assert _bundle(cli)["grant"] is None and [r["ref"] for r in _bundle(cli)["recovery"]] == [kept]

    # The old job was not stopped after all: it finishes, commits and hands in. Refused; nothing accepted.
    _files(root, {"book/ch2.md": "# The storm\nRewritten by the old job.\n"}, commit="old job: the storm")
    write_result(packet_dir(root, w1, "draft", 1), {})
    late = cli("submit", w1, "draft", expect=None).payload
    assert late["outcome"] == "refused" and late["code"] == "bundle.grant_revoked"
    assert git(root, "show", f"{kept}-returned:book/ch2.md") == "# The storm\nRewritten by the old job.\n"
    assert _bundle(cli)["versions"] == 1

    # Reassigned: the next job waits on the owner's decision about the commit that landed.
    w2 = _job(cli, "writing", "Rewrite the storm, again")
    assert _refused(cli, "dispatch", w2, "draft", "--worker", "owner")["error"] == "dispatch.bundle_edited"
    pending = [d for d in cli("status", w2, expect=4).payload["pending_decisions"] if d["kind"] == "bundle_edited"]  # 4: owner owed
    assert pending and pending[0]["changed"] == ["book/ch2.md"]
    cli.run("decide", w2, "bundle:manuscript", "accept", "--note", "Keep what it wrote; it's good.")
    assert _bundle(cli)["versions"] == 2

    # The recovered copies are the owner's to dispose of; then the next job writes under a new grant.
    cli.run("recovery", kept, "discard", "--note", "Superseded.")
    cli.run("recovery", f"{kept}-returned", "discard", "--note", "Accepted already.")
    assert _bundle(cli)["recovery"] == []
    out = _draft(cli, root, w2, {"book/ch2.md": "# The storm\nDraft three.\n"})
    assert out["outcome"] == "passed" and _bundle(cli)["versions"] == 3
    grants = [e for e in map(json.loads, (root / ".baton" / "runs" / w2 / "events.jsonl").read_text(encoding="utf-8").splitlines())
              if e["type"] == "role_lease_acquired"]
    assert grants[0]["data"]["successor_of"]["run"] == w1
