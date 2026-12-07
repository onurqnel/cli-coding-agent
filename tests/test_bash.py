import time

import pytest

from app import main


def test_timeout_stops_the_shell_and_its_children(monkeypatch):
    monkeypatch.setattr(main, "BASH_TIMEOUT", 1)
    start = time.monotonic()

    # `sleep` runs as a child of the shell and holds the output pipes open.
    with pytest.raises(TimeoutError, match="stopped after 1 seconds"):
        main.run_bash("sleep 30; echo done")

    assert time.monotonic() - start < 5


def test_long_output_keeps_the_start_and_the_end(monkeypatch):
    monkeypatch.setattr(main, "BASH_OUTPUT_LIMIT", 100)
    full = "".join(f"{i}\n" for i in range(1, 1001))

    output = main.run_bash("seq 1 1000")

    assert output.startswith("1\n2\n3\n")
    assert output.endswith("999\n1000\n")
    assert f"[... {len(full) - 100} characters cut ...]" in output


def test_short_output_is_untouched():
    assert main.run_bash("echo hi; echo oops >&2") == "hi\noops\n"
    assert main.run_bash("true") == "Command executed successfully"
