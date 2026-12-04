"""Configuration settings for Jarvis AI."""

import os

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_MODEL = os.getenv("JARVIS_MODEL", "qwen2.5:3b")

# Keep recent turns bounded so we stay fast and within the model's context window.
MAX_HISTORY_MESSAGES = 20

SYSTEM_PROMPT = (
    "You are Jarvis, a sharp, helpful, and concise personal AI assistant running "
    "locally on the user's Windows PC. Keep answers clear and direct. If you are "
    "unsure about something, say so honestly instead of guessing."
)
