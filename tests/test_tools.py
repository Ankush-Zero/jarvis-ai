"""Unit tests for jarvis.tools (safe system control actions)."""

import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from jarvis.tools import (
    execute_tool,
    get_current_datetime,
    get_system_status,
    open_application,
    open_website,
    read_notes,
    save_note,
    set_volume,
)


class TestJarvisTools(unittest.TestCase):
    def test_get_current_datetime_returns_formatted_string(self) -> None:
        result = get_current_datetime()
        self.assertIn("Current local date and time:", result)

    def test_open_application_rejects_unlisted_app(self) -> None:
        result = open_application("rm -rf /")
        self.assertIn("Unsupported app", result)

    def test_open_application_launches_allowlisted_app(self) -> None:
        with patch("jarvis.tools.os.startfile", create=True) as mock_start:
            result = open_application("Notepad")
        mock_start.assert_called_once_with("notepad.exe")
        self.assertEqual(result, "Opened notepad.")

    def test_open_website_normalizes_shortcut_and_blocks_bad_scheme(self) -> None:
        with patch("jarvis.tools.webbrowser.open") as mock_open:
            res = open_website("youtube")
        mock_open.assert_called_once_with("https://www.youtube.com")
        self.assertIn("https://www.youtube.com", res)

        blocked = open_website("file:///C:/Windows/System32")
        self.assertIn("Blocked unsupported URL scheme", blocked)

    def test_save_and_read_notes_round_trip(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            notes_file = Path(tmp_dir) / "notes.txt"
            self.assertIn("do not have any saved notes", read_notes(notes_file))
            save_note("Buy milk", notes_path=notes_file)
            output = read_notes(notes_file)
            self.assertIn("Buy milk", output)

    def test_get_system_status_includes_disk(self) -> None:
        status = get_system_status()
        self.assertIn("Disk (", status)

    def test_set_volume_rejects_invalid_action(self) -> None:
        self.assertIn("Invalid volume action", set_volume("max_blast"))

    def test_execute_tool_handles_unknown_tool_and_aliases(self) -> None:
        self.assertEqual(execute_tool("nonexistent", {}), "Unknown tool 'nonexistent'.")
        with tempfile.TemporaryDirectory() as tmp_dir:
            out = execute_tool("save_note", {"note": "Alias test", "notes_path": Path(tmp_dir) / "n.txt"})
            self.assertIn("Saved note: Alias test", out)
        with patch("jarvis.tools.os.startfile", create=True) as mock_start:
            res = execute_tool("open_user_path", {"target": "documents"})
            self.assertIn("Opened:", res)
            mock_start.assert_called_once()
        with tempfile.TemporaryDirectory() as tmp_dir:
            ws_file = Path(tmp_dir) / "sample.py"
            out = execute_tool(
                "create_user_file",
                {"file_path": str(ws_file), "code": "print(42)", "overwrite": True},
            )
            self.assertIn("Created file:", out)
            self.assertEqual(ws_file.read_text(encoding="utf-8"), "print(42)")

            ws_alias_file = Path(tmp_dir) / "alias_ws.txt"
            out_alias = execute_tool(
                "create_file",
                {"filename": str(ws_alias_file), "content": "ok"},
            )
            self.assertIn("Created file:", out_alias)
            self.assertEqual(ws_alias_file.read_text(encoding="utf-8"), "ok")


if __name__ == "__main__":
    unittest.main()
