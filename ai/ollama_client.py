"""Minimal local-only Ollama HTTP client using Python's standard library."""

import ipaddress
import json
import os
from urllib.error import HTTPError, URLError
from urllib.parse import urlsplit
from urllib.request import Request, urlopen


class OllamaUnavailableError(RuntimeError):
    """Raised when Ollama cannot serve a local chat request."""


def _validate_local_url(url: str) -> str:
    parsed = urlsplit(url)
    if parsed.scheme != "http" or not parsed.hostname:
        raise ValueError("Ollama must use a local http:// URL.")
    hostname = parsed.hostname.lower()
    is_localhost = hostname == "localhost"
    try:
        is_loopback_ip = ipaddress.ip_address(hostname).is_loopback
    except ValueError:
        is_loopback_ip = False
    if not (is_localhost or is_loopback_ip):
        raise ValueError("For privacy, Ollama must run on this computer (loopback URL only).")
    return url.rstrip("/")


class OllamaClient:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        timeout: float = 60,
    ) -> None:
        self.base_url = _validate_local_url(
            base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        )
        self.model = model or os.getenv("OLLAMA_MODEL", "llama3.2:3b")
        self.timeout = timeout

    def chat(
        self,
        messages: list[dict[str, str]],
        tools: list[dict] | None = None,
    ) -> dict:
        payload: dict = {"model": self.model, "messages": messages, "stream": False}
        if tools:
            payload["tools"] = tools
        request = Request(
            f"{self.base_url}/api/chat",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urlopen(request, timeout=self.timeout) as response:
                body = json.loads(response.read().decode("utf-8"))
        except HTTPError as exc:
            details = exc.read().decode("utf-8", errors="replace")
            raise OllamaUnavailableError(
                f"Ollama returned HTTP {exc.code}: {details or exc.reason}"
            ) from exc
        except (URLError, TimeoutError, OSError, json.JSONDecodeError) as exc:
            raise OllamaUnavailableError(
                "Ollama could not be reached. Start Ollama and make sure the selected model "
                f"({self.model}) is available locally. Details: {exc}"
            ) from exc

        message = body.get("message")
        if not isinstance(message, dict):
            raise OllamaUnavailableError("Ollama returned an unexpected chat response.")
        return message
