# Coding Agent

**A terminal AI coding agent built from scratch in Python.** Give it a task and it reads your code, runs commands, edits files and checks its own edits against a real language server until the job is done.

## What it does

You run `./agent.sh -p "Find the bug in app.py and fix it"` in any project. The agent sends the conversation to an LLM, runs the tools the model asks for, feeds the results back and repeats until the model answers in plain text. It works with any OpenAI-compatible API and prints only the final answer to stdout.

## Tech Stack

| Layer | Choice |
|---|---|
| Language and tooling | Python 3.14, [uv](https://docs.astral.sh/uv/) (`pyproject.toml` + `uv.lock`) |
| LLM | `openai` SDK, Chat Completions with function calling, via OpenRouter |
| Skills | Markdown + YAML frontmatter, parsed with `pyyaml` |
| Code Intelligence | Language Server Protocol over an HTTP bridge, stdlib `urllib` |
| Tests and CI | `pytest` with a fake model API and a fake language server, GitHub Actions |
| Evals | Stdlib runner over 13 task repos with hidden `check.sh` checks; reports pass rate, tokens, cost and time |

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

## Quick start

You need [uv](https://docs.astral.sh/uv/) and an [OpenRouter API key](https://openrouter.ai/keys).

```sh
git clone https://github.com/onurqnel/coding-agent.git
cd coding-agent
echo 'OPENROUTER_API_KEY=sk-or-...' > .env
./agent.sh -p "Explain what app/main.py does"
ln -s "$PWD/agent.sh" ~/.local/bin/coding-agent   # optional: run `coding-agent -p ...` from any directory
```

> [!WARNING]
> There is no sandbox. The `Bash` tool runs any command the model chooses, with your user's permissions. Try it in a throwaway directory or a container first.

## Configuration

Set these in `.env`:

| Variable | Default | What it does |
|---|---|---|
| `OPENROUTER_API_KEY` | required | API key |
| `OPENROUTER_MODEL` | `anthropic/claude-haiku-5.5` | Model to use |
| `OPENROUTER_BASE_URL` | `https://openrouter.ai/api/v1` | Any OpenAI-compatible API |
| `LSP_URL` | unset | Language server HTTP bridge. Turns on the `LSP` tool and diagnostics. This repo doesn't ship a bridge. |

## Tests and evals

```sh
uv run pytest         # unit tests, no network or API key needed
uv run evals/run.py   # end-to-end tasks, calls the real model and costs money
```

## License

[MIT](LICENSE)
