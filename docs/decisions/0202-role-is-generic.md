---
id: "0202"
title: "\"Role\" is a generic abstraction, qualified by what fills it: a document role is one kind, not the only one"
status: accepted
date: 2026-12-07
source: 'Owner, 2026-12-07, discussing why change 2026-12-example-guidance named its design key `kit:` rather than `role:`: "I don''t mind using role for documents as long as it doesn''t preclude the same generic use elsewhere. We would just need to understand that there''s an adjective: document role, person role, etc. Kit is fine too. So, no change."'
sections: ["§2"]
---

# 0202. "Role" is a generic abstraction, qualified by what fills it: a document role is one kind, not the only one

## Context

Decision [0142](0142-project-documents-bound-by-role.md) has a recipe declare the project documents it would like by **role**, and a run binds each role to a document. Change [2026-12-example-guidance](../changes/2026-12-example-guidance.md) Slice 4 needed a key marking a design stage that is built on the shipped spec-by-example kit. Its Design said `role: spec-by-example`; the build used `kit: spec-by-example` instead, on the grounds that `role` already named document roles, and did so without asking the owner.

The owner questioned that ground. In ordinary use "role" abstracts a person's part in the work. As a generic abstraction (a slot something fills) it suits documents too, but treating it as reserved for documents would make it a specific abstraction that hardly fits them. Using "role" for documents is not the most common choice in document management ("document type", "artifact type"), though web markup uses it in a similar sense (ARIA and DPUB-ARIA `role="doc-…"`).

## Decision

1. **"Role" is generic.** It names a part that something fills, and is qualified by what fills it: a **document role** (Decision 0142's `project_inputs` roles), a **person role**, or another kind a later change needs. No kind reserves the word.
2. **Say the kind where it is not obvious.** Docs and the manual write "document role" (or the like) wherever the bare word could be read as another kind. A recipe key may stay bare (`role` in `project_inputs`) where its place makes the kind clear.
3. **Not a reason to rename.** A future feature that is genuinely a role of another kind may use the word, qualified. Avoiding "role" only because document roles exist is not a reason on its own.
4. **No change to 2026-12-example-guidance.** `kit: spec-by-example` stays: it names the shipped bundle the stage is built on, which suits it on its own merits.
