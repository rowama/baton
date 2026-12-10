"""Workstreams and the records each selects (change 2026-12-workstreams; Decisions 0204, 0205, 0208)."""

from __future__ import annotations

import copy
import json
from pathlib import Path

import pytest

from runkit import OBJ, make_recipe

# ---------------------------------------------------------------------------
# Slice 1: records a recipe offers, and inactive records cost nothing (criteria 3-6)
# ---------------------------------------------------------------------------

SPEC = {"role": "spec", "description": "What the product must do", "required": True}
ARCH_IN = {"role": "architecture", "description": "The architecture as built", "required": False, "optional": True,
           "default": "active", "default_reason": "Maintained software needs the next job to know how it is built"}
PROTO_IN = {"role": "protocol", "description": "The device protocol", "required": False, "optional": True}
ARCH_OUT = {"role": "architecture", "description": "The architecture as built", "from": "steps.code.workspace",
            "path": "{{ paths.docs }}/architecture.md", "standing": True, "optional": True}
PROTO_OUT = {"role": "protocol", "description": "The device protocol", "from": "steps.record.artifacts.protocol",
             "standing": True, "optional": True, "requires": ["architecture"]}


def _steps() -> list[dict]:
    return [
        {"id": "record", "output_schema": "schemas/out.json", "for": ["protocol"],
         "inputs": [{"name": "architecture", "from": "project.architecture", "required": False},
                    {"name": "protocol", "from": "project.protocol", "required": False}],
         "artifacts": [{"name": "protocol", "media_type": "text/markdown",
                        "publish": {"to": "{{ paths.docs }}/protocol.md"}}]},
        {"id": "code", "output_schema": "schemas/out.json", "workspace": "write", "depends_on": ["record"],
         "inputs": [{"name": "spec", "from": "project.spec"}],
         "gates": [{"type": "schema"},
                   {"type": "human", "prompt": "Does it behave as the spec says?"},
                   {"type": "human", "prompt": "Is the architecture record true?", "for": ["architecture"]}]},
    ]


def _recipe(root: Path, steps: list[dict] | None = None, inputs: list[dict] | None = None,
            outputs: list[dict] | None = None, **top) -> Path:
    return make_recipe(root, steps if steps is not None else _steps(), schemas={"out.json": OBJ},
                       project_inputs=inputs if inputs is not None else [SPEC, ARCH_IN, PROTO_IN],
                       project_outputs=outputs if outputs is not None else [ARCH_OUT, PROTO_OUT], **top)


def _issues(root: Path) -> set[str]:
    from baton.recipe import validate_recipe

    _, issues = validate_recipe(root)
    return {i.code for i in issues if i.severity == "error"}


@pytest.mark.not_slow("loads a recipe in process")
def test_a_recipe_offers_intrinsic_and_optional_records(tmp_path):
    from baton.recipe import load_recipe

    r = load_recipe(_recipe(tmp_path / "r")).recipe
    assert r.continuity is None and r.continuing  # derived from its standing records (Decision 0205)
    assert r.optional_roles() == {"architecture", "protocol"} and r.intrinsic_roles() == {"spec"}
    assert r.record_requires("protocol") == ["architecture"]
    assert r.role("architecture").default == "active" and "next job" in r.role("architecture").default_reason
    view = r.with_records({"spec"})
    assert view.project_outputs == [] and not view.continuing and len(view.project_inputs) == 3


@pytest.mark.not_slow("loads a recipe in process")
def test_records_not_marked_optional_stay_intrinsic(tmp_path):
    """Q3: today's declarations load unchanged; every record they declare is always active."""
    from baton.recipe import load_recipe

    role = {"role": "conventions", "description": "How the code is named", "required": False}
    out = {"role": "conventions", "description": "How the code is named", "from": "steps.code.workspace", "path": "docs/c.md"}
    r = load_recipe(make_recipe(tmp_path / "r", [{"id": "code", "output_schema": "schemas/out.json", "workspace": "write"}],
                                schemas={"out.json": OBJ}, continuity="continuing", project_inputs=[role],
                                project_outputs=[out])).recipe
    assert r.optional_roles() == set() and r.intrinsic_roles() == {"conventions"} and r.continuing


