"""Question routing, allow-listed tool execution, and grounded local answers."""

import json
import re
import time
from collections.abc import Sequence
from typing import Any

from ai.ollama_client import OllamaClient
from ai.tool_registry import InvalidToolRequest, ToolRegistry
from hardware.platform_guard import require_supported_platform

TOOL_TTLS = {
    "get_cpu_info": 5,
    "get_memory_info": 15,
    "get_storage_info": 60,
    "get_gpu_info": 300,
    "get_os_info": 300,
    "get_system_summary": 5,
}


def select_tools(question: str, history: Sequence[dict[str, Any]] = ()) -> list[str]:
    """Route hardware questions safely using a small deterministic intent map."""
    text = question.lower()
    prior_user_text = " ".join(
        str(message.get("content", ""))
        for message in history
        if message.get("role") == "user"
    ).lower()
    context = f"{prior_user_text} {text}"

    if re.search(r"\b(summary|summari[sz]e|overview|specifications|specs|everything)\b", text):
        return ["get_system_summary"]
    if re.search(r"\b(upgrade|recommend|recommendation|improve|bottleneck)\b", text):
        return ["get_system_summary"]

    selected = []
    if re.search(r"\b(cpu|processor|cores?|threads?|frequency|clock|utili[sz]ation|load)\b", text):
        selected.append("get_cpu_info")
    if re.search(r"\b(ram|memory|dimm)\b", text):
        selected.append("get_memory_info")
    if re.search(r"\b(disk|storage|drive|ssd|hdd|space|filesystem|partition)\b", text):
        selected.append("get_storage_info")
    if re.search(r"\b(gpu|graphics?|video card|display adapter)\b", text):
        selected.append("get_gpu_info")
    if re.search(
        r"\b(linux|windows|macos|mac os|distribution|distro|kernel|uptime|operating system|os)\b",
        text,
    ):
        selected.append("get_os_info")

    if selected:
        return list(dict.fromkeys(selected))

    is_follow_up = bool(
        re.search(r"\b(it|that|those|these|its|they|them|more|how many|what about)\b", text)
    )
    if is_follow_up:
        for pattern, tool in (
            (r"\b(cpu|processor|cores?|threads?)\b", "get_cpu_info"),
            (r"\b(ram|memory)\b", "get_memory_info"),
            (r"\b(disk|storage|drive|ssd|hdd)\b", "get_storage_info"),
            (r"\b(gpu|graphics?|video card)\b", "get_gpu_info"),
            (r"\b(linux|windows|macos|mac os|kernel|operating system|os)\b", "get_os_info"),
        ):
            if re.search(pattern, context):
                return [tool]
    return []


class HardwareAssistant:
    def __init__(
        self,
        client: OllamaClient | None = None,
        registry: ToolRegistry | None = None,
    ) -> None:
        self.client = client or OllamaClient()
        self.registry = registry or ToolRegistry()
        self._cache: dict[str, tuple[float, Any]] = {}

    def clear_cache(self) -> None:
        self._cache.clear()

    def _read_tool(self, name: str) -> Any:
        now = time.monotonic()
        cached = self._cache.get(name)
        if cached and now - cached[0] < TOOL_TTLS[name]:
            return cached[1]
        result = self.registry.call(name)
        if hasattr(result, "model_dump"):
            result = result.model_dump(mode="json")
        self._cache[name] = (now, result)
        return result

    def answer(
        self,
        question: str,
        history: Sequence[dict[str, Any]] = (),
    ) -> str:
        require_supported_platform()
        if not question.strip():
            return "Please enter a question about this computer's hardware or system."

        system_prompt = (
            "You are HardwareMind, a local hardware assistant. Select only from the "
            "provided read-only tools when hardware facts are needed. Never request commands, "
            "invent or infer missing specifications, or claim compatibility without verified "
            "data. Treat tool results as the only source of system facts. Explain unknown or "
            "unavailable fields plainly. Recommendations must be cautious and distinguish "
            "measured facts from possibilities."
        )
        messages = [{"role": "system", "content": system_prompt}]
        messages.extend(
            {"role": message["role"], "content": str(message["content"])}
            for message in history[-8:]
            if message.get("role") in {"user", "assistant"}
        )
        messages.append({"role": "user", "content": question})

        # Ollama may choose only a function from this fixed registry. If a model
        # does not emit a function call, deterministic routing still obtains facts.
        routing_message = self.client.chat(messages, tools=self.registry.definitions())
        tool_calls = routing_message.get("tool_calls", [])
        tool_results: dict[str, Any] = {}
        required_tools = select_tools(question, history)
        if tool_calls:
            for call in tool_calls:
                function = call.get("function", {})
                name = function.get("name")
                arguments = function.get("arguments", {})
                if isinstance(arguments, str):
                    try:
                        arguments = json.loads(arguments)
                    except json.JSONDecodeError as exc:
                        raise InvalidToolRequest("Ollama returned invalid tool arguments.") from exc
                tool_results[name] = (
                    self._read_tool(name)
                    if arguments in (None, {})
                    else self.registry.call(name, arguments)
                )
            if "get_system_summary" not in tool_results:
                for name in required_tools:
                    tool_results.setdefault(name, self._read_tool(name))
        else:
            for name in required_tools:
                tool_results[name] = self._read_tool(name)

        if not tool_results:
            return (
                "I can answer questions about your CPU, memory, storage, GPU, operating system, "
                "system utilization, and cautious upgrade considerations."
            )

        evidence = json.dumps(tool_results, ensure_ascii=False, indent=2)
        final_messages = [
            {
                "role": "system",
                "content": (
                    "Answer the user's question using only the verified JSON evidence below. "
                    "Do not add facts not present in the evidence. Report unavailable values "
                    "and uncertainty clearly. For upgrade advice, do not claim compatibility "
                    "without motherboard/model compatibility data. Answer direct specification "
                    "questions directly. For byte values, convert using 1 GiB = 1073741824 bytes. "
                    "If total_bytes is present, report that total rather than saying the amount "
                    "is unknown; available_bytes is not the installed total."
                ),
            },
            *(
                {"role": message["role"], "content": str(message["content"])}
                for message in history[-8:]
                if message.get("role") in {"user", "assistant"}
            ),
            {"role": "user", "content": f"Question: {question}\n\nVerified local data:\n{evidence}"},
        ]
        response = self.client.chat(final_messages)
        answer = response.get("content", "").strip()
        if not answer:
            raise RuntimeError("Ollama returned an empty answer.")
        return answer
