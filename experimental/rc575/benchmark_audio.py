import argparse
import io
import json
import re
from pathlib import Path

from rc_audio import transcribe
from rc_creative import SAMPLE_RATE, VOICES, speak
import wave

TEXTS = (
    "Place the red folder beside the small desk.",
    "The next train leaves the station in ten minutes.",
    "Please open the window. The evening air is cool.",
)


def words(text):
    return re.findall(r"[a-z]+", text.casefold())


def edits(expected, actual):
    previous = list(range(len(actual) + 1))
    for index, expected_word in enumerate(expected, 1):
        next_row = [index]
        for j, candidate_word in enumerate(actual, 1):
            next_row.append(min(next_row[-1] + 1, previous[j] + 1,
                                previous[j - 1] + (expected_word != candidate_word)))
        previous = next_row
    return previous[-1]


def silence():
    with io.BytesIO() as raw:
        with wave.open(raw, "wb") as target:
            target.setparams((1, 2, SAMPLE_RATE, 0, "NONE", "not compressed"))
            target.writeframes(b"\x00\x00" * SAMPLE_RATE * 2)
        return raw.getvalue()


def benchmark():
    rows = []
    for index, text in enumerate(TEXTS):
        voice = VOICES[index % len(VOICES)]
        raw, _ = speak(text, voice)
        result = transcribe(raw)
        actual = " ".join(segment["text"] for segment in result["segments"])
        error = edits(words(text), words(actual)) / len(words(text))
        rows.append(dict(reference=text, voice=voice, word_error_rate=error,
                         result=result, passed=error <= 0.2 and result["status"] == "observed"))
    result = transcribe(silence())
    rows.append(dict(reference="", result=result, passed=result["status"] == "abstained"))
    return dict(passed=sum(row["passed"] for row in rows), total=len(rows), rows=rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    report = benchmark()
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(report, file, indent=2)
        file.write("\n")
    print(f"{report['passed']}/{report['total']}")
    return int(report["passed"] != report["total"])


if __name__ == "__main__":
    raise SystemExit(main())
