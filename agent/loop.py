"""Core agent loop — see docs/ARCHITECTURE.md section I.

plan -> act -> observe -> report, with a hard step/time budget and a
failure-reporting contract (section AC): never claim success on a partial
or failed run.
"""
import json
import time
from datetime import datetime, timezone
from typing import Callable, Optional

from config.settings import Settings
from memory.db import get_connection
from models.anthropic_provider import AnthropicProvider
from scheduler.reminders import build_scheduler
from tools.base import RiskTier
from tools.coding import WORKSPACE_ROOT
from tools.registry import build_tools

# Server-side tools (see docs/ARCHITECTURE.md section P) — Anthropic runs these on
# its own infrastructure; Argus never executes them and they never appear in self.tools.
# max_uses caps search cost ($0.01/search) per task, on top of the step/time budget.
SERVER_TOOLS = [
    {"type": "web_search_20260209", "name": "web_search", "max_uses": 5, "allowed_callers": ["direct"]},
    {"type": "web_fetch_20260209", "name": "web_fetch", "allowed_callers": ["direct"]},
]

# Static and cacheable — the current time goes in the user message instead (see run()),
# never here: interpolating a live timestamp into the system prompt would invalidate the
# prompt cache on every single call (see docs/ARCHITECTURE.md section AA / cost analysis).
SYSTEM_PROMPT = (
    "You are Argus, a personal task-execution agent. You have tools available, including "
    "web search/fetch for research, reminder_create for scheduling, and memory_remember/"
    "memory_recall/memory_forget for durable facts about the user. Use memory_recall when a "
    "request depends on something the user may have told you before. Each user message is "
    "prefixed with the current local date/time — use it to resolve relative times ('tomorrow "
    "at 7pm', 'in 10 minutes') to an absolute ISO 8601 datetime yourself before calling "
    "reminder_create. Use tools when needed to accomplish the user's request, "
    "then give a clear, direct final answer. When you research something, cite your sources "
    "(URLs) in the final answer and in any saved document. Never copy raw <cite>/citation "
    "markup tags into a saved document or your response — write clean prose, and list sources "
    "as a plain 'Sources:' section at the end instead. If a tool fails, is unavailable, or a "
    "print job only confirms dispatch rather than physical output, say so plainly rather than "
    f"overclaiming. For coding tasks: write files with filesystem_write into "
    f"{WORKSPACE_ROOT} (code_run/terminal_execute/git only operate inside that folder), then "
    "use code_run to execute them."
)


class TaskResult:
    def __init__(self, status: str, report: str):
        self.status = status
        self.report = report


