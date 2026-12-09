"""Minimal notification mechanism for Phase 4 — a Windows message box via
PowerShell. This is the literal interface-adapter seam described in
docs/ARCHITECTURE.md section M: the scheduler just calls notify(), and this
is the only place that needs to change when Phase 6+ adds the event bus /
dashboard / voice as additional or replacement notification channels.
"""
import subprocess


def _escape(value: str) -> str:
    # Single-quoted PowerShell strings are fully literal except '' -> ' —
    # no other escape sequences apply, so this alone is injection-safe.
    return value.replace("'", "''")


def notify(title: str, message: str) -> None:
    script = (
        "Add-Type -AssemblyName System.Windows.Forms; "
        f"[System.Windows.Forms.MessageBox]::Show('{_escape(message)}', '{_escape(title)}')"
    )
    subprocess.Popen(["powershell", "-NoProfile", "-Command", script])
