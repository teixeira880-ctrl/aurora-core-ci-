"""Local storyboard, narration and timed MP4 assembly."""
import argparse
import base64
import hashlib
import io
import json
import os
import shutil
import subprocess
import time
import wave
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

SIZE = (960, 540)
FPS = 15
SAMPLE_RATE = 24000
ROOT = Path(__file__).resolve().parent
VOICES = ("Microsoft David Desktop", "Microsoft Zira Desktop")
PALETTE = ("#67d9c6", "#9eb8ff", "#ffcb93", "#f0a9cb", "#b8e3a8", "#ffdc82")

# Script is constant. The voice and narration are received as JSON, never as code.
SPEECH_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::InputEncoding = [Text.UTF8Encoding]::new($false)
$request = [Console]::In.ReadToEnd() | ConvertFrom-Json
Add-Type -AssemblyName System.Speech
$synth = [System.Speech.Synthesis.SpeechSynthesizer]::new()
$stream = [System.IO.MemoryStream]::new()
try {
    $synth.SelectVoice($request.voice)
    $format = [System.Speech.AudioFormat.SpeechAudioFormatInfo]::new(
        24000, [System.Speech.AudioFormat.AudioBitsPerSample]::Sixteen,
        [System.Speech.AudioFormat.AudioChannel]::Mono)
    $synth.SetOutputToAudioStream($stream, $format)
    $synth.Speak($request.text)
    $synth.SetOutputToNull()
    [Console]::Write([Convert]::ToBase64String($stream.ToArray()))
} finally {
    $synth.Dispose()
    $stream.Dispose()
}
"""


def valid_line(text, limit):
    return type(text) is str and 0 < len(text.strip()) <= limit and text.isprintable()


def validate(project):
    if type(project) is not dict or set(project) != {"title", "voice", "scenes"}:
        raise ValueError("invalid project fields")
    if not valid_line(project["title"], 42) or project["voice"] not in VOICES:
        raise ValueError("invalid project title or unsupported installed voice")
    scenes = project["scenes"]
    if type(scenes) is not list or not 1 <= len(scenes) <= 12:
        raise ValueError("invalid number of scenes")
    for scene in scenes:
        if type(scene) is not dict or set(scene) != {"title", "duration", "points", "narration"}:
            raise ValueError("invalid scene fields")
        if not valid_line(scene["title"], 34) or not valid_line(scene["narration"], 1400):
            raise ValueError("invalid scene title or narration")
        if type(scene["duration"]) is not int or not 3 <= scene["duration"] <= 90:
            raise ValueError("scene duration must be from 3 to 90 seconds")
        points = scene["points"]
        if type(points) is not list or len(points) != 3 or not all(valid_line(point, 48) for point in points):
            raise ValueError("each scene requires three short display points")
    if sum(scene["duration"] for scene in scenes) > 720:
        raise ValueError("video duration exceeds twelve minutes")


def digest(data):
    return hashlib.sha256(data).hexdigest()


def ffmpeg():
    installed = shutil.which("ffmpeg")
    if installed:
        return installed
    candidates = sorted((ROOT / ".runtime/media/imageio_ffmpeg/binaries").glob("ffmpeg-*.exe"))
    if len(candidates) != 1:
        raise FileNotFoundError("FFmpeg executable is unavailable")
    return str(candidates[0])


def speak(text, voice):
    if not valid_line(text, 1400) or voice not in VOICES:
        raise ValueError("unsupported voice or narration")
    host = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    result = subprocess.run(
        [str(host), "-NoProfile", "-NonInteractive", "-Command", SPEECH_SCRIPT],
        input=json.dumps({"voice": voice, "text": text}, ensure_ascii=True).encode(),
        capture_output=True, timeout=30, check=False,
    )
    if result.returncode or len(result.stdout) > 8 * 1024**2:
        raise ValueError("local speech synthesis failed")
    pcm = base64.b64decode(result.stdout.strip(), validate=True)
    if not pcm or len(pcm) % 2:
        raise ValueError("invalid speech waveform")
    with io.BytesIO() as output:
        with wave.open(output, "wb") as audio:
            audio.setnchannels(1)
            audio.setsampwidth(2)
            audio.setframerate(SAMPLE_RATE)
            audio.writeframes(pcm)
        return output.getvalue(), len(pcm) // 2


def card(project, scene, index):
    image = Image.new("RGB", SIZE, "#102136")
    draw = ImageDraw.Draw(image)
    accent = PALETTE[index % len(PALETTE)]
    draw.rectangle((0, 0, 13, SIZE[1]), fill=accent)
    draw.text((53, 50), project["title"].upper(), fill=accent, font=ImageFont.load_default(size=20))
    draw.text((51, 108), scene["title"], fill="#f3f7fd", font=ImageFont.load_default(size=47))
    draw.line((55, 193, 906, 193), fill="#364b62", width=2)
    for row, point in enumerate(scene["points"]):
        y = 228 + row * 73
        draw.rounded_rectangle((56, y, 904, y + 56), radius=13, fill="#192d45")
        draw.ellipse((76, y + 21, 90, y + 35), fill=accent)
        draw.text((110, y + 12), point, fill="#edf4fb", font=ImageFont.load_default(size=26))
    draw.text((55, 482), f"{index + 1:02d} / {len(project['scenes']):02d}",
              fill="#a5bacd", font=ImageFont.load_default(size=20))
    for tick in range(len(project["scenes"])):
        x = 660 + 20 * tick
        draw.rounded_rectangle((x, 492, x + 13, 497), radius=2,
                               fill=accent if tick <= index else "#324860")
    return image


def encode(binary, args, folder, timeout=120):
    result = subprocess.run(
        [binary, "-hide_banner", "-loglevel", "error", "-nostdin", "-n", *args],
        cwd=folder, capture_output=True, timeout=timeout, check=False,
    )
    if result.returncode:
        raise RuntimeError(result.stderr.decode("utf-8", errors="replace")[-700:])


def align_narration(folder, records):
    with wave.open(str(folder / "narration.wav"), "wb") as target:
        target.setnchannels(1)
        target.setsampwidth(2)
        target.setframerate(SAMPLE_RATE)
        for record in records:
            with wave.open(str(folder / record["audio"]), "rb") as source:
                samples = source.getnframes()
                target.writeframes(source.readframes(samples))
            silence = (record["end"] - record["start"]) * SAMPLE_RATE - samples
            target.writeframes(b"\x00\x00" * silence)

def compose(project, folder):
    started = time.monotonic()
    validate(project)
    binary = ffmpeg()
    folder.mkdir()
    records = []
    timeline = 0
    for index, scene in enumerate(project["scenes"]):
        duration = scene["duration"]
        identifier = f"scene_{index + 1:02d}"
        image = f"{identifier}.png"
        sound = f"{identifier}.wav"
        clip = f"{identifier}.mp4"
        card(project, scene, index).save(folder / image)
        audio, frames = speak(scene["narration"], project["voice"])
        if not SAMPLE_RATE <= frames <= (duration - 1) * SAMPLE_RATE:
            raise ValueError(f"{identifier} narration needs one second to scene length minus one second")
        (folder / sound).write_bytes(audio)
        fade = f"fade=t=in:st=0:d=0.4,fade=t=out:st={duration - 0.4}:d=0.4"
        encode(binary, [
            "-loop", "1", "-framerate", str(FPS), "-i", image,
            "-map", "0:v:0", "-t", str(duration), "-vf", fade,
            "-an", "-c:v", "libx264", "-preset", "ultrafast", "-threads", "2",
            "-pix_fmt", "yuv420p", clip,
        ], folder)
        records.append(dict(title=scene["title"], start=timeline, end=timeline + duration,
                            image=image, image_sha256=digest((folder / image).read_bytes()),
                            narration_seconds=frames / SAMPLE_RATE, audio_sha256=digest(audio),
                            clip=clip, audio=sound))
        timeline += duration
    (folder / "concat.txt").write_text(
        "".join(f"file '{record['clip']}'\n" for record in records), encoding="ascii",
    )
    align_narration(folder, records)
    encode(binary, ["-f", "concat", "-safe", "1", "-i", "concat.txt",
                    "-i", "narration.wav", "-map", "0:v:0", "-map", "1:a:0",
                    "-c:v", "copy", "-c:a", "aac", "-b:a", "64k", "-t", str(timeline),
                    "-movflags", "+faststart", "aurora.mp4"], folder)
    movie = folder / "aurora.mp4"
    report = dict(voice=project["voice"], duration_planned=timeline, size=list(SIZE),
                  fps=FPS, render_seconds=round(time.monotonic() - started, 3),
                  movie_sha256=digest(movie.read_bytes()), bytes=movie.stat().st_size,
                  scenes=records)
    (folder / "render.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("project", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    with args.project.open("rb") as file:
        raw = file.read(32769)
    if len(raw) > 32768:
        raise ValueError("storyboard exceeds 32 KiB")
    print(json.dumps(compose(json.loads(raw), args.output), indent=2))


if __name__ == "__main__":
    main()
