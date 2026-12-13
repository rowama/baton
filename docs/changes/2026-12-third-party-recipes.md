---
id: 2026-12-third-party-recipes
title: "Other people can publish recipes to a catalog source, once Baton is secured and their recipes are screened for security problems before review"
status: proposed            # ON HOLD (owner, 2026-12-11): not to be designed or built until its preconditions are met
level: major
decisions: ["0042"]
touches: [design/platform-and-security.md, design/recipes.md, design/adoption-and-framing.md, design/versioning.md]
manual: []
---

# Other people can publish recipes to a catalog source, once Baton is secured and their recipes are screened for security problems before review

## Request

### Problem

[2026-12-recipe-catalog](2026-12-recipe-catalog.md) lets anyone read and vendor the owner's recipes, and lets only the owner publish them (its criterion 18). Every route to widening that is refused by Baton and by the catalog repository's CI, and each refusal names this change.

A recipe is trusted code. Its script gates run commands on the machine that runs it, its programs run code, it publishes files into the project, and it asks for capabilities such as web access. A recipe from someone else could do any of that harmfully, by intent or by mistake. While the owner is the only publisher, the owner's own review is enough, and recipes from the owner's closed sources are approved on selection like core's (2026-12-recipe-catalog Q11). With other publishers, neither holds.

The owner decided (2026-12-11) not to open publishing until all known risks are identified and mitigated, Baton is locked down for security, and third-party recipes can be scanned and analyzed for security problems as a screen before any is admitted.

**This change is on hold.** It is the trip wire's destination: when a refusal sends the owner or an agent here, the answer is to meet these preconditions first, not to switch the refusal off.

### Preconditions (to become acceptance criteria when taken up)

1. **Baton is secured.** A security review of Baton itself, covering at least what a vendored recipe can reach: script gate execution, programs and their environments, file publishing and paths, network reach, secrets and environment variables, symbolic links and archive contents, and the Director's and workers' permissions. Each finding is fixed or recorded as an accepted risk with the owner's words.
2. **Recipes are screened before review.** An automated screen of a submitted version that reports, at least:
   - every command a script gate runs, and every program, with what it needs installed and what it may touch;
   - every `publish: to:` path, and any that leaves the project's own folders;
   - declared capabilities, and network reach;
   - symbolic links, executables, binary files and anything a package's digest does not cover;
   - instructions in prompts or static files that try to steer a worker or the Director beyond the step (prompt injection);
   - changes from the publisher's previous version.

   Its findings block admission until a reviewer clears each one.
3. **Trust is explicit.** Trust tiers or signing (2026-12-recipe-catalog Q8): who published a version, who reviewed it, and how a machine verifies both.
4. **Owners approve what an outside recipe runs.** The approval rule of 2026-12-recipe-catalog Q11 applies to every source that is not closed to the owner's own publishers, and Decision 0042's "as trusted as the runtime" is limited to core.
5. **A review process for outside pull requests,** written in the catalog repository's `CONTRIBUTING.md`, with the screen as a required check.
6. **The trip wires are replaced, not removed.** `catalog.contributions_open` and `catalog.unlisted_publisher` give way to rules that admit screened, reviewed versions from listed outside publishers, and the catalog repository's CI requires the screen in place of the publisher check.

### Open questions

To be asked when the change is taken up.

## Design

Not started.

## Plan

Not started.

## Log
