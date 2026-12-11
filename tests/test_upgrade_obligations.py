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
            fmt: int | None = None, renamed: list[str] | None = None, reads: list[int] | None = None) -> Path:
    """A continuing recipe with one standing record; later versions may rename it, move it or raise its format."""
    inp = {"role": role, "description": "The notes as they stand", "required": False}
    out = {"role": role, "description": "The notes as they stand", "from": "steps.draft.artifacts.doc", "standing": True}
    if renamed:
        inp["renamed_from"] = out["renamed_from"] = renamed
    if fmt is not None:
        out["format"] = fmt
    if reads is not None:
        inp["formats"] = reads
    draft = {"id": "draft", "output_schema": "schemas/out.json",
             "inputs": [{"name": "notes", "from": f"project.{role}", "required": False}],
             "artifacts": [{"name": "doc", "required": True, "media_type": "text/markdown", "publish": {"to": path}}]}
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

    api.vendor(str(_keeper(tmp_path / "v2", version=2, role="journal", path="{{ paths.docs }}/journal.md", fmt=2,
                           renamed=["notes"], reads=[1, 2])))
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

    api.vendor(str(_relay(tmp_path / "v2", version=2, role="plan", renamed=["brief"])))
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
