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
    list_workspace_files,
    read_workspace_file,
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
            safe = resolve_workspace_path("sub/hello.py", ws)
            self.assertTrue(safe.is_relative_to(ws.resolve()))

    def test_write_read_list_and_run_workspace_script(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws = Path(tmp_dir)
            msg = write_workspace_file("hello.py", "print('hello from workspace')", ws)
            self.assertIn("Saved workspace/hello.py", msg)
            self.assertIn("hello.py", list_workspace_files(ws))
            self.assertEqual(read_workspace_file("hello.py", ws), "print('hello from workspace')")

            run_out = run_workspace_script("hello.py", ws)
            self.assertIn("Exit code: 0", run_out)
            self.assertIn("hello from workspace", run_out)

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
                [{"heading": "What is AI?", "bullets": ["Local LLMs", "Voice bots"]}],
                ws,
            )
            if Presentation is None:
                self.assertIn("python-pptx is not installed", ppt_res)
            else:
                self.assertIn("Created PowerPoint presentation: workspace/deck.pptx", ppt_res)

            pdf_res = create_pdf("summary", "Jarvis Summary", "Hello Ankush — welcome!", ws)
            if FPDF is None:
                self.assertIn("fpdf2 is not installed", pdf_res)
            else:
                self.assertIn("Created PDF document: workspace/summary.pdf", pdf_res)
                if PdfReader is not None:
                    extracted = read_pdf_text("summary.pdf", ws)
                    self.assertIn("Jarvis Summary", extracted)


if __name__ == "__main__":
    unittest.main()
