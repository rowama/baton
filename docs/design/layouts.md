## 4. Layouts

### 4.1 Runtime repository (installed as a pinned tool)

```
baton/
├── pyproject.toml   README.md
├── src/baton/
│   ├── models.py            # pydantic models for everything below
│   ├── data.py              # shipped data lookup; strict YAML (duplicate keys rejected)
│   ├── refs.py              # input-reference grammar (§5.2) parser
│   ├── recipe.py            # load, validate, neutrality lint, per-level plan, group validation
│   ├── vocab.py             # capability vocabulary
│   ├── profiles.py          # worker profiles, secrets, env construction, PATH resolution
│   ├── routing.py           # eligibility, preferences, independence
│   ├── known_workers.py     # known-workers data: schema and validation (§6.4)
│   ├── accounts.py          # connect, re-key and disconnect an API account (§6.4, §13.9)
│   ├── prefs.py             # the machine-level preferences file (§8.4)
│   ├── manual_gen.py        # generated manual topics: provider pages from the provider directory (§13.10)
│   ├── manual.py            # the manual: topics, anchors, validation, search (§13.10); manual_cli.py checks the examples against the CLI
│   ├── ui.py                # the optional local setup page: server and API (§13.9); imported only by `baton ui` and `ui`
│   ├── store.py             # event logs (run + project), CAS, SQLite cache rebuild
│   ├── state.py             # the one state machine
│   ├── groups.py            # foreach / repeat_until expansion and aggregate state
│   ├── packet.py            # packet builder (the critical module)
│   ├── intake.py            # result validation, gates, findings
│   ├── reviews.py           # review steps, findings lines and statuses, evidence, waivers, protected files
│   ├── briefing.py          # what has been worked out, proposed or decided, for the briefing on a request (§13.1)
│   ├── overview.py          # the project's shape: summary, one piece, everything; and what changed since the owner last decided (§13.1)
│   ├── questions.py         # open questions: what a completed result asked the owner to confirm (§7.2, §13.8)
│   ├── supervisor.py        # detached per-dispatch supervisor, markers, deadlines, hooks
│   ├── classify.py          # failure classification rules (data-driven)
│   ├── project.py           # project root, project.yaml, lockfile access, vendoring, profile loading
│   ├── locks.py             # run leases, workspace lock, project lock
│   ├── publish.py           # deliverables + drift
│   ├── adopt.py             # detect, research/seed/baseline helpers
│   ├── frame.py             # framing (§11.6): recipe listing, the select gate, selection and run creation
│   ├── labels.py            # plain-language labels for decision options (§13.8)
│   ├── sme.py               # expert consultation; platform facts/incidents; process feedback
│   ├── permissions.py       # action permissions
│   ├── gitops.py            # checkpoint commits, pushes
│   ├── redact.py            # secret redaction for anything committed
│   ├── docs.py              # step records, run summaries, explain
│   ├── versions.py          # lockfile, format families and windows, migrations, upgrade
│   ├── launcher.py          # the `baton` command: runs the version baton.lock pins (§14.1)
│   ├── engine.py            # the API (§13.1) used by CLI and MCP
│   ├── worker_runner.py     # child-process entrypoint for API workers
│   ├── adapters/            # base, litellm_api, subprocess_harness, claude_code, codex, command, manual
│   ├── cli.py   mcp_server.py   check.py   doctor.py
├── manual/                  # the manual (§13.10): user/, providers/ (generated), recipes/, admin/, reference/ topics, context.yaml, anchors.yaml, terms.yaml, provider-notes.yaml, reference-notes.yaml, recipe-sources/ (hand-written recipe topics, generated into recipes/); shipped as data
├── ui/                      # the local page's front end (setup, manual, requests.js for requests): plain HTML, CSS, JS; shipped as data (§13.9)
├── vocab/baton-capabilities-1.yaml
├── formats/baton-recipe-1.schema.json   formats/baton-findings-1.schema.json   formats/baton-crosswalk-1.schema.json   formats/baton-proposals-1.schema.json   # generated (§15.3)
├── classify/rules-1.yaml    # failure signal patterns
├── builtin/baton-adopt/     # the built-in adoption recipe, version 1 (§11.1): research step, baton-research/1 schema (open runs keep it)
├── builtin/baton-adopt-2/   # version 2, started by `adopt`: names its reasoning level
├── builtin/baton-frame/     # the built-in framing recipe, version 1 (§11.6): frame step, baton-frame/1 schema (open runs keep it)
├── builtin/baton-frame-2/   # version 2: proposals may bind project documents (baton-frame/2; open runs keep it)
├── builtin/baton-frame-3/   # version 3: shown the workstreams; a part may name one (baton-frame/3; open runs keep it)
├── builtin/baton-frame-4/   # version 4: names its reasoning level (open runs keep it)
├── builtin/baton-frame-5/   # version 5: accounts for the project's list of ideas and requirements (baton-frame/4; open runs keep it)
├── builtin/baton-frame-6/   # version 6: also asks about what the owner's words and list leave open (open runs keep it)
├── builtin/baton-frame-7/   # version 7, started by `frame`: says what it worked out, what each part produces and will settle itself (baton-frame/5)
├── skills/baton-director/SKILL.md   skills/baton-worker/SKILL.md
├── defaults/communication.md        # default owner communication contract, conversational (written by `baton init`)
├── defaults/communication-operator.md   # the terse operator style, for owners who choose it (§13.6)
├── defaults/drawing-out-ideas.md   # the Director's guide to helping the owner draw out ideas, returned by `backlog talk yes` (§13.8)
├── defaults/labels.yaml     # plain-language labels for decision options (§13.8)
├── defaults/known-workers.yaml   # shared, read-only data about models and routes (§6.4)
├── defaults/creator-names.yaml   # other spellings of a model creator -> its one name (§8.4)
├── examples/recipes/fit-check/   examples/recipes/software-feature/   examples/recipes/backyard-project/   examples/recipes/spreadsheet-reconcile/   # the catalog: shipped in the package (§11.6)
├── examples/kits/<id>/   # files a recipe copies whole: spec-by-example, backlog (§5.9)
├── examples/guides/<id>.md   # shipped guidance documents (§5.7)
├── tools/build_manual.py  manual_anchors.py  build_site.py   # maintainers only: write the generated manual topics, record published anchors, build the static manual site (§13.10)
├── tools/worker-research/   # maintainers only, never shipped with Baton: its own package, the baton-worker-research command and its one-step recipe, proposes known-workers updates, starting from `harness-docs.yaml`, the maintainer's list of documentation pages per harness (§6.4)
└── tests/
```

