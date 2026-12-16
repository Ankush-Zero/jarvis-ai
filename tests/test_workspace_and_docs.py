"""Unit tests for sandboxed workspace coding tools and Word/PPT/PDF doc tools."""

import tempfile
import unittest
from pathlib import Path

from jarvis.doc_tools import (
    FPDF,
    PdfReader,
    Presentation,
    WordDocument,
    create_pdf,
    create_powerpoint,
    create_word_doc,
    edit_word_doc,
    read_pdf_text,
)
from jarvis.workspace_tools import (
    WorkspacePathError,
    delete_workspace_file,
    edit_workspace_file,
    list_workspace_files,
    read_workspace_file,
    rename_workspace_file,
    resolve_workspace_path,
    run_workspace_script,
    write_workspace_file,
)


class TestWorkspaceAndDocTools(unittest.TestCase):
    def test_resolve_workspace_path_blocks_traversal_and_absolute_paths(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            with self.assertRaises(WorkspacePathError):
                resolve_workspace_path("../jarvis/brain.py", ws)
            with self.assertRaises(WorkspacePathError):
                resolve_workspace_path("C:\\Windows\\System32\\cmd.exe", ws)
            with self.assertRaises(WorkspacePathError):
                resolve_workspace_path("/etc/passwd", ws)
            safe = resolve_workspace_path("sub/hello.py", ws)
            self.assertTrue(safe.is_relative_to(ws.resolve()))

            # Redundant workspace/ prefix should not nest workspace/workspace/
            ws_named = ws / "workspace"
            ws_named.mkdir()
            deduped = resolve_workspace_path("workspace/app.py", ws_named)
            self.assertEqual(deduped, (ws_named / "app.py").resolve())

    def test_write_read_edit_rename_delete_and_run_workspace_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            msg = write_workspace_file("hello.py", "print('hello from workspace')", ws)
            self.assertIn("Saved workspace/hello.py", msg)
            self.assertIn("hello.py", list_workspace_files(ws))
            self.assertEqual(read_workspace_file("hello.py", ws), "print('hello from workspace')")

            edit_msg = edit_workspace_file("hello.py", "hello from", "hi from", ws)
            self.assertIn("1 replacement(s)", edit_msg)
            self.assertEqual(read_workspace_file("hello.py", ws), "print('hi from workspace')")

            run_out = run_workspace_script("hello.py", ws)
            self.assertIn("Exit code: 0", run_out)
            self.assertIn("hi from workspace", run_out)

            move_msg = rename_workspace_file("hello.py", "scripts/greet.py", ws)
            self.assertIn("Moved workspace/hello.py -> workspace/scripts/greet.py", move_msg)
            self.assertIn("scripts/greet.py", list_workspace_files(ws))

            del_msg = delete_workspace_file("scripts/greet.py", ws)
            self.assertIn("Deleted workspace/scripts/greet.py", del_msg)
            self.assertIn("empty", list_workspace_files(ws))

    def test_word_doc_create_and_edit_when_installed_or_graceful_message(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            res = create_word_doc("notes", "Jarvis Plan", "## Step 1\n- Build tools", ws)
            if WordDocument is None:
                self.assertIn("python-docx is not installed", res)
            else:
                self.assertIn("Created Word document: workspace/notes.docx", res)
                edit_res = edit_word_doc(
                    "notes.docx",
                    append_text="Extra line",
                    find_text="Build tools",
                    replace_text="Build awesome tools",
                    workspace_dir=ws,
                )
                self.assertIn("Updated Word document", edit_res)

    def test_powerpoint_and_pdf_create_and_read(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            ppt_res = create_powerpoint(
                "deck",
                "AI Intro",
                "# What is AI?\n- Local LLMs\n- Voice bots",
                ws,
            )
            if Presentation is None:
                self.assertIn("python-pptx is not installed", ppt_res)
            else:
                self.assertIn("Created PowerPoint presentation: workspace/deck.pptx", ppt_res)

            pdf_content = (
                "# Overview\n"
                "First normal line with **bold** text and `code`.\n"
                "- Bullet one → item\n"
                "- Bullet two\n"
                "---\n"
                "### Details\n"
                "Final line after divider."
            )
            pdf_res = create_pdf("summary", "Jarvis Summary", pdf_content, ws)
            if FPDF is None:
                self.assertIn("fpdf2 is not installed", pdf_res)
            else:
                self.assertIn("Created PDF document: workspace/summary.pdf", pdf_res)
                if PdfReader is not None:
                    extracted = read_pdf_text("summary.pdf", ws)
                    self.assertIn("Jarvis Summary", extracted)
                    self.assertIn("Bullet one", extracted)
                    self.assertIn("Final line after divider", extracted)

            # PowerPoint with title/points JSON schema
            if Presentation is not None:
                ppt_json_res = create_powerpoint(
                    "json_deck",
                    "JSON Deck",
                    '[{"title": "Slide One", "points": ["Point A", "Point B"]}]',
                    ws,
                )
                self.assertIn("2 slides", ppt_json_res)


if __name__ == "__main__":
    unittest.main()
