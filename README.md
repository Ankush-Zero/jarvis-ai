# Jarvis AI Assistant

A personal, offline-first AI chatbot and voice assistant built step by step in Python using a local LLM (**Ollama**).

## Architecture Overview

```text
[Mic / Text Input] -> [Speech-to-Text] -> [LLM Brain + Tools (Ollama)] -> [Text-to-Speech] -> [Speaker / Web UI]
```

## Learning Roadmap

1. **Project Setup & Git** — Virtual environment, `.gitignore`, modular folder structure.
2. **The Brain (Local LLM)** — Talking to Ollama over HTTP, system prompts, and conversation memory.
3. **Voice Output (TTS)** — Converting AI responses to spoken audio.
4. **Voice Input (STT)** — Transcribing microphone audio to text.
5. **Hands (System Actions & Tools)** — Letting Jarvis tell time, open apps/websites, and save notes.
6. **Wake Word & Web Dashboard** — Hands-free *"Hey Jarvis"* activation and a browser UI.
