import argparse             # Parses command-line flags (-p)
import json                 # Tool-call arguments arrives as a JSON string
import os                   # Environment variables, paths, directory listing
import subprocess           # Runs shell commands for the Bash tools
import sys                  # sys.stderr, for progress logs
from dataclasses import dataclass, field
import yaml                 # Parses the YAML frontmatter at the top of each SKILL.md
from pathlib import Path    # File path <-> file:// URI, which LSP uses to name files
from openai import OpenAI   # OpenRouter speaks the OpenAI API which works as client
from app.lsp_client import LSPClient  # HTTP bridge to the language server 

API_KEY = os.getenv("OPENROUTER_API_KEY")
BASE_URL = os.getenv("OPENROUTER_BASE_URL", default="https://openrouter.ai/api/v1")
MODEL = os.getenv("OPENROUTER_MODEL", default="anthropic/claude-haiku-5.5")

# Each skill lives in .claude/skills/<name>/SKILL.md:
SKILLS_DIR = ".claude/skills"

# Tool definitions sent with every request. LSP_TOOL is added only when a server is connected.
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


# Language server state for one run, shared by the main agent and its forked subagents.
@dataclass
class LSPSession:
    # Our connection to the language server, None if no server is available
    client: LSPClient | None
    # Files we've already shown to the language server, and the version number of the copy it has.
    # Every new copy we send must carry a higher version, so the server knows which one is newest.
    document_versions: dict = field(default_factory=dict)
    # Our place in the server's notification queue. Each read hands back the cursor for the next read.
    notification_cursor: int = 0
    # The issues the server last reported for each file, so we only tell the model about new ones.
    last_diagnostics: dict = field(default_factory=dict)


# Fills a skill body's placeholders with the user's arguments.
def substitute_args(body, args):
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


# Returns one "- name: description" line per skill.
# At startup we only tell the model each skill's name + description.
# The full body stays on disk until the skill is actually used.
def list_skills():
    skill_lines = []
    if os.path.exists(SKILLS_DIR):
        for name in os.listdir(SKILLS_DIR):
            skill_path = os.path.join(SKILLS_DIR, name, "SKILL.md")
            skill_text = open(skill_path).read()
            front = skill_text.split("---", 2)[1]
            meta = yaml.safe_load(front)
            skill_lines.append(f"- {meta['name']}: {meta['description']}")
    return skill_lines


# Returns the filled-in body of every skill invoked at the start of the prompt.
# "/apple /grape 4127" runs two skills (apple, grape) with the argument "4127".
# We stop at the first one that isn't a skill. Everything after it are the arguments.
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


# Sends the language server the full current text of a file.
# First time: didOpen at version 1. After that: didChange with the next version.
def sync_document(session, file_path, text):
    uri = Path(file_path).as_uri()
    if uri in session.document_versions:
        version = session.document_versions[uri] + 1
        session.client.notify("textDocument/didChange", {
            "textDocument": {"uri": uri, "version": version},
            # Full sync: one change holding the whole text, no ranges.
            "contentChanges": [{"text": text}],
        })
    else:
        version = 1
        extension = os.path.splitext(file_path)[1]
        session.client.notify("textDocument/didOpen", {
            "textDocument": {
                "uri": uri,
                "languageId": session.client.extension_to_language[extension],
                "version": version,
                "text": text,
            },
        })
    # Only record the new version after the server accepted it.
    session.document_versions[uri] = version


# Reads the server's queued problem reports and returns the new issues as text ("" if none).
# The server checks files in the background, so reports show up later, not as the reply to a Write.
def new_diagnostics(session):
    # timeout_ms=0: take whatever is queued right now, don't wait for the analysis to finish.
    batch = session.client.notifications(after=session.notification_cursor, timeout_ms=0)
    # Always move the cursor, even if the batch has nothing we care about.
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


