"""Unit tests for the safe Git and GitHub tools."""

import subprocess
import tempfile
import unittest
from pathlib import Path

from jarvis.git_tools import (
    GIT_TOOL_DEFINITIONS,
    git_commit,
    git_log,
    git_status,
    git_switch_branch,
)
from jarvis.tools import execute_tool


class TestGitTools(unittest.TestCase):
    def _init_repo(self) -> tempfile.TemporaryDirectory:
        temp = tempfile.TemporaryDirectory()
        repo = Path(temp.name)
        subprocess.run(["git", "init", "-q"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.email", "jarvis@example.com"], cwd=repo, check=True)
        subprocess.run(["git", "config", "user.name", "Jarvis Test"], cwd=repo, check=True)
        (repo / "sample.txt").write_text("initial\n", encoding="utf-8")
        subprocess.run(["git", "add", "."], cwd=repo, check=True)
        subprocess.run(["git", "commit", "-q", "-m", "Initial"], cwd=repo, check=True)
        return temp

    def test_mutating_tools_require_confirmation(self) -> None:
        temp = self._init_repo()
        try:
            repo = temp.name
            result = git_switch_branch("feature/test", repository=repo, create=True)
            self.assertIn("Confirmation required", result)
            result = git_commit("Test commit", repository=repo)
            self.assertIn("Confirmation required", result)
        finally:
            temp.cleanup()

    def test_status_and_commit_work_in_repository(self) -> None:
        temp = self._init_repo()
        try:
            repo = temp.name
            status = git_status(repo)
            self.assertIn("##", status)
            Path(repo, "sample.txt").write_text("changed\n", encoding="utf-8")
            commit = git_commit("Update sample", repository=repo, confirmed=True)
            self.assertIn("Update sample", commit)
            log = git_log(repo, 5)
            self.assertIn("Update sample", log)
        finally:
            temp.cleanup()

    def test_git_tools_are_registered(self) -> None:
        names = {
            definition["function"]["name"]
            for definition in GIT_TOOL_DEFINITIONS
        }
        self.assertIn("git_status", names)
        self.assertIn("github_create_pr", names)
        self.assertIsInstance(execute_tool("git_status", {}), str)


if __name__ == "__main__":
    unittest.main()
