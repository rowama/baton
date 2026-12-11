## 14. Versioning and Trying New Versions

### 14.1 What is versioned

| Thing | Version recorded in | Pinned by |
|---|---|---|
| Runtime | `baton.lock` (`runtime`) | project |
| Packet protocol (`baton-packet/N`) | manifests, results | run |
| Event schema (`baton-events/N`) | `run_started`, project log | run |
| Recipe format (`baton-recipe/N`) and recipe version | `recipe.yaml`, lockfile, `run_started` | project; workstream (`recipe: id@version`, an approved vendored version, else the newest vendored, §4.3; Decision: [0208](../decisions/0208-workstreams-details.md)); run |
| Capability vocabulary (`baton-capabilities/N`) | recipe, lockfile | project |
| Skills | vendored with the runtime version | project |
| Interaction requests (`baton-interaction/1`) | each request (`format`), built when asked for and never stored; schema in `formats/baton-interaction-1.schema.json` (§13.1; Decisions: [0169](../decisions/0169-interaction-requests.md), [0170](../decisions/0170-interaction-requests-details.md)) | runtime |
| Manual | ships with the runtime (`baton/_data/manual`), so `baton help` matches the pinned version (§13.10) | project, with the runtime |

**Launcher.** The `baton` command installed on a machine is a thin launcher. It reads `baton.lock` in the current repo and runs that exact runtime version, installing it into `~/.baton/versions/` on first use (via `uv`). `BATON_VERSION` overrides it for one invocation. Different projects, branches and worktrees on one machine can therefore use different Baton versions without conflict.

Decision: [0051](../decisions/0051-launcher-mechanics.md) (with §18 #15).
- **The launcher is the package's own entry point** (`baton.launcher:main`, also `python -m baton`). Before anything else it finds the project (`--project`, `BATON_PROJECT`, or the nearest `.baton/project.yaml`), reads `runtime` from `baton.lock` and, when that is the running version (the healthy case), runs in-process. Otherwise it re-runs the same command line under `~/.baton/versions/<v>/` (that version's own Python, `-m baton`). Which version: `BATON_VERSION` if set; `upgrade --to <v>` runs under `<v>` (so the new runtime vendors its own skills), `upgrade` alone under the launcher's own version; `init`, or no project, the launcher's own version; otherwise the lockfile's.
- **Installing** a missing version uses uv (checked against uv 0.13.7): `uv venv <dir>`, then `uv pip install --python <dir's python> "baton[<extras>] @ <source>"`. `~/.baton/launcher.yaml` (optional, machine-local) sets `source` (a URL template with `{version}`; default `git+https://github.com/rowama/baton@v{version}`, so releases are tagged `v<version>`), `extras` (default `[api, keyring]`, Decisions [0116](../decisions/0116-launcher-default-extras-include-api.md), [0123](../decisions/0123-keys-keyring-then-file.md); e.g. `[mcp, api]`; an explicit list, even empty, replaces the default) and `python` (for `uv venv`); `BATON_UV` names the uv executable. Without uv the launcher refuses, naming uv's install page and the directory a version may be installed into by hand. A version directory counts as installed once it holds `.baton-installed` (written after the installed runtime reports the expected version); installs are serialized by a file lock.
- **No loops.** The re-run process gets `BATON_LAUNCHED=<v>`, refuses if it is not that version, and removes the variable, so hooks and gates it starts launch afresh.
- Worktrees have their own `.baton/cache/`, so two worktrees of one project run two versions side by side.

### 14.2 Compatibility and migration

- A runtime reads all older format versions it declares as supported, and continues runs started under them.
- A run keeps its recipe version and hash for its whole life. Upgrading a recipe mid-run requires an owner decision and is recorded.
- Vendoring or upgrading a recipe compares its step-id signatures with every version recorded in the lockfile; changed or reused ids need an owner decision (§5.8).
- When a format cannot be read, the runtime refuses and names `baton migrate`. Migration is explicit, previewable (`--dry-run`), recorded (`migrated`), committed separately, and never rewrites earlier events: it appends a migration record and writes new-format files alongside.

