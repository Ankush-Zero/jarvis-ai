"""Emotion & tone detection so Jarvis responds with empathy and adaptive speech rate."""

from __future__ import annotations

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class MoodProfile:
    """Represents the user's detected emotional tone and how Jarvis should adapt."""

    mood: str
    speech_rate: int
    tone_hint: str


_MOOD_RULES: list[tuple[tuple[str, ...], MoodProfile]] = [
    (
        ("frustrated", "angry", "annoying", "annoyed", "hate", "broken", "stuck", "ugh", "useless", "stupid"),
        MoodProfile(
            mood="frustrated",
            speech_rate=166,
            tone_hint="User sounds frustrated. Acknowledge briefly with calm reassurance, avoid defensiveness, and give clear step-by-step help.",
        ),
    ),
    (
        ("stressed", "anxious", "worried", "nervous", "overwhelmed", "panic", "scared", "pressure"),
        MoodProfile(
            mood="anxious",
            speech_rate=162,
            tone_hint="User feels stressed or anxious. Respond calmly, groundingly, and gently break things into simple next steps.",
        ),
    ),
    (
        ("sad", "down", "depressed", "lonely", "upset", "hurt", "cry", "heartbroken", "disappointed"),
        MoodProfile(
            mood="sad",
            speech_rate=158,
            tone_hint="User sounds sad or down. Be warm, empathetic, and supportive first before jumping into advice.",
        ),
    ),
    (
        ("tired", "exhausted", "sleepy", "drained", "burnout", "fatigue"),
        MoodProfile(
            mood="tired",
            speech_rate=162,
            tone_hint="User feels tired. Keep your reply gentle, supportive, and easy to digest.",
        ),
    ),
    (
        ("excited", "awesome", "amazing", "happy", "love", "yay", "woohoo", "great", "proud", "worked", "nice"),
        MoodProfile(
            mood="excited",
            speech_rate=192,
            tone_hint="User sounds upbeat or excited. Match their positive energy warmly and celebrate with them briefly.",
        ),
    ),
]

_NEUTRAL_MOOD = MoodProfile(
    mood="neutral",
    speech_rate=180,
    tone_hint="Respond naturally, warmly, and conversationally.",
)

_CURIOUS_MOOD = MoodProfile(
    mood="curious",
    speech_rate=180,
    tone_hint="User is curious or asking a question. Be engaging, warm, and clear.",
)


def detect_emotion(text: str) -> MoodProfile:
    """Infer a MoodProfile from text cues using lightweight keyword and punctuation rules."""
    cleaned = text.strip().lower()
    if not cleaned:
        return _NEUTRAL_MOOD

    for keywords, profile in _MOOD_RULES:
        pattern = r"\b(?:" + "|".join(re.escape(w) for w in keywords) + r")\b"
        if re.search(pattern, cleaned):
            return profile

    if "!!" in cleaned or cleaned.endswith("!"):
        return _MOOD_RULES[-1][1]

    if "?" in cleaned or cleaned.startswith(("how ", "why ", "what ", "can ", "could ")):
        return _CURIOUS_MOOD

    return _NEUTRAL_MOOD
