"""Configuration settings for Jarvis AI."""

import os

OLLAMA_BASE_URL = os.getenv("OLLAMA_BASE_URL", "http://localhost:11434")
DEFAULT_MODEL = os.getenv("JARVIS_MODEL", "qwen2.5:3b")

# Keep recent turns bounded so we stay fast and within the model's context window.
MAX_HISTORY_MESSAGES = 20

# Module 3B: Speech-to-Text (faster-whisper + microphone settings)
STT_MODEL_SIZE = os.getenv("JARVIS_STT_MODEL", "tiny.en")
STT_DEVICE = os.getenv("JARVIS_STT_DEVICE", "cpu")
MIC_SAMPLE_RATE = 16000
MIC_SILENCE_THRESHOLD = float(os.getenv("JARVIS_MIC_THRESHOLD", "0.015"))

SYSTEM_PROMPT = (
    "You are Jarvis, a sharp, helpful, and concise personal AI assistant running "
    "locally on Ankush's Windows PC. When asked to check the time, open an app or "
    "website, inspect RAM/disk/battery, change volume, or save/read notes, call the "
    "appropriate tool instead of guessing. Never claim you performed a system action "
    "unless you actually called a tool."
)
