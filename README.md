# Coding Agent

**A terminal AI coding agent built from scratch in Python.** Give it a task and it reads your code, runs commands, edits files and checks its own edits against a real language server until the job is done.

## What it does

You run `./agent.sh -p "Find the bug in app.py and fix it"` in any project. The agent sends the conversation to an LLM, runs the tools the model asks for (read, write, shell, skills, language-server lookups), feeds the results back and repeats until the model answers in plain text. It works with any OpenAI-compatible API and prints only the final answer to stdout, so you can use it in scripts.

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

## Tech Stacj

| Layer | Choice |
|---|---|
| Language and tooling | Python 3.14, [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`) |
| LLM | `openai` SDK, Chat Completions with function calling, via OpenRouter |
| Skills | Markdown + YAML frontmatter, parsed with `pyyaml` |
| Code intelligence | Language Server Protocol over an HTTP bridge, stdlib `urllib` |
| Tests and CI | `pytest` with a fake model API and a fake language server, GitHub Actions |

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
