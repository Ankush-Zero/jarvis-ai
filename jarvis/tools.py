"""Hands (System Control & Tools): safe local actions Jarvis can trigger."""

from __future__ import annotations

import ctypes
import inspect
import os
import shutil
import subprocess
import urllib.parse
import webbrowser
from datetime import datetime
from pathlib import Path
from typing import Any, Callable

from jarvis.doc_tools import DOC_TOOL_DEFINITIONS, DOC_TOOL_REGISTRY
from jarvis.git_tools import GIT_TOOL_DEFINITIONS, GIT_TOOL_REGISTRY
from jarvis.memory import PersistentMemory
from jarvis.pc_nav import PC_NAV_TOOL_DEFINITIONS, PC_NAV_TOOL_REGISTRY
from jarvis.workspace_tools import WORKSPACE_TOOL_DEFINITIONS, WORKSPACE_TOOL_REGISTRY

NOTES_PATH = Path("data") / "notes.txt"
_MEMORY = PersistentMemory()

APP_COMMANDS: dict[str, str] = {
    "notepad": "notepad.exe",
    "calculator": "calc.exe",
    "calc": "calc.exe",
    "paint": "mspaint.exe",
    "mspaint": "mspaint.exe",
    "explorer": "explorer.exe",
    "file explorer": "explorer.exe",
    "files": "explorer.exe",
    "cmd": "cmd.exe",
    "command prompt": "cmd.exe",
    "powershell": "powershell.exe",
    "terminal": "wt.exe",
    "windows terminal": "wt.exe",
    "vscode": "code",
    "vs code": "code",
    "code": "code",
    "edge": "msedge",
    "microsoft edge": "msedge",
    "chrome": "chrome",
    "google chrome": "chrome",
    "task manager": "taskmgr.exe",
    "settings": "ms-settings:",
}

SITE_SHORTCUTS: dict[str, str] = {
    "youtube": "https://www.youtube.com",
    "google": "https://www.google.com",
    "github": "https://github.com",
    "gmail": "https://mail.google.com",
    "wikipedia": "https://www.wikipedia.org",
    "reddit": "https://www.reddit.com",
}


class _MemoryStatusEx(ctypes.Structure):
    _fields_ = [
        ("dwLength", ctypes.c_ulong),
        ("dwMemoryLoad", ctypes.c_ulong),
        ("ullTotalPhys", ctypes.c_ulonglong),
        ("ullAvailPhys", ctypes.c_ulonglong),
        ("ullTotalPageFile", ctypes.c_ulonglong),
        ("ullAvailPageFile", ctypes.c_ulonglong),
        ("ullTotalVirtual", ctypes.c_ulonglong),
        ("ullAvailVirtual", ctypes.c_ulonglong),
        ("ullAvailExtendedVirtual", ctypes.c_ulonglong),
    ]


class _SystemPowerStatus(ctypes.Structure):
    _fields_ = [
        ("ACLineStatus", ctypes.c_byte),
        ("BatteryFlag", ctypes.c_byte),
        ("BatteryLifePercent", ctypes.c_byte),
        ("SystemStatusFlag", ctypes.c_byte),
        ("BatteryLifeTime", ctypes.c_ulong),
        ("BatteryFullLifeTime", ctypes.c_ulong),
    ]


def get_current_datetime() -> str:
    """Return the current local date, day of week, and time."""
    now = datetime.now()
    return now.strftime("Current local date and time: %A, %B %d, %Y at %I:%M %p.")


def open_application(app_name: str) -> str:
    """Launch an allowlisted Windows application safely."""
    key = app_name.strip().lower()
    target = APP_COMMANDS.get(key)
    if target is None:
        supported = ", ".join(sorted({"notepad", "calculator", "paint", "explorer", "terminal", "vscode", "chrome", "edge", "settings", "task manager"}))
        return f"Unsupported app '{app_name}'. Supported apps include: {supported}."

    try:
        if hasattr(os, "startfile"):
            os.startfile(target)  # type: ignore[attr-defined]
        else:
            subprocess.Popen([target])
        return f"Opened {key}."
    except OSError as exc:
        return f"Could not open '{key}': {exc}"


def open_website(site: str) -> str:
    """Open a website URL or search query in the user's default browser."""
    raw = site.strip()
    if not raw:
        return "No website or search query was provided."

    lower = raw.lower()
    if lower in SITE_SHORTCUTS:
        url = SITE_SHORTCUTS[lower]
    elif "://" in lower:
        if not (lower.startswith("http://") or lower.startswith("https://")):
            return "Blocked unsupported URL scheme. Only http:// and https:// are allowed."
        url = raw
    elif " " in raw or "." not in raw:
        url = f"https://www.google.com/search?q={urllib.parse.quote_plus(raw)}"
    else:
        url = f"https://{raw}"

    webbrowser.open(url)
    return f"Opened {url} in your browser."


