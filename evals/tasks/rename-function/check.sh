#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

if grep -rnw calc_total --include='*.py' .; then echo "calc_total is still used"; exit 1; fi
grep -q "^def order_total(" pricing.py
python3 -m unittest -q
python3 - <<'EOF'
from cart import Cart
from invoice import invoice_line
from pricing import order_total
assert order_total([10, 5]) == 15
cart = Cart()
cart.add(10)
assert cart.total(0.5) == 15
assert invoice_line("Ana", [10]) == "Ana: 12.00"
EOF
