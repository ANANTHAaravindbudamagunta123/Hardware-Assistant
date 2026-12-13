"""Strict allow-list for the assistant's read-only hardware tools."""

from collections.abc import Callable
from typing import Any

from hardware.collector import get_os_info, get_system_summary
from hardware.cpu import get_cpu_info
from hardware.gpu import get_gpu_info
from hardware.memory import get_memory_info
from hardware.storage import get_storage_info


class InvalidToolRequest(ValueError):
    """Raised when a model requests a tool outside the explicit allow-list."""


class ToolRegistry:
    def __init__(self) -> None:
        self._tools: dict[str, Callable[[], Any]] = {
            "get_cpu_info": get_cpu_info,
            "get_memory_info": get_memory_info,
            "get_storage_info": get_storage_info,
            "get_gpu_info": get_gpu_info,
            "get_os_info": get_os_info,
            "get_system_summary": get_system_summary,
        }

    @property
    def names(self) -> tuple[str, ...]:
        return tuple(self._tools)

    def definitions(self) -> list[dict[str, Any]]:
        """Return fixed Ollama-compatible function declarations (no arguments)."""
        descriptions = {
            "get_cpu_info": "Read CPU model, cores, architecture, frequency, and usage.",
            "get_memory_info": "Read installed, available, used memory and utilization.",
            "get_storage_info": "Read mounted filesystem capacity and utilization.",
            "get_gpu_info": "Read detected GPU adapters or a reason detection is unavailable.",
            "get_os_info": "Read the local operating system, version, architecture, and uptime.",
            "get_system_summary": "Read a complete hardware and operating-system summary for this computer.",
        }
        return [
            {
                "type": "function",
                "function": {
                    "name": name,
                    "description": descriptions[name],
                    "parameters": {
                        "type": "object",
                        "properties": {},
                        "required": [],
                        "additionalProperties": False,
                    },
                },
            }
            for name in self._tools
        ]

    def call(self, name: str, arguments: Any = None) -> Any:
        if name not in self._tools:
            raise InvalidToolRequest(f"Tool is not allow-listed: {name}")
        if arguments not in (None, {}):
            raise InvalidToolRequest(f"{name} accepts no arguments.")
        return self._tools[name]()
