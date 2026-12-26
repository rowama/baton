"""Checks for the cases the worked examples do not cover."""
import importlib.util
import tempfile
import unittest
import zipfile
import zlib
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
spec = importlib.util.spec_from_file_location("conformance_check", ROOT / "conformance_check.py")
mod = importlib.util.module_from_spec(spec)
spec.loader.exec_module(mod)
GiveUp = mod.GiveUp

def write_pkg(folder: Path, recipe: str, prompts: dict | None = None) -> None:
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "recipe.yaml").write_text(recipe, encoding="utf-8")
    prompt_dir = folder / "prompts"
    prompt_dir.mkdir(exist_ok=True)
    for name, text in (prompts or {"write.md": "Do the work.\n"}).items():
        (prompt_dir / name).write_text(text, encoding="utf-8")

def run(recipe: str, stages: list, **kw) -> dict:
    with tempfile.TemporaryDirectory() as tmp:
        base = Path(tmp)
        write_pkg(base / kw.get("folder", "pkg"), recipe, kw.get("prompts"))
        inputs = {"design": {"stages": stages, "ledger": kw.get("ledger", [])}, "package": kw.get("package", "pkg"),
                  "sources": kw.get("sources", {}), "combinations": kw.get("combinations", [{}])}
        inputs.update(kw.get("extra") or {})
        return mod.check(inputs, base)

def rules(report: dict) -> list:
    return [item["rule"] for item in report["mismatches"]]

