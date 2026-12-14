"""The generated provider pages follow the directory (§13.10; decisions 0117, 0133), and the page's help controls resolve."""

from __future__ import annotations

import re
from pathlib import Path

from baton import manual, manual_gen

ROOT = Path(__file__).resolve().parents[1]


def test_generated_pages_match_the_directory():
    assert manual_gen.stale() == [], "run: python tools/build_manual.py"


def test_every_directory_provider_has_a_page_with_its_command():
    m = manual.Manual()
    for name in manual_gen._providers():
        t, _ = m.resolve(f"providers.{manual_gen.slug(name)}")
        assert f"baton workers connect {name}" in t.body


def test_a_new_directory_entry_is_a_stale_manual(monkeypatch, tmp_path):
    real = manual_gen._providers()
    extra = type(next(iter(real.values())))(kind="openai_compatible", display_name="Newco", base_url="https://api.newco.example/v1", signup_url="https://newco.example/keys")
    monkeypatch.setattr(manual_gen, "_providers", lambda: {**real, "newco": extra})
    assert any("newco" in s for s in manual_gen.stale())
    assert "[Newco](https://newco.example/keys)" in manual_gen.render_all()["providers/newco.md"]


def test_the_local_runtimes_say_no_key_is_needed():
    text = (ROOT / "manual" / "providers" / "ollama.md").read_text(encoding="utf-8")
    assert "baton workers connect ollama --no-key" in text and "no key by default" in text


def test_the_page_uses_only_help_ids_the_map_knows_and_the_map_has_no_dead_ids():
    ctx = manual.context()
    used = set()
    for f in ("index.html", "app.js", "explore.js"):
        used |= set(re.findall(r'["\']((?:ui)\.[a-z.-]+)["\']', (ROOT / "ui" / f).read_text(encoding="utf-8")))
    assert used == set(ctx["ui"]), (used ^ set(ctx["ui"]))
    m = manual.Manual()
    for ref in list(ctx["ui"].values()) + list(ctx["errors"].values()):
        m.resolve(ref)


def test_the_page_opens_a_provider_topic_that_exists_for_every_directory_entry():
    js = (ROOT / "ui" / "app.js").read_text(encoding="utf-8")
    assert '"providers." + slug(' in js and 'slug = (name) => name.replace(/_/g, "-")' in js
    m = manual.Manual()
    assert all(f"providers.{manual_gen.slug(n)}" in m.topics for n in manual_gen._providers())


def test_every_refusal_the_map_explains_is_a_real_error_code():
    src = "".join((ROOT / "src" / "baton" / f).read_text(encoding="utf-8") for f in ("accounts.py", "explore.py"))
    for code in manual.context()["errors"]:
        assert f'"{code}"' in src, code


def test_every_shipped_recipe_has_a_topic_with_a_table_generated_from_it():
    m = manual.Manual()
    shipped = manual_gen.shipped_recipes()
    assert set(shipped) == {"fit-check", "software-feature", "backyard-project", "recipe-builder", "baton-adopt", "baton-frame",
                            "project-review", "spreadsheet-reconcile", "quick-run"}
    for rid in shipped:
        t, _ = m.resolve(f"recipes.{rid}")
        assert "| Part | When | You are asked |" in t.body and "%parts%" not in t.body, rid
    body = m.resolve("recipes.software-feature")[0].body
    assert "Approve the plan and its slices?" in body and "Accept this slice as done?" in body
    assert "| Clarify requirements | at standard, major |" in body
    assert "Did the finished structure pass inspection?" in m.resolve("recipes.backyard-project")[0].body


def test_a_shipped_recipe_without_a_topic_is_a_stale_manual(monkeypatch, tmp_path):
    real = manual_gen.shipped_recipes()
    monkeypatch.setattr(manual_gen, "shipped_recipes", lambda: {**real, "newest": real["fit-check"]})
    assert any("shipped recipe newest has no manual/recipe-sources/newest.md" in s for s in manual_gen.stale())


def test_a_changed_recipe_makes_its_table_stale(monkeypatch):
    import copy

    from baton import recipe as recipe_mod

    real = recipe_mod.build_plan

    def changed(loaded, level=None):
        plan = real(loaded, level)
        if plan.recipe.startswith("fit-check"):
            plan = copy.deepcopy(plan)
            for lv in plan.levels:
                lv.steps[0].title = "Renamed first part"
        return plan

    monkeypatch.setattr(manual_gen.recipe, "build_plan", changed)
    assert any("recipes/fit-check.md" in s for s in manual_gen.stale())


def test_the_reference_describes_everything_the_code_has():
    assert manual_gen.coverage() == []


def test_the_generated_reference_matches_the_code():
    assert [s for s in manual_gen.stale() if s.startswith("reference/")] == []
    commands = (ROOT / "manual" / "reference" / "commands.md").read_text(encoding="utf-8")
    assert "## baton help {#baton-help}" in commands and "### baton workers connect {#baton-workers-connect}" in commands
    assert "(§" not in commands and "§" not in commands


def test_the_reference_notices_a_new_option_variable_setting_or_diagnostic(monkeypatch, tmp_path):
    import shutil

    base = tmp_path / "manual"
    shutil.copytree(ROOT / "manual", base)
    notes = base / "reference-notes.yaml"
    text = notes.read_text(encoding="utf-8")
    notes.write_text(text.replace("  BATON_HOME:", "  BATON_GONE: {who: you, text: x}\n  BATON_HOME:", 1)
                     .replace("  ui.route_failed:", "  nothing.here: x\n  ui.route_failed:", 1)
                     .replace("  leases.minutes:", "  leases.nope: x\n  leases.minutes:", 1), encoding="utf-8")
    found = manual_gen.coverage(base)
    assert any("BATON_GONE" in f for f in found) and any("nothing.here" in f for f in found) and any("leases.nope" in f for f in found)
    monkeypatch.setattr(manual_gen, "source_env_vars", lambda: {"BATON_NEW"} | set(manual_gen._notes_file(ROOT / "manual")["environment"]))
    assert any("BATON_NEW is used in the code" in f for f in manual_gen.coverage())
    monkeypatch.setattr(manual_gen, "source_diag_codes", lambda: {"brand.new_code"})
    assert any("brand.new_code is raised in the code" in f for f in manual_gen.coverage())


def test_a_table_cell_may_hold_an_escaped_pipe():
    m = manual.Manual()
    body = m.resolve("reference.project-settings")[0].body
    assert "slugify }}`" in body and "\\|" in body