def _edit(fn):
    def make(root: Path) -> Path:
        steps, inputs, outputs = _steps(), copy.deepcopy([SPEC, ARCH_IN, PROTO_IN]), copy.deepcopy([ARCH_OUT, PROTO_OUT])
        fn(steps, inputs, outputs)
        return _recipe(root, steps, inputs, outputs)
    return make


@pytest.mark.parametrize("make, code", [
    (_edit(lambda s, i, o: o[0].update(optional=False)), "records.optional_mismatch"),
    (_edit(lambda s, i, o: o[1].update(requires=["spec"])), "records.requires_unknown"),
    (_edit(lambda s, i, o: o[1].update(requires=["protocol"])), "records.requires_unknown"),
    (_edit(lambda s, i, o: i[0].update(default="active")), "records.default_not_optional"),
    (_edit(lambda s, i, o: s[0].update({"for": ["nothing"]})), "for.unknown_role"),
    (_edit(lambda s, i, o: s[1]["gates"][2].update({"for": ["spec"]})), "for.not_optional"),
    (_edit(lambda s, i, o: s[1]["inputs"].append({"name": "p", "from": "project.protocol"}) or i[2].update(required=True)),
     "records.unconditioned_reader"),
    (_edit(lambda s, i, o: s[1]["inputs"].append({"name": "p", "from": "steps.record.artifacts.protocol"})),
     "records.unconditioned_reader"),
    (_edit(lambda s, i, o: s[0].pop("for")), "records.producer_unconditioned"),
    (_edit(lambda s, i, o: s[0].update({"for": ["architecture"]}) or o[1].update(requires=[])), "records.producer_unconditioned"),
])
@pytest.mark.not_slow("loads a recipe in process")
def test_the_loader_keeps_each_optional_record_self_contained(tmp_path, make, code):
    assert _issues(_recipe(tmp_path / "ok")) == set()
    assert code in _issues(make(tmp_path / "r"))


@pytest.mark.not_slow("loads a recipe in process")
def test_a_reader_conditioned_on_a_record_that_requires_it_is_covered(tmp_path):
    """Reading architecture from a step for protocol is safe: protocol is active only together with architecture."""
    steps = _steps()
    steps[0]["inputs"][0]["required"] = True
    inputs = copy.deepcopy([SPEC, ARCH_IN, PROTO_IN])
    inputs[1]["required"] = True
    assert _issues(_recipe(tmp_path / "r", steps, inputs)) == set()


@pytest.mark.not_slow("loads a recipe in process")
def test_the_triage_step_takes_no_for(tmp_path):
    steps = [{"id": "triage", "output_schema": "schemas/triage.json", "for": ["architecture"]}, *_steps()]
    steps[1]["depends_on"] = ["triage"]
    root = make_recipe(tmp_path / "r", steps, schemas={"out.json": OBJ, "triage.json": {"type": "object"}},
                       project_inputs=[SPEC, ARCH_IN, PROTO_IN], project_outputs=[ARCH_OUT, PROTO_OUT],
                       complexity={"levels": ["minor", "major"], "triage_step": "triage"})
    assert "for.on_triage" in _issues(root)


@pytest.mark.not_slow("unit check of the conditions")
def test_for_combines_with_the_other_conditions_by_and():
    """Q6: for applies when any listed record is active; with when_unbound or applies_to, all must hold."""
    from baton.models import HumanGate
    from baton.packet import gate_included

    g = HumanGate.model_validate({"type": "human", "prompt": "?", "for": ["a", "b"], "when_unbound": ["a"],
                                  "applies_to": ["major"]})
    assert gate_included(g, {"level": "major"}, {"a"}, {"b"})
    assert not gate_included(g, {"level": "major"}, {"a"}, {"c"})       # no listed record active
    assert not gate_included(g, {"level": "major"}, set(), {"a"})       # a is bound
    assert not gate_included(g, {"level": "minor"}, {"a"}, {"a"})       # below the level
    assert gate_included(g, {"level": "major"}, {"a"}, None)            # a run that recorded no selection


PROJECT = {"paths": {"docs": "docs/out"}}


@pytest.fixture
def store(tmp_path: Path):
    from baton.store import Store
    from runkit import Clock

    with Store(tmp_path / "project", clock=Clock()) as s:
        yield s


