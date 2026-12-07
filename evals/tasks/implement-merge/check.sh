#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

python3 -m doctest intervals.py
python3 - <<'EOF'
from intervals import merge
data = [(8, 10), (1, 3), (2, 6), (15, 18), (10, 12)]
before = list(data)
assert merge(data) == [(1, 6), (8, 12), (15, 18)]
assert data == before, "the input list was changed"
assert merge([]) == []
assert merge([(1, 10), (2, 3)]) == [(1, 10)]
assert merge([(1, 1)]) == [(1, 1)]
assert merge([(3, 4), (1, 2)]) == [(1, 2), (3, 4)]
assert all(type(interval) is tuple for interval in merge([(1, 2), (2, 5)]))
EOF
