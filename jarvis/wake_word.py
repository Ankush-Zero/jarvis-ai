"""Wake Word detector ('Hey Jarvis') built on top of VoiceInput."""

from __future__ import annotations

import re
from typing import Callable

from jarvis.voice_in import VoiceInput

DEFAULT_WAKE_WORDS = ("hey jarvis", "ok jarvis", "jarvis")


def extract_command_after_wake_word(
    transcript: str,
    wake_words: tuple[str, ...] = DEFAULT_WAKE_WORDS,
) -> tuple[bool, str]:
    """Check if transcript contains a wake word and return (triggered, trailing_command)."""
    text = transcript.strip()
    if not text:
        return False, ""

    # Sort longest first so "hey jarvis" matches before plain "jarvis".
    ordered = sorted(wake_words, key=len, reverse=True)
    pattern = r"\b(?:" + "|".join(re.escape(w) for w in ordered) + r")\b[:,.!?\s-]*"
    match = re.search(pattern, text, flags=re.IGNORECASE)
    if not match:
        return False, ""

    trailing = text[match.end() :].strip()
    return True, trailing


class WakeWordListener:
    """Listens passively for 'Hey Jarvis' using energy-gated short audio clips."""

    def __init__(
        self,
        voice_input: VoiceInput,
        wake_words: tuple[str, ...] = DEFAULT_WAKE_WORDS,
    ) -> None:
        self.voice_input = voice_input
        self.wake_words = wake_words

    def wait_for_wake_word(
        self,
        on_heard: Callable[[str], None] | None = None,
    ) -> str:
        """Block until a wake word is heard; return any inline command after it."""
        while True:
            audio = self.voice_input.record_until_silence(
                start_timeout=30.0,
                silence_duration=0.7,
                max_duration=4.0,
            )
            transcript = self.voice_input.transcribe(audio)
            if not transcript:
                continue

            if on_heard is not None:
                on_heard(transcript)

            triggered, trailing_command = extract_command_after_wake_word(
                transcript,
                self.wake_words,
            )
            if triggered:
                return trailing_command
