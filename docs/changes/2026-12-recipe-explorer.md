---
id: 2026-12-recipe-explorer
title: "Explore a recipe from the local Baton catalog or GitHub as a process map"
status: proposed
level: major
decisions: ["0121", "0197", "0216", "0217"]
touches: [design/director-interface.md]
manual: [user/explore-a-recipe.md, context.yaml]
---

# Explore a recipe from the local Baton catalog or GitHub as a process map

## Request

### Problem

An owner opening a recipe wants to understand what will happen, where their judgment is needed, and what they will get. Today they can read the manual for a shipped recipe or piece the answer together from YAML, prompts, schemas and checks. A recipe in another repository may have no manual entry at all.

On 2026-12-13 the owner tried three designs using [recipe-builder version 19](../../examples/recipes/recipe-builder/recipe.yaml) and chose the **process map**. In the chosen view, “Understand the request” forks into a quick guide and a full process. Opening “Design and audit” shows the two steps and the return path. Selecting “Audit the design” reveals what the reviewer checks. The owner also requested an **Open recipe** action with local Baton catalog and GitHub repository sources. These are choices about the feature. Delivery still requires approval of the change.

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

**Personal detail levels.** The five-star interaction is to promote a field while looking at it, for example “Show owner approvals on the overview.” Proposed preferences specify the first depth for a field and can be restored to the defaults. They affect presentation only. The owner will try the default map before selecting fields and controls for a follow-up change.

### Doc edits

- `design/director-interface.md` §13.9 records the chosen direction. The implementation slices will document Open, source identity, map navigation, detail defaults and any approved personalization.

### Manual edits

- `manual/user/explore-a-recipe.md` will walk an owner from Open through the quick and full routes, into one audit rule and back, including what to do if a GitHub package cannot be opened.
- `manual/context.yaml` will connect the explorer's help to that topic.

### Decisions

- [0121](../decisions/0121-optional-ui-is-a-client.md) keeps the page an optional client. [0197](../decisions/0197-comfortable-for-non-experts.md) governs owner-facing language.
- [0216](../decisions/0216-recipe-explorer-process-map.md) records the owner's chosen interaction and two sources. [0217](../decisions/0217-recipe-explorer-scope.md) records the owner’s release choices.

## Plan

Candidate slices for owner review.

| Slice | Observable outcome and test | Effort |
|---|---|---|
| Open a local recipe | Open recipe-builder from the local catalog offline, see its identity and two routes, then switch to a different recipe. Also open an older project copy with the same ID. Check the empty and canceled picker. | M |
| Explore the process | Drill into the audit, follow its input back to design, read the exact rubric and roll up. Check conditional steps, loops, approvals, keyboard navigation and a second recipe against the package. | L |
| Open a GitHub recipe | Open a repository, choose among packages and read a prompt from the displayed commit. Exercise single-package links, failed opens, public and authenticated private reads and the read-only boundary. | M |
| Try the default detail levels | Owner uses recipe-builder to locate an approval, a return path and a file. Record which details the owner repeatedly opens as input to the later customization change. | M |

## Log

2026-12-13 — Proposal recorded after the owner's mockup selection and three scope decisions. Implementation and owner testing are pending.
