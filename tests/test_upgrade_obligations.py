"""Upgrade obligations (change 2026-12-upgrade-obligations; Decisions 0213, 0214)."""

from __future__ import annotations

import copy
from pathlib import Path

import pytest

from runkit import OBJ, make_recipe

NOTE = "Yes, go ahead."

# ---------------------------------------------------------------------------
# Slice 1: formats and renames in recipes (criterion 2)
# ---------------------------------------------------------------------------


def _keeper(root: Path, *, version: int = 1, role: str = "notes", path: str = "{{ paths.docs }}/notes.md",
            fmt: int | None = None, renamed: list[str] | None = None, reads: list[int] | None = None,
            gates: list[dict] | None = None, description: str = "The notes as they stand", keep: bool = True) -> Path:
    """A continuing recipe with one standing record; later versions may rename it, move it or raise its format."""
    inp = {"role": role, "description": description, "required": False}
    out = {"role": role, "description": description, "from": "steps.draft.artifacts.doc", "standing": True}
    if renamed:
        inp["renamed_from"] = out["renamed_from"] = renamed
    if fmt is not None:
        out["format"] = fmt
    if reads is not None:
        inp["formats"] = reads
    draft = {"id": "draft", "output_schema": "schemas/out.json",
             "inputs": [{"name": "notes", "from": f"project.{role}", "required": False}],
             "artifacts": [{"name": "doc", "required": True, "media_type": "text/markdown", "publish": {"to": path}}],
             **({"gates": gates} if gates else {})}
    if not keep:  # a version that no longer keeps the record
        draft["inputs"] = []
        return make_recipe(root, [draft], schemas={"out.json": OBJ}, id="keeper", version=version,
                           run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})
    return make_recipe(root, [draft], schemas={"out.json": OBJ}, project_inputs=[inp], project_outputs=[out],
                       id="keeper", version=version, run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


def _errors(root: Path) -> set[str]:
    from baton.recipe import validate_recipe

    _, issues = validate_recipe(root)
    return {i.code for i in issues if i.severity == "error"}


@pytest.mark.not_slow("loads recipes in process")
def test_a_record_declares_its_format_what_it_reads_and_its_earlier_names(tmp_path):
    from baton.models import role_listing
    from baton.recipe import load_recipe

    plain = load_recipe(_keeper(tmp_path / "v1")).recipe
    (out,) = plain.project_outputs
    assert out.format is None and out.format_version == 1 and out.renamed_from == []
    assert plain.role("notes").reads(out.format_version) == [1]  # U1: a standing record reads its own format
    assert "renamed_from" not in role_listing(plain.role("notes"))  # listings unchanged when nothing is renamed

    r = load_recipe(_keeper(tmp_path / "v2", version=2, role="journal", fmt=2, renamed="notes", reads=[1, 2])).recipe
    (out,) = r.project_outputs
    assert (out.format, out.renamed_from, r.role("journal").renamed_from) == (2, ["notes"], ["notes"])
    assert r.role("journal").reads() == [1, 2] and role_listing(r.role("journal"))["renamed_from"] == ["notes"]

    from baton.models import ProjectInput

    other = ProjectInput(role="brief", description="A brief")
    assert other.reads() == [1]  # U1: any other read, format 1 unless it says


def _with(fn):
    def make(root: Path) -> Path:
        p = _keeper(root, version=2, role="journal", renamed=["notes"])
        import yaml

        doc = yaml.safe_load((p / "recipe.yaml").read_text(encoding="utf-8"))
        fn(doc)
        (p / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
        return p
    return make


def _also_read(name: str):
    def fn(d):
        d["project_inputs"].append({"role": name, "description": "Something else", "required": False})
    return fn


@pytest.mark.parametrize("edit, code", [
    (lambda d: d["project_outputs"][0].update(format=0), "project_outputs.bad_format"),
    (lambda d: d["project_inputs"][0].update(formats=[]), "project_inputs.bad_formats"),
    (lambda d: d["project_inputs"][0].update(formats=[0]), "project_inputs.bad_formats"),
    (lambda d: (d["project_outputs"][0].update(format=2), d["project_inputs"][0].update(formats=[1])),
     "project_outputs.format_mismatch"),
    (lambda d: d["project_inputs"][0].update(renamed_from=["notes", "jottings"]), "project_outputs.renamed_mismatch"),
    (lambda d: (d["project_inputs"][0].update(renamed_from=["journal"]), d["project_outputs"][0].update(renamed_from=["journal"])),
     "recipe.renamed_from"),
    (_also_read("notes"), "recipe.renamed_from"),  # the recipe still declares the old name
    (lambda d: d["project_inputs"].append({"role": "diary", "description": "x", "required": False, "renamed_from": "notes"}),
     "recipe.renamed_from"),  # one old name claimed by two roles
], ids=["format-0", "formats-empty", "formats-0", "standing-reads-other", "renamed-differs", "renamed-self",
        "old-still-declared", "claimed-twice"])
@pytest.mark.not_slow("validates a recipe in process")
def test_the_loader_refuses_formats_and_renames_that_cannot_hold(tmp_path, edit, code):
    assert code in _errors(_with(edit)(tmp_path / "r"))


@pytest.mark.not_slow("validates a recipe in process")
def test_a_recipe_without_the_new_keys_loads_as_before(tmp_path):
    assert _errors(_keeper(tmp_path / "r")) == set()
    assert _errors(_keeper(tmp_path / "r2", version=2, role="journal", fmt=2, renamed=["notes"])) == set()


@pytest.mark.not_slow("pure functions over loaded recipes")
def test_renames_follow_versions_and_an_ambiguous_one_is_never_guessed(tmp_path):
    from baton.packet import EngineError
    from baton.recipe import load_recipe
    from baton.renames import aliases

    v1 = load_recipe(_keeper(tmp_path / "v1")).recipe
    v2 = load_recipe(_keeper(tmp_path / "v2", version=2, role="journal", renamed=["notes"])).recipe
    v3 = load_recipe(_keeper(tmp_path / "v3", version=3, role="log", renamed=["journal"])).recipe
    a = aliases([v3, v1, v2])  # any order: followed by version
    assert a.resolve("notes") == "log" and a.resolve("journal") == "log" and a.resolve("log") == "log"
    assert a.resolve("unrelated") == "unrelated" and a.names_of("log") == {"log", "journal", "notes"}
    assert a.in_version("log", ["notes"]) == "notes" and a.in_version("notes", ["journal"]) == "journal"  # pinned before
    assert a.in_version("notes", ["notes"]) == "notes" and a.in_version("notes", ["other"]) == "log"

    v4 = load_recipe(_keeper(tmp_path / "v4", version=4, role="diary", renamed=["notes"])).recipe  # notes -> log and diary
    b = aliases([v1, v2, v3, v4])
    assert b.resolve("notes") is None and b.candidates("notes") == ["diary", "log"]
    assert "notes" not in b.names_of("log")
    with pytest.raises(EngineError) as e:
        b.require("notes", "binding")
    assert e.value.code == "role.ambiguous_rename" and "diary, log" in str(e.value)


def _api(tmp_path: Path):
    import yaml

    from baton.engine import Api
    from baton.project import init
    from projectkit import OWNER_PROFILE, make_home
    from runkit import Clock

    root = tmp_path / "proj"
    root.mkdir()
    init(root)
    py = root / ".baton" / "project.yaml"
    cfg = yaml.safe_load(py.read_text(encoding="utf-8"))
    cfg.setdefault("paths", {})["docs"] = "docs"
    py.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    api = Api.open(root, director_id="alice@host1", home=make_home(tmp_path / "home", OWNER_PROFILE), clock=Clock())
    return api, root


def _publish(api, root: Path, run: str, text: str, step: str = "draft") -> None:
    from projectkit import packet_dir, write_result

    n = api.dispatch(run, step, "owner")["attempt"]
    pdir = packet_dir(root, run, step, n)
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "doc.md").write_text(text, encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "doc", "path": "artifacts/doc.md"}])
    api.submit(run, step)
    if any(d.get("ref") == step for d in api.status(run).get("pending_decisions") or []):  # a human check on it
        api.decide(run, step, "approve", "Yes, that's right.")


