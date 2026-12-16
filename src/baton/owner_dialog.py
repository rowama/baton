"""A native dialog for a secret only the owner can give (§13.2, §15.1, §15.2; Decision 0226).

Some values must come from the owner and never pass through the Director: the
first is a wake endpoint's key (§8.7). A command that needs one may offer
``--gui``: Baton then opens a system dialog on the machine running it, with a
masked field, OK and Cancel, and nothing new to install:

* Windows: PowerShell with Windows Forms;
* WSL: the same, through ``powershell.exe``, so it opens on the Windows desktop;
* macOS: ``osascript`` (``display dialog … with hidden answer``);
* Linux desktops: ``zenity --entry --hide-text``, else ``kdialog --password``.

The value comes back over the child's standard output: never an argument,
never a file. Every way the dialog can end is an outcome, never a hang:
``answered`` (with the value), ``cancelled``, ``timed_out`` or
``unavailable`` (no desktop, no tool, or the tool failed), the last three with
a plain reason. Baton never opens a dialog unless asked (``--gui``).
"""

from __future__ import annotations

import base64
import os
import shutil
import subprocess
from dataclasses import dataclass
from typing import Mapping

#: How long the owner has to answer, by default.
TIMEOUT_S = 300
#: Extra time before the child is killed, past the dialog's own timer.
GRACE_S = 15
#: PowerShell's exit codes; an uncaught error exits 1, so none of these is 1.
PS_CANCEL, PS_TIMEOUT, PS_NO_DESKTOP = 10, 11, 12
OUTCOMES = ("answered", "cancelled", "timed_out", "unavailable")


@dataclass(frozen=True)
class Answer:
    """How the dialog ended. ``value`` only when ``outcome`` is ``answered``; never shown or logged."""

    outcome: str
    value: str | None = None
    reason: str | None = None
    tool: str | None = None

    def __repr__(self) -> str:  # never the value, even in a traceback
        return f"Answer(outcome={self.outcome!r}, reason={self.reason!r}, tool={self.tool!r})"


def _ps_quote(text: str) -> str:
    return "'" + text.replace("'", "''") + "'"


def powershell_script(title: str, text: str, timeout_s: int) -> str:
    """A Windows Forms dialog: a label, a masked field, OK and Cancel, and its own timer."""
    return f"""
$ErrorActionPreference = 'Stop'
try {{
  if (-not [Environment]::UserInteractive) {{ [Console]::Error.WriteLine('no interactive desktop'); exit {PS_NO_DESKTOP} }}
  Add-Type -AssemblyName System.Windows.Forms
  Add-Type -AssemblyName System.Drawing
  [System.Windows.Forms.Application]::EnableVisualStyles()
  $f = New-Object System.Windows.Forms.Form
  $f.Text = {_ps_quote(title)}
  $f.TopMost = $true
  $f.StartPosition = 'CenterScreen'
  $f.FormBorderStyle = 'FixedDialog'
  $f.MaximizeBox = $false
  $f.MinimizeBox = $false
  $f.AutoScaleMode = 'Font'
  $f.ClientSize = New-Object System.Drawing.Size(480, 200)
  $l = New-Object System.Windows.Forms.Label
  $l.Text = {_ps_quote(text)}
  $l.Location = New-Object System.Drawing.Point(12, 12)
  $l.Size = New-Object System.Drawing.Size(456, 100)
  $t = New-Object System.Windows.Forms.TextBox
  $t.UseSystemPasswordChar = $true
  $t.Location = New-Object System.Drawing.Point(12, 120)
  $t.Size = New-Object System.Drawing.Size(456, 24)
  $ok = New-Object System.Windows.Forms.Button
  $ok.Text = 'OK'
  $ok.DialogResult = [System.Windows.Forms.DialogResult]::OK
  $ok.Location = New-Object System.Drawing.Point(300, 160)
  $c = New-Object System.Windows.Forms.Button
  $c.Text = 'Cancel'
  $c.DialogResult = [System.Windows.Forms.DialogResult]::Cancel
  $c.Location = New-Object System.Drawing.Point(390, 160)
  $f.AcceptButton = $ok
  $f.CancelButton = $c
  $f.Controls.AddRange(@($l, $t, $ok, $c))
  $script:timedOut = $false
  $timer = New-Object System.Windows.Forms.Timer
  $timer.Interval = {max(1, int(timeout_s)) * 1000}
  $timer.Add_Tick({{ $script:timedOut = $true; $timer.Stop(); $f.Close() }})
  $f.Add_Shown({{ $f.Activate(); $t.Focus() | Out-Null; $timer.Start() }})
  $r = $f.ShowDialog()
  $timer.Stop()
  if ($script:timedOut) {{ exit {PS_TIMEOUT} }}
  if ($r -ne [System.Windows.Forms.DialogResult]::OK) {{ exit {PS_CANCEL} }}
  [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding($false)
  [Console]::Out.Write($t.Text)
  exit 0
}} catch {{
  [Console]::Error.WriteLine($_.Exception.Message)
  exit {PS_NO_DESKTOP}
}}
"""


