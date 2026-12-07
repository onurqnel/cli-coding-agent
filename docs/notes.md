# Notes

Background on how the agent in `app/main.py` works. The code comments only cover the non-obvious decisions; this file explains the concepts behind them.

## Agent loop

`run_agent` sends the conversation to the model, runs every tool the model asks for, appends the results and asks again. It stops when the model replies without any tool calls. That reply is the final answer, and `main` prints it to stdout.

The model can request several tools in one turn. Each request has an id, and each result goes back as its own `tool` message carrying that `tool_call_id`, so the model can match results to requests. The arguments of a tool call arrive as a JSON string, not a dict, so they are parsed with `json.loads` before use. The SDK returns the assistant message as a pydantic object; `model_dump()` turns it into a plain dict that can be appended to the history and sent again.

The API is stateless. The message list is the model's only memory, and every request re-sends the whole list.

## Message roles

- `system`: instructions for the model. Here it holds the skill catalog when any skills exist, and it always goes first.
- `user`: what the human asked, or the expanded body of a slash-command skill.
- `assistant`: the model's replies, which hold text, tool calls or both.
- `tool`: the result of a tool the agent ran for the model.

Order matters. A `tool` message must come after the `assistant` message that requested it, which is why the assistant message is appended before the tool results.

## Skills

A skill is a folder `.claude/skills/<name>/` with a `SKILL.md` inside. The file starts with YAML frontmatter between `---` lines (`name`, `description` and an optional `context`), and the instructions follow.

Skills are loaded lazily. The system prompt only lists each skill's name and description, which keeps it short no matter how many skills exist. The body is read from disk when the skill is used, either by the user typing `/name args` or by the model calling the `Skill` tool. Both paths go through `expand_skills`.

Arguments fill placeholders in the body: `$ARGUMENTS` is all of them joined by spaces, and `$ARGUMENTS[0]` or `$0` is a single one.

A skill with `context: fork` runs as a subagent. It gets a new conversation that holds only the skill body, runs its own agent loop, and only its final answer returns to the parent conversation. This keeps the parent's history small. The subagent still shares the parent's language server session, because the documents are already open on the server.

## LSP

The Language Server Protocol lets the agent ask a real language server about code, for example where a symbol is defined or where it is used. Here the server sits behind an HTTP bridge at `LSP_URL`. `app/lsp_client.py` only moves JSON over HTTP, and the document state lives in `main.py`.

The server names files by `file://` URIs, built with `Path.as_uri()` and read back with `Path.from_uri()`. Positions are 0-based in LSP. The model works 1-based, like an editor, so every position is converted on the way in and on the way out.

The server keeps its own copy of each file. The first time we send a file, it goes as `textDocument/didOpen` at version 1. Later edits go as `textDocument/didChange` with a higher version each time. Every change sends the whole text ("full sync"), so there are no ranges to compute.

Diagnostics (errors and warnings) don't come back as the reply to an edit. The server analyses files in the background and later pushes `textDocument/publishDiagnostics` notifications. The bridge queues them, and the agent reads the queue after each round of tool calls. Every read returns a cursor, and the next read starts from that cursor so it only returns newer notifications. Each report replaces the previous one for that file, and an empty list means the file is clean. A report carrying an older version number describes an outdated copy, so it is ignored.

`textDocument/references` is called with `includeDeclaration: true`, so the definition itself is listed along with its uses.
