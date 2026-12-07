#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

python3 -m unittest -q
python3 - <<'EOF'
from thermostat import is_hot
from units import c_to_f, f_to_c
from weather import describe
assert c_to_f(100) == 212 and c_to_f(-40) == -40
assert f_to_c(212) == 100
assert describe("Lima", 20) == "Lima: 68°F"
assert is_hot(31) and not is_hot(29)
EOF
