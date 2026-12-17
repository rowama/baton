"""2026-12-program-verdicts: verdicts through real dispatch and intake (§8.10; Decisions 0229, 0232, 0234).

Each test runs the verdict-demo recipe: the owner plays the design and write steps, and the inspector program runs
under the supervisor as any program step does. These spawn processes and build a program environment: ``slow``.
"""

from __future__ import annotations

import hashlib
import json
import shutil
from pathlib import Path

import pytest

from conftest import ROOT
from projectkit import Cli, git, make_git_project, make_home, packet_dir, write_result

VERDICT_DEMO = ROOT / "tests" / "fixtures" / "recipes" / "verdict-demo"
VERDICT_PAIR = ROOT / "tests" / "fixtures" / "recipes" / "verdict-pair"  # two independent checks on one package

FAILS = "import sys\nprint('cannot read the package', file=sys.stderr)\nsys.exit(2)\n"
SILENT = "pass\n"
CONTRADICTS = r'''
import json, sys
from pathlib import Path
out = Path(sys.argv[sys.argv.index("--output") + 1])
report = {"passed": True, "mismatches": [{"id": "round-limit", "description": "Expected 3 rounds, found 6"}], "questions": []}
(out / "output.json").write_text(json.dumps(report), encoding="utf-8")
'''


