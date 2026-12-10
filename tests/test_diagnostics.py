from app import lsp_client, main


class FakeLSP:
    extension_to_language = {".py": "python"}

    def __init__(self):
        self.queue = []  # notifications the server has pushed so far
        self.sent = []  # (method, params) the agent sent
        self.reads = []  # the `after` cursor of each read

    def notify(self, method, params):
        self.sent.append((method, params))

    def notifications(self, after=0, timeout_ms=0):
        self.reads.append(after)
        return {"notifications": self.queue[after:], "cursor": len(self.queue)}

    def report(self, uri, version, *issues):
        diagnostics = [
            {"range": {"start": {"line": line, "character": character}}, "message": message}
            for line, character, message in issues
        ]
        self.queue.append({
            "method": "textDocument/publishDiagnostics",
            "params": {"uri": uri, "version": version, "diagnostics": diagnostics},
        })


# Writes app.py through the Write tool, so the server has it open at version 1.
def open_file(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    lsp = FakeLSP()
    session = main.Session(lsp)
    main.run_tool(session, "Write", {"file_path": "app.py", "content": "x = 1\n"})
    [uri] = session.document_versions
    return lsp, session, uri


def test_positions_are_converted_to_one_based(tmp_path, monkeypatch):
    lsp, session, uri = open_file(tmp_path, monkeypatch)
    lsp.report(uri, 1, (0, 4, "boom"))

    feedback = lsp_client.new_diagnostics(session)

    assert "app.py:\n  [Line 1:5] boom" in feedback
    assert feedback.startswith("<new-diagnostics>")


def test_report_about_an_older_version_is_skipped(tmp_path, monkeypatch):
    lsp, session, uri = open_file(tmp_path, monkeypatch)
    main.run_tool(session, "Write", {"file_path": "app.py", "content": "x = 2\n"})
    assert lsp.sent[-1][0] == "textDocument/didChange"

    lsp.report(uri, 1, (0, 0, "stale"))
    assert lsp_client.new_diagnostics(session) == ""

    lsp.report(uri, 2, (0, 0, "current"))
    assert "current" in lsp_client.new_diagnostics(session)


def test_report_without_a_version_counts_as_current(tmp_path, monkeypatch):
    lsp, session, uri = open_file(tmp_path, monkeypatch)
    lsp.report(uri, None, (0, 0, "current"))

    assert "current" in lsp_client.new_diagnostics(session)


def test_issues_already_reported_are_not_repeated(tmp_path, monkeypatch):
    lsp, session, uri = open_file(tmp_path, monkeypatch)
    lsp.report(uri, 1, (0, 0, "first"))
    assert "first" in lsp_client.new_diagnostics(session)

    lsp.report(uri, 1, (0, 0, "first"), (2, 0, "second"))
    feedback = lsp_client.new_diagnostics(session)

    assert "second" in feedback
    assert "first" not in feedback


def test_empty_report_clears_the_files_issues(tmp_path, monkeypatch):
    lsp, session, uri = open_file(tmp_path, monkeypatch)
    lsp.report(uri, 1, (0, 0, "broken"))
    assert "broken" in lsp_client.new_diagnostics(session)

    lsp.report(uri, 1)
    assert lsp_client.new_diagnostics(session) == ""
    assert session.last_diagnostics[uri] == []

    # Fixed, then broken again: that's a new issue worth reporting.
    lsp.report(uri, 1, (0, 0, "broken"))
    assert "broken" in lsp_client.new_diagnostics(session)


def test_cursor_moves_past_skipped_notifications(tmp_path, monkeypatch):
    lsp, session, uri = open_file(tmp_path, monkeypatch)
    lsp.queue.append({"method": "window/logMessage", "params": {"message": "hi"}})
    lsp.report(uri, 0, (0, 0, "stale"))

    assert lsp_client.new_diagnostics(session) == ""
    assert session.notification_cursor == 2

    lsp_client.new_diagnostics(session)
    assert lsp.reads == [0, 2]