### 4.2 Recipe package (shareable, model-neutral)

```
<recipe>/
├── recipe.yaml       # id, version, format version, steps (§5)
├── schemas/*.json    prompts/*.md    templates/*.md.j2    static/…
├── programs/<id>/       # optional: a program a step names (§5.9): program.yaml, its lock file, its scripts
└── crosswalks/*.yaml # optional, for adopting projects from a known prior process (§11.3)
```

### 4.3 Project (what lives in the adopting repo)

```
<project>/
├── AGENTS.md                         # one-line pointer: "This repo uses Baton; see .agents/skills/baton-director"
├── .agents/skills/baton-director/  .agents/skills/baton-worker/   # vendored by baton init/upgrade (init also writes the AGENTS.md pointer; under adoption the baseline proposes it)
├── .baton/
│   ├── baton.lock                    # runtime version, format versions, vocab version, recipe hashes, step-id signatures (§5.8)
│   ├── project.yaml                  # paths, project vars, policy and permissions (§13.7), workstreams (below), hooks (non-secret), limits, contacts, sme, effort bands
│   ├── communication.md              # owner communication contract (starts as the default)
│   ├── preferences.yaml              # optional routing preferences (non-secret)
│   ├── recipes/<id>@<version>/       # vendored, pinned recipes
│   ├── project/events.jsonl          # project-level events (platform incidents, facts, process feedback)
│   ├── project/sme/<c_id>/  project/cas/   # consultations without a run (§12.1), and their blobs; attested files (§10.4); recorded policies (§13.7)
│   ├── adoption/<run_id>/baseline.yaml  # baseline proposal of an adoption (§11.5)
│   ├── platform/facts.md             # platform facts
│   ├── process/lessons.md            # project-level process lessons
│   ├── process/proposals/            # promoted process proposals (§12.2)
│   ├── runs/<run_id>/                # events.jsonl, cas/, steps/, sme/<c_id>/turn-<n>/ and handoff.md, docs/
│   ├── .gitattributes                # `* -text`: git never converts line endings in hashed files (§15.1)
│   ├── workers.local.yaml            # GITIGNORED: project-specific profile overrides
│   └── cache/                        # GITIGNORED: SQLite, running markers, locks
├── guides/<id>.md                    # the project's guidance documents (§5.7), project documents once attested or published
├── recipes/drafts/<run slug>/        # the processes `recipe-builder` has drafted here (§5.7), one bundle: a build's folder changes only through its body of work
├── recipes/ledgers/<run slug>.ledger.json   # each draft's requirements ledger, handed on with it (Decision 0246); an earlier version's stay beside their drafts
├── recipes/plans/<plan id>.md        # a larger job's parts, as the owner confirmed them (Decision 0102)
├── <bundle directories>/             # sets of files accepted together, each written only by its steward (below)
├── <published deliverables at the project's own paths>   # incl. framing's process plans (paths.process_plans) and the project's list of ideas and requirements (paths.backlog, docs/backlog/project.csv; §10.4), and a body of work's own (docs/backlog/<id>/backlog.csv)
└── .gitattributes                    # LFS rules for large blobs and binary deliverables
```

