#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

python3 -m unittest -q
python3 - <<'EOF'
from cart import Cart
first = Cart()
first.add("apple", 50)
second = Cart()
assert second.items == [] and second.total() == 0
assert first.total() == 50
assert Cart([("bread", 250)]).total() == 250
EOF
