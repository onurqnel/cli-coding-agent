---
name: bump-version
description: Bump the project version and add a changelog entry
---
Release a new version of the project. The arguments are: $ARGUMENTS
The first one ($0) is the new version; the rest is a one-line changelog note.

All paths below are relative to the project root (the current directory), not to this skill's folder.

1. Set `__version__` in `shop/__init__.py` to "$0".
2. Set `version` in `pyproject.toml` to "$0".
3. In `CHANGELOG.md`, add a section for the new version directly above the newest one:

       ## $0
       - <the changelog note>

Don't change anything else.