# Runs one tool the model asked for and returns its result as text.
def run_tool(session, name, tool_args):
    if name == "Read":
        return open(tool_args["file_path"]).read()

    elif name == "Write":
        # abspath so the URI matches the one the LSP tool builds for the same file.
        file_path = os.path.abspath(tool_args["file_path"])
        # Creates the file, or overwrites it. write_text closes it, so it's saved before we notify.
        Path(file_path).write_text(tool_args["content"])
        extension = os.path.splitext(file_path)[1]
        if session.client and extension in session.client.extension_to_language:
            sync_document(session, file_path, tool_args["content"])
        return "File written"

    elif name == "Bash":
        # No sandbox and no timeout. The model can run any command on this machine.
        tool_result = subprocess.run(
            tool_args["command"], shell=True, capture_output=True, text=True
        )
        # Include stderr so the model sees error messages and can fix its command.
        tool_content = tool_result.stdout + tool_result.stderr
        # Commands like `mkdir` print nothing. Send a placeholder so the model doesn't get an empty result.
        if not tool_content:
            tool_content = "Command executed successfully"
        return tool_content

    elif name == "Skill":
        skill_name = tool_args["name"]
        skill_args = tool_args.get("args", "")
        # Rebuild the "/name args" form so the model's call reuses the same expander as user-typed slash commands.
        bodies = expand_skills(f"/{skill_name} {skill_args}")
        if bodies:
            skill_path = os.path.join(SKILLS_DIR, skill_name, "SKILL.md")
            front = open(skill_path).read().split("---", 2)[1]
            meta = yaml.safe_load(front)
            context = meta.get("context")
            if context == "fork":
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

        # Already open (from an earlier lookup or a Write)? The server's copy is current, skip.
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
            # includeDeclaration: also return the definition itself, not only its uses.
            params["context"] = {"includeDeclaration": True}
            locations = session.client.request("textDocument/references", params)
            if not locations:
                return "No references found"

            # Group by file. Dicts keep insertion order, so files stay in the server's order.
            by_file = {}
            for location in locations:
                path = os.path.relpath(Path.from_uri(location["uri"]))
                start = location["range"]["start"]
                line = f"  Line {start['line'] + 1}:{start['character'] + 1}"
                by_file.setdefault(path, []).append(line)

            lines = [f"Found {len(locations)} references across {len(by_file)} files:"]
            for path, refs in by_file.items():
                lines += ["", f"{path}:", *refs]
            return "\n".join(lines)

        result = session.client.request("textDocument/definition", params)

        # ponytail: assumes a single Location; lists, empty results and server errors aren't handled yet
        path = os.path.relpath(Path.from_uri(result["uri"]))
        start = result["range"]["start"]
        return f"Defined in {path}:{start['line'] + 1}:{start['character'] + 1}"

    return f"Unknown tool: {name}"


# Runs the agent loop over the given messages and returns the model's final answer.
# main() calls it with the main conversation; a forked skill calls it again
# with a fresh list holding only the skill body (a subagent).
def run_agent(session, conv_history):
    client = OpenAI(api_key=API_KEY, base_url=BASE_URL, max_retries=8)
    tools = TOOLS + [LSP_TOOL] if session.client else TOOLS

    # Agent loop: ask model -> run requested tools -> repeat until model answers without tool calls (final response).
    while True:
        chat = client.chat.completions.create(
            model=MODEL,
            messages=conv_history,
            tools=tools,
        )
        if not chat.choices or len(chat.choices) == 0:
            raise RuntimeError("no choices in response")

        # The API requires every "tool" message to come after the assistant message
        # that requested it, so this must be appended before the tool results.
        model_response = chat.choices[0].message
        conv_history.append(model_response.model_dump())  # Converts the SDK's pydantic object into a dict.

        if model_response.tool_calls:
            # The model can request several tools in one turn.
            # Run each one and append one "tool" message per call.
            for tool_call in model_response.tool_calls:
                # Arguments arrive as a JSON *string* ({"file_path": "a.txt"}).
                tool_args = json.loads(tool_call.function.arguments)
                tool_content = run_tool(session, tool_call.function.name, tool_args)
                conv_history.append(
                    {"role": "tool", "tool_call_id": tool_call.id, "content": tool_content}
                )

            # Before the next model request, attach any new problems the server found
            # to the latest tool result. They can be in files the model never touched.
            if session.client:
                feedback = new_diagnostics(session)
                if feedback:
                    conv_history[-1]["content"] += "\n\n" + feedback
        else:
            return model_response.content


# Builds the starting message list for the main conversation:
# the skill catalog as a system message, then the user's prompt (or its expanded skill bodies).
def build_conversation(prompt):
    skill_lines = list_skills()
    skill_prompt = "You have access to the following skills:\n\n" + "\n".join(skill_lines)
    skill_prompt += (
        "\n\nIf a skill matches the user's request, call the Skill tool with its name\n"
        "and follow the instructions it returns."
    )
    filled_bodies = expand_skills(prompt)

    # The conversation history is the model's only memory.
    # Every request re-sends the whole list.
    #   system    - instructions for the model
    #   user      - what the human asked
    #   assistant - the model's replies (text and/or tool calls)
    #   tool      - results of the tools we ran on the model's behalf
    if filled_bodies:
        conv_history = []
        for body in filled_bodies:
            conv_history.append({"role": "user", "content": body})
    else:
        conv_history = [{"role": "user", "content": prompt}]

    if skill_lines:
        # The system message goes first, so insert it at index 0.
        conv_history.insert(0, {"role": "system", "content": skill_prompt})
    return conv_history


def main():
    p = argparse.ArgumentParser()
    p.add_argument("-p", required=True)
    args = p.parse_args()  # args.p now holds the prompt string

    if not API_KEY:
        raise RuntimeError("OPENROUTER_API_KEY is not set.")

    session = LSPSession(LSPClient.from_environment())
    if session.client:
        print("LSP client connected", file=sys.stderr)

    conv_history = build_conversation(args.p)

    # Progress log. It goes to stderr so stdout contains only the final answer
    print("Haiku generating the response...", file=sys.stderr)
    answer = run_agent(session, conv_history)
    print(answer)


if __name__ == "__main__":
    main()
