"""The request page's generic renderer, its pure parts (ui/requests.js; §13.9; Decisions 0170, 0171).

Fields in the hints' order with their labels and help; groups where their first field falls; the control each field of
the subset gets; tables whose rows the prefill fixes; validation in plain words before Confirm; empty fields left out;
the confirmation's rows from the summary hint.
"""

from __future__ import annotations

import json
import shutil
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
pytestmark = [pytest.mark.slow, pytest.mark.skipif(shutil.which("node") is None, reason="needs node to run the page's script")]

SCHEMA = {
    "type": "object", "required": ["kind", "amount"], "additionalProperties": False,
    "properties": {
        "note": {"type": "string", "maxLength": 2000, "description": "Anything else"},
        "kind": {"type": "string", "oneOf": [{"const": "a", "title": "Apples"}, {"const": "b", "title": "Pears"}]},
        "amount": {"type": "integer", "minimum": 1, "maximum": 10},
        "when": {"type": "string", "format": "date"},
        "ok": {"type": "boolean"},
        "tags": {"type": "array", "items": {"type": "string", "enum": ["x", "y"]}, "uniqueItems": True},
        "names": {"type": "array", "items": {"type": "string"}},
        "address": {"type": "object", "properties": {"city": {"type": "string"}}},
        "matches": {"type": "array", "items": {"type": "object", "properties": {"line": {"type": "string"}, "item": {"type": "string", "enum": ["i1", "i2"]}}, "required": ["item"]}},
    },
}
HINTS = {"order": ["amount", "kind"], "groups": [{"title": "Where", "fields": ["when", "address"]}],
         "fields": {"kind": {"label": "Fruit", "help": "Pick one"}, "note": {"widget": "textarea"}}, "summary": ["kind", "amount"]}


def run(*calls) -> list:
    out = subprocess.run(["node", str(ROOT / "tests" / "ui_requests_check.mjs"), str(ROOT / "ui" / "requests.js")],
                         input=json.dumps(list(calls)), capture_output=True, text=True, timeout=20, check=True)
    return json.loads(out.stdout)


def test_fields_follow_the_hints_order_labels_and_help_and_each_gets_its_control():
    (fields,) = run(["fieldsOf", SCHEMA, HINTS, ""])
    assert [f["name"] for f in fields] == ["amount", "kind", "note", "when", "ok", "tags", "names", "address", "matches"]
    kind = fields[1]
    assert kind["label"] == "Fruit" and kind["help"] == "Pick one" and kind["required"] is True
    assert {f["name"]: f["kind"] for f in fields} == {
        "amount": "number", "kind": "choice", "note": "textarea", "when": "date", "ok": "boolean", "tags": "multi",
        "names": "list", "address": "group", "matches": "table"}
    assert next(f for f in fields if f["name"] == "note")["label"] == "Note"  # no title: the name, readable


def test_groups_are_placed_where_their_first_field_falls():
    (fields,) = run(["fieldsOf", SCHEMA, HINTS, ""])
    (parts,) = run(["layout", fields, HINTS])
    assert [(p["title"], [f["name"] for f in p["fields"]]) for p in parts] == [
        (None, ["amount", "kind", "note"]), ("Where", ["when", "address"]), (None, ["ok", "tags", "names", "matches"])]


def test_nested_fields_take_dotted_hints():
    hints = {"fields": {"matches.item": {"label": "Pays for"}}, "order": ["matches.item"]}
    (cols,) = run(["fieldsOf", SCHEMA["properties"]["matches"]["items"], hints, "matches."])
    assert [(c["name"], c["label"], c["path"]) for c in cols] == [("item", "Pays for", "matches.item"), ("line", "Line", "matches.line")]


def test_validation_speaks_plainly_and_runs_through_groups_and_tables():
    good = {"kind": "a", "amount": 3, "tags": ["x"], "matches": [{"line": "L1", "item": "i1"}]}
    bad = {"kind": "z", "amount": 11, "when": "next week", "tags": ["x", "x"], "matches": [{"line": "L1"}]}
    ok, problems, missing = run(["validate", SCHEMA, good, "", True, None, HINTS], ["validate", SCHEMA, bad, "", True, None, HINTS],
                                ["validate", SCHEMA, {}, "", True, None, HINTS])
    assert ok == []
    assert [(p["path"], p["message"]) for p in problems] == [
        ("amount", "Amount must be at most 10."), ("kind", "Fruit must be one of the choices."), ("when", "When must be a date."),
        ("tags", "Tags has the same entry twice."), ("matches[0].item", "Item in row 1 is needed.")]
    assert [p["message"] for p in missing] == ["Amount is needed.", "Fruit is needed."]
    (optional,) = run(["validate", {"type": "object", "properties": {"path": {"type": "string"}}}, {}, "", True, None, {}])
    assert optional == []  # a form of optional fields may be left empty


def test_empty_fields_are_not_given():
    (out,) = run(["clean", {"a": "", "b": None, "c": [], "d": {"e": ""}, "f": 0, "g": False, "h": [{"x": "", "y": 1}]}])
    assert out == {"f": 0, "g": False, "h": [{"y": 1}]}


def test_the_confirmation_shows_the_summary_fields_with_their_labels():
    (rows,) = run(["summaryRows", SCHEMA, HINTS, {"kind": "a", "amount": 2, "note": "x"}])
    assert [(r["label"], r["value"]) for r in rows] == [("Fruit", "a"), ("Amount", 2)]
    shown = run(["display", SCHEMA["properties"]["kind"], "a"], ["display", SCHEMA["properties"]["ok"], False],
                ["display", SCHEMA["properties"]["tags"], ["x", "y"]], ["display", SCHEMA["properties"]["note"], ""])
    assert shown == ["Apples", "No", "x, y", "—"]


