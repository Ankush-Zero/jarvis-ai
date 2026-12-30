"""Unit tests for jarvis.pc_nav (laptop navigation & YouTube search)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.pc_nav import (
    create_user_file,
    edit_user_file,
    find_on_pc,
    list_user_folder,
    open_user_path,
    read_user_file,
    search_youtube,
)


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

    def test_open_user_path_resolves_relative_home_subpath_and_string_open_first(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            home = Path(tmp_dir)
            docs = home / "Documents"
            docs.mkdir(parents=True)
            (docs / "plan.txt").write_text("hello", encoding="utf-8")

            with patch("jarvis.pc_nav.os.startfile", create=True) as mock_start:
                res = find_on_pc("plan", location="documents", open_first="false", home_dir=home)  # type: ignore[arg-type]
                mock_start.assert_not_called()
                self.assertIn("plan.txt", res)

                open_res = open_user_path("Documents/plan.txt", home_dir=home)
                mock_start.assert_called_once()
                self.assertIn("Opened:", open_res)

    def test_search_youtube_builds_search_url(self) -> None:
        with patch("jarvis.pc_nav.webbrowser.open") as mock_open:
            res = search_youtube("Iron Man Jarvis")
        mock_open.assert_called_once_with(
            "https://www.youtube.com/results?search_query=Iron+Man+Jarvis"
        )
        self.assertIn("Iron Man Jarvis", res)

    def test_create_user_file_in_desktop_documents_and_blocks_unsafe_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            home = Path(tmp_dir)
            (home / "Desktop").mkdir()
            (home / "Documents").mkdir()

            res_desk = create_user_file("notes.txt", "hello desktop", location="desktop", home_dir=home)
            self.assertIn("Created file:", res_desk)
            self.assertEqual((home / "Desktop" / "notes.txt").read_text(encoding="utf-8"), "hello desktop")

            res_docs = create_user_file("Documents/sub/todo.txt", "task 1", home_dir=home)
            self.assertIn("Created file:", res_docs)
            self.assertEqual((home / "Documents" / "sub" / "todo.txt").read_text(encoding="utf-8"), "task 1")

            res_outside = create_user_file("C:\\Windows\\System32\\hack.txt", "nope", home_dir=home)
            self.assertIn("Access denied", res_outside)

            core_file = Path(__file__).resolve().parent.parent / "jarvis" / "brain.py"
            res_core = create_user_file(str(core_file), "nope", home_dir=home)
            self.assertIn("Access denied", res_core)

    def test_list_read_and_edit_user_file_in_documents_and_onedrive(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            home = Path(tmp_dir)
            docs = home / "Documents"
            od_docs = home / "OneDrive" / "Documents"
            docs.mkdir(parents=True)
            od_docs.mkdir(parents=True)
            (docs / "notes.txt").write_text("alpha line\nbeta line", encoding="utf-8")
            (od_docs / "cloud_note.txt").write_text("from onedrive", encoding="utf-8")

            listing = list_user_folder("documents", home_dir=home)
            self.assertIn("notes.txt", listing)
            self.assertIn("cloud_note.txt", listing)

            self.assertEqual(read_user_file("notes.txt", location="documents", home_dir=home), "alpha line\nbeta line")
            self.assertEqual(read_user_file("cloud_note.txt", location="documents", home_dir=home), "from onedrive")

            edit_res = edit_user_file(
                "notes.txt",
                find_text="alpha",
                replace_text="updated",
                append_text="gamma line",
                location="documents",
                home_dir=home,
            )
            self.assertIn("Updated file:", edit_res)
            self.assertEqual(
                (docs / "notes.txt").read_text(encoding="utf-8"),
                "updated line\nbeta line\ngamma line",
            )

            blocked_read = read_user_file("C:\\Windows\\System32\\drivers\\etc\\hosts", home_dir=home)
            self.assertIn("Access denied", blocked_read)

            core_file = Path(__file__).resolve().parent.parent / "jarvis" / "brain.py"
            blocked_edit = edit_user_file(str(core_file), find_text="a", replace_text="b", home_dir=home)
            self.assertIn("Access denied", blocked_edit)


if __name__ == "__main__":
    unittest.main()
