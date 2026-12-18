"""Search native PDF text and OCR while preserving page and word provenance."""
import argparse
import json
from pathlib import Path

from rc59_research import Citation, Corpus
from rc_pdf import MAX_PDF_BYTES, read_document


def build_index(document):
    sources = {}
    metadata = {}
    for page in document["pages"]:
        number = page["page"]
        if page["native"]:
            name = f"p{number}-native"
            sources[name] = page["native"]
            metadata[name] = {"page": number, "method": "native"}
        ocr = page.get("ocr")
        if not ocr or not ocr["lines"]:
            continue
        name = f"p{number}-ocr"
        lines, positions = [], {}
        cursor = 0
        for line in ocr["lines"]:
            words = [ocr["words"][index] for index in line]
            text = " ".join(word["text"] for word in words)
            lines.append(text)
            positions[cursor] = words
            cursor += len(text) + 1
        sources[name] = "\n".join(lines)
        metadata[name] = {"page": number, "method": "ocr", "words_by_offset": positions,
                          "visual_input_sha256": ocr["visual_input_sha256"],
                          "visual_input_size": ocr["input_size"]}
    return sources, metadata


def search_document(document, query, *, limit=3):
    sources, metadata = build_index(document)
    if sources:
        corpus = Corpus(sources)
        response = corpus.search(query, limit=limit)
        for evidence in response["evidence"]:
            if not corpus.verify(Citation(**evidence)):
                raise ValueError("invalid derived PDF citation")
            record = metadata[evidence["source"]]
            evidence.update(page=record["page"], method=record["method"])
            if record["method"] == "ocr":
                evidence.update(
                    words=record["words_by_offset"][evidence["start"]],
                    visual_input_sha256=record["visual_input_sha256"],
                    visual_input_size=record["visual_input_size"],
                )
    else:
        response = {"status": "abstained", "reason": "selected pages contain no text", "evidence": []}
    return dict(response, pdf_sha256=document["source_sha256"],
                page_count=document["page_count"], searched_pages=[p["page"] for p in document["pages"]],
                complete_page_selection=document["complete_page_selection"])


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("document", type=Path)
    parser.add_argument("query")
    parser.add_argument("--page", action="append", type=int, default=[])
    parser.add_argument("--ocr", choices=("auto", "always", "off"), default="auto")
    parser.add_argument("--limit", type=int, default=3)
    args = parser.parse_args()
    with args.document.open("rb") as file:
        raw = file.read(MAX_PDF_BYTES + 1)
    document = read_document(raw, pages=args.page, mode=args.ocr)
    print(json.dumps(search_document(document, args.query, limit=args.limit),
                     indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
