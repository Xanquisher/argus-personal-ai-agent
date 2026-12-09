"""Coding-agent tools — see docs/ARCHITECTURE.md section 17/O.

Confined to a fixed workspace folder, not the whole filesystem. Be honest
about the limits of that confinement: restricting cwd stops path-escape via
relative filenames (code_run checks this explicitly) but does NOT stop an
arbitrary shell command from touching paths elsewhere via an absolute path —
that's why terminal_execute is HIGH risk (always confirm) while the more
constrained code_run is MEDIUM. Real sandboxing (a container) is a later
hardening step once this proves out (see ARCHITECTURE.md section Z).
"""
import subprocess
from pathlib import Path
from typing import Optional

from tools.base import RiskTier, Tool, ToolResult

WORKSPACE_ROOT = Path(__file__).resolve().parent.parent / "storage" / "workspace"
COMMAND_TIMEOUT_SECONDS = 30


def _ensure_workspace() -> None:
    WORKSPACE_ROOT.mkdir(parents=True, exist_ok=True)


def _resolve_in_workspace(filename: str) -> Optional[Path]:
    _ensure_workspace()
    target = (WORKSPACE_ROOT / filename).resolve()
    try:
        target.relative_to(WORKSPACE_ROOT.resolve())
    except ValueError:
        return None
    return target


def _run(cmd, shell: bool = False) -> ToolResult:
    _ensure_workspace()
    try:
        proc = subprocess.run(
            cmd, cwd=WORKSPACE_ROOT, shell=shell, capture_output=True, text=True,
            timeout=COMMAND_TIMEOUT_SECONDS,
        )
    except subprocess.TimeoutExpired:
        return ToolResult(output=None, error=f"Command timed out after {COMMAND_TIMEOUT_SECONDS}s")
    except OSError as e:
        return ToolResult(output=None, error=str(e))
    return ToolResult(output={"stdout": proc.stdout[-4000:], "stderr": proc.stderr[-4000:], "return_code": proc.returncode})


def _nonzero_as_error(result: ToolResult) -> ToolResult:
    """A subprocess that exits non-zero didn't fail in the Python sense (_run has no
    exception to report), but it did fail in the sense the caller cares about — reflect
    that as an error so tool_executions.status doesn't say 'success' for a failed command."""
    if result.error or result.output.get("return_code", 0) == 0:
        return result
    return ToolResult(output=result.output, error=f"Command failed (exit {result.output['return_code']}): {result.output['stderr'].strip()}")


def _code_run(input: dict) -> ToolResult:
    target = _resolve_in_workspace(input["filename"])
    if target is None:
        return ToolResult(output=None, error="filename must stay inside the sandboxed workspace folder.")
    if not target.exists():
        return ToolResult(output=None, error=f"File not found: {target}")
    return _nonzero_as_error(_run(["python", str(target)]))


code_run = Tool(
    name="code_run",
    description=(
        f"Run a Python file inside Argus's sandboxed workspace folder ({WORKSPACE_ROOT}). "
        "Cannot run files outside this folder."
    ),
    input_schema={
        "type": "object",
        "properties": {"filename": {"type": "string", "description": "Relative filename within the workspace, e.g. 'main.py'"}},
        "required": ["filename"],
    },
    risk_tier=RiskTier.MEDIUM,
    handler=_code_run,
)


def _terminal_execute(input: dict) -> ToolResult:
    return _run(input["command"], shell=True)


terminal_execute = Tool(
    name="terminal_execute",
    description=(
        f"Run an arbitrary shell command with its working directory set to Argus's sandboxed "
        f"workspace folder ({WORKSPACE_ROOT}). Only the working directory is restricted — the "
        "command itself can still reach elsewhere via an absolute path, so this is broad access."
    ),
    input_schema={
        "type": "object",
        "properties": {"command": {"type": "string", "description": "Shell command to run"}},
        "required": ["command"],
    },
    risk_tier=RiskTier.HIGH,
    handler=_terminal_execute,
)


def _git_status(input: dict) -> ToolResult:
    return _nonzero_as_error(_run(["git", "status"]))


git_status = Tool(
    name="git_status",
    description=f"Run 'git status' inside Argus's sandboxed workspace folder ({WORKSPACE_ROOT}).",
    input_schema={"type": "object", "properties": {}},
    risk_tier=RiskTier.LOW,
    handler=_git_status,
)


def _git_commit(input: dict) -> ToolResult:
    if not (WORKSPACE_ROOT / ".git").exists():
        init = _nonzero_as_error(_run(["git", "init"]))
        if init.error:
            return init
    # Local (not --global) identity, scoped to just this sandbox repo — avoids ever
    # needing to touch the user's real git config to get a commit working.
    identity = _run(["git", "config", "user.email"])
    if not (identity.output and identity.output["stdout"].strip()):
        _run(["git", "config", "user.email", "argus@localhost"])
        _run(["git", "config", "user.name", "Argus"])
    added = _nonzero_as_error(_run(["git", "add", "-A"]))
    if added.error:
        return added
    return _nonzero_as_error(_run(["git", "commit", "-m", input["message"]]))


git_commit = Tool(
    name="git_commit",
    description=f"Stage and commit all changes in Argus's sandboxed workspace folder ({WORKSPACE_ROOT}).",
    input_schema={
        "type": "object",
        "properties": {"message": {"type": "string", "description": "Commit message"}},
        "required": ["message"],
    },
    risk_tier=RiskTier.HIGH,
    handler=_git_commit,
)
