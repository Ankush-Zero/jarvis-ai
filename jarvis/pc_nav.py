"""PC Navigation, User Folder Access (Documents/Desktop/Downloads), & Smart Web Search tools for Jarvis."""

from __future__ import annotations

import os
import re
import urllib.parse
import webbrowser
from pathlib import Path
from typing import Any, Callable

_SKIP_DIRS = {".git", "node_modules", "__pycache__", "venv", ".venv", "AppData"}
_NOISE_WORDS = {"folder", "file", "files", "document", "doc", "docx", "ppt", "pptx", "pdf"}
_JARVIS_PACKAGE_DIR = Path(__file__).resolve().parent
_JARVIS_REPO_DIR = _JARVIS_PACKAGE_DIR.parent
_PROTECTED_ROOT_FILES = {
    "main.py",
    "requirements.txt",
    "start_jarvis_cli.bat",
    "start_jarvis_web.bat",
}


class UserPathError(ValueError):
    """Raised when a path escapes allowed user/workspace directories or targets Jarvis source code."""


def is_protected_jarvis_path(target: Path) -> bool:
    """Return True if target points inside Jarvis's own source code or core launcher files."""
    resolved = target.resolve()
    return (
        resolved.is_relative_to(_JARVIS_PACKAGE_DIR)
        or resolved.is_relative_to(_JARVIS_REPO_DIR / "tests")
        or (resolved.parent == _JARVIS_REPO_DIR and resolved.name.lower() in _PROTECTED_ROOT_FILES)
    )


def _get_shortcut_candidates(key: str, home: Path, ws: Path) -> list[Path] | None:
    """Return candidate directories for a friendly folder shortcut."""
    onedrive = home / "OneDrive"
    mapping: dict[str, list[Path]] = {
        "desktop": [home / "Desktop", onedrive / "Desktop"],
        "documents": [home / "Documents", onedrive / "Documents"],
        "docs": [home / "Documents", onedrive / "Documents"],
        "my documents": [home / "Documents", onedrive / "Documents"],
        "onedrive_documents": [onedrive / "Documents"],
        "onedrive documents": [onedrive / "Documents"],
        "downloads": [home / "Downloads"],
        "pictures": [home / "Pictures", onedrive / "Pictures"],
        "music": [home / "Music"],
        "videos": [home / "Videos"],
        "workspace": [ws],
        "home": [home],
    }
    return mapping.get(key.strip().lower())


def _resolve_shortcut_dir(key: str, home: Path, ws: Path) -> Path | None:
    """Resolve a friendly folder shortcut like 'desktop' or 'documents'."""
    candidates = _get_shortcut_candidates(key, home, ws)
    if not candidates:
        return None
    for option in candidates:
        if option.exists():
            return option
    return candidates[0]


