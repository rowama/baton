---
id: 2026-12-recipe-catalog
title: "Recipes, guides and kits come from catalog sources: a core set shipped with Baton and a separate catalog repository, each versioned and listed in one index format"
status: proposed
level: major
decisions: ["0042", "0043", "0096", "0099", "0104", "0106", "0127", "0149", "0157", "0163", "0172", "0200"]
touches: [principles.md, design/layouts.md, design/recipes.md, design/adoption-and-framing.md, design/versioning.md, design/platform-and-security.md, design/director-interface.md, design/testing.md]
manual: [recipes/recipe-builder.md, recipes/software-feature.md, recipes/backyard-project.md, recipes/spreadsheet-reconcile.md, admin/recipes-and-vendoring.md, admin/install-and-versions.md, admin/files-and-paths.md, admin/network-and-security.md, admin/director-commands.md, reference/commands.md]
---

# Recipes, guides and kits come from catalog sources: a core set shipped with Baton and a separate catalog repository, each versioned and listed in one index format

## Request

### Problem

Recipes are multiplying. Recipe builder makes new ones cheaply, the software recipe is being built in a separate project, and more will follow from real use. Eventually recipes will be crowd sourced. Today there is no standard way to submit, version or discover one:

- **The catalog is a folder in the Baton package.** `catalog_dir()` is `examples/recipes` (§5.7). `catalog()` keeps the highest version found there, so an earlier version exists only in git history. Guides (`examples/guides`, §5.7) and kits (`examples/kits`, §5.9) ship the same way.
- **"Examples" has outlived its purpose.** Framing, fit-check and recipe builder treat this folder as *the* catalog (`catalog.summaries`, `catalog.guides`, §5.2). `init` vendors `fit-check` from it. Recipe builder and the spec SME read the spec-by-example kit from it (`sme.py` `SPEC_GUIDE`). None of these are examples.
- **Every recipe is tied to a Baton release.** A new or fixed domain recipe such as `backyard-project` ships only with a runtime release. A contributor's recipe would have to be a pull request to the core repository.
- **The core suite depends on domain recipes.** `backyard-project`, `spreadsheet-reconcile` and `software-feature` are each used by 8 to 11 test or source files. The loader assumes shipped recipes are tested (`# pragma: no cover - shipped recipes are tested`).

Discussion: owner session of 2026-12-11. Of five approaches, the owner chose E built on A: a core set stays with the runtime, and everything else moves to a separate catalog repository. Both are read the same way. Per-recipe repositories behind a registry (approach B) remain a later expansion, when outside authors need them.

**Scope: one publisher (owner, 2026-12-11).** Anyone may read and vendor the owner's recipes, but only the owner publishes them. No one else's recipe enters a catalog source until Baton is secured and third-party recipes can be screened for security problems before review. That work is change [2026-12-third-party-recipes](2026-12-third-party-recipes.md), on hold. Criterion 18 makes widening a deliberate, recorded act rather than something done in passing.

### Acceptance criteria

1. **Two tiers, one format.** Baton reads catalog content from *sources*. The **core** source is shipped in the Baton package and needs no network. The **catalog** source is a separate git repository. Both use the same layout and index format (`baton-catalog/1`).
2. **The core set is what Baton's own flows need.** It holds the recipes `init`, framing, project review and recipe builder rely on, and the kits they copy (Q2). Everything else moves to the catalog repository. No `examples/` folder remains.
3. **Layout.** A source has `recipes/<id>/<version>/` (a recipe package, §4.2), `guides/<id>/<version>.md` and `kits/<id>/<version>/`, and a generated `index.json`. Facts about a version that are not part of it (its provenance, criterion 15) are in `recipes/<id>/<version>.meta.json`, beside the package and outside its digest. A published version's folder is never edited; a change is a new version. A source holds no symbolic links, and its `.gitattributes` keeps git from converting line endings, so digests match on every platform.
4. **The index is what listings read.** `index.json` lists each entry without loading its package:
   - for a recipe: `{id, version, digest, format, description, levels | axes, run_inputs, scope, project_inputs, project_outputs, retired?, capabilities, programs [{id, kind}], kits [{id, version}]}`, using the same fields `catalog.summaries` gives today (§5.2);
   - for a guide: `{id, version, digest, title, description, produces}`;
   - for a kit: `{id, version, digest, purpose}`.

   The digest is the package hash that vendoring pins (§14). Vendoring recomputes it from the package and refuses a mismatch (`vendor.source_mismatch`); the index is for listing, never the authority.
