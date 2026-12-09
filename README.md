# Argus: a Personal Assistant Agent (design and early code)

Argus is a plan, and the start of the code, for a personal assistant program that runs on your own computer. You give it a task in plain language, it decides the steps, does them using a set of tools, tells you what happened, and can also watch things in the background and remind you.

> **Status: early stage.** The design is written in detail. The code is a first scaffold, not a finished product. Treat it as a starting point and a design reference.

## Table of contents

1. [Overview](#1-overview)
2. [What you will learn](#2-what-you-will-learn)
3. [How it is designed](#3-how-it-is-designed)
4. [Prerequisites](#4-prerequisites)
5. [Quick start](#5-quick-start)
6. [Project layout](#6-project-layout)
7. [Key terms in plain words](#7-key-terms-in-plain-words)
8. [Limits of this project](#8-limits-of-this-project)
9. [License](#9-license)

## 1. Overview

### The idea
Most assistants wait for you to ask. Argus is designed to do two things:

- **Do tasks you give it.** For example, "read this file and summarise it". It works out the steps, uses a tool for each step, checks the result and reports back honestly, including what failed.
- **Notice things for you.** A second loop runs in the background, watching for events and reminders, and tells you only what matters.

### Safety is part of the design
- Every tool has a **risk level**. Risky actions ask you to confirm first.
- The most dangerous actions always ask, and settings cannot switch that off.
- Each task has a **limit on steps and time**, so it cannot loop forever.
- Argus is meant to **say clearly when something failed**, never pretend it worked.

## 2. What you will learn

By reading the design and code you can learn:

- How an AI agent works: plan, act, observe, report, remember
- How to give an agent tools, and gate them by risk
- How to keep an agent's memory and reminders in a small local database
- How to make the code work with more than one AI model provider
- How to think about cost, privacy and failure before building

## 3. How it is designed

```mermaid
flowchart TB
    IN["You type a task"] --> PLAN["PLAN<br/>the model picks steps and tools"]
    PLAN --> ACT["ACT<br/>a tool runs the step<br/>(risky steps ask you first)"]
    ACT --> OBS["OBSERVE<br/>results go back to the model"]
    OBS --> PLAN
    OBS --> REP["REPORT<br/>what was tried and what happened"]
    REP --> MEM["REMEMBER<br/>keep only what matters"]
    BG["Background loop<br/>reminders and watchers"] --> BRIEF["Briefing or notification"]
```

The full design, with the reasoning behind each choice, is in [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md). Read it first.

## 4. Prerequisites

| You need | Why |
|---|---|
| Python 3.12 or newer | The code is written in Python |
| An Anthropic API key | The planning model is Claude Haiku. Using it costs a small amount of money. |
| Git | Downloads this project |

## 5. Quick start

```bash
git clone https://github.com/Xanquisher/argus-personal-ai-agent.git
cd argus-personal-ai-agent

python -m venv .venv
# Windows:  .venv\Scripts\activate
# Mac/Linux: source .venv/bin/activate

pip install -e .
```

Create a file named `.env` in the project folder with one line:

```
ANTHROPIC_API_KEY=your_key_here
```

Then start it:

```bash
python main.py
```

Argus first checks its settings, then waits for a task. At this stage it can read local files. More tools are in the code but belong to later phases of the plan.

## 6. Project layout

| Where | What is in it |
|---|---|
| `docs/ARCHITECTURE.md` | The full design document |
| `main.py` | The command-line entry point |
| `agent/loop.py` | The plan, act, observe loop |
| `models/` | The connection to the AI model (built so other providers can be added) |
| `tools/` | The tools the agent can use, such as reading files, memory, reminders and documents |
| `memory/` | The small local database for what Argus remembers |
| `scheduler/` | Reminders and notifications |
| `events/` | The event bus for the background loop |
| `api/` | A small web interface (FastAPI) |
| `config/` | Settings, including autonomy level, model choice, confirmation rules and budgets |

## 7. Key terms in plain words

| Term | What it means |
|---|---|
| **Agent** | A program that uses an AI model to decide what to do and then does it with tools. |
| **Tool** | One action the agent can take, such as reading a file. |
| **Planning loop** | The cycle of deciding, acting and checking the result. |
| **Autonomy level** | How much the agent may do without asking, from "answer only" to "start things itself". |
| **Provider** | The company supplying the AI model. The design lets you swap providers. |
| **Prompt caching** | Reusing the unchanging part of a request to lower cost. |
| **Scheduler** | The part that runs reminders and checks at set times. |

## 8. Limits of this project

- **Early stage.** Only the first phase is meant to be used. Later phases (more tools, voice, proactive monitoring) are in the plan, not finished.
- **It is not fully tested.** Read the code before trusting it with anything important.
- **It can cost money**, because it calls a paid AI service.
- **It is built for one person** on a personal computer, not for teams.

## 9. License

MIT. See [LICENSE](LICENSE).
