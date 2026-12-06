"""Web UI Dashboard for Jarvis AI using FastAPI."""

from __future__ import annotations

import ctypes
import json
import os
import queue
import threading
import webbrowser
from pathlib import Path
from typing import Any, Iterator

from jarvis.brain import BrainError, JarvisBrain
from jarvis.tools import get_system_status, read_notes
from jarvis.voice_in import VoiceInput, VoiceInputError
from jarvis.voice_out import VoiceOutput, VoiceOutputError
from jarvis.workspace_tools import list_workspace_files

try:
    from fastapi import FastAPI
    from fastapi.responses import HTMLResponse, JSONResponse, StreamingResponse
    from pydantic import BaseModel
except ImportError:  # pragma: no cover - handled cleanly if FastAPI isn't installed yet
    FastAPI = None  # type: ignore[assignment]
    HTMLResponse = None  # type: ignore[assignment]
    JSONResponse = None  # type: ignore[assignment]
    StreamingResponse = None  # type: ignore[assignment]
    BaseModel = object  # type: ignore[assignment,misc]

STATIC_HTML_PATH = Path(__file__).parent / "static" / "index.html"


class WebUIError(RuntimeError):
    """Raised when the Web UI server cannot start due to missing packages."""


class ChatRequest(BaseModel):  # type: ignore[valid-type,misc]
    """Payload for POST /api/chat (defined at module scope for FastAPI annotations)."""

    message: str
    speak: bool = False


class RememberRequest(BaseModel):  # type: ignore[valid-type,misc]
    """Payload for POST /api/remember."""

    fact: str


class _SpeechWorker:
    """Runs pyttsx3 on one dedicated thread with Windows COM initialized."""

    def __init__(self) -> None:
        self._queue: queue.Queue[tuple[str, int | None]] = queue.Queue()
        self.available = False
        self._ready = threading.Event()
        self._thread = threading.Thread(target=self._run, daemon=True)
        self._thread.start()
        self._ready.wait(timeout=4.0)

    def _run(self) -> None:
        com_initialized = False
        if os.name == "nt" and hasattr(ctypes, "windll"):
            try:
                ctypes.windll.ole32.CoInitialize(None)
                com_initialized = True
            except Exception:
                pass

        try:
            speaker: VoiceOutput | None = VoiceOutput()
            self.available = True
        except Exception as exc:
            print(f"[Note] Web voice output unavailable: {exc}")
            speaker = None
            self.available = False
        finally:
            self._ready.set()

        if speaker is None:
            if com_initialized:
                ctypes.windll.ole32.CoUninitialize()
            return

        while True:
            text, rate = self._queue.get()
            try:
                speaker.speak(text, rate=rate)
            except Exception:
                pass
            finally:
                self._queue.task_done()

    def speak_async(self, text: str, rate: int | None = None) -> None:
        if self.available and text.strip():
            self._queue.put((text, rate))


def create_app(
    brain: JarvisBrain | None = None,
    listener: VoiceInput | None = None,
    speech_worker: Any | None = None,
) -> Any:
    """Create and configure the FastAPI application for the Jarvis Web Dashboard."""
    if FastAPI is None:
        raise WebUIError(
            "FastAPI/Uvicorn are not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"
        )

    app_brain = brain or JarvisBrain()
    if listener is None:
        try:
            app_listener: VoiceInput | None = VoiceInput()
        except VoiceInputError:
            app_listener = None
    else:
        app_listener = listener

    app_speaker = speech_worker if speech_worker is not None else _SpeechWorker()
    app = FastAPI(title="Jarvis AI Dashboard")

    @app.get("/", response_class=HTMLResponse)
    def index() -> HTMLResponse:
        html = STATIC_HTML_PATH.read_text(encoding="utf-8")
        return HTMLResponse(content=html)

    @app.get("/api/status")
    def status() -> dict[str, Any]:
        running, models = app_brain.check_status()
        return {
            "ollama_running": running,
            "model": app_brain.model,
            "model_available": app_brain.model in models,
            "system_status": get_system_status(),
            "voice_output_available": bool(getattr(app_speaker, "available", False)),
            "voice_input_available": app_listener is not None,
            "notes": read_notes(),
            "memories": app_brain.memory.list_memories(),
            "workspace_files": list_workspace_files(),
        }

    @app.post("/api/chat")
    def chat(payload: ChatRequest) -> StreamingResponse:
        def event_stream() -> Iterator[str]:
            actions: list[dict[str, Any]] = []
            reply_parts: list[str] = []

            def record_action(name: str, args: dict[str, Any], result: str) -> None:
                actions.append({"name": name, "args": args, "result": result})

            try:
                for token in app_brain.chat_stream(
                    payload.message,
                    on_tool_call=record_action,
                ):
                    while actions:
                        act = actions.pop(0)
                        yield json.dumps({"type": "action", **act}) + "\n"
                    reply_parts.append(token)
                    yield json.dumps({"type": "token", "content": token}) + "\n"

                while actions:
                    act = actions.pop(0)
                    yield json.dumps({"type": "action", **act}) + "\n"

                full_reply = "".join(reply_parts)
                mood = getattr(app_brain, "last_mood", None)
                mood_name = getattr(mood, "mood", "neutral")
                speech_rate = getattr(mood, "speech_rate", None)
                yield json.dumps({"type": "mood", "mood": mood_name}) + "\n"

                if payload.speak and full_reply:
                    app_speaker.speak_async(full_reply, rate=speech_rate)

                yield json.dumps({"type": "done"}) + "\n"
            except (BrainError, Exception) as exc:
                yield json.dumps({"type": "error", "message": str(exc)}) + "\n"

        return StreamingResponse(event_stream(), media_type="application/x-ndjson")

    @app.post("/api/listen")
    def listen() -> JSONResponse:
        if app_listener is None:
            return JSONResponse(
                {"error": "Voice input is unavailable. Install voice packages first."},
                status_code=503,
            )
        try:
            transcript = app_listener.listen()
            return JSONResponse({"transcript": transcript})
        except VoiceInputError as exc:
            return JSONResponse({"error": str(exc)}, status_code=500)

    @app.post("/api/remember")
    def remember(payload: RememberRequest) -> dict[str, str]:
        return {"message": app_brain.memory.remember(payload.fact)}

    @app.post("/api/reset")
    def reset() -> dict[str, bool]:
        app_brain.reset()
        return {"ok": True}

    return app


def run_web_server(
    host: str = "127.0.0.1",
    port: int = 8000,
    open_browser: bool = True,
) -> None:
    """Start the Uvicorn server and optionally open the Web UI in the browser."""
    try:
        import uvicorn
    except ImportError as exc:
        raise WebUIError(
            "uvicorn is not installed. Run: .\\venv\\Scripts\\pip install -r requirements.txt"
        ) from exc

    app = create_app()
    print("Warming up Ollama model (if running)...", flush=True)
    try:
        JarvisBrain().warm_up()
    except BrainError:
        pass

    url = f"http://{host}:{port}"
    print(f"Starting Jarvis Web Dashboard at {url}")
    if open_browser:
        timer = threading.Timer(1.2, webbrowser.open, args=[url])
        timer.daemon = True
        timer.start()

    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    run_web_server()
