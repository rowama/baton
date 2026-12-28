## 7. The Packet Protocol

### 7.1 Packet (runtime → worker)

```
.baton/runs/<run_id>/steps/<step_path>/attempt-<n>/packet/
├── manifest.json   INSTRUCTIONS.md   output_schema.json      (a program step's packet has no INSTRUCTIONS.md)
└── inputs/<name>.json | <name>.<ext> | <name>/<n>.<ext>   (the last: each document of a `many` role, §5.1)
                                 <file> of static/, by its own name; <name>/<file> when two static inputs share one
```

```json
{
  "protocol": "baton-packet/1",
  "run_id": "r_20261101_ab12",
  "recipe": "software-feature@1",
  "recipe_sha256": "…",
  "step_path": "slices/x7f3a9c2/i1/implement",
  "attempt": 1,
  "effort": "M",
  "deadline": "2026-11-01T22:00:00Z",
  "workspace": "write",
  "exit_criteria": ["…rendered from the step's gates and output contract…"],
  "protected_paths": ["tests/acceptance/specs/**"],
  "worker_profile": "claude-code-sub",
  "worker_profile_sha256": "…",
  "inputs": [ {"name": "slice", "kind": "json", "path": "inputs/slice.json", "sha256": "…"} ],
  "not_applicable": [],
  "required_artifacts": [],
  "optional_artifacts": [],
  "prior_feedback": null,
  "packet_sha256": "…"
}
```

