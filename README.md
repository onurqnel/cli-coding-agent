# Coding Agent

**A terminal AI coding agent built from scratch in about 600 lines of Python.** Give it a task and it reads your code, runs commands, edits files and checks its own edits against a real language server until the job is done.

[![Tests](https://github.com/onurqnel/coding-agent/actions/workflows/test.yml/badge.svg)](https://github.com/onurqnel/coding-agent/actions/workflows/test.yml)
![Python 3.14](https://img.shields.io/badge/Python-3.14-3776AB?logo=python&logoColor=white)
![uv](https://img.shields.io/badge/uv-managed-DE5FE9?logo=uv&logoColor=white)
![OpenAI SDK](https://img.shields.io/badge/OpenAI_SDK-function_calling-412991)
![OpenRouter](https://img.shields.io/badge/OpenRouter-any_model-6566F1)
![LSP](https://img.shields.io/badge/LSP-definitions%2C_references%2C_diagnostics-555555)
![Dependencies](https://img.shields.io/badge/runtime_deps-2-informational)

> **Recruiters:** the one-minute version is [Skills demonstrated](#what-i-learned--skills-demonstrated).

<!--
DEMO PLACEHOLDER: record a ~20 second run (for example with `vhs` or `asciinema` + `agg`),
save it as docs/demo.gif, then replace this comment and the quote below with:
![Coding Agent finding and fixing a bug](docs/demo.gif)
-->
> **Demo:** _GIF coming soon: the agent finding a bug, fixing it, and reacting to the language server's diagnostics._

## What it does

You run `./agent.sh -p "Find the bug in app.py and fix it"` in any project. The agent sends the conversation to an LLM, runs the tools the model asks for (read, write, shell, skills, language-server lookups), feeds the results back and repeats until the model answers in plain text. It works with any OpenAI-compatible API and prints only the final answer to stdout, so you can use it in scripts.

## Why I built it

Coding agents feel like magic until you see what they actually send to the model. I wanted to know exactly what happens between a prompt and an edited file, so I built one up from a single API call, one feature per commit. Every design decision below is one I had to make, and I can explain each one.

## Features

- **Agent loop.** Handles several tool calls per turn, sends back exactly one result per `tool_call_id`, and stops when the model replies without tools.
- **Five tools.** `Read`, `Write`, `Bash`, `Skill`, and `LSP` (offered only when a language server is connected).
- **Bounded shell.** `Bash` has a 120-second timeout that kills the whole process group. Output over 30,000 characters keeps its start *and* its end, where errors usually are.
- **Skills.** Markdown instructions in `.claude/skills/<name>/SKILL.md`. Run one as `/name args`, chain several (`/lint /test src/`), or let the model load one through the `Skill` tool. `$ARGUMENTS`, `$0` and `$ARGUMENTS[0]` placeholders are filled in from the arguments.
- **Subagents.** A skill marked `context: fork` runs in its own fresh conversation, and only its final answer returns, so the parent's context stays small.
- **Language server integration.** `goToDefinition` and `findReferences` lookups. Every `Write` to a file the server understands is synced as a new document version, and new diagnostics are attached to the latest tool result automatically. Stale and repeated reports are filtered out.
- **Self-correcting errors.** A failing tool call returns `Error: <Type>: <message>` to the model instead of crashing the run. A broken skill folder is skipped with a warning. API calls retry up to 8 times on rate limits and server errors.
- **Usage stats.** `--stats <path>` writes the run's request count, tool calls, prompt and completion tokens and cost as JSON, forked subagents included. stdout still holds only the answer.
- **Model-agnostic.** Defaults to OpenRouter (`anthropic/claude-haiku-5.5`). Point `OPENROUTER_BASE_URL` at any OpenAI-compatible API.

## How it works

```mermaid
flowchart TB
    you(["You in a terminal<br/>./agent.sh -p prompt"])
    llm["LLM API<br/>OpenRouter by default"]

    subgraph main ["app/main.py"]
        loop["Agent loop<br/>run_agent"]
        tools["Tool runner<br/>Read, Write, Bash, Skill, LSP"]
    end

    skills[("Skills<br/>.claude/skills/*/SKILL.md")]
    project[("Your project<br/>files and shell")]
    lspc["LSP client<br/>app/lsp_client.py"]
    server["Language server<br/>behind an HTTP bridge"]

    you <-->|prompt / answer| loop
    llm <-->|history + tool list| loop
    loop <-->|tool calls / results| tools
    loop -->|catalog, /slash prompts| skills
    tools -->|Skill tool| skills
    tools -->|Read, Write, Bash| project
    tools -->|lookups, edit sync| lspc
    lspc -.->|new diagnostics| loop
    lspc <-->|JSON over HTTP| server

    classDef focal stroke:#bf4520,stroke-width:2px
    class loop focal
```

*The agent loop is the hub: it talks to the LLM, hands tool calls to the tool runner, and reaches a language server only when `LSP_URL` is set.*

```mermaid
flowchart TD
    start(["You run<br/>./agent.sh -p prompt"]) --> build["Build the conversation<br/>skill catalog + expanded /skills"]
    build --> ask["Send the whole history<br/>and tool list to the LLM"]
    ask --> decide{"Tool calls<br/>in the reply?"}
    decide -- No --> done(["Print the answer to stdout"])
    decide -- Yes --> fork{"For each call:<br/>forked skill?"}
    fork -- No --> run["Run the tool<br/>an error becomes its result"]
    fork -- Yes --> sub["Subagent runs this same loop<br/>in a fresh conversation"]
    run --> append["Append one result per call<br/>plus new LSP diagnostics"]
    sub -->|final answer only| append
    append -->|next turn| ask

    classDef focal stroke:#bf4520,stroke-width:2px
    class decide focal
```

*One prompt becomes a loop: the model keeps calling tools until it replies with plain text, and a forked skill runs the same loop in a fresh conversation.*

The concepts behind the code (message roles, skills, LSP versioning) are explained in [docs/notes.md](docs/notes.md).

## Tech stack and key decisions

| Layer | Choice |
|---|---|
| Language and tooling | Python 3.14, [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`) |
| LLM | `openai` SDK, Chat Completions with function calling, via OpenRouter |
| Skills | Markdown + YAML frontmatter, parsed with `pyyaml` |
| Code intelligence | Language Server Protocol over an HTTP bridge, stdlib `urllib` |
| Tests and CI | `pytest` with a fake model API and a fake language server, GitHub Actions |

| I chose | Over | Because |
|---|---|---|
| A plain `while True` loop on the OpenAI SDK | An agent framework | Every message the model sees is visible in one function, and the project has 2 runtime dependencies. |
| The OpenAI-compatible API through OpenRouter | One vendor's SDK | Switching model or provider is one environment variable. |
| Only skill names and descriptions in the system prompt | Every skill body in the prompt | The prompt stays the same size no matter how many skills exist. A body is read from disk when it's used. |
| Forked skills as subagents | Running every skill inline | A subagent's intermediate steps never enter the parent's history, only its answer does. |
| Tool errors returned as tool results | Crashing or retrying silently | The model sees `Error: FileNotFoundError: ...` and fixes its own call. |
| Keeping the start and end of long shell output | Cutting off the end | Errors and test failures are usually printed last. |
| Full-document sync to the language server | Incremental range edits | There's no range arithmetic to get wrong, and the agent rewrites whole files anyway. |
| A non-blocking diagnostics poll with a cursor | Waiting for the server after each edit | The agent never stalls on background analysis, and each poll returns only notifications it hasn't seen. |

## Quick start

You need [uv](https://docs.astral.sh/uv/) (it installs Python 3.14 for you) and an [OpenRouter API key](https://openrouter.ai/keys).

```sh
# 1. Install uv (skip if `uv --version` already works)
curl -LsSf https://astral.sh/uv/install.sh | sh

# 2. Clone and add your key
git clone https://github.com/onurqnel/coding-agent.git
cd coding-agent
echo 'OPENROUTER_API_KEY=sk-or-...' > .env

# 3. Ask it about its own code
./agent.sh -p "Explain what app/lsp_client.py does in three bullet points."
```

The first run downloads Python 3.14 and the two dependencies. To point it at another project, run it from that project's folder, because the agent works in the directory you start it in:

```sh
cd ~/my-project
~/coding-agent/agent.sh -p "Find the bug in app.py and fix it"
```

> [!WARNING]
> There is no sandbox. The `Bash` tool runs any command the model chooses, with your user's permissions. Try it in a throwaway directory or a container first.

**Try a skill.** Run this from the `coding-agent` folder:

```sh
mkdir -p .claude/skills/explain
cat > .claude/skills/explain/SKILL.md <<'EOF'
---
name: explain
description: Explain part of this project to someone new to Python
---
Explain $ARGUMENTS in this project to someone new to Python. Name the functions involved and keep it under 200 words.
EOF
./agent.sh -p "/explain the agent loop"
```

### Configuration

Set these in `.env`:

| Variable | Default | What it does |
|---|---|---|
| `OPENROUTER_API_KEY` | required | API key for the endpoint below |
| `OPENROUTER_MODEL` | `anthropic/claude-haiku-5.5` | Any model your endpoint serves |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Any OpenAI-compatible API |
| `LSP_URL` | unset | Language server HTTP bridge. Turns on the `LSP` tool and diagnostics. |

<details>
<summary>What the LSP bridge must provide</summary>

`app/lsp_client.py` POSTs JSON to four endpoints under `LSP_URL`:

| Endpoint | Body | Returns |
|---|---|---|
| `/configuration` | `{}` | `{"extensionToLanguage": {".py": "python", ...}}` |
| `/request` | `{"method", "params"}` | The LSP result |
| `/notify` | `{"method", "params"}` | An acknowledgement |
| `/notifications` | `{"after": cursor, "timeoutMs": 0}` | `{"cursor", "notifications": [...]}` |

This repo doesn't ship a bridge. Next on the roadmap is a direct stdio language server client, so a bridge won't be needed.
</details>

## Tests

```sh
uv run pytest
```

The tests replace the model API and the language server with fakes, so they need no network or API key.

## Evals

The unit tests check the code. The evals check whether the agent gets real work done. `evals/tasks/` holds 13 small Python projects: fix a bug so failing tests pass, rename a function or method across files, implement a function from its docstring, fix type errors a language server would report, and follow a skill from a `/slash` prompt or as a forked subagent.

Each task has `repo/` (the starting files), `prompt.txt` and `check.sh`. The runner copies only `repo/` into a fresh temp folder, runs the agent there with the prompt, then runs `check.sh` in that folder: the visible tests plus hidden assertions, so editing the tests doesn't pass a task.

```sh
uv run evals/run.py                         # every task once
uv run evals/run.py --repeat 3              # pass rate out of tasks × 3, since runs vary
uv run evals/run.py --tasks rename type-    # only tasks whose name contains a filter
uv run evals/run.py --no-lsp                # without the language server, to compare
OPENROUTER_MODEL=<model> uv run evals/run.py
```

It prints a markdown table (pass rate, average tokens, cost and time per task) and writes one JSON line per run to `evals/results/`. Tokens and cost come from `--stats`. Cost is filled in only when the API reports it (OpenRouter does), and shows `-` otherwise. Real runs call the model and cost money. The with/without LSP comparison needs a bridge at `LSP_URL`.

## Project layout

```
agent.sh                   launcher: runs the agent with uv and .env, from any directory
app/main.py                agent loop, tools, skills, language server session
app/lsp_client.py          HTTP transport to the language server bridge
tests/                     unit tests for skills, diagnostics, Bash and the agent loop
evals/                     eval tasks (repo/, prompt.txt, check.sh) and the runner, run.py
docs/notes.md              the concepts behind the code
docs/diagrams/             the diagrams above, one file each
.github/workflows/test.yml runs the tests on every push and pull request
```

## Learn from it

If you're a student building your own agent, this is the order I'd read it in:

1. [docs/notes.md](docs/notes.md) covers message roles, skills and LSP in about 40 lines.
2. `git log --reverse --oneline` reads like a build log. Almost every commit adds one feature, starting from "Send the prompt to an LLM via OpenRouter and print the reply". Use `git show <hash>` to see each step.
3. In `app/main.py`, start with `run_agent` (the loop), then `run_tool` (the dispatcher).

## What I learned / skills demonstrated

| Skill | Where it shows |
|---|---|
| LLM tool calling and agent design | `run_agent`: the function-calling loop, tool schemas, and the message-ordering rules the API enforces |
| Managing the context window | Lazy skill loading, forked subagents, head-and-tail truncation of shell output |
| Implementing a protocol | LSP document versions, full-sync edits, cursor-based diagnostic polling, 0-based ↔ 1-based UTF-16 positions |
| Process and OS fundamentals | Killing a process group on timeout, separating stdout from stderr, `python -P` so the target project can't shadow the agent's modules |
| Failure handling | Errors returned as tool results, SDK retries, stale-diagnostic filtering, broken skills skipped with a warning |
| Testing and CI | 26 unit tests with a fake model API and a fake language server, run by GitHub Actions on every push; 13 end-to-end eval tasks with hidden checks and a pass-rate runner |
| Engineering habits | One change per commit, comments only where a decision isn't obvious, concepts documented separately |

What building it taught me:

- **The chat API is stateless.** The message list is the model's only memory, and every turn re-sends all of it, so context size is the real budget.
- **Message order is a contract.** Every `tool` message must follow the `assistant` message that asked for it, and every `tool_call_id` needs exactly one result, or the next request is rejected.
- **A good error message is a feature.** Returning `Error: FileNotFoundError: ...` lets the model fix its own call. A crash ends the run.
- **Language servers are asynchronous.** Diagnostics arrive later as notifications, not as the reply to an edit, and a report about an older version of a file has to be ignored.
- **`shell=True` plus a timeout isn't enough.** Killing the shell leaves its children running and holding the output pipes open, so the whole process group has to be killed.

## Contact

Built by **Onur**. <!-- TODO: one line on what you're looking for, e.g. "Open to backend and AI engineering roles." -->

- GitHub: [@onurqnel](https://github.com/onurqnel)
- LinkedIn: [TODO](https://www.linkedin.com/in/TODO)
- Portfolio: [TODO](https://TODO)
- Email: [TODO](mailto:TODO)
