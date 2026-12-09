"""Dashboard/observability API — see docs/ARCHITECTURE.md section X.

Runs alongside the reminder scheduler (started here via lifespan, replacing
background.py's old manual signal-handling loop — uvicorn handles that).
Read-only: there's no way to hand Argus a new task through here yet, that's
still main.py's job until the interfaces converge further (Phase 6+).

Local-only by default (127.0.0.1) — this serves personal task/memory data,
not meant to be reachable from the network.
"""
import json
import sqlite3
from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.responses import HTMLResponse

from memory.db import get_connection
from scheduler.reminders import build_scheduler

_scheduler = None


@asynccontextmanager
async def lifespan(app: FastAPI):
    global _scheduler
    _scheduler = build_scheduler(start=True)
    yield
    if _scheduler:
        _scheduler.shutdown(wait=False)


app = FastAPI(title="Argus", lifespan=lifespan)


def _db() -> sqlite3.Connection:
    return get_connection()


@app.get("/status")
def status():
    conn = _db()
    pending = len(_scheduler.get_jobs()) if _scheduler else 0
    last = conn.execute("SELECT created_at, goal, status FROM tasks ORDER BY id DESC LIMIT 1").fetchone()
    return {
        "pending_reminders": pending,
        "last_task": {"created_at": last[0], "goal": last[1], "status": last[2]} if last else None,
    }


@app.get("/tasks")
def tasks(limit: int = 20):
    conn = _db()
    rows = conn.execute(
        "SELECT id, created_at, goal, status, result FROM tasks ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [{"id": r[0], "created_at": r[1], "goal": r[2], "status": r[3], "result": r[4]} for r in rows]


@app.get("/tasks/{task_id}")
def task_detail(task_id: int):
    conn = _db()
    task = conn.execute(
        "SELECT id, created_at, goal, status, result, error FROM tasks WHERE id = ?", (task_id,)
    ).fetchone()
    if not task:
        return {"error": "not found"}
    executions = conn.execute(
        "SELECT tool_name, risk_tier, status, confirmed_by_user, started_at FROM tool_executions "
        "WHERE task_id = ? ORDER BY id",
        (task_id,),
    ).fetchall()
    return {
        "id": task[0], "created_at": task[1], "goal": task[2], "status": task[3],
        "result": task[4], "error": task[5],
        "tool_executions": [
            {"tool_name": e[0], "risk_tier": e[1], "status": e[2], "confirmed_by_user": e[3], "started_at": e[4]}
            for e in executions
        ],
    }


@app.get("/memory")
def memory(query: str = ""):
    conn = _db()
    if query:
        words = [w for w in query.split() if len(w) > 2]
        rows = []
        if words:
            where = " OR ".join(["content LIKE ?"] * len(words))
            params = [f"%{w}%" for w in words]
            rows = conn.execute(
                f"SELECT id, created_at, category, content FROM memory_facts "
                f"WHERE deleted_at IS NULL AND ({where}) ORDER BY created_at DESC",
                params,
            ).fetchall()
    else:
        rows = conn.execute(
            "SELECT id, created_at, category, content FROM memory_facts "
            "WHERE deleted_at IS NULL ORDER BY created_at DESC LIMIT 50"
        ).fetchall()
    return [{"id": r[0], "created_at": r[1], "category": r[2], "content": r[3]} for r in rows]


@app.get("/events")
def events(limit: int = 20):
    conn = _db()
    rows = conn.execute(
        "SELECT id, created_at, type, payload_json FROM events ORDER BY id DESC LIMIT ?", (limit,)
    ).fetchall()
    return [{"id": r[0], "created_at": r[1], "type": r[2], "payload": json.loads(r[3])} for r in rows]


@app.get("/", response_class=HTMLResponse)
def dashboard():
    conn = _db()
    task_rows = conn.execute("SELECT id, created_at, goal, status FROM tasks ORDER BY id DESC LIMIT 15").fetchall()
    event_rows = conn.execute("SELECT created_at, type, payload_json FROM events ORDER BY id DESC LIMIT 15").fetchall()
    memory_rows = conn.execute(
        "SELECT created_at, category, content FROM memory_facts WHERE deleted_at IS NULL "
        "ORDER BY created_at DESC LIMIT 15"
    ).fetchall()
    pending = len(_scheduler.get_jobs()) if _scheduler else 0

    def table(rows, cols):
        head = "".join(f"<th>{c}</th>" for c in cols)
        body = "".join("<tr>" + "".join(f"<td>{v}</td>" for v in row) + "</tr>" for row in rows) or "<tr><td colspan=99>(none)</td></tr>"
        return f"<table border=1 cellpadding=6 cellspacing=0>{head and f'<tr>{head}</tr>'}{body}</table>"

    return f"""
    <html><head><title>Argus</title></head>
    <body style="font-family: system-ui, sans-serif; max-width: 900px; margin: 2em auto;">
    <h1>Argus</h1>
    <p>Pending reminders: <b>{pending}</b></p>
    <h2>Recent tasks</h2>
    {table(task_rows, ["id", "created_at", "goal", "status"])}
    <h2>Recent events</h2>
    {table(event_rows, ["created_at", "type", "payload"])}
    <h2>Remembered facts</h2>
    {table(memory_rows, ["created_at", "category", "content"])}
    </body></html>
    """
