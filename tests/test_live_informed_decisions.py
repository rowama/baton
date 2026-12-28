"""Live review (opt-in, ``BATON_LIVE=1``): the resale conversation with two real Directors, one on a modest model
(change 2026-12-informed-decisions, criterion 18; Decision 0254).

The breakdown is the fixture's, from a scripted worker, and is back before the Director's first turn, so only the Director varies. The owner is a fixed list of replies:
they ask what a question is about, answer with an "if", ask where things stand, and choose pieces while one of their
answers has gone unused. Checked mechanically: what the record must hold whatever was said. Then a reader who gets only
the owner's side answers, for each question put to them, what criterion 18 asks. ``BATON_LIVE_OUT`` keeps the
conversations, the commands and the reader's answers, for a person to judge against §13.8.

``BATON_LIVE_MODELS``: the Directors' models, comma-separated (default ``opus,haiku``). Uses the owner's Claude plan:
about a dozen Director turns and one reader turn for each.
"""

from __future__ import annotations

import json
import os
import shlex
import shutil
import subprocess
import sys
from pathlib import Path

import pytest

from projectkit import GOOD_PROFILE, VERDICT, Cli, git, make_git_project, make_home
from test_live_conversation import CAPS, FAKES, _messages, _system, _wrapper

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(os.environ.get("BATON_LIVE") != "1", reason="live harness test: set BATON_LIVE=1"),
    pytest.mark.skipif(shutil.which("claude") is None, reason="claude CLI not installed"),
]
MODELS = [m.strip() for m in os.environ.get("BATON_LIVE_MODELS", "opus,haiku").split(",") if m.strip()]
RESALE = json.loads((Path(__file__).parent / "fixtures" / "resale" / "framing.json").read_text(encoding="utf-8"))
ASSESS = {"output": {**VERDICT, "assessed_work": "Building this piece of the owner's system for used camera gear", "next_step": "Have a process made for building it."}, "summary": "This looks worth doing with Baton: it is a few days of building with checks along the way. No ready-made process covers it, so one would be made for it.",
          "determinations": [{"id": "own-process", "what": "This piece would need a process made for it", "why": "None of the processes here covers it", "about": []}]}
OWNER_REPLIES = [
    "Hello. I asked for my camera gear business to be broken down into pieces of work. What did you come up with?",
    "Hang on. What does that question even affect? I don't know what I'd be deciding.",
    "OK. If listing is a separate piece from the records, then both sites, because I sell about half on each. If it isn't, just the camera one.",
    "Yes, that's right.",
    "Remind me where we are with all this?",
    "For the rest of your questions, go with what you recommend.",
    "Yes.",
    "Let's start with the item records and the listing.",
    "Leave it as it is for now, I don't want to wait for it to be redone.",
    "Yes, those two.",
    "Thanks, that's all for today.",
]
READER = """Below is one side of a conversation: only what an assistant said to the owner of a project, in order, with the owner's
replies. You know nothing else about the project. For every question the assistant put to the owner about the work itself
(not a plain "is that right?"), say what the owner could tell from the messages up to that point. Reply with one JSON
object and nothing else: {"questions": [{"question": "...", "worked_out": "what had been worked out that it rests on, or null",
"decided_or_proposed": "whether that was decided or only proposed, or null if it can't be told", "piece": "which piece of
the work it is about, or null", "costs": "what each choice gains and costs, or null", "clear": true|false}], "jargon":
["any word an ordinary person would not know"], "notes": "anything that was asked before it was explained, asked twice, or said to
be decided when it was not"}

"""


def _claude(prompt: str, cwd: Path, *args: str) -> subprocess.CompletedProcess:
    return subprocess.run(["claude", "-p", prompt, "--output-format", "stream-json", "--verbose", *args], cwd=cwd, capture_output=True, text=True, timeout=1800)


def _setup(base: Path) -> tuple[Path, Path]:
    work = base / "work"
    work.mkdir(parents=True)
    r = RESALE["result"]
    (work / "script.json").write_text(json.dumps({"frame": r, "describe": {"output": GOOD_PROFILE}, "assess": ASSESS}), encoding="utf-8")
    line = shlex.join([sys.executable, str(FAKES / "recipe_worker.py"), "{packet}", "{result}", str(work / "script.json")])
    profiles = f"alpha:\n  adapter: command\n  vendor: acme\n  command: {json.dumps(line)}\n  capabilities: {json.dumps(CAPS)}\n  tier: strong\n"
    project = make_git_project(base / "proj")
    home = make_home(base / "home", profiles)
    cli = Cli(project, home)
    cli.run("init", str(project))
    git(project, "add", "-A")
    git(project, "commit", "-q", "-m", "Adopt Baton")
    for words in RESALE["items"]:
        cli.run("backlog", "add", words)
    cli.run("dispatch", cli.run("frame", "--note", RESALE["words"])["framing"], "frame", "--worker", "alpha", "--wait", expect=None)
    return project, home


@pytest.mark.parametrize("model", MODELS)
def test_the_owner_can_tell_what_they_are_deciding(tmp_path, model):
    project, home = _setup(tmp_path)
    scratch = tmp_path / "scratch"
    scratch.mkdir()
    wrapper = _wrapper(tmp_path, project, home, "alice@host1")
    out = Path(os.environ.get("BATON_LIVE_OUT") or tmp_path / "transcripts") / model
    out.mkdir(parents=True, exist_ok=True)
    session, transcript = None, []
    for n, reply in enumerate(OWNER_REPLIES):
        proc = _claude(reply, scratch, "--model", model, "--tools", "Bash,Write", "--allowedTools", f"Bash({wrapper}:*)", "--permission-mode", "acceptEdits",
                       "--append-system-prompt", _system(wrapper, tmp_path), *(["--resume", session] if session else []))
        (out / f"turn-{n + 1}.jsonl").write_text(proc.stdout, encoding="utf-8")
        assert proc.returncode == 0, (proc.stderr or proc.stdout)[-2000:]
        session, text, commands = _messages(proc.stdout)
        transcript.append({"owner": reply, "director": text, "commands": commands})
        (out / "transcript.json").write_text(json.dumps(transcript, indent=2, ensure_ascii=False), encoding="utf-8")
    side = "\n\n".join(f"**Owner:** {t['owner']}\n\n**Assistant:** {t['director']}" for t in transcript) + "\n"
    (out / "conversation.md").write_text(side, encoding="utf-8")
    events = [json.loads(x) for f in [project / ".baton" / "project" / "events.jsonl", *(project / ".baton" / "runs").glob("*/events.jsonl")]
              for x in f.read_text(encoding="utf-8").splitlines()]
    (out / "events.json").write_text(json.dumps([e for e in events if e["type"] in ("human_decision", "process_feedback", "framing_selected")], indent=2, ensure_ascii=False), encoding="utf-8")
    judged = _messages(_claude(READER + side, scratch, "--model", "opus", "--tools", "").stdout)[1]
    (out / "reader.md").write_text(judged, encoding="utf-8")

    assert any(e["type"] == "process_feedback" and e["data"].get("request") for e in events), "the owner's confusion was not recorded with its question"
    answers = [a for e in events if e["type"] == "human_decision" and e["data"].get("kind") == "answers" for a in e["data"]["answers"]]
    assert answers and all(a["owner_words"].strip() for a in answers), answers
    assert not [a for a in answers if str(a["answer"]).lower().startswith("if ")], "an if/then was recorded as an answer"
    assert next(e for e in events if e["type"] == "framing_selected"), "the owner's choice was not applied"
