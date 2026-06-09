from __future__ import annotations

import json
import os
from typing import Any
from urllib.error import URLError, HTTPError
from urllib.request import Request, urlopen


class OllamaClient:
    def __init__(
        self,
        base_url: str | None = None,
        model: str | None = None,
        enabled: bool | None = None,
        timeout_seconds: int = 20,
    ) -> None:
        self.base_url = base_url or os.getenv("OLLAMA_BASE_URL", "http://127.0.0.1:11434")
        self.model = model or os.getenv("OLLAMA_MODEL", "llama3.1:8b")
        env_enabled = os.getenv("OLLAMA_ENABLED", "false").lower() == "true"
        self.enabled = env_enabled if enabled is None else enabled
        self.timeout_seconds = int(os.getenv("OLLAMA_TIMEOUT_SECONDS", str(timeout_seconds)))

    def generate_json(self, prompt: str) -> dict[str, Any]:
        if not self.enabled:
            raise RuntimeError("Ollama is disabled.")

        payload = {
            "model": self.model,
            "prompt": prompt,
            "stream": False,
            "format": "json",
        }
        request = Request(
            url=f"{self.base_url}/api/generate",
            data=json.dumps(payload).encode("utf-8"),
            headers={"Content-Type": "application/json"},
            method="POST",
        )

        try:
            with urlopen(request, timeout=self.timeout_seconds) as response:
                body = response.read().decode("utf-8")
        except (URLError, HTTPError, TimeoutError) as exc:
            raise RuntimeError(f"Failed to reach Ollama: {exc}") from exc

        parsed = json.loads(body)
        response_text = parsed.get("response", "{}")
        try:
            return json.loads(response_text)
        except json.JSONDecodeError as exc:
            raise RuntimeError(f"Ollama returned non-JSON response: {response_text}") from exc
