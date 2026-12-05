"""Unit tests for jarvis.voice_in (mocked so they run without mic or Whisper)."""

import unittest
from types import SimpleNamespace
from unittest.mock import MagicMock, patch

from jarvis.voice_in import VoiceInput, VoiceInputError, compute_rms


class _FakeArray:
    """Minimal array stand-in when numpy is mocked or absent in test env."""

    def __init__(self, values: list[float]) -> None:
        self._values = list(values)
        self.size = len(self._values)

    def reshape(self, *_args: int) -> "_FakeArray":
        return self

    def copy(self) -> "_FakeArray":
        return _FakeArray(self._values)

    def astype(self, _dtype: object) -> "_FakeArray":
        return self

    def __iter__(self):
        return iter(self._values)

    def __len__(self) -> int:
        return len(self._values)


class TestVoiceInput(unittest.TestCase):
    def test_compute_rms(self) -> None:
        self.assertEqual(compute_rms([]), 0.0)
        self.assertAlmostEqual(compute_rms([0.5, -0.5, 0.5, -0.5]), 0.5, places=5)

    def test_missing_dependencies_raise_voice_input_error(self) -> None:
        with patch("jarvis.voice_in.sd", None):
            with self.assertRaises(VoiceInputError):
                VoiceInput()

    def test_transcribe_joins_whisper_segments(self) -> None:
        fake_whisper_cls = MagicMock()
        fake_model = MagicMock()
        fake_model.transcribe.return_value = (
            [SimpleNamespace(text=" Hello Jarvis "), SimpleNamespace(text="open notepad")],
            None,
        )
        fake_whisper_cls.return_value = fake_model

        with (
            patch("jarvis.voice_in.np", MagicMock()),
            patch("jarvis.voice_in.sd", MagicMock()),
            patch("jarvis.voice_in.WhisperModel", fake_whisper_cls),
        ):
            vi = VoiceInput(model_size="tiny.en", device="cpu")
            text = vi.transcribe(_FakeArray([0.1, 0.2]))

        self.assertEqual(text, "Hello Jarvis open notepad")
        fake_whisper_cls.assert_called_once_with("tiny.en", device="cpu", compute_type="int8")

    def test_record_until_silence_stops_after_quiet_tail(self) -> None:
        # 2 loud blocks followed by 3 silent blocks -> stops before max_duration
        blocks = [
            _FakeArray([0.1, 0.1]),
            _FakeArray([0.1, 0.1]),
            _FakeArray([0.001, 0.001]),
            _FakeArray([0.001, 0.001]),
            _FakeArray([0.001, 0.001]),
        ]
        mock_stream = MagicMock()
        mock_stream.__enter__.return_value = mock_stream
        mock_stream.read.side_effect = [(b, False) for b in blocks]

        mock_sd = MagicMock()
        mock_sd.InputStream.return_value = mock_stream

        mock_np = MagicMock()
        # Use a real type that _FakeArray isn't an instance of so compute_rms runs its pure-Python math.
        mock_np.ndarray = tuple
        mock_np.float32 = float
        mock_np.concatenate.side_effect = lambda items: _FakeArray(
            [v for arr in items for v in arr]
        )

        with (
            patch("jarvis.voice_in.np", mock_np),
            patch("jarvis.voice_in.sd", mock_sd),
            patch("jarvis.voice_in.WhisperModel", MagicMock()),
        ):
            vi = VoiceInput(silence_threshold=0.02)
            audio = vi.record_until_silence(
                start_timeout=1.0,
                silence_duration=0.3,
                max_duration=2.0,
            )

        self.assertEqual(len(audio), 10)
        self.assertEqual(mock_stream.read.call_count, 5)


if __name__ == "__main__":
    unittest.main()
