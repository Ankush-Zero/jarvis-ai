"""Command-line chat entry point for Jarvis (Module 2)."""

from jarvis.brain import BrainError, JarvisBrain


def main() -> None:
    brain = JarvisBrain()
    running, models = brain.check_status()

    print("=== Jarvis AI (Text Chat v0.1) ===")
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

    print(f"Connected to Ollama using model '{brain.model}'.")
    print("Type your message, '/reset' to clear memory, or '/exit' to quit.\n")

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

        print("Jarvis: ", end="", flush=True)
        try:
            for chunk in brain.chat_stream(user_input):
                print(chunk, end="", flush=True)
            print("\n")
        except BrainError as err:
            print(f"\n[Error] {err}\n")


if __name__ == "__main__":
    main()
