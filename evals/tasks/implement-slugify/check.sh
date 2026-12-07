#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

python3 -m doctest text.py
python3 - <<'EOF'
from text import slugify
cases = {
    "Hello, World!": "hello-world",
    "  Python 3.14 -- what's new?  ": "python-3-14-what-s-new",
    "Café au lait": "caf-au-lait",
    "already-a-slug": "already-a-slug",
    "a__b": "a-b",
    "ABC123": "abc123",
    "---": "",
    "": "",
}
for given, expected in cases.items():
    assert slugify(given) == expected, (given, slugify(given), expected)
EOF
