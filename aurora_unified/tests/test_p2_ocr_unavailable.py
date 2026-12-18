"""An OCR failure or timeout must not be reported as "the document has no legible text". Reproduced in Phase IV: under CPU
contention Tesseract exceeded rc_ocr's 15 s limit, rc_pdf swallowed the TimeoutExpired as a page warning, and the
orchestrator answered "O documento não contém texto legível". Run:
python -B -m unittest discover -s aurora_unified/tests -p 'test_p2_*.py'"""
import asyncio, unittest
import p2_env  # noqa: F401
import orchestrator


class FakeRun:
    def __init__(self, pages): self.pages = pages
    async def worker(self, name, op, **params):
        return {"source_sha256": "0" * 64, "page_count": len(self.pages), "complete_page_selection": True, "pages": self.pages}


def doc(pages):
    out = {}
    asyncio.run(orchestrator.s_document(FakeRun(pages), b"%PDF-", "scan.pdf", "total volume", {}, out))
    return out


class OcrUnavailable(unittest.TestCase):
    def test_timeout_is_reported_as_ocr_failure_not_as_empty_document(self):
        out = doc([{"page": 1, "status": "abstained", "native_text": "", "warning": "page OCR unavailable: time limit exceeded"}])
        self.assertEqual((out["status"], out["reason"], out["document"]["ocr_failed_pages"]), ("abstained", "ocr_unavailable", [1]))
        self.assertNotIn("não contém texto", out["answer"])

    def test_really_empty_document_keeps_the_original_answer(self):
        out = doc([{"page": 1, "status": "abstained", "native_text": ""}])
        self.assertEqual(out["status"], "abstained"); self.assertIn("não contém texto legível", out["answer"]); self.assertNotIn("reason", out)


if __name__ == "__main__":
    unittest.main()
