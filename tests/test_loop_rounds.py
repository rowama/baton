"""A later round of a review loop starts from the previous round's work (§7.1, §8.5; Decisions 0192, 0193).

Change 2026-12-loop-rounds-carry-their-work, slice 1: in iteration n > 1 of a ``repeat_until`` instance, a step
that runs again (reviewers excepted) gets its own accepted result from iteration n-1 as ``previous_round/``, with
``prior_feedback.previous_round`` and an INSTRUCTIONS section, without any recipe change.
"""

from __future__ import annotations

import json
from pathlib import Path

from baton import engine

from runkit import write_result
from test_groups import CLEAN, HIGH, begin, ids, run_step, start_run, store, write_recipe  # noqa: F401 (store is a fixture)


def loop_recipe(root: Path) -> Path:
    """outline (once) -> loop of design (with a document) and a findings audit: the recipe-builder@7 shape, no new inputs."""
    return write_recipe(
        root,
        [
            {
                "id": "shape", "repeat_until": "group.steps.audit.gates.passed", "repeat_from": "design", "max_iterations": 3,
                "steps": [
                    {"id": "outline"},
                    {
                        "id": "design", "depends_on": ["outline"],
                        "inputs": [
                            {"name": "outline", "from": "group.steps.outline.output", "required": True},
                            {"name": "open_findings", "from": "group.previous_iteration.findings", "required": False},
                        ],
                        "artifacts": [{"name": "design_doc", "required": True, "media_type": "text/markdown"}],
                    },
                    {
                        "id": "audit", "depends_on": ["design"], "output_schema": "baton:findings",
                        "inputs": [{"name": "design", "from": "group.steps.design.output", "required": True}],
                        "gates": [{"type": "findings", "block_on": ["critical", "high"]}],
                    },
                ],
            },
        ],
    )


DOC1 = b"# Design\n\n## Stage S1 Discovery\n"


def round_one(ctx) -> str:
    inst = ids(ctx, "shape")[0]
    base = f"shape/{inst}"
    run_step(ctx, f"{base}/i1/outline", {"o": 1})
    p = begin(ctx, f"{base}/i1/design")
    assert p.manifest["prior_feedback"] is None  # round 1: nothing before it
    assert not (p.dir / "previous_round").exists()
    write_result(p, {"stages": ["S1"]}, artifacts={"design_doc": ("design.md", DOC1)})
    engine.submit(ctx, f"{base}/i1/design")
    _, out = run_step(ctx, f"{base}/i1/audit", HIGH)
    assert out.outcome == "next_iteration"
    return base


def test_a_later_round_gets_its_previous_round_and_is_told_to_amend_it(store, tmp_path):
    ctx = start_run(store, loop_recipe(tmp_path / "r"))
    base = round_one(ctx)
    p = begin(ctx, f"{base}/i2/design")
    pr = p.manifest["prior_feedback"]["previous_round"]
    assert pr == {"iteration": 1, "attempt": 1, "output": "previous_round/output.json",
                  "artifacts": [{"name": "design_doc", "path": "previous_round/artifacts/design_doc.md"}]}
    assert p.manifest["prior_feedback"]["attempt"] == 0 and p.manifest["prior_feedback"]["reasons"] == []
    assert json.loads((p.dir / "previous_round/output.json").read_bytes()) == {"stages": ["S1"]}
    assert (p.dir / "previous_round/artifacts/design_doc.md").read_bytes() == DOC1
    text = (p.dir / "INSTRUCTIONS.md").read_text(encoding="utf-8")
    assert "## The previous round" in text and "previous_round/artifacts/design_doc.md" in text and "Do not rebuild it" in text
    # The findings still arrive as before.
    assert "token never expires" in text

    # A second attempt in the same round still has it.
    write_result(p, {"stages": ["S1", "S2"]})  # the required document is missing: rejected, another attempt
    assert engine.submit(ctx, f"{base}/i2/design").outcome == "retry"
    p2 = begin(ctx, f"{base}/i2/design")
    assert p2.manifest["prior_feedback"]["previous_round"]["iteration"] == 1

    # The audit (a reviewer) gets no previous round: it has prior_findings.
    write_result(p2, {"stages": ["S1", "S2"]}, artifacts={"design_doc": ("design.md", DOC1 + b"## Stage S2\n")})
    engine.submit(ctx, f"{base}/i2/design")
    pa = begin(ctx, f"{base}/i2/audit")
    assert "previous_round" not in (pa.manifest["prior_feedback"] or {})
    assert not (pa.dir / "previous_round").exists()
    write_result(pa, HIGH)
    engine.submit(ctx, f"{base}/i2/audit")

    # Round 3 starts from round 2's accepted result, not round 1's.
    p3 = begin(ctx, f"{base}/i3/design")
    assert p3.manifest["prior_feedback"]["previous_round"]["iteration"] == 2
    assert json.loads((p3.dir / "previous_round/output.json").read_bytes()) == {"stages": ["S1", "S2"]}


def test_a_step_that_ran_once_gets_no_previous_round(store, tmp_path):
    root = write_recipe(
        tmp_path / "r",
        [{"id": "loop", "repeat_until": "group.steps.review.gates.passed", "max_iterations": 2,
          "steps": [{"id": "draft"},
                    {"id": "review", "depends_on": ["draft"], "output_schema": "baton:findings",
                     "gates": [{"type": "findings", "block_on": ["high"]}]}]}],
    )
    ctx = start_run(store, root)
    inst = ids(ctx, "loop")[0]
    run_step(ctx, f"loop/{inst}/i1/draft", {"v": 1})
    run_step(ctx, f"loop/{inst}/i1/review", HIGH)
    p = begin(ctx, f"loop/{inst}/i2/draft")  # no repeat_from: the whole group runs again
    assert p.manifest["prior_feedback"]["previous_round"]["iteration"] == 1
    assert json.loads((p.dir / "previous_round/output.json").read_bytes()) == {"v": 1}


def test_the_packet_is_deterministic(store, tmp_path):
    from baton.packet import build_packet

    from runkit import WRITER

    ctx = start_run(store, loop_recipe(tmp_path / "r"))
    base = round_one(ctx)
    a = build_packet(ctx, f"{base}/i2/design", "owner", WRITER, into=tmp_path / "a")
    b = build_packet(ctx, f"{base}/i2/design", "owner", WRITER, into=tmp_path / "b")
    assert a.sha256 == b.sha256 and a.manifest["prior_feedback"]["previous_round"]["iteration"] == 1


def test_packets_outside_loops_are_unchanged(store, tmp_path):
    root = write_recipe(tmp_path / "r", [{"id": "one"}])
    ctx = start_run(store, root)
    p = begin(ctx, "one")
    assert p.manifest["prior_feedback"] is None and not (p.dir / "previous_round").exists()
