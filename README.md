# Coding Agent

## Run

Requires Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
echo 'OPENROUTER_API_KEY=sk-or-...' > .env
./agent.sh -p "Find the bug in app.py and fix it"
```

Optional settings in `.env`: `OPENROUTER_MODEL`, `OPENROUTER_BASE_URL` (any OpenAI-compatible API), and `LSP_URL` (a language server HTTP bridge, which turns on the `LSP` tool and diagnostics).

## Diagrams

![main.py at a glance](docs/diagrams/architecture.svg)

![One prompt, end to end](docs/diagrams/request-sequence.svg)

![The agent loop in run_agent](docs/diagrams/agent-loop.svg)

![How a slash prompt becomes conversation history](docs/diagrams/skill-expansion.svg)
