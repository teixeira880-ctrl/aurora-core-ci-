"""Speech-to-text evaluation on real recorded speech: FLEURS pt_br (google/fleurs, CC-BY-4.0), pinned by repo sha and file
sha256. Reports corpus WER and CER with a bootstrap 95% interval over utterances, plus the real-time factor.

Language note: FLEURS has Brazilian Portuguese only. A European Portuguese set with a verified licence is still missing,
so this number does not measure pt-PT.

  stt_eval.py fetch <dir>                                   # dev.tsv + dev.tar.gz at the pinned sha, checked
  stt_eval.py run <dir> <out.jsonl> --model DIR [--compute int8] [--threads N] [--limit N]   # resumable
  stt_eval.py report <dir> <out.jsonl> [--json FILE]

Scoring rule, frozen before any WER was computed: normalise() only (lowercase, NFC, punctuation removed). Numerals are NOT
converted, so "10" against a reference "dez" counts as an error; the report gives the share of hypotheses with digits.
The bootstrap resamples SENTENCES (FLEURS has several speakers per sentence), not recordings.

Audio is decoded by a small RIFF reader (numpy) and handed to the engine as float32, so no FFmpeg decode is used here.
"""
import argparse, hashlib, json, random, re, sys, tarfile, time, unicodedata, urllib.request
from pathlib import Path

REPO_SHA = "70bb2e84b976b7e960aa89f1c648e09c59f894dd"
BASE = "https://huggingface.co/datasets/google/fleurs/resolve/%s/data/pt_br/" % REPO_SHA
FILES = {"dev.tsv": "69a60f2ef2964da22ac38c3fe223a5ff5d59b9d7fb8ccfcc7003737fc7a1f69c",
         "dev.tar.gz": "15f2a075859c3b6448e81c867f9c2a77694b3deab6b24ebc632de09bbf401838"}
URLS = {"dev.tsv": BASE + "dev.tsv", "dev.tar.gz": BASE + "audio/dev.tar.gz"}
PROTOCOL = "stt-fleurs-ptbr-v1"


def sha256(p):
    h = hashlib.sha256()
    with open(p, "rb") as f:
        for b in iter(lambda: f.read(1 << 20), b""): h.update(b)
    return h.hexdigest()


def fetch(d):
    d = Path(d); d.mkdir(parents=True, exist_ok=True)
    for name, want in FILES.items():
        p = d / name
        if not p.exists(): urllib.request.urlretrieve(URLS[name], p)
        got = sha256(p)
        if got != want: raise SystemExit("%s: sha256 %s, expected %s" % (name, got, want))
    with tarfile.open(d / "dev.tar.gz") as t:
        for m in t.getmembers():               # extract only plain .wav files under dev/, no links, no absolute paths
            if m.isfile() and re.fullmatch(r"dev/\d+\.wav", m.name) and not (d / m.name).exists():
                t.extract(m, d, filter="data")
    print("ok", len(items(d)), "utterances")


def items(d):
    rows = []
    for line in (Path(d) / "dev.tsv").read_text(encoding="utf-8").splitlines():
        f = line.split("\t")
        if len(f) == 7: rows.append({"id": f[0] + ":" + f[1], "sentence": f[0], "wav": f[1], "ref": f[2], "seconds": int(f[5]) / 16000})
    return rows


def normalise(s):
    """Lowercase, NFC, punctuation to spaces, keep letters/digits (accents kept), collapse spaces."""
    s = unicodedata.normalize("NFC", s).lower()
    s = re.sub(r"[^\w\s]|_", " ", s)
    return " ".join(s.split())


def read_wav(p):
    """16 kHz WAV, PCM 16-bit (tag 1) or IEEE float 32-bit (tag 3, as FLEURS ships), mono or mixed down -> float32."""
    import numpy as np, struct
    b = Path(p).read_bytes()
    if b[:4] != b"RIFF" or b[8:12] != b"WAVE": raise ValueError("not a WAV file: %s" % p)
    i, fmt, data = 12, None, None
    while i + 8 <= len(b):
        cid, n = b[i:i + 4], struct.unpack("<I", b[i + 4:i + 8])[0]
        if cid == b"fmt ": fmt = struct.unpack("<HHIIHH", b[i + 8:i + 24])
        elif cid == b"data": data = b[i + 8:i + 8 + n]
        i += 8 + n + (n & 1)
    if not fmt or data is None: raise ValueError("WAV without fmt/data: %s" % p)
    tag, ch, rate, _, _, bits = fmt
    if rate != 16000: raise ValueError("expected 16 kHz: %s" % p)
    if (tag, bits) == (1, 16): a = np.frombuffer(data, dtype="<i2").astype("float32") / 32768.0
    elif (tag, bits) == (3, 32): a = np.frombuffer(data, dtype="<f4").astype("float32")
    else: raise ValueError("unsupported WAV format tag=%d bits=%d: %s" % (tag, bits, p))
    return a.reshape(-1, ch).mean(axis=1) if ch > 1 else a


def model_identity(model_dir, repo, revision):
    return {"repo": repo, "revision": revision, "model_bin_sha256": sha256(Path(model_dir) / "model.bin")}


