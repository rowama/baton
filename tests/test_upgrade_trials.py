"""Change 2026-12-upgrade-obligations, Slice 6: the trial, end to end over the CLI.

A project has two bodies of work: the firmware keeps its notes and its plan, and the app reads the firmware's notes.
Version 2 of the firmware's process renames the notes to a journal and raises the plan's format. Vendoring it stops
and the report names the app and the firmware job still on version 1; the owner approves. That old job's plan, in the
older format, fails the record_format gate and the owner abandons it. The app keeps reading the journal through the
old name. Then the firmware goes back to version 1, and the report names the plan version it could recover."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
import yaml

from projectkit import Cli, git, make_git_project, make_home, packet_dir, write_result
from runkit import OBJ, make_recipe

pytestmark = pytest.mark.slow

PROFILE = """\
owner:
  adapter: manual
  vendor: human
  person: owner
  capabilities: [human_judgment, structured_output, long_form_writing, technical_reasoning, file_write, repo_workspace]
  tier: strong
"""
RUN_INPUTS = {"type": "object", "properties": {"title": {"type": "string"}}}


def _firmware(root: Path, version: int) -> Path:
    """Keeps the notes and the plan; version 2 calls the notes the journal and raises the plan to format 2."""
    notes = "journal" if version == 2 else "notes"
    ins = [{"role": notes, "description": "What the firmware does now", "required": False},
           {"role": "plan", "description": "The build plan", "required": False}]
    outs = [{"role": notes, "description": "What the firmware does now", "from": "steps.draft.artifacts.notes", "standing": True},
            {"role": "plan", "description": "The build plan", "from": "steps.draft.artifacts.plan", "standing": True}]
    if version == 2:
        ins[0]["renamed_from"] = outs[0]["renamed_from"] = ["notes"]
        outs[1]["format"], ins[1]["formats"] = 2, [1, 2]
    draft = {"id": "draft", "output_schema": "schemas/out.json",
             "inputs": [{"name": "notes", "from": f"project.{notes}", "required": False},
                        {"name": "plan", "from": "project.plan", "required": False}],
             "artifacts": [{"name": "notes", "required": True, "media_type": "text/markdown", "publish": {"to": "{{ paths.docs }}/notes.md"}},
                           {"name": "plan", "required": True, "media_type": "text/markdown", "publish": {"to": "{{ paths.docs }}/plan.md"}}]}
    return make_recipe(root, [draft], schemas={"out.json": OBJ}, project_inputs=ins, project_outputs=outs, id="firmware",
                       version=version, run_inputs=RUN_INPUTS)


def _app(root: Path) -> Path:
    read = {"id": "read", "output_schema": "schemas/out.json", "inputs": [{"name": "notes", "from": "project.notes"}]}
    return make_recipe(root, [read], schemas={"out.json": OBJ}, id="app", run_inputs=RUN_INPUTS,
                       project_inputs=[{"role": "notes", "description": "What the firmware does", "required": True}])


def _project(tmp_path: Path) -> tuple[Cli, Path]:
    root = make_git_project(tmp_path / "device")
    (root / "README.md").write_text("# A device\n", encoding="utf-8")
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "start")
    cli = Cli(root, make_home(tmp_path / "home", PROFILE))
    cli.run("init", str(root))
    py = root / ".baton" / "project.yaml"
    cfg = yaml.safe_load(py.read_text(encoding="utf-8"))
    cfg.setdefault("paths", {})["docs"] = "docs"
    py.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    cli.run("vendor", str(_firmware(tmp_path / "firmware-v1", 1)))
    cli.run("vendor", str(_app(tmp_path / "app")))
    git(root, "add", "-A")
    git(root, "commit", "-q", "-m", "Adopt Baton")
    return cli, root


def _job(cli: Cli, workstream: str, title: str) -> str:
    out = cli("start", "--workstream", workstream, "--inputs", json.dumps({"title": title}), expect=None).payload
    assert "run_id" in out, out
    return out["run_id"]


def _hand_in(cli: Cli, root: Path, run: str, notes: str, plan: str) -> dict:
    """The firmware job, by hand: write both documents and hand in the result."""
    n = cli.run("dispatch", run, "draft", "--worker", "owner")["attempt"]
    pdir = packet_dir(root, run, "draft", n)
    arts = pdir.parent / "result" / "artifacts"
    arts.mkdir(parents=True, exist_ok=True)
    (arts / "notes.md").write_text(notes, encoding="utf-8")
    (arts / "plan.md").write_text(plan, encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "notes", "path": "artifacts/notes.md"}, {"name": "plan", "path": "artifacts/plan.md"}])
    return cli("submit", run, "draft", expect=None).payload


def _events(root: Path, run: str) -> list[dict]:
    path = root / ".baton" / "runs" / run / "events.jsonl"
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def test_the_upgrade_trial(tmp_path):
    from baton.obligations import text

    cli, root = _project(tmp_path)
    cli.run("workstream", "set", "firmware", "--recipe", "firmware", "--name", "the firmware", "--note", "Name it.")
    cli.run("workstream", "set", "app", "--recipe", "app", "--name", "the app", "--bind-from", "notes=firmware.notes",
            "--note", "The app reads the firmware's notes.")
    first = _job(cli, "firmware", "First")
    assert _hand_in(cli, root, first, "# Notes\n", "# Plan\n")["outcome"] == "passed"
    old = _job(cli, "firmware", "Still on version 1")  # keeps version 1 while the next is adopted

    # Vendoring version 2 stops, and the report names who is affected.
    v2 = str(_firmware(tmp_path / "firmware-v2", 2))
    seen = cli.run("obligations", "--source", v2)
    stopped = cli.run("vendor", v2, expect=4)
    assert stopped["needs_owner"] and not stopped["changed"]
    obl = stopped["obligations"]
    assert obl["workstreams"] == seen["workstreams"]
    (w,) = obl["workstreams"]
    assert (w["workstream"], w["name"], w["from"], w["to"]) == ("firmware", "the firmware", "firmware@1", "firmware@2")
    recs = {r["role"]: r for r in w["records"]}
    assert recs["journal"]["was"] == "notes" and recs["journal"]["changes"] == ["renamed"]
    assert [c["workstream"] for c in recs["journal"]["consumers"]] == ["app"]
    assert recs["plan"]["changes"] == ["format_changed"] and recs["plan"]["review"]
    assert {wr["run"] for wr in recs["plan"]["writers"]} == {old}
    words = text(obl)
    assert "the app" in words and old in words

    done = cli.run("vendor", v2, "--approved", "--note", "Yes: call them the journal, and the new plan format.")
    assert done["changed"] and done["decision_id"]

    # The next firmware job writes the plan in format 2.
    third = _job(cli, "firmware", "Third")
    assert _hand_in(cli, root, third, "# Journal\n", "# Plan, format 2\n")["outcome"] == "passed"
    docs = {d["path"]: d for d in cli.run("documents")["documents"]}
    assert docs["docs/plan.md"].get("format") == 2

    # The old job would write the plan in format 1 over it: the record_format gate stops it.
    held = _hand_in(cli, root, old, "# Old notes\n", "# Old plan\n")
    assert held["outcome"] == "escalated"
    (older,) = [e["data"] for e in _events(root, old) if e["type"] == "record_format_older"]
    assert (older["role"], older["run_format"], older["latest_format"]) == ("plan", 1, 2)
    assert (root / "docs" / "plan.md").read_text(encoding="utf-8") == "# Plan, format 2\n"
    gone = cli.run("abandon", old, "--reason", "Drop it; the new plan replaces it.", expect=None)  # 4: lists the escalation
    assert gone["state"] == "abandoned"

    # The app still reads the firmware's notes, now its journal, through the old name.
    (app,) = [x for x in cli.run("workstreams")["workstreams"] if x["id"] == "app"]
    (consumes,) = app["consumes"]
    assert consumes["via_alias"] == "firmware.journal" and consumes["from"] == "firmware.notes"
    reading = _job(cli, "app", "Read")
    (bound,) = [p for p in cli.run("status", reading)["project_inputs"] if p["role"] == "notes"]
    assert [d["path"] for d in bound["bound"]] == ["docs/notes.md"]

    # Going back to version 1: the report names the plan version 1 can still read.
    back = cli.run("obligations", "firmware@1", "--workstream", "firmware")
    (w,) = back["workstreams"]
    assert w["reverting"]
    (plan,) = [r for r in w["records"] if r["role"] == "plan"]
    assert "version 1 is in a format it reads and could be recovered" in text(back)
    cli.run("workstream", "set", "firmware", "--recipe", "firmware@1", "--note", "Go back.", expect=4)
    cli.run("workstream", "set", "firmware", "--recipe", "firmware@1", "--note", "Go back to version 1.", "--approved")
    assert yaml.safe_load((root / ".baton" / "project.yaml").read_text(encoding="utf-8"))["workstreams"]["firmware"]["recipe"] == "firmware@1"
