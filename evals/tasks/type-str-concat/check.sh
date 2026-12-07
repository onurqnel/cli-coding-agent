#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

grep -q "^def greeting(user: User) -> str:" greet.py
grep -q "age: int" models.py
python3 - <<'EOF'
from greet import greeting, signature
from models import User
user = User("Ana", 30, "ana@example.com")
assert greeting(user) == "Hello Ana, you are 30 years old", greeting(user)
assert signature(user) == "Ana <ana@example.com>"
EOF
