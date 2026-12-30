"""The Brain: communicates with a local LLM via Ollama's /api/chat endpoint."""

from __future__ import annotations

import json
from typing import Any, Callable, Iterator

import requests

from jarvis.config import (
    DEFAULT_MODEL,
    MAX_HISTORY_MESSAGES,
    OLLAMA_BASE_URL,
    SYSTEM_PROMPT,
)
from jarvis.emotion import MoodProfile, detect_emotion
from jarvis.memory import PersistentMemory
from jarvis.tools import TOOL_DEFINITIONS, TOOL_NAME_ALIASES, execute_tool

ToolCallback = Callable[[str, dict[str, Any], str], None]


class BrainError(RuntimeError):
    """Raised when the local LLM backend cannot be reached or returns an error."""


class JarvisBrain:
    """Manages conversation memory, tool calling, and chats with a local Ollama model."""

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        base_url: str = OLLAMA_BASE_URL,
        system_prompt: str = SYSTEM_PROMPT,
        max_history: int = MAX_HISTORY_MESSAGES,
        timeout: int = 120,
        tools: list[dict[str, Any]] | None = None,
        tool_executor: Callable[[str, dict[str, Any]], str] = execute_tool,
        memory: PersistentMemory | None = None,
    ) -> None:
        self.model = model
        self.base_url = base_url.rstrip("/")
        self.system_prompt = system_prompt
        self.max_history = max_history
        self.timeout = timeout
        self.tools = TOOL_DEFINITIONS if tools is None else tools
        self.tool_executor = tool_executor
        self.memory = memory or PersistentMemory()
        self.last_mood: MoodProfile = detect_emotion("")
        self.history: list[dict[str, Any]] = []

    def reset(self) -> None:
        """Clear conversation history (short-term memory)."""
        self.history.clear()

    def set_model(self, model_name: str) -> str:
        """Switch the active Ollama model used for subsequent requests."""
        cleaned = str(model_name or "").strip()
        if not cleaned:
            raise BrainError("Model name cannot be empty.")
        self.model = cleaned
        return self.model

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

    def _build_messages(self, user_message: str) -> list[dict[str, Any]]:
        """Combine system instructions, persistent memory, mood context, and history."""
        self.last_mood = detect_emotion(user_message)
        system_parts = [self.system_prompt]
        memory_block = self.memory.format_for_prompt()
        if memory_block:
            system_parts.append(memory_block)
        system_parts.append(
            f"[Detected user emotional tone: {self.last_mood.mood}. {self.last_mood.tone_hint}]"
        )

        recent = self.history[-self.max_history :] if self.max_history > 0 else []
        return [
            {"role": "system", "content": "\n\n".join(system_parts)},
            *recent,
            {"role": "user", "content": user_message},
        ]

    def _record_turn(
        self,
        user_message: str,
        assistant_reply: str,
        extra_messages: list[dict[str, Any]] | None = None,
    ) -> None:
        """Save a completed turn (including any tool rounds) and trim at user boundaries."""
        if not assistant_reply.strip() and not extra_messages:
            return
        self.history.append({"role": "user", "content": user_message})
        if extra_messages:
            self.history.extend(extra_messages)
        if assistant_reply.strip():
            self.history.append({"role": "assistant", "content": assistant_reply})
        if self.max_history > 0 and len(self.history) > self.max_history:
            trimmed = self.history[-self.max_history :]
            while trimmed and trimmed[0].get("role") != "user":
                trimmed.pop(0)
            self.history = trimmed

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

    def _stream_once(
        self,
        messages: list[dict[str, Any]],
        include_tools: bool = True,
    ) -> Iterator[tuple[str, list[dict[str, Any]]]]:
        """Run one streaming /api/chat round, yielding (text_chunk, tool_calls)."""
        payload: dict[str, Any] = {
            "model": self.model,
            "messages": messages,
            "stream": True,
            "keep_alive": "10m",
        }
        if include_tools and self.tools:
            payload["tools"] = self.tools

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

                collected_tool_calls: list[dict[str, Any]] = []
                for raw_line in response.iter_lines(chunk_size=None, decode_unicode=True):
                    if not raw_line:
                        continue
                    event = json.loads(raw_line)
                    if "error" in event:
                        raise BrainError(f"Ollama error: {event['error']}")

                    message = event.get("message", {})
                    token = message.get("content", "")
                    if token:
                        yield token, []

                    if message.get("tool_calls"):
                        collected_tool_calls.extend(message["tool_calls"])

                    if event.get("done"):
                        if collected_tool_calls:
                            yield "", collected_tool_calls
                        break
        except requests.ConnectionError as exc:
            raise BrainError(
                f"Cannot connect to Ollama at {self.base_url}. Make sure Ollama is running."
            ) from exc
        except requests.RequestException as exc:
            raise BrainError(f"Request to Ollama failed: {exc}") from exc

    def _valid_tool_names(self) -> set[str]:
        """Return the set of tool names currently registered on this brain."""
        names: set[str] = set()
        for tool in self.tools:
            fn = tool.get("function") if isinstance(tool, dict) else None
            if isinstance(fn, dict) and fn.get("name"):
                names.add(str(fn["name"]))
        return names

    @staticmethod
    def _coerce_tool_call_dict(
        obj: dict[str, Any],
        valid_tool_names: set[str],
    ) -> dict[str, Any] | None:
        """Convert a parsed JSON dict into an Ollama tool_call entry if it names a real tool."""
        fn_block = obj.get("function") if isinstance(obj.get("function"), dict) else obj
        raw_name = fn_block.get("name")
        if not isinstance(raw_name, str):
            return None
        name = raw_name if raw_name in valid_tool_names else TOOL_NAME_ALIASES.get(raw_name, "")
        if not name or name not in valid_tool_names:
            return None
        if "arguments" not in fn_block and "parameters" not in fn_block and len(fn_block) > 1:
            return None

        raw_args = fn_block.get("arguments", fn_block.get("parameters", {}))
        if isinstance(raw_args, str):
            try:
                raw_args = json.loads(raw_args)
            except json.JSONDecodeError:
                raw_args = {}
        args = raw_args if isinstance(raw_args, dict) else {}
        return {"function": {"name": name, "arguments": args}}

    @classmethod
    def _extract_text_tool_calls(
        cls,
        text: str,
        valid_tool_names: set[str],
    ) -> list[dict[str, Any]]:
        """Parse fallback text/JSON tool calls emitted by models like qwen2.5-coder."""
        if not text or not valid_tool_names:
            return []

        decoder = json.JSONDecoder()
        calls: list[dict[str, Any]] = []
        idx = 0
        length = len(text)
        while idx < length:
            if text[idx] == "{":
                try:
                    obj, end_idx = decoder.raw_decode(text, idx)
                except json.JSONDecodeError:
                    idx += 1
                    continue
                if isinstance(obj, dict):
                    call = cls._coerce_tool_call_dict(obj, valid_tool_names)
                    if call is not None:
                        calls.append(call)
                        idx = end_idx
                        continue
            idx += 1
        return calls

    def chat_stream(
        self,
        user_message: str,
        on_tool_call: ToolCallback | None = None,
        max_tool_rounds: int = 3,
        cancel_event: Any | None = None,
    ) -> Iterator[str]:
        """Send a message, execute any requested tools, and yield reply chunks."""
        cleaned = user_message.strip()
        if not cleaned:
            return

        messages = self._build_messages(cleaned)
        final_chunks: list[str] = []
        turn_tool_messages: list[dict[str, Any]] = []
        valid_tools = self._valid_tool_names()

        for round_idx in range(max_tool_rounds + 1):
            round_text: list[str] = []
            tool_calls: list[dict[str, Any]] = []
            allow_tools = round_idx < max_tool_rounds
            pending = ""
            holding_potential_tool = False

            for token, calls in self._stream_once(messages, include_tools=allow_tools):
                if cancel_event is not None and cancel_event.is_set():
                    return
                if token:
                    round_text.append(token)
                    if allow_tools:
                        pending += token
                        stripped = pending.lstrip()
                        if not holding_potential_tool and (
                            stripped.startswith(("{", "[", "<", "`"))
                            or "```" in pending
                            or "<tool_call" in pending
                            or '{"name"' in pending
                            or '{"function"' in pending
                        ):
                            holding_potential_tool = True

                        if not holding_potential_tool:
                            final_chunks.append(pending)
                            yield pending
                            pending = ""
                    else:
                        final_chunks.append(token)
                        yield token
                if calls:
                    tool_calls.extend(calls)

            full_round_text = "".join(round_text)
            if allow_tools and not tool_calls and full_round_text:
                tool_calls = self._extract_text_tool_calls(full_round_text, valid_tools)

            if pending and not tool_calls:
                final_chunks.append(pending)
                yield pending

            if not tool_calls:
                break

            if final_chunks and not "".join(final_chunks).endswith(("\n", " ")):
                final_chunks.append("\n\n")
                yield "\n\n"

            assistant_tool_msg = {
                "role": "assistant",
                "content": "",
                "tool_calls": tool_calls,
            }
            messages.append(assistant_tool_msg)
            turn_tool_messages.append(assistant_tool_msg)

            for call in tool_calls:
                if cancel_event is not None and cancel_event.is_set():
                    return
                fn = call.get("function", {})
                tool_name = str(fn.get("name", ""))
                raw_args = fn.get("arguments", {})
                if isinstance(raw_args, str):
                    try:
                        raw_args = json.loads(raw_args)
                    except json.JSONDecodeError:
                        raw_args = {}
                args = raw_args if isinstance(raw_args, dict) else {}

                result = self.tool_executor(tool_name, args)
                if on_tool_call is not None:
                    on_tool_call(tool_name, args, result)

                tool_msg = {"role": "tool", "content": result}
                messages.append(tool_msg)
                turn_tool_messages.append(tool_msg)

        # Fallback: if the model returned zero tokens and zero tool calls, retry once without tools.
        if not "".join(final_chunks).strip():
            for token, _calls in self._stream_once(messages, include_tools=False):
                if cancel_event is not None and cancel_event.is_set():
                    return
                if token:
                    final_chunks.append(token)
                    yield token

        self._record_turn(cleaned, "".join(final_chunks), extra_messages=turn_tool_messages)

    def chat(
        self,
        user_message: str,
        on_tool_call: ToolCallback | None = None,
    ) -> str:
        """Convenience helper that collects the streamed reply into one string."""
        return "".join(self.chat_stream(user_message, on_tool_call=on_tool_call))
