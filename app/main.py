import argparse
import json
import os
import signal
import subprocess
import sys
from dataclasses import asdict, dataclass, field
import yaml
from pathlib import Path
from openai import OpenAI
from app.lsp_client import LSPClient

API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-5.5")

# Each skill lives in .claude/skills/<name>/SKILL.md.
SKILLS_DIR = ".claude/skills"

# A Bash command that runs longer than this (in seconds) is killed.
BASH_TIMEOUT = 120
# Longer Bash output keeps only its start and end, so one noisy command can't flood the context.
BASH_OUTPUT_LIMIT = 30_000

# Sent with every request. LSP_TOOL is added only when a language server is connected.
TOOLS = [
    {
        "type": "function",
        "function": {
            "name": "Read",
            "description": "Read and return the contents of a file",
            "parameters": {
                "type": "object",
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "The path to the file to read",
                    },
                },
                "required": ["file_path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "Write",
            "description": (
                "Write content to a file. Use this for code edits so the language server sees them."
            ),
            "parameters": {
                "type": "object",
                "required": ["file_path", "content"],
                "properties": {
                    "file_path": {
                        "type": "string",
                        "description": "The path of the file to write to",
                    },
                    "content": {
                        "type": "string",
                        "description": "The content to write to the file",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "Bash",
            "description": "Execute a shell command",
            "parameters": {
                "type": "object",
                "required": ["command"],
                "properties": {
                    "command": {
                        "type": "string",
                        "description": "The command to execute",
                    },
                },
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "Skill",
            "description": "Load a skill's instructions into the conversation",
            "parameters": {
                "type": "object",
                "required": ["name"],
                "properties": {
                    "name": {
                        "type": "string",
                        "description": "The name of the skill to use",
                    },
                    "args": {
                        "type": "string",
                        "description": "Optional arguments for the skill",
                    },
                },
            },
        },
    },
]

LSP_TOOL = {
    "type": "function",
    "function": {
        "name": "LSP",
        "description": (
            "Find where a symbol at a given file position is defined (goToDefinition), "
            "or every place it is referenced, including its declaration (findReferences). "
            "Input line and character are one-based UTF-16; returned locations are one-based too, "
            "so they can be reused as input directly."
        ),
        "parameters": {
            "type": "object",
            "properties": {
                "operation": {
                    "type": "string",
                    "enum": ["goToDefinition", "findReferences"],
                },
                "filePath": {
                    "type": "string",
                    "description": (
                        "Absolute path, or a path relative to the agent's current working directory."
                    ),
                },
                "line": {
                    "type": "integer",
                    "minimum": 1,
                    "description": "1-based line number of the symbol.",
                },
                "character": {
                    "type": "integer",
                    "minimum": 1,
                    "description": (
                        "1-based character offset in UTF-16 code units "
                        "(same as character count for ASCII)."
                    ),
                },
            },
            "required": ["operation", "filePath", "line", "character"],
        },
    },
}


# Totals for one run, written by --stats.
@dataclass
class Usage:
    requests: int = 0
    tool_calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    # In OpenRouter credits. Stays None if the API never reports a cost.
    cost: float | None = None


# State for one run, shared by the main agent and its forked subagents.
@dataclass
class Session:
    lsp: LSPClient | None
    usage: Usage = field(default_factory=Usage)
    # URI -> version of the copy the server has. Each new copy must carry a higher version.
    document_versions: dict = field(default_factory=dict)
    notification_cursor: int = 0
    # The issues the server last reported for each file, so we only tell the model about new ones.
    last_diagnostics: dict = field(default_factory=dict)


def substitute_args(body, args):
    # Longest placeholders first ($10 before $1, $ARGUMENTS[0] before $ARGUMENTS),
    # so a short one never replaces the start of a longer one.
    for i in reversed(range(100)):
        if i < len(args):
            value = args[i]
        else:
            value = ""
        body = body.replace(f"$ARGUMENTS[{i}]", value)
        body = body.replace(f"${i}", value)

    all_args = " ".join(args)
    body = body.replace("$ARGUMENTS", all_args)
    return body


# The YAML between the first two "---" lines as a dict, or {} if it's missing or malformed.
def read_frontmatter(skill_path):
    parts = Path(skill_path).read_text().split("---", 2)
    if len(parts) < 3:
        return {}
    try:
        meta = yaml.safe_load(parts[1])
    except yaml.YAMLError:
        return {}
    return meta if isinstance(meta, dict) else {}


# Only each skill's name and description go into the prompt; the body is read when it's used.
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


# "/apple /grape 4127" runs skills apple and grape with the argument "4127".
# The first token that isn't a skill ends the list; it and everything after it are the arguments.
def expand_skills(prompt):
    tokens = prompt.split()
    bodies = []
    for token in tokens:
        skill_name = token[1:]
        skill_dir = os.path.join(SKILLS_DIR, skill_name)
        skill_path = os.path.join(skill_dir, "SKILL.md")
        if token.startswith("/") and skill_name and os.path.isfile(skill_path):
            body = open(skill_path).read().split("---", 2)[2].strip()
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


def sync_document(session, file_path, text):
    uri = Path(file_path).as_uri()
    if uri in session.document_versions:
        version = session.document_versions[uri] + 1
        session.lsp.notify("textDocument/didChange", {
            "textDocument": {"uri": uri, "version": version},
            # Full sync: one change holding the whole text, no ranges.
            "contentChanges": [{"text": text}],
        })
    else:
        version = 1
        extension = os.path.splitext(file_path)[1]
        session.lsp.notify("textDocument/didOpen", {
            "textDocument": {
                "uri": uri,
                "languageId": session.lsp.extension_to_language[extension],
                "version": version,
                "text": text,
            },
        })
    # Record the version only after the server accepted it, so a failed notify can't leave
    # us ahead of the server's copy.
    session.document_versions[uri] = version


# The server checks files in the background, so reports show up later, not as the reply to a Write.
def new_diagnostics(session):
    # Don't block the agent waiting for analysis; take whatever is queued right now.
    batch = session.lsp.notifications(after=session.notification_cursor, timeout_ms=0)
    session.notification_cursor = batch["cursor"]

    by_file = {}
    for note in batch["notifications"]:
        if note["method"] != "textDocument/publishDiagnostics":
            continue
        uri = note["params"]["uri"]
        version = note["params"].get("version")
        # A report about an older copy of the file is stale. No version means it's current.
        if version is not None and version != session.document_versions.get(uri):
            continue

        # The server counts from 0; the model counts from 1.
        issues = []
        for diagnostic in note["params"]["diagnostics"]:
            start = diagnostic["range"]["start"]
            issues.append(f"  [Line {start['line'] + 1}:{start['character'] + 1}] {diagnostic['message']}")

        previous = session.last_diagnostics.get(uri, [])
        # The newest report replaces the old one. An empty list clears the file's issues.
        session.last_diagnostics[uri] = issues

        path = os.path.relpath(Path.from_uri(uri))
        shown = by_file.setdefault(path, [])
        for issue in issues:
            if issue not in previous and issue not in shown:
                shown.append(issue)

    lines = []
    for path, issues in by_file.items():
        if issues:
            lines += ["", f"{path}:", *issues]
    if not lines:
        return ""
    return (
        "<new-diagnostics>The following new diagnostic issues were detected. "
        "If your edits caused them, fix them:\n"
        + "\n".join(lines)
        + "</new-diagnostics>"
    )


# Returns the relative path and a 1-based "line:col" of a Location or a LocationLink.
def describe_location(location):
    # A LocationLink's targetSelectionRange is the symbol's name; its targetRange is the whole body.
    uri = location.get("targetUri") or location["uri"]
    start = (location.get("targetSelectionRange") or location["range"])["start"]
    return os.path.relpath(Path.from_uri(uri)), f"{start['line'] + 1}:{start['character'] + 1}"


# Groups locations by file, keeping the server's order.
def format_locations(locations, noun):
    by_file = {}
    for location in locations:
        path, position = describe_location(location)
        by_file.setdefault(path, []).append(f"  Line {position}")

    lines = [f"Found {len(locations)} {noun} across {len(by_file)} files:"]
    for path, positions in by_file.items():
        lines += ["", f"{path}:", *positions]
    return "\n".join(lines)


# No sandbox: the model can run any command on this machine.
def run_bash(command):
    # With shell=True, killing the shell leaves its children running, and they keep the
    # output pipes open. A new session puts them all in one process group we can kill together.
    with subprocess.Popen(
        command,
        shell=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=BASH_TIMEOUT)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            raise TimeoutError(f"command was stopped after {BASH_TIMEOUT} seconds") from None

    # Include stderr so the model sees error messages and can fix its command.
    output = stdout + stderr
    # Commands like `mkdir` print nothing; don't hand the model an empty result.
    if not output:
        return "Command executed successfully"
    if len(output) > BASH_OUTPUT_LIMIT:
        # Keep the end too: errors and test failures are usually printed last.
        half = BASH_OUTPUT_LIMIT // 2
        cut = len(output) - 2 * half
        output = f"{output[:half]}\n\n[... {cut} characters cut ...]\n\n{output[-half:]}"
    return output


def run_tool(session, name, tool_args):
    if name == "Read":
        # Not truncated: the model rewrites whole files with Write, so a partial Read would lose code.
        return open(tool_args["file_path"]).read()

    elif name == "Write":
        # abspath so the URI matches the one the LSP tool builds for the same file.
        file_path = os.path.abspath(tool_args["file_path"])
        Path(file_path).write_text(tool_args["content"])
        extension = os.path.splitext(file_path)[1]
        if session.lsp and extension in session.lsp.extension_to_language:
            sync_document(session, file_path, tool_args["content"])
        return "File written"

    elif name == "Bash":
        return run_bash(tool_args["command"])

    elif name == "Skill":
        skill_name = tool_args["name"]
        skill_args = tool_args.get("args", "")
        # Rebuild the "/name args" form so the model's call reuses the same expander as user-typed slash commands.
        bodies = expand_skills(f"/{skill_name} {skill_args}")
        if bodies:
            skill_path = os.path.join(SKILLS_DIR, skill_name, "SKILL.md")
            if read_frontmatter(skill_path).get("context") == "fork":
                # Fresh conversation, same session: the server already has our documents
                # open at their current versions, so a new session would re-open them at 1.
                sub_history = [{"role": "user", "content": bodies[0]}]
                sub_answer = run_agent(session, sub_history)
                return f"Skill {skill_name} ran in a separate context and returned: {sub_answer}"
            return bodies[0]
        return f"Unknown skill: {skill_name}"

    elif name == "LSP":
        file_path = os.path.abspath(tool_args["filePath"])
        uri = Path(file_path).as_uri()

        # Already open from an earlier lookup or a Write, so the server's copy is current.
        if uri not in session.document_versions:
            sync_document(session, file_path, open(file_path).read())

        # The model counts from 1 like an editor; LSP counts from 0.
        params = {
            "textDocument": {"uri": uri},
            "position": {
                "line": tool_args["line"] - 1,
                "character": tool_args["character"] - 1,
            },
        }

        if tool_args["operation"] == "findReferences":
            params["context"] = {"includeDeclaration": True}
            locations = session.lsp.request("textDocument/references", params)
            if not locations:
                return "No references found"
            return format_locations(locations, "references")

        # The spec allows Location, Location[], LocationLink[] or null.
        locations = session.lsp.request("textDocument/definition", params)
        if not locations:
            return "No definition found"
        if isinstance(locations, dict):
            locations = [locations]
        if len(locations) == 1:
            path, position = describe_location(locations[0])
            return f"Defined in {path}:{position}"
        return format_locations(locations, "definitions")

    return f"Unknown tool: {name}"


# Forked skills call this again with their own conversation, as a subagent.
def run_agent(session, conv_history):
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL, max_retries=8)
    tools = TOOLS + [LSP_TOOL] if session.lsp else TOOLS

    while True:
        chat = client.chat.completions.create(
            model=MODEL,
            messages=conv_history,
            tools=tools,
        )
        session.usage.requests += 1
        if chat.usage:
            session.usage.prompt_tokens += chat.usage.prompt_tokens
            session.usage.completion_tokens += chat.usage.completion_tokens
            # OpenRouter adds each request's cost to the usage data; it isn't an SDK field.
            cost = getattr(chat.usage, "cost", None)
            if cost is not None:
                session.usage.cost = (session.usage.cost or 0) + cost
        if not chat.choices or len(chat.choices) == 0:
            raise RuntimeError("no choices in response")

        # The API requires every "tool" message to come after the assistant message
        # that requested it, so this must be appended before the tool results.
        model_response = chat.choices[0].message
        conv_history.append(model_response.model_dump())

        if model_response.tool_calls:
            session.usage.tool_calls += len(model_response.tool_calls)
            for tool_call in model_response.tool_calls:
                # A failed tool call goes back to the model as its result, so it can fix the call.
                # Every tool_call_id still gets exactly one result, or the API rejects the next request.
                # Exception, not BaseException, so Ctrl-C still stops the agent.
                try:
                    tool_args = json.loads(tool_call.function.arguments)
                    tool_content = run_tool(session, tool_call.function.name, tool_args)
                except Exception as error:
                    tool_content = f"Error: {type(error).__name__}: {error}"
                conv_history.append(
                    {"role": "tool", "tool_call_id": tool_call.id, "content": tool_content}
                )

            # Attach new problems the server found to the latest tool result.
            # They can be in files the model never touched.
            if session.lsp:
                feedback = new_diagnostics(session)
                if feedback:
                    conv_history[-1]["content"] += "\n\n" + feedback
        else:
            return model_response.content


def build_conversation(prompt):
    skill_lines = list_skills()
    skill_prompt = "You have access to the following skills:\n\n" + "\n".join(skill_lines)
    skill_prompt += (
        "\n\nIf a skill matches the user's request, call the Skill tool with its name\n"
        "and follow the instructions it returns."
    )
    filled_bodies = expand_skills(prompt)

    if filled_bodies:
        conv_history = []
        for body in filled_bodies:
            conv_history.append({"role": "user", "content": body})
    else:
        conv_history = [{"role": "user", "content": prompt}]

    if skill_lines:
        conv_history.insert(0, {"role": "system", "content": skill_prompt})
    return conv_history


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-p", required=True)
    p.add_argument("--stats", help="write request, token and cost totals as JSON to this file")
    args = p.parse_args()

    if not API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set.")

    session = Session(LSPClient.from_environment())
    if session.lsp:
        print("LSP client connected", file=sys.stderr)

    conv_history = build_conversation(args.p)

    # stderr, so stdout holds only the final answer.
    print(f"{MODEL} generating the response...", file=sys.stderr)
    try:
        answer = run_agent(session, conv_history)
    finally:
        # Also written when the run fails, so an eval still sees what it cost.
        if args.stats:
            stats = {"model": MODEL, "lsp": session.lsp is not None, **asdict(session.usage)}
            Path(args.stats).write_text(json.dumps(stats, indent=2) + "\n")
    print(answer)


if __name__ == "__main__":
    main()
