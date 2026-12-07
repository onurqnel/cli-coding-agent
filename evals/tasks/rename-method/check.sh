#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

grep -q "def disconnect(self)" db.py
if grep -q "def close" db.py; then echo "Connection.close still exists"; exit 1; fi
grep -q "def close(self)" files.py
python3 -m unittest -q
python3 - <<'EOF'
from app import run_report, shutdown
from db import Connection
from files import LogFile
conn, log = Connection("db://x"), LogFile("x.log")
run_report(conn, log)
shutdown(conn, log)
assert conn.open is False and log.closed is True
assert not hasattr(Connection, "close")
assert not hasattr(LogFile, "disconnect")
EOF
