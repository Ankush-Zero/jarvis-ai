"""Persistent long-term memory stored locally in data/memory.json."""

from __future__ import annotations

import json
from datetime import datetime
from pathlib import Path
from typing import Any

DEFAULT_MEMORY_PATH = Path("data") / "memory.json"


class PersistentMemory:
    """Stores user facts and preferences across sessions."""

    def __init__(self, path: Path = DEFAULT_MEMORY_PATH) -> None:
        self.path = path

    def load(self) -> list[dict[str, str]]:
        """Load saved memories from disk."""
        if not self.path.exists():
            return []
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError):
            return []
        if not isinstance(raw, list):
            return []
        return [
            {"fact": str(item["fact"]), "created_at": str(item.get("created_at", ""))}
            for item in raw
            if isinstance(item, dict) and item.get("fact")
        ]

    def _save(self, entries: list[dict[str, str]]) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(json.dumps(entries, indent=2), encoding="utf-8")

    def remember(self, fact: str) -> str:
        """Save a new fact if it isn't already remembered."""
        cleaned = fact.strip()
        if not cleaned:
            return "Cannot remember an empty fact."

        entries = self.load()
        if any(item["fact"].lower() == cleaned.lower() for item in entries):
            return f"I already remember that: {cleaned}"

        entries.append(
            {
                "fact": cleaned,
                "created_at": datetime.now().strftime("%Y-%m-%d %H:%M"),
            }
        )
        self._save(entries)
        return f"Remembered: {cleaned}"

    def list_memories(self) -> str:
        """Return a numbered human-readable list of remembered facts."""
        entries = self.load()
        if not entries:
            return "No saved memories yet."
        lines = [f"{idx}. {item['fact']}" for idx, item in enumerate(entries, start=1)]
        return "\n".join(lines)

    def forget(self, target: str) -> str:
        """Remove a memory by 1-based index or matching text."""
        cleaned = target.strip()
        if not cleaned:
            return "Specify a memory number or keyword to forget."

        entries = self.load()
        if not entries:
            return "No saved memories to forget."

        if cleaned.isdigit():
            idx = int(cleaned) - 1
            if 0 <= idx < len(entries):
                removed = entries.pop(idx)
                self._save(entries)
                return f"Forgot memory: {removed['fact']}"
            return f"No memory at index {cleaned}."

        lower = cleaned.lower()
        remaining = [item for item in entries if lower not in item["fact"].lower()]
        if len(remaining) == len(entries):
            return f"No memory matched '{cleaned}'."
        self._save(remaining)
        return f"Forgot {len(entries) - len(remaining)} matching memory entry(s)."

    def format_for_prompt(self) -> str:
        """Format memories for injection into the LLM system prompt."""
        entries = self.load()
        if not entries:
            return ""
        bullets = "\n".join(f"- {item['fact']}" for item in entries)
        return f"Long-term facts you remember about Ankush:\n{bullets}"
