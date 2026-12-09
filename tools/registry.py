from apscheduler.schedulers.background import BackgroundScheduler

from config.settings import Settings
from tools.coding import code_run, git_commit, git_status, terminal_execute
from tools.documents import build_documents_create
from tools.filesystem import filesystem_read, filesystem_write
from tools.memory import build_memory_tools
from tools.printer import printer_print
from tools.reminders import build_reminder_create

# Client-side tools only — web_search/web_fetch are server-side (see agent/loop.py
# SERVER_TOOLS) and never appear here since Argus never executes them itself.


def build_tools(settings: Settings, scheduler: BackgroundScheduler, db) -> dict:
    tools = [
        filesystem_read,
        filesystem_write,
        build_documents_create(settings),
        printer_print,
        build_reminder_create(scheduler),
        code_run,
        terminal_execute,
        git_status,
        git_commit,
        *build_memory_tools(db),
    ]
    return {t.name: t for t in tools}
