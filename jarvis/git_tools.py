"""Safe local Git and GitHub management tools."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any, Callable


def _repo_path(repository: str | None = None) -> Path:
    repo = Path(repository).expanduser() if repository else Path.cwd()
    resolved = repo.resolve()
    if not resolved.exists():
        raise ValueError(f"Repository path does not exist: {resolved}")
    if not resolved.is_dir():
        raise ValueError(f"Repository path is not a directory: {resolved}")
    return resolved


def _run_git(repository: str | None, *args: str, timeout: int = 30) -> str:
    repo = _repo_path(repository)
    proc = subprocess.run(
        ["git", *args],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=timeout,
    )
    output = proc.stdout.strip()
    error = proc.stderr.strip()
    if proc.returncode != 0:
        return f"Git command failed: {error or output or f'exit code {proc.returncode}'}"
    return output or "Git command completed successfully."


def git_status(repository: str | None = None) -> str:
    """Show the branch and working-tree status."""
    return _run_git(repository, "status", "--short", "--branch")


def git_diff(repository: str | None = None, staged: bool = False) -> str:
    """Show unstaged or staged changes, limited to 3000 characters."""
    args = ["diff", "--stat"]
    if staged:
        args = ["diff", "--cached", "--stat"]
    summary = _run_git(repository, *args)
    args = ["diff"]
    if staged:
        args = ["diff", "--cached"]
    detail = _run_git(repository, *args)
    if len(detail) > 3000:
        detail = detail[:3000] + "\n... (diff truncated)"
    return f"{summary}\n\n{detail}"


def git_log(repository: str | None = None, limit: int = 10) -> str:
    """Show recent commits."""
    limit = max(1, min(limit, 30))
    return _run_git(
        repository,
        "log",
        f"-{limit}",
        "--pretty=format:%h  %an  %ad  %s",
        "--date=short",
    )


def git_branches(repository: str | None = None) -> str:
    """List local and remote branches."""
    return _run_git(repository, "branch", "--all", "--verbose", "--no-abbrev")


def git_switch_branch(
    branch: str,
    repository: str | None = None,
    create: bool = False,
    confirmed: bool = False,
) -> str:
    """Switch branches, optionally creating a new branch."""
    if not confirmed:
        action = "create and switch to" if create else "switch to"
        return f"Confirmation required: {action} branch '{branch}'. Call again with confirmed=true."
    branch = branch.strip()
    if not branch or branch.startswith("-"):
        return "Invalid branch name."
    args = ["switch", "-c", branch] if create else ["switch", branch]
    return _run_git(repository, *args)


def git_pull(
    repository: str | None = None,
    remote: str = "origin",
    confirmed: bool = False,
) -> str:
    """Pull the current branch from a remote."""
    if not confirmed:
        return f"Confirmation required: pull from remote '{remote}'. Call again with confirmed=true."
    if remote.startswith("-") or not remote:
        return "Invalid remote name."
    return _run_git(repository, "pull", "--ff-only", remote)


def git_commit(
    message: str,
    paths: list[str] | None = None,
    repository: str | None = None,
    confirmed: bool = False,
) -> str:
    """Stage selected paths or all changes and create a commit."""
    if not confirmed:
        return "Confirmation required: commit the staged/selected changes. Call again with confirmed=true."
    message = message.strip()
    if not message:
        return "Commit message cannot be empty."

    repo = _repo_path(repository)
    if paths:
        for path in paths:
            normalized = Path(path)
            if normalized.is_absolute() or ".." in normalized.parts:
                return f"Unsafe path rejected: {path}"
    stage_args = ["git", "add", "--", *(paths or [])]
    if paths is None:
        stage_args = ["git", "add", "-A"]

    proc = subprocess.run(
        stage_args,
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return f"Git add failed: {proc.stderr.strip() or proc.stdout.strip()}"
    return _run_git(repository, "commit", "-m", message)


def git_push(
    repository: str | None = None,
    remote: str = "origin",
    confirmed: bool = False,
) -> str:
    """Push the current branch to a remote without force-pushing."""
    if not confirmed:
        return f"Confirmation required: push the current branch to '{remote}'. Call again with confirmed=true."
    if remote.startswith("-") or not remote:
        return "Invalid remote name."
    return _run_git(repository, "push", "-u", remote, "HEAD")


def github_pr_list(repository: str | None = None) -> str:
    """List open GitHub pull requests using the GitHub CLI."""
    repo = _repo_path(repository)
    proc = subprocess.run(
        ["gh", "pr", "list", "--state", "open"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=30,
    )
    if proc.returncode != 0:
        return f"GitHub CLI could not list pull requests: {proc.stderr.strip() or proc.stdout.strip()}"
    return proc.stdout.strip() or "No open pull requests."


def github_create_pr(
    title: str,
    body: str = "",
    base: str = "",
    head: str = "",
    repository: str | None = None,
    confirmed: bool = False,
) -> str:
    """Create a GitHub pull request using the GitHub CLI."""
    if not confirmed:
        return "Confirmation required: create a GitHub pull request. Call again with confirmed=true."
    title = title.strip()
    if not title:
        return "Pull request title cannot be empty."
    args = ["gh", "pr", "create", "--title", title]
    if body:
        args.extend(["--body", body])
    if base:
        args.extend(["--base", base])
    if head:
        args.extend(["--head", head])
    repo = _repo_path(repository)
    proc = subprocess.run(
        args,
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        return f"Could not create pull request: {proc.stderr.strip() or proc.stdout.strip()}"
    return proc.stdout.strip() or "Pull request created."


def github_merge_pr(
    number: int,
    repository: str | None = None,
    confirmed: bool = False,
) -> str:
    """Merge a GitHub pull request with a merge commit."""
    if not confirmed:
        return f"Confirmation required: merge pull request #{number}. Call again with confirmed=true."
    if number < 1:
        return "Invalid pull request number."
    repo = _repo_path(repository)
    proc = subprocess.run(
        ["gh", "pr", "merge", str(number), "--merge"],
        cwd=str(repo),
        capture_output=True,
        text=True,
        timeout=60,
    )
    if proc.returncode != 0:
        return f"Could not merge pull request #{number}: {proc.stderr.strip() or proc.stdout.strip()}"
    return proc.stdout.strip() or f"Pull request #{number} merged."


GIT_TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "git_status": git_status,
    "git_diff": git_diff,
    "git_log": git_log,
    "git_branches": git_branches,
    "git_switch_branch": git_switch_branch,
    "git_pull": git_pull,
    "git_commit": git_commit,
    "git_push": git_push,
    "github_pr_list": github_pr_list,
    "github_create_pr": github_create_pr,
    "github_merge_pr": github_merge_pr,
}


GIT_TOOL_DEFINITIONS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "git_status",
            "description": "Check the current Git branch and working-tree changes.",
            "parameters": {"type": "object", "properties": {"repository": {"type": "string"}}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_diff",
            "description": "Review a summary and diff of unstaged or staged Git changes.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repository": {"type": "string"},
                    "staged": {"type": "boolean", "description": "Review staged changes instead of unstaged changes."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_log",
            "description": "Show recent Git commits.",
            "parameters": {
                "type": "object",
                "properties": {"repository": {"type": "string"}, "limit": {"type": "integer"}},
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_branches",
            "description": "List local and remote Git branches.",
            "parameters": {"type": "object", "properties": {"repository": {"type": "string"}}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_switch_branch",
            "description": "Switch to a branch or create-and-switch to a new branch.",
            "parameters": {
                "type": "object",
                "properties": {
                    "branch": {"type": "string"},
                    "repository": {"type": "string"},
                    "create": {"type": "boolean"},
                    "confirmed": {"type": "boolean", "description": "Set true only after the user explicitly confirms."},
                },
                "required": ["branch"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_pull",
            "description": "Fast-forward pull the current branch from a Git remote.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repository": {"type": "string"},
                    "remote": {"type": "string"},
                    "confirmed": {"type": "boolean", "description": "Set true only after the user explicitly confirms."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_commit",
            "description": "Stage selected files or all changes and create a Git commit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "message": {"type": "string"},
                    "paths": {"type": "array", "items": {"type": "string"}},
                    "repository": {"type": "string"},
                    "confirmed": {"type": "boolean", "description": "Set true only after the user explicitly confirms."},
                },
                "required": ["message"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "git_push",
            "description": "Push the current branch to a Git remote without force-push.",
            "parameters": {
                "type": "object",
                "properties": {
                    "repository": {"type": "string"},
                    "remote": {"type": "string"},
                    "confirmed": {"type": "boolean", "description": "Set true only after the user explicitly confirms."},
                },
                "required": [],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github_pr_list",
            "description": "List open GitHub pull requests using the GitHub CLI.",
            "parameters": {"type": "object", "properties": {"repository": {"type": "string"}}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github_create_pr",
            "description": "Create a GitHub pull request using the GitHub CLI.",
            "parameters": {
                "type": "object",
                "properties": {
                    "title": {"type": "string"},
                    "body": {"type": "string"},
                    "base": {"type": "string"},
                    "head": {"type": "string"},
                    "repository": {"type": "string"},
                    "confirmed": {"type": "boolean", "description": "Set true only after the user explicitly confirms."},
                },
                "required": ["title"],
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github_merge_pr",
            "description": "Merge a GitHub pull request with a merge commit.",
            "parameters": {
                "type": "object",
                "properties": {
                    "number": {"type": "integer"},
                    "repository": {"type": "string"},
                    "confirmed": {"type": "boolean", "description": "Set true only after the user explicitly confirms."},
                },
                "required": ["number"],
            },
        },
    },
]
