from datetime import datetime

from apscheduler.schedulers.background import BackgroundScheduler

from scheduler.reminders import schedule_reminder
from tools.base import RiskTier, Tool, ToolResult


def build_reminder_create(scheduler: BackgroundScheduler) -> Tool:
    def _create(input: dict) -> ToolResult:
        try:
            fire_at = datetime.fromisoformat(input["fire_at"])
        except ValueError:
            return ToolResult(
                output=None,
                error="fire_at must be an ISO 8601 local datetime, e.g. 2026-09-22T19:00:00",
            )
        job_id = schedule_reminder(scheduler, fire_at, input["message"])
        return ToolResult(output={"job_id": job_id, "fire_at": fire_at.isoformat(), "message": input["message"]})

    return Tool(
        name="reminder_create",
        description=(
            "Schedule a one-time reminder that shows a desktop notification at the given local "
            "time. Persists across Argus restarts."
        ),
        input_schema={
            "type": "object",
            "properties": {
                "fire_at": {"type": "string", "description": "ISO 8601 local datetime, e.g. 2026-09-22T19:00:00"},
                "message": {"type": "string", "description": "The reminder message to show"},
            },
            "required": ["fire_at", "message"],
        },
        risk_tier=RiskTier.MEDIUM,
        handler=_create,
    )
