"""Command-line chat, voice, wake-word, and web dashboard entry point."""

from __future__ import annotations

import argparse
import time

from jarvis.brain import BrainError, JarvisBrain
from jarvis.voice_in import VoiceInput, VoiceInputError
from jarvis.voice_out import VoiceOutput, VoiceOutputError
from jarvis.wake_word import WakeWordListener
from jarvis.web import WebUIError, run_web_server

STOP_TALK_PHRASES = {"stop listening", "exit voice", "stop talking"}


def _print_tool_action(name: str, args: dict[str, object], result: str) -> None:
    """Show the user which local system tool Jarvis ran."""
    arg_str = ", ".join(f"{k}={v!r}" for k, v in args.items())
    print(f"\r[Action] {name}({arg_str}) -> {result}")
    print("Jarvis: (thinking...)", end="", flush=True)


def handle_turn(
    brain: JarvisBrain,
    speaker: VoiceOutput | None,
    user_input: str,
    voice_enabled: bool,
) -> None:
    """Send a single user message to Jarvis, stream the reply, and speak it."""
    print("Jarvis: (thinking...)", end="", flush=True)
    reply_chunks: list[str] = []
    first_chunk = True
    try:
        for chunk in brain.chat_stream(user_input, on_tool_call=_print_tool_action):
            if first_chunk:
                print("\rJarvis:              \rJarvis: ", end="", flush=True)
                first_chunk = False
            print(chunk, end="", flush=True)
            reply_chunks.append(chunk)
        if first_chunk:
            print("\rJarvis: (no response returned)", end="")
        print("\n")

        if voice_enabled and speaker is not None and reply_chunks:
            speaker.speak("".join(reply_chunks), rate=brain.last_mood.speech_rate)
    except BrainError as err:
        print(f"\n[Error] {err}\n")


def run_talk_loop(
    brain: JarvisBrain,
    listener: VoiceInput,
    speaker: VoiceOutput | None,
    voice_enabled: bool,
) -> None:
    """Continuous hands-free voice loop until the user says 'stop listening'."""
    print("Hands-free voice mode ON. Say 'stop listening' or press Ctrl+C to return.\n")
    while True:
        try:
            print("[Listening... speak now]", flush=True)
            spoken_text = listener.listen()
        except KeyboardInterrupt:
            print("\nExiting hands-free voice mode.\n")
            break
        except VoiceInputError as err:
            print(f"[Voice Input Error] {err}\n")
            break

        if not spoken_text:
            print("[No speech detected]\n")
            continue

        print(f"You (voice): {spoken_text}")
        if any(phrase in spoken_text.lower() for phrase in STOP_TALK_PHRASES):
            print("Jarvis: Returning to text prompt.\n")
            break

        handle_turn(brain, speaker, spoken_text, voice_enabled)
        # Brief pause so the mic does not pick up the tail of Jarvis's speaker output.
        time.sleep(0.25)


def run_wake_word_loop(
    brain: JarvisBrain,
    listener: VoiceInput,
    speaker: VoiceOutput | None,
    voice_enabled: bool,
) -> None:
    """Wait passively for 'Hey Jarvis', reply 'Yes sir!', and run the spoken command."""
    wake = WakeWordListener(listener)
    print("Wake-word mode ON. Say 'Hey Jarvis' anytime (or press Ctrl+C to return).\n")
    while True:
        try:
            print("[Waiting for 'Hey Jarvis'...]", flush=True)
            inline_command = wake.wait_for_wake_word()
        except KeyboardInterrupt:
            print("\nExiting wake-word mode.\n")
            break
        except VoiceInputError as err:
            print(f"[Voice Input Error] {err}\n")
            break

        if inline_command:
            command = inline_command
            print(f"You (wake+voice): {command}")
        else:
            print("Jarvis: Yes sir!")
            if voice_enabled and speaker is not None:
                speaker.speak("Yes sir!")
            time.sleep(0.2)
            print("[Listening for command...]", flush=True)
            command = listener.listen()
            if not command:
                print("[Didn't catch a command.]\n")
                continue
            print(f"You (voice): {command}")

        if any(phrase in command.lower() for phrase in STOP_TALK_PHRASES):
            print("Jarvis: Returning to text prompt.\n")
            break

        handle_turn(brain, speaker, command, voice_enabled)
        time.sleep(0.25)


def _resolve_model_choice(query: str, available_models: list[str]) -> str | None:
    """Resolve an exact model name or unique substring (e.g. 'coder' -> 'qwen2.5-coder:7b')."""
    cleaned = query.strip()
    if not cleaned:
        return None
    lower = cleaned.lower()
    for model in available_models:
        if model.lower() == lower:
            return model
    matches = [model for model in available_models if lower in model.lower()]
    if len(matches) == 1:
        return matches[0]
    return None


