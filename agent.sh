#!/bin/sh
#
# Runs the agent: ./agent.sh -p "<prompt>"
# Works from any directory; the agent acts on the directory you run it in.

set -e # Exit early if any commands fail

# readlink -f resolves symlinks, so a link like ~/.local/bin/agent still finds the repo.
SCRIPT_DIR="$(dirname "$(readlink -f "$0")")"

# -P keeps the current directory off the agent's import path,
# so files in the project you point it at can't shadow its modules.
PYTHONPATH="$SCRIPT_DIR" exec uv run \
  --project "$SCRIPT_DIR" \
  --quiet \
  --env-file "$SCRIPT_DIR/.env" \
  python -P -m app.main \
  "$@"
