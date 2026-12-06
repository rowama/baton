# Change register

One row per change doc in this folder: the place to see every change's status without opening it. Every agent that creates a change doc, or changes its status, title or level, updates its row in the same commit; and every agent that touches this register first adds any change doc that has no row yet and fixes any row that has drifted from its front matter. Rows are ordered by status (in-progress, accepted, proposed, done, abandoned), then by id. The rules are in [AGENTS.md](../../AGENTS.md); `tests/test_docs.py` checks the register against the change docs.

| Change | Title | Status | Level | Note |
|---|---|---|---|---|
| [2026-11-software-recipe](2026-11-software-recipe.md) | Baton's one software recipe, software, is designed fresh by recipe-builder, with the owner's eng-process as evidence | in-progress | major | Owner working on it externally: the recipe-builder run in the run project |
| [2026-11-ai-delegates](2026-11-ai-delegates.md) | An owner can have their own AI assistant act for them in a run, with warnings and a recorded waiver where that is risky | proposed | major | Awaiting the owner's answers to nine open questions, then approval of Request and Design |
| [2026-11-browser-automation](2026-11-browser-automation.md) | Steps can operate a web app in a browser for the owner, with the owner's authorization | proposed | major | On hold: after 2026-11-step-tool-harness |
| [2026-11-layered-questions](2026-11-layered-questions.md) | Every question the owner is asked has a short form and a full brief, and is held one at a time in the most interactive way the client allows | proposed | standard | |
| [2026-11-recipe-tree](2026-11-recipe-tree.md) | Recipes form a tree: broad recipes that specialized ones are derived from by copy | proposed | major | On hold indefinitely (2026-11-08): provenance recorded via 2026-11-recipe-builder; revisit on trigger |
| [2026-11-zero-friction-setup](2026-11-zero-friction-setup.md) | Become a Baton director: setup with as little owner effort as possible | proposed | major | On hold (owner, 2026-11-05): not to be designed further or implemented until the owner accepts it |
| [2026-12-builder-continuity](2026-12-builder-continuity.md) | Recipe builder finds whether a process is terminal, a feeder or continuing, and designs what each run hands to the next | proposed | major | After 2026-12-handoff-contract slices 1 to 3 |
| [2026-12-handoff-contract](2026-12-handoff-contract.md) | A recipe declares what each run hands to the next, and Baton holds runs to it: continuity, produced roles, establishing a missing record, and no lost update | proposed | major | Open questions decided (0196); awaiting approval of Request and Design |
| [2026-11-adopt-recipe-selection](2026-11-adopt-recipe-selection.md) | Adopting an existing project finds or builds its recipe first, using fit-check with project context | done | standard | |
| [2026-11-answers-between-rounds](2026-11-answers-between-rounds.md) | The owner's answers can be recorded at any decision that retries the work, not only at a blocked step | done | standard | |
| [2026-11-builder-asks-not-guesses](2026-11-builder-asks-not-guesses.md) | Recipe builder's design asks the owner about a choice that is theirs instead of guessing it, and a gate holds it to that | done | standard | |
| [2026-11-builder-context-and-locks](2026-11-builder-context-and-locks.md) | Recipe builder takes reference documents, an approved set of files stays as approved, and a recipe can be retired | done | standard | |
| [2026-11-builder-engineered-tools](2026-11-builder-engineered-tools.md) | Recipe builder can build a tool that needs real engineering: tests from the owner's examples first, then a bounded build and review loop | done | major | |
| [2026-11-builder-step-design](2026-11-builder-step-design.md) | Recipe builder designs each step for the simplest means that can do it, and uses an AI worker only where software or a rule cannot | done | major | |
| [2026-11-capability-confidence](2026-11-capability-confidence.md) | Capabilities are likely until used; harness tooling is turned on per step and verified by use | done | standard | |
| [2026-11-change-register](2026-11-change-register.md) | Change statuses are tracked in one register that every agent keeps up to date | done | minor | |
| [2026-11-cli-model-routes](2026-11-cli-model-routes.md) | Research proposes a route for every model each harness can run, and the capabilities that should be present | done | standard | |
| [2026-11-codex-director-sandbox](2026-11-codex-director-sandbox.md) | Codex as Director: detect its sandbox and connect Baton through MCP | done | standard | |
| [2026-11-diagnostics](2026-11-diagnostics.md) | Baton records the conditions it works around, keeps them bounded, and doctor speaks up when they become unusual | done | standard | |
| [2026-11-director-note-capture](2026-11-director-note-capture.md) | The Director records whatever the owner frames as a note, and a note given before the notes file is accepted is not lost | done | standard | |
| [2026-11-disposition-evidence](2026-11-disposition-evidence.md) | A worker can cite its own new result as evidence for a fixed finding, and a claim that fails its check is dropped, not the result | done | standard | |
| [2026-11-director-question-check](2026-11-director-question-check.md) | The Director checks its questions before asking the owner, and the framing label tells the truth | done | minor | |
| [2026-11-director-wake](2026-11-director-wake.md) | A detached Director notices when work finishes, or tells the owner first that it might not | done | standard | |
| [2026-11-fast-tests](2026-11-fast-tests.md) | Slices are checked by a fast run of the affected tests; the full suite runs in parallel in the background and still gates every finish | done | standard | |
| [2026-11-first-use-feedback-batch-a](2026-11-first-use-feedback-batch-a.md) | Fixes and tweaks from the owner's first real use of Baton; the first batch | done | standard | Criterion 6's unjudged-model part handed to 2026-11-model-assessment |
| [2026-11-fit-check-work-scope](2026-11-fit-check-work-scope.md) | Fit-check distinguishes developing a process from executing it and can recommend against Baton | done | standard |  |
| [2026-11-framing-perspective](2026-11-framing-perspective.md) | The Director bridges the process and owner perspectives; framing's breakdown and the owner's notes are kept as project documents | done | standard | |
| [2026-11-interaction-requests](2026-11-interaction-requests.md) | Everything Baton asks the owner is a renderer-neutral interaction request, which any client may show in its own way | done | major | |
| [2026-11-interaction-ui](2026-11-interaction-ui.md) | The owner can answer any of Baton's requests in a page of the local UI, the first graphical renderer | done | major | |
| [2026-11-marker-read-race](2026-11-marker-read-race.md) | A live supervisor is not judged dead because one read of its running marker failed | done | minor | |
| [2026-11-model-assessment](2026-11-model-assessment.md) | Baton learns what each model can do from checks run once, published evaluations and safe use, so cheaper models can take real work | done | major |  |
| [2026-11-model-listings](2026-11-model-listings.md) | Every model a connected provider offers can become a worker, with its price, and free or cheap capable models are found and preferred | done | major | |
| [2026-11-not-offered-reasons](2026-11-not-offered-reasons.md) | Worker status says which catalog it read and exactly why a generated profile is no longer offered | done | minor | |
| [2026-11-process-stats](2026-11-process-stats.md) | Process statistics also count what work costs, how much of the owner it takes, and how often the owner accepts it first time | done | standard | |
| [2026-11-program-steps](2026-11-program-steps.md) | A recipe's tool is renamed a program, so "tool" means only what a model or a harness calls | done | standard | |
| [2026-11-project-documents](2026-11-project-documents.md) | Runs bind the project's accepted or attested documents as inputs, by role, so one process can build on what another settled | done | major | |
| [2026-11-project-policy](2026-11-project-policy.md) | A project sets a few rules every run follows: minimum ratings, who may release, and which recipe governs a kind of work | done | major | |
| [2026-11-project-review](2026-11-project-review.md) | An owner who wants guidance can run a project review that recommends which processes to start next, with the documents they would build on | done | major | |
| [2026-11-quick-runs](2026-11-quick-runs.md) | An owner can choose a quick guided run instead of a full process for a part of the project, and its result counts as a project document | done | major | |
| [2026-11-recipe-builder](2026-11-recipe-builder.md) | A recipe-builder recipe turns an owner's described process into a validated, vendorable recipe | done | major | |
| [2026-11-recipe-contract-checks](2026-11-recipe-contract-checks.md) | Recipe builder's package review and the recipe loader catch a recipe whose instructions and schemas contradict each other before it ships | done | standard | |
| [2026-11-recipe-implementation-discovery](2026-11-recipe-implementation-discovery.md) | Recipe builder discovers implementation options early enough to shape the process, or includes discovery in the generated recipe | done | standard |  |
| [2026-11-research-blocked-vs-schema](2026-11-research-blocked-vs-schema.md) | Research can ask unanswered owner questions, and explicit worker failures pause for review | done | standard | |
| [2026-11-self-improvement](2026-11-self-improvement.md) | Baton learns from what goes wrong and from how work goes, taking as little of the owner's attention as possible | done | major | Slices 1, 2 and 4 (Decisions 0188, 0189); replay, local lines, sharing and the analyst to come as later changes |
| [2026-11-setup-ui](2026-11-setup-ui.md) | A local setup page lets the owner connect subscriptions and API accounts and manage the models Baton may use, without editing any file | done | major | |
| [2026-11-step-tool-harness](2026-11-step-tool-harness.md) | Baton runs a bounded tool loop for API workers, with only the tools a step requires | done | major | |
| [2026-11-tailoring-axes](2026-11-tailoring-axes.md) | A recipe rates complexity on a few axes of its own, so each concern changes only the parts of the process it affects | done | major | |
| [2026-11-tool-steps](2026-11-tool-steps.md) | A step can be run by a script the recipe ships, with pinned dependencies and a record of what ran | done | major | |
| [2026-11-user-help](2026-11-user-help.md) | One manual serves every owner and administrator question, in context from the page, as a guide, and as a reference, and stays current with every change | done | major | |
| [2026-11-waiting-steps](2026-11-waiting-steps.md) | A step can wait for a condition for days without a process running, and an optional helper run from a scheduler checks on it | done | major | |
| [2026-11-windows-harness-version-change](2026-11-windows-harness-version-change.md) | A harness upgrade is noticed on Windows, so observed capability states return to likely | done | minor | |
| [2026-11-windows-real-use-timeout](2026-11-windows-real-use-timeout.md) | The multi-session real-use scenario finishes on the Windows runner instead of hitting its own deadline | done | minor | |
| [2026-11-windows-running-marker](2026-11-windows-running-marker.md) | A supervisor on Windows survives a Director reading its running marker | done | minor | |
| [2026-11-windows-supervisor-console](2026-11-windows-supervisor-console.md) | A supervisor on Windows opens no console window | done | minor | |
| [2026-11-worker-setup](2026-11-worker-setup.md) | Machine-wide worker resources are maintained separately from project setup | done | standard | |
| [2026-12-answers-without-a-question](2026-12-answers-without-a-question.md) | The owner can give answers to a step that asked nothing, and they reach its next attempt and its review | done | standard | |
| [2026-12-loop-rounds-carry-their-work](2026-12-loop-rounds-carry-their-work.md) | Each round of a review loop amends the previous round's work, and the review can check it against the owner's own brief | done | standard | |
| [2026-11-eng-process-recipe](2026-11-eng-process-recipe.md) | An engineering recipe carries work from discovery through shipping and reflection using the eng-process workflow | abandoned | major | Superseded by 2026-11-software-recipe (Decision 0172) |
| [2026-11-person-step-forms](2026-11-person-step-forms.md) | A person's step can show a form built from the step's data, when the Director's questions are not enough | abandoned | major | Superseded by 2026-11-interaction-requests (Decision 0169) |
