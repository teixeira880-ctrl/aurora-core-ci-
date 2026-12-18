"""Private subprocess entry point for PDFium parsing and rasterization."""
import base64
import io
import json
import math
import sys
from contextlib import closing



MAX_PDF_BYTES = 8 * 1024**2
MAX_SOURCE_PAGES = 200
MAX_SELECTED_PAGES = 8
MAX_PAGE_CHARS = 32_000
MAX_EDGE = 1280
MAX_RENDER_BYTES = 4 * 1024**2


def render(page):
    width, height = page.get_size()
    if not all(math.isfinite(edge) and 1 <= edge <= 20000 for edge in (width, height)):
        raise ValueError("unsupported page dimensions")
    scale = min(2, (MAX_EDGE - 1) / max(width, height))
    with closing(page.render(scale=scale)) as bitmap, io.BytesIO() as output:
        bitmap.to_pil().save(output, "PNG")
        return output.getvalue()


def extract(raw, pages, mode):
    import pypdfium2 as pdfium
    if not raw.startswith(b"%PDF-") or len(raw) > MAX_PDF_BYTES:
        raise ValueError("invalid PDF format or size")
    with closing(pdfium.PdfDocument(raw)) as document:
        page_count = len(document)
        if not 1 <= page_count <= MAX_SOURCE_PAGES:
            raise ValueError("unsupported document page count")
        selected = pages or list(range(1, min(page_count, MAX_SELECTED_PAGES) + 1))
        if any(page > page_count for page in selected):
            raise ValueError("requested page outside document")
        records = []
        raster_bytes = 0
        for index in selected:
            with closing(document[index - 1]) as page:
                with closing(page.get_textpage()) as textpage:
                    count = textpage.count_chars()
                    if not 0 <= count <= MAX_PAGE_CHARS:
                        records.append(dict(page=index, native="", warning="page text exceeds limit"))
                        continue
                    native = textpage.get_text_range().strip() if count else ""
                record = dict(page=index, native=native)
                if mode == "always" or (mode == "auto" and not native):
                    png = render(page)
                    raster_bytes += len(png)
                    if raster_bytes <= MAX_RENDER_BYTES:
                        record["raster"] = base64.b64encode(png).decode("ascii")
                    else:
                        record["warning"] = "document raster budget exhausted"
                records.append(record)
        return {"page_count": page_count, "pages": records, "pdfium": str(pdfium.PDFIUM_INFO)}


def main():
    pages, mode = json.loads(sys.argv[1]), sys.argv[2]
    raw = sys.stdin.buffer.read(MAX_PDF_BYTES + 1)
    import pypdfium2
    try:
        output = extract(raw, pages, mode)
    except (ValueError, OSError, pypdfium2.PdfiumError):
        sys.exit(2)
    sys.stdout.buffer.write(json.dumps(output, ensure_ascii=True).encode())


if __name__ == "__main__":
    main()
