"""Unit tests for jarvis.brain (mocked so they run offline without Ollama)."""

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import MagicMock, patch

import requests

from jarvis.brain import BrainError, JarvisBrain
from jarvis.memory import PersistentMemory


class TestJarvisBrain(unittest.TestCase):
    def _make_brain(self, **kwargs) -> JarvisBrain:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        kwargs.setdefault("memory", PersistentMemory(path=Path(tmp.name) / "mem.json"))
        return JarvisBrain(**kwargs)

    def test_chat_stream_assembles_reply_and_updates_history(self) -> None:
        brain = self._make_brain(model="qwen2.5:3b", max_history=4)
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

    def test_chat_executes_tool_call_and_returns_followup_reply(self) -> None:
        tool_resp = MagicMock()
        tool_resp.__enter__.return_value = tool_resp
        tool_resp.status_code = 200
        tool_resp.iter_lines.return_value = [
            json.dumps(
                {
                    "message": {
                        "content": "",
                        "tool_calls": [
                            {"function": {"name": "open_application", "arguments": {"app_name": "notepad"}}}
                        ],
                    },
                    "done": True,
                }
            )
        ]

        final_resp = MagicMock()
        final_resp.__enter__.return_value = final_resp
        final_resp.status_code = 200
        final_resp.iter_lines.return_value = [
            json.dumps({"message": {"content": "Opened Notepad for you."}, "done": True})
        ]

        recorded_actions: list[tuple[str, dict, str]] = []
        brain = self._make_brain(
            tool_executor=lambda name, args: f"ran {name}:{args['app_name']}",
        )

        with patch("jarvis.brain.requests.post", side_effect=[tool_resp, final_resp]) as mock_post:
            reply = brain.chat(
                "Open notepad",
                on_tool_call=lambda n, a, r: recorded_actions.append((n, a, r)),
            )

        self.assertEqual(reply, "Opened Notepad for you.")
        self.assertEqual(recorded_actions, [("open_application", {"app_name": "notepad"}, "ran open_application:notepad")])
        self.assertEqual(mock_post.call_count, 2)
        second_messages = mock_post.call_args_list[1].kwargs["json"]["messages"]
        self.assertEqual(second_messages[-1], {"role": "tool", "content": "ran open_application:notepad"})

    def test_empty_response_retries_without_tools(self) -> None:
        empty_resp = MagicMock()
        empty_resp.__enter__.return_value = empty_resp
        empty_resp.status_code = 200
        empty_resp.iter_lines.return_value = [
            json.dumps({"message": {"content": ""}, "done": True})
        ]

        fallback_resp = MagicMock()
        fallback_resp.__enter__.return_value = fallback_resp
        fallback_resp.status_code = 200
        fallback_resp.iter_lines.return_value = [
            json.dumps({"message": {"content": "Recovered reply!"}, "done": True})
        ]

        brain = self._make_brain()
        with patch("jarvis.brain.requests.post", side_effect=[empty_resp, fallback_resp]) as mock_post:
            reply = brain.chat("make a ppt")

        self.assertEqual(reply, "Recovered reply!")
        self.assertNotIn("tools", mock_post.call_args_list[1].kwargs["json"])

    def test_connection_error_raises_brain_error(self) -> None:
        brain = JarvisBrain()
        with patch(
            "jarvis.brain.requests.post",
            side_effect=requests.ConnectionError("refused"),
        ):
            with self.assertRaises(BrainError):
                brain.chat("Hello")

    def test_chat_parses_text_json_tool_calls_without_leaking_json(self) -> None:
        tool_resp = MagicMock()
        tool_resp.__enter__.return_value = tool_resp
        tool_resp.status_code = 200
        tool_resp.iter_lines.return_value = [
            json.dumps(
                {
                    "message": {
                        "content": '{"name": "write_workspace_file", "arguments": {"filename": "app.py", "content": "print(1)"}}'
                    },
                    "done": True,
                }
            )
        ]

        final_resp = MagicMock()
        final_resp.__enter__.return_value = final_resp
        final_resp.status_code = 200
        final_resp.iter_lines.return_value = [
            json.dumps({"message": {"content": "Created workspace/app.py."}, "done": True})
        ]

        recorded: list[tuple[str, dict, str]] = []
        brain = self._make_brain(
            model="qwen2.5-coder:7b",
            tool_executor=lambda name, args: f"Saved {args['filename']}",
        )
        with patch("jarvis.brain.requests.post", side_effect=[tool_resp, final_resp]):
            reply = brain.chat(
                "create app.py",
                on_tool_call=lambda n, a, r: recorded.append((n, a, r)),
            )

        self.assertEqual(reply, "Created workspace/app.py.")
        self.assertEqual(
            recorded,
            [("write_workspace_file", {"filename": "app.py", "content": "print(1)"}, "Saved app.py")],
        )

    def test_set_model_updates_active_model(self) -> None:
        brain = self._make_brain(model="qwen2.5:3b")
        self.assertEqual(brain.set_model("qwen2.5-coder:7b"), "qwen2.5-coder:7b")
        self.assertEqual(brain.model, "qwen2.5-coder:7b")
        with self.assertRaises(BrainError):
            brain.set_model("   ")


if __name__ == "__main__":
    unittest.main()
