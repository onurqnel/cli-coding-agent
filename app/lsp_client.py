"""HTTP transport to a language server bridge at $LSP_URL, the LSP tool schema, and the
helpers that keep a Session's open documents and diagnostics in sync with the server."""

import json
import os
import urllib.error
import urllib.request
from pathlib import Path


class LSPClient:
    @classmethod
    def from_environment(cls):
        # Empty counts as off, so LSP_URL= on the command line overrides one set in .env.
        if not os.environ.get("LSP_URL"):
            return None
        return cls()

    def __init__(self):
        self.url = os.environ["LSP_URL"]
        self.extension_to_language = self.call("configuration", {})["extensionToLanguage"]

    def call(self, action, payload):
        request = urllib.request.Request(
            self.url + "/" + action,
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
        )
        try:
            with urllib.request.urlopen(request, timeout=10) as response:
                return json.load(response)
        except urllib.error.HTTPError as error:
            raise RuntimeError(error.read().decode("utf-8")) from error

    def request(self, method, params):
        return self.call("request", {"method": method, "params": params})

    def notify(self, method, params):
        return self.call("notify", {"method": method, "params": params})

    def notifications(self, after=0, timeout_ms=0):
        return self.call("notifications", {"after": after, "timeoutMs": timeout_ms})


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
