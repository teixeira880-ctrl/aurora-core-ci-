import copy
import json
import tempfile
import unittest
import wave
from pathlib import Path
from unittest.mock import patch

from benchmark_audio import silence
from rc_audio import inspect_wave, transcribe
from rc_creative import SAMPLE_RATE, align_narration, card, validate
from rc_video import frame_at

STORYBOARD = Path(__file__).parent / "learning/evaluations/creative_storyboard.json"


class CreativeTests(unittest.TestCase):
    def test_storyboard_bounds(self):
        project = json.loads(STORYBOARD.read_bytes())
        validate(project)
        self.assertEqual(card(project, project["scenes"][0], 0).size, (960, 540))
        invalid = copy.deepcopy(project)
        invalid["scenes"][0]["duration"] = True
        with self.assertRaises(ValueError):
            validate(invalid)

    def test_audio_timeline_uses_exact_sample_alignment(self):
        with tempfile.TemporaryDirectory() as temporary:
            folder = Path(temporary)
            (folder / "test.wav").write_bytes(silence())
            align_narration(folder, [
                {"audio": "test.wav", "start": 0, "end": 3},
                {"audio": "test.wav", "start": 3, "end": 7},
            ])
            with wave.open(str(folder / "narration.wav"), "rb") as audio:
                self.assertEqual(audio.getnframes(), 7 * SAMPLE_RATE)

    def test_audio_input_rejects_truncation(self):
        with self.assertRaises(ValueError):
            inspect_wave(silence()[:-4])

    def test_audio_rejects_invalid_timeline(self):
        fake = type("Process", (), {
            "returncode": 0, "stdout": b'[{"text":"sample","confidence":0.8,"start_seconds":9,"duration_seconds":1}]'
        })
        with patch("rc_audio.subprocess.run", return_value=fake), self.assertRaises(ValueError):
            transcribe(silence())

    def test_video_rejects_missing_or_negative_timestamp(self):
        with tempfile.TemporaryDirectory() as temporary:
            candidate = Path(temporary) / "preview.mp4"
            with self.assertRaises(ValueError):
                frame_at(candidate, 0)
            candidate.write_bytes(b"fixture")
            with patch("rc_video.cv2.VideoCapture") as capture:
                with self.assertRaises(ValueError):
                    frame_at(candidate, -1)
            capture.assert_not_called()
