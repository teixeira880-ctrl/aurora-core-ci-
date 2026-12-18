"""Extract and attribute PDF page text and OCR from local files."""
import argparse
import base64
import hashlib
import json
import subprocess
import sys
from pathlib import Path

from rc_ocr import extract as extract_ocr

from rc_pdf_worker import MAX_PDF_BYTES, MAX_SELECTED_PAGES
MAX_RESULT_BYTES = 9 * 1024**2
WORKER = Path(__file__).with_name("rc_pdf_worker.py").resolve()


def read_document(raw, *, pages=(), mode="auto"):
    if not isinstance(raw, bytes) or len(raw) > MAX_PDF_BYTES or not raw.startswith(b"%PDF-"):
        raise ValueError("expected bounded PDF input")
    if mode not in ("auto", "always", "off"):
        raise ValueError("unsupported PDF OCR mode")
    pages = tuple(pages)
    if (len(pages) > MAX_SELECTED_PAGES
            or any(type(page) is not int or page < 1 for page in pages)
            or len(set(pages)) != len(pages)):
        raise ValueError("invalid page selection")
    try:
        result = subprocess.run(
            [sys.executable, "-I", "-B", str(WORKER), json.dumps(pages), mode],
            input=raw, capture_output=True, timeout=12, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("PDF worker exceeded time limit") from error
    if result.returncode or len(result.stdout) > MAX_RESULT_BYTES:
        raise ValueError("PDF worker rejected the document or exceeded its output limit")
    output = json.loads(result.stdout)
    output["complete_page_selection"] = len(output["pages"]) == output["page_count"]
    output["source_sha256"] = hashlib.sha256(raw).hexdigest()
    for page in output["pages"]:
        raster = page.pop("raster", None)
        if raster:
            try:
                page["ocr"] = extract_ocr(base64.b64decode(raster, validate=True))
            except subprocess.TimeoutExpired:
                page["warning"] = "page OCR unavailable: time limit exceeded"
            except (OSError, ValueError):
                page["warning"] = "page OCR unavailable"
        if page["native"]:
            page["status"] = "native_text"
        elif page.get("ocr", {}).get("words"):
            page["status"] = "ocr_text"
        else:
            page["status"] = "abstained"
    return output


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("document", type=Path)
    parser.add_argument("--page", action="append", type=int, default=[])
    parser.add_argument("--ocr", choices=("auto", "always", "off"), default="auto")
    args = parser.parse_args()
    with args.document.open("rb") as file:
        raw = file.read(MAX_PDF_BYTES + 1)
    print(json.dumps(read_document(raw, pages=args.page, mode=args.ocr), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
