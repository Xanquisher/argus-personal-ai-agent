"""remember/recall/forget — see docs/ARCHITECTURE.md section K.

Structured SQLite + keyword search only, deliberately no vector/semantic
search yet — that's an explicit later upgrade (section K), not needed until
fuzzy recall over free text actually matters more than exact keyword lookup.
Soft-delete (deleted_at) so 'forget X' is itself auditable and reversible
for a grace period, not an irreversible destructive action.
"""
import sqlite3
from datetime import datetime, timezone

from tools.base import RiskTier, Tool, ToolResult


def build_memory_tools(db: sqlite3.Connection) -> list[Tool]:
    def _remember(input: dict) -> ToolResult:
        db.execute(
            "INSERT INTO memory_facts (created_at, category, content) VALUES (?, ?, ?)",
            (datetime.now(timezone.utc).isoformat(), input.get("category"), input["content"]),
        )
        db.commit()
        return ToolResult(output={"remembered": input["content"]})

    memory_remember = Tool(
        name="memory_remember",
        description="Store a durable fact/preference for later recall, e.g. \"the user's networking folder is D:\\Notes\".",
        input_schema={
            "type": "object",
            "properties": {
                "content": {"type": "string", "description": "The fact to remember"},
                "category": {"type": "string", "description": "Optional short category label, e.g. 'preference'"},
            },
            "required": ["content"],
        },
        risk_tier=RiskTier.MEDIUM,
        handler=_remember,
    )

    def _recall(input: dict) -> ToolResult:
        # Word-level OR match, not whole-phrase substring match — "code editor preferences"
        # must still find a fact saying "preferred code editor", which whole-phrase LIKE
        # missed entirely (found via real testing, not speculation). Still not semantic
        # search — a paraphrase like "IDE" won't match "code editor" — see
        # docs/ARCHITECTURE.md section K for that later upgrade.
        words = [w for w in input["query"].split() if len(w) > 2]
        if not words:
            return ToolResult(output={"facts": [], "count": 0})
        where = " OR ".join(["content LIKE ?"] * len(words))
        params = [f"%{w}%" for w in words]
        rows = db.execute(
            f"SELECT id, created_at, category, content FROM memory_facts "
            f"WHERE deleted_at IS NULL AND ({where}) ORDER BY created_at DESC LIMIT 20",
            params,
        ).fetchall()
        facts = [{"id": r[0], "created_at": r[1], "category": r[2], "content": r[3]} for r in rows]
        return ToolResult(output={"facts": facts, "count": len(facts)})

    memory_recall = Tool(
        name="memory_recall",
        description=(
            "Search remembered facts by keyword. Use before answering questions about the "
            "user's preferences, projects, or things they've asked you to remember."
        ),
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Keyword to search for"}},
            "required": ["query"],
        },
        risk_tier=RiskTier.LOW,
        handler=_recall,
    )

    def _forget(input: dict) -> ToolResult:
        rows = db.execute(
            "SELECT id, content FROM memory_facts WHERE deleted_at IS NULL AND content LIKE ?",
            (f"%{input['query']}%",),
        ).fetchall()
        if rows:
            now = datetime.now(timezone.utc).isoformat()
            db.executemany("UPDATE memory_facts SET deleted_at = ? WHERE id = ?", [(now, r[0]) for r in rows])
            db.commit()
        return ToolResult(output={"forgotten": [r[1] for r in rows], "count": len(rows)})

    memory_forget = Tool(
        name="memory_forget",
        description="Delete remembered facts matching a keyword search (soft delete).",
        input_schema={
            "type": "object",
            "properties": {"query": {"type": "string", "description": "Keyword to match facts to forget"}},
            "required": ["query"],
        },
        risk_tier=RiskTier.MEDIUM,
        handler=_forget,
    )

    return [memory_remember, memory_recall, memory_forget]