def resolve_user_target_path(
    filename: str,
    location: str = "",
    *,
    home_dir: Path | None = None,
    workspace_dir: Path | None = None,
    must_exist: bool = False,
    allow_write: bool = False,
    default_to_workspace: bool = True,
) -> Path:
    """Safely resolve a path inside user folders (Documents, Desktop, etc.) or workspace/.

    When ``must_exist=True`` and ``location`` is a shortcut with multiple candidates
    (such as ``documents`` -> ``Documents`` and ``OneDrive\\Documents``), both locations
    are checked so Jarvis can seamlessly open, read, and edit files in either folder.
    """
    raw = str(filename or "").strip().strip('"').strip("'")
    if not raw:
        raise UserPathError("Please provide a filename or path.")

    home = (home_dir or Path.home()).resolve()
    ws = (workspace_dir if workspace_dir is not None else Path("workspace")).resolve()
    loc_key = str(location or "").strip().lower()

    candidate = Path(raw).expanduser() if raw.startswith("~") else Path(raw)
    target: Path

    if candidate.is_absolute() or raw.startswith(("/", "\\")):
        target = candidate.resolve()
    elif loc_key:
        candidates = _get_shortcut_candidates(loc_key, home, ws)
        parts = list(candidate.parts)
        if len(parts) > 1 and parts[0].lower() in {
            loc_key,
            "documents" if loc_key in {"docs", "my documents"} else loc_key,
        }:
            candidate = Path(*parts[1:])

        if candidates:
            resolved_opts = [(opt.resolve() / candidate).resolve() for opt in candidates]
            if must_exist:
                target = next((opt for opt in resolved_opts if opt.exists()), resolved_opts[0])
            else:
                target = next((opt for opt in resolved_opts if opt.parent.exists()), resolved_opts[0])
        else:
            target = (home / location.strip() / candidate).resolve()
    else:
        parts = list(candidate.parts)
        shortcut_candidates = (
            _get_shortcut_candidates(parts[0], home, ws) if len(parts) > 1 else None
        )
        if shortcut_candidates:
            sub = Path(*parts[1:])
            resolved_opts = [(opt.resolve() / sub).resolve() for opt in shortcut_candidates]
            if must_exist:
                target = next((opt for opt in resolved_opts if opt.exists()), resolved_opts[0])
            else:
                target = next((opt for opt in resolved_opts if opt.parent.exists()), resolved_opts[0])
        elif must_exist:
            search_opts = [
                (ws / candidate).resolve(),
                (home / "Documents" / candidate).resolve(),
                (home / "OneDrive" / "Documents" / candidate).resolve(),
                (home / candidate).resolve(),
                (home / "OneDrive" / candidate).resolve(),
            ]
            target = next((opt for opt in search_opts if opt.exists()), search_opts[0])
        else:
            base = ws if default_to_workspace else (home / "Documents").resolve()
            target = (base / candidate).resolve()

    if not (target.is_relative_to(home) or target.is_relative_to(ws)):
        raise UserPathError(
            "Access denied: Jarvis can only access files inside your user directory "
            "(Documents, Desktop, Downloads, etc.) or workspace/."
        )

    if allow_write and is_protected_jarvis_path(target):
        raise UserPathError(
            "Access denied: Jarvis cannot overwrite its own source code. "
            "Use Documents, Desktop, Downloads, or workspace/."
        )

    return target


def format_display_path(target: Path, workspace_dir: Path | None = None) -> str:
    """Format a path cleanly as workspace/... when inside workspace, otherwise full path."""
    ws = (workspace_dir if workspace_dir is not None else Path("workspace")).resolve()
    resolved = target.resolve()
    if resolved.is_relative_to(ws):
        return f"workspace/{resolved.relative_to(ws).as_posix()}"
    return str(resolved)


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


def list_user_folder(
    location: str = "documents",
    subfolder: str = "",
    home_dir: Path | None = None,
) -> str:
    """List folders and files inside Documents (including OneDrive Documents), Desktop, Downloads, etc."""
    home = (home_dir or Path.home()).resolve()
    ws = Path("workspace").resolve()
    loc = str(location or "documents").strip()
    sub = str(subfolder or "").strip()

    if sub:
        try:
            roots = [
                resolve_user_target_path(
                    sub,
                    location=loc,
                    home_dir=home,
                    workspace_dir=ws,
                    must_exist=True,
                )
            ]
        except UserPathError as exc:
            return str(exc)
    else:
        shortcut_opts = _get_shortcut_candidates(loc.lower(), home, ws)
        if shortcut_opts:
            roots = _dedupe_existing(shortcut_opts)
            if not roots:
                return f"Folder '{loc}' does not exist yet."
        else:
            try:
                roots = [
                    resolve_user_target_path(
                        loc,
                        home_dir=home,
                        workspace_dir=ws,
                        must_exist=True,
                    )
                ]
            except UserPathError as exc:
                return str(exc)

    sections: list[str] = []
    for root in roots:
        if not root.exists():
            sections.append(f"Path does not exist: {root}")
            continue
        if not root.is_dir():
            sections.append(f"Not a folder: {root}")
            continue

        entries = sorted(
            (e for e in root.iterdir() if e.name not in _SKIP_DIRS and not e.name.startswith(".")),
            key=lambda p: (not p.is_dir(), p.name.lower()),
        )
        if not entries:
            sections.append(f"{root}: (empty)")
            continue
        shown = entries[:60]
        lines = [f"- {'[DIR] ' if e.is_dir() else ''}{e.name}" for e in shown]
        if len(entries) > 60:
            lines.append(f"... ({len(entries) - 60} more item(s))")
        sections.append(f"Contents of {root}:\n" + "\n".join(lines))

    return "\n\n".join(sections)


