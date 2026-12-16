---
id: "0226"
title: "A Director may ask Baton to open a native system dialog for a secret only the owner can give; it is optional, falls back to the terminal, and counts as the owner's own act"
status: accepted
date: 2026-12-15
source: 'Owner, 2026-12-15, change 2026-12-owner-input-dialogs: the request ("if director calls it with --gui, then user gets a system dialog box asking for the information"), then, to the five suggested answers: "Yes, those are fine".'
sections: ["§1.3", "§13.2", "§13.3", "§15.1", "§15.2"]
---

# 0226. A Director may ask Baton to open a native system dialog for a secret only the owner can give

## Context

Some values must come from the owner and never pass through the Director. The first is a wake endpoint's key ([0225](0225-director-webhook-wake.md)). Asking a layperson owner to open a command line on the machine running Baton (often inside WSL) and type a command is friction (Principles 2 and 6). Baton has no required GUI ([0121](0121-optional-ui-is-a-client.md)).

## Decision

1. **It fits "no required GUI".** The dialog is optional: Baton opens one only when the Director passes `--gui`, every value can still be given at the terminal, and Baton depends on no GUI toolkit. It is an input prompt, not the broader owner-interaction UI that 0121 has not authorized.
2. **Native tools, nothing new to install.** PowerShell with Windows Forms on Windows, through `powershell.exe` from WSL so the dialog opens on the Windows desktop; `osascript` on macOS; `zenity`, else `kdialog`, on Linux desktops. Not tkinter.
3. **It opens on the machine running Baton.** The Director tells the owner which computer to look at. With no interactive desktop there, no dialog tool, or no answer in time, the result says so and carries the terminal command instead. Nothing hangs.
4. **Secrets only, for now.** Other owner input stays in the conversation and the local page (§13.8, §13.9). A plain-text dialog can be added when a real use appears.
5. **It is the owner's own act.** A value entered in the dialog counts as the owner's, as the terminal prompt does. For a wake key it is the endpoint's approval (0225, item 3).