def main() -> None:
    parser = argparse.ArgumentParser(description="Jarvis AI Assistant")
    parser.add_argument(
        "--web",
        action="store_true",
        help="Launch the Jarvis Web UI Dashboard at http://127.0.0.1:8000",
    )
    args = parser.parse_args()

    if args.web:
        try:
            run_web_server()
        except WebUIError as err:
            print(f"[Error] {err}")
        return

    brain = JarvisBrain()
    running, models = brain.check_status()

    print("=== Jarvis AI (Chat + Voice + System Control + Wake Word v0.5) ===")
    if not running:
        print(
            f"[!] Ollama is not running at {brain.base_url}.\n"
            "    Install/start Ollama, then run: ollama pull " + brain.model
        )
        return

    if brain.model not in models:
        print(
            f"[!] Model '{brain.model}' is not downloaded yet.\n"
            f"    Available models: {models or 'none'}\n"
            f"    Run: ollama pull {brain.model}"
        )
        return

    speaker: VoiceOutput | None = None
    voice_enabled = False
    try:
        speaker = VoiceOutput()
        voice_enabled = True
    except VoiceOutputError as err:
        print(f"[Note] Voice output disabled: {err}")

    listener: VoiceInput | None = None
    try:
        listener = VoiceInput()
    except VoiceInputError as err:
        print(f"[Note] Voice input disabled: {err}")

    print(f"Connected to Ollama using model '{brain.model}'.")
    print("Loading AI brain into memory (first start may take 10-30s)...", flush=True)
    try:
        brain.warm_up()
    except BrainError as err:
        print(f"[Error] {err}")
        return

    if listener is not None:
        print(f"Loading speech recognition model '{listener.model_size}'...", flush=True)
        try:
            listener.warm_up()
        except Exception as err:
            print(f"[Note] Could not load Whisper model: {err}")
            listener = None

    print(
        f"Ready! Voice output: {'ON' if voice_enabled else 'OFF'} | "
        f"Mic input: {'READY' if listener else 'UNAVAILABLE'}\n"
        "Tips: Type a message, press Enter to speak once, '/wake' for 'Hey Jarvis' mode,\n"
        "      '/talk' continuous voice, '/model <name>' switch model, '/remember <fact>',\n"
        "      '/memories', '/forget <id>', '/voice' mute/unmute, '/reset', '/exit'.\n"
        "      (Or 'python main.py --web' for Web UI.)\n"
    )

    while True:
        try:
            user_input = input("You (or Enter to speak): ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not user_input:
            if listener is None:
                print("[!] Voice input unavailable. Install packages or type a message.\n")
                continue
            print("[Listening... speak now]", flush=True)
            try:
                user_input = listener.listen()
            except VoiceInputError as err:
                print(f"[Voice Input Error] {err}\n")
                continue
            if not user_input:
                print("[Didn't catch anything. Try again.]\n")
                continue
            print(f"You (voice): {user_input}")

        cmd = user_input.lower()
        if cmd in {"/exit", "/quit"}:
            print("Goodbye.")
            break
        if cmd == "/reset":
            brain.reset()
            print("Jarvis: Memory cleared.\n")
            continue
        if cmd == "/memories":
            print(f"Jarvis Memories:\n{brain.memory.list_memories()}\n")
            continue
        if cmd.startswith("/remember"):
            fact = user_input[len("/remember") :].strip()
            print(f"Jarvis: {brain.memory.remember(fact)}\n")
            continue
        if cmd.startswith("/forget"):
            target = user_input[len("/forget") :].strip()
            print(f"Jarvis: {brain.memory.forget(target)}\n")
            continue
        if cmd == "/model" or cmd.startswith("/model "):
            arg = user_input[len("/model") :].strip()
            ok, available = brain.check_status()
            if not ok:
                print("[!] Cannot reach Ollama to inspect installed models.\n")
                continue
            if not arg:
                listed = ", ".join(available) if available else "none"
                print(f"Active model: {brain.model}\nInstalled models: {listed}\n")
                continue
            chosen = _resolve_model_choice(arg, available)
            if chosen is None:
                listed = ", ".join(available) if available else "none"
                print(f"[!] Could not match '{arg}'. Installed models: {listed}\n")
                continue
            brain.set_model(chosen)
            print(f"Switching to '{chosen}' and warming up...", flush=True)
            try:
                brain.warm_up()
                print(f"Jarvis: Switched active model to {brain.model}.\n")
            except BrainError as err:
                print(f"[Error] {err}\n")
            continue
        if cmd == "/voice":
            if speaker is None:
                print("[!] Install pyttsx3 first: .\\venv\\Scripts\\pip install -r requirements.txt\n")
            else:
                voice_enabled = not voice_enabled
                print(f"Jarvis: Voice output turned {'ON' if voice_enabled else 'OFF'}.\n")
            continue
        if cmd == "/talk":
            if listener is None:
                print("[!] Install voice packages first: .\\venv\\Scripts\\pip install -r requirements.txt\n")
            else:
                run_talk_loop(brain, listener, speaker, voice_enabled)
            continue
        if cmd == "/wake":
            if listener is None:
                print("[!] Install voice packages first: .\\venv\\Scripts\\pip install -r requirements.txt\n")
            else:
                run_wake_word_loop(brain, listener, speaker, voice_enabled)
            continue

        handle_turn(brain, speaker, user_input, voice_enabled)


if __name__ == "__main__":
    main()