def open_user_path(path: str, home_dir: Path | None = None) -> str:
    """Open a folder or file inside the user's home directory or workspace/."""
    raw = str(path or "").strip()
    if not raw:
        return "Please provide a folder or file path to open."

    home = (home_dir or Path.home()).resolve()
    ws = Path("workspace").resolve()
    lower = raw.lower()

    shortcut = _resolve_shortcut_dir(lower, home, ws)
    if shortcut is not None:
        target = shortcut.resolve()
    else:
        try:
            target = resolve_user_target_path(
                raw,
                home_dir=home,
                workspace_dir=ws,
                must_exist=True,
            )
        except UserPathError as exc:
            return str(exc)

    if not target.exists():
        return f"Path does not exist: {target}"

    if hasattr(os, "startfile"):
        os.startfile(str(target))  # type: ignore[attr-defined]
        return f"Opened: {target}"
    return f"Verified path exists: {target}"


def create_user_file(
    filename: str,
    content: str = "",
    location: str = "",
    home_dir: Path | None = None,
) -> str:
    """Create or write a text/code file safely inside user folders (Desktop, Documents, etc.) or workspace/."""
    try:
        target = resolve_user_target_path(
            filename,
            location=location,
            home_dir=home_dir,
            allow_write=True,
            default_to_workspace=True,
        )
    except UserPathError as exc:
        return str(exc)

    if target.exists() and target.is_dir():
        return f"Cannot create file '{target.name}' because a folder with that name already exists."

    text = "" if content is None else str(content)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    return f"Created file: {target} ({len(text)} characters)."


def read_user_file(
    filename: str,
    location: str = "documents",
    home_dir: Path | None = None,
) -> str:
    """Read a text/code file (or delegate .docx/.pptx/.pdf) from Documents, Desktop, Downloads, or workspace/."""
    try:
        target = resolve_user_target_path(
            filename,
            location=location,
            home_dir=home_dir,
            must_exist=True,
        )
    except UserPathError as exc:
        return str(exc)

    if not target.exists() or not target.is_file():
        return f"File '{filename}' was not found (checked {target})."

    suffix = target.suffix.lower()
    if suffix == ".pdf":
        from jarvis.doc_tools import read_pdf_text

        return read_pdf_text(str(target), home_dir=home_dir)
    if suffix == ".docx":
        from jarvis.doc_tools import read_word_doc

        return read_word_doc(str(target), home_dir=home_dir)
    if suffix == ".pptx":
        from jarvis.doc_tools import read_powerpoint

        return read_powerpoint(str(target), home_dir=home_dir)

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:4096]:
        return f"File '{target.name}' is binary and cannot be read as plain text."

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("cp1252", errors="replace")
    text = text.replace("\r\n", "\n").replace("\r", "\n")

    if len(text) > 12000:
        return text[:12000] + "\n... (file truncated)"
    return text