def _attest(store, rel: str, text: str) -> dict:
    from baton import documents

    f = store.root / rel
    f.parent.mkdir(parents=True, exist_ok=True)
    f.write_text(text, encoding="utf-8")
    return documents.attest(store, rel, "Ours.")


def _start(store, root: Path, **kw):
    from baton import engine
    from baton.recipe import load_recipe

    spec = _attest(store, "docs/spec.md", "# Spec\n")
    ctx = engine.start(store, load_recipe(root), {}, project=PROJECT, owner_roles={"spec"}, **kw)
    from baton import documents

    role, entries = documents.check_binding(store, ctx.recipe.recipe, "spec", [spec["document"]["path"]], {"spec"})
    documents.record_binding(ctx, role, entries, "The spec.")
    return ctx


@pytest.mark.not_slow("in-process run over a bare store")
def test_inactive_records_cost_nothing(store, tmp_path):
    """Criterion 4: with its optional records inactive, the run skips the work done only for them, waits on none, binds
    none (though documents exist at their paths) and completes without them."""
    from baton import engine, handoff
    from baton.packet import EngineError
    from runkit import WRITER, write_result

    _attest(store, "docs/out/architecture.md", "# Architecture\n")
    _attest(store, "docs/out/protocol.md", "# Protocol\n")
    ctx = _start(store, _recipe(tmp_path / "r"))
    started = ctx.record().started
    assert started["records_active"] == ["spec"]
    assert ctx.recipe.recipe.project_outputs == [] and not ctx.recipe.recipe.continuing
    assert "roles_to_establish" not in started
    assert [e.data["role"] for e in ctx.log.events() if e.type == "project_input_bound"] == ["spec"]  # no continuity binding
    (skip,) = [e for e in ctx.log.events() if e.type == "step_skipped"]
    assert skip.step_path == "record" and skip.data == {"cause": "record_inactive", "roles": ["protocol"]}
    roles, waiting = engine.project_inputs_status(ctx, ["code"])
    assert {r["role"]: r.get("active", True) for r in roles} == {"spec": True, "architecture": False, "protocol": False}
    assert waiting == [] and handoff.missing(ctx) == []
    with pytest.raises(EngineError) as e:
        engine.bind(ctx, "architecture", ["docs/out/architecture.md"], "Use this.")
    assert e.value.code == "bind.record_inactive"

    coder = WRITER.model_copy(update={"capabilities": [*WRITER.capabilities, "repo_workspace"]})
    p = engine.begin_attempt(ctx, "code", "owner", coder)
    man = json.loads((p.dir / "manifest.json").read_text(encoding="utf-8"))
    assert any("Does it behave" in c for c in man["exit_criteria"])          # shared work's check stays
    assert not any("architecture record" in c for c in man["exit_criteria"])  # the record's own check is skipped
    assert not any("Standing record" in c for c in man["exit_criteria"])
    write_result(p, {})
    assert engine.submit(ctx, "code").outcome != "passed"
    engine.decide(ctx, "code", "approve", "It does.")
    assert ctx.log.state().state == "completed"
    assert not [e for e in ctx.log.events() if e.type in ("output_unchanged", "artifact_published")]


# ---------------------------------------------------------------------------
# Slice 2: workstreams in project.yaml, set by owner decision (criteria 1, 7)
# ---------------------------------------------------------------------------

FW = {"name": "the firmware", "recipe": "device", "records": ["architecture"], "bind": {}, "paths": {"docs": "fw"}}


@pytest.mark.not_slow("pure functions")
def test_changes_create_switch_bind_and_remove():
    from baton import workstreams
    from baton.packet import EngineError

    v = workstreams.apply({}, "firmware", name="the firmware", recipe="device", records_on=["architecture"],
                          paths={"docs": "fw"})
    assert v == {"firmware": FW}
    v = workstreams.apply(v, "app", name="the app", recipe="device@1", bind={"protocol": {"from": "firmware.protocol"}})
    v2 = workstreams.apply(v, "firmware", records_on=["protocol"], records_off=["architecture"], paths={"docs": None})
    assert v2["firmware"]["records"] == ["protocol"] and v2["firmware"]["paths"] == {}
    assert workstreams.differences(v, v2) == [
        {"workstream": "firmware", "key": "records", "before": ["architecture"], "after": ["protocol"]},
        {"workstream": "firmware", "key": "paths", "before": {"docs": "fw"}, "after": {}}]
    assert list(workstreams.apply(v2, "app", remove=True)) == ["firmware"]
    for kw, code in [({"name": "x"}, "workstream.incomplete"), ({"records_off": ["protocol"]}, "workstream.record_not_kept"),
                     ({"bind": {"spec": None}}, "workstream.no_such_binding"),
                     ({"bind": {"spec": {"documents": ["a"], "from": "x.y"}}}, "workstream.invalid")]:
        with pytest.raises(EngineError) as e:
            workstreams.apply(v, "firmware" if "name" not in kw else "new", **kw)
        assert e.value.code == code, kw
    with pytest.raises(EngineError) as e:
        workstreams.apply({}, "~implicit", name="n", recipe="device")
    assert e.value.code == "workstream.invalid"  # ~ is reserved for implicit workstreams (Decision 0208, Q2)