APPLESCRIPT = """on run argv
  set r to display dialog (item 2 of argv) with title (item 1 of argv) default answer "" with hidden answer buttons {"Cancel", "OK"} default button "OK" cancel button "Cancel" giving up after ((item 3 of argv) as integer)
  if gave up of r then return "T"
  return "V" & text returned of r
end run
"""


def platform_name() -> str:
    from .waits import platform_name as name

    return name()


def find_tool(system: str | None = None, environ: Mapping[str, str] | None = None) -> tuple[str | None, str, str | None]:
    """``(kind, executable, None)`` for the dialog this machine can show, or ``(None, "", reason)``."""
    environ = os.environ if environ is None else environ
    system = system or platform_name()
    path = environ.get("PATH")
    if system in ("windows", "wsl"):
        for exe in ("powershell.exe", "powershell", "pwsh.exe", "pwsh"):
            found = shutil.which(exe, path=path)
            if found:
                return "powershell", found, None
        where = "Windows" if system == "windows" else "this WSL setup (Windows interop may be off)"
        return None, "", f"PowerShell cannot be found on {where}"
    if system == "macos":
        found = shutil.which("osascript", path=path)
        return ("osascript", found, None) if found else (None, "", "osascript cannot be found")
    if not (environ.get("DISPLAY") or environ.get("WAYLAND_DISPLAY")):
        return None, "", "there is no desktop session here (no DISPLAY or WAYLAND_DISPLAY)"
    for kind in ("zenity", "kdialog"):
        found = shutil.which(kind, path=path)
        if found:
            return kind, found, None
    return None, "", "neither zenity nor kdialog is installed"


def _command(kind: str, exe: str, title: str, text: str, timeout_s: int) -> tuple[list[str], bytes | None]:
    """The argv and stdin for one dialog. Neither ever holds the value."""
    if kind == "powershell":
        encoded = base64.b64encode(powershell_script(title, text, timeout_s).encode("utf-16-le")).decode("ascii")
        return [exe, "-NoProfile", "-NoLogo", "-STA", "-EncodedCommand", encoded], None
    if kind == "osascript":
        return [exe, "-", title, text, str(int(timeout_s))], APPLESCRIPT.encode("utf-8")
    if kind == "zenity":
        return [exe, "--entry", "--hide-text", f"--title={title}", f"--text={text}", f"--timeout={int(timeout_s)}"], None
    return [exe, "--title", title, "--password", text], None


def _value(out: bytes) -> str:
    v = out.decode("utf-8", "replace")
    return v[:-1] if v.endswith("\n") else v


def _interpret(kind: str, code: int, out: bytes, err: bytes) -> Answer:
    message = err.decode("utf-8", "replace").strip().splitlines()
    why = (message[-1] if message else f"exit code {code}")[:200]
    if kind == "powershell":
        if code == 0:
            return Answer("answered", out.decode("utf-8", "replace").rstrip("\r\n"), tool=kind)
        if code == PS_CANCEL:
            return Answer("cancelled", tool=kind)
        if code == PS_TIMEOUT:
            return Answer("timed_out", tool=kind)
        return Answer("unavailable", reason=f"the Windows dialog could not be shown ({why})", tool=kind)
    if kind == "osascript":
        if code == 0:
            v = _value(out)
            if v.startswith("V"):
                return Answer("answered", v[1:], tool=kind)
            return Answer("timed_out", tool=kind)
        if "(-128)" in why:  # the user cancelled
            return Answer("cancelled", tool=kind)
        return Answer("unavailable", reason=f"the macOS dialog could not be shown ({why})", tool=kind)
    if code == 0:
        return Answer("answered", _value(out), tool=kind)
    if code == 1:
        return Answer("cancelled", tool=kind)
    if kind == "zenity" and code == 5:
        return Answer("timed_out", tool=kind)
    return Answer("unavailable", reason=f"{kind} could not show the dialog ({why})", tool=kind)


def ask_secret(title: str, message: str, why: str, *, timeout_s: int = TIMEOUT_S, system: str | None = None,
               environ: Mapping[str, str] | None = None) -> Answer:
    """Ask the owner for one secret in a native dialog on this machine's desktop. Never raises for a dialog that cannot be shown."""
    kind, exe, reason = find_tool(system, environ)
    if kind is None:
        return Answer("unavailable", reason=reason)
    text = f"{message}\n\n{why}" if why else message
    argv, stdin = _command(kind, exe, title, text, timeout_s)
    kw: dict = {"input": stdin} if stdin is not None else {"stdin": subprocess.DEVNULL}
    if os.name == "nt":
        kw["creationflags"] = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        done = subprocess.run(argv, capture_output=True, timeout=timeout_s + GRACE_S, env=None if environ is None else dict(environ), **kw)
    except subprocess.TimeoutExpired:  # expected: kdialog has no timer of its own; the child is killed
        return Answer("timed_out", tool=kind)
    except OSError as e:  # expected: the tool exists but cannot start here (WSL interop off, no permission)
        return Answer("unavailable", reason=f"{kind} could not be started ({type(e).__name__}: {e})", tool=kind)
    return _interpret(kind, done.returncode, done.stdout, done.stderr)