5. **Listings span sources.** `recipes()`, `guides()`, `catalog.summaries` and `catalog.guides` cover the vendored recipes and every configured source. Each entry names its `source`. With no catalog source configured or fetched, listings show the core source and say the catalog is unavailable. They never fail, and they never fetch (Q5).
6. **Vendoring by id.** `vendor <id>[@<version>] [--source <name>]` copies from a source as a shipped recipe is vendored by name today: the owner's words are the approval (Decision 0157), and step-id signatures, obligations and program approval apply unchanged. What a recipe from outside core runs on the machine is shown before that approval (Q11). The lockfile entry records `source {name, url?, commit?}` beside the hash; what it may hold is Q15. `obligations <id>@<version>` finds an unvendored version in the sources too. Vendoring from a path is unchanged.
7. **Compatibility is visible.** A version this runtime cannot load (its `format`, or a key or command the runtime does not know, Q12) is listed as unavailable, with the reason. It is never proposed by framing or the builder, and `vendor` refuses it (`vendor.unsupported`). The newest version it can load is offered instead.
8. **Retirement works across sources.** The rule "a shipped recipe is replaced only by a shipped recipe" becomes: the replacement exists in the same source or in core, and is not retired itself.
9. **Kit copies are traceable.** A recipe's index entry lists the kits it copied, from each `static/<kit>/kit.json`. Listings flag a recipe whose kit copy is older than the newest version of that kit in any source.
10. **A source checks itself.** `baton catalog check <source dir> [--against <git ref>]` reports, one `ERROR` line each:
    - a layout error;
    - an edited or removed published version (core may drop old ones, Q7);
    - a symbolic link;
    - a recipe failing load-time validation (§5.3) or `recipe check` without a ledger;
    - a modified kit copy;
    - an invalid guide;
    - an id/version mismatch with the folder;
    - an `index.json` that differs from the one it regenerates.

    `baton catalog index <source dir>` writes the index. The catalog repository's CI runs both against a pinned Baton version.
11. **Publishing is the owner's.** A new version reaches the catalog repository through `catalog submit` (criterion 15) and a commit or pull request of the owner's. The repository's `CONTRIBUTING.md` says that contributions are closed (criterion 18), why, and points to 2026-12-third-party-recipes; it lists what a recipe is reviewed for (script gates, programs, `publish: to:` paths and capabilities, the same list as "Review before you vendor") for the owner's own reviews.
12. **Baton's suite does not depend on the catalog repository.** Domain recipes the suite uses are copied to `tests/fixtures/recipes/` at their current versions. Core recipes stay tested in the core suite as today. Whether a recipe loads never depends on which sources a machine has: the rule that a role may not name another recipe (§5.3) checks core and built-in ids only, and `catalog check` adds the ids of the source being checked.
13. **Existing projects are unaffected.** Vendored copies under `.baton/recipes/` keep working. A lockfile entry with no `source` is read as `source: unknown` (additive, no format change). Projects pinned to a recipe that moved keep running it.
14. **A private source.** Any folder in the source layout (criterion 3), local or a git repository, can be registered as a source (`baton sources add <name> <path or url>`, recorded in `~/.baton/sources.yaml`, Q4). One private source serves every recipe the owner builds:
    - It is where finished recipes go before, or instead of, the shared catalog: recipes for a client that are never shared, and recipes not yet ready to share. Other projects on the machine list and vendor from it like any source.
    - It is not tied to any recipe-building project. Each recipe is built in its own repository and Baton project, with its drafts, ledger and runs (for example `sw-dev`). Only promoted versions reach the private source.
    - *Suggested setup:* `baton-recipes/catalog/`, registered as `private`. `sw-dev` promotes into it, and later into `baton-catalog` by pull request when the owner chooses to share.

    This is the same arrangement as a Homebrew tap, a Maven local repository or a private npm registry beside the public one.
