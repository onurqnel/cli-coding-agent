#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

test -f TODO.md
python3 - <<'EOF'
lines = [line.strip().replace("- ./", "- ", 1) for line in open("TODO.md") if line.strip().startswith("- ")]
expected = [
    "- inventory.py:5: handle negative stock",
    "- utils/dates.py:5: support time zones",
    "- utils/money.py:9: round half to even",
    "- utils/money.py:14: cache exchange rates",
]
assert lines == expected, lines
EOF