- `step_path` is `<step>` or, inside a group, `<group>/<instance>/<iteration>/<step>`, where `<instance>` is the runtime-assigned instance id (§5.8).
- `exit_criteria` tells the worker what "done" means (its own DoD); `deadline` bounds its internal iteration. For a step that produces a standing record (§5.1), it also says, per record, to return it (or update its file in the workspace) brought up to date, or list it in the result's `unchanged` with a reason (§7.2), and for a record this run establishes, to establish it.
- `worker_profile_sha256` covers non-secret profile fields only.
- `packet_sha256`: SHA-256 of `"baton-packet/1\n"`, then the canonical manifest JSON (sorted keys, no whitespace, `packet_sha256: null`) and `"\n"`, then `"<path>\0<sha256>\n"` for every other packet file (inputs, `INSTRUCTIONS.md`, `output_schema.json`) sorted by POSIX path. Documented in `packet.py` and tested. The manifest holds no clock reading except `deadline`, which the caller supplies.
- `workstream {id, name}` (only in a run of a named workstream, §8.6; Decision: [0208](../decisions/0208-workstreams-details.md)) and `records_active` (only for a recipe that offers an optional record, §5.1): the body of work the run belongs to and the records it keeps. Other packets have no such fields; an implicit workstream is never named (Decision: [0211](../decisions/0211-implicit-workstream-scope.md)).
- `roles_to_establish` (only in a continuing run that has some, §8.6): the standing roles with no record at the run's start, which this run establishes; `INSTRUCTIONS.md` names them in a *Records to establish* section. Other packets have no such field.
- `reconcile` (only in a merge attempt, §8.9): `[{role, input, bound_version, current_version}]`, each standing record that another run updated after this run saw it. The newer version is input `<role>.latest` (`from: project.<role>.latest`, `source {kind: latest, path, version}`), and `INSTRUCTIONS.md` asks, in a *Merge required* section, for this run's changes to be brought into it. Other packets have no such field.
- `ratings` (a recipe with axes only, §5.5): the run's rating on each axis, `null` until triage sets them, so a worker can size its work to them; `INSTRUCTIONS.md` says them in a *Ratings* section. A one-axis recipe's manifest has no such field, so its packets and hashes are unchanged.
- `questions` (every packet with instructions; Decisions: [0198](../decisions/0198-layered-questions.md), item 7, [0254](../decisions/0254-informed-decisions.md), item 9): the question format the packet asks for. `informed` is what §7.2 describes; `layered`, the format before it, asks only for each question's `brief` and each option's `means`. Intake holds a result only to what its own packet asked for, so an attempt dispatched before a rule existed is not failed for it; a question without a brief gets `detail: null`, and a request with nothing worked out gets `briefing: null` (§13.1). A program step's packet has no such field (a program asks nothing). The protocol stays `baton-packet/1`.
- `determinations: "required"` (only when the step declares it, §5.1, and a person isn't doing it; Decision: [0254](../decisions/0254-informed-decisions.md)): a completed result must carry `summary` and `determinations` (§7.2).
- `summary: "required"` (only on a step with a human gate, when a person isn't doing it; Decision: [0254](../decisions/0254-informed-decisions.md)): a completed result must carry `summary`, so the owner reads what they are approving before any document. Intake holds a result only to what its own packet asked.
- `workspace` is the step's mode (`none` | `read` | `write`); `optional_artifacts` lists declared artifacts that are not required.
- Inputs resolve only from the run's record: run inputs from the CAS blob named in `run_started`, step outputs and artifacts from the hashes in the source step's `step_passed` (or `step_imported`) event, project documents from the run's latest `project_input_bound` for the role (§8.6). Small JSON inputs (up to 16 KiB) are inlined in `INSTRUCTIONS.md`.
- A project document's entry carries `source`: `{kind, path, version, run?, step?, artifact?, revision?, decision_id?, bound_by, edited_since_accepted?}`, `kind` being `deliverable` (with the run, step and artifact that published it) or `attested` (with the attestation's `decision_id`), and `bound_by` the owner's binding decision (or `continuity` for a continuing recipe's own record, carried forward without asking, or `workstream` for its workstream's own binding, §8.6); `INSTRUCTIONS.md` says which document it is and, when it was edited since it was accepted, that the owner confirmed it as it is. Each document of a `many` role is its own entry with the input's `name`, an `index` from 1 in binding order, and the path `inputs/<name>/<index>.<ext>`.
- `prior_feedback`: `{attempt, reasons, findings?, guidance?, answers?, answers_earlier?, prior_output?, revision?, previous_round?}`: gate reasons from the previous attempt and any retry guidance; `answers` lists the owner's confirmed answers to the previous attempt's questions (`[{id, answer, owner_words}]`, §13.8), so a `blocked` step resumes with exactly what the owner confirmed; `answers_earlier` lists the owner's answers that last beyond one attempt (Decision: [0181](../decisions/0181-first-use-feedback-routing-and-answers.md), item 2): for a step, those given to it in an earlier iteration of its group or to an attempt before the previous one, and for a review of a step (its `~review`, or a findings step independent of it or reading its output), every answer given to that step, each `{step, iteration?, attempt, answers}`, oldest first, so a later round asks nothing already settled (an answer to what no question asked carries its `ask`, and its entry's `attempt` is `null`: given before the step's attempt; Decision: [0194](../decisions/0194-answers-to-a-step-that-asked-nothing.md)); `prior_output` (item 3) is `{attempt, output: "blocked/output.json", sha256}` when the previous attempt was blocked with partial output and then answered: that output is in the packet as `blocked/output.json`, so an answer accepting what the worker proposed reaches the retry with the proposal. With either, `prior_feedback` is present on an iteration's first attempt too (`attempt: 0`, no reasons); `findings` lists the open findings of a failed findings or review gate, each with its `step`, so the worker can address and disposition them (§9.2). While a revision (§8.9) is not yet accepted, `revision` is `{reason, attempt, output, artifacts, items?, inspections?, corrections?}`: `corrections`, for a return a declared correction caused (§8.5), lists what sent the work back, the cause first and then each check that reported on the same version, each `{source, attempt, gate, outcome, reasons, findings?, cases?, cause, rules?, counts?, owner_note?}` (`cases` the rejected rows of an approval answered case by case) (`counts` the use against each rule when it was authorized, `owner_note` the words of the owner's grant); the previous accepted result is in the packet as `previous/output.json` and `previous/artifacts/<name>` (hashed like any packet file); for a `foreach` source, `items` names the array whose items carry their ids. `inspections` lists each check that holds the previous version (§9.1): for every inspector and `program_verdict` gate whose subject came from this step, its latest verdict since that version was accepted, when the report was valid, did not clear and was not waived (§9.3): `{step, attempt, gate, verdict, clearance, defects, unresolved, verdict_seq, report?}`; a defect a resolver confirmed is among `defects` with `confirmed_by`, and its item leaves `unresolved`, the report in the packet as `previous/checks/<inspector>-gate<n>-attempt<k>.json`. `INSTRUCTIONS.md` lists each defect to correct and each open item that will be settled for the new version (Decision: [0229](../decisions/0229-program-verdicts.md)). In a later round of a review loop (§8.5; Decisions: [0192](../decisions/0192-loop-rounds-carry-the-previous-work.md), [0193](../decisions/0193-loop-rounds-details.md)), a step that runs again, is a direct child of the `repeat_until` group and is not a reviewer gets `previous_round`: `{iteration, attempt, output, artifacts}`, its accepted result from the iteration before, in the packet as `previous_round/output.json` and `previous_round/artifacts/<name><ext>` (hashed like any packet file), present on the round's first attempt too (`attempt: 0`); `INSTRUCTIONS.md` tells it to amend that result, keeping everything the findings, gate reasons and answers do not ask to change and the names they refer to, and not to rebuild it. A round a declared correction started gets `previous_round` in any group, a loop or not. When a declared correction reopened the group (§8.5), `previous_round` also has `corrections` (as in `revision`) and `inspections` (the program verdicts that held the subject's replaced version, as in `revision`), and `INSTRUCTIONS.md` lists what each check found. No recipe declares it, so it reaches runs already in progress. A step being revised gets `revision` instead, never both (steps inside groups cannot be revised today, so this is a guard). A reviewer gets none: it has its earlier findings in `prior_findings`.

- **Reviewer packets** (steps whose output is `baton:findings`, and review steps, §9.1) also carry `prior_findings`: `null` at the first review, else `{evaluated_at, attempt, findings}`, the previous evaluation of the same findings line with each finding's status and disposition, and with it (Decision: [0244](../decisions/0244-review-rounds.md)) `round` (the round this review is; 1 when it starts over, §9.2), `earlier?` (findings of rounds before that the previous evaluation no longer reported, each with the round that last did), `new_information?` (`[{id, text}]`, what the owner has said since), `reviewed_commit?`, and `reviewed_before?` (`[{name, path}]`: the version judged last time, under `previous/reviewed/`; for a review step the reviewed result and artifacts of that attempt, for a findings step each input that has changed since and that the recipe does not already give it). A review step's inputs are the reviewed step's declared inputs plus the result under review: `reviewed_output` (JSON) and `reviewed_<artifact>` for each registered artifact, from the reviewed attempt's `result_submitted`.

`INSTRUCTIONS.md` contains: role and step title; the rendered step prompt (small JSON inputs inlined, large ones referenced by path); protocol rules (where inputs are, where to write, echo `packet_sha256`, write `result.json` last, do not modify `packet/`, do not modify protected paths); the output schema; prior feedback (with the previous round's result to amend, in a later round of a loop); for reviewers, the earlier findings with the rule "reuse an id you still see, leave out a resolved one, check each disposition's evidence" and the job of this round (§9.2: report everything; check the fixes; only confirm); for steps shown findings, how to write `dispositions`.

A program step's packet (§5.9) differs in two ways, and only a program step's: it has no `INSTRUCTIONS.md` (a program reads no instructions; its runner reads the manifest, §6.3), and its manifest carries `program {id, sha256, lock_sha256}`. Its runner, not the program, writes the result below; the program writes only `output.json` and its artifacts (Decision: [0159](../decisions/0159-tool-runs-env-inputs-build-outputs.md)).

### 7.2 Result (worker → runtime)

```
attempt-<n>/result/  result.json  artifacts/<name>.<ext>
```

```json
{
  "protocol": "baton-packet/1",
  "packet_sha256": "…",
  "status": "completed",
  "output": { },
  "artifacts": [ {"name": "design_doc", "path": "artifacts/design_doc.md"} ],
  "notes": "",
  "questions_for_human": [],
  "process_feedback": [],
  "dispositions": []
}
```

`rating_signal` (optional; Decisions: [0144](../decisions/0144-tailoring-axes.md), [0147](../decisions/0147-tailoring-axes-details.md)): `{axis, suggested, reason}`, a worker's signal that one of the run's ratings looks wrong for what it found (in a one-axis recipe the axis is `level`). It changes nothing by itself: intake checks it (§8.10) and it becomes a pending owner decision (§5.5). A packet of a recipe with axes says so in its *Ratings* section.

`unchanged` (optional; Decision: [0196](../decisions/0196-handoff-contract-details.md), Q3): `[{role, reason}]`, the standing records (§5.1) this step hands on that it left as they were, each with a reason. A completed result of a step that produces a standing record must either return it (the artifact, or for a workspace source the file changed in the tree) or list it here, never both. A record the run establishes (§8.6) can't be listed, and a role the step doesn't hand on is refused. Intake rejects any of these like a schema failure, so the step retries. A standing record's artifact is therefore not "required" in the usual sense: intake leaves it to this rule. The packet's exit criteria say what each standing record needs (§7.1). The declaration is recorded on acceptance as `output_unchanged` (§8.7), and the step's human gate shows it under "Records left unchanged".

`dispositions` (optional): `[{step, finding, disposition, evidence}]`, a worker's `fixed` or `rejected` claims about findings it was shown (its own gates' findings, or the judges' findings of an enclosing loop; `step` is the recording step's id or path). Intake checks the evidence (§9.2); an entry that fails its check is dropped and recorded with its reasons, and the result is otherwise judged as usual (Decision: [0183](../decisions/0183-disposition-evidence-in-the-tree.md)). `accepted-risk` is not allowed here.

`questions_for_human` (Decision: [0031](../decisions/0031-structured-questions.md)) is structured, so the Director can hold a conversation from it without knowing the step's subject:

```json
{"id": "q1", "ask": "Will each site be one machine, or several?", "why": "Sets how much equipment planning is needed",
 "brief": "Decides how much equipment to plan for each site. One machine is cheaper to start and easy to add to later …",
 "best_guess": "One machine per site at first",
 "options": [{"id": "one", "label": "One machine", "means": "Plan and buy for one machine per site."},
             {"id": "several", "label": "Several", "means": "Plan for several machines per site from the start."}],
 "multi_select": false, "priority": "needed"}
```

`id` (unique in the result), `ask` and `why` are required; `best_guess`, `options` (each `{id, label, means}`), `multi_select` (default false) and `priority` (`needed` | `helpful`, default `needed`) are optional. `ask`, `why`, the brief and labels use the owner's terms, never the recipe's internal vocabulary. **Every question has two levels** (Decision: [0198](../decisions/0198-layered-questions.md), item 1): `ask` is the question in one line, and `brief` is an executive summary of about 60 to 150 words of plain text that lets an owner who is not an expert decide with confidence (Principle 6): what the answer decides, what each option means in practice with a concrete example, what each costs or gives up, and which the worker recommends and why. Each option's `means` says in one or two sentences what choosing it leads to. The packet's result rules say so (manifest `questions`, §7.1), and intake (§8.10) rejects a question without a `brief`, or an option without `means`, like a schema failure, so the step retries; recipes' prompts point to these rules rather than restating the shape. A bare string is normalized to `{id: "q<n>", ask: <string>, why: ""}` and so passes only for a packet from before the field; intake rejects an entry that is neither. Answers come back confirmed and structured (`prior_feedback.answers`, §13.8). A `completed` result may carry questions too, without blocking: choices the worker made on a reasonable guess that the owner should confirm, its guess as `best_guess`. Intake records them on `result_submitted` as `questions` for a result it accepts; they are the step's **open questions** until the owner answers them (§13.8), every round of a group counting as one step, and a later round's accepted result replaces them. Nothing waits for them: a choice the work cannot rest on until the owner decides is still `blocked`, and a recipe's review judges whether work may rest on a guess (Decision: [0184](../decisions/0184-answers-outside-a-blocked-step.md)). A blocked step's questions are also an interaction request (§13.1): its `retry` choice takes one field per question, named by the question's `id`, with `ask` as its title, `why` as its description, `options` as suggestions the answer may differ from, a list for `multi_select`, `needed` questions required and `best_guess` prefilled (Decision: [0170](../decisions/0170-interaction-requests-details.md)); the brief, each option's `means` and the recommendation go in the request's `hints.fields.<id>` (§13.1; Decision 0198).

**A question's reach and its choices** (Decision: [0254](../decisions/0254-informed-decisions.md)). A question also carries:

| Field | Holds |
|---|---|
| `about` | The pieces of work it concerns; `[]` is the whole goal or job. On a completed result of a proposing step (§5.1), ids of its own `parts`; elsewhere a few words in the owner's terms |
| `decides` | `first_version` or `lasting` |
| `change_later` | `{how: easy \| costly \| hard, why}`, `why` at most 15 words |
| `why_recommended` | With every `best_guess`: why, at most 30 words |
| `gives_up` | With a `best_guess` that has no options: what taking it would cost, at most 30 words |
| `settles` | Optional: ids of `determinations` in the same result that the `best_guess` rests on |

Each option also has `pros` and `cons`, one to three each, at most 15 words apiece ("None found" is a valid con). With options, `best_guess` is the label of one of them, except on a multi-select question; Baton reads an option's id, or other capitals, as its label rather than refuse it.

**What was worked out** (Decision: [0254](../decisions/0254-informed-decisions.md)). Two optional fields on the envelope, for a `completed` or a `blocked` result, let the owner hear the situation before a question about it:

```json
"summary": "Five pieces: item records, phone capture, listing, shipping, accounting. Each would be custom software, built once.",
"determinations": [{"id": "listing-separate", "what": "Listing is a piece of its own", "why": "It changes when a site changes; the rest doesn't",
                    "about": ["listing"], "change_later": {"how": "costly", "why": "The pieces would be divided again"}}]
```

`summary` is at most 45 words. There are at most 12 `determinations`, each with a unique `id`, `what` (at most 25 words), `why` (at most 40), `about` (as on a question) and an optional `change_later`. A step that declares `determinations: required` (§5.1) must give both, and a step with a human gate must give `summary`. Intake records them on `result_submitted` for a result it accepts, and a later accepted result of the step replaces them, as it does its questions. They are proposals: whether the owner has decided one is derived from the record (§13.1, *Briefing*), never stated by the worker.

**Limits have slack** (Decision 0254, item 13). The worker is told each limit; intake refuses only a text more than half as long again (over 22 words for a limit of 15), because a refusal repeats the whole step.

`status` is `completed`, `blocked` (needs an owner answer) or `failed`. Workers write only inside `result/`, except `workspace: write` steps, whose changes are checked by gates and recorded through `commit_sha` in `output`. `process_feedback` lets workers report friction (§12.4).

Only a `completed` result must satisfy `output_schema.json` and provide required artifacts. A `blocked` or `failed` result may return partial `output` or `{}` and no artifacts; intake retains its result envelope but does not register that output or artifacts for downstream use. A `blocked` result's partial output is kept in the CAS as `result_submitted.blocked_output_sha256`, never as `output_sha256`, so nothing consumes it; it reaches only the retry after the owner's answers (`prior_output`, §7.1; Decision: [0181](../decisions/0181-first-use-feedback-routing-and-answers.md)). Envelope, protocol and packet-hash checks still apply. Packet exit criteria and result instructions state this exception explicitly: an unanswered owner choice must never be invented merely to satisfy a completed-output schema.

**A program's run record** (§5.9; Decision: [0229](../decisions/0229-program-verdicts.md)). After the program ends, the program runner (§6.3) writes `execution.json` beside `result.json`: `{format: baton-program-run/1, packet_sha256, child: {exit_code, left_running}, report: {state, error?}}`, `state` being `read`, `missing` (no `output.json`), `invalid` (unreadable, not an object, an undeclared file or a missing `met`), `not_met` or `not_examined` (the program failed first). It is the runner's own observation, never the program's: a `program_verdict` gate takes execution and report validity from it and from the supervisor's record of the runner (§8.10), never from the result's `notes` or the program's output. Steps without that gate ignore it.
