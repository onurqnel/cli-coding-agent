#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

python3 -m unittest -q
python3 - <<'EOF'
from pagination import page_count, paginate
assert paginate(list(range(10)), 2, 3) == [3, 4, 5]
assert paginate(list(range(10)), 4, 3) == [9]
assert paginate(list(range(10)), 5, 3) == []
assert page_count(7, 3) == 3
assert page_count(6, 3) == 2
assert page_count(0, 3) == 0
EOF
