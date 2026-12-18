"""Local speech-to-text for short PCM WAV recordings."""
import argparse
import hashlib
import io
import json
import math
import os
import subprocess
import wave
from pathlib import Path

MAX_AUDIO_BYTES = 6 * 1024**2
MAX_SECONDS = 60
CULTURE = "en-US"

SPEECH_SCRIPT = r"""
$ErrorActionPreference = 'Stop'
[Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
Add-Type -AssemblyName System.Speech
$source = [IO.MemoryStream]::new()
$stdin = [Console]::OpenStandardInput()
$stdin.CopyTo($source)
$source.Position = 0
$engine = [System.Speech.Recognition.SpeechRecognitionEngine]::new(
    [Globalization.CultureInfo]::GetCultureInfo('en-US'))
try {
    $engine.LoadGrammar([System.Speech.Recognition.DictationGrammar]::new())
    $engine.SetInputToWaveStream($source)
    $rows = [Collections.Generic.List[object]]::new()
    Register-ObjectEvent -InputObject $engine -EventName SpeechRecognized -SourceIdentifier auroraSpeech | Out-Null
    Register-ObjectEvent -InputObject $engine -EventName RecognizeCompleted -SourceIdentifier auroraCompleted | Out-Null
    $engine.RecognizeAsync([System.Speech.Recognition.RecognizeMode]::Multiple)
    while ($true) {
        $event = Wait-Event -Timeout 50
        if ($null -eq $event) { throw 'Recognition timed out' }
        Remove-Event -EventIdentifier $event.EventIdentifier
        if ($event.SourceIdentifier -eq 'auroraCompleted') {
            if ($null -ne $event.SourceEventArgs.Error) { throw $event.SourceEventArgs.Error }
            break
        }
        $segment = $event.SourceEventArgs.Result
        if ($null -ne $segment.Audio -and $rows.Count -lt 100) {
            $rows.Add(@{
                text = $segment.Text
                confidence = $segment.Confidence
                start_seconds = $segment.Audio.AudioPosition.TotalSeconds
                duration_seconds = $segment.Audio.Duration.TotalSeconds
            })
        }
    }
    [Console]::Write((ConvertTo-Json -InputObject @($rows.ToArray()) -Compress))
} finally {
    $engine.Dispose()
    $source.Dispose()
}
"""


def inspect_wave(raw):
    if not isinstance(raw, bytes) or not 1 <= len(raw) <= MAX_AUDIO_BYTES:
        raise ValueError("invalid WAV size")
    try:
        with wave.open(io.BytesIO(raw)) as audio:
            rate, frames = audio.getframerate(), audio.getnframes()
            if audio.getnchannels() != 1 or audio.getsampwidth() != 2 or not 8000 <= rate <= 48000:
                raise ValueError("expected PCM16 mono WAV from 8 to 48 kHz")
            duration = frames / rate
            if not 0 < duration <= MAX_SECONDS:
                raise ValueError("WAV duration outside the supported range")
            if len(audio.readframes(frames)) != 2 * frames:
                raise ValueError("truncated WAV")
            return duration
    except (wave.Error, EOFError) as error:
        raise ValueError("invalid PCM WAV") from error


def transcribe(raw):
    duration = inspect_wave(raw)
    host = Path(os.environ["SystemRoot"]) / "System32/WindowsPowerShell/v1.0/powershell.exe"
    try:
        result = subprocess.run(
            [str(host), "-NoProfile", "-NonInteractive", "-Command", SPEECH_SCRIPT],
            input=raw, capture_output=True, timeout=60, check=False,
        )
    except subprocess.TimeoutExpired as error:
        raise ValueError("local recognition timed out") from error
    if result.returncode or len(result.stdout) > 65536:
        raise ValueError("local English speech recognition unavailable or unsuccessful")
    segments = json.loads(result.stdout)
    if type(segments) is not list:
        raise ValueError("invalid recognition result")
    previous = 0
    for segment in segments:
        if type(segment) is not dict or set(segment) != {
            "text", "confidence", "start_seconds", "duration_seconds"
        } or type(segment["text"]) is not str or not segment["text"].strip():
            raise ValueError("invalid recognition segment")
        start, length, confidence = (segment[key] for key in
                                      ("start_seconds", "duration_seconds", "confidence"))
        if (any(type(value) not in (int, float) or not math.isfinite(value)
                for value in (start, length, confidence))
                or not previous <= start or length <= 0 or start + length > duration + 0.1
                or not 0 <= confidence <= 1):
            raise ValueError("invalid timing or confidence in recognition segment")
        previous = start
    return dict(status="observed" if segments else "abstained", segments=segments,
                source_sha256=hashlib.sha256(raw).hexdigest(),
                duration_seconds=duration, culture=CULTURE, engine="windows-system-speech")


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("audio", type=Path)
    args = parser.parse_args()
    with args.audio.open("rb") as file:
        raw = file.read(MAX_AUDIO_BYTES + 1)
    print(json.dumps(transcribe(raw), indent=2, ensure_ascii=True))


if __name__ == "__main__":
    main()