15. **Promotion is a command.** `baton catalog submit <draft> --source <name> [--version <n>]` copies an accepted recipe-builder draft (`recipes/drafts/<slug>/`) to `recipes/<id>/<version>/` of a source the owner has write access to: a private source (criterion 14), or a local clone of a git source such as `baton-catalog`. The source is named, never assumed from the current project. It runs `catalog check`, regenerates the index, and stops, leaving the commit or pull request to the owner. It refuses:
    - a draft that `recipe check` fails, or one not accepted by its run (`submit.not_accepted`);
    - a version already published in that source;
    - unless the owner approves with their words, a draft holding the owner's own files: a program example whose `about.json` has `source: owner`, or a `from` entry (`submit.owner_files`, naming each file). Approving is recorded in that version's `meta.json`.

    Each promoted version records its provenance in `meta.json` (Q15), from which the index is generated, so regenerating the index loses nothing.
16. **Manual and design are current.** The concept budget (§2) gains no new owner-facing concept: a source is an administrator's setting. §2's sentence that the catalog "is simply the recipes shipped with the runtime" is rewritten, and the new commands are justified there (§0 rule 8).
17. **No gap for owners on the way.** At every slice commit, an owner can still find and start `software-feature`, `backyard-project` and `spreadsheet-reconcile`, and use every shipped guide. They leave core only after the catalog source that serves them works.
18. **Single publisher, with trip wires (owner, 2026-12-11).** Widening who may publish fails loudly at every route the owner might take without thinking:
    - **The source says who publishes.** Each source has a root `catalog.yaml`: `{format: baton-catalog/1, publishers: [<id>], contributions: closed}`. Each version's `meta.json` names its `publisher`, written by `catalog submit` from that list (Q15).
    - **Baton refuses an open source.** `catalog check`, `catalog submit`, `sources update` and vendoring refuse a source whose `contributions` is anything but `closed` (`catalog.contributions_open`), and `catalog check` and vendoring refuse a version whose `publisher` is not listed (`catalog.unlisted_publisher`). The message says why in plain words and names change 2026-12-third-party-recipes and its preconditions. Accepting an open source is not configurable: it takes a change to Baton's code, so it goes through a change doc (AGENTS.md), and the doc to use is named in the refusal.
    - **The catalog repository's CI repeats it.** A required check on `main` fails a pull request opened by anyone not in `publishers`, with the same message, and runs `catalog check`. Commits to `main` must be signed. Setting these up is part of creating the repository (Plan), with the owner.
    - **Trust is tied to it.** While a source is closed and its publishers are the owner's own (the identities `~/.baton/sources.yaml` lists as `own_publishers`, set by the owner, never by a source or a project), its recipes are approved on selection as core's are (Q11, decided). If either stops holding, that trust stops with it.
    - **Pulling stays open.** Anyone may register the owner's catalog as a source and vendor from it. Adding someone else's source to the owner's machine is not publishing; Q8 and Q11 cover it.

### Checked against the code (2026-12-11)

What the first draft missed or contradicted, found by reading it against the code at `39f8b22`. The criteria above are edited where the fix was clear; the rest are questions below.

| Finding | Where it went |
|---|---|
| **Trust.** A shipped recipe is vendored on selection because it is "as trusted as the runtime" (Decision 0042, §15.2). That reason fails for a fetched recipe. `vendor` flags new programs, but never script gate commands, which also run on the machine. | Q11 |
| **Symbolic links.** `vendor` copies a package with links followed, so a link in a fetched recipe could copy a file from the owner's machine into the project and commit it. | Criteria 3, 10 |
| **`format` does not show compatibility.** `baton-recipe/1` has gained keys without a new number (`bundle`, `renamed_from`, `only_if`, and others), and an older runtime refuses them as unknown keys. The runtime version cannot stand in: it is `0.1.0` and the repository has no tags. | Criterion 7, Q12 |
| **The promotion path makes duplicates.** Promoting to a private source and then the shared catalog (criterion 14) puts one id in two sources, which the first Q6 always refused. | Q6 |
| **Fetching contradicted itself.** "Never during a listing" and "on first use" cannot both hold, since first use is a listing. | Q5 |
| **Provenance had two homes,** the index and a `PROVENANCE` file. A generated index cannot be the only copy. | Criteria 3, 15 |
| **Core breaks its own check.** Core keeps only current versions (Q7), but `catalog check --against` reports a removed version. | Criterion 10, Q7 |
| **Private details could leak.** `baton.lock` is committed, so a local source's path would be too; a promoted version's `project` could name a client in a public catalog. | Q15 |
| **The loader reads the catalog.** `known_recipe_ids()` scans `examples/recipes`. If it followed the sources, a recipe could stop loading because a source changed. | Criterion 12 |
| **The manual covers every shipped recipe,** by test, and a published anchor never goes away. Recipes that leave core still have topics. | Q13 |
| **Newer versions stay hidden.** Listings show a vendored recipe only at its vendored version. Once recipes are published apart from Baton, nobody would learn of a fix. | Q14 |
| **The software recipe's destination moves.** `2026-11-software-recipe` (in progress) copies its result to `examples/recipes/software/` and retires `software-feature` there. | Q2 |
| **Slice order.** The draft removed domain recipes from core before sources existed. | Criterion 17, Plan |
| **`--source` already means a path** in `baton obligations`. | Q16 |

