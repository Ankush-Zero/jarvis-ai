"""PC Navigation & Smart Web Search tools for Jarvis."""

from __future__ import annotations

import os
import re
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable

_SKIP_DIRS = {".git", "node_modules", "__pycache__", "venv", ".venv", "AppData"}
_NOISE_WORDS = {"folder", "file", "files", "document", "doc", "docx", "ppt", "pptx", "pdf"}


def _get_search_roots(location: str = "all", home_dir: Path | None = None) -> list[Path]:
    """Return user directories to search based on a friendly location name."""
    home = home_dir or Path.home()
    workspace = Path("workspace")
    folder_map = {
        "documents": home / "Documents",
        "docs": home / "Documents",
        "downloads": home / "Downloads",
        "desktop": home / "Desktop",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
        "workspace": workspace,
        "home": home,
    }
    key = location.strip().lower()
    if key in folder_map:
        return [folder_map[key]] if folder_map[key].exists() else []

    roots = [
        workspace,
        home / "Desktop",
        home / "Documents",
        home / "Downloads",
        home / "Pictures",
        home / "Music",
        home / "Videos",
    ]
    return [r for r in roots if r.exists()]


def _query_tokens(query: str) -> list[str]:
    """Split a query into meaningful lowercase search tokens."""
    tokens = [t for t in re.split(r"[\s_.\-/]+", query.strip().lower()) if t]
    meaningful = [t for t in tokens if t not in _NOISE_WORDS]
    return meaningful or tokens


def _matches_query(name: str, tokens: list[str]) -> bool:
    """Return True if all search tokens appear in the normalized file or folder name."""
    normalized = re.sub(r"[_.\-]+", " ", name.lower())
    return all(tok in normalized for tok in tokens)


def find_on_pc(
    query: str,
    location: str = "all",
    open_first: bool = False,
    home_dir: Path | None = None,
) -> str:
    """Search for matching files or folders in workspace, Documents, Desktop, Downloads, etc."""
    tokens = _query_tokens(query)
    if not tokens:
        return "Please provide a folder or file name to search for."

    roots = _get_search_roots(location, home_dir=home_dir)
    if not roots:
        return f"Could not find location '{location}' on your PC."

    matches: list[Path] = []
    max_matches = 15

    for root in roots:
        for current_root, dirs, files in os.walk(root):
            dirs[:] = [d for d in dirs if d not in _SKIP_DIRS and not d.startswith(".")]
            current_path = Path(current_root)

            for d_name in dirs:
                if _matches_query(d_name, tokens):
                    matches.append((current_path / d_name).resolve())
                    if len(matches) >= max_matches:
                        break
            if len(matches) >= max_matches:
                break

            for f_name in files:
                if _matches_query(f_name, tokens):
                    matches.append((current_path / f_name).resolve())
                    if len(matches) >= max_matches:
                        break
            if len(matches) >= max_matches:
                break
        if len(matches) >= max_matches:
            break

    if not matches:
        return f"No files or folders matching '{query}' were found in {location}."

    if open_first and hasattr(os, "startfile"):
        try:
            os.startfile(str(matches[0]))  # type: ignore[attr-defined]
            return f"Opened: {matches[0]}"
        except OSError as exc:
            return f"Found {matches[0]}, but could not open it: {exc}"

    listed = "\n".join(f"- {m}" for m in matches)
    return f"Found {len(matches)} match(es) for '{query}':\n{listed}"


def open_user_path(path: str, home_dir: Path | None = None) -> str:
    """Open a folder or file inside the user's home directory or workspace/."""
    raw = path.strip()
    if not raw:
        return "Please provide a folder or file path to open."

    home = (home_dir or Path.home()).resolve()
    ws = Path("workspace").resolve()
    shortcut_roots = {
        "documents": home / "Documents",
        "downloads": home / "Downloads",
        "desktop": home / "Desktop",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
        "workspace": ws,
    }
    target = shortcut_roots.get(raw.lower(), Path(raw)).resolve()

    if not (target.is_relative_to(home) or target.is_relative_to(ws)):
        return "Access denied: Jarvis can only open folders/files inside your user directory or workspace/."

    if not target.exists():
        return f"Path does not exist: {target}"

    if hasattr(os, "startfile"):
        os.startfile(str(target))  # type: ignore[attr-defined]
        return f"Opened: {target}"
    return f"Verified path exists: {target}"


def search_youtube(query: str) -> str:
    """Open YouTube in the browser and search for a topic, creator, or video."""
    cleaned = query.strip()
    if not cleaned:
        webbrowser.open("https://www.youtube.com")
        return "Opened YouTube."

    url = f"https://www.youtube.com/results?search_query={urllib.parse.quote_plus(cleaned)}"
    webbrowser.open(url)
    return f"Opened YouTube search for '{cleaned}'."


PC_NAV_TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "find_on_pc": find_on_pc,
    "open_user_path": open_user_path,
    "search_youtube": search_youtube,
}

PC_NAV_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "find_on_pc",
            "description": "Find files or folders in Documents, Desktop, Downloads, Pictures, Music, or Videos, and optionally open the first match.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "Folder or file name to search for."},
                    "location": {
                        "type": "string",
                        "description": "Where to search: 'all', 'documents', 'desktop', 'downloads', 'pictures', 'music', or 'videos'.",
                    },
                    "open_first": {
                        "type": "boolean",
                        "description": "Set true to immediately open the first matching folder or file.",
                    },
                },
                "required": ["query"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_user_path",
            "description": "Open a folder or file inside your user folders (e.g. 'documents', 'downloads', 'desktop', or a full path found by find_on_pc).",
            "parameters": {
                "type": "object",
                "properties": {
                    "path": {"type": "string", "description": "Folder shortcut or full path inside your user directory."}
                },
                "required": ["path"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_youtube",
            "description": "Open YouTube in the browser and search for a specific video, channel, song, or person.",
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {"type": "string", "description": "What to search for on YouTube."}
                },
                "required": ["query"],
            },
        },
    },
]
