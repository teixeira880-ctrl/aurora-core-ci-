import argparse
import hashlib
import json
from pathlib import Path

from rc_pdf import read_document
from rc_pdf_search import search_document


def words(page):
    return " ".join(word["text"] for word in page.get("ocr", {}).get("words", []))


def benchmark(raw):
    automatic = read_document(raw)
    native, scan, mixed, blank = automatic["pages"]
    forced = read_document(raw, pages=(3, 1), mode="always")
    forced_mixed, forced_native = forced["pages"]
    without_ocr = read_document(raw, pages=(2,), mode="off")["pages"][0]
    native_citation = search_document(automatic, "checked cartons 12")
    scan_citation = search_document(automatic, "ticket zn 246")
    mixed_citation = search_document(forced, "panel hj 904")
    selected_only = search_document(forced, "ticket zn 246")
    checks = {
        "native_citation": any(item["page"] == 1 and item["method"] == "native"
                               for item in native_citation["evidence"]),
        "scan_citation": any(item["page"] == 2 and item["method"] == "ocr"
                             and [word["text"] for word in item["words"]] == ["Ticket", "ZN-246"]
                             for item in scan_citation["evidence"]),
        "mixed_citation": any(item["page"] == 3 and item["method"] == "ocr"
                              for item in mixed_citation["evidence"]),
        "limited_selection": selected_only["status"] == "abstained"
                             and not selected_only["complete_page_selection"],
        "stable_source_identity": automatic["source_sha256"] == hashlib.sha256(raw).hexdigest(),
        "native_page": native["status"] == "native_text" and "RX-581" in native["native"]
                       and "Checked cartons: 12" in native["native"] and "ocr" not in native,
        "scanned_page": scan["status"] == "ocr_text" and not scan["native"]
                        and "ZN-246" in words(scan) and "Confirmed cartons: 31" in words(scan),
        "mixed_auto": mixed["status"] == "native_text" and "Mixed evidence record" in mixed["native"]
                      and "ocr" not in mixed,
        "mixed_forced": "HJ-904" in words(forced_mixed) and "Visual tally: 16" in words(forced_mixed)
                        and "Mixed evidence record" in forced_mixed["native"],
        "blank_abstention": blank["status"] == "abstained" and not blank["native"],
        "no_ocr_abstention": without_ocr["status"] == "abstained" and "ocr" not in without_ocr,
        "selection_order": (forced_mixed["page"], forced_native["page"]) == (3, 1),
    }
    return {"passed": sum(checks.values()), "total": len(checks), "checks": checks,
            "automatic": automatic, "forced_selection": forced,
            "citations": [native_citation, scan_citation, mixed_citation, selected_only]}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("fixture", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = benchmark(args.fixture.read_bytes())
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
