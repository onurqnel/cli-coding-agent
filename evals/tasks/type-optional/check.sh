#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

grep -q "^def price_of(item: str) -> int | None:" prices.py
grep -q "^def total(items: list\[str\]) -> int:" prices.py
python3 - <<'EOF'
from prices import price_of, total
from receipt import receipt
assert price_of("kiwi") is None
assert price_of("apple") == 50
assert total(["apple", "kiwi", "milk"]) == 170
assert total([]) == 0
assert receipt(["bread", "kiwi"]) == "bread: 250\nkiwi: 0\ntotal: 250"
EOF
