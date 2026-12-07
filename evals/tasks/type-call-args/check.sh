#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

grep -q "^def format_report(title: str, rows: list\[tuple\[str, int\]\], width: int = 30) -> str:" report.py
python3 - <<'EOF'
import subprocess
import sys
out = subprocess.run([sys.executable, "cli.py"], capture_output=True, text=True, check=True).stdout
rows = [("north", 120), ("south", 95), ("east", 143)]
expected = "\n".join(["Quarterly sales", "=" * 30] + [f"{n}{v:>{30 - len(n)}}" for n, v in rows]) + "\n"
assert out == expected, out
EOF
