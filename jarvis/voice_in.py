"""Voice Input (Speech-to-Text) using sounddevice + faster-whisper."""

from __future__ import annotations

import math
import os
from typing import Any

# Silence noisy Windows symlink warning from huggingface_hub when Developer Mode is off.
os.environ.setdefault("HF_HUB_DISABLE_SYMLINKS_WARNING", "1")

from jarvis.config import MIC_SAMPLE_RATE, MIC_SILENCE_THRESHOLD, STT_DEVICE, STT_MODEL_SIZE

try:
    import numpy as np
except ImportError:  # pragma: no cover - handled gracefully if not installed
    np = None  # type: ignore[assignment]

try:
    import sounddevice as sd
except ImportError:  # pragma: no cover
    sd = None  # type: ignore[assignment]

try:
    from faster_whisper import WhisperModel
except ImportError:  # pragma: no cover
    WhisperModel = None  # type: ignore[assignment]


class VoiceInputError(RuntimeError):
    """Raised when microphone recording or speech recognition cannot run."""


def compute_rms(samples: list[float] | Any) -> float:
    """Return Root Mean Square loudness for a mono audio block."""
    if np is not None and isinstance(samples, np.ndarray):
        if samples.size == 0:
            return 0.0
        return float(np.sqrt(np.mean(np.square(samples, dtype=np.float32))))

    values = list(samples)
    if not values:
        return 0.0
    return math.sqrt(sum(float(x) * float(x) for x in values) / len(values))


class VoiceInput:
    """Offline microphone recorder and Whisper transcriber."""

    def __init__(
        self,
        model_size: str = STT_MODEL_SIZE,
        device: str = STT_DEVICE,
        sample_rate: int = MIC_SAMPLE_RATE,
        silence_threshold: float = MIC_SILENCE_THRESHOLD,
    ) -> None:
        if np is None or sd is None or WhisperModel is None:
            raise VoiceInputError(
                "Voice input packages are not installed. "
                "Run: .\\venv\\Scripts\\pip install -r requirements.txt"
            )
        self.model_size = model_size
        self.device = device
        self.sample_rate = sample_rate
        self.silence_threshold = silence_threshold
        self._model: Any = None

    def warm_up(self) -> None:
        """Load the Whisper model into memory (downloads ~75 MB on first run)."""
        if self._model is None:
            compute_type = "int8" if self.device == "cpu" else "float16"
            self._model = WhisperModel(
                self.model_size,
                device=self.device,
                compute_type=compute_type,
            )

    def record_until_silence(
        self,
        start_timeout: float = 5.0,
        silence_duration: float = 1.2,
        max_duration: float = 15.0,
    ) -> Any:
        """Record 16 kHz mono audio, stopping automatically after speech ends."""
        block_seconds = 0.1
        block_size = int(self.sample_rate * block_seconds)
        max_start_blocks = max(1, round(start_timeout / block_seconds))
        max_silence_blocks = max(1, round(silence_duration / block_seconds))
        max_total_blocks = max(1, round(max_duration / block_seconds))

        recorded_blocks: list[Any] = []
        heard_speech = False
        silent_blocks = 0

        try:
            with sd.InputStream(
                samplerate=self.sample_rate,
                channels=1,
                dtype="float32",
                blocksize=block_size,
            ) as stream:
                for idx in range(max_total_blocks):
                    block, _ = stream.read(block_size)
                    mono = block.reshape(-1)
                    rms = compute_rms(mono)

                    if rms >= self.silence_threshold:
                        heard_speech = True
                        silent_blocks = 0
                        recorded_blocks.append(mono.copy())
                    elif heard_speech:
                        silent_blocks += 1
                        recorded_blocks.append(mono.copy())
                        if silent_blocks >= max_silence_blocks:
                            break
                    elif idx + 1 >= max_start_blocks:
                        break
        except Exception as exc:
            raise VoiceInputError(f"Microphone error: {exc}") from exc

        if not heard_speech or not recorded_blocks:
            return np.array([], dtype=np.float32)
        return np.concatenate(recorded_blocks).astype(np.float32)

    def transcribe(self, audio: Any) -> str:
        """Convert recorded 16 kHz float32 audio into plain text."""
        if audio is None or getattr(audio, "size", len(audio)) == 0:
            return ""
        self.warm_up()
        segments, _ = self._model.transcribe(audio, language="en", vad_filter=True)
        return " ".join(seg.text.strip() for seg in segments if seg.text.strip()).strip()

    def listen(self) -> str:
        """Record one spoken utterance and return the transcribed text."""
        audio = self.record_until_silence()
        return self.transcribe(audio)