class Run:
    def __init__(self, tmp_path: Path, *, script: str | None = None, reviewer: bool = False, waivable: bool = False,
                 fixture: Path = VERDICT_DEMO):
        src = tmp_path / "src" / fixture.name
        shutil.copytree(fixture, src)
        if reviewer or waivable:
            import yaml

            data = yaml.safe_load((src / "recipe.yaml").read_text(encoding="utf-8"))
            gate = next(s for s in data["steps"] if s["id"] == "inspect")["gates"][0]
            if reviewer:  # a reviewer settles open items instead of the owner
                (src / "prompts" / "settle.md").write_text("Settle each open item.", encoding="utf-8")
                gate.update(resolve_with="reviewer", reviewer_requires={"capabilities": ["structured_output"], "tier": "standard"},
                            rubric="prompts/settle.md")
            if waivable:  # the recipe allows the owner an exception
                gate["waivable"] = True
            (src / "recipe.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
        if script is not None:
            (src / "programs" / "inspect_package" / "inspect.py").write_text(script, encoding="utf-8")
        self.project = make_git_project(tmp_path / "proj")
        self.home = make_home(tmp_path / "home")
        self.cli = Cli(self.project, self.home)
        self.cli.run("init", str(self.project), "--bare")
        self.cli.run("vendor", str(src), "--approved", "--note", "Yes, use the inspector.")
        git(self.project, "add", "-A")
        git(self.project, "commit", "-qm", "Adopt Baton")
        self.run = self.cli.run("start", fixture.name, "--inputs", json.dumps({"title": "Pkg", "goal": "a three-round package"}))["run_id"]

    def owner(self, step: str, output, attempt: int = 1, **artifacts: str) -> None:
        self.cli("dispatch", self.run, step, "--worker", "owner", expect=None)  # 4 while something else awaits the owner
        pdir = packet_dir(self.project, self.run, step, attempt)
        listed = []
        for name, text in artifacts.items():
            (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
            (pdir.parent / "result" / "artifacts" / f"{name}.json").write_text(text, encoding="utf-8")
            listed.append({"name": name, "path": f"artifacts/{name}.json"})
        write_result(pdir, output, artifacts=listed)
        assert self.cli("submit", self.run, step, expect=None).payload["outcome"] == "passed"

    def up_to_inspect(self, package: dict) -> str:
        self.owner("design", {"rounds": 3})
        text = json.dumps(package)
        self.owner("write", None, package=text)
        return hashlib.sha256(text.encode("utf-8")).hexdigest()

    def inspect(self):
        return self.cli("dispatch", self.run, "inspect", "--worker", "program:inspect_package", "--wait", expect=None)

    def compare(self):
        return self.cli("dispatch", self.run, "compare", "--worker", "program:compare_files", "--wait", expect=None)

    def events(self) -> list[dict]:
        p = self.project / ".baton" / "runs" / self.run / "events.jsonl"
        return [json.loads(line) for line in p.read_text(encoding="utf-8").splitlines()]

    def last(self, etype: str, step: str = "inspect") -> dict:
        return [e for e in self.events() if e["type"] == etype and e["step_path"] == step][-1]

    def has(self, etype: str, step: str) -> bool:
        return any(e["type"] == etype and e["step_path"] == step for e in self.events())


def _answers(rec: dict) -> tuple[str, str, str, str]:
    return rec["execution"], rec["report"], rec["verdict"], rec["clearance"]


@pytest.mark.slow
def test_a_failed_inspector_gives_no_verdict_and_charges_no_writer(tmp_path):
    r = Run(tmp_path, script=FAILS)
    r.up_to_inspect({"rounds": 3})
    assert r.inspect().payload["outcome"] == "escalated"
    rec = r.last("verdict_recorded")["data"]
    assert _answers(rec) == ("failed", "untrusted", "unknown", "none")
    assert r.last("step_escalated")["data"]["reason"] == "worker_failed"  # Decision 0180: the inspector's failure, not the package's
    assert [e["type"] for e in r.events() if e["step_path"] == "write"][-1] == "step_passed"  # the writer is untouched


@pytest.mark.slow
@pytest.mark.parametrize("script, report, says", [
    (SILENT, "missing", "without writing output.json"),
    (CONTRADICTS, "invalid", "passed is true but mismatches lists 1 defect(s)"),
], ids=["no-report", "contradictory"])
def test_an_unusable_report_holds_the_inspector_and_names_the_problem(tmp_path, script, report, says):
    r = Run(tmp_path, script=script)
    r.up_to_inspect({"rounds": 6})
    assert r.inspect().payload["outcome"] == "escalated"
    rec = r.last("verdict_recorded")["data"]
    assert _answers(rec) == ("succeeded", report, "unknown", "none")
    assert any(says in p for p in rec["problems"])
    rejected = r.last("result_rejected")["data"]
    assert "worker_status" not in rejected and any(says in p for p in rejected["reasons"])  # a report problem, not a worker failure
    assert not r.has("step_passed", "inspect") and not r.has("step_ready", "release")


@pytest.mark.slow
@pytest.mark.parametrize("package, answers, defects, unresolved", [
    ({"rounds": 6}, ("succeeded", "valid", "failed", "blocked"), ["round-limit"], []),
    ({"rounds": 6, "open": ["wording"]}, ("succeeded", "valid", "failed", "blocked"), ["round-limit"], ["wording"]),
    ({"rounds": 3, "open": ["wording"]}, ("succeeded", "valid", "passed", "pending"), [], ["wording"]),
    ({"rounds": 3}, ("succeeded", "valid", "passed", "complete"), [], []),
], ids=["mismatch", "mismatch-and-open-item", "open-item", "clean"])
def test_a_valid_report_keeps_its_verdict_bound_to_the_inspected_version(tmp_path, package, answers, defects, unresolved):
    r = Run(tmp_path)
    sha = r.up_to_inspect(package)
    r.inspect()
    rec = r.last("verdict_recorded")["data"]
    assert _answers(rec) == answers
    assert [d["id"] for d in rec["defects"]] == defects and [u["id"] for u in rec["unresolved"]] == unresolved
    if defects:
        assert rec["defects"][0] == {"id": "round-limit", "description": "Expected 3 rounds, found 6", "expected": 3, "actual": 6}
    (version,) = rec["subject"]["version"]
    assert rec["subject"]["input"] == "candidate" and version["sha256"] == sha and version["from"] == "steps.write.artifacts.package"
    dispatched = r.last("dispatched")["data"]
    assert rec["program"] == {k: dispatched["program"][k] for k in ("id", "sha256", "lock_sha256")}
    assert rec["packet_sha256"] == r.last("packet_built")["data"]["packet_sha256"]
    assert rec["output_sha256"] == r.last("result_submitted")["data"]["output_sha256"]


def _fold(r: Run) -> dict[str, str]:
    from baton.state import RunState

    rs = RunState(run_id=r.run)
    for e in r.events():
        rs.apply(e)
    return {p: s.state for p, s in rs.steps.items()}


@pytest.mark.slow
def test_a_failed_verdict_holds_dependents_and_a_replacement_needs_fresh_evidence(tmp_path):
    r = Run(tmp_path)
    first = r.up_to_inspect({"rounds": 6})
    assert r.inspect().payload["outcome"] == "escalated"

    # The inspection is complete: kept, not retried, and the work that needs it is held.
    held = r.last("step_escalated")["data"]
    rec = r.last("verdict_recorded")
    assert held["reason"] == "verdict_failed" and held["defects"] == ["round-limit"] and held["verdict_seq"] == rec["seq"]
    assert "The check ran and found: Expected 3 rounds, found 6. The work needs correction." in held["reasons"]
    failed = r.last("gate_failed")["data"]
    assert failed["type"] == "program_verdict" and failed["verdict"] == "failed" and failed["clearance"] == "blocked"
    assert not any(e["type"] == "step_ready" and e["step_path"] == "inspect" and e["data"].get("retry_of") for e in r.events())
    states = _fold(r)
    assert states["inspect"] == "escalated" and states.get("release", "blocked_on_deps") == "blocked_on_deps"
    assert states["notes"] == "ready"  # independent work goes on

    # Neither a waiver nor a report of success advances it.
    assert r.cli("waive", r.run, "inspect", "0", "--reason", "ship it", expect=1).payload["error"] == "waive.not_waivable"

    # The owner sends the package back; the writer's replacement is inspected afresh.
    assert r.cli("revise", r.run, "write", "--reason", "The package must have three rounds, as designed.", expect=None).payload["outcome"] == "revised"
    text = json.dumps({"rounds": 3})
    r.owner("write", None, attempt=2, package=text)

    # The writer got the evidence: the report, each defect, in its packet (slice 4).
    wdir = packet_dir(r.project, r.run, "write", 2)
    (chk,) = json.loads((wdir / "manifest.json").read_text(encoding="utf-8"))["prior_feedback"]["revision"]["inspections"]
    assert chk["step"] == "inspect" and chk["verdict"] == "failed" and chk["verdict_seq"] == rec["seq"]
    assert chk["defects"][0]["id"] == "round-limit" and chk["unresolved"] == []
    assert json.loads((wdir / chk["report"]).read_text(encoding="utf-8"))["mismatches"][0]["actual"] == 6
    instructions = (wdir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "The check `inspect` (attempt 1) examined your previous version" in instructions
    assert "- **round-limit**: Expected 3 rounds, found 6" in instructions
    assert _fold(r).get("release", "blocked_on_deps") == "blocked_on_deps"  # still held until the replacement is inspected
    r.cli("decide", r.run, "inspect", "retry", "--note", "Check the corrected package.", expect=None)
    assert r.inspect().payload["outcome"] == "passed"
    recs = [e["data"] for e in r.events() if e["type"] == "verdict_recorded"]
    assert [x["clearance"] for x in recs] == ["blocked", "complete"]
    assert recs[0]["subject"]["version"][0]["sha256"] == first  # the first evidence is kept
    assert recs[1]["subject"]["version"][0]["sha256"] == hashlib.sha256(text.encode("utf-8")).hexdigest()
    assert _fold(r)["release"] == "ready"


@pytest.mark.slow
def test_a_clean_verdict_clears_and_open_items_hold(tmp_path):
    r = Run(tmp_path)
    r.up_to_inspect({"rounds": 3, "open": ["wording"]})
    assert r.inspect().payload["outcome"] == "needs_human"  # open items wait on their resolver (slice 5)
    opened = r.last("human_gate_opened")["data"]
    assert opened["type"] == "program_verdict" and [x["id"] for x in opened["items"]] == ["wording"]
    assert r.last("verdict_recorded")["data"]["clearance"] == "pending" and not r.has("step_escalated", "inspect")
    assert _fold(r).get("release", "blocked_on_deps") == "blocked_on_deps"


@pytest.mark.slow
def test_a_mixed_report_sends_the_writer_both_lists(tmp_path):
    r = Run(tmp_path)
    r.up_to_inspect({"rounds": 6, "open": ["wording"]})
    r.inspect()
    assert r.last("step_escalated")["data"]["reason"] == "verdict_failed"  # the confirmed defect comes first (Decision 0234)
    r.cli("revise", r.run, "write", "--reason", "Fix the rounds.", expect=None)
    r.cli("dispatch", r.run, "write", "--worker", "owner", expect=None)
    wdir = packet_dir(r.project, r.run, "write", 2)
    (chk,) = json.loads((wdir / "manifest.json").read_text(encoding="utf-8"))["prior_feedback"]["revision"]["inspections"]
    assert [x["id"] for x in chk["defects"]] == ["round-limit"] and [x["id"] for x in chk["unresolved"]] == ["wording"]
    assert "- **wording**: Is 'wording' acceptable?" in (wdir / "INSTRUCTIONS.md").read_text(encoding="utf-8")


def _answers_file(tmp_path: Path, body) -> str:
    p = tmp_path / f"answers-{abs(hash(json.dumps(body, sort_keys=True)))}.json"
    p.write_text(json.dumps(body), encoding="utf-8")
    return str(p)


@pytest.mark.slow
def test_the_owner_settles_open_items_one_by_one(tmp_path):
    r = Run(tmp_path)
    r.up_to_inspect({"rounds": 3, "open": ["wording", "tone"]})
    assert r.inspect().payload["outcome"] == "needs_human"
    rec = r.last("verdict_recorded")
    (pending,) = [p for p in r.cli("status", r.run, expect=None).payload["pending_decisions"] if p["ref"] == "inspect"]
    assert pending["kind"] == "verdict_items" and pending["verdict_seq"] == rec["seq"] and [x["id"] for x in pending["items"]] == ["wording", "tone"]
    assert _fold(r).get("release", "blocked_on_deps") == "blocked_on_deps"

    ok = {"id": "wording", "outcome": "satisfied", "evidence": "Same as approved"}
    for body, code in [
        ({"verdict": rec["seq"] - 1, "items": [ok, {**ok, "id": "tone"}]}, "decide.stale"),  # another verdict's request
        ({"verdict": rec["seq"], "items": [ok]}, "decide.bad_resolution"),  # one left out
        ({"verdict": rec["seq"], "items": []}, "decide.bad_resolution"),  # nothing examined
        ({"verdict": rec["seq"], "items": [ok, ok, {**ok, "id": "tone"}]}, "decide.bad_resolution"),
    ]:
        out = r.cli("decide", r.run, "inspect", "resolve", "--answers", _answers_file(tmp_path, body), "--note", "x", expect=None).payload
        assert out["error"] == code
    assert not r.has("verdict_resolved", "inspect") and _fold(r)["inspect"] == "awaiting_human"

    body = {"verdict": rec["seq"], "items": [ok, {"id": "tone", "outcome": "satisfied", "evidence": "Friendly, as asked"}]}
    out = r.cli("decide", r.run, "inspect", "resolve", "--answers", _answers_file(tmp_path, body), "--note", "Both are fine.", expect=None).payload
    assert out["outcome"] == "passed"
    res = r.last("verdict_resolved")["data"]
    assert res["by"] == "owner" and res["verdict_seq"] == rec["seq"] and [x["id"] for x in res["resolutions"]] == ["wording", "tone"]
    assert r.last("verdict_recorded")["data"]["clearance"] == "pending"  # the machine verdict is kept beside the resolution
    assert _fold(r)["release"] == "ready"


@pytest.mark.slow
def test_a_defect_the_owner_confirms_blocks_a_passing_report(tmp_path):
    r = Run(tmp_path)
    r.up_to_inspect({"rounds": 3, "open": ["wording"]})
    r.inspect()
    seq = r.last("verdict_recorded")["seq"]
    body = {"verdict": seq, "items": [{"id": "wording", "outcome": "defect", "evidence": "The second paragraph is not the approved text"}]}
    out = r.cli("decide", r.run, "inspect", "resolve", "--answers", _answers_file(tmp_path, body), "--note", "No.", expect=None).payload
    assert out["outcome"] == "escalated"
    held = r.last("step_escalated")["data"]
    assert held["reason"] == "verdict_failed" and held["defects"] == ["wording"] and held["confirmed_by"] == "owner"
    r.cli("revise", r.run, "write", "--reason", "Fix the wording.", expect=None)
    r.cli("dispatch", r.run, "write", "--worker", "owner", expect=None)
    (chk,) = json.loads((packet_dir(r.project, r.run, "write", 2) / "manifest.json").read_text(encoding="utf-8"))["prior_feedback"]["revision"]["inspections"]
    assert chk["defects"] == [{"id": "wording", "description": "The second paragraph is not the approved text", "confirmed_by": "owner"}]
    assert chk["unresolved"] == [] and chk["verdict"] == "failed"


@pytest.mark.slow
def test_a_reviewer_settles_open_items_and_its_defect_blocks(tmp_path):
    r = Run(tmp_path, reviewer=True)
    r.up_to_inspect({"rounds": 3, "open": ["wording"]})
    out = r.inspect().payload
    assert out["outcome"] == "needs_review" and "inspect~settle" in out["ready"]
    seq = r.last("verdict_recorded")["seq"]

    # The reviewer's packet names the held verdict and its open items, with the report under review.
    r.cli("dispatch", r.run, "inspect~settle", "--worker", "owner", expect=None)
    pdir = packet_dir(r.project, r.run, "inspect~settle", 1)
    manifest = json.loads((pdir / "manifest.json").read_text(encoding="utf-8"))
    assert {"open_items", "reviewed_output", "candidate", "specification"} <= {i["name"] for i in manifest["inputs"]}
    items = json.loads((pdir / "inputs" / "open_items.json").read_text(encoding="utf-8"))
    assert items["verdict"] == seq and [x["id"] for x in items["open_items"]] == ["wording"]

    # A conclusion for another verdict settles nothing: the result is rejected and the hold stays.
    write_result(pdir, {"verdict": seq + 1, "resolutions": [{"id": "wording", "outcome": "satisfied", "evidence": "fine"}]})
    r.cli("submit", r.run, "inspect~settle", expect=None)
    assert any("the held verdict this review settles" in x for x in r.last("result_rejected", "inspect~settle")["data"]["reasons"])
    assert _fold(r)["inspect"] == "verifying" and not r.has("verdict_resolved", "inspect")

    r.cli("dispatch", r.run, "inspect~settle", "--worker", "owner", expect=None)
    write_result(packet_dir(r.project, r.run, "inspect~settle", 2),
                 {"verdict": seq, "resolutions": [{"id": "wording", "outcome": "defect", "evidence": "Paragraph two differs"}]})
    assert r.cli("submit", r.run, "inspect~settle", expect=None).payload["outcome"] in ("passed", "escalated")
    res = r.last("verdict_resolved")["data"]
    assert res["by"] == "reviewer" and res["review"] == "inspect~settle" and res["reviewer"] == "owner"
    held = r.last("step_escalated")["data"]
    assert held["reason"] == "verdict_failed" and held["confirmed_by"] == "reviewer" and held["defects"] == ["wording"]
    assert _fold(r).get("release", "blocked_on_deps") == "blocked_on_deps"


@pytest.mark.slow
def test_the_owner_can_settle_open_items_through_the_request(tmp_path):
    r = Run(tmp_path)
    r.up_to_inspect({"rounds": 3, "open": ["wording"]})
    r.inspect()
    (req,) = [q for q in r.cli("interactions", "--run", r.run, expect=4).payload["requests"] if q["kind"] == "verdict_items"]
    assert req["title"] == "A check left items for you to decide"
    full = r.cli("interaction", req["id"], expect=None).payload
    (choice,) = full["choices"]
    assert choice["decision"] == "resolve" and choice["answer"]["schema"]["required"] == ["wording"]
    f = tmp_path / "answer.json"
    f.write_text(json.dumps({"choice": "resolve", "values": {"wording": {"outcome": "satisfied", "evidence": "As approved"}}}), encoding="utf-8")
    out = r.cli("answer", req["id"], "--file", str(f), "--note", "The wording is fine, yes.", expect=None).payload
    assert out["outcome"] == "passed" and r.last("verdict_resolved")["data"]["by"] == "owner"


# -- slice 6: exceptions -----------------------------------------------------------


@pytest.mark.slow
def test_an_exception_covers_only_the_held_result_it_names(tmp_path):
    r = Run(tmp_path, waivable=True)
    r.up_to_inspect({"rounds": 6})
    # Never in advance: nothing is held before the inspector runs.
    early = r.cli("waive", r.run, "inspect", "0", "--reason", "ship it", "--occurrence", "1", expect=None).payload
    assert early["error"] == "waive.not_held"
    assert r.inspect().payload["outcome"] == "escalated"
    seq = r.last("verdict_recorded")["seq"]
    for extra, code in [([], "waive.occurrence_required"), (["--occurrence", str(seq - 1)], "waive.stale")]:
        out = r.cli("waive", r.run, "inspect", "0", "--reason", "ship it", *extra, expect=None).payload
        assert out["error"] == code
    assert not r.has("gate_waived", "inspect")

    out = r.cli("waive", r.run, "inspect", "0", "--reason", "Six rounds is fine for this one.", "--occurrence", str(seq), expect=None).payload
    assert out["outcome"] == "passed"
    w = r.last("gate_waived")["data"]
    assert w["verdict_seq"] == seq and w["covers"] == ["round-limit"] and w["reason"] == "Six rounds is fine for this one."
    passed = [e for e in r.events() if e["type"] == "gate_passed" and e["step_path"] == "inspect" and e["data"].get("gate") == 0][-1]["data"]
    assert passed["waived"] and passed["verdict"] == "failed"  # the verdict stays failed; the exception is beside it
    assert r.last("verdict_recorded")["data"]["verdict"] == "failed"
    assert _fold(r)["release"] == "ready"


@pytest.mark.slow
def test_a_missing_report_admits_no_exception(tmp_path):
    r = Run(tmp_path, script=SILENT, waivable=True)
    r.up_to_inspect({"rounds": 3})
    r.inspect()
    out = r.cli("waive", r.run, "inspect", "0", "--reason", "ship it", "--occurrence", str(r.last("verdict_recorded")["seq"]), expect=None).payload
    assert out["error"] == "waive.not_held"


@pytest.mark.slow
def test_an_exception_leaves_open_items_to_be_settled(tmp_path):
    r = Run(tmp_path, waivable=True)
    r.up_to_inspect({"rounds": 6, "open": ["wording"]})
    r.inspect()
    seq = r.last("verdict_recorded")["seq"]
    out = r.cli("waive", r.run, "inspect", "0", "--reason", "Rounds are fine.", "--occurrence", str(seq), expect=None).payload
    assert out["outcome"] == "needs_human"
    (pending,) = [p for p in r.cli("status", r.run, expect=None).payload["pending_decisions"] if p["ref"] == "inspect"]
    assert pending["kind"] == "verdict_items" and [x["id"] for x in pending["items"]] == ["wording"]
    body = {"verdict": seq, "items": [{"id": "wording", "outcome": "satisfied", "evidence": "As approved"}]}
    out = r.cli("decide", r.run, "inspect", "resolve", "--answers", _answers_file(tmp_path, body), "--note", "Fine.", expect=None).payload
    assert out["outcome"] == "passed"
    passed = [e for e in r.events() if e["type"] == "gate_passed" and e["step_path"] == "inspect" and e["data"].get("gate") == 0][-1]["data"]
    assert passed["waived"] and passed["covers"] == ["round-limit"]
    assert _fold(r)["release"] == "ready"


# -- slice 7: two checks, status and explain -------------------------------------------

ORIGINALS = {name: (VERDICT_PAIR / "programs" / "compare_files" / "originals" / name).read_bytes() for name in ("LICENSE", "RULES.txt")}


def _files(**changed: bytes | None) -> dict[str, str]:
    """The package's files as base64: the originals, with ``changed`` replacing some (``None`` leaves one out)."""
    import base64

    out = {**ORIGINALS, **{k.replace("_", "."): v for k, v in changed.items()}}
    return {k: base64.b64encode(v).decode("ascii") for k, v in out.items() if v is not None}


@pytest.mark.slow
def test_two_checks_each_hold_the_release_and_a_pass_from_one_never_clears_the_other(tmp_path):
    r = Run(tmp_path, fixture=VERDICT_PAIR)
    one_byte = bytearray(ORIGINALS["RULES.txt"])
    one_byte[13] ^= 0x01  # 'three' -> a one-byte change
    first = r.up_to_inspect({"rounds": 3, "files": _files(LICENSE=None, RULES_txt=bytes(one_byte))})

    assert r.inspect().payload["outcome"] == "passed"  # the rounds match the design
    assert r.compare().payload["outcome"] == "escalated"
    rec = r.last("verdict_recorded", "compare")["data"]
    assert [d["id"] for d in rec["defects"]] == ["missing:LICENSE", "changed:RULES.txt"]
    assert "RULES.txt differs from the pinned original at byte 13" in rec["defects"][1]["description"]
    assert rec["subject"]["version"][0]["sha256"] == first
    states = _fold(r)
    assert states["inspect"] == "passed" and states.get("release", "blocked_on_deps") == "blocked_on_deps"

    # Status, explain and the escalation all show the three answers from the recorded occurrence.
    st = r.cli("status", r.run, expect=None).payload
    (cmp_check,) = st["steps"]["compare"]["checks"]
    assert (cmp_check["execution"], cmp_check["report"], cmp_check["verdict"], cmp_check["clearance"]) == ("succeeded", "valid", "failed", "blocked")
    assert cmp_check["defects"] == ["missing:LICENSE", "changed:RULES.txt"] and cmp_check["text"].startswith("The check ran and found:")
    (ins_check,) = st["steps"]["inspect"]["checks"]
    assert ins_check["clearance"] == "complete" and ins_check["text"] == "The check ran and the work passed."
    (esc,) = [p for p in st["pending_decisions"] if p["ref"] == "compare"]
    assert esc["check"]["verdict_seq"] == cmp_check["verdict_seq"]
    text = r.cli("explain", r.run, expect=None).payload["text"]
    assert "Check compare (gate 0): ran succeeded, report valid, verdict failed, clearance blocked." in text
    assert "Check inspect (gate 0): ran succeeded, report valid, verdict passed, clearance complete." in text
    (req,) = [q for q in r.cli("interactions", "--run", r.run, expect=4).payload["requests"] if q["ref"] == "compare"]
    table = next(c for c in r.cli("interaction", req["id"], expect=None).payload["context"] if c["id"] == "check")
    assert ["Problem", "missing:LICENSE"] in table["rows"] and ["Verdict", "failed"] in table["rows"]

    # The writer gets the comparison's report, and only it: the round check passed.
    r.cli("revise", r.run, "write", "--reason", "Restore the files that must not change.", expect=None)
    fixed = json.dumps({"rounds": 3, "files": _files()})
    r.owner("write", None, attempt=2, package=fixed)
    (chk,) = json.loads((packet_dir(r.project, r.run, "write", 2) / "manifest.json").read_text(encoding="utf-8"))["prior_feedback"]["revision"]["inspections"]
    assert chk["step"] == "compare" and [d["id"] for d in chk["defects"]] == ["missing:LICENSE", "changed:RULES.txt"]

    # Both checks must run again on the replacement; one fresh pass does not stand in for the other.
    st = r.cli("status", r.run, expect=None).payload
    assert _fold(r)["inspect"] == "stale" and [x["step_path"] for x in st["stale"]] == ["inspect"]  # its pass was of the old version
    r.cli("decide", r.run, "compare", "retry", "--note", "Check the restored files.", expect=None)
    assert r.compare().payload["outcome"] == "passed"
    assert _fold(r).get("release", "blocked_on_deps") != "ready"  # the round check has not seen the replacement
    assert r.inspect().payload["outcome"] == "passed"
    recs = {p: r.last("verdict_recorded", p)["data"] for p in ("inspect", "compare")}
    want = hashlib.sha256(fixed.encode("utf-8")).hexdigest()
    assert all(x["subject"]["version"][0]["sha256"] == want and x["clearance"] == "complete" for x in recs.values())
    assert _fold(r)["release"] == "ready"


# -- slice 7: compatibility with waiting checks ---------------------------------------

PROGRAM_DEMO = ROOT / "tests" / "fixtures" / "recipes" / "program-demo"

# A waiting check that is also an inspector: not met until the flag says so, then a verdict on the parameters.
WAITING_CHECK = r'''
import json, sys
from pathlib import Path
args = sys.argv[1:]
out = Path(args[args.index("--output") + 1])
flag = Path(FLAG)
if not flag.exists():
    (out / "output.json").write_text(json.dumps({"met": False}), encoding="utf-8")
else:
    (out / "trades.csv").write_text("day,side,price\n", encoding="utf-8")
    report = {"met": True, "trades": 0, "return_pct": -4.0, "passed": False,
              "mismatches": [{"id": "loss", "description": "Lost 4% where the parameters allow at most 2%"}]}
    (out / "output.json").write_text(json.dumps(report), encoding="utf-8")
'''


@pytest.mark.slow
def test_a_waiting_check_gives_a_verdict_only_when_its_condition_is_met(tmp_path):
    import yaml

    flag = tmp_path / "flag.txt"
    src = tmp_path / "src" / "program-demo"
    shutil.copytree(PROGRAM_DEMO, src)
    (src / "programs" / "backtest" / "backtest.py").write_text(f"FLAG = {str(flag)!r}\n" + WAITING_CHECK, encoding="utf-8")
    schema = json.loads((src / "schemas" / "backtest_out.json").read_text(encoding="utf-8"))
    schema["required"] += ["passed", "mismatches"]
    schema["properties"].update(passed={"type": "boolean"}, mismatches={"type": "array", "items": {
        "type": "object", "required": ["id", "description"], "properties": {"id": {"type": "string"}, "description": {"type": "string"}}}})
    (src / "schemas" / "backtest_out.json").write_text(json.dumps(schema), encoding="utf-8")
    data = yaml.safe_load((src / "recipe.yaml").read_text(encoding="utf-8"))
    step = next(s for s in data["steps"] if s["id"] == "backtest")
    step["wait"] = {"until": "14d", "every": "30m"}
    step["gates"] = [{"type": "schema"}, {"type": "program_verdict", "subject": "parameters", "passed": "passed", "defects": "mismatches"}]
    (src / "recipe.yaml").write_text(yaml.safe_dump(data, sort_keys=False), encoding="utf-8")
    project, home = make_git_project(tmp_path / "proj"), make_home(tmp_path / "home")
    cli = Cli(project, home)
    cli.run("init", str(project), "--bare")
    cli.run("vendor", str(src), "--approved", "--note", "Yes, use the price check.")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "Adopt Baton")
    run = cli.run("start", "program-demo", "--inputs", json.dumps({"title": "MA test", "goal": "catch short swings"}))["run_id"]
    cli.run("dispatch", run, "parameters", "--worker", "owner")
    write_result(packet_dir(project, run, "parameters", 1), {"window": 3, "reason": "short swings"})
    cli.run("submit", run, "parameters")

    def events() -> list[dict]:
        return [json.loads(x) for x in (project / ".baton" / "runs" / run / "events.jsonl").read_text(encoding="utf-8").splitlines()]

    cli("dispatch", run, "backtest", "--worker", "program:backtest", "--wait", expect=None)
    assert cli.run("waits", "check")["checked"][0]["result"] == "not_met"
    assert not any(e["type"] == "verdict_recorded" for e in events())  # a wait observation supplies no report

    flag.write_text("yes", encoding="utf-8")
    assert cli.run("waits", "check")["checked"][0]["result"] == "met"
    (rec,) = [e["data"] for e in events() if e["type"] == "verdict_recorded"]
    assert (rec["execution"], rec["report"], rec["verdict"]) == ("succeeded", "valid", "failed")
    assert [e for e in events() if e["type"] == "step_escalated"][-1]["data"]["reason"] == "verdict_failed"
