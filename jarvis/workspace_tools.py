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
    raw = filename.strip()
    if not raw:
        raise WorkspacePathError("Filename cannot be empty.")

    candidate = Path(raw)
    if candidate.is_absolute():
        raise WorkspacePathError("Absolute paths are blocked. Use a relative filename inside workspace/.")

    base = workspace_dir.resolve()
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
    try:
        return target.read_text(encoding="utf-8")
    except UnicodeDecodeError:
        return f"File '{filename}' is binary and cannot be read as plain text."


def write_workspace_file(
    filename: str,
    content: str,
    workspace_dir: Path = WORKSPACE_DIR,
) -> str:
    """Create or overwrite a code/text file strictly inside workspace/."""
    try:
        target = resolve_workspace_path(filename, workspace_dir)
    except WorkspacePathError as exc:
        return str(exc)

    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    rel = target.relative_to(workspace_dir.resolve()).as_posix()
    return f"Saved workspace/{rel} ({len(content)} characters)."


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
            "description": "Write or update a code or text file safely inside workspace/ (cannot modify core jarvis code).",
            "parameters": {
                "type": "object",
                "properties": {
                    "filename": {"type": "string", "description": "Relative filename inside workspace/, e.g. 'app.py'."},
                    "content": {"type": "string", "description": "Full text/code to write into the file."},
                },
                "required": ["filename", "content"],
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