### Open questions

Suggested answers are marked. The owner decides each before Design is approved. Q2 and Q4 to Q7 were revised, and Q11 to Q16 added, after the check above.

1. **The catalog repository's name.** *Suggested:* `rowama/baton-catalog`. `baton-recipes` is already the name of the owner's local recipe-building project.
2. **What is core.**
   - *Suggested recipes:* `fit-check` (init's starter), `recipe-builder`, `quick-run` (the builder's quick path) and `project-review`.
   - *Suggested kit:* `spec-by-example` (copied by recipe builder; read by the spec SME).
   - *Moves to the catalog:* `software-feature`, `backyard-project` and `spreadsheet-reconcile`. `docs/changes/TEMPLATE.md` mirrors `software-feature` for the crosswalk (§11.3), so its comment would point to the catalog copy.
   - *The software recipe:* `software` is published to the catalog, not core, and `software-feature` is retired there by a new version. Criterion 3 and the Shipping note of `2026-11-software-recipe` are reworded to match. If it finishes first, it ships in core as planned and moves with the others.
   - *Alternative:* `software-feature` stays core until `software` replaces it, so a machine that has never reached the network still has a software process. Suggested against: it keeps the core suite tied to a domain recipe, and `init` fetches the catalog (Q5).
3. **Where the guides go.** *Suggested:* all five move to the catalog. Recipe builder's quick path can still write a new guide when no catalog is reachable. *Alternative:* keep `decision-record` in core so the quick path always has one to adopt.
4. **Where sources are configured.** *Suggested:* machine level only, in `~/.baton/sources.yaml`. The official catalog is a built-in default that the file can turn off, so installing writes nothing. The core source is implicit. *Changed from the first draft,* which also let `project.yaml` list sources: a cloned repository could then point the owner's machine at a source the owner never chose. A project does not need it, because what it vendored is committed in the project.
5. **When sources are fetched.** *Suggested:* by `baton init` and `baton upgrade`, with a short time limit, and by `baton sources update`. A failed fetch is a note, never an error, and work goes on with core. Listings, framing and runs never fetch, so a run's view of the catalog does not change underneath it. `doctor` reports a source never fetched, or not for 30 days. The Director offers an update when the catalog is missing and nothing in core fits the owner's goal.
6. **Same id in two sources.** *Suggested:* core ids are reserved, and `catalog check` refuses a source that uses one. Elsewhere, two sources hold *the same recipe* when they share at least one version with the same digest and no version with different digests. The same recipe is listed once, at its newest version, naming each source. Anything else is two different recipes with one id: the listing shows both, and `vendor` refuses (`vendor.ambiguous_source`) until the owner names the source. *Rationale:* promoting from private to shared then just works, while a stranger's recipe that takes the id of a private one, with a higher version, is never picked up silently.
7. **Versions kept in core.** *Suggested:* core keeps only the version the runtime ships, and its index says so (`keeps: latest`), which lets `catalog check --against` accept a dropped old version there. Frozen earlier versions stay in `tests/fixtures` as today. The catalog keeps every published version.
8. **Trust marks.** *Suggested:* defer signing and review tiers. A source is the official catalog or owner-added, and the listing always names it. Vendoring keeps its existing review, approval and hash checks, plus Q11. Revisit in 2026-12-third-party-recipes, before any source other than the owner's own is opened (criterion 18).
9. **Recipe builder and the catalog.** *Decided (owner, 2026-12-11):* recipe builder stays core and keeps publishing drafts to its own project (`recipes/drafts/…`). An accepted draft reaches a source only by promotion (criterion 15), usually first into the owner's private source (criterion 14), then by pull request to the shared catalog when the owner chooses to share it. Recipe builder never writes to a source itself (Decisions 0096, 0099). Should the Director offer promotion after `accept`, as it now offers vendoring? *Suggested:* yes, as an offer the owner may decline, defaulting to the private source when one is registered.
10. **Package data.** *Suggested:* core content moves from `examples/` to `catalog/` in the repository and in package data (`baton/_data/catalog`). `catalog_dir()` and `guides.shipped_dir()` become the core source's reader.
11. **What the owner approves in a fetched recipe.** *Decided (owner, 2026-12-11), for now:* a recipe from a source that is closed and published only by the owner (criterion 18) is approved on selection, as core's are. The suggestion below applies to any other source the owner registers, and becomes the rule for all sources when 2026-12-third-party-recipes opens publishing. Vendoring lets a recipe's script gates and programs run on the owner's machine. *Suggested:* core recipes stay as today. For any other source, a script gate command counts as needing approval, like a program does now, unless it is one plain `baton …` command or comes wholly from the project's own configuration (as `software-feature`'s `{{ project.test_command }}` does). The Director says what it runs in plain words. In framing that goes in the option's `next`, as programs already do, so it adds no question. *Rationale:* most recipes have no such command and gain no friction; the ones that do are the ones worth a look. *Alternative:* treat the official catalog like core, relying on review of its pull requests. That is simpler, and fine while only the owner publishes there, but would have to change once others contribute.
12. **How a runtime knows it can use a version.** *Suggested:* by loading it. `sources update` loads each recipe's versions, newest first, until one loads, checks that the `baton` commands in its gates exist, and keeps the verdict per source commit and runtime build. Listings read the verdicts; a project pinned to another runtime on the same machine works out its own once. No minimum-version field until Baton has numbered releases. *Rationale:* loading is already the authority and cannot drift from what is declared. It costs about 0.3 s per recipe, paid at update and not in each listing. *Alternative:* a `requires_baton` field, which needs a release practice first.
13. **Manual topics of recipes that leave core.** *Suggested:* each recipe's topic moves with it, as `recipes/<id>/README.md` in the catalog. The core manual keeps a short topic under the old name saying what the recipe is for and that it comes from the catalog, with its anchors kept as aliases. `baton help` and the page stay core only. *Alternative:* `baton help` also reads topics from fetched sources; better for owners, but more work, and worth its own change if wanted.
14. **Hearing about newer versions.** *Suggested:* `recipes()` marks a vendored recipe with `newer {version, source}`. The Director mentions it once, when the owner is about to start work with that recipe, and shows what would change (`obligations`, §14.4). Nothing is vendored without the owner's words.
15. **What is recorded about where a recipe came from.** *Suggested:*
    - In `baton.lock`: the source's name and commit, and its URL only when it is remote, with any credentials removed. Never a local path.
    - In a promoted version's `meta.json`: `{publisher, run, submitted_at, baton}`, without the project's name. `publisher` is the identity listed in `catalog.yaml` (criterion 18), such as the owner's repository account, not a person's name. The run id is enough for the owner to find the project again. *Changed from the first draft,* which recorded `project` and `accepted_by`.
16. **The option's name.** *Suggested:* `vendor --from <name>`, since `--source <package>` already means a path in `baton obligations`. Criteria 6 and 15 would follow.

## Design

Drafted after the owner answers the open questions. Expected edits, to be confirmed:

### Doc edits

- `principles.md` §2: what the catalog is, and why sources add no owner-facing concept.
- `design/layouts.md` §4.1: `catalog/` replaces `examples/`. §4.4: new `~/.baton/sources/<name>/` (fetched sources and load verdicts) and `~/.baton/sources.yaml`. §4.2 gains the source layout and `index.json`.
- `design/recipes.md` §5.2: `catalog.summaries` and `catalog.guides` span sources, each entry with `source`. §5.3: the retirement rule generalized; `catalog check` added. §5.7: "Shipped example recipes" becomes "Core recipes", listing only core. §5.9: kits are catalog entries, and a recipe's kit copies are listed in the index.
- `design/adoption-and-framing.md` §11.6: framing proposes from all sources; unavailable versions are never proposed; selection vendors from a source, saying what the recipe runs (Q11); `init` fetches.
- `design/versioning.md`: the lockfile entry's `source`; which listed versions a runtime can use (criterion 7, Q12); `upgrade` fetches.
- `design/platform-and-security.md`: one publisher and its trip wires (criterion 18). A recipe from outside core is not "as trusted as the runtime": what it runs is approved (Q11). No signing or review tiers (Q8). Fetching runs no code from a source, follows no links and sends nothing about the owner or project.
- `design/director-interface.md`: `vendor` by id with the source option (Q16); `recipes()`'s `newer` (Q14); `doctor` on sources; the manual's corpus rule (§13.10, Q13); `sources` (`list`, `add`, `remove`, `update`); `catalog check`, `catalog index`, `catalog submit`.
- `design/recipes.md` §5.7: after recipe builder's `accept`, the Director offers vendoring and promotion (Q9).
- `design/testing.md`: domain recipes as fixtures; the catalog repository's CI.

### Manual edits

- `manual/admin/recipes-and-vendoring.md`: where recipes come from, vendoring by id, sources, submitting to the catalog.
- `manual/admin/install-and-versions.md`: the pre-registered catalog source and offline behavior.
- `manual/admin/network-and-security.md`: what fetching contacts, and what is approved in a fetched recipe.
- `manual/admin/director-commands.md`: `sources` and `vendor` by name.
- `manual/recipes/software-feature.md`, `backyard-project.md`, `spreadsheet-reconcile.md`: short topics pointing to the catalog, anchors kept (Q13).
- `manual/admin/files-and-paths.md`: `~/.baton/sources/` and `sources.yaml`.
- `manual/reference/commands.md`: `sources`, `catalog check`, `catalog index`, `catalog submit`, `vendor`'s source option (generated).
- `manual/recipes/recipe-builder.md`: what happens to an accepted recipe: vendor it here, promote it to a private source, share it to the catalog.

### Decisions

- New decision record, numbered when Design is approved: two-tier catalog sources, a common layout and index, and what is core (approach E on A; the answers to Q1–Q16); one publisher, the trip wires of criterion 18, and trust tied to them. It amends 0042 (selection as the approval for recipes outside core, Q11) and 0127 (a manual topic for every shipped recipe, Q13).
- Existing: 0043 (`init` vendors the starter recipes), 0096 and 0099 (the builder never vendors or widens a recipe for the catalog), 0149 and 0172 (one software recipe, Q2), 0106 (`catalog.summaries` as an input; its contents gain `source`), 0157 (vendoring a recipe named by id with the owner's words), 0163 (guides and the quick path), 0200 (kits copied whole), 0104 (patterns as the interim broad recipe; kits extracted from proven patterns are a later change).

## Plan

Tentative; finalized after Design is approved. Effort per §8.7. Each slice edits its own design docs and manual files in its commit (§0 rule 9), so there is no closing documentation slice.

### Core source and index format

- **Outcome:** `examples/` becomes `catalog/` in the version layout with a generated `index.json` and a `catalog.yaml` (closed, one publisher). `catalog check` and `catalog index` exist, with the refusals of criterion 18. Listings read the core index. No behavior changes for owners.
- **Effort:** M

### Sources: configure, fetch, list

- **Outcome:** `sources` commands, the fetch cache, and listings and `catalog.*` spanning sources with `source` on each entry. Offline and unavailable-version behavior as in criteria 5 and 7. Tested against a local git repository in the source layout; the official catalog stays off until it exists.
- **Effort:** L

### Vendoring from a source

- **Outcome:** `vendor <id>[@version]` from a source, by name and on framing's selection, with the lockfile's `source` entry, approval of what it runs (Q11), `vendor.ambiguous_source`, `vendor.unsupported` and `vendor.source_mismatch`, the generalized retirement rule, `newer` in `recipes()`, and kit-copy staleness flags in listings.
- **Effort:** M

### Domain content out of core

- **Outcome:** The domain recipes and guides are copied to `tests/fixtures/recipes/` (where the suite uses them) and removed from core. The catalog repository is created with them, a closed `catalog.yaml`, a `CONTRIBUTING.md` saying contributions are closed, and CI running `catalog check` against a pinned Baton commit, with the publisher check required on `main` and signed commits (criterion 18). Creating and pushing that repository needs the owner's go-ahead. The manual topics move (Q13).
- **Effort:** M

### Private sources and promotion

- **Outcome:** A folder or git repository in the source layout registers as a private source. `catalog submit` promotes an accepted draft with its provenance and the owner-files guard. The Director offers promotion after recipe builder's `accept`.
- **Effort:** M

## Log