def test_a_tables_rows_are_fixed_by_the_prefill_and_its_cells_name_the_row():
    fixed, open_ = run(["tableRows", SCHEMA["properties"]["matches"], [{"line": "Widget A"}, {"line": "Widget B"}]],
                       ["tableRows", SCHEMA["properties"]["matches"], None])
    assert fixed["fixed"] is True and fixed["rows"] == [{"line": "Widget A"}, {"line": "Widget B"}] and fixed["givenKeys"] == [["line"], ["line"]]
    assert open_ == {"fixed": False, "rows": [], "givenKeys": []}


def test_the_list_is_newest_first_and_keeps_the_given_order_otherwise():
    reqs = [{"id": "a", "opened": "2026-11-18T10:00:00Z"}, {"id": "b"}, {"id": "c", "opened": "2026-11-18T11:00:00Z"},
            {"id": "d", "opened": "2026-11-18T10:00:00Z"}, {"id": "e"}]
    (out,) = run(["newestFirst", reqs])
    assert [r["id"] for r in out] == ["c", "a", "d", "b", "e"]


def test_a_required_file_not_chosen_is_named():
    files = [{"name": "photo", "required": True}, {"name": "extra", "required": False}, {"name": "signed", "required": True}]
    assert run(["missingFiles", files, {"photo": {"name": "p.png"}}], ["missingFiles", [], {}]) == [["signed"], []]


# -- a set of questions (change 2026-11-layered-questions, Slice 4; Decision 0198, item 10) --

Q_SCHEMA = {"type": "object", "required": ["site"], "additionalProperties": False, "properties": {
    "site": {"type": "string", "minLength": 1, "title": "One machine or several?", "description": "Sets the equipment",
             "examples": ["One machine", "Several"]},
    "hours": {"type": "array", "minItems": 1, "title": "Which hours?", "items": {"type": "string", "minLength": 1, "examples": ["Days", "Nights"]}},
    "permits": {"type": "string", "minLength": 1, "title": "Who handles permits?"}}}
Q_HINTS = {"fields": {
    "site": {"detail": "Decides how much to buy.", "recommended": "One machine", "about": ["Listing"], "decides": "first_version",
             "change_later": {"how": "easy", "why": "add a machine"}, "why_recommended": "You start small",
             "options": [{"id": "one", "label": "One machine", "means": "Buy one per site.", "pros": ["Cheap"], "cons": ["None found"]}, {"id": "several", "label": "Several"}]},
    "hours": {"detail": "Decides the visits."},
    "permits": {"detail": None}}}


def test_a_question_set_has_each_questions_ask_brief_options_meanings_and_recommendation():
    (qs,) = run(["questionSet", Q_SCHEMA, Q_HINTS])
    assert [q["name"] for q in qs] == ["site", "hours", "permits"]
    site, hours, permits = qs
    assert site == {"name": "site", "ask": "One machine or several?", "why": "Sets the equipment", "detail": "Decides how much to buy.", "reach": [["About", "Listing"], ["Decides", "the first version"], ["Changing it later", "easy: add a machine"]],
                    "options": [{"label": "One machine", "means": "Buy one per site.", "pros": ["Cheap"], "cons": ["None found"]},
                                {"label": "Several", "means": "", "pros": [], "cons": []}],
                    "recommended": "One machine", "whyRecommended": "You start small", "givesUp": "", "required": True, "multi": False}
    assert hours["multi"] is True and [o["label"] for o in hours["options"]] == ["Days", "Nights"]  # from the suggestions
    assert permits["detail"] is None and permits["options"] == [] and permits["required"] is False


def test_a_question_from_before_reach_was_asked_for_has_none():
    whole, old = run(["reachOf", {"about": [], "decides": "lasting"}], ["reachOf", {"detail": "x"}])
    assert whole == [["About", "the whole of it"], ["Decides", "a lasting choice"]] and old == []


def test_a_briefing_leads_with_where_things_stand_and_never_calls_a_proposal_decided():
    b = {"where": "Nothing is decided.", "summary": "Two pieces.", "standing": {}, "worked_out": [
        {"id": "a", "what": "Listing stands alone", "why": "It changes more", "about": ["Listing"], "status": "proposed"},
        {"id": "b", "what": "One site", "why": "Smaller", "about": [], "status": "decided_otherwise"}]}
    got, none, absent = run(["briefingOf", {"briefing": b}], ["briefingOf", {"briefing": None}], ["briefingOf", {}])
    assert got["lead"] == "Nothing is decided. Two pieces."
    assert [(p["about"], p["status"]) for p in got["points"]] == [("Listing", "proposed"), ("", "you decided otherwise")]
    assert none is None and absent is None


def test_fields_that_are_not_questions_are_not_a_question_set():
    plain, partly = run(["questionSet", SCHEMA, HINTS],
                        ["questionSet", Q_SCHEMA, {"fields": {"site": {"detail": "x"}}}])
    assert plain is None and partly is None


def test_progress_counts_the_answered_and_names_the_open_required_first():
    (qs,) = run(["questionSet", Q_SCHEMA, Q_HINTS])
    none, some, all_ = run(["progress", qs, {}], ["progress", qs, {"hours": ["Days"], "site": ""}],
                           ["progress", qs, {"site": "Several", "hours": ["Days"], "permits": "Me"}])
    assert none == {"answered": 0, "total": 3, "open": ["site", "hours", "permits"], "openRequired": ["site"]}
    assert some == {"answered": 1, "total": 3, "open": ["site", "permits"], "openRequired": ["site"]}
    assert all_["answered"] == 3 and all_["open"] == []
