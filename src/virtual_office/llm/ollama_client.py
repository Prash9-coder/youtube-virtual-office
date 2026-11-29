"""Zero-dependency HTTP client for local Ollama inference."""

from __future__ import annotations

import json
import re
import urllib.error
import urllib.request
from typing import Any


def extract_json_payload(raw_text: str) -> dict[str, Any]:
    """Extract a JSON object from raw model output, stripping markdown fences if present."""
    text = raw_text.strip()
    fence_match = re.search(r"```(?:json)?\s*(\{.*\})\s*```", text, flags=re.DOTALL)
    if fence_match:
        text = fence_match.group(1).strip()
    else:
        first_brace = text.find("{")
        last_brace = text.rfind("}")
        if first_brace != -1 and last_brace > first_brace:
            text = text[first_brace : last_brace + 1]
    return json.loads(text)


class OllamaClient:
    """Talks to a local Ollama server over REST without external SDK dependencies."""

    def __init__(self, base_url: str = "http://localhost:11434", timeout_sec: int = 180) -> None:
        self.base_url = base_url.rstrip("/")
        self.timeout_sec = timeout_sec

    def list_models(self) -> list[str]:
        """Return installed local Ollama model names, or [] if server is unreachable."""
        req = urllib.request.Request(f"{self.base_url}/api/tags", method="GET")
        try:
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                data = json.loads(resp.read().decode("utf-8"))
                return [m["name"] for m in data.get("models", []) if "name" in m]
        except (urllib.error.URLError, TimeoutError, OSError, json.JSONDecodeError):
            return []

    def is_available(self) -> bool:
        try:
            req = urllib.request.Request(f"{self.base_url}/api/tags", method="GET")
            with urllib.request.urlopen(req, timeout=2.0) as resp:
                return resp.status == 200
        except (urllib.error.URLError, TimeoutError, OSError):
            return False

    def resolve_model(self, preferred: str) -> str:
        """Return preferred model if present, else pick the closest available local model."""
        installed = self.list_models()
        if not installed:
            return preferred
        if preferred in installed:
            return preferred
        base_pref = preferred.split(":")[0]
        for candidate in installed:
            if candidate.split(":")[0] == base_pref:
                return candidate
        return installed[0]

    def chat(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.25,
        expect_json: bool = False,
    ) -> str:
        """Execute a single chat completion against Ollama /api/chat."""
        payload: dict[str, Any] = {
            "model": self.resolve_model(model),
            "messages": [
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            "stream": False,
            "keep_alive": "10m",
            "options": {
                "temperature": temperature,
                "num_ctx": 4096,
            },
        }
        if expect_json:
            payload["format"] = "json"

        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            f"{self.base_url}/api/chat",
            data=body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        with urllib.request.urlopen(req, timeout=self.timeout_sec) as resp:
            data = json.loads(resp.read().decode("utf-8"))
        return data.get("message", {}).get("content", "")

    def chat_json(
        self,
        model: str,
        system_prompt: str,
        user_prompt: str,
        temperature: float = 0.2,
    ) -> dict[str, Any]:
        """Request JSON from Ollama and automatically attempt one syntax-repair retry."""
        raw = self.chat(
            model=model,
            system_prompt=system_prompt,
            user_prompt=user_prompt,
            temperature=temperature,
            expect_json=True,
        )
        try:
            return extract_json_payload(raw)
        except json.JSONDecodeError:
            repaired = self.chat(
                model=model,
                system_prompt="You fix malformed JSON. Return ONLY valid JSON object.",
                user_prompt=f"Fix this into valid JSON:\n{raw}",
                temperature=0.0,
                expect_json=True,
            )
            return extract_json_payload(repaired)
