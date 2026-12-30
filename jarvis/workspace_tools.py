"""Sandboxed Coding Tools: lets Jarvis write/run code strictly inside workspace/."""

from __future__ import annotations

import subprocess
import sys
from pathlib import Path
from typing import Any, Callable

WORKSPACE_DIR = Path("workspace")


class WorkspacePathError(ValueError):
    """Raised when a path tries to escape the sandboxed workspace directory."""


def resolve_workspace_path(
    filename: str,
    workspace_dir: Path = WORKSPACE_DIR,
) -> Path:
    """Resolve a relative path strictly inside workspace/, blocking traversal or core edits."""
    raw = str(filename or "").strip()
    if not raw:
        raise WorkspacePathError("Filename cannot be empty.")

    if raw.startswith(("/", "\\")):
        raise WorkspacePathError("Absolute paths are blocked. Use a relative filename inside workspace/.")

    base = workspace_dir.resolve()
    candidate = Path(raw)
    if candidate.is_absolute():
        resolved = candidate.resolve()
        if resolved.is_relative_to(base):
            return resolved
        raise WorkspacePathError("Absolute paths are blocked. Use a relative filename inside workspace/.")

    # Normalize redundant leading './workspace/' or 'workspace/' prefix when targeting workspace/
    parts = list(candidate.parts)
    while parts and parts[0] == ".":
        parts.pop(0)
    if len(parts) > 1 and parts[0].lower() == workspace_dir.name.lower():
        parts = parts[1:]
    candidate = Path(*parts) if parts else Path(raw)

    target = (base / candidate).resolve()
    if not target.is_relative_to(base):
        raise WorkspacePathError("Access denied: path escapes the sandboxed workspace/ folder.")
    return target


def list_workspace_files(workspace_dir: Path = WORKSPACE_DIR) -> str:
    """List files inside the sandboxed workspace/ folder."""
    if not workspace_dir.exists():
        return "workspace/ is currently empty (no files created yet)."

    files = sorted(
        p.relative_to(workspace_dir).as_posix()
        for p in workspace_dir.rglob("*")
        if p.is_file()
    )
    if not files:
        return "workspace/ is currently empty."
    return "Files in workspace/:\n" + "\n".join(f"- {f}" for f in files)


def read_workspace_file(filename: str, workspace_dir: Path = WORKSPACE_DIR) -> str:
    """Read a text or code file from workspace/."""
    try:
        target = resolve_workspace_path(filename, workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    if not target.exists() or not target.is_file():
        return f"File '{filename}' does not exist in workspace/."

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:4096]:
        return f"File '{filename}' is binary and cannot be read as plain text."

    try:
        text = raw_bytes.decode("utf-8-sig")
    except UnicodeDecodeError:
        text = raw_bytes.decode("cp1252", errors="replace")

    if len(text) > 12000:
        return text[:12000] + "\n... (file truncated)"
    return text


