import os
import re
import sys
import yaml
from pathlib import Path

# Get dictionary between the first two "---" lines of SKILL.md
# Used in main.py: run_tool Also used by list_skills below.
def read_frontmatter(skill_path):
    parts = Path(skill_path).read_text().split("---", 2)
    if len(parts) < 3:
        return {}
    try:
        meta = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return {}
    if isinstance(meta, dict):
        return meta
    else:
        return {}

# Each skill lives in .claude/skills/<name>/SKILL.md.
# Used in main.py: run_tool 
SKILLS_DIR = ".claude/skills"

# Only each skill's name and description go into the prompt; the body is read when it's used.
# Used in main.py: build_conversation
def list_skills():
    skill_lines = []
    if not os.path.isdir(SKILLS_DIR):
        return skill_lines
    for name in sorted(os.listdir(SKILLS_DIR)):
        skill_dir = os.path.join(SKILLS_DIR, name)
        skill_path = os.path.join(skill_dir, "SKILL.md")
        if not os.path.isdir(skill_dir):
            problem = "not a folder"
        elif not os.path.isfile(skill_path):
            problem = "no SKILL.md"
        else:
            meta = read_frontmatter(skill_path)
            if meta.get("name") and meta.get("description"):
                skill_lines.append(f"- {meta['name']}: {meta['description']}")
                continue
            problem = "frontmatter is malformed or has no name/description"
        # One broken skill shouldn't stop the agent from starting.
        print(f"Warning: skipping {skill_dir}: {problem}", file=sys.stderr)
    return skill_lines


# $ARGUMENTS[(\d+)] | $ARGUMENTS | $(\d+)
# group(1) = $ARGUMENTS[(\d+)]
# group(2) = $(\d+)
PLACEHOLDER = re.compile(r"\$ARGUMENTS\[(\d+)\]|\$ARGUMENTS|\$(\d+)")

# Not used in main.py; only expand_skills below calls it.
def substitute_args(body, args):
    def fill(match):
        index = match.group(1) or match.group(2)
        if index is None:
            return " ".join(args)
        index = int(index)
        if index < len(args):
            return args[index]
        else:
            return ""
    return PLACEHOLDER.sub(fill, body)

# "/apple /grape 4127" runs skills apple and grape with the argument "4127".
# Used in main.py: run_tool and build_conversation 
def expand_skills(prompt):
    tokens = prompt.split()
    bodies = []
    for token in tokens:
        skill_name = token[1:]
        skill_dir = os.path.join(SKILLS_DIR, skill_name)
        skill_path = os.path.join(skill_dir, "SKILL.md")
        if token.startswith("/") and skill_name and os.path.isfile(skill_path):
            parts = open(skill_path).read().split("---", 2)
            if len(parts) < 3:
                break
            body = parts[2].strip()
            header = (
                f"Skill: {skill_name} (located at {skill_dir})\n"
                "Paths in the instructions below are relative to that folder.\n\n"
            )
            body = header + body
            bodies.append(body)
        else:
            break
    skill_args = tokens[len(bodies):]
    filled_bodies = []
    for body in bodies:
        filled_bodies.append(substitute_args(body, skill_args))
    return filled_bodies


