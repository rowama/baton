---
id: 2026-12-recipe-explorer
title: "Explore a recipe from the local Baton catalog or GitHub as a process map"
status: user-testing
level: major
decisions: ["0121", "0197", "0216", "0217", "0222", "0223", "0224"]
touches: [design/director-interface.md, design/recipes.md]
manual: [user/explore-a-recipe.md, admin/network-and-security.md, context.yaml]
---

# Explore a recipe from the local Baton catalog or GitHub as a process map

## Request

### Problem

An owner opening a recipe wants to understand what will happen, where their judgment is needed, and what they will get. Today they can read the manual for a shipped recipe or piece the answer together from YAML, prompts, schemas and checks. A recipe in another repository may have no manual entry at all.

On 2026-12-13 the owner tried three designs using [recipe-builder version 19](../../tests/fixtures/recipes/recipe-builder-v19/recipe.yaml) and chose the **process map**. In the chosen view, “Understand the request” forks into a quick guide and a full process. Opening “Design and audit” shows the two steps and the return path. Selecting “Audit the design” reveals what the reviewer checks. The owner also requested an **Open recipe** action with local Baton catalog and GitHub repository sources. The owner approved the change on 2026-12-14.

### Acceptance criteria

1. **Choose a recipe.** The Recipes tab offers **Open recipe** on first use and while exploring. Choose **Local catalog** or **GitHub repository**. The picker shows each candidate's name or ID, version, description when supplied, and source. The open map identifies the exact package. Canceling or failing to open a different recipe preserves the current map and selection.
2. **Open locally.** Without network access or a running job, choose a recipe available in the local Baton catalog and inspect its package. Distinguish versions and sources with the same ID. Also list the current project's vendored copies, including an older pinned version beside a newer catalog version. With no project selected, the catalog remains available.
3. **Open from GitHub.** Give a repository URL. A single recipe opens directly. When the repository holds several packages, choose among them by ID, version and directory. A link to a recipe directory or its `recipe.yaml` opens that package. Resolve the chosen branch, tag or default branch to a commit and use it for every detail and file. Show the repository, path and revision. Explain an inaccessible repository, unknown revision, empty result or incompatible recipe at the point where the owner can change their choice. Support public repositories and private repositories readable with the owner's existing local GitHub sign-in. Handle credentials on the machine, keeping them out of the page, URLs and diagnostics.
4. **See the process at a glance.** Start with the recipe's purpose, entry, major stages, routes and outcomes. Label conditional work and return paths in plain language. A repeated group occupies one place on the overview. Independent steps remain visibly independent. An arrow that means “runs after” and a link that means “reads the output of” carry different labels or treatments.
5. **Open one part and return.** Selecting a group shows its member steps, what triggers another round, where it resumes, and any declared limit. Selecting a step shows when it runs, its inputs and their origins, outputs and destinations, who or what can do it, checks and owner decisions. Open a named package file in place and return to the same step. Collapse one group or return to the whole map in one action. All navigation works with a keyboard and on a narrow screen.
6. **Reach the smallest detail.** From the step, reach its exact declaration and referenced package text, including prompts, schemas, rubrics and program sources where present. From the overview, reach recipe-wide settings such as inputs, ratings, defaults and records. Show where an effective value comes from. Identify runtime-owned references and values supplied only by a project or run. If a referenced file is missing or unreadable, name it and explain the limit.
7. **Read a definition safely.** Opening reads package content. Project files, source registrations, pins and runs stay untouched. Display scripts and gates as text, and never invoke recipe code, install its dependencies or render repository markup as executable content. Restrict file reads to the selected package. Test remote data using fixture repositories, including an out-of-package reference and a branch that moves between opening the map and reading a prompt.
8. **Demonstrate fidelity.** With recipe-builder v19, trace the quick route to “Use this guide?” and the full route through design, audit, package generation and “Use this process?”. Find the audit's blocking severities, different-provider requirement, conditional owner approval, and return to design with a three-round limit. For engineered software, show that guided examples depend on an owner's answer and that building repeats per program. A second recipe with different steps and a single complexity scale must render from its own declarations.

