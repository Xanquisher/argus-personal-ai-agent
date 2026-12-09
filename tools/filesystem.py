from pathlib import Path

from tools.base import RiskTier, Tool, ToolResult

MAX_READ_CHARS = 50_000


def _read(input: dict) -> ToolResult:
    path = Path(input["path"])
    if not path.exists():
        return ToolResult(output=None, error=f"File not found: {path}")
    if not path.is_file():
        return ToolResult(output=None, error=f"Not a file: {path}")
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError as e:
        return ToolResult(output=None, error=str(e))
    truncated = len(text) > MAX_READ_CHARS
    return ToolResult(output={"content": text[:MAX_READ_CHARS], "truncated": truncated})


filesystem_read = Tool(
    name="filesystem_read",
    description="Read the full text contents of a file at an absolute path on the local filesystem.",
    input_schema={
        "type": "object",
        "properties": {"path": {"type": "string", "description": "Absolute path to the file to read"}},
        "required": ["path"],
    },
    risk_tier=RiskTier.LOW,
    handler=_read,
)


def write(input: dict) -> ToolResult:
    path = Path(input["path"])
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(input["content"], encoding="utf-8")
    except OSError as e:
        return ToolResult(output=None, error=str(e))
    return ToolResult(output={"path": str(path), "bytes_written": len(input["content"].encode("utf-8"))})


def write_risk(input: dict) -> RiskTier:
    # Overwriting an existing file is HIGH risk; creating a new one is MEDIUM.
    # See docs/ARCHITECTURE.md section J.
    return RiskTier.HIGH if Path(input.get("path", "")).exists() else RiskTier.MEDIUM


filesystem_write = Tool(
    name="filesystem_write",
    description=(
        "Write text content to a file at an absolute path, creating parent folders if needed. "
        "Overwriting a file that already exists requires the user's confirmation."
    ),
    input_schema={
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "Absolute path to write to"},
            "content": {"type": "string", "description": "Text content to write"},
        },
        "required": ["path", "content"],
    },
    risk_tier=RiskTier.MEDIUM,
    handler=write,
    risk_tier_fn=write_risk,
)
