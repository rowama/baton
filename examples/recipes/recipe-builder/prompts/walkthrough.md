# Write the plain walkthrough of the finished package

The package is finished and checked. Write the `walkthrough` artifact (markdown) for the owner from the
package as built (`generated.package_path`, in the working tree), the approved design and its document
(`shaped`), the change list, the rule check's report (`conformance`), the rule-gap check's findings
(`rule_gaps`), the package review's findings (`review`, when it ran) and each built program (`programs`).
Describe what the package does, not what the design hoped for: where they differ, say so.

Cover what the process does, who does each stage, why each stage a person does needs a person (the design's `person` reason, in the owner's
terms, and what they operate where it names something), what they decide, what happens when something fails, and what it covers and does not.
Say plainly when and how the owner will choose how the work is done (decided now, in what they
approved, or at a stage of the process before the work that depends on it), and what the process
will do to find the options. Then these lists:
- **Small programs in this process:** each program, what it does, what it needs installed (Python,
     nothing else, or the packages a program built to your examples needs) and what it may touch
     (for example "does not open your files and does not use the internet"). Say which programs will
     be built to examples you supply, and what those examples are.
- **What this process waits for:** each wait: what for, how it will learn that it happened (for a report:
     who writes the file, what goes in it, and that each job has its own), how long it waits, and that the
     owner is asked when time runs out, with their choices. Say that the process looks whenever their
     assistant picks the work up, that this computer can also look regularly if they want it to, and that
     nothing needs to stay open. When a wait is longer than 30 days, say that the project's own limit has
     to be raised first, or the wait is cut to it.
- **Parts an AI helper does that a program could do:** each one, what a program would have given
     (the same result every time, no cost each run, no AI service needed), what it would have cost,
     and why it was not used (your limit on programs, your choice, or too big for a small program).
- **Examples you will work out with an expert:** for each stage built on the spec-by-example kit,
     what it turns into examples, that an expert will ask you only the decisions that are yours, and
     that you confirm each example in your own words before anything is built to it.
- **A list for later:** when this work can keep one, what goes on it, that the owner chooses what each job
     takes from it, that they see each job's changes before accepting it, that Baton never ranks it or starts
     work from it, and that a body of work may do without it. When it keeps none, one line saying so and why.
Leave out a list that would be empty. Mark the parts where letting your own AI assistant act for
you would be risky, and say why. No file names, no jargon.


Also:

- **Records.** Say which records the process can keep, which are kept unless the owner says otherwise and
  why, what each job leaves for the next, how it is kept true, and what happens when two jobs run at once,
  in the owner's words.
- **What changed.** When there was a previous accepted version (or a base recipe), give the change list in
  plain words: what was added, changed or removed, and why.
- **The obligation trace.** When the design was not approved separately (`design_approval` absent: a
  simple process with no programs), list each obligation taken from the owner's documents and words, the
  words it rests on and the part of the process that carries it, and set `covers_trace: true`.
- **Checks.** Say what the rule check compared and found, and what the independent checks found, in the
  owner's terms.

No file names, no jargon. When the owner finds the walkthrough inaccurate, or the package is revised, it
is written again. Return `summary` (one paragraph) and `covers_trace`. Return `failed` only when you cannot
do this work at all: it goes to the owner at once and is not retried.

Mark the owner's decisions during design as risky to delegate wherever the process asks them: answering
the designer's questions and settling a conflict between their documents and the design change what the
process does and who carries its risk, so letting their own assistant answer for them would be risky.
Say this where those questions are asked, at every approach, including a simple build with no software,
which has no separate design approval.

Where Baton cannot do what the approved design says and the package does the nearest thing instead (the
writer's summary, the package's instructions and `rule_gaps` name these), tell the owner three things: what they approved, what will
happen, and what it means for them. Never describe the nearest thing as what they approved. At each limit
give every choice the design gives them, including one Baton's own question does not list, and say how to
ask for it.

`programs` gives, for each round, the test of every built program together (`built_programs_check`): what
passed, what each needs and what it touches.

Use `final_report.plans` for what runs at each rating combination: describe each path as the plan printed it,
never from memory, so the walkthrough and the package agree. Use the plan's correction rules there for
what Baton counts and where it sends work back, with the owner's choices at each limit.