### Owner choices

The owner settled the three release choices on 2026-12-13. Open includes catalog and current-project copies, and both public and accessible private GitHub repositories. The first release uses default detail levels. Personalization follows the owner’s trial. [Decision 0217](../decisions/0217-recipe-explorer-scope.md).

### Checked against the code (2026-12-13)

What reading and probing the code at `5ca1484` showed. Where it leaves the owner a choice, it was put to the owner as a question.

| Finding | Where it went |
|---|---|
| **The mockup's wording was written by hand for recipe-builder.** A recipe step declares a `title` and rules, and no plain-language description. Its prompt is written for the worker. The mockup's "Understand the request" is titled "Understand the process" in the package. | Decision 0222, item 1 |
| **The loader is all or nothing.** With one prompt file missing, `validate_recipe` returns no recipe, so criterion 6 (name the missing file and go on) needs a reading the loader does not give today. | Decision 0222, item 2 |
| **The shipped recipe-builder is now version 20.** Version 19 is kept, frozen, in `tests/fixtures/recipes/recipe-builder-v19`. | Decision 0222, item 3 |
| **`build_plan` accepts ratings the recipe rules out.** It plans `approach: quick` with `software: engineered`, which recipe-builder's `profile_out.json` forbids by an `if`/`then` rule. | Ratings, below |
| **A GitHub repository can be read without a checkout.** Git fetched one commit's file list without contents, then one named file's contents, and worked with `gh auth git-credential` as its sign-in. | GitHub, below |
| **Listing the catalog loads every recipe,** 2.4 s in one process and 6 s through the page. | Local, below |

### Open questions

None. The owner accepted the suggested answer to all five on 2026-12-14. [Decision 0222](../decisions/0222-recipe-explorer-details.md).

## Design

### Proposed interaction

| Depth | What the owner sees | How they get closer |
|---|---|---|
| Whole recipe | Purpose, required starting information, routes, outcomes and conditional stage labels | Open a stage or group on one route |
| Inside a group | Member steps, dependencies, repeat condition, return point and limit | Select a step or follow a connection |
| Step | Plain-language behavior, inputs, outputs, checks and owner decisions | Open an input's producer, a gate's rule or the file it refers to |
| Exact detail | The declaration, full referenced text and source identity | Return to the step with the same route expanded |

Use the selected package and Baton's existing `build_plan` and tailoring rules as the authority for which steps and gates apply. Read dependencies and input references from the recipe model. A dependency may be satisfied by a skipped step. A condition based on a future answer remains conditional in this view. Overview labels may summarize a group, but every label must lead to the declarations it describes. The recipe-builder walkthrough is a test case for a general renderer.

**Source handling.** Today `project.catalog()` lists the highest shipped version per ID. The proposed [catalog change](2026-12-recipe-catalog.md) would add indexed sources. Use today's catalog for local Open and adopt the shared listing when available. A one-time GitHub preview can read a repository containing recipe packages before that catalog change ships. If two folders declare the same ID and version, the picker shows both paths. Preview conveys no approval to install, publish or run a recipe. The catalog's publisher decisions and [third-party publication change](2026-12-third-party-recipes.md) remain with those changes.