class ReviewFixes(unittest.TestCase):
    def test_source_has_no_temp_unpack(self):
        text = (ROOT / "conformance_check.py").read_text(encoding="utf-8")
        self.assertNotIn("tempfile", text)
        self.assertNotIn("shutil", text)

    def test_two_stages_share_one_step_and_its_attempt_limit(self):
        recipe = "steps:\n  - id: write\n    prompt: prompts/write.md\n    max_attempts: 3\n"
        stages = [{"id": "write"}, {"id": "format_check", "package_step": "write", "loop": {"limit": 3, "shared_with": ["write"], "at_limit": ["stop"]}}]
        report = run(recipe, stages)
        self.assertNotIn("binding", rules(report))
        self.assertNotIn("loop_limit", rules(report))
        self.assertTrue(report["passed"])
        self.assertEqual(report["not_checked"], ["format_check: at_limit (stop)"])

    def test_wrong_package_step_does_not_fall_back_to_the_stage_id(self):
        recipe = "steps:\n  - id: plan_approval\n    prompt: prompts/write.md\n"
        stages = [{"id": "plan_approval", "package_step": "approvals/plan_approval"}]
        report = run(recipe, stages)
        self.assertEqual([item["stage"] for item in report["mismatches"]], ["plan_approval", None])
        self.assertIn("approvals/plan_approval", report["mismatches"][0]["expected"])

    def test_extend_is_not_a_false_mismatch_and_a_missing_stop_still_is(self):
        recipe = """
steps:
  - {id: write, prompt: prompts/write.md}
  - {id: review, prompt: prompts/write.md}
corrections:
  - id: send
    subject: {step: write}
    count: owner_send_back
    limit: 3
    routes:
      - {when: {step: review, gate: human, outcome: rejected}, to: [{step: write}]}
    at_limit: [stop, {extend: [3]}]
"""
        loop = {"limit": 3, "shared_with": ["write"], "at_limit": ["retry_with_guidance", "stop"]}
        report = run(recipe, [{"id": "write"}, {"id": "review", "loop": loop}])
        self.assertNotIn("loop_limit", rules(report))
        self.assertEqual(report["not_checked"], ["review: at_limit (retry_with_guidance, stop)"])
        recipe2 = recipe.replace("at_limit: [stop, {extend: [3]}]", "at_limit: [{extend: [3]}]")
        loop2 = {"limit": 3, "shared_with": ["write"], "at_limit": ["stop", "accept_risk"]}
        report2 = run(recipe2, [{"id": "write"}, {"id": "review", "loop": loop2}])
        self.assertIn("loop_limit", rules(report2))
        self.assertIn("stop", report2["mismatches"][0]["expected"])
        self.assertTrue(any("at_limit" in item for item in report2["not_checked"]))

    def test_own_attempt_limit_wins_over_a_wider_send_back(self):
        recipe = """
steps:
  - {id: guide_write, prompt: prompts/write.md, max_attempts: 3}
  - {id: guide_approval, prompt: prompts/write.md}
corrections:
  - id: guide_send_back
    subject: {step: guide_write}
    count: owner_send_back
    limit: 3
    routes:
      - {when: {step: guide_approval, gate: human, outcome: rejected}, to: [{step: guide_write}]}
    at_limit: [stop, {extend: [3]}]
"""
        report = run(recipe, [{"id": "guide_write", "loop": {"limit": 3, "shared_with": [], "at_limit": ["stop"]}}, {"id": "guide_approval"}])
        self.assertNotIn("loop_limit", rules(report))

    def test_a_declared_rule_is_compared_when_a_group_also_wraps_the_step(self):
        recipe = """
steps:
  - id: rounds
    max_iterations: 2
    repeat_until: done
    steps:
      - {id: build, prompt: prompts/write.md}
corrections:
  - id: again
    subject: {step: build}
    count: review_round
    limit: 3
    routes:
      - {when: {step: build, gate: findings, outcome: blocking}, to: [{step: build}]}
    at_limit: [stop]
"""
        report = run(recipe, [{"id": "build", "loop": {"limit": 3, "shared_with": [], "at_limit": ["stop"]}}])
        self.assertNotIn("loop_limit", rules(report))
        self.assertEqual(report["not_checked"], [])

    def test_a_rule_that_names_the_group_bounds_a_step_inside_it(self):
        recipe = """
steps:
  - id: programs
    foreach: items
    steps:
      - {id: draft, prompt: prompts/write.md}
  - {id: approval, prompt: prompts/write.md}
corrections:
  - id: cases
    subject: {group: programs}
    count: rejected_case
    limit: 3
    routes:
      - {when: {step: approval, gate: human, outcome: rejected}, to: [{group_entry: programs}]}
    at_limit: [stop]
"""
        loop = {"limit": 3, "shared_with": ["approval"], "at_limit": ["stop"]}
        report = run(recipe, [{"id": "draft", "loop": loop}, {"id": "approval"}])
        self.assertNotIn("loop_limit", rules(report))

    def test_archive_is_read_in_place_and_a_nested_copy_is_not_the_package(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            real, nested = base / "real", base / "nested" / "recipes" / "drafts" / "pkg"
            write_pkg(real, "steps:\n  - {id: real, prompt: prompts/write.md}\n")
            write_pkg(nested, "steps:\n  - {id: nested, prompt: prompts/write.md}\n")
            archive = base / "files.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                for folder in (real, nested):
                    for path in folder.rglob("*"):
                        if path.is_file():
                            prefix = "pkg" if folder is real else "nested/recipes/drafts/pkg"
                            zipped.write(path, f"{prefix}/{path.relative_to(folder).as_posix()}")
            inputs = {"design": {"stages": [{"id": "real"}], "ledger": []}, "package": "recipes/drafts/pkg",
                      "sources": {}, "combinations": [{}], "package_files": {"path": str(archive)}}
            report = mod.check(inputs, base)
            self.assertTrue(report["passed"])
            only_nested = base / "only.zip"
            with zipfile.ZipFile(only_nested, "w") as zipped:
                for path in nested.rglob("*"):
                    if path.is_file():
                        zipped.write(path, f"somewhere/recipes/drafts/pkg/{path.relative_to(nested).as_posix()}")
            inputs["package_files"] = {"path": str(only_nested)}
            with self.assertRaises(GiveUp):
                mod.check(inputs, base)

    def test_without_package_files_only_the_given_path_is_used(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            write_pkg(base / "decoy" / "pkg", "steps:\n  - {id: decoy, prompt: prompts/write.md}\n")
            inputs = {"design": {"stages": [{"id": "decoy"}], "ledger": []}, "package": "recipes/drafts/pkg", "sources": {}, "combinations": [{}]}
            with self.assertRaises(GiveUp):
                mod.check(inputs, base)

    def test_owner_words_count_and_a_question_or_a_join_does_not(self):
        record = {"id": "q", "ask": "When should you approve the plan before the package is written?", "answer": "later", "owner_words": "Ask me later.", "step": "design"}
        stages = [{"id": "write", "obligations": [{"ledger_id": "A1", "source": "design", "quote": "ASK"}]}]
        ledger = [{"id": "A1", "status": "confirmed", "source": "design", "quote": "ASK", "owner_words": "ASK"}]
        def quoted(text):
            stages[0]["obligations"][0]["quote"] = text
            ledger[0]["quote"] = text
            ledger[0]["owner_words"] = text
            return run("steps:\n  - {id: write, prompt: prompts/write.md}\n", stages, ledger=ledger, sources={"design": "design_answers"}, extra={"design_answers": [record]})
        self.assertNotIn("quote", rules(quoted("Ask me later.")))
        missed = quoted("When should you approve the plan before the package is written?")
        self.assertIn("quote", rules(missed))
        split = {"owner_words": "hello", "answer": "world", "ask": "ignored", "id": "q", "step": "design"}
        stages[0]["obligations"][0]["quote"] = "hello world"
        ledger[0]["quote"] = "hello world"
        ledger[0]["owner_words"] = "hello world"
        report = run("steps:\n  - {id: write, prompt: prompts/write.md}\n", stages, ledger=ledger, sources={"design": "design_answers"}, extra={"design_answers": [split]})
        self.assertIn("quote", rules(report))

    def test_independence_uses_the_bound_step_and_requires_a_different_vendor(self):
        recipe = """
steps:
  - {id: draft, prompt: prompts/write.md}
  - {id: write, prompt: prompts/write.md}
  - id: review
    prompt: prompts/write.md
    independence: {from_step: write, level: different_vendor}
"""
        stages = [{"id": "write", "package_step": "draft"}, {"id": "draft"}, {"id": "review", "independent_of": ["write"]}]
        report = run(recipe, stages)
        self.assertIn("independence", rules(report))
        recipe2 = recipe.replace("from_step: write", "from_step: draft")
        self.assertNotIn("independence", rules(run(recipe2, stages)))
        weak = recipe2.replace("level: different_vendor", "level: same_vendor")
        weak_report = run(weak, stages)
        found = next(item["found"] for item in weak_report["mismatches"] if item["rule"] == "independence")
        self.assertIn("another level", found)

    def test_bad_shapes_are_a_plain_reason(self):
        ok = "steps:\n  - {id: write, prompt: prompts/write.md}\n"
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write", "independent_of": 5}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write"}], combinations=[{"approach": ["simple", "complex"]}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write", "applies_to": {"approach": [["everything"]]}}])
        with self.assertRaises(GiveUp):
            run("steps:\n  - {id: write, prompt: prompts/write.md}\ncorrections: 5\n", [{"id": "write"}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write"}], ledger=[{"status": "stated"}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write", "loop": 5}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write", "package_step": 5}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write", "obligations": ["nope"]}])
        with self.assertRaises(GiveUp):
            run("steps:\n  - {}\n", [{"id": "write"}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write"}], sources={"note": "../secret"})
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write"}], sources={"note": "/etc/passwd"})

    def test_first_approval_answers_are_searched_and_the_question_is_not(self):
        record = {"owner_words": "Yes, go on", "answers": [{"question": "Which version is it based on?", "answer": "Derived from version 22."}], "confirmed": {"goal": "Keep the old promise."}}
        stages = [{"id": "write", "obligations": [{"ledger_id": "A1", "source": "profile_answers", "quote": "Derived from version 22."}]}]
        ledger = [{"id": "A1", "status": "stated", "source": "profile_answers", "quote": "Derived from version 22."}]
        recipe = "steps:\n  - {id: write, prompt: prompts/write.md}\n"
        report = run(recipe, stages, ledger=ledger, sources={"profile_answers": "profile_answers"}, extra={"profile_answers": record})
        self.assertNotIn("quote", rules(report))
        asked = "Which version is it based on?"
        stages[0]["obligations"][0]["quote"] = asked
        ledger[0]["quote"] = asked
        question = run(recipe, stages, ledger=ledger, sources={"profile_answers": "profile_answers"}, extra={"profile_answers": record})
        self.assertIn("quote", rules(question))
        stages[0]["obligations"][0]["quote"] = "Derived from version 22."
        ledger[0]["quote"] = "Derived from version 22."
        record["answers"][0]["answer"] = "something else"
        missed = run(recipe, stages, ledger=ledger, sources={"profile_answers": "profile_answers"}, extra={"profile_answers": record})
        self.assertIn("quote", rules(missed))
        self.assertIn("not in the document", missed["mismatches"][0]["found"])

    def test_a_null_field_does_not_hide_the_rest_of_the_document(self):
        research = {"ledger": [{"id": "RS1", "statement": "Name one main contact.", "owner_words": "noted"}], "sources": [{"title": "T", "url": None, "what_it_supports": "x"}], "discovery": []}
        stages = [{"id": "write", "obligations": [{"ledger_id": "A1", "source": "research", "quote": "Name one main contact."}]}]
        ledger = [{"id": "A1", "status": "stated", "source": "research", "quote": "Name one main contact."}]
        report = run("steps:\n  - {id: write, prompt: prompts/write.md}\n", stages, ledger=ledger, sources={"research": "research"}, extra={"research": research})
        self.assertNotIn("quote", rules(report))
        empty = run("steps:\n  - {id: write, prompt: prompts/write.md}\n", stages, ledger=ledger, sources={"research": "research"}, extra={"research": None})
        self.assertIn("not given", empty["mismatches"][0]["found"])

    def test_a_group_limit_is_not_hidden_by_the_step_attempt_limit(self):
        recipe = """
defaults: {max_attempts: 3}
steps:
  - id: rounds
    max_iterations: 5
    repeat_until: done
    steps:
      - {id: build, prompt: prompts/write.md}
"""
        loop = {"limit": 3, "shared_with": [], "at_limit": ["stop"]}
        report = run(recipe, [{"id": "build", "loop": loop}])
        self.assertIn("loop_limit", rules(report))
        self.assertIn("5", report["mismatches"][0]["found"])
        missing = recipe.replace("    max_iterations: 5\n", "")
        report2 = run(missing, [{"id": "build", "loop": loop}])
        self.assertEqual(report2["mismatches"][0]["found"], "no limit")

    def test_two_rules_with_different_limits_are_both_read(self):
        recipe = """
steps:
  - {id: write, prompt: prompts/write.md}
  - {id: review, prompt: prompts/write.md}
corrections:
  - id: review_round
    subject: {step: write}
    count: review_round
    limit: 5
    routes:
      - {when: {step: review, gate: findings, outcome: blocking}, to: [{step: write}]}
    at_limit: [stop]
  - id: gate_failure
    subject: {step: write}
    count: gate_failure
    limit: 3
    routes:
      - {when: {step: review, gate: schema, outcome: failed}, to: [{step: write}]}
    at_limit: [stop]
"""
        loop = {"limit": 3, "shared_with": ["write"], "at_limit": ["stop"]}
        report = run(recipe, [{"id": "review", "loop": loop}, {"id": "write"}])
        found = [item["found"] for item in report["mismatches"] if item["rule"] == "loop_limit"]
        self.assertTrue(any("5" in item for item in found))
        self.assertFalse(report["complete"])

    def test_a_malformed_rule_ledger_or_limit_is_a_plain_reason(self):
        ok = "steps:\n  - {id: write, prompt: prompts/write.md}\n"
        with self.assertRaises(GiveUp):
            run(ok + "corrections:\n  - {limit: 3}\n", [{"id": "write"}])
        with self.assertRaises(GiveUp):
            run(ok + "corrections:\n  - 5\n", [{"id": "write"}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write"}], ledger=[{"id": "A1", "quote": "x"}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write", "loop": {"shared_with": [], "at_limit": ["stop"]}}])
        with self.assertRaises(GiveUp):
            run(ok, [{"id": "write", "loop": {"limit": 0, "shared_with": [], "at_limit": ["stop"]}}])
        with self.assertRaises(GiveUp):
            run(ok + "corrections:\n  - id: send\n    routes: [{to: 5}]\n", [{"id": "write"}])

    def test_an_impossible_date_is_a_plain_reason(self):
        with self.assertRaises(GiveUp) as caught:
            run("when: 2026-13-45\nsteps:\n  - {id: write, prompt: prompts/write.md}\n", [{"id": "write"}])
        self.assertNotIn("Traceback", str(caught.exception))

    def test_damaged_compressed_bytes_are_a_plain_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive = base / "files.zip"
            with zipfile.ZipFile(archive, "w", compression=zipfile.ZIP_DEFLATED) as zipped:
                zipped.writestr("pkg/recipe.yaml", "steps:\n  - {id: write, prompt: prompts/write.md}\n" + ("x" * 200))
            data = bytearray(archive.read_bytes())
            with zipfile.ZipFile(archive) as zipped:
                info = zipped.getinfo("pkg/recipe.yaml")
            name_len = int.from_bytes(data[info.header_offset + 26:info.header_offset + 28], "little")
            extra_len = int.from_bytes(data[info.header_offset + 28:info.header_offset + 30], "little")
            start = info.header_offset + 30 + name_len + extra_len
            for i in range(info.compress_size):
                data[start + i] = 0
            archive.write_bytes(data)
            inputs = {"design": {"stages": [{"id": "write"}], "ledger": []}, "package": "pkg", "sources": {}, "combinations": [{}], "package_files": {"path": str(archive)}}
            with self.assertRaises(GiveUp) as caught:
                mod.check(inputs, base)
            self.assertIsInstance(caught.exception.__cause__, zlib.error)
            self.assertNotIn("Traceback", str(caught.exception))

    def test_a_damaged_archive_member_is_a_plain_reason(self):
        with tempfile.TemporaryDirectory() as tmp:
            base = Path(tmp)
            archive = base / "files.zip"
            with zipfile.ZipFile(archive, "w") as zipped:
                zipped.writestr("pkg/recipe.yaml", "steps: []\n")
            real = zipfile.ZipFile.read
            def boom(self, name, pwd=None):
                raise RuntimeError("encrypted")
            zipfile.ZipFile.read = boom
            try:
                inputs = {"design": {"stages": [{"id": "write"}], "ledger": []}, "package": "pkg", "sources": {}, "combinations": [{}], "package_files": {"path": str(archive)}}
                with self.assertRaises(GiveUp) as caught:
                    mod.check(inputs, base)
                self.assertNotIn("Traceback", str(caught.exception))
            finally:
                zipfile.ZipFile.read = real

if __name__ == "__main__":
    unittest.main()
