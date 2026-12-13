from urllib.error import URLError

import pytest

from ai.assistant import HardwareAssistant, select_tools
from ai.ollama_client import OllamaClient, OllamaUnavailableError
from ai.tool_registry import InvalidToolRequest, ToolRegistry


def test_tool_registry_rejects_unknown_and_parameterized_calls():
    registry = ToolRegistry()

    with pytest.raises(InvalidToolRequest, match="not allow-listed"):
        registry.call("run_shell_command")
    with pytest.raises(InvalidToolRequest, match="accepts no arguments"):
        registry.call("get_cpu_info", {"command": "unsafe"})


def test_ollama_reports_unavailable(monkeypatch):
    def fail(*args, **kwargs):
        raise URLError("connection refused")

    monkeypatch.setattr("ai.ollama_client.urlopen", fail)

    with pytest.raises(OllamaUnavailableError, match="Start Ollama"):
        OllamaClient().chat([{"role": "user", "content": "hello"}])


def test_ollama_rejects_non_local_endpoint():
    with pytest.raises(ValueError, match="loopback"):
        OllamaClient(base_url="http://example.com:11434")


def test_ollama_default_model_uses_local_three_billion_parameter_tag(monkeypatch):
    monkeypatch.delenv("OLLAMA_MODEL", raising=False)

    assert OllamaClient().model == "llama3.2:3b"


@pytest.mark.parametrize(
    ("question", "expected"),
    [
        ("What processor do I have?", ["get_cpu_info"]),
        ("How much RAM is installed?", ["get_memory_info"]),
        ("How much disk space is free?", ["get_storage_info"]),
        ("Does my computer have a GPU?", ["get_gpu_info"]),
        ("What Linux distribution am I using?", ["get_os_info"]),
        ("What Windows version am I using?", ["get_os_info"]),
        ("What macOS version is installed?", ["get_os_info"]),
        ("Summarize my system", ["get_system_summary"]),
    ],
)
def test_natural_language_question_routing(question, expected):
    assert select_tools(question) == expected


def test_follow_up_uses_previous_topic():
    history = [{"role": "user", "content": "What processor do I have?"}]

    assert select_tools("How many cores does it have?", history) == ["get_cpu_info"]


def test_assistant_calls_only_registry_tool_and_uses_evidence(monkeypatch):
    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "Linux")

    class FakeClient:
        def __init__(self):
            self.calls = 0

        def chat(self, messages, tools=None):
            self.calls += 1
            if tools:
                return {
                    "tool_calls": [
                        {"function": {"name": "get_cpu_info", "arguments": {}}}
                    ]
                }
            return {"content": "Your processor has 8 logical cores."}

    assistant = HardwareAssistant(client=FakeClient())
    monkeypatch.setattr(
        assistant.registry,
        "_tools",
        {"get_cpu_info": lambda: {"model": "Test CPU", "logical_cores": 8}},
    )

    answer = assistant.answer("How many cores does my processor have?")

    assert "8 logical cores" in answer


def test_assistant_rejects_model_tool_outside_registry(monkeypatch):
    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "Linux")

    class FakeClient:
        def chat(self, messages, tools=None):
            return {"tool_calls": [{"function": {"name": "shell", "arguments": {}}}]}

    with pytest.raises(InvalidToolRequest, match="not allow-listed"):
        HardwareAssistant(client=FakeClient()).answer("Inspect my system")


def test_model_tool_choice_cannot_omit_question_required_data(monkeypatch):
    monkeypatch.setattr("hardware.platform_guard.platform.system", lambda: "Linux")

    class FakeClient:
        final_messages = None

        def chat(self, messages, tools=None):
            if tools:
                return {"tool_calls": [{"function": {"name": "get_gpu_info", "arguments": {}}}]}
            self.final_messages = messages
            return {"content": "The data is available."}

    client = FakeClient()
    assistant = HardwareAssistant(client=client)
    monkeypatch.setattr(
        assistant.registry,
        "_tools",
        {
            "get_gpu_info": lambda: {"status": "detected"},
            "get_memory_info": lambda: {"total_bytes": 2048},
        },
    )

    assistant.answer("How much memory is installed?")

    evidence = client.final_messages[-1]["content"]
    assert '"get_gpu_info"' in evidence
    assert '"get_memory_info"' in evidence
