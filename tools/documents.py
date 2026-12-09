"""documents_create — write into one of the user's named folders instead of
a path the model would otherwise have to guess (see docs/ARCHITECTURE.md
section Q: never let the model invent a path). Folder aliases are defined
by the user in config/default.yaml, not discovered or created automatically.
"""
from pathlib import Path

from config.settings import Settings
from tools.base import RiskTier, Tool, ToolResult
from tools.filesystem import write, write_risk


def _resolve(settings: Settings, input: dict) -> tuple[Path | None, str | None]:
    alias = input.get("folder", "")
    real_folder = settings.folder_aliases.get(alias)
    if not real_folder:
        known = ", ".join(sorted(settings.folder_aliases)) or "(none configured)"
        return None, (
            f"Unknown folder alias '{alias}'. Known aliases: {known}. "
            f"Add it to config/default.yaml under folder_aliases first."
        )
    return Path(real_folder) / input.get("filename", ""), None


def build_documents_create(settings: Settings) -> Tool:
    def _create(input: dict) -> ToolResult:
        path, error = _resolve(settings, input)
        if error:
            return ToolResult(output=None, error=error)
        return write({"path": str(path), "content": input["content"]})

    def _risk(input: dict) -> RiskTier:
        path, error = _resolve(settings, input)
        if error or path is None:
            return RiskTier.MEDIUM  # handler will just report the alias error, nothing destructive
        return write_risk({"path": str(path)})

    return Tool(
        name="documents_create",
        description=(
            "Create a text/markdown document inside one of the user's named folders (e.g. 'networking'), "
            "not an arbitrary path. Use filesystem_write instead if the user gave a specific absolute path."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "folder": {"type": "string", "description": "Named folder alias, e.g. 'networking'"},
                "filename": {"type": "string", "description": "File name, e.g. 'bgp-evpn-notes.md'"},
                "content": {"type": "string", "description": "Document content"},
            },
            "required": ["folder", "filename", "content"],
        },
        risk_tier=RiskTier.MEDIUM,
        handler=_create,
        risk_tier_fn=_risk,
    )
