"""Command-line chat & voice entry point for Jarvis (Module 3A)."""

from jarvis.brain import BrainError, JarvisBrain
from jarvis.voice_out import VoiceOutput, VoiceOutputError


def main() -> None:
    brain = JarvisBrain()
    running, models = brain.check_status()

    print("=== Jarvis AI (Chat + Voice Output v0.2) ===")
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

    print(f"Connected to Ollama using model '{brain.model}'.")
    print("Loading model into memory (first start may take 10-30s)...", flush=True)
    try:
        brain.warm_up()
    except BrainError as err:
        print(f"[Error] {err}")
        return

    voice_state = "ON" if voice_enabled else "OFF"
    print(
        f"Ready! Voice output is {voice_state}. "
        "Commands: '/voice' toggle speech, '/reset' clear memory, '/exit' quit.\n"
    )

    while True:
        try:
            user_input = input("You: ").strip()
        except (EOFError, KeyboardInterrupt):
            print("\nGoodbye.")
            break

        if not user_input:
            continue
        if user_input.lower() in {"/exit", "/quit"}:
            print("Goodbye.")
            break
        if user_input.lower() == "/reset":
            brain.reset()
            print("Jarvis: Memory cleared.\n")
            continue
        if user_input.lower() == "/voice":
            if speaker is None:
                print("[!] Install pyttsx3 first: .\\venv\\Scripts\\pip install -r requirements.txt\n")
            else:
                voice_enabled = not voice_enabled
                print(f"Jarvis: Voice output turned {'ON' if voice_enabled else 'OFF'}.\n")
            continue

        print("Jarvis: (thinking...)", end="", flush=True)
        reply_chunks: list[str] = []
        first_chunk = True
        try:
            for chunk in brain.chat_stream(user_input):
                if first_chunk:
                    print("\rJarvis:              \rJarvis: ", end="", flush=True)
                    first_chunk = False
                print(chunk, end="", flush=True)
                reply_chunks.append(chunk)
            if first_chunk:
                print("\rJarvis: (no response returned)", end="")
            print("\n")

            if voice_enabled and speaker is not None and reply_chunks:
                speaker.speak("".join(reply_chunks))
        except BrainError as err:
            print(f"\n[Error] {err}\n")


if __name__ == "__main__":
    main()
