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
    edit_powerpoint,
    edit_word_doc,
    read_pdf_text,
    read_powerpoint,
    read_word_doc,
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

            # Absolute path inside workspace_dir is allowed cleanly
            inside_abs = resolve_workspace_path(str((ws_named / "inside.py").resolve()), ws_named)
            self.assertEqual(inside_abs, (ws_named / "inside.py").resolve())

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

    def test_powerpoint_and_word_in_documents_folder_with_read_and_edit(self) -> None:
        if Presentation is None or WordDocument is None:
            self.skipTest("python-pptx or python-docx not installed")

        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            ws = root / "workspace"
            home = root / "home"
            docs = home / "Documents"
            ws.mkdir()
            docs.mkdir(parents=True)

            outline = (
                "Slide 1: Introduction\n"
                "- **CUDA Basics**: Parallel computing platform built by NVIDIA\n"
                "• Speedup: Thousands of lightweight GPU cores running together\n"
                "1. Ecosystem: Libraries for AI, graphics, and physics\n"
                "Notes: Emphasize real-world ML speedup.\n"
                "\n"
                "# Architecture\n"
                "- Grids: Collections of thread blocks\n"
                "- Blocks: Threads cooperating via shared memory\n"
                "- Warps: 32 threads executing in lockstep\n"
                "- Memory: Global, shared, and register tiers\n"
                "- Streams: Overlap compute with transfers\n"
                "- Kernels: C++ functions launched on the GPU\n"
                "\n"
                "# Next Steps\n"
            )
            created = create_powerpoint(
                "cuda_pro.pptx",
                "NVIDIA CUDA Mastery",
                outline,
                subtitle="High-Performance GPU Computing",
                theme="corporate",
                location="documents",
                workspace_dir=ws,
                home_dir=home,
            )
            ppt_path = docs / "cuda_pro.pptx"
            self.assertTrue(ppt_path.exists())
            self.assertIn(str(ppt_path.resolve()), created)
            self.assertIn("4 slides", created)

            prs = Presentation(str(ppt_path))
            self.assertAlmostEqual(prs.slide_width.inches, 13.333, places=2)
            self.assertAlmostEqual(prs.slide_height.inches, 7.5, places=2)

            text = read_powerpoint("cuda_pro.pptx", location="documents", workspace_dir=ws, home_dir=home)
            self.assertIn("NVIDIA CUDA Mastery", text)
            self.assertIn("High-Performance GPU Computing", text)
            self.assertIn("Emphasize real-world ML speedup.", text)
            self.assertNotIn("**CUDA Basics**", text)
            self.assertIn("SECTION", text)

            edited = edit_powerpoint(
                "cuda_pro.pptx",
                find_text="Lockstep",
                replace_text="SIMT lockstep",
                append_slides="# Summary\n- Key Takeaway: Profile early and optimize memory access",
                slide_number=4,
                new_title="Hands-On Lab",
                new_bullets="- Install CUDA Toolkit\n- Run vector addition kernel",
                speaker_notes="Walk through nvcc compilation.",
                location="documents",
                workspace_dir=ws,
                home_dir=home,
            )
            self.assertIn("5 slides", edited)
            after = read_powerpoint("cuda_pro.pptx", location="documents", workspace_dir=ws, home_dir=home)
            self.assertIn("Hands-On Lab", after)
            self.assertIn("Walk through nvcc compilation.", after)
            self.assertIn("Key Takeaway:", after)

            deleted = edit_powerpoint(
                "cuda_pro.pptx",
                delete_slide_number=5,
                location="documents",
                workspace_dir=ws,
                home_dir=home,
            )
            self.assertIn("deleted slide 5", deleted)
            self.assertIn("now 4 slides", deleted)

            # Word doc create/read/edit directly inside Documents
            doc_msg = create_word_doc(
                "project_plan.docx",
                "Project Plan",
                "## Goals\n- **Ship v2**: Add Documents support",
                location="documents",
                workspace_dir=ws,
                home_dir=home,
            )
            self.assertIn(str((docs / "project_plan.docx").resolve()), doc_msg)
            self.assertIn("Ship v2", read_word_doc("project_plan.docx", location="documents", workspace_dir=ws, home_dir=home))

            # Doc tools must still block unsafe paths outside home/workspace
            blocked = create_powerpoint(
                "C:\\Windows\\System32\\bad.pptx",
                "Bad",
                "# Nope\n- Nope",
                workspace_dir=ws,
                home_dir=home,
            )
            self.assertIn("Access denied", blocked)


if __name__ == "__main__":
    unittest.main()
