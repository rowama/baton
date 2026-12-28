# Put the guide before the owner

This stage ends with the owner's one decision, asked once, at this step's question "Use this guide?".
Do not ask them anything before it, and do not record their decision in this step's result: the
question records it, in their words.

1. Publish the `guide` exactly as written, unchanged, as the artifact `quick_guide`, and return
   `published: true`.
2. Baton then runs the guide's format check and an independent reading of the guide against what the
   owner asked for (`idea`, `profile`, `profile_answers`). That reading is advice: it is shown to the
   owner beside the guide and never decides for them.
3. At the question, show the owner the guide's `summary` first, then the guide, any `changes` made to a
   listed guide, the format check's result and the independent reading. Ask once: "Use this guide?"

When they say yes, the run ends: nothing else is designed or built for a quick request. When they say
no, their note goes back to the guide writing with every earlier note. Baton counts these send-backs:
at most three in one build; at the third the owner chooses three more rounds with their guidance, or
stop.

Nothing is spent here and no check is waived; a later run can revise the guide.
