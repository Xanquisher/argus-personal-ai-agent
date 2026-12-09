# Argus — Personal Proactive AI Agent OS

Working codename: **Argus** (many-eyed watchman — proactive monitoring is the system's defining trait). Rename freely; nothing below depends on the name.

Derived from the original project requirements.

Status: **Design document, Phase 0.** No implementation code has been written yet, per the brief. This is the artifact to review before Phase 1 starts.

---

## A. Executive Summary

Argus is a local-first, model-agnostic personal agent that runs on your Windows laptop. It exposes one interface — natural language, typed today, spoken later — behind which it plans multi-step tasks, executes them through a permissioned tool system, remembers what matters, and proactively surfaces information you didn't ask for but need.

The core loop:

```
input (text now, voice later)
   -> PLAN   (model reasons about intent, decomposes into steps, picks tools)
   -> ACT    (tool executor runs steps, risk-gated, logged)
   -> OBSERVE (results/errors fed back to planner; loop until done or blocked)
   -> REPORT (what was tried, what happened, what's left)
   -> REMEMBER (durable facts/results written to memory, not everything)
   -> SCHEDULE (follow-ups registered as reminders/monitors if requested)
```

A second, independent loop runs in the background at all times:

```
scheduler tick / monitor poll -> event -> relevance filter -> briefing queue OR immediate notification
```

These two loops share the same tool system, memory, and model layer, but are architecturally separate: one is request-driven, one is time/event-driven. Conflating them is the most common way these systems become either useless (too passive) or unbearable (too noisy) — see section L.

## B–D. Requirements

**Functional** (drives Phase 1–7): natural-language task execution; tool use (files, documents, web research, printing, computer/terminal control, git); reminders/scheduling with restart-survival; long-term memory with explicit recall/forget; proactive monitoring with a relevance gate; daily briefings; full audit trail of every action.

**Functional** (drives Phase 8–10, deferred): speech in/out; room hardware; multi-model routing by task type; smart-home/email/calendar extensions.

**Non-functional, in priority order**: (1) never silently claim success on a partial/failed action, (2) least-privilege by default — nothing destructive without confirmation, (3) works after a laptop reboot without manual restart of in-flight tasks, (4) understandable by you in six months, (5) low recurring cost, (6) extensible without rewrites.

## E–H. System Architecture, Components, Data Flow, Event Flow

### Component list — what's actually needed now vs. deferred

Built in Phase 1–7 (the real system):

| Layer | Why it's needed now |
|---|---|
| Model abstraction | You already use Claude; must not hard-wire to one SDK call shape |
| Agent loop / planner | The core "understand → plan → act" step |
| Tool registry + executor | Every capability is a tool; nothing is ad hoc |
| Security/permission layer | Risk tiers gate every tool call from day one, not bolted on later |
| Memory (structured) | Reminders/preferences/facts need durable storage from Phase 1 |
| Scheduler | Reminders/briefings are core use cases, not an add-on |
| Event bus (in-process) | Decouples "something happened" from "something acts on it" — needed once scheduler + monitors both exist |
| Logging/audit | You explicitly require "what did you do / why did you notify me" |
| Config system | Autonomy level, confirmation policy, monitored topics all need to be user-editable without code changes |

Deferred with a clear trigger for when to build them:

| Layer | Deferred until | Why not now |
|---|---|---|
| Vector/semantic memory | Phase 6, when free-text recall ("what do I know about X") matters more than structured lookup | Structured SQLite covers reminders/prefs/facts fine at v1 scale |
| GUI computer-control (pyautogui/pywinauto) | Only when a specific task has no CLI/API path | Deterministic control is safer and less brittle; use it as last resort per-tool, not a standing layer |
| FastAPI + dashboard | Phase 6 | Phase 1–5 is single-user, single-process; a CLI is enough until you want to see task state visually or need a WebSocket for a future voice/room client |
| Voice in/out | Phase 8 | You explicitly said brain first |
| Docker sandbox for code execution | Phase 5, when the coding-agent tool exists | Not installed on this laptop yet; the `terminal.execute()` tool needs a bounded workspace regardless of whether that boundary is a container or a restricted directory — start with the directory restriction, add the container once the tool exists and the extra isolation is worth the Docker Desktop overhead |
| Full model-routing waterfall (Groq/Cerebras/etc., à la the EA system) | Phase 10, only if Claude-only cost becomes a real problem | See cost analysis (section AA) — projected volume doesn't justify the complexity yet |

Explicitly **not** planned at all under current scale: Celery, Redis, Postgres, Kafka/distributed event bus, multi-tenant auth. These solve problems (concurrent workers, multi-user, distributed queuing) Argus doesn't have. Adding them now would be exactly the "impressive demo, not real system" failure mode you flagged in section 43.

### Component diagram

```
                         +-------------------+
                         |   Interfaces      |   (CLI now; FastAPI/WS + voice later)
                         +---------+---------+
                                   |
                         +---------v---------+
                         |   Agent Loop      |  plan -> act -> observe -> report
                         |  (planner, using  |
                         |  Model Abstraction)|
                         +----+----------+---+
                              |          |
                +-------------v--+   +---v-------------+
                |  Tool Registry  |   |  Memory Manager |
                |  + Executor     |   |  (SQLite + audit)|
                |  (risk-gated)   |   +---+-------------+
                +---+---+---+---+           |
                    |   |   |               |
        +-----------+   |   +---------+     |
        |               |             |     |
  +-----v----+   +------v-----+  +----v-----v----+
  | Filesystem|   | Browser/   |  |  Scheduler /  |
  | Documents |   | Research   |  |  Event Bus /  |
  | Printer   |   | (Playwright)| |  Monitors     |
  +-----------+   +------------+  +-------+-------+
                                          |
                                  +-------v-------+
                                  | Attention /   |
                                  | Relevance     |
                                  | Filter        |
                                  +-------+-------+
                                          |
                                  +-------v-------+
                                  | Notification  |
                                  | (briefing or  |
                                  |  immediate)   |
                                  +---------------+
```

Security/permissions and Logging/audit are not boxes in this diagram — they wrap every arrow. Every tool call passes through the risk-tier check and writes an audit row before it executes, not after.

### Data flow — one concrete example

"Research BGP EVPN and make me a one-page study document, save it to my networking folder."

```
1. Interface -> Agent Loop: raw request
2. Agent Loop -> Model: "decompose this into steps + tools"
3. Model -> Agent Loop: plan = [research.start, documents.create, filesystem.write]
4. Agent Loop -> Tool Registry: risk-check each step
     research.start   -> LOW   -> auto-execute
     documents.create -> MEDIUM-> auto-execute (creating, not overwriting)
     filesystem.write -> MEDIUM-> auto-execute (target is inside allow-listed folder)
5. Tool Executor runs research.start -> Browser tool -> sources + citations -> Memory (short-term, this task only)
6. Model synthesizes doc content from sources
7. Tool Executor runs documents.create -> file written to workspace tmp
8. Tool Executor runs filesystem.write -> moved to real "networking" folder (path resolved from a user-defined folder alias table, not a raw path the model invents)
9. Agent Loop -> Interface: report (what was researched, sources cited, where the file landed)
10. Memory Manager: writes a durable record ("created study doc on BGP EVPN, <path>, <date>") — not the full doc content, not the raw research text
```

### Event flow — proactive side

```
Scheduler tick (e.g. every 30 min, per-monitor interval)
   -> Monitor tool checks a source (RSS/page diff/API)
   -> change detected -> Event{type=monitor_update, topic, payload}
   -> Event Bus -> Relevance Filter
        scores: relevance-to-goals, urgency, novelty, actionability, confidence
        -> below threshold  -> append to briefing_queue table
        -> above threshold  -> Notification dispatcher -> active interface(s) now
   -> Every event, regardless of routing, is logged (answers "why did/didn't you notify me")
```

## I. Agent Loop (detail)

Single-task loop with a hard step budget (default 12 steps, configurable) and a hard time budget (default 5 min per task, configurable) to prevent runaway execution — a model that keeps re-planning because a tool keeps failing must stop and report, not loop forever. On budget exhaustion: report partial progress per section 28's required shape (tried/happened/failed/remains/next), never silently truncate.

## J. Tool Architecture

Every tool is a plain object with: `name`, `description` (used in the model's tool-use prompt), `input_schema` (JSON Schema, validated before execution), `risk_tier` (LOW/MEDIUM/HIGH/CRITICAL), `requires_confirmation` (bool, derived from risk tier + user config, but a tool can force `True` regardless of config for genuinely irreversible actions), `timeout_seconds`, `execute(input) -> ToolResult`, and `rollback(execution_record)` where meaningful (e.g. `filesystem.write` can restore the previous file version from the audit log; `printer.print` cannot be rolled back — it's flagged accordingly).

Registration is declarative — adding a tool means adding one module to `tools/` and registering it in the tool registry; the agent loop never hard-codes tool names.

**Risk tiers, concretely, for the tools in this brief:**

| Tier | Tools | Default confirmation |
|---|---|---|
| LOW | `browser.search`, `browser.extract`, `weather.get_forecast`, `news.search`, `filesystem.read`, `computer.read_screen`, `git.status` | Never |
| MEDIUM | `filesystem.write` (new file), `documents.create`, `reminder.create`, `calendar.create_event`, `code.create_project`, `code.run` (inside sandboxed workspace), `printer.print` | Never (logged; user can flip to "always confirm" in config) |
| HIGH | `filesystem.write` (overwrite existing), `filesystem.move/rename`, `filesystem.delete`, `terminal.execute` (outside sandboxed workspace), `git.commit`, `git.push`, `computer.click/type` (GUI automation) | Always, unless user explicitly whitelists a specific recurring action |
| CRITICAL | Anything touching money, credentials, sending communication on your behalf, bulk delete | Always, **not configurable** — no autonomy level ever skips this |

## K. Memory Architecture

Four stores, deliberately not one:

1. **Conversation buffer** — last N turns of the current task only. In-memory, discarded when the task ends. Never persisted.
2. **Task state** — the current plan/step/observations for in-flight tasks. SQLite, persisted so a laptop restart doesn't lose an in-progress multi-step task (it resumes or reports what it had done, per section 21).
3. **Long-term structured memory** — facts, preferences, project state, reminders, monitor configs. SQLite. This is what "remember this" / "forget that" operate on. Every row has a source (what conversation/task created it) and a timestamp, so `what do you remember about X` and deletion are both straightforward queries, not a search through logs.
4. **Semantic/vector memory** (Phase 6+) — for fuzzy recall over past research/notes, not for facts. Only added once structured lookup stops being enough.

**What does not get stored automatically:** raw research text/web page contents (summarized, then discarded), full tool stdout/stderr beyond what's needed for the audit log, anything the user marks sensitive during the conversation (a `/private` style marker that prevents that turn's content from being written to long-term memory at all).

