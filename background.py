"""Headless background runner — see docs/ARCHITECTURE.md section 21/N/X.

Runs the reminder scheduler (via api/app.py's lifespan) plus the local
dashboard/observability API on http://127.0.0.1:8765. This is the sole
active scheduler owner — main.py only adds reminder jobs, it never
processes them (see scheduler/reminders.py for why that split exists).

Phase 7's proactive monitoring loop doesn't exist yet — it would run
alongside the scheduler here too, once built.

Logs to storage/logs/background.log — found the hard way that launching this
via the Windows Startup shortcut gives it nowhere to print to (unlike running
it manually from a terminal), so a silent failure was undiagnosable. This is
why that log file exists: so "why isn't it running" has an answer next time.
"""
import logging
import sys
from pathlib import Path

import uvicorn

LOG_PATH = Path(__file__).resolve().parent / "storage" / "logs" / "background.log"

if __name__ == "__main__":
    LOG_PATH.parent.mkdir(parents=True, exist_ok=True)
    logging.basicConfig(
        level=logging.INFO,
        format="%(asctime)s %(levelname)s %(name)s: %(message)s",
        handlers=[logging.FileHandler(LOG_PATH, encoding="utf-8")],
    )
    sys.excepthook = lambda exc_type, exc, tb: logging.critical("Unhandled exception", exc_info=(exc_type, exc, tb))
    logging.info("Argus background starting")
    uvicorn.run("api.app:app", host="127.0.0.1", port=8765, log_config=None)
