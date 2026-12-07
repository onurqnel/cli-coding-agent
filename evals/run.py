"""Runs the eval tasks and prints a markdown table of pass rates, tokens, cost and time.

    uv run evals/run.py [--tasks NAME ...] [--repeat N] [--no-lsp]

Each run copies a task's repo/ into a fresh temp folder, runs ./agent.sh there with the task's
prompt, then runs the task's check.sh in that folder. The agent never sees check.sh.
The model comes from OPENROUTER_MODEL (the environment wins over .env).
Standard library only.
"""

import argparse
import json
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
TASKS_DIR = ROOT / "evals" / "tasks"
RESULTS_DIR = ROOT / "evals" / "results"
AGENT_TIMEOUT = 600  # seconds for one agent run
CHECK_TIMEOUT = 120  # seconds for one check.sh


# Returns (exit code, stdout, stderr); the exit code is None on timeout.
def run(command, cwd, env, timeout):
    # Own process group, so a timeout kills uv and the Python process it started, not just uv.
    # ponytail: Bash commands the agent started run in their own groups and can outlive a killed
    # agent; fine for these small tasks, use a container per run if tasks ever start servers.
    with subprocess.Popen(
        command,
        cwd=cwd,
        env=env,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    ) as process:
        try:
            stdout, stderr = process.communicate(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            return None, "", f"timed out after {timeout} seconds"
    return process.returncode, stdout, stderr


def run_task(task, env):
    with tempfile.TemporaryDirectory(prefix=f"eval-{task.name}-") as tmp:
        workdir = Path(tmp) / "repo"
        shutil.copytree(task / "repo", workdir)
        # Outside the working copy, so the agent's files and the stats can't mix.
        stats_path = Path(tmp) / "stats.json"
        prompt = (task / "prompt.txt").read_text().strip()

        start = time.monotonic()
        exit_code, answer, log = run(
            [ROOT / "agent.sh", "-p", prompt, "--stats", stats_path], workdir, env, AGENT_TIMEOUT
        )
        seconds = time.monotonic() - start

        check_code, check_out, check_err = run(["sh", task / "check.sh"], workdir, env, CHECK_TIMEOUT)
        # Missing when the agent was killed before it could write it.
        stats = json.loads(stats_path.read_text()) if stats_path.exists() else {}

    return {
        "task": task.name,
        "passed": check_code == 0,
        "seconds": round(seconds, 1),
        "agent_exit_code": exit_code,
        **stats,
        # Tails only, to see why a run failed without storing whole transcripts.
        "answer": answer[-2000:],
        "agent_stderr": log[-2000:],
        "check_output": (check_out + check_err)[-2000:],
    }


def average(values):
    values = [value for value in values if value is not None]
    return sum(values) / len(values) if values else None


def print_table(results):
    by_task = {}
    for result in results:
        by_task.setdefault(result["task"], []).append(result)
    rows = list(by_task.items())
    if len(rows) > 1:
        rows.append(("**all**", results))

    print("| task | passed | avg tokens | avg cost | avg time |")
    print("|---|---|---|---|---|")
    for name, runs in rows:
        passed = sum(run["passed"] for run in runs)
        tokens = average(
            run["prompt_tokens"] + run["completion_tokens"] for run in runs if "prompt_tokens" in run
        )
        cost = average(run.get("cost") for run in runs)
        seconds = average(run["seconds"] for run in runs)
        print(
            f"| {name} | {passed}/{len(runs)} ({passed / len(runs):.0%}) "
            f"| {'-' if tokens is None else f'{tokens:,.0f}'} "
            f"| {'-' if cost is None else f'{cost:.4f}'} "
            f"| {seconds:.0f}s |"
        )


def main():
    p = argparse.ArgumentParser(description="Run the agent on the eval tasks.")
    p.add_argument("--tasks", nargs="+", metavar="NAME", help="only tasks whose name contains NAME")
    p.add_argument("--repeat", type=int, default=1, metavar="N", help="run each task N times")
    p.add_argument("--no-lsp", action="store_true", help="run without the language server")
    args = p.parse_args()

    tasks = sorted(path for path in TASKS_DIR.iterdir() if (path / "check.sh").exists())
    if args.tasks:
        tasks = [task for task in tasks if any(name in task.name for name in args.tasks)]
    if not tasks:
        sys.exit("No tasks match.")

    env = dict(os.environ)
    if args.no_lsp:
        # Empty rather than removed: agent.sh loads .env, which only fills in unset variables.
        env["LSP_URL"] = ""

    RESULTS_DIR.mkdir(exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
    results_path = RESULTS_DIR / f"{stamp}.jsonl"

    results = []
    total = len(tasks) * args.repeat
    with results_path.open("w") as results_file:
        for repeat in range(args.repeat):
            for task in tasks:
                result = {"run": repeat + 1, **run_task(task, env)}
                results.append(result)
                # One line per run, written as it finishes, so a stopped eval keeps what it has.
                results_file.write(json.dumps(result) + "\n")
                results_file.flush()
                print(
                    f"[{len(results)}/{total}] {task.name}: "
                    f"{'PASS' if result['passed'] else 'FAIL'} in {result['seconds']:.0f}s",
                    file=sys.stderr,
                )

    models = sorted({str(result.get("model")) for result in results})
    lsp = sorted({str(result.get("lsp")) for result in results})
    print(f"Model: {', '.join(models)}. LSP connected: {', '.join(lsp)}. Results: {results_path}\n")
    print_table(results)


if __name__ == "__main__":
    main()
