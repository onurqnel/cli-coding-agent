# Coding Agent

[![Tests](https://github.com/onurqnel/coding-agent/actions/workflows/test.yml/badge.svg)](https://github.com/onurqnel/coding-agent/actions/workflows/test.yml)

## Run

Requires Python 3.14 and [uv](https://docs.astral.sh/uv/).

```sh
echo 'OPENROUTER_API_KEY=sk-or-...' > .env
./agent.sh -p "Find the bug in app.py and fix it"
```

Optional settings in `.env`: `OPENROUTER_MODEL`, `OPENROUTER_BASE_URL` (any OpenAI-compatible API), and `LSP_URL` (a language server HTTP bridge, which turns on the `LSP` tool and diagnostics).

## Tests

```sh
uv run pytest
```

The tests replace the model API and the language server with fakes, so they need no network or API key.