Decision: [0052](../decisions/0052-format-window-migrate-upgrade.md).
- **Format families and the readable window** (§18 #15). The stored formats a project keeps are families: event logs (`baton-events/N`, per event), the lockfile (`baton-lock/N`) and vendored recipes (`baton-recipe/N`). Each has a current version and a chain of upcasters (`N → N+1`) kept from version 1 forever. A runtime reads the **current and previous** version directly, upcasting in memory; its new events are written in the current format, so one log may hold two versions. An older version is refused with `format.needs_migration` (`events.needs_migration`, `lock.needs_migration` in `check`), naming `baton migrate`; a version newer than the runtime is refused (`format.too_new`; `*.unknown_format` in `check`), naming the launcher. The packet protocol is per attempt and not migrated (in-flight attempts are finished first).
- **`migrate`** (`baton migrate [--dry-run]`): `--dry-run` reports every file below the window and writes nothing. Otherwise (refused while workers are running, or when something is too new to migrate): an event log gets an upcast copy of all its events so far alongside (`events.migrated-<seq>.jsonl`, each event keeping its `seq` and `sha256`) and a `migrated` record appended to it; readers verify the hash chain on the original lines (it does not depend on the format) and interpret earlier events from the copy named by the latest `migrated` record, whose hash it must match. A vendored recipe gets `.baton/recipes/<ref>.migrated.json` (the upcast recipe plus the hash of the `recipe.yaml` it came from), outside the package hash, so runs keep their pinned hash. The lockfile is rewritten in the current format with the current formats. Each is recorded as `migrated`; one commit holds exactly the migration (`baton(migrate): …`).
- **`upgrade`** (`baton upgrade [--to <v>]`) runs under the target version (the launcher sees to it; `--to` naming another version is refused, `upgrade.wrong_runtime`). It refuses when the project holds a format the target cannot read or migrate (`upgrade.unreadable`, e.g. a downgrade too far), then sets `runtime` and `formats` in the lockfile and re-vendors both skills (replacing edited copies, listed in the result). Nothing else changes, in one commit (`baton(project): upgrade runtime <a> -> <b>`). Files that now need migration are reported with the hint.
- **Step-id signatures** (§5.8). Vendoring compares the new version's per-step signatures with every recorded version of that recipe: `signature_changed` (a kept id whose kind, enclosing group, output schema hash or required capabilities differ) and `retired_id_reused` (an id an earlier version had, absent from every recorded version since, back again). Either returns `needs_owner` (exit 4) with the flags and vendors nothing; repeating with `--approved --note "<owner's words>"` records `human_decision {kind: vendor, …}` in the project log and keeps `decision {decision_id, note, flags}` in the lockfile entry. As with `push`, the runtime requires the words and the director skill the actual approval.
- **Worker identity** (Decision: [0075](../decisions/0075-model-identity-separate-from-route.md)). Profiles gained `creator`, `model_id`, `provider` and `resource` (§6.1), and `worker_selected` and `sme_requested` record them; the fields are additive, so no format version changed. A profile's `vendor` is read as `creator`. `worker_selected` also gained `excluded` (`[{profile, reasons}]`), additive in the same way: an older event is read as `excluded` unknown. An older event is read as `creator` = its `vendor`, model identity unknown; no migration guesses an identity, and one would need evidence for each record.
- **Recipe scope and provenance** (Decisions: [0103](../decisions/0103-recipe-provenance.md), [0105](../decisions/0105-recipe-scope-and-parent-additive.md)). Recipes gained the optional `scope` block and `parent` field (§5.1); both are additive, so `baton-recipe/1` did not change and no upcaster is needed. A recipe written without them reads as `parent` unrecorded.
- **Recipe upgrade mid-run** is deferred: a run keeps its recipe version and hash for its whole life (`run.recipe_mismatch`); new work items use the new version.

### 14.3 Trying a new version on a real project

1. `git worktree add ../<project>-trial -b baton-trial`
2. In the trial worktree: `baton upgrade --to <version>`. This updates the lockfile and re-vendors skills, with no other changes.
3. Run real work there: new work items, or existing runs moved to the branch (release the lease on main first; a run lives on one branch at a time).
4. **Adopt:** merge the branch. New runs merge cleanly because each run has its own directory. **Abandon:** delete the branch and worktree; nothing leaks except machine-local logs.

Recipes are trialed the same way: vendor a new recipe version on a branch, start new work items with it, then merge or discard.

### 14.4 Recipe upgrades and obligations

Decisions: [0213](../decisions/0213-upgrade-obligations-details.md), [0214](../decisions/0214-upgrade-obligations-mechanics.md); change 2026-12-upgrade-obligations. Vendoring checks a new version's step ids and programs (§14.2, §5.9); none of that shows whether it still honors what a project relies on. An **obligation** is what a workstream's active records promise (§5.1, §8.6): each record it keeps (where, in what format, under which checks), each it hands on (and who reads it), and each it reads (and in which formats).

`obligations(recipe?, workstream?, source?)` (CLI `obligations <id@version> [--workstream <id>] [--source <package>]`, §13.1) is read-only. It compares, for a workstream, the version it uses now (`from`: its pin, else the newest vendored) with `to` (a vendored version, or a package at `source` not yet vendored). Without `workstream` it covers every workstream that would take `to` by itself, which is only when `to` is newer than every other vendored version: each named workstream of the recipe without a pin, and the recipe's shared implicit workstream (`~<recipe>`) when it has an active run or published a standing record (U3); a pinned workstream takes a version only through `workstream set` (§13.1). Records are matched by their current name through the recipe's renames (§5.1), so a rename is one record that changed.

Each record that changes gets one entry `{role, was?, changes, needs_decision, detail, consumers?, writers?, review?}`; `changes` lists every kind that applies, in this order:

| Kind | When | Needs a decision |
|---|---|---|
| `added_intrinsic` | A new record every run must keep or hand on, or a new required read | yes |
| `renamed` | Declared with `renamed_from` | yes |
| `ambiguous` | An earlier name leads to two roles, or a removed record has a likely successor (same path or description) that no `renamed_from` names; it is treated as removed, never guessed | yes |
| `moved` | Its path, rendered over the workstream's paths, differs | yes |
| `bundle_layout` | It became or stopped being a bundle, or a bundle read's `file` changed | yes |
| `format_changed` | Its `format` (then `review: true`: the Director offers a domain review, never starting one itself) or its media type differs | yes |
| `assurance_changed` | A truth check (a gate on its producing step, or one `for` it, §5.1) was removed or made advisory; `standing` or `concurrency` changed; or it became optional (adoption keeps it chosen, Decision 0208 Q3) | yes |
| `removed` | It is gone, or a read the workstream's own `bind` names is gone; `detail` names its last accepted version and says it stays available, and its readers keep that version until the owner switches them (Q7) | yes |
| `reads_unreadable` | The record a role reads (its own standing record's latest accepted version, or what its standing binding `from` another workstream binds) is in a format the new version does not read (`formats`, §5.1) | yes |
| `compatible` | Only its description changed: the author says it is compatible (U2) | no |
| `added_optional` | A new optional record, off until a workstream chooses it | no |

A record has no schema of its own in `baton-recipe/1` (an artifact has a media type; a step's output schema is the step's, §5.8), so "the schema differs with the same format" is the description or media type differing.

- **Consumers** of a record the workstream hands on: each other workstream with a standing binding `from` it, with the formats its role reads (`reads`) and `misreads: true` when the new format is not among them; and each active run of another workstream that bound one of its versions.
- **Writers** (Q6): each active run of this workstream on another version whose records keep it as a standing record or bundle, with its version and whether it holds the record's lease or write grant now (`holds`). An adoption names them; nothing is stopped by it.
- **Reverting** (Q2): when `to` is older than `from` (`reverting: true`), a kept record whose latest accepted format `to` does not read is `reads_unreadable`, and `detail` names the newest earlier version in a format it does read, the one to recover, or says there is none.
- The result is `{recipe, to, workstreams [{workstream, name?, from, to, pinned, reverting, records, unchanged, needs_decision}], needs_decision, text}`: `unchanged` counts the records nothing changed for; `text` is one line per change in the owner's terms, each marked "needs your decision" or "carries forward".
