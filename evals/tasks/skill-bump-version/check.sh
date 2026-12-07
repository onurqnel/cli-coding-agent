#!/bin/sh
# Runs in the agent's working copy after the run. Exit 0 means pass.
set -e

grep -qx '__version__ = "1.3.0"' shop/__init__.py
grep -qx 'version = "1.3.0"' pyproject.toml
python3 - <<'EOF'
lines = open("CHANGELOG.md").read().splitlines()
assert lines[0] == "# Changelog"
new, old = lines.index("## 1.3.0"), lines.index("## 1.2.0")
assert new < old, "the new section must come first"
assert any(line.startswith("- Fixed rounding in order totals") for line in lines[new:old])
assert "- Added CSV export." in lines and "## 1.1.0" in lines
EOF
