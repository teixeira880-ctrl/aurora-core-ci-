"""Speech-to-text engine (worker side). Real inference with a Whisper model converted for CTranslate2 (faster-whisper).

Availability: the engine is OPTIONAL. It needs the `faster_whisper` package in the worker's environment and a model
directory in AUA_STT_MODEL (pinned weights, e.g. Systran/faster-whisper-small @ 536b0662, model.bin sha256 3e305921...).
Installing it on the production worker (Acer) is a change to that installation and needs the owner's authorisation;
until then the capability exists only in the development container. Licence note: importing faster_whisper loads
PyAV, whose wheel bundles FFmpeg plus libx264/libx265 (see AURORA_LICENSE_AUDIT.md) — an open owner decision.

Input: WAV only, decoded here (no FFmpeg): 16 kHz, PCM 16-bit or IEEE float 32-bit, 1-2 channels, at most MAX_SECONDS.
Other rates are refused rather than resampled: the measured WER (ops/bench/speech) covers native 16 kHz only.
"""
import os, struct
from pathlib import Path

RATE = 16000
MAX_SECONDS = 60          # child loads the model per job; keeps load + decode well inside the worker's JOB_TIMEOUT (120 s)
MAX_BYTES = 8 * 1024 * 1024
LANGS = {"pt", "en", "es", "fr", "de", "it"}


def read_wav(b):
    """bytes -> float32 mono numpy array. Every malformed input raises ValueError (the worker maps it to 422)."""
    import numpy as np
    if not isinstance(b, (bytes, bytearray)) or len(b) < 12: raise ValueError("audio: not a WAV file")
    if len(b) > MAX_BYTES: raise ValueError("audio: file too large (max %d bytes)" % MAX_BYTES)
    if b[:4] != b"RIFF" or b[8:12] != b"WAVE": raise ValueError("audio: not a WAV file (RIFF/WAVE header missing)")
    i, fmt, data = 12, None, None
    while i + 8 <= len(b):
        cid = b[i:i + 4]; n = struct.unpack("<I", b[i + 4:i + 8])[0]
        body = b[i + 8:i + 8 + n]
        if len(body) < n: raise ValueError("audio: truncated chunk %r" % cid.decode("latin-1"))
        if cid == b"fmt ":
            if n < 16: raise ValueError("audio: fmt chunk too short")
            fmt = struct.unpack("<HHIIHH", body[:16])
        elif cid == b"data": data = body
        i += 8 + n + (n & 1)
    if fmt is None or data is None: raise ValueError("audio: WAV without fmt/data chunk")
    tag, ch, rate, _, align, bits = fmt
    if rate != RATE: raise ValueError("audio: sample rate must be 16000 Hz (got %d)" % rate)
    if ch not in (1, 2): raise ValueError("audio: 1 or 2 channels only")
    if (tag, bits) == (1, 16): dt, scale = "<i2", 32768.0
    elif (tag, bits) == (3, 32): dt, scale = "<f4", 1.0
    else: raise ValueError("audio: only PCM 16-bit or float 32-bit WAV (format tag %d, %d bits)" % (tag, bits))
    width = (bits // 8) * ch
    if align != width or len(data) % width: raise ValueError("audio: data size does not match the format")
    a = np.frombuffer(bytes(data), dtype=dt).astype("float32") / scale
    if ch == 2: a = a.reshape(-1, 2).mean(axis=1)
    if not len(a): raise ValueError("audio: empty")
    if len(a) / RATE > MAX_SECONDS: raise ValueError("audio: longer than %d s" % MAX_SECONDS)
    if not np.isfinite(a).all(): raise ValueError("audio: non-finite samples")
    return a


def status():
    """Cheap probe for the worker's status op: is the engine usable here?"""
    model = os.environ.get("AUA_STT_MODEL", "")
    try:
        import importlib.util
        pkg = importlib.util.find_spec("faster_whisper") is not None
    except Exception: pkg = False
    ok_model = bool(model) and (Path(model) / "model.bin").is_file()
    return {"available": pkg and ok_model, "package": pkg, "model_configured": ok_model}


def transcribe(raw, language="pt", threads=None):
    """WAV bytes -> {"text", "language", "audio_seconds", "segments", "engine"}. Raises ValueError for bad input,
    RuntimeError when the engine is not installed or configured here."""
    if language not in LANGS: raise ValueError("language must be one of " + ", ".join(sorted(LANGS)))
    a = read_wav(raw)
    st = status()
    if not st["available"]: raise RuntimeError("speech engine unavailable on this worker (package=%s, model=%s)" % (st["package"], st["model_configured"]))
    from faster_whisper import WhisperModel
    m = WhisperModel(os.environ["AUA_STT_MODEL"], device="cpu", compute_type="int8", cpu_threads=int(threads or os.environ.get("AUA_STT_THREADS", "4")))
    segs, info = m.transcribe(a, language=language, beam_size=1, temperature=0.0, condition_on_previous_text=False, vad_filter=False)
    segs = [{"start": round(s.start, 2), "end": round(s.end, 2), "text": s.text.strip()} for s in segs]
    return {"text": " ".join(s["text"] for s in segs).strip(), "language": language, "audio_seconds": round(len(a) / RATE, 2),
            "segments": segs, "engine": "faster-whisper (CTranslate2, int8, CPU)"}
