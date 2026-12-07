#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

if grep -rnw parse --include='*.py' .; then echo "parse is still used"; exit 1; fi
grep -q "^def parse_row(" csvlite.py
grep -q "^def parse_all(" csvlite.py
grep -q "^def reparse(" csvlite.py
python3 -m unittest -q
python3 - <<'EOF'
from csvlite import parse_all, parse_row, reparse
from loader import load_header, load_rows
assert parse_row(" x ,y") == ["x", "y"]
assert parse_all("a,b\n\nc,d\n") == [["a", "b"], ["c", "d"]]
assert reparse([[" a", "b "]]) == [["a", "b"]]
text = "name, age\nAna, 30\n"
assert load_header(text) == ["name", "age"]
assert load_rows(text) == [["Ana", "30"]]
EOF
