"""Abstraction over LLM providers (Ollama, Claude, OpenAI).

All LLM access goes through this module. Never import ollama, anthropic,
or openai directly — use LLMProvider instead.
"""

import logging
from typing import Optional

import requests

from app.core.settings import AppSettings

logger = logging.getLogger(__name__)


class LLMProvider:
    """Unified interface for local and remote LLM providers."""

    def __init__(self, settings: AppSettings) -> None:
        self._settings = settings

    def is_available(self) -> bool:
        """Check if the configured LLM backend is reachable."""
        try:
            resp = requests.get(
                f"{self._settings.ollama_endpoint}/api/tags", timeout=3
            )
            return resp.status_code == 200
        except requests.ConnectionError:
            logger.warning("Ollama is not reachable at %s", self._settings.ollama_endpoint)
            return False

    def generate(self, prompt: str) -> Optional[str]:
        """Send a prompt to the LLM and return the response text.

        Returns None if the provider is unreachable or errors out.
        """
        try:
            resp = requests.post(
                f"{self._settings.ollama_endpoint}/api/generate",
                json={
                    "model": self._settings.ollama_model,
                    "prompt": prompt,
                    "stream": False,
                },
                timeout=30,
            )
            resp.raise_for_status()
            return resp.json().get("response")
        except (requests.ConnectionError, requests.Timeout):
            logger.warning("LLM request failed — provider unreachable")
            return None
        except requests.HTTPError as e:
            logger.error("LLM request error: %s", e)
            return None
