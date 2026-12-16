"""Unit tests for jarvis.voice_out."""

import unittest
from unittest.mock import MagicMock, patch

from jarvis.voice_out import VoiceOutput, VoiceOutputError, clean_text_for_speech


class TestVoiceOutput(unittest.TestCase):
    def test_clean_text_for_speech_strips_markdown(self) -> None:
        raw = "### Hello **Ankush**!\n- Use `ollama pull` now.\n```py\nx = 1\n```"
        cleaned = clean_text_for_speech(raw)
        self.assertEqual(cleaned, "Hello Ankush! Use ollama pull now. code snippet omitted.")

    def test_speak_invokes_pyttsx3_engine(self) -> None:
        mock_engine = MagicMock()
        mock_pyttsx3 = MagicMock()
        mock_pyttsx3.init.return_value = mock_engine

        with patch("jarvis.voice_out.pyttsx3", mock_pyttsx3):
            tts = VoiceOutput(rate=190, volume=0.9)
            tts.speak("**Yes sir!**")

        mock_engine.setProperty.assert_any_call("rate", 190)
        mock_engine.setProperty.assert_any_call("volume", 0.9)
        mock_engine.say.assert_called_once_with("Yes sir!")
        mock_engine.runAndWait.assert_called_once()

        tts.stop()
        mock_engine.stop.assert_called_once()

    def test_missing_pyttsx3_raises_voice_output_error(self) -> None:
        with patch("jarvis.voice_out.pyttsx3", None):
            with self.assertRaises(VoiceOutputError):
                VoiceOutput()


if __name__ == "__main__":
    unittest.main()
