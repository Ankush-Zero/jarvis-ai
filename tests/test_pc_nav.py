"""Unit tests for jarvis.pc_nav (laptop navigation & YouTube search)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.pc_nav import find_on_pc, open_user_path, search_youtube


class TestPcNavigation(unittest.TestCase):
    def test_find_on_pc_finds_folder_in_documents(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            home = Path(tmp_dir)
            docs = home / "Documents"
            target_dir = docs / "CollegeProject"
            target_dir.mkdir(parents=True)
            (target_dir / "report.txt").write_text("hi", encoding="utf-8")

            res = find_on_pc("College", location="documents", home_dir=home)
            self.assertIn("CollegeProject", res)

    def test_find_on_pc_matches_underscored_file_with_filler_words(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            home = Path(tmp_dir)
            docs = home / "Documents"
            docs.mkdir(parents=True)
            (docs / "nvidia_cuda.pptx").write_text("ppt", encoding="utf-8")

            res = find_on_pc("nvidia cuda ppt", location="documents", home_dir=home)
            self.assertIn("nvidia_cuda.pptx", res)

    def test_open_user_path_blocks_outside_home(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            home = Path(tmp_dir)
            res = open_user_path("C:\\Windows\\System32", home_dir=home)
            self.assertIn("Access denied", res)

    def test_search_youtube_builds_search_url(self) -> None:
        with patch("jarvis.pc_nav.webbrowser.open") as mock_open:
            res = search_youtube("Iron Man Jarvis")
        mock_open.assert_called_once_with(
            "https://www.youtube.com/results?search_query=Iron+Man+Jarvis"
        )
        self.assertIn("Iron Man Jarvis", res)


if __name__ == "__main__":
    unittest.main()
