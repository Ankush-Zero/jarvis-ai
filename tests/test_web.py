"""Unit tests for jarvis.web (FastAPI dashboard)."""

import json
from types import SimpleNamespace
import unittest
from unittest.mock import MagicMock

from jarvis.web import FastAPI, create_app

if FastAPI is not None:
    from fastapi.testclient import TestClient
else:  # pragma: no cover
    TestClient = None


@unittest.skipIf(FastAPI is None, "fastapi is not installed in this Python environment")
class TestWebDashboard(unittest.TestCase):
    def _build_client(self):
        mock_brain = MagicMock()
        mock_brain.model = "qwen2.5:3b"
        mock_brain.check_status.return_value = (True, ["qwen2.5:3b", "qwen2.5-coder:7b"])
        mock_brain.chat_stream.return_value = iter(["Hello ", "Ankush!"])
        mock_brain.last_mood = SimpleNamespace(mood="excited", speech_rate=192)
        mock_brain.memory.list_memories.return_value = "1. Likes Python"
        mock_brain.memory.remember.return_value = "Remembered: Likes Python"

        mock_speaker = MagicMock()
        mock_speaker.available = True
        mock_listener = MagicMock()
        mock_listener.listen.return_value = "What time is it"

        app = create_app(brain=mock_brain, listener=mock_listener, speech_worker=mock_speaker)
        return TestClient(app), mock_brain, mock_speaker

    def test_index_serves_html(self) -> None:
        client, _, _ = self._build_client()
        res = client.get("/")
        self.assertEqual(res.status_code, 200)
        self.assertIn("J.A.R.V.I.S.", res.text)

    def test_status_returns_telemetry(self) -> None:
        client, _, _ = self._build_client()
        res = client.get("/api/status")
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["ollama_running"])
        self.assertEqual(data["model"], "qwen2.5:3b")
        self.assertEqual(data["available_models"], ["qwen2.5:3b", "qwen2.5-coder:7b"])

    def test_model_switch_endpoint(self) -> None:
        client, mock_brain, _ = self._build_client()
        res = client.post("/api/model", json={"model": "qwen2.5-coder:7b"})
        self.assertEqual(res.status_code, 200)
        data = res.json()
        self.assertTrue(data["ok"])
        self.assertEqual(data["model"], "qwen2.5-coder:7b")
        mock_brain.set_model.assert_called_once_with("qwen2.5-coder:7b")

        missing = client.post("/api/model", json={"model": "nonexistent:99b"})
        self.assertEqual(missing.status_code, 404)

        empty = client.post("/api/model", json={"model": "   "})
        self.assertEqual(empty.status_code, 400)

    def test_chat_streams_ndjson_tokens(self) -> None:
        client, _, mock_speaker = self._build_client()
        res = client.post("/api/chat", json={"message": "Hi", "speak": True})
        self.assertEqual(res.status_code, 200)
        events = [json.loads(line) for line in res.text.strip().splitlines()]
        tokens = "".join(e["content"] for e in events if e["type"] == "token")
        self.assertEqual(tokens, "Hello Ankush!")
        mock_speaker.speak_async.assert_called_once_with("Hello Ankush!", rate=192)

    def test_listen_and_reset_endpoints(self) -> None:
        client, mock_brain, _ = self._build_client()
        listen_res = client.post("/api/listen")
        self.assertEqual(listen_res.status_code, 200)
        self.assertEqual(listen_res.json()["transcript"], "What time is it")

        reset_res = client.post("/api/reset")
        self.assertEqual(reset_res.status_code, 200)
        mock_brain.reset.assert_called_once()

        rem_res = client.post("/api/remember", json={"fact": "Likes Python"})
        self.assertEqual(rem_res.status_code, 200)
        self.assertEqual(rem_res.json()["message"], "Remembered: Likes Python")

    def test_stop_endpoint_stops_speech(self) -> None:
        client, _, mock_speaker = self._build_client()
        res = client.post("/api/stop")
        self.assertEqual(res.status_code, 200)
        self.assertTrue(res.json()["ok"])
        mock_speaker.stop.assert_called_once()


if __name__ == "__main__":
    unittest.main()
