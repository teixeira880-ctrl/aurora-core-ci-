import argparse
import time
from pathlib import Path

from rc575_generate import generate

TASKS = {
    "merge_intervals": "Implement merge_intervals(intervals) for closed integer intervals. Merge overlapping intervals, return sorted tuples, support an empty iterable, and do not mutate the input.",
    "running_totals": "Implement running_totals(values): return a list of cumulative sums for a single-pass iterable of integers. Empty input returns an empty list. Do not mutate the input.",
    "top_frequencies": "Implement top_frequencies(words, limit): return at most limit (word, count) tuples sorted by descending count, then lexicographic word ascending. A limit of zero or less returns an empty list.",
}


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    folder = parser.parse_args().output
    folder.mkdir(parents=True, exist_ok=True)
    for name, task in TASKS.items():
        started = time.monotonic()
        source = generate(task)
        with (folder / f"{name}.py").open("x", encoding="utf-8") as file:
            file.write(source)
        print(f"{name}: {time.monotonic() - started:.2f}s", flush=True)


if __name__ == "__main__":
    main()
