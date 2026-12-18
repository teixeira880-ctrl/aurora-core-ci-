import io
import unittest
from types import SimpleNamespace
from unittest.mock import patch

from PIL import Image

from rc_ocr import extract


class OCRTests(unittest.TestCase):
    @staticmethod
    def raw():
        output = io.BytesIO()
        Image.new("RGB", (50, 25), "white").save(output, "PNG")
        return output.getvalue()

    def test_extracts_only_words_and_retains_geometry(self):
        output = b"level\tleft\ttop\twidth\theight\tconf\ttext\n"
        output += b"1\t0\t0\t50\t25\t-1\t\n5\t2\t3\t11\t8\t81.2\tword\n"
        with patch("rc_ocr.executable", return_value="tesseract"), patch(
            "rc_ocr.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=output)
        ) as process:
            result = extract(self.raw(), layout="line")
        self.assertEqual(result["words"], [{"text": "word", "box": [2, 3, 13, 11], "confidence": 81.2}])
        self.assertEqual(process.call_args.args[0][-2:], ["7", "tsv"])
        self.assertEqual(process.call_args.kwargs["timeout"], 30)   # production 0f20201 raised the Tesseract timeout to 30 s

    def test_invalid_engine_box_rejected(self):
        output = b"level\tleft\ttop\twidth\theight\tconf\ttext\n5\t2\t3\t300\t15\t81\tword\n"
        with patch("rc_ocr.executable", return_value="tesseract"), patch(
            "rc_ocr.subprocess.run", return_value=SimpleNamespace(returncode=0, stdout=output)
        ), self.assertRaises(ValueError):
            extract(self.raw())
