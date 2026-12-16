## 9. Gates and Reviews

### 9.1 Gate types

| Type | Behaviour | Passes when |
|---|---|---|
| `schema` | Recorded at intake | Output valid |
| `script` | Runs a command (`cwd`, `timeout_s`) under a clean env; output redacted into CAS. The command renders `project.*`, `paths.*`, `run.id` and `run.slug` (the value `publish.to` gets; Decision: [0107](../decisions/0107-gate-run-slug.md)) and, for a step in a `foreach` instance, `item.*` (the instance's current item; a text value only when it holds letters, digits and `._@:+/-`, since the shell runs the command, otherwise the render fails as a configuration error; Decision: [0164](../decisions/0164-builder-engineered-tools-details.md)); its environment carries `BATON_RUN_ID` and `BATON_STEP_PATH`, so a helper can read the step's submitted result from the run's record (`baton guides check --artifact`, §5.3) | Exit 0 |
| `review` | The runtime readies a **review step** `<step_path>~review` and the step waits in `verifying`. The Director picks a reviewer from `eligible` (`reviewer_requires`, `independence`) and dispatches it like any step; its packet holds the step's inputs, the result under review and the rubric (§7.1); it returns `baton:findings`. A rejected reviewer result is retried as the review's own attempt; abandoning an escalated review fails this gate | No finding at a `block_on` severity is open (§9.2) |
| `findings` | For a step whose own output is findings (e.g. a code-review step). Records `findings_recorded` | Same rule |
| `human` | Step waits in `awaiting_human`; the Director records the owner's decision | Approved |
| `provenance` | Implicit: every referenced artifact was registered through intake | Always enforced |
| `workspace` | Implicit on `read` and `none` steps done by a worker that can touch files (§6.3) | The working tree is unchanged; otherwise the step escalates (`workspace_modified`) |
| `protected` | Implicit on steps with `protect` (§9.4) | No change; in `warn` mode, the owner approves the change |
| `locked` | Implicit on every step dispatched while an approved set of files is locked (§9.4) | No change to the set; in `warn` mode, the owner approves the change. Never waived |
| `bundle` | Implicit on every `workspace: write` attempt of a run that holds no write grant on some bundle (§8.9; Decision: [0212](../decisions/0212-bundle-mechanics.md), B5). At dispatch, `dispatched.bundles` records each such bundle's edits since acceptance (path to git blob) | The attempt changed none of them; otherwise `bundle_path_modified {bundle, path, changed}`, the change is preserved under `refs/baton/recovery/<run>/<attempt>` (`bundle_recovered {cause: no_grant}`), the bundle is put back as it was at dispatch, and the step escalates (`bundle_modified`). Never waived |
| `record_format` | Implicit on a top-level step that produces a standing record or bundle (§5.1, §14.4; Decisions: [0213](../decisions/0213-upgrade-obligations-details.md) Q6, [0214](../decisions/0214-upgrade-obligations-mechanics.md) U5), after the `bundle` gate and before the declared gates | Each record it would publish (one it does not declare `unchanged`) is in a format at least as new as its latest accepted version's; otherwise `record_format_older {role, run_format, latest_format, latest_version}`, the step escalates (`record_format_older`) with its result kept and nothing published. Waivable by the owner (`waive <run> <step> record_format`), which goes on to the declared gates; never retried by itself, since a retry would produce the same format |

Common options: `advisory: true` (records, never blocks); `applies_to: [levels]`, or in a recipe with axes `applies_to: {axis: [values]}` (it applies when any listed axis's rating matches; gates that differ by axis are separate entries, §5.5; Decision: [0144](../decisions/0144-tailoring-axes.md)); any blocking `script`, `review`, `findings`, `independence` or `protected` occurrence can be waived (§9.3), never `locked`. Gate reasons and open findings become `prior_feedback` on retry or `group.previous_iteration.findings` in a loop.

For the proposed program verdict gate, a defect confirmed by the designated reviewer blocks clearance on the same terms as a defect found by the program. Record its source and require correction or a permitted owner waiver that covers that defect on the held result. Decision: [0234](../decisions/0234-program-verdict-resolution.md).

### 9.2 Findings and dispositions

Runtime-owned findings schema (`baton:findings`); reviewers must return it, so nothing is parsed from prose:

```json
{
  "findings": [ {"id": "F1", "severity": "high", "location": "src/auth.py:42", "title": "…", "detail": "…", "suggested_fix": "…"} ],
  "coverage": {"complete": true, "notes": ""}
}
```

Severities: `critical | high | medium | low`. `coverage.complete: false` (e.g. a reviewer that could not run socket tests) marks the result "partial" in every record.

**Lines and ids.** The repeated evaluations of one review form a *line*: `<step_path>#<gate>` at top level, `<instance path>/<step id>#<gate>` inside a group (the same across iterations). A finding is its line plus the id the reviewer gave it; each reviewer gets the previous evaluation with its dispositions (`prior_findings`, §7.1) and reuses the id of a finding it still sees.

**Statuses.** At each evaluation a reported finding is `open`, except one the owner accepted as a risk at the previous evaluation, which stays `accepted-risk` while it is reported again. A previous finding the new review does not report is `resolved` (a `fixed` or `rejected` claim on it is thereby *confirmed*). A disposition takes effect only at the next evaluation (Decision: [0035](../decisions/0035-dispositions-next-evaluation.md)): nothing waits for dispositions, a failed gate retries or ends the iteration at once, and accepting the current failure as is takes a waiver (§9.3). Only the latest evaluation of a line can be dispositioned.

| Disposition | Requirement |
|---|---|
| `fixed` | A commit that exists, or a `file:line` in the working tree as it is when the disposition is checked, uncommitted files included: a worker's own new result (a design round's new document, cited by its path from the project root) and a workspace step's uncommitted change are the fix, and Baton commits them only after intake (Decision: [0183](../decisions/0183-disposition-evidence-in-the-tree.md)); confirmed by the next review not reporting it |
| `rejected` | A `file:line` that exists at the reviewed commit (the git HEAD recorded when the review was dispatched; the working tree outside git), or a test reference `path::name` whose file exists now (in the working tree) and contains the name |
| `accepted-risk` | An owner decision id: `decide <step_path>#<finding> accept-risk --note "<owner's words>"` records the decision and the disposition; `disposition … accepted-risk --evidence <decision id>` cites it. Nobody else can set it |

Set by a worker (in `result.json`, §7.2) or by the Director relaying evidence (`disposition`). A Director's `fixed`/`rejected` closes the finding in the record until a later review reports it again.

**Worker dispositions are provisional** (§18 #12). A worker may set `fixed` or `rejected` in its result with evidence, and intake checks that the evidence exists. A checked claim alone never closes a finding: an independent review must confirm it. A worker's claim that fails its check (evidence that does not exist, or a finding the step was not shown) is dropped and recorded with its reasons on `result_submitted` (`dispositions_dropped`, shown in the step's record); the result itself is judged as if the claim had not been made, since a claim never closes a finding by itself (Decision: [0183](../decisions/0183-disposition-evidence-in-the-tree.md)). A Director's `disposition` with bad evidence is still refused. If the next review re-reports the same finding id, the finding is open again, whatever the worker said. A worker disposition with no later review to confirm it does not close the finding; only the Director (relaying evidence) or the owner can close it there. A worker and a reviewer who keep disagreeing are settled only by the owner, with `accepted-risk` or a waiver; in a loop, the iteration limit escalates the disagreement. A disposition never makes a finding unconditionally closed on a worker's word alone. Mediating disputes is deliberately not built (§18 #18).

Per reviewer profile and qualified step (`<recipe_id>@<version>/<step_path>`, §5.8), the runtime keeps counts by severity and disposition, plus iterations to clean. These feed the process SME and never block. (Everything they need is in `findings_recorded` and `finding_dispositioned`; the statistics are derived on demand for the process SME, §12.4.)

### 9.3 Waivers

`waive(run, step_path, gate, reason)` needs an owner decision and covers one gate occurrence only (e.g. grandfathering a step approved before a gate existed, or allowing one self-review). It never changes the recipe; waivers show in every dependent record.

Decision: [0036](../decisions/0036-waivers.md).
- **Naming.** `gate` is a declared gate's index, its type when the step declares exactly one of that type, `independence` (the step's own; a review gate's reviewer independence is waived on the review step `<step>~review`) or `protected`. Waivable: `script`, `review` and `findings` gates, `independence`, `protected`. Human gates are decided, not waived; schema failures are rejections.
- **Decision.** As with `revise`, the runtime requires the reason, recorded verbatim as a `human_decision` (`kind: waiver`) followed by `gate_waived`; the director skill requires the owner's approval first.
- **Which occurrence.** The failed occurrence the step still holds, if any (`scope: held`): an escalated step whose last attempt failed this gate (`attempts_exhausted`, or `repeated_failure`, §8.8) resumes verification of that attempt with its later gates; a judge at its iteration limit counts as passed and the iteration goes on (refused when later blocking gates of that judge never ran). Otherwise the next occurrence (`scope: next`): consumed by the next evaluation of that gate whatever its outcome (a would-be failure is recorded as `gate_passed` with `waived` and the reasons; a pass with `waiver_unused`), or for `independence` by the next dispatch of the step, whichever worker is chosen. One pending waiver per step path and gate.

### 9.4 Protected files

`protect: [globs]` (warn) or `protect: {paths: [globs], on_violation: warn | fail}` (default `warn`). Globs use `*`, `?` and `**`, relative to the project root. The runtime hashes matching files (outside `.git` and `.baton`) when the attempt is dispatched (recorded in `dispatched`) and again at intake. A change records `protected_path_modified`. In `warn` mode the step waits on the owner like a human gate (Decision: [0037](../decisions/0037-protected-warn-waits-on-owner.md)): `approve` keeps the change and the step goes on; `reject` fails the gate (the owner or the next attempt reverts it). In `fail` mode the gate fails. A pending `protected` waiver lets one change through.

**Approved file sets** (Decision: [0173](../decisions/0173-builder-context-and-locks-details.md)). A `human` gate may declare `locks: [globs]` (on violation `warn`) or `locks: {paths: [globs], on_violation: warn | fail}`, the shape `protect` has, with the same glob and matching rules. The mode belongs to the lock, not to the steps it binds: most of them declare no `protect`, and only write steps may.

- **Recording.** When the owner approves the gate, `files_locked` records the sha256 of every matching file, on the gate's step, after its `gate_passed` (a waived gate locks nothing). Its key is the gate with instance ids dropped, so a later approval of the same gate (in another iteration or instance) supersedes the set. The step's own deliverable, published after the approval, joins the set as published, and so does a publish the owner decided (§10.4).
- **Binding.** Every step of the run dispatched afterwards is bound, including later group instances; its `dispatched` lists the live locks (`locks [{key, seq}]`).
- **A change made outside any step** (by the owner or the Director, between steps) is found when the next step is dispatched. It cannot be blamed on an attempt, so it never fails one: dispatch is refused (`dispatch.locked_files_changed`, naming the files, the lock and the commit to restore them from), and `pending_decisions` shows a `locked_change` decision (`ref` = `lock:<step_path>#<gate>`). The owner either has the files restored (dispatch then goes on) or accepts the change (`accept`), which records the set again with the changed files as they are now (`files_locked`, `cause: change_accepted`).
- **A change made by a step** is found at its intake, after the `protected` gate, by the implicit `locked` gate: `locked_path_modified {locks [{ref, step_path, gate, mode, changed}], mode}`. `warn`: the step waits on the owner; `approve` keeps the change and records each changed set again (`cause: change_approved`), `reject` fails the gate. `fail` (any changed lock declaring it): the gate fails. While the attempt is in flight, its own check decides, so no `locked_change` decision is shown for that lock. A failed attempt's change is still there at the next dispatch, which waits until the files are restored or the owner accepts it. No waiver covers a lock (`waive.not_waivable`): an approved set changes only by the owner's decision.
- **Publishing** a deliverable over a locked file, from any step but the lock's own, is a publish conflict the owner decides (§10.4).
- **Release.** Revising the gate's step, or its going stale, releases the lock with the approval it came from; approving the gate again records a new set. A run that has ended holds no locks.
- **Visibility.** `status` lists the live locks (`locks [{ref, step_path, gate, globs, mode, files, decision_id, locked_seq, commit?, changed?}]`, present only when there are any); `explain` gives a line for each; the step record shows `files_locked` and `locked_path_modified`; `plan` notes a locking gate.
