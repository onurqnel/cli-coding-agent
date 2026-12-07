---
name: todo-report
description: Collect every TODO comment in the project's Python files into TODO.md
context: fork
---
Collect the TODO comments of the project in the current directory (not this skill's folder).

1. Find every `# TODO: ...` comment in the project's .py files.
2. Write TODO.md in the project root with one line per comment, sorted by file path and then
   by line number, in exactly this form:

       - <path relative to the project root>:<line number>: <text after "TODO:">

   For example: `- app/models.py:12: validate email addresses`
3. Reply with the number of TODOs you found.
