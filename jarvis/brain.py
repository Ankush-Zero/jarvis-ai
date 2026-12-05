"""The Brain: communicates with a local LLM via Ollama's /api/chat endpoint."""

from __future__ import annotations

import json
from typing import Iterator

import requests

from jarvis.config import (
    DEFAULT_MODEL,
    MAX_HISTORY_MESSAGES,
    OLLAMA_BASE_URL,
    SYSTEM_PROMPT,
)


class BrainError(RuntimeError):
    """Raised when the local LLM backend cannot be reached or returns an error."""


class JarvisBrain:
    """Manages conversation memory and chats with a local Ollama model."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = OLLAMA_BASE_URL,
        system_prompt: str = SYSTEM_PROMPT,
        max_history: int = MAX_HISTORY_MESSAGES,
        timeout: int = 120,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.system_prompt = system_prompt
        self.max_history = max_history
        self.timeout = timeout
        self.history: list[dict[str, str]] = []

    def reset(self) -> None:
        """Clear conversation history (short-term memory)."""
        self.history.clear()

    def check_status(self) -> tuple[bool, list[str]]:
        """Check whether Ollama is reachable and return available model names."""
        try:
            response = requests.get(f"{self.base_url}/api/tags", timeout=5)
            response.raise_for_status()
            data = response.json()
            models = [m.get("name", "") for m in data.get("models", []) if m.get("name")]
            return True, models
        except requests.RequestException:
            return False, []

    def _build_messages(self, user_message: str) -> list[dict[str, str]]:
        """Combine system instructions, recent memory, and the new user prompt."""
        recent = self.history[-self.max_history :] if self.max_history > 0 else []
        return [
            {"role": "system", "content": self.system_prompt},
            *recent,
            {"role": "user", "content": user_message},
        ]

    def _record_turn(self, user_message: str, assistant_reply: str) -> None:
        """Save both sides of the turn and trim old turns if needed."""
        self.history.append({"role": "user", "content": user_message})
        self.history.append({"role": "assistant", "content": assistant_reply})
        if self.max_history > 0 and len(self.history) > self.max_history:
            self.history = self.history[-self.max_history :]

    def warm_up(self) -> None:
        """Preload the model into memory so the first chat turn responds immediately."""
        payload = {"model": self.model, "messages": [], "keep_alive": "10m"}
        try:
            response = requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                timeout=self.timeout,
            )
        except requests.ConnectionError as exc:
            raise BrainError(
                f"Cannot connect to Ollama at {self.base_url}. Make sure Ollama is running."
            ) from exc
        except requests.RequestException as exc:
            raise BrainError(f"Failed to warm up model '{self.model}': {exc}") from exc

        if response.status_code != 200:
            raise BrainError(
                f"Ollama returned HTTP {response.status_code}: {response.text.strip()}"
            )

    def chat_stream(self, user_message: str) -> Iterator[str]:
        """Send a message to Ollama and yield reply chunks as they arrive."""
        cleaned = user_message.strip()
        if not cleaned:
            return

        payload = {
            "model": self.model,
            "messages": self._build_messages(cleaned),
            "stream": True,
            "keep_alive": "10m",
        }

        try:
            with requests.post(
                f"{self.base_url}/api/chat",
                json=payload,
                stream=True,
                timeout=self.timeout,
            ) as response:
                if response.status_code != 200:
                    raise BrainError(
                        f"Ollama returned HTTP {response.status_code}: {response.text.strip()}"
                    )

                chunks: list[str] = []
                # chunk_size=None reads network chunks immediately without 512-byte buffering.
                for raw_line in response.iter_lines(chunk_size=None, decode_unicode=True):
                    if not raw_line:
                        continue
                    event = json.loads(raw_line)
                    if "error" in event:
                        raise BrainError(f"Ollama error: {event['error']}")

                    token = event.get("message", {}).get("content", "")
                    if token:
                        chunks.append(token)
                        yield token

                    if event.get("done"):
                        break

                full_reply = "".join(chunks)
                self._record_turn(cleaned, full_reply)
        except requests.ConnectionError as exc:
            raise BrainError(
                f"Cannot connect to Ollama at {self.base_url}. Make sure Ollama is running."
            ) from exc
        except requests.RequestException as exc:
            raise BrainError(f"Request to Ollama failed: {exc}") from exc

    def chat(self, user_message: str) -> str:
        """Convenience helper that collects the streamed reply into one string."""
        return "".join(self.chat_stream(user_message))