def run(d, out, model, compute, threads, limit, beam, repo, revision):
    from faster_whisper import WhisperModel
    ident = model_identity(model, repo, revision)
    done = set()
    if Path(out).exists():
        done = {json.loads(l)["id"] for l in Path(out).read_text(encoding="utf-8").splitlines() if l.strip()}
    t0 = time.monotonic(); m = WhisperModel(model, device="cpu", compute_type=compute, cpu_threads=threads)
    load = time.monotonic() - t0
    todo = [it for it in items(d) if it["id"] not in done][: limit or None]
    with open(out, "a", encoding="utf-8") as f:
        for it in todo:
            a = read_wav(Path(d) / "dev" / it["wav"])
            t = time.monotonic()
            segs, info = m.transcribe(a, language="pt", beam_size=beam, temperature=0.0, condition_on_previous_text=False, vad_filter=False)
            hyp = " ".join(s.text.strip() for s in segs)
            el = time.monotonic() - t
            f.write(json.dumps({"id": it["id"], "protocol": PROTOCOL, "model": ident, "compute": compute, "beam": beam,
                                "threads": threads, "load_seconds": round(load, 2), "audio_seconds": round(it["seconds"], 3),
                                "seconds": round(el, 3), "hyp": hyp}, ensure_ascii=False) + "\n"); f.flush()
            print("%-30s rtf=%.2f %s" % (it["id"][:30], el / max(it["seconds"], 1e-6), hyp[:70]), flush=True)


def _edits(r, h):
    """Levenshtein distance between token lists."""
    prev = list(range(len(h) + 1))
    for i, x in enumerate(r, 1):
        cur = [i]
        for j, y in enumerate(h, 1): cur.append(min(prev[j] + 1, cur[j - 1] + 1, prev[j - 1] + (x != y)))
        prev = cur
    return prev[-1]


def score(pairs):
    """pairs: [(ref, hyp)] already normalised -> per-utterance (word_edits, words, char_edits, chars)."""
    return [(_edits(r.split(), h.split()), len(r.split()), _edits(list(r.replace(" ", "")), list(h.replace(" ", ""))), len(r.replace(" ", "")))
            for r, h in pairs]


def boot(rows, k, n=2000, seed=20261209, groups=None):
    """Corpus-rate bootstrap: 95% percentile interval of sum(edits)/sum(len), resampling GROUPS (sentence ids) when given."""
    rnd = random.Random(seed); vals = []
    by = {}
    for i, g in enumerate(groups or range(len(rows))): by.setdefault(g, []).append(rows[i])
    keys = list(by)
    for _ in range(n):
        s = [x for _ in keys for x in by[keys[rnd.randrange(len(keys))]]]
        vals.append(sum(x[k] for x in s) / max(1, sum(x[k + 1] for x in s)))
    vals.sort(); return vals[int(0.025 * n)], vals[int(0.975 * n) - 1]


def report(d, out, js=None):
    refs = {it["id"]: it for it in items(d)}
    recs = [json.loads(l) for l in Path(out).read_text(encoding="utf-8").splitlines() if l.strip()]
    recs = [r for r in recs if r["id"] in refs and r.get("protocol") == PROTOCOL]
    rows = score([(normalise(refs[r["id"]]["ref"]), normalise(r["hyp"])) for r in recs])
    grp = [refs[r["id"]]["sentence"] for r in recs]
    audio = sum(r["audio_seconds"] for r in recs); comp = sum(r["seconds"] for r in recs)
    res = {"protocol": PROTOCOL, "dataset": "google/fleurs pt_br dev @ " + REPO_SHA, "licence": "CC-BY-4.0", "language": "pt-BR (not pt-PT)",
           "n": len(recs), "of": len(refs), "model": sorted({json.dumps(r["model"], sort_keys=True) for r in recs}), "compute": sorted({r["compute"] for r in recs}),
           "wer": round(sum(x[0] for x in rows) / max(1, sum(x[1] for x in rows)), 4), "wer_ci95": [round(v, 4) for v in boot(rows, 0, groups=grp)], "sentences": len(set(grp)),
           "cer": round(sum(x[2] for x in rows) / max(1, sum(x[3] for x in rows)), 4), "cer_ci95": [round(v, 4) for v in boot(rows, 2, groups=grp)],
           "hyp_with_digits": sum(bool(re.search(r"\d", r["hyp"])) for r in recs), "ref_with_digits": sum(bool(re.search(r"\d", refs[r["id"]]["ref"])) for r in recs),
           "audio_seconds": round(audio, 1), "compute_seconds": round(comp, 1), "rtf": round(comp / max(audio, 1e-6), 3),
           "load_seconds": sorted({r["load_seconds"] for r in recs})[:3]}
    print(json.dumps(res, indent=1, ensure_ascii=False))
    if js: Path(js).write_text(json.dumps(res, indent=1, ensure_ascii=False), encoding="utf-8")
    return res


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["fetch", "run", "report"]); ap.add_argument("dir"); ap.add_argument("out", nargs="?")
    ap.add_argument("--model"); ap.add_argument("--compute", default="int8"); ap.add_argument("--threads", type=int, default=4)
    ap.add_argument("--limit", type=int, default=0); ap.add_argument("--beam", type=int, default=1); ap.add_argument("--json")
    ap.add_argument("--repo", default="Systran/faster-whisper-small"); ap.add_argument("--revision", default="536b0662742c02347bc0e980a01041f333bce120")
    a = ap.parse_args()
    if a.cmd == "fetch": fetch(a.dir)
    elif a.cmd == "run":
        if not (a.out and a.model): sys.exit("run needs <out.jsonl> and --model")
        run(a.dir, a.out, a.model, a.compute, a.threads, a.limit, a.beam, a.repo, a.revision)
    else: report(a.dir, a.out, a.json)
