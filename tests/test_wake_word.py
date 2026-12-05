"""Unit tests for jarvis.wake_word."""

import unittest
from unittest.mock import MagicMock

from jarvis.wake_word import WakeWordListener, extract_command_after_wake_word


class TestWakeWord(unittest.TestCase):
    def test_extract_wake_word_with_inline_command(self) -> None:
        triggered, cmd = extract_command_after_wake_word("Hey Jarvis, open calculator")
        self.assertTrue(triggered)
        self.assertEqual(cmd, "open calculator")

    def test_extract_wake_word_alone(self) -> None:
        triggered, cmd = extract_command_after_wake_word("Hey Jarvis!")
        self.assertTrue(triggered)
        self.assertEqual(cmd, "")

    def test_non_wake_phrase_ignored(self) -> None:
        triggered, cmd = extract_command_after_wake_word("What is the weather today")
        self.assertFalse(triggered)
        self.assertEqual(cmd, "")

    def test_wait_for_wake_word_loops_until_triggered(self) -> None:
        mock_vi = MagicMock()
        mock_vi.record_until_silence.side_effect = ["clip1", "clip2"]
        mock_vi.transcribe.side_effect = ["random background chatter", "Hey Jarvis check status"]

        listener = WakeWordListener(mock_vi)
        command = listener.wait_for_wake_word()
        self.assertEqual(command, "check status")
        self.assertEqual(mock_vi.transcribe.call_count, 2)


if __name__ == "__main__":
    unittest.main()
