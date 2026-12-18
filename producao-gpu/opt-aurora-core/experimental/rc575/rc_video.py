"""Interpret a selected timestamp in a local MP4 using the visual model."""
import argparse
import hashlib
import json
import math
from pathlib import Path

import cv2

from rc_vision import observe

MAX_VIDEO_BYTES = 64 * 1024**2
MAX_VIDEO_SECONDS = 720


def frame_at(path, seconds):
    if (path.suffix.lower() != ".mp4" or not path.is_file()
            or not 1 <= path.stat().st_size <= MAX_VIDEO_BYTES):
        raise ValueError("expected local MP4 under 64 MiB")
    if type(seconds) not in (int, float) or not math.isfinite(seconds) or seconds < 0:
        raise ValueError("invalid timestamp")
    video = cv2.VideoCapture(str(path.resolve()))
    try:
        if not video.isOpened():
            raise ValueError("unable to open MP4")
        rate = video.get(cv2.CAP_PROP_FPS)
        count = video.get(cv2.CAP_PROP_FRAME_COUNT)
        if not 1 <= rate <= 120 or not 1 <= count <= rate * MAX_VIDEO_SECONDS or seconds >= count / rate:
            raise ValueError("unsupported duration, frame rate or timestamp")
        width, height = video.get(cv2.CAP_PROP_FRAME_WIDTH), video.get(cv2.CAP_PROP_FRAME_HEIGHT)
        if not 1 <= width * height <= 4_000_000:
            raise ValueError("unsupported video frame dimensions")
        index = math.floor(seconds * rate)
        if not video.set(cv2.CAP_PROP_POS_FRAMES, index):
            raise ValueError("unable to seek to selected frame")
        found, frame = video.read()
        if not found or frame.shape[0] * frame.shape[1] > 4_000_000:
            raise ValueError("unable to decode bounded frame")
        ok, png = cv2.imencode(".png", frame)
        if not ok:
            raise ValueError("unable to encode selected frame")
        return png.tobytes(), index, index / rate
    finally:
        video.release()


def inspect_frame(path, seconds, question):
    frame, index, presentation = frame_at(path, seconds)
    with path.open("rb") as file:
        source_sha256 = hashlib.file_digest(file, "sha256").hexdigest()
    result = observe(frame, question)
    return dict(video_sha256=source_sha256, requested_seconds=seconds,
                frame_index=index, nominal_frame_seconds=presentation, observation=result)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("video", type=Path)
    parser.add_argument("seconds", type=float)
    parser.add_argument("question")
    args = parser.parse_args()
    print(json.dumps(inspect_frame(args.video, args.seconds, args.question), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