def write_workspace_file(
    filename: str,
    content: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Create or overwrite a code/text file strictly inside workspace/."""
    try:
        target = resolve_workspace_path(filename, workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    text = "" if content is None else str(content)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(text, encoding="utf-8")
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Saved workspace/{rel} ({len(text)} characters)."


def edit_workspace_file(
    filename: str,
    find_text: str,
    replace_text: str = "",
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Replace matching text inside an existing workspace/ text or code file."""
    try:
        target = resolve_workspace_path(filename, workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    if not target.exists() or not target.is_file():
        return f"File '{filename}' does not exist in workspace/."
    if not find_text:
        return "find_text cannot be empty."

    raw_bytes = target.read_bytes()
    if b"\x00" in raw_bytes[:4096]:
        return f"File '{filename}' is binary and cannot be edited as plain text."

    text = raw_bytes.decode("utf-8-sig", errors="replace")
    count = text.count(find_text)
    if count == 0:
        return f"Text not found in workspace/{target.relative_to(workspace_dir.resolve()).as_posix()}."

    updated = text.replace(find_text, replace_text)
    target.write_text(updated, encoding="utf-8")
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Updated workspace/{rel} ({count} replacement(s))."


def delete_workspace_file(filename: str, workspace_dir: Path = WORKSPACE_DIR) -> str:
    """Delete a file inside the sandboxed workspace/ directory."""
    try:
        target = resolve_workspace_path(filename, workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    if not target.exists():
        return f"File '{filename}' does not exist in workspace/."
    if not target.is_file():
        return f"'{filename}' is a directory, not a file."

    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    target.unlink()
    return f"Deleted workspace/{rel}."


def rename_workspace_file(
    old_filename: str,
    new_filename: str,
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Rename or move a file strictly inside workspace/."""
    try:
        old_target = resolve_workspace_path(old_filename, workspace_dir)
        new_target = resolve_workspace_path(new_filename, workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    if not old_target.exists() or not old_target.is_file():
        return f"File '{old_filename}' does not exist in workspace/."
    if new_target.exists():
        return f"Target '{new_filename}' already exists in workspace/."

    new_target.parent.mkdir(parents=True, exist_ok=True)
    old_target.rename(new_target)
    base = workspace_dir.resolve()
    return (
        f"Moved workspace/{old_target.relative_to(base).as_posix()} "
        f"-> workspace/{new_target.relative_to(base).as_posix()}."
    )


def run_workspace_script(
    filename: str,
    workspace_dir: Path = WORKSPACE_DIR,
    timeout: int = 10,
) -> str:
    """Execute a Python script inside workspace/ and capture its output."""
    try:
        target = resolve_workspace_path(filename, workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    if target.suffix.lower() != ".py":
        return "Only .py Python scripts can be executed inside workspace/."
    if not target.exists():
        return f"Script '{filename}' does not exist in workspace/."

    try:
        proc = subprocess.run(
            [sys.executable, str(target)],
            cwd=str(workspace_dir.resolve()),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return f"Script '{filename}' timed out after {timeout} seconds."

    output_parts = [f"Exit code: {proc.returncode}"]
    if proc.stdout.strip():
        output_parts.append(f"Stdout:\n{proc.stdout.strip()[:1500]}")
    if proc.stderr.strip():
        output_parts.append(f"Stderr:\n{proc.stderr.strip()[:1500]}")
    return "\n".join(output_parts)


WORKSPACE_TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "list_workspace_files": list_workspace_files,
    "read_workspace_file": read_workspace_file,
    "write_workspace_file": write_workspace_file,
    "edit_workspace_file": edit_workspace_file,
    "delete_workspace_file": delete_workspace_file,
    "rename_workspace_file": rename_workspace_file,
    "run_workspace_script": run_workspace_script,
}

WORKSPACE_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "list_workspace_files",
            "description": "List files inside Jarvis's safe sandboxed workspace/ directory.",
            "parameters": {"type": "object", "properties": {}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "read_workspace_file",
            "description": "Read a text or code file inside workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Relative path inside workspace/, e.g. 'hello.py'."}
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "write_workspace_file",
            "description": "Write or overwrite a code or text file safely inside workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Relative filename inside workspace/, e.g. 'app.py'."},
                    "content": {"type": "string", "description": "Full text/code to write into the file."},
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "edit_workspace_file",
            "description": "Replace text in an existing file inside workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Relative filename inside workspace/."},
                    "find_text": {"type": "string", "description": "Exact text to find."},
                    "replace_text": {"type": "string", "description": "Replacement text."},
                },
                "required": ["filename", "find_text"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "delete_workspace_file",
            "description": "Delete a file inside workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Relative filename inside workspace/ to delete."}
                },
                "required": ["filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "rename_workspace_file",
            "description": "Rename or move a file inside workspace/.",
            "parameters": {
                "type": "object",
                "properties": {
                    "old_filename": {"type": "string", "description": "Current relative path in workspace/."},
                    "new_filename": {"type": "string", "description": "New relative path in workspace/."},
                },
                "required": ["old_filename", "new_filename"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_workspace_script",
            "description": "Run a .py Python script inside workspace/ and return its output.",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Relative .py filename inside workspace/."}
                },
                "required": ["filename"],
            },
        },
    },
]