@pytest.mark.not_slow("pure functions")
def test_a_hand_edit_is_not_in_force_until_recorded():
    from types import SimpleNamespace

    from baton import workstreams
    from baton.models import ProjectConfig

    cfg = ProjectConfig.model_validate({"workstreams": {"firmware": FW}})
    assert workstreams.current([], ProjectConfig()).state == "none"
    st = workstreams.current([], cfg)
    assert st.state == "edited" and st.in_force == {} and st.notice()["differences"][0]["workstream"] == "firmware"
    ev = SimpleNamespace(type="workstream_set", data={"after": {"firmware": FW}, "before": None, "decision_id": "d3"},
                         actor="human", ts="t")
    st = workstreams.current([ev], cfg)
    assert st.state == "recorded" and st.notice() is None
    assert workstreams.listing(st)["workstreams"] == [{"id": "firmware", **FW, "decision_id": "d3", "actor": "human", "at": "t"}]


DEVICE_PROTO = {"role": "device_protocol", "description": "The protocol of the device this talks to", "required": False,
                "optional": True}


def _device(root: Path) -> Path:
    return _recipe(root, inputs=[SPEC, ARCH_IN, PROTO_IN, DEVICE_PROTO], id="device")


def _ws_project(tmp_path: Path):
    from projectkit import Cli, git, make_git_project, make_home

    project = make_git_project(tmp_path / "proj")
    cli = Cli(project, make_home(tmp_path / "home"))
    cli.run("init", str(project), "--bare")
    import yaml

    py = project / ".baton" / "project.yaml"
    cfg = yaml.safe_load(py.read_text(encoding="utf-8"))
    cfg.setdefault("paths", {})["docs"] = "docs/out"
    py.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    cli.run("vendor", str(_device(tmp_path / "device")))
    (project / "docs").mkdir()
    (project / "docs" / "spec.md").write_text("# Spec\n", encoding="utf-8")
    cli.run("attest", "docs/spec.md", "--note", "Our spec.")
    git(project, "add", "-A")
    git(project, "commit", "-qm", "Adopt Baton")
    return cli, project


def _project_events(project: Path, etype: str) -> list[dict]:
    f = project / ".baton" / "project" / "events.jsonl"
    return [e for e in (json.loads(x) for x in f.read_text(encoding="utf-8").splitlines()) if e["type"] == etype]


NOTE = "Yes, keep it like that."


@pytest.mark.slow
def test_workstream_set_records_the_decision_writes_the_file_and_commits(tmp_path):
    import yaml
    from projectkit import git

    cli, project = _ws_project(tmp_path)
    first = cli.run("workstreams")
    assert first["state"] == "none" and first["workstreams"] == []
    out = cli.run("workstream", "set", "firmware", "--name", "the firmware", "--recipe", "device", "--record", "architecture",
                  "--record", "protocol", "--bind", "spec=docs/spec.md", "--path", "docs=firmware/docs", "--note", NOTE)
    did = out["decision_id"]
    (fw,) = out["workstreams"]
    assert fw == {"id": "firmware", "name": "the firmware", "recipe": "device", "records": ["architecture", "protocol"],
                  "bind": {"spec": {"documents": ["docs/spec.md"]}}, "paths": {"docs": "firmware/docs"},
                  "decision_id": did, "actor": "human", "at": fw["at"]}
    (decision,) = [e for e in _project_events(project, "human_decision") if e["data"].get("kind") == "workstream"]
    assert decision["data"]["note"] == NOTE and decision["data"]["workstream"] == "firmware"
    (ev,) = _project_events(project, "workstream_set")
    assert ev["data"]["before"] is None and ev["data"]["after"]["firmware"]["name"] == "the firmware"
    cfg = yaml.safe_load((project / ".baton" / "project.yaml").read_text(encoding="utf-8"))
    assert cfg["workstreams"]["firmware"]["records"] == ["architecture", "protocol"] and "policy" in cfg
    assert out["checkpoint"]["committed"] and git(project, "status", "--porcelain").strip() == ""
    # A second workstream on the same recipe, reading the first's protocol, with its own paths.
    out = cli.run("workstream", "set", "app", "--name", "the app", "--recipe", "device@1", "--record", "architecture",
                  "--record", "device_protocol", "--bind-from", "device_protocol=firmware.protocol", "--path", "docs=app/docs",
                  "--note", NOTE)
    assert [w["id"] for w in out["workstreams"]] == ["app", "firmware"]
    assert cli.run("workstreams")["state"] == "recorded"


