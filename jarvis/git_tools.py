"""Safe local Git and GitHub management tools."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
from pathlib import Path
from typing import Any, Callable

import requests


def _as_bool(value: Any) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "1", "yes", "on"}
    return bool(value)


def _as_int(value: Any, default: int) -> int:
    if isinstance(value, bool):
        return default
    if isinstance(value, int):
        return value
    if isinstance(value, str):
        try:
            return int(value.strip())
        except ValueError:
            return default
    return default


def _repo_path(repository: str | None = None) -> Path:
    cleaned = str(repository).strip() if repository is not None else ""
    if not cleaned:
        repo = Path.cwd()
    else:
        candidate = Path(cleaned).expanduser()
        if not candidate.exists() and not candidate.is_absolute():
            ws_candidate = Path("workspace") / candidate
            if ws_candidate.exists():
                candidate = ws_candidate
        repo = candidate
    resolved = repo.resolve()
    if not resolved.exists():
        raise ValueError(f"Repository path does not exist: {resolved}")
    if not resolved.is_dir():
        raise ValueError(f"Repository path is not a directory: {resolved}")
    return resolved


def _exec_cmd(
    cmd: list[str],
    cwd: Path,
    timeout: int = 30,
) -> tuple[int, str, str]:
    try:
        proc = subprocess.run(
            cmd,
            cwd=str(cwd),
            capture_output=True,
            text=True,
            encoding="utf-8",
            errors="replace",
            timeout=timeout,
        )
        return proc.returncode, proc.stdout.strip(), proc.stderr.strip()
    except FileNotFoundError:
        return 127, "", f"Command '{cmd[0]}' is not installed or not on PATH."
    except subprocess.TimeoutExpired:
        return 124, "", f"Command '{' '.join(cmd)}' timed out after {timeout} seconds."


def _run_git(repository: str | None, *args: str, timeout: int = 30) -> str:
    try:
        repo = _repo_path(repository)
    except ValueError as exc:
        return str(exc)
    code, output, error = _exec_cmd(["git", *args], repo, timeout=timeout)
    if code != 0:
        return f"Git command failed: {error or output or f'exit code {code}'}"
    return output or "Git command completed successfully."


def _ensure_git_repo(repository: str | None) -> tuple[Path | None, str | None]:
    try:
        repo = _repo_path(repository)
    except ValueError as exc:
        return None, str(exc)
    code, output, error = _exec_cmd(["git", "rev-parse", "--is-inside-work-tree"], repo)
    if code != 0 or output.lower() != "true":
        return None, f"Not a Git repository: {repo} ({error or 'no .git directory found'})"
    return repo, None


def _parse_github_slug(repo: Path) -> str | None:
    """Extract 'owner/repo' from origin (or the first configured) GitHub remote URL."""
    code, url, _ = _exec_cmd(["git", "remote", "get-url", "origin"], repo)
    if code != 0 or not url:
        _, remotes_out, _ = _exec_cmd(["git", "remote"], repo)
        first_remote = remotes_out.splitlines()[0].strip() if remotes_out.splitlines() else ""
        if not first_remote:
            return None
        code, url, _ = _exec_cmd(["git", "remote", "get-url", first_remote], repo)
        if code != 0 or not url:
            return None

    match = re.search(r"github\.com[:/]([^/]+)/([^/\s]+?)(?:\.git)?/?$", url.strip())
    if not match:
        return None
    return f"{match.group(1)}/{match.group(2)}"


def _github_headers() -> dict[str, str]:
    headers = {
        "Accept": "application/vnd.github+json",
        "User-Agent": "Jarvis-AI",
    }
    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    if token:
        headers["Authorization"] = f"Bearer {token.strip()}"
    return headers


def git_status(repository: str | None = None) -> str:
    """Show the branch and working-tree status."""
    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."
    code, output, error = _exec_cmd(["git", "status", "--short", "--branch"], repo)
    if code != 0:
        return f"Git command failed: {error or output or f'exit code {code}'}"
    return output or "Working tree clean."


def git_diff(repository: str | None = None, staged: bool = False) -> str:
    """Show unstaged or staged changes, limited to 3000 characters."""
    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."

    is_staged = _as_bool(staged)
    stat_args = ["git", "diff", "--cached", "--stat"] if is_staged else ["git", "diff", "--stat"]
    diff_args = ["git", "diff", "--cached"] if is_staged else ["git", "diff"]

    code, summary, error = _exec_cmd(stat_args, repo)
    if code != 0:
        return f"Git diff failed: {error or summary}"

    code, detail, error = _exec_cmd(diff_args, repo)
    if code != 0:
        return f"Git diff failed: {error or detail}"

    if not summary and not detail:
        return "No staged changes." if is_staged else "No unstaged changes."

    if len(detail) > 3000:
        detail = detail[:3000] + "\n... (diff truncated)"
    return f"{summary}\n\n{detail}".strip()


def git_log(repository: str | None = None, limit: int = 10) -> str:
    """Show recent commits."""
    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."

    count = max(1, min(_as_int(limit, 10), 30))
    code, output, error = _exec_cmd(
        ["git", "log", f"-{count}", "--pretty=format:%h  %an  %ad  %s", "--date=short"],
        repo,
    )
    if code != 0:
        if "does not have any commits yet" in error.lower():
            return "No commits in this repository yet."
        return f"Git log failed: {error or output}"
    return output or "No commits found."


def git_branches(repository: str | None = None) -> str:
    """List local and remote branches."""
    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."
    code, output, error = _exec_cmd(["git", "branch", "--all", "--verbose", "--no-abbrev"], repo)
    if code != 0:
        return f"Git branches failed: {error or output}"
    return output or "No branches found."


def git_remotes(repository: str | None = None) -> str:
    """List configured Git remotes."""
    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."
    code, output, error = _exec_cmd(["git", "remote", "-v"], repo)
    if code != 0:
        return f"Git remotes failed: {error or output}"
    return output or "No Git remotes configured."


def _valid_ref_name(name: str) -> bool:
    return bool(name) and not name.startswith("-") and ".." not in name and not any(c.isspace() for c in name)


def git_switch_branch(
    branch: str,
    repository: str | None = None,
    create: bool = False,
    confirmed: bool = False,
) -> str:
    """Switch branches, optionally creating a new branch."""
    should_create = _as_bool(create)
    clean_branch = str(branch or "").strip()
    if not _as_bool(confirmed):
        action = "create and switch to" if should_create else "switch to"
        return f"Confirmation required: {action} branch '{clean_branch}'. Call again with confirmed=true."
    if not _valid_ref_name(clean_branch):
        return "Invalid branch name."
    args = ["switch", "-c", clean_branch] if should_create else ["switch", clean_branch]
    return _run_git(repository, *args)


def git_pull(
    repository: str | None = None,
    remote: str = "origin",
    branch: str = "",
    confirmed: bool = False,
) -> str:
    """Pull the current branch from a remote."""
    clean_remote = (str(remote or "").strip() or "origin")
    clean_branch = str(branch or "").strip()
    if not _as_bool(confirmed):
        return f"Confirmation required: pull from remote '{clean_remote}'. Call again with confirmed=true."
    if not _valid_ref_name(clean_remote):
        return "Invalid remote name."
    if clean_branch and not _valid_ref_name(clean_branch):
        return "Invalid branch name."
    args = ["pull", "--ff-only", clean_remote]
    if clean_branch:
        args.append(clean_branch)
    return _run_git(repository, *args)


def git_commit(
    message: str,
    paths: list[str] | str | None = None,
    repository: str | None = None,
    confirmed: bool = False,
) -> str:
    """Stage selected paths or all changes and create a commit."""
    if not _as_bool(confirmed):
        return "Confirmation required: commit the staged/selected changes. Call again with confirmed=true."

    clean_msg = str(message or "").strip()
    if not clean_msg:
        return "Commit message cannot be empty."

    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."

    normalized_paths: list[str] = []
    if isinstance(paths, str):
        stripped = paths.strip()
        if stripped:
            normalized_paths = [p.strip() for p in stripped.split(",") if p.strip()]
    elif isinstance(paths, list):
        normalized_paths = [str(p).strip() for p in paths if str(p).strip()]

    if normalized_paths:
        for path in normalized_paths:
            candidate = Path(path)
            if candidate.is_absolute() or path.startswith(("/", "\\")) or ".." in candidate.parts:
                return f"Unsafe path rejected: {path}"
        stage_args = ["git", "add", "--", *normalized_paths]
    else:
        stage_args = ["git", "add", "-A"]

    code, out, err_out = _exec_cmd(stage_args, repo, timeout=30)
    if code != 0:
        return f"Git add failed: {err_out or out}"

    code, out, err_out = _exec_cmd(["git", "commit", "-m", clean_msg], repo, timeout=30)
    if code != 0:
        combined = err_out or out
        if "nothing to commit" in combined.lower():
            return "Nothing to commit; working tree is clean."
        if "author identity unknown" in combined.lower() or "please tell me who you are" in combined.lower():
            return "Git user.name / user.email is not configured in this repository."
        return f"Git commit failed: {combined}"
    return out or f"Committed changes: {clean_msg}"


def git_push(
    repository: str | None = None,
    remote: str = "origin",
    branch: str = "",
    confirmed: bool = False,
) -> str:
    """Push the current branch to a remote without force-pushing."""
    clean_remote = (str(remote or "").strip() or "origin")
    clean_branch = str(branch or "").strip()
    if not _as_bool(confirmed):
        return f"Confirmation required: push the current branch to '{clean_remote}'. Call again with confirmed=true."
    if not _valid_ref_name(clean_remote):
        return "Invalid remote name."
    if clean_branch and not _valid_ref_name(clean_branch):
        return "Invalid branch name."
    target_ref = clean_branch or "HEAD"
    return _run_git(repository, "push", "-u", clean_remote, target_ref)


def github_pr_list(repository: str | None = None) -> str:
    """List open GitHub pull requests using the GitHub CLI or GitHub REST API."""
    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."

    if shutil.which("gh"):
        code, out, err_out = _exec_cmd(["gh", "pr", "list", "--state", "open"], repo, timeout=30)
        if code != 0:
            return f"GitHub CLI could not list pull requests: {err_out or out}"
        return out or "No open pull requests."

    slug = _parse_github_slug(repo)
    if not slug:
        return "GitHub CLI ('gh') is not installed and no GitHub remote was found."

    try:
        resp = requests.get(
            f"https://api.github.com/repos/{slug}/pulls",
            params={"state": "open", "per_page": 20},
            headers=_github_headers(),
            timeout=15,
        )
    except requests.RequestException as exc:
        return f"GitHub CLI ('gh') is not installed and GitHub API request failed: {exc}"

    if resp.status_code != 200:
        return (
            f"GitHub CLI ('gh') is not installed and GitHub API returned HTTP {resp.status_code}. "
            "Install 'gh' (https://cli.github.com/) or set GITHUB_TOKEN."
        )

    pulls = resp.json()
    if not pulls:
        return f"No open pull requests in {slug}."
    lines = [
        f"#{pr.get('number')}  {pr.get('title')}  ({pr.get('head', {}).get('ref', '')} -> {pr.get('base', {}).get('ref', '')})"
        for pr in pulls
    ]
    return "\n".join(lines)


def github_create_pr(
    title: str,
    body: str = "",
    base: str = "",
    head: str = "",
    repository: str | None = None,
    confirmed: bool = False,
) -> str:
    """Create a GitHub pull request using the GitHub CLI or GITHUB_TOKEN."""
    if not _as_bool(confirmed):
        return "Confirmation required: create a GitHub pull request. Call again with confirmed=true."

    clean_title = str(title or "").strip()
    if not clean_title:
        return "Pull request title cannot be empty."

    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."

    if shutil.which("gh"):
        args = ["gh", "pr", "create", "--title", clean_title]
        if body:
            args.extend(["--body", str(body)])
        if base:
            args.extend(["--base", str(base).strip()])
        if head:
            args.extend(["--head", str(head).strip()])
        code, out, err_out = _exec_cmd(args, repo, timeout=60)
        if code != 0:
            return f"Could not create pull request: {err_out or out}"
        return out or "Pull request created."

    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    slug = _parse_github_slug(repo)
    if not token or not slug:
        return (
            "GitHub CLI ('gh') is not installed on this PC. "
            "Install it from https://cli.github.com/ and run 'gh auth login', "
            "or set GITHUB_TOKEN to create pull requests."
        )

    head_branch = str(head or "").strip()
    if not head_branch:
        _, head_branch, _ = _exec_cmd(["git", "rev-parse", "--abbrev-ref", "HEAD"], repo)
    base_branch = str(base or "").strip() or "main"
    try:
        resp = requests.post(
            f"https://api.github.com/repos/{slug}/pulls",
            headers=_github_headers(),
            json={"title": clean_title, "body": str(body or ""), "head": head_branch, "base": base_branch},
            timeout=20,
        )
    except requests.RequestException as exc:
        return f"Could not create pull request via GitHub API: {exc}"

    if resp.status_code not in (200, 201):
        return f"Could not create pull request (HTTP {resp.status_code}): {resp.text[:300]}"
    data = resp.json()
    return f"Created pull request #{data.get('number')}: {data.get('html_url', '')}"


def github_merge_pr(
    number: int,
    repository: str | None = None,
    confirmed: bool = False,
) -> str:
    """Merge a GitHub pull request with a merge commit."""
    pr_num = _as_int(number, 0)
    if not _as_bool(confirmed):
        return f"Confirmation required: merge pull request #{pr_num}. Call again with confirmed=true."
    if pr_num < 1:
        return "Invalid pull request number."

    repo, err = _ensure_git_repo(repository)
    if err or repo is None:
        return err or "Invalid repository."

    if shutil.which("gh"):
        code, out, err_out = _exec_cmd(["gh", "pr", "merge", str(pr_num), "--merge"], repo, timeout=60)
        if code != 0:
            return f"Could not merge pull request #{pr_num}: {err_out or out}"
        return out or f"Pull request #{pr_num} merged."

    token = os.getenv("GITHUB_TOKEN") or os.getenv("GH_TOKEN")
    slug = _parse_github_slug(repo)
    if not token or not slug:
        return (
            "GitHub CLI ('gh') is not installed on this PC. "
            "Install it from https://cli.github.com/ and run 'gh auth login', "
            "or set GITHUB_TOKEN to merge pull requests."
        )

    try:
        resp = requests.put(
            f"https://api.github.com/repos/{slug}/pulls/{pr_num}/merge",
            headers=_github_headers(),
            json={"merge_method": "merge"},
            timeout=20,
        )
    except requests.RequestException as exc:
        return f"Could not merge pull request #{pr_num} via GitHub API: {exc}"

    if resp.status_code != 200:
        return f"Could not merge pull request #{pr_num} (HTTP {resp.status_code}): {resp.text[:300]}"
    return f"Pull request #{pr_num} merged."


GIT_TOOL_REGISTRY: dict[str, Callable[..., str]] = {
    "git_status": git_status,
    "git_diff": git_diff,
    "git_log": git_log,
    "git_branches": git_branches,
    "git_remotes": git_remotes,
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
            "name": "git_remotes",
            "description": "List configured Git remote URLs.",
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
                    "branch": {"type": "string"},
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
                    "branch": {"type": "string"},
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
            "description": "List open GitHub pull requests.",
            "parameters": {"type": "object", "properties": {"repository": {"type": "string"}}, "required": []},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "github_create_pr",
            "description": "Create a GitHub pull request.",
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
