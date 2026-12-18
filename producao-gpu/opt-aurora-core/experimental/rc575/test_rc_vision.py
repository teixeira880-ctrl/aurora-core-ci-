import io
import unittest
from unittest.mock import patch

from PIL import Image, PngImagePlugin

from rc_vision import observe, prepare_image


class VisionTests(unittest.TestCase):
    @staticmethod
    def raw(width=200, height=150):
        png = PngImagePlugin.PngInfo()
        png.add_text("Description", "Metadata must stay local")
        buffer = io.BytesIO()
        Image.new("RGB", (width, height), "red").save(buffer, "PNG", pnginfo=png)
        return buffer.getvalue()

    def test_crop_and_strip_metadata(self):
        prepared, size = prepare_image(self.raw(), (10, 20, 52, 74))
        self.assertEqual(size, (42, 54))
        with Image.open(io.BytesIO(prepared)) as image:
            self.assertNotIn("Description", image.info)
            self.assertEqual(image.getpixel((0, 0)), (255, 0, 0))

    def test_reject_incorrect_format_outside_crop_and_dimensions(self):
        for image, crop in ((b"not an image", None), (self.raw(), (0, 0, 300, 100)),
                            (self.raw(2001, 2000), None)):
            with self.subTest(raw_size=len(image)), self.assertRaises(ValueError):
                prepare_image(image, crop)

    def test_request_has_visual_data_and_abstention(self):
        with patch("rc_vision.request_json", return_value={"status": "abstained", "answer": ""}) as ask:
            result = observe(self.raw(), "Find a black square.", mode="schema")
        self.assertEqual(result["status"], "abstained")
        self.assertEqual(len(ask.call_args.args[0]["images"]), 1)
        self.assertEqual(len(result["source_sha256"]), 64)

    def test_empty_observation_rejected(self):
        with patch("rc_vision.request_json", return_value={"status": "observed", "answer": ""}):
            with self.assertRaises(ValueError):
                observe(self.raw(), "Which color is visible?", mode="schema")

    def test_default_uses_text_transport(self):
        with patch("rc_vision.request_text", return_value="red") as ask:
            result = observe(self.raw(), "What color is shown?")
        self.assertNotIn("format", ask.call_args.args[0])
        self.assertEqual((result["status"], result["answer"], result["mode"]),
                         ("observed", "red", "text"))
