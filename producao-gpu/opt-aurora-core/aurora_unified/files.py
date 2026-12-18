"""Per-key private file store. Ids are random; paths derive only from validated ids; TTL + quotas; best-effort secure deletion."""
import json, os, re, secrets, time
from email.parser import BytesParser
from email import policy
from pathlib import Path
import config
from errors import ApiError

ROOT = config.DATA / "files"
ID = re.compile(r"^file-[0-9a-f]{24}$")
ALLOWED_EXT = {".pdf", ".png", ".jpg", ".jpeg", ".csv", ".txt", ".ifc", ".dwg",
               # leitores de ficheiros (2026-12-06): os formatos usados no ConstruPilot
               ".md", ".json", ".geojson", ".xml", ".docx", ".xlsx", ".xlsm", ".xls", ".dxf", ".rvt", ".rfa", ".rte", ".nwd", ".nwc", ".dgn",
               ".webp", ".tif", ".tiff", ".bmp", ".gif"}
_OLE = (b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1",)
MAGIC = {".pdf": (b"%PDF-",), ".png": (b"\x89PNG\r\n\x1a\n",), ".jpg": (b"\xff\xd8\xff",), ".jpeg": (b"\xff\xd8\xff",),
         ".docx": (b"PK\x03\x04",), ".xlsx": (b"PK\x03\x04",), ".xlsm": (b"PK\x03\x04",), ".xls": _OLE, ".rvt": _OLE, ".rfa": _OLE, ".rte": _OLE,
         ".webp": (b"RIFF",), ".tif": (b"II*\x00", b"MM\x00*"), ".tiff": (b"II*\x00", b"MM\x00*"), ".bmp": (b"BM",), ".gif": (b"GIF8",)}


def _dir(owner): d = ROOT / owner; d.mkdir(parents=True, exist_ok=True); return d


def _wipe(p: Path):
    try:
        n = p.stat().st_size
        with open(p, "r+b") as f: f.write(b"\0" * n); f.flush(); os.fsync(f.fileno())
    except OSError: pass
    try: p.unlink()
    except OSError: pass


def gc(owner=None):
    now = time.time()
    for od in ([ROOT / owner] if owner else (ROOT.iterdir() if ROOT.exists() else [])):
        if not od.is_dir(): continue
        for m in od.glob("*.json"):
            try: meta = json.loads(m.read_text())
            except (OSError, ValueError): continue
            if now - meta["created_at"] > config.FILE_TTL:
                _wipe(m.with_suffix(".bin")); _wipe(m)


def put(owner, filename, raw, purpose="user_data"):
    gc(owner)
    name = os.path.basename(filename or "upload")[:100]
    ext = os.path.splitext(name)[1].lower()
    if ext not in ALLOWED_EXT: raise ApiError(400, "invalid_request_error", "Unsupported file type")
    if not 0 < len(raw) <= (config.MAX_FILE_BIM if ext in config.BIM_EXT else config.MAX_FILE): raise ApiError(413, "request_too_large", "File too large or empty")
    if ext in MAGIC and not any(raw.startswith(m) for m in MAGIC[ext]): raise ApiError(400, "invalid_request_error", "File content does not match its type")
    d = _dir(owner); metas = [json.loads(m.read_text()) for m in d.glob("*.json")]
    if len(metas) >= config.FILE_QUOTA or sum(m["bytes"] for m in metas) + len(raw) > config.FILE_BYTES_QUOTA:
        raise ApiError(429, "rate_limit_exceeded", "File storage limit reached for this key", {"Retry-After": "60"})
    fid = "file-" + secrets.token_hex(12)
    (d / (fid + ".bin")).write_bytes(raw)
    meta = {"id": fid, "object": "file", "bytes": len(raw), "created_at": int(time.time()), "filename": name, "purpose": purpose, "status": "processed"}
    (d / (fid + ".json")).write_text(json.dumps(meta)); return meta


def _meta(owner, fid):
    if not ID.match(fid or ""): raise ApiError(404, "not_found", "File not found")
    m = _dir(owner) / (fid + ".json")
    if not m.exists(): raise ApiError(404, "not_found", "File not found")   # same answer for foreign files
    return json.loads(m.read_text()), m.with_suffix(".bin")


def info(owner, fid): return _meta(owner, fid)[0]
def read(owner, fid): m, b = _meta(owner, fid); return m, b.read_bytes()
def listing(owner): gc(owner); return sorted((json.loads(m.read_text()) for m in _dir(owner).glob("*.json")), key=lambda x: x["created_at"])
def delete(owner, fid):
    m, b = _meta(owner, fid); _wipe(b); _wipe(_dir(owner) / (fid + ".json")); return {"id": fid, "object": "file", "deleted": True}


def parse_multipart(ctype, body):
    """Minimal multipart/form-data parser (stdlib only). Returns (fields, files)."""
    msg = BytesParser(policy=policy.default).parsebytes(b"Content-Type: " + ctype.encode("latin-1") + b"\r\nMIME-Version: 1.0\r\n\r\n" + body)
    fields, files = {}, {}
    if not msg.is_multipart(): raise ApiError(400, "invalid_request_error", "Invalid multipart body")
    for part in msg.iter_parts():
        n = part.get_param("name", header="content-disposition")
        if not n: continue
        fn = part.get_filename()
        payload = part.get_payload(decode=True) or b""
        if fn is not None: files[n] = (fn, payload)
        else: fields[n] = payload.decode("utf-8", "replace")
    return fields, files
