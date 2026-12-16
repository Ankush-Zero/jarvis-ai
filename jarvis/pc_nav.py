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


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "on"}
    return bool(value)


def _dedupe_existing(paths: list[Path]) -> list[Path]:
    seen: set[Path] = set()
    result: list[Path] = []
    for p in paths:
        if not p.exists():
            continue
        resolved = p.resolve()
        if resolved not in seen:
            seen.add(resolved)
            result.append(p)
    return result


def _get_search_roots(location: str = "all", home_dir: Path | None = None) -> list[Path]:
    """Return user directories to search based on a friendly location name."""
    home = home_dir or Path.home()
    onedrive = home / "OneDrive"
    workspace = Path("workspace")
    folder_map: dict[str, list[Path]] = {
        "documents": [home / "Documents", onedrive / "Documents"],
        "docs": [home / "Documents", onedrive / "Documents"],
        "downloads": [home / "Downloads"],
        "desktop": [home / "Desktop", onedrive / "Desktop"],
        "pictures": [home / "Pictures", onedrive / "Pictures"],
        "music": [home / "Music"],
        "videos": [home / "Videos"],
        "workspace": [workspace],
        "home": [home],
    }
    key = (location or "all").strip().lower()
    if key in folder_map:
        return _dedupe_existing(folder_map[key])

    roots = [
        workspace,
        home / "Desktop",
        onedrive / "Desktop",
        home / "Documents",
        onedrive / "Documents",
        home / "Downloads",
        home / "Pictures",
        onedrive / "Pictures",
        home / "Music",
        home / "Videos",
    ]
    return _dedupe_existing(roots)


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
    seen: set[Path] = set()
    max_collect = 40
    max_matches = 15

    for root in roots:
        for current_root, dirs, files in os.walk(root):
            dirs[:] = sorted(d for d in dirs if d not in _SKIP_DIRS and not d.startswith("."))
            current_path = Path(current_root)

            for d_name in dirs:
                if _matches_query(d_name, tokens):
                    resolved = (current_path / d_name).resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        matches.append(resolved)
                        if len(matches) >= max_collect:
                            break
            if len(matches) >= max_collect:
                break

            for f_name in sorted(files):
                if _matches_query(f_name, tokens):
                    resolved = (current_path / f_name).resolve()
                    if resolved not in seen:
                        seen.add(resolved)
                        matches.append(resolved)
                        if len(matches) >= max_collect:
                            break
            if len(matches) >= max_collect:
                break
        if len(matches) >= max_collect:
            break

    if not matches:
        return f"No files or folders matching '{query}' were found in {location}."

    joined_query = " ".join(tokens)
    matches.sort(
        key=lambda p: (
            0 if re.sub(r"[_.\-]+", " ", p.stem.lower()) == joined_query else 1,
            len(p.name),
        )
    )
    matches = matches[:max_matches]

    if _as_bool(open_first) and hasattr(os, "startfile"):
        try:
            os.startfile(str(matches[0]))  # type: ignore[attr-defined]
            return f"Opened: {matches[0]}"
        except OSError as exc:
            return f"Found {matches[0]}, but could not open it: {exc}"

    listed = "\n".join(f"- {m}" for m in matches)
    return f"Found {len(matches)} match(es) for '{query}':\n{listed}"


def open_user_path(path: str, home_dir: Path | None = None) -> str:
    """Open a folder or file inside the user's home directory or workspace/."""
    raw = str(path or "").strip()
    if not raw:
        return "Please provide a folder or file path to open."

    home = (home_dir or Path.home()).resolve()
    ws = Path("workspace").resolve()
    shortcut_roots = {
        "documents": home / "Documents",
        "docs": home / "Documents",
        "downloads": home / "Downloads",
        "desktop": home / "Desktop",
        "pictures": home / "Pictures",
        "music": home / "Music",
        "videos": home / "Videos",
        "workspace": ws,
        "home": home,
    }
    lower = raw.lower()
    if lower in shortcut_roots:
        target = shortcut_roots[lower].resolve()
    else:
        candidate = Path(raw).expanduser() if raw.startswith("~") else Path(raw)
        if candidate.is_absolute() or raw.startswith(("/", "\\")):
            target = candidate.resolve()
        else:
            # Try CWD, workspace/, home/, and OneDrive/ for relative paths
            rel_candidates = [
                candidate,
                ws / candidate,
                home / candidate,
                home / "OneDrive" / candidate,
            ]
            if len(candidate.parts) > 1 and candidate.parts[0].lower() == "workspace":
                rel_candidates.insert(1, ws / Path(*candidate.parts[1:]))
            target = candidate.resolve()
            for opt in rel_candidates:
                resolved_opt = opt.resolve()
                if (resolved_opt.is_relative_to(home) or resolved_opt.is_relative_to(ws)) and resolved_opt.exists():
                    target = resolved_opt
                    break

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
                        "description": "Where to search: 'all', 'workspace', 'documents', 'desktop', 'downloads', 'pictures', 'music', or 'videos'.",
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
