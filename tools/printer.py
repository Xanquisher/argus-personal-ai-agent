"""printer_print — see docs/ARCHITECTURE.md section Q.

Uses the file's own registered Windows print handler via the shell "print"
verb (stdlib os.startfile, no extra dependency). This dispatches the job to
the spooler; it does not confirm the page physically printed — say so in
the result rather than overclaiming (section 42, "no magic").
"""
import os
from pathlib import Path

from tools.base import RiskTier, Tool, ToolResult


def _print(input: dict) -> ToolResult:
    path = Path(input["path"])
    if not path.exists():
        return ToolResult(output=None, error=f"File not found: {path}")
    if not path.is_file():
        return ToolResult(output=None, error=f"Not a file: {path}")
    try:
        os.startfile(str(path), "print")
    except OSError as e:
        return ToolResult(
            output=None,
            error=(
                f"Could not send '{path.name}' to the printer: {e}. "
                f"Windows has no registered print handler for this file type — .txt is the "
                f"most reliable; convert other formats first."
            ),
        )
    return ToolResult(
        output={
            "path": str(path),
            "note": "Print job dispatched to the default printer. This confirms the job was "
                    "sent, not that it physically printed.",
        }
    )


printer_print = Tool(
    name="printer_print",
    description=(
        "Send a file to the Windows default printer via the file's own registered print handler. "
        "Most reliable for .txt files. Dispatches the job — does not confirm physical output."
    ),
    input_schema={
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Absolute path to the file to print"}},
        "required": ["path"],
    },
    risk_tier=RiskTier.MEDIUM,
    handler=_print,
)
