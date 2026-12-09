"""Minimal event log — see docs/ARCHITECTURE.md section 18/20.

Not a full pub/sub bus yet (no subscribers) — just a durable, queryable
record of things that happened. That's the part that actually matters for a
single-user system right now: "what have you been doing" needs a log to
read, not a message broker. Add real subscribers / a WebSocket push only
once something needs to react live to an event, not just record it.
"""
import json
from datetime import datetime, timezone

from memory.db import get_connection


def publish(event_type: str, payload: dict) -> None:
    conn = get_connection()
    conn.execute(
        "INSERT INTO events (created_at, type, payload_json) VALUES (?, ?, ?)",
        (datetime.now(timezone.utc).isoformat(), event_type, json.dumps(payload)),
    )
    conn.commit()
