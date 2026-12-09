"""Phase 1 entrypoint: interactive CLI over the agent loop.

Give it a task in plain language. It can currently read local files
(filesystem_read) and nothing else — see docs/ARCHITECTURE.md for the
roadmap of what gets added next.
"""
from agent.loop import AgentLoop
from config.settings import Settings


def check_config(settings: Settings) -> bool:
    print("Argus - config check")
    print(f"  planning: {settings.planning_provider}/{settings.planning_model} (caching={settings.prompt_caching})")
    print(f"  anthropic_api_key set: {bool(settings.anthropic_api_key)}")
    if not settings.anthropic_api_key:
        print("  -> add ANTHROPIC_API_KEY to .env before continuing")
        return False
    return True


def cli_confirm(description: str) -> bool:
    answer = input(f"\n[confirm] Argus wants to: {description}\nProceed? [y/N] ").strip().lower()
    return answer in {"y", "yes"}


def main() -> None:
    settings = Settings.load()
    if not check_config(settings):
        return

    agent = AgentLoop(settings, confirm=cli_confirm)
    print("\nArgus (Phase 1) - type a task, e.g. \"read C:\\path\\to\\file.txt and summarize it\", or 'exit'.\n")
    while True:
        try:
            goal = input("you> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if not goal or goal.lower() in {"exit", "quit"}:
            break
        result = agent.run(goal)
        print(f"\nargus [{result.status}]> {result.report}\n")


if __name__ == "__main__":
    main()
