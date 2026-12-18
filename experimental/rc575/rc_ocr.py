"""Localized OCR using the installed Tesseract executable."""
import argparse
import csv
import hashlib
import io
import json
import os
import shutil
import subprocess
from pathlib import Path

from rc_vision import MAX_BYTES, prepare_image

MAX_OCR_BYTES = 512 * 1024


def executable():
    path = shutil.which("tesseract")
    if path:
        return path
    if os.name == "nt":
        candidate = Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Tesseract-OCR" / "tesseract.exe"
        if candidate.is_file():
            return str(candidate)
    raise FileNotFoundError("Tesseract is unavailable")


def extract(raw, *, layout="block", crop=None):
    if layout not in ("block", "line", "auto"):
        raise ValueError("unsupported OCR layout")
    modes = {"block": "6", "line": "7", "auto": "3"}
    prepared, size = prepare_image(raw, crop)
    # AURORA_OCR_LANGS (ex.: "por+fra+spa+eng") quando os pacotes de língua estão instalados;
    # se a combinação falhar (pacote em falta) repete só com inglês.
    langs = os.environ.get("AURORA_OCR_LANGS") or "eng"
    for lang in dict.fromkeys((langs, "eng")):
        process = subprocess.run(
            [executable(), "stdin", "stdout", "-l", lang, "--psm", modes[layout], "tsv"],
            input=prepared, capture_output=True, timeout=30, check=False,
        )
        if not process.returncode:
            break
    if process.returncode or len(process.stdout) > MAX_OCR_BYTES:
        raise ValueError("Tesseract failed or exceeded its output limit")
    reader = csv.DictReader(io.StringIO(process.stdout.decode("utf-8-sig")), delimiter="\t")
    words = []
    lines = {}
    for row in reader:
        if row.get("level") != "5" or not row.get("text", "").strip():
            continue
        left, top, width, height = (int(row[key]) for key in ("left", "top", "width", "height"))
        right, bottom = left + width, top + height
        if not (0 <= left < right <= size[0] and 0 <= top < bottom <= size[1]):
            raise ValueError("invalid OCR bounding box")
        confidence = float(row["conf"])
        if not 0 <= confidence <= 100:
            raise ValueError("invalid OCR confidence")
        line = tuple(row.get(field) for field in ("block_num", "par_num", "line_num"))
        lines.setdefault(line, []).append(len(words))
        words.append({"text": row["text"].strip(), "box": [left, top, right, bottom],
                      "confidence": confidence})
    return {"status": "observed" if words else "abstained", "engine": "tesseract",
            "source_sha256": hashlib.sha256(raw).hexdigest(),
            "visual_input_sha256": hashlib.sha256(prepared).hexdigest(),
            "input_size": list(size), "crop": list(crop) if crop is not None else None,
            "words": words, "lines": list(lines.values())}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("image", type=Path)
    parser.add_argument("--layout", choices=("block", "line", "auto"), default="block")
    parser.add_argument("--crop", type=int, nargs=4)
    args = parser.parse_args()
    with args.image.open("rb") as file:
        raw = file.read(MAX_BYTES + 1)
    print(json.dumps(extract(raw, layout=args.layout, crop=args.crop), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
