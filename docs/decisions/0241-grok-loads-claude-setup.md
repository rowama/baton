---
id: "0241"
title: "Grok Build steps load the hooks and MCP servers set up for Claude Code and Cursor"
status: accepted
date: 2026-12-20
source: 'change 2026-12-harness-landscape (owner, 2026-12-20: "Why not?", to the suggestion to turn them off; and "I concur" to loading them)'
sections: ["§6.3"]
---

# 0241. Grok Build steps load the hooks and MCP servers set up for Claude Code and Cursor

## Context

Grok Build by default loads the hooks, MCP servers and rules set up for Claude Code and Cursor. The first suggestion was to turn hooks and MCP servers off, because a hook written for Claude Code could block or change a Grok step for no visible reason. The owner asked why not load them. A hook the owner wrote as a safeguard should guard Grok too, and Claude Code steps already load the same setup. The cost is that a hook that misbehaves under Grok can fail a step. The owner's user-level Claude Code settings have no hooks or MCP servers today, so nothing changes on that machine either way.

## Decision

1. Grok Build steps load the hooks, MCP servers and rules set up for Claude Code and Cursor, as Grok does by default. Baton does not turn them off.
2. Grok's cross-session memory is off in every step (`--no-memory`), because it would carry one step's content into another (§1.2).