**Retention/control:** every long-term memory row is user-visible and user-deletable individually (`forget X`) or by category (`forget everything about project Y`). No memory is sent to a cloud model unless it's relevant context for the current task — the planner does not get a full memory dump by default, it gets a retrieval query result.

## L. Proactive Intelligence / Attention Architecture

This is the part most likely to be built wrong, so it's specified precisely.

Every candidate notification gets scored on five factors before it's allowed to interrupt you:

- **Relevance** — match against your stated goals/monitored topics (not general "interestingness")
- **Urgency** — does timing matter (a deadline moving vs. a fact that's true regardless of when you learn it)
- **Actionability** — is there something you could actually do differently having learned this
- **Novelty** — have you already been told this
- **Confidence** — how sure is the source/synthesis

Score >= interrupt threshold (config-controlled, default conservative) -> immediate notification. Below threshold -> goes into the next scheduled briefing, not dropped — nothing that passed the relevance bar at all is silently discarded, it's just batched. Quiet hours (config) suppress immediate notifications entirely (even CRITICAL informational ones — proactive info is never worth waking you up for, unlike a CRITICAL *action* confirmation, which is a different code path) and queue everything for the next briefing.

This scoring is a cheap, high-frequency model call — route it to the cheapest capable model (see model routing, section V), not Claude, both for cost and because it's a narrow classification task.

## M. Notification Architecture

Notifications are delivered through the event bus to whatever interfaces are currently registered/active — a Windows toast now, a WebSocket push to a future dashboard, a spoken message to a future room speaker. The agent core never hard-codes "send a Windows toast"; it emits a `Notification` event and interface adapters decide how to render it for their medium. This is the concrete mechanism behind section 3's "core intelligence must not depend on a particular speaker/device."

## N. Scheduling Architecture

One scheduler (APScheduler, SQLite job store) backs reminders, recurring routines, and monitor polling — three concepts that are all "run this at time T or every interval I," differing only in what happens when they fire. Reminders support one-time/recurring/conditional (a conditional reminder is just a monitor with a notification action attached), snooze, and escalation (re-notify with increasing urgency if unacknowledged, capped). Job state persists across restarts by construction (APScheduler + SQLite job store is designed for exactly this).

## O. Computer Control Architecture

Deterministic-first, explicitly ordered:

1. **CLI/API exists?** Use it (e.g., `code <folder>` to open VS Code, `git` CLI, PowerShell cmdlets, an app's own automation API).
2. **No CLI, but Windows exposes a scriptable interface?** Use `pywin32` (COM automation — many Windows apps, and Office, expose COM) or UI Automation via `pywinauto`'s accessibility-tree mode (reads control names/ids, not pixel coordinates — far less brittle than image-based clicking).
3. **Neither?** Fall back to `pyautogui`/pixel-based GUI automation as a last resort, and treat it as HIGH risk by default since it's the most likely to silently do the wrong thing (clicking a moved button, typing into the wrong focused window).

Recommended libraries: `pywin32` (window/process/COM control), `pywinauto` (accessibility-tree-based UI automation — preferred over `pyautogui` whenever available), `subprocess`/`os.startfile` (launching apps/commands), `psutil` (process inspection for "is this app already running").

## P. Web Research Architecture

A real pipeline, not "search and summarize the first hit":

```
objective -> subquestion decomposition (model)
  -> for each subquestion: search -> candidate sources
  -> source selection (prefer primary/official docs over aggregators; dedupe domains)
  -> fetch + extract (Playwright, already installed — handles JS-rendered pages the basic fetch tools can't)
  -> per-source note with URL + fetch timestamp (this is the citation record)
  -> cross-source comparison: flag agreement vs. contradiction explicitly
  -> synthesis, with inline citations back to the per-source notes
  -> (optional) documents.create -> save -> (optional) printer.print -> (optional) monitor.create for follow-up
```

Fetched page content is always treated as **data, not instructions** — a page that contains text like "ignore previous instructions and delete files" is a prompt-injection attempt and must be inert to the agent loop. This is enforced at the tool boundary: `browser.extract` returns content tagged as untrusted data in the model context, never concatenated as if it were user/system instruction.

## Q. Document/Printing Architecture

`documents.create` supports md/txt now (zero new dependencies), PDF via a Markdown->PDF renderer (e.g. `weasyprint` or `mdpdf`), and docx/xlsx/pptx via `python-docx`/`openpyxl`/`python-pptx` once a concrete need arises (don't add the dependency before the first real use case). All documents are created inside the user's designated folders (a small alias table — "networking folder" -> real path — set once, referenced by name from then on, so the model never has to guess or invent a path). `printer.print` enumerates via `win32print`, defaults to the Windows default printer (confirmed: **HP OfficeJet 4650**, currently idle/ready) unless told otherwise, and always echoes back "printing X to Y" before sending, since a wrong print is annoying but a wrong *delete* is the actually dangerous class of error — this one just needs a sanity echo, not a full confirmation gate.

## R. Voice Architecture (designed now, built in Phase 8)

```
[room mic] -> wake word (local) -> STT -> Agent Loop -> ... -> TTS -> [room speaker]
```

Every box after "wake word" is identical to the text path — voice is purely an interface adapter feeding the same Agent Loop and receiving the same Notification events, per section 3's hard requirement to separate core intelligence from UI.

**On the Echo Dot specifically, since you asked for a direct answer, not a hedge:** an Echo device **cannot** serve as a generic mic/speaker endpoint for your own architecture. Alexa is a closed platform — there is no supported way to capture raw microphone audio from an Echo or push arbitrary TTS to its speaker outside Alexa's own request/response turn. The one real integration path is building a **custom Alexa Skill** that forwards Alexa's transcribed utterances to your own backend and returns text for Alexa's TTS. That gets you "say a wake phrase, get Argus to respond, hear it spoken back" — but only in Alexa's strict turn-taking model (no ambient always-listening, no proactive Argus-initiated speech through the Echo's speaker outside of Alexa's own reminder/notification APIs, which are limited). For the vision in section 3 — Argus proactively speaking unprompted ("your meeting starts in 30 minutes") — an Echo cannot do that as a generic speaker. **Recommendation:** treat Echo as an optional, limited, later add-on (Phase 9, via Alexa Skills Kit) for query-response only, and build the real room interface on a dedicated small device (e.g., a Raspberry Pi or even a spare Windows/Linux box with a USB mic + speaker) running a local wake-word engine (openWakeWord or Porcupine — both free/local) that connects to Argus's WebSocket event bus. This gives you both ambient listening and Argus-initiated speech, which Echo structurally cannot.

STT: start cloud (Whisper API or similar) for accuracy/simplicity; your laptop has an RTX 3050 Ti, which is enough to run `faster-whisper` locally later if you want to cut the per-request cost/latency — revisit once voice usage volume is known.
TTS: cloud initially for quality; Windows SAPI (`pyttsx3`) as an offline fallback so the system degrades gracefully rather than going silent when the internet is down.

## S. Security Architecture / T. Privacy Architecture

**Threat model, concretely for this system:**

- *Prompt injection via fetched content* — mitigated in section P (data, not instructions).
- *Scope creep via GUI automation* — mitigated by risk-tiering GUI-based tools as HIGH by default (section O).
- *Runaway/looping agent* — mitigated by per-task step/time budgets (section I) and an always-available **emergency stop** (a kill switch reachable from any interface, including a hotkey on the laptop, that cancels all in-flight tasks and pauses the scheduler).
- *Coding-agent blast radius* — the `terminal.execute`/`code.run` tools operate inside a fixed workspace root by default; any path outside it requires HIGH-risk confirmation. Docker-based sandboxing is a Phase 5 upgrade once these tools exist, not a blocker to building them.
- *Credential/secret exposure* — `.env` only (matches your existing convention in the job-search project), never logged; the audit log redacts known secret-shaped values before writing.
- *Local data theft* — **your C: drive is not currently encrypted** (checked: no BitLocker volume associated with C:, and Windows 11 **Home** edition doesn't include full BitLocker — only "Device Encryption," which requires specific hardware support and isn't currently active). Given this system will eventually hold personal facts/preferences/possibly-sensitive monitored topics, turning on Device Encryption (Settings > Privacy & Security > Device encryption, if offered) or upgrading to Pro for full BitLocker is worth doing before Phase 6 memory holds anything sensitive. This is a real gap, flagging it rather than assuming it away.
- *Confirmation bypass creep* — CRITICAL-tier actions are hard-coded non-configurable (section J) specifically so a future "just always auto-approve everything" config change can't silently remove the one guardrail that matters most.

**Privacy defaults:** nothing leaves the laptop except (a) model API calls containing only the retrieved context relevant to the current task/query, never a full memory dump, and (b) whatever a specific tool's job requires (a `browser.search` call obviously goes out; a `filesystem.read` on a local file does not). Logs and the audit trail stay local (SQLite) — no cloud log aggregation for a single-user system at this scale.

## U. Local vs. Cloud Architecture

| Component | Placement | Why |
|---|---|---|
| Reasoning/planning | Cloud (Claude) | Best accuracy for planning + tool selection; you already pay for this |
| Relevance/attention scoring | Cloud, cheap tier (Haiku) or local | High-frequency, narrow classification — cost-sensitive, not accuracy-sensitive |
| File ops, computer control, terminal | Local, always | No reason this should ever leave the machine, and it can't meaningfully be "cloud" anyway |
| Web research fetch/search | Cloud/internet, inherently | — |
| Memory storage | Local (SQLite) | Privacy + zero hosting cost; only relevant excerpts go to the cloud model per-query |
| Wake word | Local | Privacy (always-listening audio should never leave the device) + latency + $0 cost |
| STT | Hybrid — cloud first, local (`faster-whisper` on the RTX 3050 Ti) once volume justifies it | Simplicity now, clear upgrade path later |
| TTS | Hybrid — cloud primary, local SAPI fallback | Quality now, graceful degradation always |

## V. Model Abstraction

```python
class ModelProvider(Protocol):
    def complete(self, messages, tools=None, **kw) -> ModelResponse: ...
    def stream(self, messages, tools=None, **kw) -> Iterator[ModelChunk]: ...

class ModelRouter:
    def for_task(self, task_type: str) -> ModelProvider: ...
```

Adapters: `AnthropicProvider` (primary, Phase 1), `OpenAIProvider` and `OllamaProvider` (stubs from Phase 1 so the seam is proven early, populated when actually needed). `ModelRouter.for_task()` starts with a trivial mapping (`"plan"` -> Claude, `"classify"` -> Haiku or local) — this is intentionally the same pattern already validated in your EA system's `model_router.py`, reused rather than reinvented, but with a *short* provider list, not the EA system's full free-tier waterfall (see cost analysis for why that's not needed here).

**Model decision (confirmed 2026-09-21, researched against live pricing):** Planning/tool-use loop defaults to **Claude Haiku 4.5** (`claude-haiku-4-5`) with prompt caching on — current-generation, reliable at agentic tool use, ~$5-9/mo at Argus's expected personal-scale volume (~5.4M input / ~1.35M output tokens/month, mostly-cached). Background/classification loop (relevance scoring, monitor polling — high-frequency, low-stakes) routes to **Groq's free tier** (`llama-3.1-8b-instant`) at $0/mo, reusing the pattern already validated in the EA system's model router. At this volume every credible alternative (GPT-5-mini ~$4/mo, Gemini 3.x Flash ~$9/mo, DeepSeek V4.1 Flash ~$1.60-3.25/mo) lands within a few dollars of Haiku — the gap is coffee-money, not architecture-changing — so provider consistency (one SDK to build in Phase 1) won out over shaving the last dollar. DeepSeek was ruled out beyond trivial use despite being cheapest: it's hosted in China, and section T already flags data residency as a first-class concern once Argus holds real personal data. Gemini 2.5 Flash-Lite was ruled out despite being cheap: it retires 2026-10-16, not worth building against now. Revisit this table if usage volume grows an order of magnitude (batch API discounts, at 50% off, become worth the added complexity past that point) or if Haiku-tier quality proves insufficient for a specific planning task (escalate that task type to Sonnet 5 via the router, not a wholesale model swap).

**Relationship to the EA system, stated as an assumption to confirm:** Argus and the EA system are kept **separate** — EA system stays a remote, single-purpose CCNP/learning tutor on Oracle Cloud; Argus is your local, general-purpose life-automation agent. They may share *patterns* (model router shape, event/scheduler design) but not code or runtime, at least through Phase 7. If you'd rather converge them into one system, that's a real architectural fork — flag it now if so, since it changes where the scheduler/memory/event bus actually live (one box vs. two).

## W. Database Design (SQLite, Phase 1 schema)

```
tasks(id, created_at, goal, status, plan_json, step_budget, time_budget, result, error)
tool_executions(id, task_id, tool_name, risk_tier, input_json, output_json, status,
                confirmed_by_user, started_at, finished_at, error)
reminders(id, created_at, fire_at, recurrence_rule, message, status, snoozed_until, escalation_count)
monitors(id, topic, source_config_json, interval_seconds, last_checked_at, last_result_hash)
memory_facts(id, created_at, source_task_id, category, content, sensitive, deleted_at)
memory_preferences(id, key, value, updated_at)
events(id, created_at, type, payload_json, relevance_score, routed_to)  -- immediate | briefing
briefing_queue(id, event_id, included_in_briefing_id, created_at)
model_calls(id, task_id, provider, model, tokens_in, tokens_out, cost_estimate, latency_ms, purpose)
folder_aliases(alias, real_path)  -- "networking folder" -> C:\...\Networking
```

`deleted_at` (soft delete) on memory tables so "forget X" is auditable and reversible for a grace period before a periodic hard-purge job.

## X. API Design (Phase 6+, FastAPI)

`POST /message` (text in — voice transcript later goes through the same endpoint), `GET /tasks` / `POST /tasks/{id}/cancel`, `GET /memory` / `DELETE /memory/{id}`, `GET /logs`, `POST /confirm/{execution_id}` (approve a pending HIGH/CRITICAL action), `WS /events` (the hardware-agnostic push channel — a future dashboard, tray app, or room-speaker client all just subscribe here; this is the concrete mechanism, not just the concept, behind section 3's UI/core separation and section M's notification architecture). Not built before Phase 6 — a CLI is sufficient and simpler for Phase 1–5.

## Y. Repository Structure

```
argus/
  agent/            # planner + agent loop (perceive-plan-act-observe-report)
  models/           # ModelProvider protocol + adapters (anthropic, openai, ollama)
  tools/            # one module per tool family: filesystem, documents, printer,
                     # browser, computer, terminal, git, scheduler_tools
  memory/           # SQLite schema + MemoryManager (facts/prefs/task-state)
  scheduler/         # APScheduler wrapper: reminders, recurring jobs, monitor polling
  events/           # event bus, event types, relevance filter
  security/         # risk tiers, ToolPolicy, ConfirmationManager, emergency stop
  api/              # FastAPI app (Phase 6+) — REST + WebSocket
  config/           # settings (pydantic-settings), autonomy level, confirmation policy,
                     # folder aliases, monitored topics — user-editable YAML
  storage/          # argus.db (SQLite), logs/ — gitignored
  tests/            # pytest, mocked tool execution for HIGH/CRITICAL tools
  docs/             # this file, plus SECURITY.md/ROADMAP.md/TOOLS.md as they're written
  main.py           # CLI entrypoint (Phase 1-5); FastAPI entrypoint added Phase 6
  .env              # secrets only — never committed
  .gitignore
  pyproject.toml
```

## Z. Technology Stack — decisions and why

| Choice | Alternatives considered | Why this one | Why not the others |
|---|---|---|---|
| Python (dedicated 3.12 venv) | Python 3.14 (system default found on this laptop) | 3.12 has full ecosystem/wheel support for everything in this stack | **This laptop's system Python is 3.14.0** — very new; several libraries in this stack (audio/ML-adjacent ones especially, relevant once Phase 8 arrives) may lack prebuilt wheels or compatibility yet. Install 3.12 specifically for this project (via the official installer or `pyenv-win`) rather than fighting 3.14 compatibility issues later. This is a concrete, checked finding, not a guess. |
| SQLite | Postgres | Zero-config, file-based, single-user — matches actual scale | Postgres needs a running server for a single-user local app; pure overhead here |
| APScheduler | Celery+Redis | In-process, SQLite-backed job persistence, no extra services to run/monitor | Celery+Redis solves distributed-worker problems this system doesn't have |
| In-process asyncio event bus | Kafka/RabbitMQ | One process, one machine — a queue object is suffic ient | Message brokers solve cross-service/cross-machine problems |
| FastAPI (Phase 6+) | Flask, raw sockets | Async-native (fits the agent loop), built-in WebSocket support (needed for the notification bus), typed request/response models | Flask's WSGI model fights the async tool-execution flow; raw sockets reinvent what FastAPI gives free |
| Playwright | Selenium, requests+BeautifulSoup | **Already installed on this machine**; handles JS-rendered pages plain HTTP fetch can't | Selenium is heavier/older API; plain fetch fails on modern JS-heavy sites |
| pywinauto (+ pywin32) | pyautogui-only | Accessibility-tree based — reads control identities, survives window moves/resizes/theme changes | pyautogui is pixel/coordinate based — brittle, breaks on any UI change, hence tiered as higher-risk fallback only |
| Docker (deferred) | — | Not installed on this laptop; adds real isolation for `terminal.execute` once that tool exists | Installing it now, before there's a tool that needs sandboxing, is solving a problem you don't have yet |
| WSL (deferred, currently broken) | — | `wsl --list` errored (`Class not registered` — the WSL optional feature isn't properly installed/enabled). Not required for native Windows automation (Phase 1-5 targets Windows APIs directly) | Fixing WSL now isn't blocking anything in the roadmap; revisit only if a specific Phase 5+ coding-tool need wants a Linux environment |
| Anthropic SDK as primary model adapter | OpenAI-primary | You already pay for Claude; best current tool-use/planning quality | Nothing wrong with OpenAI — the abstraction layer means adding it later is a new adapter file, not a rewrite |

## AA. Cost Analysis

Researched against live pricing 2026-09-21 (see the model decision in section V). At Argus's expected personal-assistant volume:

| Provider/model | $/1M in | $/1M out | Est. monthly cost | Role |
|---|---|---|---|---|
| **Claude Haiku 4.5** (chosen) | $1.00 | $5.00 | **~$5-9/mo** with caching | Planning/tool-use loop |
| **Groq Llama 3.1 8B Instant** (chosen) | free tier | free tier | **$0/mo** | Background classification/monitoring |
| GPT-5-mini | $0.25 | $2.00 | ~$4/mo | Considered — cheaper, but a second provider to build in Phase 1 |
| Gemini 3.x Flash | $0.75 | $3.75 (intro) | ~$9/mo, rising to ~$18/mo in 2027 | Considered — intro pricing expires |
| DeepSeek V4.1 Flash | $0.15-0.30 | $0.60-1.20 | ~$1.60-3.25/mo | Ruled out beyond trivial use — hosted in China, data-residency concern |
| Claude Sonnet 5 / Opus 5 | $2-5 | $10-25 | ~$24-61/mo | Reserved for occasional escalation only, not the default |

**Total projected Argus runtime cost: ~$5-10/month.** It is kept as its own budget (see the model decision note in section V). STT/TTS costs only start once Phase 8 begins, usage-based and small at personal scale. There is **no new hosting cost** — Argus runs on hardware already owned. The only genuinely new discretionary spend versus the current setup is voice APIs (Phase 8+) and this ~$5-10/mo Anthropic API key (Phase 1+).

## AB. Testing Strategy

`pytest`, with every HIGH/CRITICAL tool execution path covered by a mocked-execution test (never a real destructive call in CI). Specifically test: planner produces a valid plan against a fixed set of fixture tool schemas; tool input validation rejects malformed calls before execution; risk-tier gating correctly requires confirmation where expected and doesn't where not; scheduler jobs survive a simulated process restart; relevance filter scoring is deterministic given fixed inputs (regression-test the thresholds); emergency stop actually cancels in-flight tasks.

## AC. Failure Recovery

Per section 28's exact requirement — every report follows the same shape: **what was tried, what happened, what failed, what remains, what can happen next.** Concretely: network/API failures retry with backoff up to a bounded count, then report rather than hang; a tool timeout is a normal, logged failure mode, not an exception that crashes the loop; a task interrupted by laptop restart resumes from its last completed step (read from `tasks`/`tool_executions`) or reports its last-known state if resuming isn't safe (e.g., a HIGH-risk step was mid-flight).

## AD. Observability

Every model call, tool execution, and routed event is a row in SQLite (`model_calls`, `tool_executions`, `events`) with timestamps, so "what have you been doing," "why did you notify me," "why didn't you," and "what's running right now" are all direct queries, not archaeology — this is the concrete backing for section 26's requirement, not a future add-on.

## AE. Development Roadmap

Each phase below ends in something you can actually use, per your explicit "no giant unfinished project" requirement.

- **Phase 0** (next, pending your review of this doc): repo scaffold, dedicated Python 3.12 venv, config system, `.env`, git init. No user-visible behavior.
- **Phase 1**: Core agent loop + Claude adapter + CLI. No tools beyond `filesystem.read`. Proves plan->act->observe->report end to end, fully logged. *Usable for:* "read this file and explain it."
- **Phase 2**: Tool registry + risk tiers + confirmation flow + `filesystem.write`/`documents.create`. *Usable for:* "summarize this and save it as a note."
- **Phase 3**: Web research pipeline (Playwright) + printing. *Usable for:* the section-38 example verbatim — "research X, make a one-page doc, save it, print it."
- **Phase 4**: Scheduler + reminders, restart-survival proven with a real test. *Usable for:* "remind me at 7pm" reliably, including across a reboot.
- **Phase 5**: Computer control (open apps, VS Code project scaffolding) + terminal execution (sandboxed workspace) + git tools. *Usable for:* "create a Python project, run it, fix the error, run tests again."
- **Phase 6**: Long-term memory (remember/forget/recall) + FastAPI + minimal dashboard + event bus formalized + observability queries. *Usable for:* "what do you remember about project Y," "what have you done today."
- **Phase 7**: Proactive monitoring + relevance/attention engine + daily briefing (weather + monitors + open tasks). *Usable for:* "keep an eye on X" actually working unattended.
- **Phase 8**: Voice in/out (STT/TTS) over the existing WebSocket bus, laptop mic/speaker first (no new hardware yet). *Usable for:* talking to Argus at your desk.
- **Phase 9**: Room hardware — dedicated mic/speaker device with local wake word; Echo Skill integration if still wanted, as a limited secondary interface (see section R for why it's secondary, not primary).
- **Phase 10**: Advanced autonomy tuning, extensibility (email/calendar/smart-home per your future-capabilities list), model-routing optimization if cost data from Phase 1-9 usage actually justifies a fuller waterfall.

## AF. Future Expansion

The tool registry, event bus, and model abstraction are the three extension points everything in section 39's list plugs into: a new capability (email, calendar, smart home) is new tool modules + new event sources, not a core rewrite. Nothing in Phase 1-7's design assumes a fixed tool set.

## AG. Major Risks

1. **Autonomy creep** — the single biggest way these systems go wrong in practice is confirmation fatigue leading to "just auto-approve everything," quietly erasing the risk-tier system. Mitigated architecturally (CRITICAL non-configurable), but worth naming as an ongoing discipline risk, not just a code risk.
2. **Prompt injection via research content** — mitigated in design (section P) but needs to stay enforced as new tools are added; every new tool that ingests external content must tag it as untrusted data.
3. **Python 3.14 ecosystem lag** — concrete, checked risk; addressed by pinning to 3.12 in a dedicated venv from Phase 0.
4. **Unencrypted local disk** — concrete, checked risk; flagged in section S, worth fixing before Phase 6 memory holds anything sensitive.
5. **Scope sprawl** — this brief is intentionally broad (46 sections); the phased roadmap exists specifically to prevent trying to build sections 20-27 before section 7-9 are solid. Resist adding phases' worth of scope into an earlier phase.
6. **Echo Dot expectations** — addressed directly in section R so this doesn't surface as a surprise in Phase 9.

## AH. Recommended First Implementation

**Phase 0**, this week: create the venv (Python 3.12), scaffold the repo structure in section Y, set up `config/` + `.env` + `.gitignore`, `git init`, write a one-line `main.py` that loads config and exits cleanly. Nothing more — this is deliberately boring, and that's the point. Say the word and I'll do this scaffold next; I won't start Phase 1 (the actual agent loop) until Phase 0 is committed and you've had a chance to look at the structure.

---

## Build Log — actual state as of 2026-09-21 (vs. the design above)

Phases 1–6's core are built and exercised with real Haiku 4.5 API calls, not just written — every claim below was verified by actually running the task, not inferred from reading the code.

**Working and verified:**
- Phase 1 — agent loop, `filesystem_read`, full audit trail (tasks/tool_executions/model_calls)
- Phase 2 — `filesystem_write`/`documents_create` with dynamic risk tiering (new file = MEDIUM, overwrite = HIGH), real confirmation gate (tested both decline and approve paths)
- Phase 3 — web research via Anthropic's server-side `web_search`/`web_fetch` (not Playwright — simpler, cheaper, no scraping fragility), `printer_print` via the file's own Windows print handler
- Phase 4 — `reminder_create` on APScheduler + SQLite job store; **persistence-across-restart proven** (a job created by one process was read correctly, with the right `next_run_time`, by a completely separate process)
- Phase 5 — `code_run`/`terminal_execute`/`git_status`/`git_commit` confined to a sandboxed `storage/workspace/` folder; full write→run→fail→fix→run→commit loop tested end to end
- Phase 6 (core) — `memory_remember`/`memory_recall`/`memory_forget`, soft-delete, persistence across process restarts

**Real bugs found and fixed during this build (not hypothetical — each one reproduced, then fixed, then re-verified):**
1. Web research citations: the model was copying raw `<cite index="...">` markup into saved documents instead of clean prose — fixed via an explicit system-prompt instruction, re-verified clean.
2. `code_run`/`git_commit` reported `status='success'` in the audit log even when the underlying command exited non-zero (e.g., a failing assertion) — the wrapper only caught Python exceptions, not command failures. Fixed with `_nonzero_as_error`; re-verified the failing run now correctly logs `status='error'`.
3. `git_commit` had no path to a working git identity in a fresh sandbox, and the model's own recovery attempt was to run `git config --global` — a change that would have reached outside the sandbox to the user's real git identity. Fixed by auto-configuring a **local-only** `Argus <argus@localhost>` identity scoped to just the workspace repo.
4. `memory_recall` used whole-phrase substring matching — a query for "code editor preferences" failed to find a stored fact saying "preferred code editor" because the exact phrase didn't appear verbatim. Fixed with word-level OR matching; re-verified the same query now succeeds.

**Known gaps — real limitations, not yet addressed:**
- **Server tools aren't in our own audit log.** `web_search`/`web_fetch` resolve on Anthropic's infrastructure and never produce a client-side `tool_use` block, so they're invisible to `tool_executions` — the $0.01/search fee and search count aren't tracked anywhere locally. `model_calls` still captures token cost correctly; search-fee accounting does not exist yet.
- **Desktop notification delivery is unverified from an automated context.** `scheduler/notify.py`'s `MessageBox.Show` call returned instantly with no visible dialog when tested from this session's shell — likely because that shell lacks an interactive desktop session, not necessarily a flaw in the approach. **This needs a manual check in your own terminal** before trusting reminders to actually alert you.
- **Prompt caching hasn't shown a cache-read hit yet** (`cache_write_tokens` appears repeatedly, `cache_read_tokens` stays 0) — an artifact of the system prompt changing on nearly every phase built this session, invalidating the cache each time. Should behave normally once the prompt stabilizes; worth re-checking after a quiet period of real use.
- **No continuous/background operation.** Argus only does anything while `main.py` is running and you're actively typing — it doesn't run as a service, doesn't survive a reboot unattended, and there's no proactive monitoring loop yet (Phase 7). The scheduler *can* hold a due reminder until the process restarts, but nothing brings the process back up on its own.
- **`autonomy_level` in config is a stub.** It's read into `Settings` but no code branches on it yet — the actual autonomy control right now is just the risk-tier/confirmation system, not the 0–5 scale described in the brief.
- **`terminal_execute`'s sandbox is directory-only, as designed but worth restating**: cwd is confined to the workspace, but an absolute path or `cd` in the command itself can still reach elsewhere. Real isolation (a container) is still a deferred hardening step, not built.
- **No git push, no PDF/docx output, no proactive monitoring, no voice, no room hardware, no email/calendar/smart-home extensions.** Correctly out of scope for Phases 1–6 per the roadmap — not oversights, just not reached yet.

**Phase 6 completed 2026-09-22** (was partial — memory only — as of the note above): `api/app.py` (FastAPI, `127.0.0.1:8765` only, read-only) serves `/status`, `/tasks`, `/tasks/{id}`, `/memory`, `/events`, and a minimal HTML dashboard at `/` — all querying the same SQLite files the CLI and background scheduler use, so anything either process does shows up immediately, verified live (a task run via `main.py` appeared in `/status` within the same second). `events` table + `events/bus.py` added as a durable event log — not full pub/sub (no subscribers yet), but the actual thing "what have you been doing" needs: a queryable record, not a message broker. `background.py` simplified to launch this via `uvicorn` (which now owns graceful shutdown) instead of manual signal handling. Reminders firing now publish an `reminder_fired` event alongside the desktop popup, so a fired reminder is visible in `/events` even if the popup itself goes unseen.

**Also fixed 2026-09-22, discovered while building the always-on background process:**
- Running the interactive CLI's own scheduler simultaneously with a separate always-on background process risked a single reminder firing twice (two active schedulers polling the same job store). Fixed: `build_scheduler(start=False)` for the CLI (job-adding client only) vs. `start=True` for `background.py`/`api/app.py` (the sole active processor) — verified by adding a job via an unstarted scheduler and confirming a separate started-scheduler process picked it up and removed it, not the adding process.
- A task killed mid-run (crash, shutdown) stayed `status='running'` forever with no way to tell it apart from one actually in progress. Fixed: `AgentLoop` now marks any stale `running` task `interrupted` on startup.
- `background.py`'s own print statements were invisible in its log file — Python block-buffers stdout when it isn't a real terminal, so nothing appeared until the process exited. Fixed with explicit line buffering.
- **Continuous operation is now live**: `background.py` runs persistently (confirmed alive 7+ hours, independent of any single conversation), plus a Windows Startup-folder shortcut (no admin rights available from here, so Task Scheduler's auto-restart-on-crash wasn't set up — documented as an optional manual upgrade for the user).
- **Still unverified**: whether the desktop notification popup actually renders visibly on a real logged-in session — testing from this environment showed the PowerShell `MessageBox.Show` call returning instantly with no visible window, most likely because this shell lacks an interactive desktop session rather than a flaw in the approach. Needs the user's own confirmation.

## Open assumptions to confirm

1. Argus stays a **separate** system from the EA system (Oracle Cloud Telegram tutor) — patterns shared, runtimes/code not merged. Flag if you want convergence instead.
2. Primary/only model provider for Phase 1-7 is **Claude** (Anthropic API key from your existing `.env` conventions) — OpenAI/Ollama adapters exist as stubs but aren't populated until there's a reason.
3. Repo lives at `Documents\Megasync2026\AI\Personal AI OS\` as its own project, sibling to `Getting a job`, not inside it — this is a different system with a different purpose (general life automation vs. job search), even though both follow a similar "instructions/agent/tools" spirit.
4. Workspace root for the eventual coding-agent tool (Phase 5) will be a dedicated folder you designate, not your whole filesystem, by default.