def get_system_status() -> str:
    """Return local RAM, disk space, and battery status."""
    parts: list[str] = []

    root = os.path.abspath(os.sep)
    disk = shutil.disk_usage(root)
    free_gb = disk.free / (1024**3)
    total_gb = disk.total / (1024**3)
    parts.append(f"Disk ({root}): {free_gb:.1f} GB free of {total_gb:.1f} GB")

    if os.name == "nt" and hasattr(ctypes, "windll"):
        mem = _MemoryStatusEx()
        mem.dwLength = ctypes.sizeof(_MemoryStatusEx)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(mem)):
            used_gb = (mem.ullTotalPhys - mem.ullAvailPhys) / (1024**3)
            total_ram = mem.ullTotalPhys / (1024**3)
            parts.append(f"RAM: {mem.dwMemoryLoad}% used ({used_gb:.1f}/{total_ram:.1f} GB)")

        power = _SystemPowerStatus()
        if ctypes.windll.kernel32.GetSystemPowerStatus(ctypes.byref(power)):
            pct = power.BatteryLifePercent
            if pct <= 100:
                plugged = "plugged in" if power.ACLineStatus == 1 else "on battery"
                parts.append(f"Battery: {pct}% ({plugged})")

    return " | ".join(parts)


def set_volume(action: str) -> str:
    """Adjust Windows master volume: 'up', 'down', or 'mute'."""
    normalized = action.strip().lower()
    vk_map = {
        "up": (0xAF, 5),
        "increase": (0xAF, 5),
        "down": (0xAE, 5),
        "decrease": (0xAE, 5),
        "mute": (0xAD, 1),
        "unmute": (0xAD, 1),
    }
    entry = vk_map.get(normalized)
    if entry is None:
        return "Invalid volume action. Use 'up', 'down', or 'mute'."

    if os.name != "nt" or not hasattr(ctypes, "windll"):
        return "Volume control is only supported on Windows."

    vk_code, steps = entry
    for _ in range(steps):
        ctypes.windll.user32.keybd_event(vk_code, 0, 0, 0)
        ctypes.windll.user32.keybd_event(vk_code, 0, 2, 0)
    return f"Volume {normalized} applied."


def save_note(note: str, notes_path: Path = NOTES_PATH) -> str:
    """Append a timestamped personal note to data/notes.txt."""
    cleaned = note.strip()
    if not cleaned:
        return "Cannot save an empty note."

    notes_path.parent.mkdir(parents=True, exist_ok=True)
    timestamp = datetime.now().strftime("%Y-%m-%d %H:%M")
    with notes_path.open("a", encoding="utf-8") as handle:
        handle.write(f"[{timestamp}] {cleaned}\n")
    return f"Saved note: {cleaned}"


def read_notes(notes_path: Path = NOTES_PATH) -> str:
    """Read saved personal notes from data/notes.txt."""
    if not notes_path.exists():
        return "You do not have any saved notes yet."
    content = notes_path.read_text(encoding="utf-8").strip()
    if not content:
        return "Your notes file is empty."
    lines = content.splitlines()[-10:]
    return "Your latest notes:\n" + "\n".join(lines)


def remember_fact(fact: str, memory: PersistentMemory = _MEMORY) -> str:
    """Save a long-term fact or user preference so Jarvis remembers it across restarts."""
    return memory.remember(fact)


def list_memories(memory: PersistentMemory = _MEMORY) -> str:
    """List all facts Jarvis currently remembers about the user."""
    return memory.list_memories()


TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "get_current_datetime": get_current_datetime,
    "open_application": open_application,
    "open_website": open_website,
    "get_system_status": get_system_status,
    "set_volume": set_volume,
    "save_note": save_note,
    "read_notes": read_notes,
    "remember_fact": remember_fact,
    "list_memories": list_memories,
    **PC_NAV_TOOL_REGISTRY,
    **WORKSPACE_TOOL_REGISTRY,
    **DOC_TOOL_REGISTRY,
    **GIT_TOOL_REGISTRY,
}

TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_current_datetime",
            "description": "Get the current local date, day of week, and time on the user's PC.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_application",
            "description": "Open a Windows application such as notepad, calculator, paint, explorer, terminal, vscode, chrome, edge, settings, or task manager.",
            "parameters": {
                "type": "object",
                "properties": {
                    "app_name": {
                        "type": "string",
                        "description": "The application name to open, e.g. 'notepad' or 'calculator'.",
                    }
                },
                "required": ["app_name"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "open_website",
            "description": "Open a website URL, shortcut (youtube, github, google, gmail), or web search in the default browser.",
            "parameters": {
                "type": "object",
                "properties": {
                    "site": {
                        "type": "string",
                        "description": "Website name, URL, or search query to open.",
                    }
                },
                "required": ["site"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_system_status",
            "description": "Check the PC's current RAM usage, free disk space, and battery percentage.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "set_volume",
            "description": "Change Windows master speaker volume: 'up', 'down', or 'mute'.",
            "parameters": {
                "type": "object",
                "properties": {
                    "action": {
                        "type": "string",
                        "enum": ["up", "down", "mute", "unmute"],
                        "description": "Volume adjustment action.",
                    }
                },
                "required": ["action"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "save_note",
            "description": "Save a personal note or reminder to local storage.",
            "parameters": {
                "type": "object",
                "properties": {
                    "note": {
                        "type": "string",
                        "description": "The note text to save.",
                    }
                },
                "required": ["note"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_notes",
            "description": "Read the user's saved personal notes and reminders.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "remember_fact",
            "description": "Remember an important personal fact, preference, or instruction permanently across chats.",
            "parameters": {
                "type": "object",
                "properties": {
                    "fact": {
                        "type": "string",
                        "description": "The fact or preference to remember, e.g. 'Ankush prefers Python'.",
                    }
                },
                "required": ["fact"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "list_memories",
            "description": "List all long-term facts Jarvis currently remembers about the user.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    *PC_NAV_TOOL_DEFINITIONS,
    *WORKSPACE_TOOL_DEFINITIONS,
    *DOC_TOOL_DEFINITIONS,
    *GIT_TOOL_DEFINITIONS,
]


_ARG_ALIASES: dict[str, tuple[str, ...]] = {
    "filename": ("file_name", "file", "filepath", "file_path", "name", "path"),
    "content": ("text", "body", "contents", "data", "code"),
    "title": ("topic", "deck_title", "heading"),
    "repository": ("repo", "repo_path"),
    "query": ("search", "q"),
    "path": ("target", "folder", "filepath", "file_path"),
    "location": ("folder", "directory", "dir", "where"),
    "speaker_notes": ("notes",),
    "slide_number": ("slide_index", "slide"),
    "append_slides": ("new_slides", "slides"),
}


TOOL_NAME_ALIASES: dict[str, str] = {
    "create_workspace_file": "write_workspace_file",
    "write_file": "write_workspace_file",
    "save_file": "write_workspace_file",
    "create_file": "create_user_file",
    "write_user_file": "create_user_file",
    "new_file": "create_user_file",
    "read_file": "read_user_file",
    "edit_file": "edit_user_file",
    "modify_file": "edit_user_file",
    "list_files": "list_user_folder",
    "list_documents": "list_user_folder",
    "list_folder": "list_user_folder",
    "create_ppt": "create_powerpoint",
    "make_ppt": "create_powerpoint",
    "create_presentation": "create_powerpoint",
    "make_presentation": "create_powerpoint",
    "read_ppt": "read_powerpoint",
    "read_presentation": "read_powerpoint",
    "edit_ppt": "edit_powerpoint",
    "edit_presentation": "edit_powerpoint",
    "read_doc": "read_word_doc",
    "read_docx": "read_word_doc",
    "edit_doc": "edit_word_doc",
    "edit_docx": "edit_word_doc",
    "read_pdf": "read_pdf_text",
}


def _normalize_tool_kwargs(func: Callable[..., str], raw_args: dict[str, Any]) -> dict[str, Any]:
    """Map common LLM argument aliases and drop unknown optional keys."""
    params = inspect.signature(func).parameters
    kwargs = dict(raw_args)
    for canonical, aliases in _ARG_ALIASES.items():
        if canonical in params and canonical not in kwargs:
            for alias in aliases:
                if alias in kwargs:
                    kwargs[canonical] = kwargs.pop(alias)
                    break

    has_var_kw = any(p.kind == inspect.Parameter.VAR_KEYWORD for p in params.values())
    if not has_var_kw:
        kwargs = {k: v for k, v in kwargs.items() if k in params}
    return kwargs


def execute_tool(name: str, arguments: dict[str, Any] | None = None) -> str:
    """Safely execute a registered tool by name and return a text result."""
    resolved_name = TOOL_NAME_ALIASES.get(name, name)
    func = TOOL_REGISTRY.get(resolved_name)
    if func is None:
        return f"Unknown tool '{name}'."

    kwargs = _normalize_tool_kwargs(func, arguments or {})
    try:
        return str(func(**kwargs))
    except TypeError as exc:
        return f"Invalid arguments for '{resolved_name}': {exc}"
    except Exception as exc:
        return f"Tool '{resolved_name}' failed: {exc}"