**One description, two readers.** A new module, `explore.py`, turns a loaded package into one JSON description: identity, purpose, inputs, steps, groups, conditions, links, gates, owner decisions and files. `ui.py` serves it and a new `ui/explore.js` draws it. Nothing in the runtime imports either. The description holds declared values and where each came from (the step, the recipe's `defaults`, or Baton itself), so the page never works out a rule.

**Layout.** Steps that always run form the trunk. Where the steps after it fall into sets that share no link, each set is a lane labeled with its condition, which gives recipe-builder its quick and full lanes. A recipe whose steps all connect, such as `backyard-project`, is one lane with conditions on its steps. Steps are placed by what they run after, so independent ones sit side by side. A solid arrow means "runs after". Selecting a step adds dashed links for "reads the output of". Both are also written as text in the step's details, for a keyboard or screen reader.

**Ratings.** The map first shows every step. Choosing ratings (or one level) dims what `build_plan` says would not run. A combination that a triage `if`/`then` rule on the ratings alone excludes is not offered. A rule that depends on anything else is not evaluated, and the step's details point to the schema. `only_if`, `when_unbound` and `for` stay conditional at every rating, since they depend on a later answer or on the project.

**Local.** The picker lists the recipes `catalog()` would and, for a project chosen among those the page knows, `vendored()`. A project's page preselects that project. A vendored copy that is missing or differs from its lockfile hash is listed with that reason. The listing reads only each `recipe.yaml`, and a package's description is kept in memory until its files change.

**GitHub.** Accepts a `github.com` repository, `/tree/<ref>/<folder>` or `/blob/<ref>/…/recipe.yaml` link.
- *Resolve.* `git ls-remote` turns the branch, tag or default branch into a commit; a branch name containing `/` is matched against the repository's real names. A full commit id is used as it is.
- *Read.* Git fetches that commit into an empty bare repository without file contents, then the contents of each `recipe.yaml`, then those of the chosen package. Nothing is checked out, so no hook, filter or submodule runs.
- *Keep.* The package's ordinary files are written to the temporary folder and loaded from there, so every later read is of that commit. A symbolic link is never followed; it is listed as one the explorer does not open. Limits on time, file count and size are stated when they are reached.
- *Sign-in.* Without prompting: the GitHub CLI's sign-in if there is one, then git's own, then an SSH key. Baton never reads or stores the token, and git's messages are translated rather than shown. GitHub answers the same for a private repository and one that does not exist, so the page says it could be either.

**Files.** The page asks for a file by its name in the package's own list, never by a path on disk. Text is shown as text; anything else is named with its size.

**Personal detail levels.** The five-star interaction is to promote a field while looking at it, for example “Show owner approvals on the overview.” Proposed preferences specify the first depth for a field and can be restored to the defaults. They affect presentation only. The owner will try the default map before selecting fields and controls for a follow-up change.

### Doc edits

- `design/director-interface.md` §13.9 records the chosen direction. The implementation slices will document Open, source identity, map navigation, detail defaults and any approved personalization.

### Manual edits

- `manual/user/explore-a-recipe.md` will walk an owner from Open through the quick and full routes, into one audit rule and back, including what to do if a GitHub package cannot be opened.
- `manual/admin/network-and-security.md` lists GitHub among what Baton contacts, and whose sign-in is used.
- `manual/context.yaml` will connect the explorer's help to that topic.

### Decisions

- [0121](../decisions/0121-optional-ui-is-a-client.md) keeps the page an optional client. [0197](../decisions/0197-comfortable-for-non-experts.md) governs owner-facing language.
- [0216](../decisions/0216-recipe-explorer-process-map.md) records the owner's chosen interaction and two sources. [0217](../decisions/0217-recipe-explorer-scope.md) records the owner’s release choices. [0222](../decisions/0222-recipe-explorer-details.md) settles the five questions the design raised. [0223](../decisions/0223-recipe-explorer-explains-itself.md) records what the first trial asked for. [0224](../decisions/0224-builder-explains-ratings.md) has recipe-builder explain the ratings of the recipes it writes.

## Plan

Approved by the owner on 2026-12-14.

| Slice | Observable outcome and test | Effort |
|---|---|---|
| Open a local recipe | Open recipe-builder from the local catalog offline, see its identity and two routes, then switch to a different recipe. Also open an older project copy with the same ID. Check the empty and canceled picker. | M |
| Explore the process | Drill into the audit, follow its input back to design, read the exact rubric and roll up. Check conditional steps, loops, approvals, keyboard navigation and a second recipe against the package. | L |
| Open a GitHub recipe | Open a repository, choose among packages and read a prompt from the displayed commit. Exercise single-package links, failed opens, public and authenticated private reads and the read-only boundary. | M |
| Try the default detail levels | Owner uses recipe-builder to locate an approval, a return path and a file. Record which details the owner repeatedly opens as input to the later customization change. | M |

## Log

2026-12-13 — Proposal recorded after the owner's mockup selection and three scope decisions. Implementation and owner testing are pending.

2026-12-13 — Design checked against the code before approval. Added the findings, five open questions with suggested answers, and the mechanics for layout, ratings, local listing and GitHub reads. Nothing is built.

2026-12-14 — The owner accepted all five suggested answers (Decision 0222) and the design. Building starts with the local slice.

2026-12-14 — **Slice 1, open a local recipe.** The Recipes tab, the picker (catalog and project copies) and the map, with groups that open in place. `explore.py` makes the description, `ui/explore.js` draws it, and `recipe.inspect_recipe` reads a recipe Baton would refuse to run. Seen in a browser at 1280 and 390 px wide with recipe-builder 20 and backyard-project. The page's listing no longer loads every package, which took 6 s. Tests: `tests/test_explore.py`, `tests/test_ui_explore.py`, `tests/test_ui_explore_js.py`.

2026-12-14 — **Slice 2, explore the process.** The details panel, files read in place, the ratings row, group details, the whole recipe's settings and files, and Escape back one level. Comparing the page with the runtime found slice 1's wording wrong: a condition on two ratings said "and", but either one is enough (`tailoring.applies`). It now says "or", and a test reads every such sentence back and compares it with `build_plan` at each combination for three recipes. So recipe-builder 19's audit also asks the owner for a standard process without software. An opening that answers after Cancel is dropped. Seen in a browser at 1360 and 390 px: the audit's details, a prompt and back, the quick route, and Escape returning the focus.

2026-12-14 — **Slice 3, open a GitHub recipe.** `explore_github.py` turns a link into one commit and copies a package out of it without a checkout; the picker offers *GitHub repository*. The page now ends in order when it is stopped from outside (`baton ui` again, or `--stop`), so the copies go then too. Tests use repositories on disk: links and refusals, several recipes, branches and tags with slashes, a branch that moves between opening and reading a prompt, links out of the package, filters and submodules that would run a program, each sign-in in turn, and git's refusals in plain words. Also tried in a browser against GitHub itself: this project's public repository (a list, a folder link, a bookmark after a restart) and a name that does not exist. **Not tried:** a real private repository; only the order of the sign-ins and the refusals are tested. It belongs in the owner's trial.

2026-12-14 — **Ready for the owner's trial (slice 4).** The first three slices are built and the full suite is green on slice 3. Looking at a project's older copy, a damaged recipe and dark mode found one fault, a second full stop after a question, now fixed. The trial: run `baton ui`, choose *Recipes*, open recipe-builder, and find an approval, a return path and a file; then open a private GitHub repository that holds a recipe, which no test covers. Record which details the owner opens repeatedly, as input to the later change on personal detail levels.

2026-12-14 — **Slice 4, the owner's first trial.** The owner found three things unclear (Decision 0223), now changed. (1) The key "reads the output of" ran against its arrow: it is "output flows to", and "runs after", which had the same fault, is "then". The output lines have a switch in the key. Every line explains itself when pointed at; an output line names each thing it carries. (2) The names after "as" are what the receiving step calls each thing it is given. The panel now says "receives: design, document, …", and each name has a popup with what it stands for and holds. (3) The rating *Software* had no meaning anywhere in the recipe but its prompt. recipe-builder 21 describes both ratings in the rating step's result schema, with no change to the recipe format; a recipe without descriptions shows what each choice brings in. Also: on a narrow screen the page's tabs scroll in place of running off the header. The owner has yet to say whether the result is clear, and to try a private GitHub repository. Other shipped recipes do not describe their ratings yet, and recipe-builder is not told to describe those of the recipes it makes.

2026-12-14 — **Slice 5, recipe-builder explains the ratings of the recipes it writes** (Decision 0224). recipe-builder 22: `generate` writes what is rated and what each value means into the rating step's output schema, and the package review checks it. It is a new version because 21 is already on GitHub. Tests: the two prompts' wording, and that a one-scale recipe in the shape `generate` is told to write loads and is explained in the explorer. No live run has yet made a recipe this way. The other shipped recipes with ratings (software-feature, backyard-project) still do not describe theirs.