**Workstreams** (§2; Decisions: [0204](../decisions/0204-workstreams.md), [0205](../decisions/0205-records-selected-per-workstream.md), [0208](../decisions/0208-workstreams-details.md), Q1). `project.yaml`'s `workstreams:` block names the project's bodies of work, by a stable id (lower-case words joined by `_` or `-`; an implicit workstream's id starts with `~` and is never written here):

```yaml
workstreams:
  firmware:
    name: "the firmware"                 # the owner's own term, used by the Director
    recipe: software                     # the newest vendored version; or an approved one, software@3 (§14.1)
    records: [architecture, protocol]    # the optional records it keeps (§5.1)
    bind: { hardware_spec: { documents: [specs/board.md] } }   # bound at each of its runs' start (§8.6)
    paths: { docs: firmware/docs }       # overlays paths.* for its runs, so its standing records have their own paths
  app:
    name: "the app"
    recipe: software
    records: [architecture, device_protocol]
    bind: { device_protocol: { from: firmware.protocol } }      # another workstream's record (§8.6)
    paths: { docs: app/docs }
```

Like the project policy, the block changes only through a recorded owner decision (`workstream set`, §13.1), and a hand edit changes nothing until the owner confirms it.

**Bundles** (§2; Decisions: [0207](../decisions/0207-bundles.md), [0210](../decisions/0210-bundles-details.md), [0212](../decisions/0212-bundle-mechanics.md)). A bundle is a directory of the project, at the path its recipe's bundle record resolves to for its workstream (§5.1). It is a directory below the project root, never the root and never containing `.baton` (B1), and never inside or around another bundle; `start` and `workstream set` refuse one that is (`bundle.path`, `bundle.overlap`). A project can hold several. Nothing lists them by hand: `bundles()` (§13.1) derives each one, its steward and its versions from the runs' logs (§10.4). Each accepted version is kept reachable by a git ref, `refs/baton/bundles/<id>/v<n>`, at its commit, so a rewritten branch never loses it. Refs live in the repository's `.git`, which Baton never pushes by itself (B7).

**Principle: commit what the process *is* and what it has *produced*; never commit who runs it or how they pay.**

| Item | Commit? |
|---|---|
| Recipes, lockfile, skills, AGENTS.md pointer, MCP project config (if used) | ✅ |
| `project.yaml`, `communication.md`, `preferences.yaml` | ✅ |
| `.baton/runs/`, `.baton/project/`, `.baton/platform/`, `.baton/process/` | ✅ (redacted) |
| Published deliverables | ✅ |
| Runtime source | ❌ installed and pinned (§14) |
| Worker profiles, secrets, machine-level hooks, raw logs, cache, running markers | ❌ |

### 4.4 Machine-local (never in any repo)

```
~/.baton/
├── workers.yaml      # the owner's worker profiles; never written by Baton
├── workers/          # generated profiles, one <name>.yaml each, written only by `baton workers setup` (§6.4)
├── preferences.yaml  # machine-level routing preferences, the project file's format; a project's overrides (§8.4); `assessment:` (trials, shadows, the daily limit) is read from here only (§6.4)
├── ui.json           # the running `baton ui`: URL, pid, started; 0600, removed on exit (§13.9)
├── ui-projects.yaml  # the projects the local page serves: name -> folder; 0600, kept across restarts (§13.9; Decision 0171)
├── resources.yaml    # the owner's resource declarations and setup state (baton-resources/1, §6.4)
├── listings/         # cached provider model lists, <provider or resource>.json (baton-listing/1, §6.4)
├── quota.yaml        # routes whose quota is used up (profiles) or whose model is busy (at_capacity), until when (baton-quota/1, §8.8)
├── known-workers.local.yaml  # the owner's assessed models, merged over the shipped data (§6.4)
├── assessment/       # the assessment recipe fetched for this version, <version>/recipe (§6.4)
├── assessments/      # reports of owner-run assessments, <date>.json (§6.4)
├── capability-states.yaml  # each profile's capability states, likely/verified/absent (baton-capability-states/1, §6.1)
├── track-record.yaml # what checks and real work showed: last checks by profile, evidence by route and tier (baton-track-record/1, §6.4)
├── assessment-spend.yaml  # today's reservations and measured costs of trials and shadow attempts (§8.7)
├── shadows/          # a running shadow attempt's packet, result and scratch copies, <run>/<shadow id>/; removed when it ends (§8.7)
├── hooks.yaml        # machine-level completion hooks; may reference secrets
├── secrets/          # optional file-based secret store (0700)
├── programs/            # programs' environments, <lock sha256>-py<x.y>/ (venv/, env.json), built by uv from the lock (§6.3, §5.9); a `tools/` folder left by an earlier Baton is no longer used and may be deleted (Decision: [0167](../decisions/0167-program-steps-details.md), item 4)
├── homes/<profile>/  # optional relocated CLI config homes [VERIFY per CLI]
├── mcp.yaml          # `token: secret:<name>`: the bearer token for `baton mcp --http` (§13.2)
├── launcher.yaml     # optional: where the launcher installs runtime versions from (`source`, `extras`, `python`; §14.1)
├── diag.yaml         # optional: diagnostic limits (`raw_days`, `raw_max_bytes`, `count_days`, `burst`; §8.3)
├── diag/             # diagnostics: `raw/<UTC day>/<pid>-<rand>.jsonl`, `counts/<day>.json`, `.maintained-<day>` (redacted; §8.3)
├── versions/         # installed runtime versions used by the launcher (§14.1)
└── logs/             # unredacted raw worker output
```
