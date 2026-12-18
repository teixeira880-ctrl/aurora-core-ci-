import argparse
import json
import os
import platform
import subprocess
import time
from pathlib import Path

import cv2
import numpy as np

from rc_creative import PALETTE, SAMPLE_RATE, digest, ffmpeg


def decoded_audio(binary, movie, maximum_samples):
    result = subprocess.run(
        [binary, "-hide_banner", "-loglevel", "error", "-nostdin", "-i", str(movie),
         "-map", "0:a:0", "-ac", "1", "-ar", str(SAMPLE_RATE), "-f", "s16le", "pipe:1"],
        capture_output=True, timeout=60, check=True,
    )
    if len(result.stdout) // 2 > maximum_samples:
        raise ValueError("unexpected decoded audio duration")
    return np.frombuffer(result.stdout, dtype="<i2")


def benchmark(folder):
    started = time.monotonic()
    report = json.loads((folder / "render.json").read_bytes())
    movie = folder / "aurora.mp4"
    binary = ffmpeg()
    planned = report["duration_planned"]
    waveforms = decoded_audio(binary, movie, (planned + 2) * SAMPLE_RATE)
    video = cv2.VideoCapture(str(movie))
    rows = []
    try:
        if not video.isOpened():
            raise ValueError("movie could not be decoded")
        fps = video.get(cv2.CAP_PROP_FPS)
        video_length = video.get(cv2.CAP_PROP_FRAME_COUNT) / fps
        for index, scene in enumerate(report["scenes"]):
            start, end = scene["start"], scene["end"]
            video.set(cv2.CAP_PROP_POS_MSEC, (start + 2) * 1000)
            success, frame = video.read()
            rgb = PALETTE[index % len(PALETTE)].lstrip("#")
            expected = tuple(int(rgb[begin:begin + 2], 16) for begin in (4, 2, 0))
            color = frame[100, 6].tolist() if success else []
            speech_window = waveforms[(start + 1) * SAMPLE_RATE:(start + 5) * SAMPLE_RATE]
            tail_window = waveforms[(end - 1) * SAMPLE_RATE:int((end - 0.5) * SAMPLE_RATE)]
            voice = bool(len(speech_window) and np.max(np.abs(speech_window.astype(np.int32))) > 500)
            quiet = bool(len(tail_window) and np.max(np.abs(tail_window.astype(np.int32))) < 100)
            passed = (success and all(abs(a - b) <= 24 for a, b in zip(color, expected))
                      and voice and quiet)
            rows.append(dict(title=scene["title"], sampled_bgr=color, narration_detected=voice,
                             planned_pause_detected=quiet, passed=bool(passed)))
    finally:
        video.release()
    version = subprocess.run([binary, "-version"], capture_output=True, text=True,
                             timeout=5, check=True).stdout
    build = next((line for line in version.splitlines() if line.startswith("configuration:")), "")
    audio_length = len(waveforms) / SAMPLE_RATE
    checks = {
        "hash": digest(movie.read_bytes()) == report["movie_sha256"],
        "minimum_runtime": video_length >= 300 and audio_length >= 300,
        "duration_alignment": abs(video_length - planned) <= 0.1 and abs(audio_length - planned) <= 0.1,
        "all_scene_samples": all(row["passed"] for row in rows),
    }
    return dict(passed=all(checks.values()), checks=checks, movie_sha256=report["movie_sha256"],
                video_seconds=round(video_length, 3), audio_seconds=round(audio_length, 3),
                elapsed_verification_seconds=round(time.monotonic() - started, 3), scenes=rows,
                ffmpeg=version.splitlines()[0], ffmpeg_gpl_enabled="--enable-gpl" in build,
                platform=platform.system(), logical_processors=os.cpu_count(),
                encoded_bytes=movie.stat().st_size)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("folder", type=Path)
    parser.add_argument("report", type=Path)
    args = parser.parse_args()
    result = benchmark(args.folder)
    with args.report.open("x", encoding="utf-8") as file:
        json.dump(result, file, indent=2)
        file.write("\n")
    print(json.dumps(result, indent=2))
    return int(not result["passed"])


if __name__ == "__main__":
    raise SystemExit(main())