@pytest.mark.slow
def test_workstream_set_refuses_what_cannot_be_kept(tmp_path):
    cli, project = _ws_project(tmp_path)
    base = ["--name", "the firmware", "--recipe", "device", "--note", NOTE]

    def refused(*args: str) -> str:
        res = cli("workstream", "set", *args, expect=1).payload
        return res["error"] + ": " + res["message"]

    assert "offers no optional record 'roadmap'" in refused("firmware", *base, "--record", "roadmap")
    assert "kept only together with 'architecture'" in refused("firmware", *base, "--record", "protocol")
    assert "reads no document 'notes'" in refused("firmware", *base, "--bind", "notes=docs/spec.md")
    assert "not a workstream" in refused("firmware", *base, "--bind-from", "spec=nobody.spec")
    assert "not vendored" in refused("firmware", "--name", "x", "--recipe", "nothing", "--note", NOTE)
    assert "--note" in cli("workstream", "set", "firmware", *base[:4], "--note", " ", expect=1).payload["message"]
    cli.run("workstream", "set", "firmware", *base, "--record", "architecture")
    # Separate histories (criterion 7): two workstreams may not keep one record at one path, and both are named.
    msg = refused("app", "--name", "the app", "--recipe", "device", "--record", "architecture", "--note", NOTE)
    assert msg.startswith("workstream.path_shared") and "the app (app)" in msg and "the firmware (firmware)" in msg
    cli.run("workstream", "set", "app", "--name", "the app", "--recipe", "device", "--record", "architecture",
            "--path", "docs=app/docs", "--note", NOTE)
    assert cli("workstream", "set", "app", "--record", "architecture", "--note", NOTE, expect=1).payload["error"] == "workstream.unchanged"


@pytest.mark.slow
def test_a_hand_edit_is_noticed_and_held_until_confirmed(tmp_path):
    import yaml

    cli, project = _ws_project(tmp_path)
    cli.run("workstream", "set", "firmware", "--name", "the firmware", "--recipe", "device", "--note", NOTE)
    py = project / ".baton" / "project.yaml"
    cfg = yaml.safe_load(py.read_text(encoding="utf-8"))
    cfg["workstreams"]["firmware"]["records"] = ["architecture"]
    py.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    out = cli.run("workstreams")
    assert out["state"] == "edited" and out["workstreams"][0]["records"] == []  # the recorded one stays in force
    assert out["unconfirmed"]["differences"] == [{"workstream": "firmware", "key": "records", "before": [], "after": ["architecture"]}]
    assert cli.run("board")["workstreams"]["state"] == "edited"
    issues = cli("check", expect=0).payload["issues"]
    assert [i["code"] for i in issues if i["code"].startswith("workstreams.")] == ["workstreams.unconfirmed"]
    assert cli("workstream", "set", "firmware", "--record", "architecture", "--note", NOTE,
               expect=1).payload["error"] == "workstream.unconfirmed_edit"
    out = cli.run("workstream", "confirm", "--note", "Yes, keep its architecture.")
    assert out["state"] == "recorded" and out["workstreams"][0]["records"] == ["architecture"]
    assert "workstreams" not in cli.run("board")
    assert cli("workstream", "confirm", "--note", NOTE, expect=1).payload["error"] == "workstream.nothing_to_confirm"
