---
id: 2026-12-owner-input-dialogs
title: "When Baton needs something only the owner can type, such as a key, the Director can open a system dialog box for it instead of asking the owner to run a command"
status: done
level: standard
decisions: ["0226", "0121", "0225"]
touches: [principles.md, design/director-interface.md, design/platform-and-security.md]
manual: [admin/directors.md, admin/director-commands.md, admin/troubleshooting.md]
---

# When Baton needs something only the owner can type, the Director can open a system dialog box for it

## Request

### Problem

Some things only the owner can give Baton, because the Director must never see them. The first is the webhook key in [2026-12-webhook-wake](2026-12-webhook-wake.md): the Director cannot read it, and it must not pass through the conversation. Today the owner would have to open a command line on the machine running Baton and type `baton wake key <name>`. A layperson owner (Principle 6) may not know how to do that, especially when Baton runs inside WSL. That is friction that does not pay for itself (Principle 2).

The owner's request (2026-12-15): "I want the director to be able to start a Windows (or Linux or Apple) GUI dialog in order to minimize having the user open a command line and run a command. At this point, I think there are very few use cases; in fact, `baton wake key` may be the only one. Anyhow, if the Director calls it with `--gui`, then the user gets a system dialog box asking for the information."

### Acceptance criteria

1. **`--gui` opens a system dialog.** `baton wake key <name> --gui` (and its MCP form) opens a native dialog on the owner's desktop. The dialog says, in plain words, what is asked and why, for example "Paste the key for waking your assistant (from its Routines panel). Baton keeps it on this computer and never shows it again". It has a masked field, OK and Cancel.
2. **The value never reaches the Director.** The command's result is only `stored`, `cancelled`, `timed_out` or `unavailable`, never the value. The value goes from the dialog straight into Baton's secret store, by the same path the terminal prompt uses.
3. **It works on each operating system, with nothing new to install:**
   - Windows: PowerShell with Windows Forms.
   - Linux running in WSL: the same, through `powershell.exe`, so the dialog opens on the Windows desktop the owner sees.
   - macOS: `osascript` (`display dialog … with hidden answer`).
   - Linux desktops: `zenity`, else `kdialog`.
   - The value comes back over the child's standard output, never as a command-line argument or a file. **[VERIFY]** each tool's masking and its exit code on cancel.
4. **It never hangs and never fails silently.** If there is no desktop to show the dialog on, no dialog tool, or no answer within the timeout (default 5 minutes), the result is `unavailable` or `timed_out`. It carries a plain message for the Director to relay, with the terminal command the owner can run instead. Nothing is stored.
5. **One helper, ready for later uses.** The dialog is one internal function, `owner_dialog.ask_secret(title, message, why) -> value | outcome`. Any command that needs an owner-only value can offer `--gui` later. In this change only `wake key` does.
6. **Without `--gui`, nothing changes.** Baton never opens a dialog on its own.
7. **Manual and design are current.**

### Open questions

None. The owner accepted all five suggested answers on 2026-12-15 (Decision [0226](../decisions/0226-owner-input-dialogs.md)). They are kept below as asked, for the record.

1. **Does this fit "no required GUI" (§1.3, Decision [0121](../decisions/0121-optional-ui-is-a-client.md))?** *Suggested:* yes, recorded as a decision. The dialog is optional, every value it collects can still be given at the terminal, and Baton depends on no GUI toolkit. It is an input prompt, not the broader owner-interaction UI that 0121 says is not yet authorized. *Rationale:* 0121 forbids depending on a UI, and this adds a convenience with a fallback. The owner's direction should still be on record.
2. **Native tools or tkinter?** *Suggested:* native tools, as in criterion 3. *Rationale:* they look like system dialogs, need no new dependency, and only they can reach the Windows desktop from WSL. Tkinter is missing on many Linux installs and inside WSL would need a Linux display.
3. **Where does the dialog open when the Director is remote?** *Suggested:* on the machine running Baton, which is where the owner pastes the key, and the Director tells the owner in plain words which computer to look at. If that machine has no interactive desktop (Baton started from a background service, or an SSH session with no display), the result is `unavailable` with the terminal fallback. **[VERIFY]** on Merkle whether a command started through the Grok Bot machine connector can show a window on the owner's desktop.
4. **Only secrets, or any value?** *Suggested:* only secrets, in this change. *Rationale:* other owner input already goes through the conversation or the local page (§13.9), and the owner sees few other uses. The helper can grow a plain-text version when a real use appears.
5. **Is the dialog the owner's own act?** *Suggested:* yes. A value entered in a dialog on the owner's desktop counts as the owner's, as the terminal prompt does. For the wake key it is the endpoint's approval (Decision [0225](../decisions/0225-director-webhook-wake.md), item 3). *Rationale:* the Director cannot type into the dialog, and it is the same act as the terminal prompt.

### Out of scope

- **Dialogs for decisions, questions or person steps.** Those stay in the conversation and the local page (§13.8, §13.9).
- **A notification when work finishes.** That is the wake's job, [2026-12-webhook-wake](2026-12-webhook-wake.md).

## Design

### Doc edits

