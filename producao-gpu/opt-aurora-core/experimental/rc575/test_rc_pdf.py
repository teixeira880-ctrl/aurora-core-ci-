import io
import subprocess
import unittest
from pathlib import Path
from unittest.mock import patch

from pypdf import PdfWriter

from rc_pdf import read_document

FIXTURE = Path(__file__).parent / "learning/evaluations/pdf_fixture.pdf"


class PDFTests(unittest.TestCase):
    def test_native_selection_with_partial_page_coverage(self):
        result = read_document(FIXTURE.read_bytes(), pages=(3, 1), mode="off")
        self.assertEqual(result["page_count"], 4)
        self.assertFalse(result["complete_page_selection"])
        self.assertEqual([page["page"] for page in result["pages"]], [3, 1])
        self.assertIn("RX-581", result["pages"][1]["native"])

    def test_page_selection_outside_actual_document(self):
        with self.assertRaises(ValueError):
            read_document(FIXTURE.read_bytes(), pages=(5,))

    def test_rejects_encrypted_document(self):
        writer = PdfWriter()
        writer.add_blank_page(width=100, height=100)
        writer.encrypt("sample-private")
        file = io.BytesIO()
        writer.write(file)
        with self.assertRaises(ValueError):
            read_document(file.getvalue())

    def test_invalid_page_selection_before_worker(self):
        with patch("rc_pdf.subprocess.run") as worker:
            for pages in ((False,), (1, 1), tuple(range(1, 10))):
                with self.subTest(pages=pages), self.assertRaises(ValueError):
                    read_document(FIXTURE.read_bytes(), pages=pages)
        worker.assert_not_called()

    def test_timeout_is_mapped_to_domain_error(self):
        with patch("rc_pdf.subprocess.run", side_effect=subprocess.TimeoutExpired("pdf", 12)):
            with self.assertRaisesRegex(ValueError, "exceeded time limit"):
                read_document(FIXTURE.read_bytes())
