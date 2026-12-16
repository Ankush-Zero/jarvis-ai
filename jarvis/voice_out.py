"""Voice Output (Text-to-Speech) using Windows SAPI5 via pyttsx3."""

from __future__ import annotations

import re

try:
    import pyttsx3
except ImportError:  # pragma: no cover - handled gracefully when not installed yet
    pyttsx3 = None


def clean_text_for_speech(text: str) -> str:
    """Strip common Markdown syntax so TTS reads natural sentences."""
    cleaned = re.sub(r"```[\s\S]*?```", " code snippet omitted. ", text)
    cleaned = re.sub(r"`([^`]+)`", r"\1", cleaned)
    cleaned = re.sub(r"\*\*([^*]+)\*\*", r"\1", cleaned)
    cleaned = re.sub(r"\*([^*]+)\*", r"\1", cleaned)
    cleaned = re.sub(r"^#{1,6}\s*", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"^\s*[-*•]\s+", "", cleaned, flags=re.MULTILINE)
    cleaned = re.sub(r"\s+", " ", cleaned)
    return cleaned.strip()


class VoiceOutputError(RuntimeError):
    """Raised when the TTS engine cannot be initialized."""


class VoiceOutput:
    """Offline Text-to-Speech wrapper for Jarvis."""

    def __init__(self, rate: int = 180, volume: float = 1.0) -> None:
        if pyttsx3 is None:
            raise VoiceOutputError(
                "pyttsx3 is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"
            )
        self.default_rate = rate
        self.engine = pyttsx3.init()
        self.engine.setProperty("rate", rate)
        self.engine.setProperty("volume", volume)

    def speak(self, text: str, rate: int | None = None) -> None:
        """Speak the given text aloud after cleaning Markdown formatting."""
        spoken = clean_text_for_speech(text)
        if not spoken:
            return
        self.engine.setProperty("rate", rate if rate is not None else self.default_rate)
        self.engine.say(spoken)
        self.engine.runAndWait()

    def stop(self) -> None:
        """Stop any ongoing or queued speech output."""
        try:
            self.engine.stop()
        except Exception:
            pass