def _bound(api, run: str, role: str) -> dict:
    return next(p for p in api.status(run)["project_inputs"] if p["role"] == role)


@pytest.mark.slow
def test_a_renamed_and_moved_standing_record_carries_on_with_its_format(tmp_path):
    """Criterion 2: a later version that renames and moves a standing record binds its last accepted version from the
    old place (`moved_from`), never starting it over; the new version's format is recorded and listed."""
    api, root = _api(tmp_path)
    api.vendor(str(_keeper(tmp_path / "v1")))
    first = api.start("keeper", {"title": "First"})["run_id"]
    _publish(api, root, first, "# Notes v1\n")
    (doc,) = api.documents()["documents"]
    assert doc["path"] == "docs/notes.md" and "format" not in doc  # undeclared: format 1, listings unchanged

    v2 = _keeper(tmp_path / "v2", version=2, role="journal", path="{{ paths.docs }}/journal.md", fmt=2,
                 renamed=["notes"], reads=[1, 2])
    (unnamed,) = api.obligations(source=str(v2))["workstreams"]  # U3: unnamed runs that kept a record are reached
    assert unnamed["workstream"] == "~keeper" and unnamed["records"][0]["changes"] == ["renamed", "moved", "format_changed"]
    api.vendor(str(v2), approved=True, note=NOTE)
    second = api.start("keeper", {"title": "Second"})["run_id"]
    st = api.status(second)
    assert "journal" not in (st.get("roles_to_establish") or [])
    journal = _bound(api, second, "journal")
    assert journal["bound_by"] == "continuity" and [d["path"] for d in journal["bound"]] == ["docs/notes.md"]
    ev = next(e for e in api.project.store.run(second).events() if e.type == "project_input_bound")
    assert ev.data["moved_from"] == "docs/notes.md"

    _publish(api, root, second, "# Journal v1\n")
    docs = {d["path"]: d for d in api.documents()["documents"]}
    assert docs["docs/journal.md"]["format"] == 2 and "format" not in docs["docs/notes.md"]

    third = api.start("keeper", {"title": "Third"})["run_id"]  # from now on it carries on at its new place
    assert [d["path"] for d in _bound(api, third, "journal")["bound"]] == ["docs/journal.md"]
    assert not any(e.data.get("moved_from") for e in api.project.store.run(third).events() if e.type == "project_input_bound")


