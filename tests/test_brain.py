"""Unit tests for jarvis.brain (mocked so they run offline without Ollama)."""

import json
import unittest
from unittest.mock import MagicMock, patch

import requests

from jarvis.brain import BrainError, JarvisBrain


class TestJarvisBrain(unittest.TestCase):
    def test_chat_stream_assembles_reply_and_updates_history(self) -> None:
        brain = JarvisBrain(model="qwen2.5:3b", max_history=4)
        fake_lines = [
            json.dumps({"message": {"content": "Hello"}, "done": False}),
            json.dumps({"message": {"content": " there!"}, "done": True}),
        ]
        mock_resp = MagicMock()
        mock_resp.__enter__.return_value = mock_resp
        mock_resp.status_code = 200
        mock_resp.iter_lines.return_value = fake_lines

        with patch("jarvis.brain.requests.post", return_value=mock_resp) as mock_post:
            reply = brain.chat("Hi Jarvis")

        self.assertEqual(reply, "Hello there!")
        self.assertEqual(
            brain.history,
            [
                {"role": "user", "content": "Hi Jarvis"},
                {"role": "assistant", "content": "Hello there!"},
            ],
        )
        sent_payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_payload["model"], "qwen2.5:3b")
        self.assertEqual(sent_payload["messages"][0]["role"], "system")
        self.assertEqual(sent_payload["messages"][1], {"role": "user", "content": "Hi Jarvis"})

    def test_history_is_trimmed_to_max_history(self) -> None:
        brain = JarvisBrain(max_history=2)
        brain._record_turn("q1", "a1")
        brain._record_turn("q2", "a2")

        self.assertEqual(
            brain.history,
            [
                {"role": "user", "content": "q2"},
                {"role": "assistant", "content": "a2"},
            ],
        )

    def test_warm_up_sends_empty_messages_preload(self) -> None:
        brain = JarvisBrain(model="qwen2.5:3b")
        mock_resp = MagicMock()
        mock_resp.status_code = 200

        with patch("jarvis.brain.requests.post", return_value=mock_resp) as mock_post:
            brain.warm_up()

        sent_payload = mock_post.call_args.kwargs["json"]
        self.assertEqual(sent_payload["model"], "qwen2.5:3b")
        self.assertEqual(sent_payload["messages"], [])

    def test_connection_error_raises_brain_error(self) -> None:
        brain = JarvisBrain()
        with patch(
            "jarvis.brain.requests.post",
            side_effect=requests.ConnectionError("refused"),
        ):
            with self.assertRaises(BrainError):
                brain.chat("Hello")


if __name__ == "__main__":
    unittest.main()
