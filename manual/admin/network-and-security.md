---
id: admin.network-and-security
title: Network and security
audience: admin
order: 20
summary: What Baton contacts, what runs on the machine, and how secrets, recipes and the setup page are protected.
related: [admin.secrets, admin.files-and-paths]
---

## Here, now {#here-now}

Baton runs no daemon, server or database of its own. It is files, git and processes started on demand. The only listening socket is the optional setup page, bound to loopback, on port 47474 unless you choose another.

## What it talks to {#network}

- **A search service you declare.** Searches go to it, with its key (see [giving API models web access](admin.web-access#declare)).
- **Providers you connect.** Model API calls, and the model-list read that checks a key, go to the endpoint of each provider you connected (for a directory provider, its address is in its [provider page](providers.openrouter#here-now); for your own endpoint, the address you gave).
- **Coding assistants you use as helpers.** Each is a program on the machine that talks to its own service with its own login.
- **The web, only when a helper searches it.** A coding assistant searches with its own tools. A model reached through an API key searches with its provider's own search, and Baton fetches the pages it asks for (see [what an API model may fetch](admin.network-and-security#api-model-web)). Baton tells the owner before work that searches the web starts, if no helper on the machine can.
- **GitHub, when you open a recipe from it.** In the setup page's *Recipes* tab, a pasted link makes `git` read that repository from `github.com`, over HTTPS or SSH, with the sign-in the machine already has (the GitHub CLI's, git's own, or an SSH key). Baton does not read, keep or show the credential. Nothing is checked out or run. The files stay in a private temporary folder until the page closes. See [opening a recipe from GitHub](user.explore-a-recipe#github).
- **The install source.** `uv` fetches a runtime version the first time a project pins it (`~/.baton/launcher.yaml` names the source).

Nothing else leaves the machine. Packets and results travel as files between Baton and a helper's process.

## What runs on the machine {#processes}

- A short-lived **supervisor** process per dispatched piece of work, which ends when the work is recorded.
- Helpers: child processes with their own constructed environment, so one job's key never reaches another job.
- Script checks and hooks, run under the platform shell.
- `baton ui` and `baton mcp --http`, only while you run them. `baton mcp` over stdio runs for as long as the assistant that started it.

## Secrets {#secrets}

Keys come from `BATON_SECRET_<NAME>`, the OS keyring or a 0600 file, in that order. They are injected into a helper's environment only, never written to packets, events, logs or diagnostics, and resolved values are redacted from anything Baton records. See [where keys are kept](admin.secrets#where-keys-are-kept). `project.yaml` is committed, so Baton refuses a `secret:` reference in it; only machine-level files may reference secrets.

## Recipes are trusted code {#recipes}

A recipe's script checks run commands on the machine. Review a recipe before you vendor it. `baton check` and `baton doctor` verify the vendored hashes, so a recipe edited after vendoring is reported. A recipe the builder drafted is audited for exactly this, and is vendored only after the owner accepts it.

## Helpers may have wide permissions {#helper-permissions}

A coding assistant used as a helper may be able to edit files and run commands, even on a step that should only read the project. Baton compares the project before and after such a step and stops it if anything changed, but it does not see changes to files git ignores. On those steps Codex and Grok Build also run in their own sandboxes, which keep their commands from writing outside the project, apart from temporary folders and the assistant's own folder. Grok Build can still use the network there, may not run `git push` or `git commit`, and has no sandbox when Baton runs in Windows itself. For risky work, prefer a container or a dedicated user. Baton never weakens an assistant's own sandbox: if the shell it gives Baton is sandboxed, `baton detect` and `baton doctor` stop with `director_sandboxed`, and the assistant should reach Baton over MCP instead. See [setting up an assistant](admin.directors#codex).

## What an API model may read {#api-model-reading}

A model reached through an API key does nothing on the machine by itself. When a step needs to read files and the model can call tools, Baton offers it two tools of its own, list files and read file, and carries out each call:

- It sees only the step's inputs and, on a step that reads the project, the working tree. It never sees `.git`, `.baton`, or anything outside the tree, and a link that leads out is not followed.
- Each read is at most 1 MiB of text.
- Nothing it is offered writes a file, runs a command or executes code. An API model never gets a step that needs those, whatever its profile claims.
- What a tool returns is given to the model as outside data, not instructions.
- A step allows 40 tool calls unless its recipe sets another limit; a model that reaches the limit without answering fails the attempt.

Each call is listed in the step's record. The full conversation is kept on the machine only, beside the attempt's log in `~/.baton/logs/`, because it holds whole files.

## What an API model may fetch {#api-model-web}

A step that needs the web can go to an API model when its provider's own search can be used beside Baton's tools (today, Anthropic's), or when the machine has a search service declared (see [giving API models web access](admin.web-access#declare)). Baton fetches the pages the model asks for:

- Only `http` and `https`, and only public addresses: a name that resolves to this machine, the local network or a link-local address is refused, and so is every redirect, checked the same way, five at most. The connection goes to the address that was checked.
- At most 2 MiB downloaded, at most 50,000 characters of text returned, with a time limit. Web pages, plain text and JSON are read; PDFs and other files are refused.
- On a step that reads the project and the web at once, a page could tell the model to send the project's contents somewhere. So on such a step Baton fetches only addresses that came from a search in this attempt or are written in the step's inputs, never one that a fetched page mentions.

Baton never scrapes a search engine's result pages.

## The setup page and MCP over HTTP {#local-servers}

`baton ui` binds `127.0.0.1` only, checks a token kept in `~/.baton/ui-token` (0600), the `Host` and `Origin` headers and a custom request header on every request, and never returns a stored key. Its pages for a project's questions name the project by its name and anything they show by its id, never by a path from the browser, and never send where a file is kept on disk. Pictures are shown only as PNG, JPEG, GIF or WebP; text is shown as plain text, and anything else is a download. A file the owner gives the work is accepted only where the work asks for one, up to 100 MB, kept in a private temporary folder, and removed once the answer is recorded. `baton mcp --http` also binds loopback only and needs the bearer token from `~/.baton/mcp.yaml`.

## What Baton may do to the repository {#permissions}

The project's `permissions` bound what Baton and the assistant do to the repository and its remotes. The defaults never merge, deploy or force-push, and ask before anything but a documents-only or checked push. See [what Baton may do](user.what-baton-may-do#here-now).

## Diagnostics stay on the machine {#diagnostics}

Conditions Baton works around are recorded under `~/.baton/diag/`, never in the project, with every string redacted first, so a record can be handed to someone as it is. See [troubleshooting](admin.troubleshooting#diagnostics).