def _relay(root: Path, *, version: int = 1, role: str = "brief", renamed: list[str] | None = None) -> Path:
    inp = {"role": role, "description": "The brief this work follows", "required": True}
    out = {"role": role, "description": "The brief this work follows", "from": "steps.draft.artifacts.doc"}
    if renamed:
        inp["renamed_from"] = out["renamed_from"] = renamed
    draft = {"id": "draft", "output_schema": "schemas/out.json", "inputs": [{"name": "brief", "from": f"project.{role}"}],
             "artifacts": [{"name": "doc", "required": True, "media_type": "text/markdown",
                            "publish": {"to": "{{ paths.docs }}/brief.md"}}]}
    return make_recipe(root, [draft], schemas={"out.json": OBJ}, project_inputs=[inp], project_outputs=[out],
                       id="relay", version=version, run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


@pytest.mark.slow
def test_bindings_by_an_earlier_name_resolve_through_the_rename(tmp_path):
    """Q5: another workstream's standing binding `from` the old name keeps binding the producer's latest version, which
    `workstreams()` marks `via_alias`; `bind` with an old name binds the role it became and says so."""
    api, root = _api(tmp_path)
    api.vendor(str(_relay(tmp_path / "v1")))
    (root / "seed.md").write_text("# Seed\n", encoding="utf-8")
    api.attest("seed.md", "Our seed brief.")
    api.workstream_set("plans", NOTE, name="the plans", recipe="relay", paths={"docs": "plans"})
    api.workstream_set("shop", NOTE, name="the shop", recipe="relay@1", paths={"docs": "shop"},
                       bind={"brief": {"from": "plans.brief"}})
    plans1 = api.start(None, {"title": "Plans 1"}, workstream="plans", bind={"brief": ["seed.md"]}, note="Start.")["run_id"]
    _publish(api, root, plans1, "# Brief v1\n")

    api.vendor(str(_relay(tmp_path / "v2", version=2, role="plan", renamed=["brief"])), approved=True, note=NOTE)
    plans2 = api.start(None, {"title": "Plans 2"}, workstream="plans")["run_id"]  # unpinned: takes version 2
    out = api.bind(plans2, "brief", ["seed.md"], "Start from the seed again.")
    assert out["was"] == "brief" and [d["path"] for d in _bound(api, plans2, "plan")["bound"]] == ["seed.md"]
    _publish(api, root, plans2, "# Plan v2\n")
    api.decide(plans2, "publish:draft.doc", "overwrite", "Replace it.")

    shop = api.start(None, {"title": "Shop"}, workstream="shop")["run_id"]
    brief = _bound(api, shop, "brief")
    assert brief["from"] == "plans.brief" and [d["version"] for d in brief["bound"]] == [2]
    (consumes,) = next(w for w in api.workstreams()["workstreams"] if w["id"] == "shop")["consumes"]
    assert consumes["via_alias"] == "plans.plan" and consumes["latest"]["version"] == 2
    # The shop's configuration still validates: its binding resolves through the rename.
    api.workstream_set("shop", NOTE, name="the shop, renamed")


# ---------------------------------------------------------------------------
# Slice 2: the comparison (criteria 1, 3, 4; Q2, Q7)
# ---------------------------------------------------------------------------

CHECK = [{"type": "schema"}, {"type": "human", "prompt": "Are the notes true?"}]


def _reader(root: Path) -> Path:
    """Reads the notes another body of work keeps; hands nothing on."""
    read = {"id": "read", "output_schema": "schemas/out.json", "inputs": [{"name": "notes", "from": "project.notes"}]}
    return make_recipe(root, [read], schemas={"out.json": OBJ}, id="reader",
                       project_inputs=[{"role": "notes", "description": "The notes to read", "required": True}],
                       run_inputs={"type": "object", "properties": {"title": {"type": "string"}}})


def _two_streams(tmp_path: Path):
    """`notes` keeps the notes (keeper, unpinned); `readers` reads them from it (reader)."""
    api, root = _api(tmp_path)
    api.vendor(str(_keeper(tmp_path / "v1", gates=CHECK)))
    api.vendor(str(_reader(tmp_path / "reader")))
    api.workstream_set("notes", NOTE, name="the notes", recipe="keeper")
    first = api.start(None, {"title": "First"}, workstream="notes")["run_id"]
    _publish(api, root, first, "# Notes v1\n")
    api.workstream_set("readers", NOTE, name="the readers", recipe="reader", bind={"notes": {"from": "notes.notes"}})
    return api, root


@pytest.mark.slow
def test_a_version_that_renames_moves_and_reformats_a_record_names_who_is_affected(tmp_path):
    """Criteria 1, 3, 4: before vendoring, the report for the body of work that would take the version by itself names
    the rename, the move and the format change, the reader that doesn't read the new format, and the job still on the
    old version; a pinned body of work is not reached."""
    api, root = _two_streams(tmp_path)
    api.workstream_set("frozen", NOTE, name="the frozen notes", recipe="keeper@1", paths={"docs": "frozen"})
    old = api.start(None, {"title": "Still going"}, workstream="notes")["run_id"]  # an active job on version 1

    src = _keeper(tmp_path / "v2", version=2, role="journal", path="{{ paths.docs }}/journal.md", fmt=2,
                  renamed=["notes"], reads=[1, 2], gates=CHECK)
    out = api.obligations(source=str(src))
    assert out["to"] == "keeper@2" and out["needs_decision"] is True
    assert [w["workstream"] for w in out["workstreams"]] == ["notes"]  # frozen is pinned: not reached
    (w,) = out["workstreams"]
    assert (w["from"], w["to"], w["reverting"], w["pinned"]) == ("keeper@1", "keeper@2", False, False)
    (rec,) = w["records"]
    assert rec["role"] == "journal" and rec["was"] == "notes"
    assert rec["changes"] == ["renamed", "moved", "format_changed"] and rec["needs_decision"] and rec["review"]
    assert any("docs/journal.md instead of docs/notes.md" in d for d in rec["detail"])
    (reader,) = rec["consumers"]
    assert reader == {"workstream": "readers", "name": "the readers", "role": "notes", "reads": [1], "misreads": True}
    assert [x["run"] for x in rec["writers"]] == [old] and rec["writers"][0]["recipe"] == "keeper@1"
    assert "the notes: keeper@1 -> keeper@2" in out["text"] and "Needs your decision." in out["text"]
    assert "doesn't read the new format" in out["text"] and f"still written by run {old}" in out["text"]


@pytest.mark.slow
def test_compatible_changes_and_new_optional_records_carry_forward(tmp_path):
    """Criterion 3 and U2: a changed description is compatible and a new optional record is off until chosen; neither
    needs a decision. Q7: a removed record names its reader and says its last version stays available. A removed
    check is a change of assurance."""
    api, root = _two_streams(tmp_path)
    out = api.obligations(source=str(_keeper(tmp_path / "v2", version=2, description="The notes, as they now stand",
                                            gates=CHECK)))
    (w,) = out["workstreams"]
    (rec,) = w["records"]
    assert rec["changes"] == ["compatible"] and not rec["needs_decision"] and not out["needs_decision"]
    assert "Nothing needs a decision." in out["text"]

    p = _keeper(tmp_path / "v2b", version=2, gates=CHECK)
    import yaml

    doc = yaml.safe_load((p / "recipe.yaml").read_text(encoding="utf-8"))
    doc["project_inputs"].append({"role": "glossary", "description": "Terms", "required": False, "optional": True})
    doc["project_outputs"].append({"role": "glossary", "description": "Terms", "from": "steps.terms.artifacts.doc",
                                   "standing": True, "optional": True})
    doc["steps"].append({"id": "terms", "output_schema": "schemas/out.json", "for": ["glossary"], "prompt": "prompts/terms.md",
                         "requires": {"capabilities": ["structured_output"]},
                         "artifacts": [{"name": "doc", "media_type": "text/markdown", "publish": {"to": "docs/glossary.md"}}]})
    (p / "prompts" / "terms.md").write_text("Keep the terms.\n", encoding="utf-8")
    (p / "recipe.yaml").write_text(yaml.safe_dump(doc, sort_keys=False), encoding="utf-8")
    (w,) = api.obligations(source=str(p))["workstreams"]
    (rec,) = w["records"]
    assert rec["role"] == "glossary" and rec["changes"] == ["added_optional"] and not rec["needs_decision"]

    gone = api.obligations(source=str(_keeper(tmp_path / "v2c", version=2, keep=False)))
    (rec,) = gone["workstreams"][0]["records"]
    assert rec["changes"] == ["removed"] and rec["needs_decision"]
    assert "version 1 at docs/notes.md stays available" in rec["detail"][0]
    assert [c["workstream"] for c in rec["consumers"]] == ["readers"]

    weaker = api.obligations(source=str(_keeper(tmp_path / "v2d", version=2, gates=[{"type": "schema"}])))
    (rec,) = weaker["workstreams"][0]["records"]
    assert rec["changes"] == ["assurance_changed"] and "human (Are the notes true?)" in rec["detail"][0]


@pytest.mark.slow
def test_going_back_names_the_record_to_recover(tmp_path):
    """Q2: returning to a version that doesn't read the record's latest format names the earlier version it does read."""
    api, root = _api(tmp_path)
    api.vendor(str(_keeper(tmp_path / "v1")))
    api.workstream_set("notes", NOTE, name="the notes", recipe="keeper")
    first = api.start(None, {"title": "First"}, workstream="notes")["run_id"]
    _publish(api, root, first, "# Notes v1\n")
    api.vendor(str(_keeper(tmp_path / "v2", version=2, fmt=2, reads=[1, 2])), approved=True, note=NOTE)
    second = api.start(None, {"title": "Second"}, workstream="notes")["run_id"]
    _publish(api, root, second, "# Notes v2\n")
    assert [d.get("format") for d in api.documents()["documents"]] == [2]

    out = api.obligations("keeper@1", workstream="notes")
    (w,) = out["workstreams"]
    assert (w["from"], w["to"], w["reverting"]) == ("keeper@2", "keeper@1", True)
    (rec,) = w["records"]
    assert rec["changes"] == ["format_changed", "reads_unreadable"]
    assert any("version 1 is in a format it reads" in d for d in rec["detail"])
    assert "(going back)" in out["text"]
    with pytest.raises(Exception) as e:
        api.obligations()
    assert getattr(e.value, "code", "") == "obligations.no_recipe"


# ---------------------------------------------------------------------------
# Slice 3: adoption is a decision (criterion 5; Q3, Q5, U3, U4)
# ---------------------------------------------------------------------------


def _plog(api, etype: str) -> list[dict]:
    return [e.data for e in api.project.store.project_log().events() if e.type == etype]


@pytest.mark.slow
def test_vendoring_a_version_that_changes_records_waits_for_the_owner(tmp_path):
    """Q3: vendoring a version an unpinned body of work would take by itself stops with the report and vendors
    nothing; the owner's approval vendors it and records the adoption for that body of work; a compatible version
    vendors as before, with its report."""
    api, root = _two_streams(tmp_path)
    src = _keeper(tmp_path / "v2", version=2, role="journal", path="{{ paths.docs }}/journal.md", fmt=2,
                  renamed=["notes"], reads=[1, 2], gates=CHECK)
    out = api.vendor(str(src))
    assert out["needs_owner"] and not out["changed"] and out["flags"] == []
    assert out["obligations"]["needs_decision"] and "records bodies of work rely on" in out["message"]
    assert "keeper@2" not in api.project.vendored()

    done = api.vendor(str(src), approved=True, note="Yes, move the notes to the journal.")
    assert done["changed"] and "keeper@2" in api.project.vendored()
    (decision,) = [d for d in _plog(api, "human_decision") if d["kind"] == "vendor" and d["recipe"] == "keeper@2"]
    assert decision["note"] == "Yes, move the notes to the journal."
    assert decision["adopting"] == [{"workstream": "notes", "from": "keeper@1", "to": "keeper@2",
                                     "changes": [{"role": "journal", "was": "notes", "changes": ["renamed", "moved", "format_changed"]}]}]
    (adopted,) = _plog(api, "recipe_adopted")
    assert (adopted["workstream"], adopted["from"], adopted["to"], adopted["decision_id"]) == ("notes", "keeper@1", "keeper@2",
                                                                                              done["decision_id"])
    assert api.project.lock()["recipes"]["keeper@2"]["decision"]["adopted_by"] == ["notes"]

    easy = api.vendor(str(_keeper(tmp_path / "v3", version=3, role="journal", path="{{ paths.docs }}/journal.md", fmt=2,
                                  renamed=["notes"], reads=[1, 2], gates=CHECK, description="The journal")))
    assert easy["changed"] and not easy["needs_owner"]
    (w,) = easy["obligations"]["workstreams"]
    assert w["records"][0]["changes"] == ["compatible"] and len(_plog(api, "recipe_adopted")) == 1


@pytest.mark.slow
def test_adopting_a_rename_rewrites_the_adopting_body_of_works_own_entry(tmp_path):
    """Q5: the adopting body of work's own bindings follow the rename within the same decision; another body of work
    that binds the old name is left alone and resolves through the alias."""
    api, root = _api(tmp_path)
    api.vendor(str(_relay(tmp_path / "v1")))
    (root / "seed.md").write_text("# Seed\n", encoding="utf-8")
    api.attest("seed.md", "Our seed brief.")
    api.workstream_set("plans", NOTE, name="the plans", recipe="relay", paths={"docs": "plans"},
                       bind={"brief": {"documents": ["seed.md"]}})
    api.workstream_set("shop", NOTE, name="the shop", recipe="relay@1", paths={"docs": "shop"},
                       bind={"brief": {"from": "plans.brief"}})
    first = api.start(None, {"title": "Plans 1"}, workstream="plans")["run_id"]
    _publish(api, root, first, "# Brief v1\n")

    src = _relay(tmp_path / "v2", version=2, role="plan", renamed=["brief"])
    assert api.vendor(str(src))["needs_owner"]
    done = api.vendor(str(src), approved=True, note="Call it the plan from now on.")
    ws = {w["id"]: w for w in api.workstreams()["workstreams"]}
    assert ws["plans"]["bind"] == {"plan": {"documents": ["seed.md"]}}  # rewritten within the vendoring decision
    assert ws["shop"]["bind"] == {"brief": {"from": "plans.brief"}}  # left alone
    (rewrite,) = [d for d in _plog(api, "workstream_set") if d.get("adopted")]
    assert rewrite["decision_id"] == done["decision_id"] and api.workstreams()["state"] == "recorded"
    second = api.start(None, {"title": "Plans 2"}, workstream="plans")["run_id"]
    assert [d["path"] for d in _bound(api, second, "plan")["bound"]] == ["seed.md"]


@pytest.mark.slow
def test_a_pinned_body_of_work_adopts_through_workstream_set(tmp_path):
    """Q3, U4: pinning first keeps vendoring quiet; moving the pin to the new version returns the report and changes
    nothing until the owner approves, then records the adoption under that decision. A hand edit that moves the pin
    waits the same way."""
    api, root = _two_streams(tmp_path)
    api.workstream_set("notes", NOTE, recipe="keeper@1")
    src = _keeper(tmp_path / "v2", version=2, fmt=2, reads=[1, 2], gates=CHECK)
    out = api.vendor(str(src))
    assert out["changed"] and not out["needs_owner"] and "obligations" not in out  # nothing takes it by itself

    ask = api.workstream_set("notes", "Move to version 2.", recipe="keeper@2")
    assert ask["needs_owner"] and not ask["changed"]
    (w,) = ask["obligations"]["workstreams"]
    assert (w["from"], w["to"], w["pinned"]) == ("keeper@1", "keeper@2", True)
    assert w["records"][0]["changes"] == ["format_changed"] and "Needs your decision." in ask["obligations"]["text"]
    assert next(x for x in api.workstreams()["workstreams"] if x["id"] == "notes")["recipe"] == "keeper@1"

    done = api.workstream_set("notes", "Move to version 2.", recipe="keeper@2", approved=True)
    assert next(x for x in done["workstreams"] if x["id"] == "notes")["recipe"] == "keeper@2"
    (adopted,) = _plog(api, "recipe_adopted")
    assert adopted["decision_id"] == done["decision_id"] and adopted["to"] == "keeper@2"

    import yaml

    py = root / ".baton" / "project.yaml"
    cfg = yaml.safe_load(py.read_text(encoding="utf-8"))
    cfg["workstreams"]["notes"]["recipe"] = "keeper@1"  # going back, by hand
    py.write_text(yaml.safe_dump(cfg, sort_keys=False), encoding="utf-8")
    api.project.reload_config()  # as a fresh command would read it
    back = api.workstream_confirm("Back to version 1.")
    assert back["needs_owner"] and back["obligations"]["workstreams"][0]["reverting"]
    assert api.workstream_confirm("Back to version 1.", approved=True)["decision_id"]
    assert [a["to"] for a in _plog(api, "recipe_adopted")] == ["keeper@2", "keeper@1"]


@pytest.mark.slow
def test_a_version_that_would_move_a_bundle_is_refused(tmp_path):
    """A bundle's history is its folder's: a version that keeps it elsewhere is refused for the body of work that keeps
    it, at vendoring and at workstream set."""
    from test_bundles import OUT, _book, _established

    from baton.packet import EngineError

    api, root = _established(tmp_path)
    src = _book(tmp_path / "v2", outputs=[{**OUT, "path": "manuscript"}], version=2)
    with pytest.raises(EngineError) as e:
        api.vendor(str(src))
    assert e.value.code == "vendor.bundle_moved" and "workstream set writing --recipe book@1" in str(e.value)
    api.workstream_set("writing", NOTE, recipe="book@1")  # pinned first: vendoring is quiet
    assert api.vendor(str(src))["changed"]
    with pytest.raises(EngineError) as e:
        api.workstream_set("writing", NOTE, recipe="book@2", approved=True)
    assert e.value.code == "workstream.bundle_moved"


# ---------------------------------------------------------------------------
# Slice 4: an older format cannot overwrite a newer one (criterion 4; Q6, U5)
# ---------------------------------------------------------------------------


@pytest.mark.slow
def test_an_old_job_cannot_publish_an_older_format_over_a_newer_one_without_the_owner(tmp_path):
    """Q6, U5: a job still on version 1 that would replace the format-2 record fails the implicit record_format gate and
    escalates, its result kept and nothing published; the owner's waiver lets it go on to its own checks."""
    from projectkit import packet_dir, write_result

    api, root = _api(tmp_path)
    api.vendor(str(_keeper(tmp_path / "v1")))
    api.workstream_set("notes", NOTE, name="the notes", recipe="keeper@1")
    first = api.start(None, {"title": "First"}, workstream="notes")["run_id"]
    _publish(api, root, first, "# Notes v1\n")
    old = api.start(None, {"title": "Old"}, workstream="notes")["run_id"]  # stays on version 1
    n = api.dispatch(old, "draft", "owner")["attempt"]

    api.vendor(str(_keeper(tmp_path / "v2", version=2, fmt=2, reads=[1, 2])))
    api.workstream_set("notes", NOTE, recipe="keeper@2", approved=True)
    new = api.start(None, {"title": "New"}, workstream="notes")["run_id"]
    _publish(api, root, new, "# Notes in format 2\n")
    assert [d.get("format") for d in api.documents()["documents"]] == [2]

    pdir = packet_dir(root, old, "draft", n)
    (pdir.parent / "result" / "artifacts").mkdir(parents=True, exist_ok=True)
    (pdir.parent / "result" / "artifacts" / "doc.md").write_text("# Old notes\n", encoding="utf-8")
    write_result(pdir, {}, artifacts=[{"name": "doc", "path": "artifacts/doc.md"}])
    out = api.submit(old, "draft")
    assert out["outcome"] == "escalated" and "record_format" in " ".join(out.get("reasons") or [])
    events = list(api.project.store.run(old).events())
    (older,) = [e.data for e in events if e.type == "record_format_older"]
    assert older == {"role": "notes", "run_format": 1, "latest_format": 2, "latest_version": 2}
    assert (root / "docs" / "notes.md").read_text(encoding="utf-8") == "# Notes in format 2\n"  # nothing published

    waived = api.waive(old, "draft", "record_format", "Keep the old notes anyway.")
    assert waived["outcome"] != "escalated"
    assert any(e.type == "gate_waived" and e.data.get("gate") == "record_format" for e in api.project.store.run(old).events())


# ---------------------------------------------------------------------------
# Slice 5: recipe-builder@18 designs renames and format changes (criterion 6; U6)
# ---------------------------------------------------------------------------


@pytest.mark.not_slow("schema checks in process")
def test_the_builder_designs_a_rename_and_a_raised_format_with_its_reason():
    import json

    from test_bundles import BUILDER, MS, OUTLINE, _handoff_valid

    moved = {**MS, "renamed_from": ["book"], "format": 2, "format_reason": "Chapters are now numbered from the prologue"}
    assert _handoff_valid([moved], [{**OUTLINE, "formats": [1, 2]}])
    assert not _handoff_valid([{k: v for k, v in moved.items() if k != "format_reason"}])  # a raised format says why
    assert _handoff_valid([{**MS, "format": 1}])  # format 1 needs no reason
    assert not _handoff_valid([{**MS, "renamed_from": ["Book"]}]) and not _handoff_valid([{**MS, "format": 0}])
    ledger = json.loads((BUILDER / "schemas" / "ledger_file.json").read_text(encoding="utf-8"))
    design = json.loads((BUILDER / "schemas" / "design_out.json").read_text(encoding="utf-8"))
    assert ledger["properties"]["handoff"] == design["properties"]["handoff"]
    for rel, phrase in (("prompts/design.md", "`renamed_from`"), ("prompts/package_generation.md", "`renamed_from`"),
                        ("static/patterns.md", "Changing a record in a new version"), ("static/readiness.md", "| 39 |")):
        assert phrase in (BUILDER / rel).read_text(encoding="utf-8"), rel
    from baton.recipe import load_recipe

    recipe = load_recipe(BUILDER).recipe
    (design_step,) = [s for g in recipe.steps for s in getattr(g, "steps", None) or [g] if s.id == "design"]
    assert any(i.name == "recipes" and i.from_ == "catalog.summaries" for i in design_step.inputs)


@pytest.mark.not_slow("reads a generated package in process")
def test_the_package_check_holds_renames_and_formats_to_the_design(tmp_path):
    from test_bundles import MS, OUTLINE, _generated

    from baton.recipe_check import package_handoff_problems

    def problems(pkg: Path, records=(MS,), reads=()) -> list[str]:
        raw = {"handoff": {"records": list(records), "reads": list(reads), "adoption": {"needs": "none", "reason": "r"}}}
        return package_handoff_problems(raw, pkg, require=True)

    moved = {**MS, "renamed_from": ["book"], "format": 2, "format_reason": "r"}
    ok = _generated(tmp_path / "ok", out={"renamed_from": ["book"], "format": 2}, inp={"renamed_from": ["book"], "formats": [1, 2]})
    assert problems(ok, records=[moved]) == []
    got = problems(_generated(tmp_path / "nr", out={"format": 2}, inp={"formats": [2]}), records=[moved])
    assert sum("(set `renamed_from`)" in p for p in got) == 2, got  # both entries
    got = problems(_generated(tmp_path / "nf", out={"renamed_from": ["book"]}, inp={"renamed_from": ["book"]}), records=[moved])
    assert any("is format 1 in the recipe, 2 in the design" in p for p in got), got
    got = problems(_generated(tmp_path / "nrd", out={"renamed_from": ["book"], "format": 2}, inp={"renamed_from": ["book"]}), records=[moved])
    assert any("must read format 2" in p for p in got), got
    got = problems(_generated(tmp_path / "extra", out={"format": 2}, inp={"formats": [2]}))
    assert any("is format 2 in the recipe, 1 in the design" in p for p in got), got  # no format the design lacks
    rd = {"role": "outline", "description": "The outline", "required": False, "bundle": True, "file": "outline.md"}
    got = problems(_generated(tmp_path / "rf", reads=[rd]), reads=[{**OUTLINE, "formats": [1, 2]}])
    assert any("reads formats [1] in the recipe, [1, 2] in the design" in p for p in got), got