class AgentLoop:
    def __init__(self, settings: Settings, confirm: Optional[Callable[[str], bool]] = None):
        self.settings = settings
        self.provider = AnthropicProvider(api_key=settings.anthropic_api_key)
        self.db = get_connection()
        self._recover_interrupted_tasks()
        # Job-adding client only, not an active processor — see scheduler/reminders.py.
        # background.py is the sole process that actually fires due reminders.
        self.scheduler = build_scheduler(start=False)
        self.tools = build_tools(settings, self.scheduler, self.db)
        # No confirm handler wired = deny by default. Never silently auto-approve
        # a HIGH/CRITICAL action just because no interface was listening.
        self.confirm = confirm or (lambda description: False)

    def run(self, goal: str) -> TaskResult:
        task_id = self._create_task(goal)
        now_local = datetime.now().astimezone().isoformat(timespec="seconds")
        messages = [{"role": "user", "content": f"[Current date/time: {now_local}]\n\n{goal}"}]
        anthropic_tools = SERVER_TOOLS + [t.to_anthropic_schema() for t in self.tools.values()]
        system = [
            {
                "type": "text",
                "text": SYSTEM_PROMPT,
                **({"cache_control": {"type": "ephemeral"}} if self.settings.prompt_caching else {}),
            }
        ]

        start = time.monotonic()
        step = 0
        try:
            while step < self.settings.max_steps_per_task:
                if time.monotonic() - start > self.settings.max_seconds_per_task:
                    return self._finish(
                        task_id, "timeout",
                        "Ran out of time before finishing. Partial progress may have been made — ask me to continue.",
                    )
                step += 1

                response = self.provider.complete(
                    model=self.settings.planning_model,
                    system=system,
                    messages=messages,
                    tools=anthropic_tools,
                )
                self._log_model_call(task_id, response)

                if response.stop_reason == "tool_use":
                    messages.append({"role": "assistant", "content": response.content})
                    tool_results = [
                        self._execute_tool(task_id, block)
                        for block in response.content
                        if block.type == "tool_use"
                    ]
                    messages.append({"role": "user", "content": tool_results})
                    continue

                text = "".join(b.text for b in response.content if b.type == "text")
                return self._finish(task_id, "completed", text or "(model gave no text response)")

            return self._finish(
                task_id, "step_limit",
                f"Hit the {self.settings.max_steps_per_task}-step limit before finishing. Ask me to continue if needed.",
            )
        except Exception as e:
            return self._finish(task_id, "error", f"Tried to complete this task but hit an error: {e}")

    def _execute_tool(self, task_id: int, block) -> dict:
        tool = self.tools.get(block.name)
        started = datetime.now(timezone.utc).isoformat()

        if tool is None:
            error = f"Unknown tool: {block.name}"
            self._log_tool_execution(task_id, block.name, "unknown", block.input, None, "error", started, error)
            return {"type": "tool_result", "tool_use_id": block.id, "content": error, "is_error": True}

        risk = tool.get_risk_tier(block.input)
        needs_confirmation = risk == RiskTier.CRITICAL or (
            risk == RiskTier.HIGH and self.settings.confirmation_high_risk_default
        )
        confirmed = None
        if needs_confirmation:
            description = f"{tool.name} ({risk.value} risk) with input: {json.dumps(block.input)}"
            confirmed = self.confirm(description)
            if not confirmed:
                error = "User declined to confirm this action."
                self._log_tool_execution(
                    task_id, tool.name, risk.value, block.input, None, "declined", started, error,
                    confirmed_by_user=False,
                )
                return {"type": "tool_result", "tool_use_id": block.id, "content": error, "is_error": True}

        result = tool.handler(block.input)
        finished = datetime.now(timezone.utc).isoformat()
        status = "error" if result.error else "success"
        self._log_tool_execution(
            task_id, tool.name, risk.value, block.input, result.output, status, started, result.error, finished,
            confirmed_by_user=confirmed,
        )
        content = result.error if result.error else json.dumps(result.output)
        return {"type": "tool_result", "tool_use_id": block.id, "content": content, "is_error": bool(result.error)}

    def _recover_interrupted_tasks(self) -> None:
        """A task killed mid-run (crash, shutdown) would otherwise stay 'running'
        forever, making 'what's running right now' lie. Self-heal on startup rather
        than building full crash-resume logic (a bigger, separately-scoped feature)."""
        self.db.execute(
            "UPDATE tasks SET status = 'interrupted', "
            "result = 'Process stopped before this task finished (e.g. shutdown or crash).' "
            "WHERE status = 'running'"
        )
        self.db.commit()

    def _create_task(self, goal: str) -> int:
        cur = self.db.execute(
            "INSERT INTO tasks (created_at, goal, status) VALUES (?, ?, 'running')",
            (datetime.now(timezone.utc).isoformat(), goal),
        )
        self.db.commit()
        return cur.lastrowid

    def _log_tool_execution(self, task_id, tool_name, risk_tier, input_, output, status, started, error=None, finished=None, confirmed_by_user=None):
        self.db.execute(
            """INSERT INTO tool_executions
               (task_id, tool_name, risk_tier, input_json, output_json, status, confirmed_by_user, started_at, finished_at, error)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            (
                task_id, tool_name, risk_tier, json.dumps(input_),
                json.dumps(output) if output is not None else None,
                status, confirmed_by_user, started, finished, error,
            ),
        )
        self.db.commit()

    def _log_model_call(self, task_id, response):
        usage = response.usage
        self.db.execute(
            """INSERT INTO model_calls
               (task_id, provider, model, input_tokens, output_tokens, cache_read_tokens, cache_write_tokens, created_at)
               VALUES (?, 'anthropic', ?, ?, ?, ?, ?, ?)""",
            (
                task_id, response.model, usage.input_tokens, usage.output_tokens,
                getattr(usage, "cache_read_input_tokens", 0) or 0,
                getattr(usage, "cache_creation_input_tokens", 0) or 0,
                datetime.now(timezone.utc).isoformat(),
            ),
        )
        self.db.commit()

    def _finish(self, task_id: int, status: str, report: str) -> TaskResult:
        self.db.execute("UPDATE tasks SET status = ?, result = ? WHERE id = ?", (status, report, task_id))
        self.db.commit()
        return TaskResult(status=status, report=report)