def edit_user_file(
    filename: str,
    find_text: str = "",
    replace_text: str = "",
    append_text: str = "",
    location: str = "documents",
    home_dir: Path | None = None,
) -> str:
    """Edit an existing text/code file in Documents, Desktop, Downloads, or workspace/."""
    try:
        target = resolve_user_target_path(
            filename,
            location=location,
            home_dir=home_dir,
            must_exist=True,
            allow_write=True,
        )
    except UserPathError as exc:
        return str(exc)

    if not target.exists() or not target.is_file():
        return f"File '{filename}' was not found (checked {target})."

    suffix = target.suffix.lower()
    if suffix == ".docx":
        from jarvis.doc_tools import edit_word_doc

        return edit_word_doc(
            str(target),
            append_text=append_text,
            find_text=find_text,
            replace_text=replace_text,
            home_dir=home_dir,
        )
    if suffix == ".pptx":
        from jarvis.doc_tools import edit_powerpoint

        return edit_powerpoint(
            str(target),
            find_text=find_text,
            replace_text=replace_text,
            append_slides=append_text,
            home_dir=home_dir,
        )

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:4096]:
        return f"File '{target.name}' is binary and cannot be edited as plain text."

    text = raw_bytes.decode("utf-8-sig", errors="replace").replace("\r\n", "\n").replace("\r", "\n")
    changes = 0
    needle = "" if find_text is None else str(find_text)
    replacement = "" if replace_text is None else str(replace_text)

    if needle:
        count = text.count(needle)
        if count > 0:
            text = text.replace(needle, replacement)
            changes += count

    appended = "" if append_text is None else str(append_text)
    if appended:
        if text and not text.endswith("\n"):
            text += "\n"
        text += appended
        changes += 1

    if changes == 0:
        if needle:
            return f"No matches found for '{needle}' in {target}."
        return "Provide find_text or append_text to edit the file."

    target.write_text(text, encoding="utf-8")
    return f"Updated file: {target} ({changes} edit(s) applied)."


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
    "list_user_folder": list_user_folder,
    "open_user_path": open_user_path,
    "create_user_file": create_user_file,
    "read_user_file": read_user_file,
    "edit_user_file": edit_user_file,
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
            "name": "list_user_folder",
            "description": "List files and subfolders inside Documents (including OneDrive Documents), Desktop, Downloads, or workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "location": {
                        "type": "string",
                        "description": "Folder shortcut: 'documents' (default), 'onedrive_documents', 'desktop', 'downloads', 'workspace', etc.",
                    },
                    "subfolder": {
                        "type": "string",
                        "description": "Optional subfolder inside the chosen location, e.g. 'presentation' or 'python'.",
                    },
                },
                "required": [],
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
            "name": "create_user_file",
            "description": (
                "Create or write a text/code file in a user folder such as Documents, Desktop, Downloads, "
                "Pictures, Music, Videos, or workspace/."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {
                        "type": "string",
                        "description": "File name or path, e.g. 'notes.txt', 'Documents/notes.txt', or full path inside user directory.",
                    },
                    "content": {
                        "type": "string",
                        "description": "Optional text or code content to write into the file.",
                    },
                    "location": {
                        "type": "string",
                        "description": "Optional target folder: 'documents', 'desktop', 'downloads', 'pictures', 'music', 'videos', 'home', or 'workspace'.",
                    },
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_user_file",
            "description": "Read a file (text, code, .docx, .pptx, or .pdf) from Documents, Desktop, Downloads, or workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name, relative path, or full path."},
                    "location": {
                        "type": "string",
                        "description": "Optional folder: 'documents' (default), 'desktop', 'downloads', 'onedrive_documents', or 'workspace'.",
                    },
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_user_file",
            "description": "Edit an existing file (text, code, .docx, or .pptx) in Documents, Desktop, Downloads, or workspace/ by replacing or appending content.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "File name, relative path, or full path."},
                    "find_text": {"type": "string", "description": "Optional exact text to find."},
                    "replace_text": {"type": "string", "description": "Replacement text for find_text."},
                    "append_text": {"type": "string", "description": "Optional text or slides to append."},
                    "location": {
                        "type": "string",
                        "description": "Optional folder: 'documents' (default), 'desktop', 'downloads', 'onedrive_documents', or 'workspace'.",
                    },
                },
                "required": ["filename"],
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
