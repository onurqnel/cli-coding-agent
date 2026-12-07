import copy
from types import SimpleNamespace

from openai.types.chat import ChatCompletion

from app import main


# A response in the SDK's real type, so model_dump() behaves as it does in production.
def completion(content=None, tool_calls=None):
    message = {"role": "assistant", "content": content}
    if tool_calls:
        message["tool_calls"] = [
            {"id": call_id, "type": "function", "function": {"name": name, "arguments": arguments}}
            for call_id, name, arguments in tool_calls
        ]
    return ChatCompletion.model_validate({
        "id": "gen-test",
        "object": "chat.completion",
        "created": 0,
        "model": "test-model",
        "choices": [{
            "index": 0,
            "message": message,
            "finish_reason": "tool_calls" if tool_calls else "stop",
        }],
    })


# Every client, a forked subagent's too, answers from `responses` in order.
# Returns the message list of each request, copied when it was sent.
def fake_api(monkeypatch, responses):
    requests = []

    def create(messages, **kwargs):
        requests.append(copy.deepcopy(messages))
        return responses.pop(0)

    class FakeOpenAI:
        def __init__(self, **kwargs):
            self.chat = SimpleNamespace(completions=SimpleNamespace(create=create))

    monkeypatch.setattr(main, "OpenAI", FakeOpenAI)
    return requests


def run(prompt):
    history = [{"role": "user", "content": prompt}]
    answer = main.run_agent(main.LSPSession(None), history)
    return answer, history


def tool_results(history):
    return [message for message in history if message["role"] == "tool"]


def test_read_then_answer(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "hello.txt").write_text("hi there")
    requests = fake_api(monkeypatch, [
        completion(tool_calls=[("call_1", "Read", '{"file_path": "hello.txt"}')]),
        completion("It says hi there."),
    ])

    answer, history = run("What's in hello.txt?")

    assert answer == "It says hi there."
    assert [message["role"] for message in history] == ["user", "assistant", "tool", "assistant"]
    assert history[1]["tool_calls"][0]["id"] == "call_1"
    assert history[2] == {"role": "tool", "tool_call_id": "call_1", "content": "hi there"}
    # The second request carried the tool result back to the model.
    assert requests[1] == history[:3]


def test_missing_file_becomes_an_error_result(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    fake_api(monkeypatch, [
        completion(tool_calls=[("call_1", "Read", '{"file_path": "x.py"}')]),
        completion("There is no x.py."),
    ])

    answer, history = run("Read x.py")

    assert answer == "There is no x.py."
    [result] = tool_results(history)
    assert result["tool_call_id"] == "call_1"
    assert result["content"] == (
        "Error: FileNotFoundError: [Errno 2] No such file or directory: 'x.py'"
    )


def test_invalid_arguments_still_get_one_result_per_call(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    (tmp_path / "hello.txt").write_text("hi there")
    fake_api(monkeypatch, [
        completion(tool_calls=[
            ("call_1", "Read", '{"file_path": '),
            ("call_2", "Read", '{"file_path": "hello.txt"}'),
        ]),
        completion("Done."),
    ])

    answer, history = run("Read hello.txt")

    assert answer == "Done."
    results = tool_results(history)
    assert [result["tool_call_id"] for result in results] == ["call_1", "call_2"]
    assert results[0]["content"].startswith("Error: JSONDecodeError: ")
    assert results[1]["content"] == "hi there"


def test_fork_skill_runs_in_a_fresh_history(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    skill = tmp_path / ".claude" / "skills" / "summarize"
    skill.mkdir(parents=True)
    (skill / "SKILL.md").write_text(
        "---\nname: summarize\ndescription: Summarize\ncontext: fork\n---\nSummarize $ARGUMENTS.\n"
    )
    requests = fake_api(monkeypatch, [
        completion(tool_calls=[("call_1", "Skill", '{"name": "summarize", "args": "the repo"}')]),
        completion("Short summary."),  # the subagent's final answer
        completion("Here it is."),
    ])

    answer, history = run("Summarize the repo")

    # The subagent saw only the skill body, nothing from the main conversation.
    [sub_message] = requests[1]
    assert sub_message["role"] == "user"
    assert sub_message["content"].startswith("Skill: summarize")
    assert sub_message["content"].endswith("Summarize the repo.")
    # Only its summary reached the main conversation.
    assert len(history) == 4
    assert history[2] == {
        "role": "tool",
        "tool_call_id": "call_1",
        "content": "Skill summarize ran in a separate context and returned: Short summary.",
    }
    assert answer == "Here it is."
