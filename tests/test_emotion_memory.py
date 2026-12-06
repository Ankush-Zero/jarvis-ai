"""Unit tests for jarvis.emotion and jarvis.memory."""

import tempfile
import unittest
from pathlib import Path

from jarvis.emotion import detect_emotion
from jarvis.memory import PersistentMemory


class TestEmotionAndMemory(unittest.TestCase):
    def test_detect_emotion_recognizes_frustrated_excited_sad_and_neutral(self) -> None:
        self.assertEqual(detect_emotion("Ugh this is broken and frustrating").mood, "frustrated")
        self.assertEqual(detect_emotion("Yay it worked, I am so excited!!").mood, "excited")
        self.assertEqual(detect_emotion("Feeling a bit sad and down today").mood, "sad")
        self.assertEqual(detect_emotion("Open notepad").mood, "neutral")

    def test_persistent_memory_crud_and_prompt_formatting(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            mem = PersistentMemory(path=Path(tmp_dir) / "memory.json")
            self.assertEqual(mem.list_memories(), "No saved memories yet.")
            self.assertEqual(mem.format_for_prompt(), "")

            self.assertIn("Remembered", mem.remember("Ankush loves Python"))
            self.assertIn("already remember", mem.remember("Ankush loves Python"))
            mem.remember("Prefer concise replies")

            self.assertIn("1. Ankush loves Python", mem.list_memories())
            self.assertIn("Ankush loves Python", mem.format_for_prompt())

            self.assertIn("Forgot memory: Ankush loves Python", mem.forget("1"))
            self.assertNotIn("Ankush loves Python", mem.list_memories())
            self.assertIn("Prefer concise replies", mem.list_memories())


if __name__ == "__main__":
    unittest.main()
