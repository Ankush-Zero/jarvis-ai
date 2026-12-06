# J.A.R.V.I.S. — Local AI Chatbot & Voice Assistant

An offline-first personal AI assistant for Windows built in Python with **Ollama**, **faster-whisper**, **pyttsx3**, and a **FastAPI** HUD dashboard.

## Features

- **100% Local AI Brain (Ollama):** Streams replies with short-term conversation memory (`qwen2.5:3b` by default).
- **Two-Way Voice:**
  - **Speech-to-Text (Ears):** Offline mic capture with automatic silence detection (`sounddevice` + `faster-whisper`).
  - **Text-to-Speech (Voice):** Offline spoken replies via Windows SAPI5 (`pyttsx3`).
- **Hands-Free Wake Word:** Say **"Hey Jarvis"** in `/wake` mode—Jarvis replies **"Yes sir!"** and executes your command.
- **Safe Windows System Control (Tool Calling):**
  - Check local date & time (`get_current_datetime`)
  - Launch allowlisted apps (`open_application`: Notepad, Calculator, VS Code, Terminal, Chrome, Edge, Explorer, Settings, Task Manager)
  - Open websites & web searches (`open_website`)
  - Inspect disk, RAM, and battery health (`get_system_status`)
  - Control speaker volume (`set_volume`: up, down, mute)
  - Save & read persistent personal notes (`save_note`, `read_notes` in `data/notes.txt`)
- **Web UI Dashboard:** Futuristic browser interface with live streaming, inline action logs, mic input, PC telemetry, and quick actions.
- **One-Click Launchers:** Double-click `start_jarvis_web.bat` or `start_jarvis_cli.bat` on Windows.

## Architecture

```text
[Text / Mic / "Hey Jarvis"]
        │
        ▼
[faster-whisper STT] ──► [JarvisBrain (Ollama /api/chat + Tool Calling)] ──► [pyttsx3 TTS / Web HUD]
                                         │
                                         ▼
                           [Windows System Control Tools]
```

## Project Structure

```text
jarvis-ai/
├── jarvis/
│   ├── brain.py          # Ollama streaming client, memory, and tool-call loop
│   ├── config.py         # Model, mic, and prompt configuration
│   ├── tools.py          # Safe Windows system actions and JSON tool schemas
│   ├── voice_in.py       # Mic recording (RMS silence detection) + faster-whisper
│   ├── voice_out.py      # Markdown cleanup + pyttsx3 TTS wrapper
│   ├── wake_word.py      # Energy-gated "Hey Jarvis" wake-word listener
│   ├── web.py            # FastAPI server + NDJSON streaming API
│   └── static/index.html # Web HUD dashboard
├── tests/                # Unit tests for every module
├── main.py               # CLI & --web entry point
├── start_jarvis_web.bat  # Double-click launcher for Web Dashboard
├── start_jarvis_cli.bat  # Double-click launcher for Terminal + Wake Word
├── requirements.txt
└── .env.example
```

## Setup (Windows)

1. **Install prerequisites:**
   - [Python 3.10+](https://www.python.org/downloads/)
   - [Ollama](https://ollama.com/download/windows)
2. **Pull a local model:**
   ```powershell
   ollama pull qwen2.5:3b
   ```
3. **Create virtual environment & install dependencies:**
   ```powershell
   python -m venv venv
   .\venv\Scripts\pip install -r requirements.txt
   ```

## Usage

### Option 1: Double-Click Launchers
- **Web Dashboard:** Double-click `start_jarvis_web.bat` (auto-opens `http://127.0.0.1:8000`).
- **Terminal + Voice:** Double-click `start_jarvis_cli.bat`.

### Option 2: Terminal Commands
```powershell
# Launch Web Dashboard
.\venv\Scripts\python main.py --web

# Launch Terminal Chat & Voice
.\venv\Scripts\python main.py
```

Inside terminal mode:
- Press **`Enter`** on a blank line to speak once
- Type **`/wake`** for hands-free **"Hey Jarvis"** mode
- Type **`/talk`** for continuous voice conversation
- Type **`/voice`** to toggle spoken replies, **`/reset`** to clear memory, **`/exit`** to quit

## Running Tests

```powershell
.\venv\Scripts\python -m unittest discover -s tests -v
```

## License

MIT — see [LICENSE](LICENSE).
