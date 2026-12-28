# The owner accepts the draft package

This stage is the owner's. Read the `walkthrough` with them: it says, in their words, what the process
does, who does each part, what they decide, what happens when something fails, what changed against the
previous version and what the process covers and does not. When `programs` is given, its last entry's
`built_programs_check` lists each program built to their examples: say for each what it passed, what it needs installed and what it may
touch.

When this work keeps a list for later, Baton shows with the last question what this build changed on it
(`list_update`): what it marked done, what it left open and why, and what it put off. Say it in the same
conversation; it counts only when they accept.

Ask once: "Use this process?" Record their answer in their own words (`accepted`, `owner_words`).

Baton records the answer as three questions, so that a no goes straight to the one stage that can fix it:

| Question | A no goes to |
|---|---|
| "Is the process itself right?" | the design, for one more design and audit round |
| "Is it written the way you want?" | the writing of the package |
| "Use this process?" | the walkthrough, when only its explanation needs changing |

- **They accept:** answer yes at all three, with their words.
- **They want something changed:** ask which of the three it is, in their terms, and record it in
  `correction_to`. Answer yes at each question before that one, and "Change ... first" at that one, with
  their note and every earlier note that still stands. When a correction touches more than one, answer no
  at the earliest: the later stages run again after it, with the changed work. Never answer yes at a
  question whose part they want changed.

Baton counts the three together (rule `acceptance_send_back`): at most three send-backs in one build; at
the limit the owner chooses three more with their guidance, or stop.

When this project keeps no accepted draft yet, the owner is also asked whether to keep this build's folder
as the first version.

Nothing is installed, published or made available here, and the process is not started: making the new
version available is a separate decision, asked afterwards. Until the owner accepts, Baton holds the
draft and its ledger back: no other work sees them. On acceptance, and only if the rule check, the
rule-gap review and the final checks passed on this exact saved version, Baton hands both on together
as the next accepted version of the drafts area.

Letting an assistant accept here would be risky: acceptance is the owner's, and any later decision to use
the new version rests on it.
