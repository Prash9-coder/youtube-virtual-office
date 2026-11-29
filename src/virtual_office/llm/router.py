"""Unified LLM router prioritizing local Ollama with deterministic demo fallback."""

from __future__ import annotations

import threading
from typing import Any

from ..config import OfficeConfig
from .ollama_client import OllamaClient


class LLMRouter:
    """Routes agent inference calls to local Ollama or offline demo mode."""

    def __init__(self, config: OfficeConfig) -> None:
        self.config = config
        self.ollama = OllamaClient(
            base_url=config.ollama_base_url,
            timeout_sec=config.ollama_timeout_sec,
        )
        self._lock = threading.Lock()
        self.total_calls = 0
        self.ollama_calls = 0
        self.demo_calls = 0

    def status_snapshot(self) -> dict[str, Any]:
        installed = self.ollama.list_models()
        reachable = len(installed) > 0 or self.ollama.is_available()
        active_mode = (
            "ollama"
            if (self.config.llm_provider == "ollama" or (self.config.llm_provider == "auto" and reachable))
            else "demo"
        )
        return {
            "configured_provider": self.config.llm_provider,
            "active_backend": active_mode,
            "ollama_url": self.config.ollama_base_url,
            "ollama_reachable": reachable,
            "installed_models": installed,
            "models": {
                "strategist": self.config.strategist_model,
                "tutor": self.config.tutor_model,
                "editor": self.config.editor_model,
            },
            "stats": {
                "total_calls": self.total_calls,
                "ollama_calls": self.ollama_calls,
                "demo_calls": self.demo_calls,
            },
        }

    def should_use_ollama(self) -> bool:
        if self.config.llm_provider == "demo":
            return False
        if self.config.llm_provider == "ollama":
            return True
        return self.ollama.is_available() and len(self.ollama.list_models()) > 0

    def chat_json(
        self,
        role: str,
        system_prompt: str,
        user_prompt: str,
        fallback_fn: Any,
        temperature: float = 0.2,
    ) -> tuple[dict[str, Any], str]:
        """Run JSON generation via Ollama if configured/available, else call fallback_fn."""
        model_map = {
            "strategist": self.config.strategist_model,
            "tutor": self.config.tutor_model,
            "editor": self.config.editor_model,
        }
        model = model_map.get(role, self.config.strategist_model)

        with self._lock:
            self.total_calls += 1

        if self.should_use_ollama():
            try:
                data = self.ollama.chat_json(
                    model=model,
                    system_prompt=system_prompt,
                    user_prompt=user_prompt,
                    temperature=temperature,
                )
                with self._lock:
                    self.ollama_calls += 1
                return data, f"ollama:{self.ollama.resolve_model(model)}"
            except Exception:
                if self.config.llm_provider == "ollama":
                    raise

        with self._lock:
            self.demo_calls += 1
        return fallback_fn(), "offline-demo-engine"
