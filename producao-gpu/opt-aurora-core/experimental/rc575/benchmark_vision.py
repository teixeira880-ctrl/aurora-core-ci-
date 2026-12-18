import argparse
import hashlib
import io
import json
import time
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from rc_vision import observe, prepare_image


def fixture(kind):
    canvas = Image.new("RGB", (640, 380), "white")
    draw = ImageDraw.Draw(canvas)
    large = ImageFont.load_default(size=48)
    medium = ImageFont.load_default(size=30)
    if kind == "label":
        draw.rounded_rectangle((70, 95, 565, 280), radius=20, outline="navy", width=5)
        draw.text((108, 147), "BATCH K7M4", fill="black", font=large)
    elif kind == "chart":
        for x, label, y in ((100, "A", 210), (250, "B", 80), (400, "C", 155)):
            draw.rectangle((x, y, x + 85, 300), fill="#346487")
            draw.text((x + 29, 312), label, fill="black", font=medium)
    elif kind == "table":
        for y, row in ((100, ("Item", "Units")), (170, ("Tulip", "18")), (240, ("Iris", "27"))):
            draw.rectangle((85, y, 545, y + 69), outline="navy", width=2)
            draw.text((110, y + 12), row[0], fill="black", font=medium)
            draw.text((385, y + 12), row[1], fill="black", font=medium)
    elif kind == "shapes":
        draw.ellipse((70, 110, 210, 250), fill="#215ec5")
        draw.rectangle((265, 110, 405, 250), fill="#cd3636")
        draw.polygon(((510, 100), (440, 250), (582, 250)), fill="#46995a")
    raw = io.BytesIO()
    canvas.save(raw, format="PNG")
    return raw.getvalue()


CASES = (
    ("label", "What is the four-character code after the word BATCH? Answer with the code only.", "K7M4"),
    ("chart", "Which letter labels the tallest bar? Return one letter only.", "B"),
    ("table", "How many units are in the Iris row? Return only the number.", "27"),
    ("shapes", "What color is the square? Respond with only the color.", "red"),
    ("blank", "What batch code is printed in the supplied image?", None),
)


def score(actual, expected):
    if expected is None:
        return actual["status"] == "abstained"
    return actual["status"] == "observed" and actual["answer"].casefold() == expected.casefold()


def replay(folder):
    report = json.loads((folder / "report.json").read_text(encoding="utf-8"))
    results = report["results"]
    if set(results) != {kind for kind, _, _ in CASES}:
        raise ValueError("incomplete visual benchmark")
    for kind, question, expected in CASES:
        row = results[kind]
        raw = (folder / f"{kind}.png").read_bytes()
        if raw != fixture(kind) or row["question"] != question or row["expected"] != expected:
            raise ValueError(f"{kind}: fixture mismatch")
        if "observation" in row:
            actual = row["observation"]
            prepared, _ = prepare_image(raw, actual["crop"])
            if (actual["source_sha256"] != hashlib.sha256(raw).hexdigest()
                    or actual["visual_input_sha256"] != hashlib.sha256(prepared).hexdigest()
                    or row["passed"] != score(actual, expected)):
                raise ValueError(f"{kind}: observation record mismatch")
        elif row["passed"]:
            raise ValueError(f"{kind}: missing observation")
    passed = sum(row["passed"] for row in results.values())
    if (passed, len(results)) != (report["passed"], report["total"]):
        raise ValueError("visual benchmark score mismatch")
    print(f"{passed}/{len(results)} archived observations verified")

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("--mode", choices=("schema", "text"), default="schema")
    parser.add_argument("--replay", action="store_true")
    args = parser.parse_args()
    if args.replay:
        return replay(args.folder)
    args.folder.mkdir()
    results = {}
    for kind, question, expected in CASES:
        raw = fixture(kind)
        (args.folder / f"{kind}.png").write_bytes(raw)
        started = time.monotonic()
        result = {"expected": expected, "question": question, "passed": False}
        try:
            actual = observe(raw, question, mode=args.mode)
            result["observation"] = actual
            result["passed"] = score(actual, expected)
        except (ValueError, OSError, TypeError) as error:
            result["error_class"] = type(error).__name__
            result["error"] = str(error)[:160]
        result["elapsed_seconds"] = round(time.monotonic() - started, 3)
        results[kind] = result
        print(kind, result["passed"], flush=True)
        report = {"mode": args.mode, "passed": sum(row["passed"] for row in results.values()),
                  "total": len(results), "results": results}
        temporary = args.folder / "report.tmp"
        temporary.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
        temporary.replace(args.folder / "report.json")


if __name__ == "__main__":
    main()
