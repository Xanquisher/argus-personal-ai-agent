"""Reminder scheduling — see docs/ARCHITECTURE.md section N.

SQLite-backed job store means reminders persist independent of the Argus
process: create one, kill the process, start a new one, and the job is
still there with the same next_run_time. One-time reminders only for
Phase 4 — recurring/conditional/snooze/escalation are a later refinement.
"""
from datetime import datetime
from pathlib import Path

from apscheduler.jobstores.sqlalchemy import SQLAlchemyJobStore
from apscheduler.schedulers.background import BackgroundScheduler
from apscheduler.triggers.date import DateTrigger

from events.bus import publish
from scheduler.notify import notify

DB_PATH = Path(__file__).resolve().parent.parent / "storage" / "scheduler.db"

# One day of grace: a reminder still fires (late, with its original time
# shown) if the process was down when it was due, rather than being
# silently dropped — see docs/ARCHITECTURE.md section 21.
MISFIRE_GRACE_SECONDS = 24 * 60 * 60


def _fire(message: str, scheduled_for: str) -> None:
    print(f"[Argus] firing reminder scheduled for {scheduled_for}: {message}")
    publish("reminder_fired", {"message": message, "scheduled_for": scheduled_for})
    notify("Argus reminder", f"{message}\n\n(scheduled for {scheduled_for})")


def build_scheduler(start: bool = True) -> BackgroundScheduler:
    """start=False builds a scheduler that can add jobs to the shared store without
    actively processing/firing them — used by the interactive CLI so it doesn't run
    a second active scheduler alongside background.py against the same job store,
    which would risk a single reminder firing twice."""
    DB_PATH.parent.mkdir(parents=True, exist_ok=True)
    jobstores = {"default": SQLAlchemyJobStore(url=f"sqlite:///{DB_PATH}")}
    scheduler = BackgroundScheduler(jobstores=jobstores)
    if start:
        scheduler.start()
    return scheduler


def schedule_reminder(scheduler: BackgroundScheduler, fire_at: datetime, message: str) -> str:
    job = scheduler.add_job(
        _fire,
        trigger=DateTrigger(run_date=fire_at),
        args=[message, fire_at.isoformat()],
        misfire_grace_time=MISFIRE_GRACE_SECONDS,
    )
    return job.id
