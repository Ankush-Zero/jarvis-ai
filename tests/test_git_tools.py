"""Unit tests for the safe Git and GitHub tools."""

import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.git_tools import (
    GIT_TOOL_DEFINITIONS,
    git_commit,
    git_diff,
    git_log,
    git_remotes,
    git_status,
    git_switch_branch,
    github_create_pr,
    github_merge_pr,
    github_pr_list,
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

    def test_mutating_tools_require_confirmation_even_with_string_false(self) -> None:
        temp = self._init_repo()
        try:
            repo = temp.name
            result = git_switch_branch("feature/test", repository=repo, create=True)
            self.assertIn("Confirmation required", result)
            result_str = git_switch_branch("feature/test", repository=repo, create="true", confirmed="false")  # type: ignore[arg-type]
            self.assertIn("Confirmation required", result_str)
            result = git_commit("Test commit", repository=repo, confirmed="false")  # type: ignore[arg-type]
            self.assertIn("Confirmation required", result)
            self.assertIn("Confirmation required", github_create_pr("PR", repository=repo, confirmed="false"))  # type: ignore[arg-type]
            self.assertIn("Confirmation required", github_merge_pr(1, repository=repo, confirmed="false"))  # type: ignore[arg-type]
        finally:
            temp.cleanup()

    def test_status_diff_remotes_and_commit_work_in_repository(self) -> None:
        temp = self._init_repo()
        try:
            repo = temp.name
            status = git_status(repo)
            self.assertIn("##", status)
            self.assertEqual(git_diff(repo), "No unstaged changes.")
            self.assertEqual(git_remotes(repo), "No Git remotes configured.")

            Path(repo, "sample.txt").write_text("changed\n", encoding="utf-8")
            self.assertIn("sample.txt", git_diff(repo))

            # Empty paths list should stage all changes rather than failing `git add --`
            commit = git_commit("Update sample", paths=[], repository=repo, confirmed=True)
            self.assertIn("Update sample", commit)

            Path(repo, "sample.txt").write_text("changed again\n", encoding="utf-8")
            commit2 = git_commit("Second update", paths="sample.txt", repository=repo, confirmed=True)
            self.assertIn("Second update", commit2)

            log = git_log(repo, "5")  # type: ignore[arg-type]
            self.assertIn("Second update", log)
        finally:
            temp.cleanup()

    def test_missing_gh_cli_returns_clean_message(self) -> None:
        temp = self._init_repo()
        try:
            repo = temp.name
            with patch("jarvis.git_tools.shutil.which", return_value=None):
                self.assertIn("not installed", github_pr_list(repo))
                self.assertIn("not installed", github_create_pr("Fix", repository=repo, confirmed=True))
                self.assertIn("not installed", github_merge_pr(1, repository=repo, confirmed=True))
        finally:
            temp.cleanup()

    def test_git_tools_are_registered(self) -> None:
        names = {
            definition["function"]["name"]
            for definition in GIT_TOOL_DEFINITIONS
        }
        self.assertIn("git_status", names)
        self.assertIn("git_remotes", names)
        self.assertIn("github_create_pr", names)
        self.assertIsInstance(execute_tool("git_status", {}), str)


if __name__ == "__main__":
    unittest.main()