- `principles.md` §1.3 and §2: a short note that an optional dialog for owner-only values is allowed, with the decision link; no new concept (a `--gui` option on a command).
- `design/director-interface.md`:
  - §13.2: `--gui` on `wake key`, its four outcomes and the fallback message;
  - §13.3: the skill offers `--gui` before asking the owner to open a command line, and relays the fallback when it is `unavailable`.
- `design/platform-and-security.md`:
  - §15.1: the dialog tool on each operating system, including WSL to the Windows desktop;
  - §15.2: the value moves only over the child's standard output, is never an argument and never written to disk.

### Manual edits

- `manual/admin/directors.md`: the key dialog, as part of the wake topic from 2026-12-webhook-wake: what you will see, and which computer it opens on.
- `manual/admin/troubleshooting.md`: "The dialog didn't appear": no desktop, no dialog tool, or it timed out, and the command to run instead.

### Decisions

- [0226](../decisions/0226-owner-input-dialogs.md) (new, accepted): open questions 1 to 5, as suggested.
- [0121](../decisions/0121-optional-ui-is-a-client.md): unchanged. The dialog is an optional input prompt, not a required UI.
- [0225](../decisions/0225-director-webhook-wake.md): the key is the endpoint's approval, whether typed at the terminal or in the dialog.

## Plan

### The dialog for the wake key

- **Outcome:** `baton wake key <name> --gui` opens a system dialog, stores what the owner enters, and tells the Director only whether it worked.
- **Criteria:**
  - Each platform's dialog command is built correctly, and its output and exit codes are mapped to `stored`, `cancelled` and `timed_out` (tests with a fake dialog tool on `PATH`).
  - With no desktop or no tool, the result is `unavailable` with the terminal fallback message.
  - A sentinel value never appears in the result, logs, events or the child's argument list.
  - One manual run on each of Windows, WSL and macOS, recorded in the Log.
- **Effort:** M

Depends on [2026-12-webhook-wake](2026-12-webhook-wake.md) for `baton wake key`.

## Log

### Slice 1: The dialog for the wake key

- **Commit:** `2026-12-owner-input-dialogs: Slice 1, the dialog for the wake key`
- **Summary:** new module `owner_dialog.py`: `ask_secret(title, message, why) -> Answer` finds the system's dialog tool (PowerShell with Windows Forms on Windows and, through `powershell.exe`, on WSL; `osascript` on macOS; `zenity`, else `kdialog`, on a Linux desktop) and returns `answered` with the value, `cancelled`, `timed_out` or `unavailable` with a reason; never a hang (5 minutes, the child killed 15 s later). The PowerShell script exits 10, 11 and 12 for Cancel, its own timer and no interactive desktop, so a PowerShell failure is never taken for Cancel. The value moves only over the child's stdout; `Answer`'s `repr` leaves it out. `wake.key_by_dialog` stores it as `wake key` does and returns only the outcome; otherwise `needs_owner` with plain words and the terminal command. `baton wake key <name> --gui [--from "<where>"]` (exit 4 unless stored; `--gui` with `--key-stdin` is a usage error), and the MCP tool `wake_key(name, where?)`, which only opens the dialog. The Director skill offers it before asking the owner for a command line.
- **Interface choice:** the request's criterion 1 asked for an MCP form, but §13.2 kept `wake key` CLI-only so that no key would pass through MCP. `wake_key` keeps that rule: it has no key argument, and the key goes from the dialog to the secret store on the machine running Baton.
- **Manual runs:** WSL to Windows 11, on Merkle (2026-12-15): `ask_secret` with a 4 s limit found `powershell.exe`, showed the form, and its timer closed it (`timed_out`, exit 11). Still to do in user testing: one run on native Windows and one on macOS, each storing a key and cancelling, and the question in Decision 0226, item 3, of whether a command started through the Grok Bot machine connector can show a window on the owner's desktop.
- **Tests:** `tests/test_owner_dialog.py`: for Windows, WSL, macOS and Linux with fake tools on `PATH`, each of answer, Cancel, timeout and failure maps to its outcome, and the value is in neither the argv nor stdin; kdialog when zenity is missing, and killed at the limit; no desktop and no tool give `unavailable` with the reason; each command masks the field (the PowerShell script decoded, quotes escaped); `key_by_dialog` stores and returns only the outcome, and for cancel, an empty OK, timeout and unavailable stores nothing and gives the terminal command in plain words; an unknown name opens no dialog; `wake key --gui` through the CLI; `wake_key` through MCP. `tests/test_director_surface.py`: the new tool.
- **Docs:** `principles.md` §1.3, §2; `director-interface.md` §13.1, §13.2, §13.3; `platform-and-security.md` §15.1, §15.2. **Manual:** `admin/directors.md` (*The box that asks for the key*), `admin/troubleshooting.md` (*The box didn't appear*), `admin/director-commands.md` and the generated reference (`--gui`, `--from`).

### Done

- **Full suite:** green on later commits that contain every slice of this change (for example `cfab246`, recorded in 2026-12-program-verdicts' Log); this Log had still said it was pending.
- **Owner decision:** 2026-12-17, tried and accepted, with 2026-12-webhook-wake: "Both work well at this point."
- **Accepted:** Yes. Status `done`.
