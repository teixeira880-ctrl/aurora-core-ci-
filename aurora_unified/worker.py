"""RC5.9 engine worker. Runs in the vision environment (.venv-vision). stdlib only; loopback; per-start token.
Engines are imported lazily from the existing rc575 tree (never copied); failure is reported per engine."""
import base64, hashlib, select, signal, socket, hmac, importlib, json, os, re, shutil, subprocess, sys, tempfile, threading, time, unicodedata
from fractions import Fraction
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

sys.dont_write_bytecode = True
HERE = Path(__file__).resolve().parent
AU = HERE.parent
RC = Path(os.environ.get("AUA_RC_DIR") or AU / "experimental" / "rc575")
DATA = Path(os.environ.get("AUA_DATA") or HERE / "data")
ENG = Path(os.environ.get("AUA_ENGINES_DIR") or AU / "engines")
TOKEN = os.environ.pop("AUA_WORKER_TOKEN", "")
PORT = int(os.environ.get("AUA_WORKER_PORT", "8002"))
MAX_REQ = 12 * 1024 * 1024
sys.path.insert(0, str(RC))
# Stage B: one job at a time PER CLASS (was: one job at a time in total). 'gpu' = jobs that call the vision model (a child process; the
# gateway also holds the core's inference lease for them). 'cpu' = everything else, including the in-process ops (science, research,
# memory) whose thread-safety is unverified: they stay serialised with each other. A slow vision job no longer blocks PDF/OCR/table.
JOB_CLASS = {"vision.observe": "gpu", "audio.transcribe": "audio", "code.run": "code"}
# 'audio' = speech-to-text, its own class so a transcription (tens of seconds) never makes memory/PDF/OCR answer 503.
LOCKS = {"cpu": threading.Lock(), "gpu": threading.Lock(), "audio": threading.Lock(), "code": threading.Lock()}
# 'code' = isolated Python (code_exec.py): one execution at a time, because every sandbox run shares one uid and its process cap.
LOCK = LOCKS["cpu"]                                   # legacy name
_mods = {}
VERSION = "0.3.0"


def mod(name):
    if name not in _mods:
        _mods[name] = importlib.import_module(name)
    return _mods[name]


def b64(p, key="data"):
    try: return base64.b64decode(p[key], validate=True)
    except (KeyError, ValueError, TypeError): raise ValueError("invalid base64 input '%s'" % key)


FRAC_MAX_CHARS, FRAC_MAX_EXP, FRAC_MAX_BITS = 100, 100, 512   # F18: bound the cost of parsing BEFORE Fraction() expands '1e10000000'
# Own strict ASCII grammar: Fraction() also accepts PEP 515 underscores ('1e1_0000000') and non-ASCII digits, which would bypass the bound.
_NUM = re.compile(r"[+-]?(?:[0-9]+(?:\.[0-9]*)?|\.[0-9]+)(?:[eE]([+-]?[0-9]+))?|[+-]?[0-9]+\s*/\s*[0-9]+")


def frac(v):
    if isinstance(v, bool) or not isinstance(v, (int, str)): raise ValueError("numbers must be integers or exact strings such as '1/3' or '0.25'")
    if isinstance(v, int):
        if v.bit_length() > FRAC_MAX_BITS: raise ValueError("number too large")
        return Fraction(v)
    if len(v) > FRAC_MAX_CHARS: raise ValueError("number too long")
    m = _NUM.fullmatch(v.strip())
    if not m: raise ValueError("invalid number")
    if m.group(1) is not None and abs(int(m.group(1))) > FRAC_MAX_EXP: raise ValueError("exponent out of range")
    try: return Fraction(v)
    except (ValueError, ZeroDivisionError): raise ValueError("invalid number")


def txt(s, n=20000): return s if len(s) <= n else s[:n]


# ------------------------------ operations ------------------------------
def op_pdf_read(p):
    doc = mod("rc_pdf").read_document(b64(p), pages=tuple(p.get("pages") or ()), mode=p.get("ocr", "auto"))
    pages = []
    for pg in doc["pages"]:
        e = {"page": pg["page"], "status": pg["status"], "native_text": txt(pg.get("native") or "")}
        o = pg.get("ocr")
        if o:
            e["ocr_text"] = txt("\n".join(" ".join(o["words"][i]["text"] for i in line) for line in o["lines"]))
            e["ocr_mean_confidence"] = round(sum(w["confidence"] for w in o["words"]) / max(1, len(o["words"])), 1)
            if p.get("boxes"): e["ocr_words"] = o["words"]
        if pg.get("warning"): e["warning"] = pg["warning"]
        pages.append(e)
    return {"engine": "rc_pdf", "source_sha256": doc["source_sha256"], "page_count": doc["page_count"],
            "complete_page_selection": doc["complete_page_selection"], "pages": pages}


def op_pdf_search(p):
    doc = mod("rc_pdf").read_document(b64(p), pages=tuple(p.get("pages") or ()), mode=p.get("ocr", "auto"))
    r = mod("rc_pdf_search").search_document(doc, p["query"], limit=int(p.get("limit", 3)))
    for e in r.get("evidence", []): e.pop("words", None)
    return dict(r, engine="rc_pdf_search")


def op_ocr(p):
    r = mod("rc_ocr").extract(b64(p), layout=p.get("layout", "block"), crop=tuple(p["crop"]) if p.get("crop") else None)
    r["text"] = "\n".join(" ".join(r["words"][i]["text"] for i in line) for line in r["lines"])
    if not p.get("boxes"): r.pop("words", None); r.pop("lines", None)
    return r


def op_vision(p):
    return mod("rc_vision").observe(b64(p), p["question"], crop=tuple(p["crop"]) if p.get("crop") else None,
                                    timeout=int(p.get("timeout", 90)), mode=p.get("mode", "text"))


def op_audio(p):
    import stt                                           # optional engine; see stt.py for availability and licence notes
    return stt.transcribe(b64(p), language=p.get("language", "pt"))


def op_table(p):
    return dict(mod("rc_table").analyze(b64(p), p["operation"], p.get("column"), filter_column=p.get("filter_column"), equals=p.get("equals")), engine="rc_table")


def op_science(p):
    sci = mod("rc577_science")
    nodes = [frac(x) for x in p["nodes"]]; values = [frac(x) for x in p["values"]]
    kw = {}
    if p.get("point") is not None: kw["point"] = frac(p["point"])
    if p.get("bounds") is not None: kw["bounds"] = [frac(x) for x in p["bounds"]]
    if p.get("bound") == "conditional":
        return dict(sci.evaluate_bounded(p["operation"], nodes, values, curvature=frac(p["curvature"]), tolerance=frac(p["tolerance"]),
                                         sample_error=frac(p.get("sample_error", 0)), **kw), engine="rc577_science")
    if p.get("order") is not None: kw["order"] = int(p["order"])
    return dict(sci.evaluate(p["operation"], nodes, values, **kw), engine="rc577_science")


def op_calc(p):
    """Motores determinísticos de construção (cp_engines: ConstruPilot + Aurora)."""
    import cp_engines
    return {"engine": p["engine"], "result": cp_engines.run(p["engine"], p.get("params") or {})}


def op_research(p):
    docs = p.get("documents")
    if not isinstance(docs, dict): raise ValueError("documents must be an object {source: text}")
    corpus = mod("rc59_research").Corpus(docs)
    queries = p.get("queries") or [p["query"]]
    if not isinstance(queries, list) or not 1 <= len(queries) <= 8: raise ValueError("queries must be a list of 1..8")
    for q in queries:                      # first query that yields verified evidence wins
        r = corpus.search(q, limit=int(p.get("limit", 3)))
        if r.get("evidence"): return dict(r, engine="rc59_research", query_used=q)
    return dict(r, engine="rc59_research", query_used=None)


SAFE = re.compile(r"^[a-z0-9][a-z0-9_.-]{0,63}$")
# Limites por chave (owner). Antes: 32 notas fixas, insuficiente para uma base de conhecimento validado (KB v3: 35 unidades).
MEM_MAX_NOTES = int(os.environ.get("AUA_MEMORY_MAX_NOTES", "256"))
MEM_MAX_BYTES = int(os.environ.get("AUA_MEMORY_MAX_BYTES", str(16 * 1024 * 1024)))
MEM_EMBED_DIR = os.environ.get("AUA_MEMORY_EMBED_DIR") or None   # bge-m3 ONNX dir: hybrid recall; unset = lexical only (default)
MEM_EMBED_BUDGET = float(os.environ.get("AUA_MEMORY_EMBED_BUDGET", "20"))   # s per recall; uncached notes past it -> lexical answer
_EMBED, _EMBED_LOCK = None, threading.Lock()


def _budgeted(embed, budget):
    """Embeds one text at a time and stops past the budget. Work done is kept in the embedder's cache, so a large store
    warms up over successive recalls instead of timing out the request (WORKER_TIMEOUT) and losing every note."""
    t0 = time.monotonic()
    def f(texts):
        out = []
        for t in texts:
            if time.monotonic() - t0 > budget: raise TimeoutError("embedding budget exceeded")
            out.extend(embed([t]))
        return out
    return f


def _embedder():
    global _EMBED
    with _EMBED_LOCK:
        if _EMBED is None:
            import semantic_recall
            _EMBED = semantic_recall.onnx_embedder(MEM_EMBED_DIR)
        return _EMBED


def _mem_dir(p):
    owner = p.get("owner", "")
    if not re.fullmatch(r"[0-9a-f]{12}", owner): raise ValueError("invalid owner")
    d = DATA / "memory" / owner; d.mkdir(parents=True, exist_ok=True); return d


def op_memory(p):
    d, act = _mem_dir(p), p.get("action")
    if act == "put":
        name = p.get("name", "")
        if not SAFE.fullmatch(name) or not isinstance(p.get("text"), str) or len(p["text"].encode()) > 128 * 1024: raise ValueError("invalid name or text")
        files = list(d.iterdir()); new = name not in [f.name for f in files]
        if new and len(files) >= MEM_MAX_NOTES: raise ValueError("memory is full (%d notes)" % MEM_MAX_NOTES)
        used = sum(f.stat().st_size for f in files if f.name != name)
        if used + len(p["text"].encode()) > MEM_MAX_BYTES: raise ValueError("memory is full (%d bytes)" % MEM_MAX_BYTES)
        (d / name).write_text(p["text"], encoding="utf-8"); return {"stored": name}
    if act == "list": return {"notes": sorted(f.name for f in d.iterdir())}
    if act == "delete":
        name = p.get("name", "")
        if not SAFE.fullmatch(name): raise ValueError("invalid name")
        f = d / name; ok = f.exists()
        if ok: f.unlink()
        return {"deleted": ok}
    if act == "search":
        docs = {f.name: f.read_text(encoding="utf-8") for f in d.iterdir()}
        if not docs: return {"status": "abstained", "reason": "memory is empty", "evidence": [], "engine": "rc59_research"}
        return dict(mod("rc59_research").Corpus(docs).search(p["query"], limit=int(p.get("limit", 3))), engine="rc59_research")
    if act == "recall":
        docs = {f.name: f.read_text(encoding="utf-8") for f in d.iterdir()}
        if not docs: return {"status": "abstained", "reason": "memory is empty", "notes": [], "engine": "memory_recall"}
        q, lim = p.get("query"), int(p.get("limit", 3))
        if MEM_EMBED_DIR:
            if not isinstance(q, str) or not 1 <= len(q) <= 2000 or not 1 <= lim <= 5: raise ValueError("invalid query or limit")
            try:
                import semantic_recall as SR
                return dict(SR.hybrid(docs, q, _budgeted(_embedder(), MEM_EMBED_BUDGET), recall, lim, SR.THRESHOLD, SR.FLOOR), engine="memory_hybrid")
            except Exception as e:   # the embedder is optional: report it and answer lexically
                return dict(recall(docs, q, lim), engine="memory_recall", semantic_error=type(e).__name__)
        return dict(recall(docs, q, lim), engine="memory_recall")
    raise ValueError("unsupported memory action")


STOPWORDS = set("""a o as os um uma uns umas de do da dos das em no na nos nas por para com sem que qual quais
quanto quantos como onde quando e ou se ao aos e é sao ser foi esta este isto isso esse essa sobre entre ate
the of and to in for on is are what which how le la les des du un une et en pour qui que est dans sur au aux
indica indique diz diga qual quais existe deve devo calcula calcule determina segundo
""".split())
UNITS = set("kn knm mm cm m2 m3 mpa kpa gpa kg kgf hz kw db".split())


def _stem(w):
    """Light Portuguese plural folding so 'tensoes'/'tensao', 'vigas'/'viga', 'paredes'/'parede' match."""
    if len(w) > 4 and w.endswith(("oes", "aes")): return w[:-3] + "ao"
    if len(w) > 4 and w.endswith("ns"): return w[:-2] + "m"
    if len(w) > 4 and w.endswith("res"): return w[:-2]
    if len(w) > 3 and w.endswith("s") and not w.endswith(("ss", "us", "is")): return w[:-1]
    return w


def _terms(text):
    t = unicodedata.normalize("NFKD", (text or "").casefold())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return {_stem(w) for w in re.findall(r"[^\W_]{2,}", t) if w not in STOPWORDS and w not in UNITS and not w.isdigit()}


def recall(docs, query, limit=3):
    """Whole-note recall by term overlap (lexical, deterministic). A note is returned only if it shares
    at least 2 terms and at least 40 % of the query terms; notes are returned verbatim with their hash."""
    if not isinstance(query, str) or not 1 <= len(query) <= 2000 or not 1 <= limit <= 5: raise ValueError("invalid query or limit")
    q = _terms(query)
    if not q: return {"status": "abstained", "reason": "no search terms", "notes": []}
    scored = []
    for name, text in docs.items():
        hit = q & _terms(text)
        if len(hit) >= 2 and len(hit) >= 0.4 * len(q):
            scored.append((-len(hit), name, sorted(hit), text))
    scored.sort()
    notes = [{"name": n, "sha256": hashlib.sha256(t.encode("utf-8")).hexdigest(), "matched_terms": h, "text": t}
             for _, n, h, t in scored[:limit]]
    return {"status": "evidence" if notes else "abstained", "notes": notes, **({} if notes else {"reason": "no note shares enough terms"})}


def _exe(kind, raw):
    exe = ENG / kind / "bin" / "Release" / "net10.0" / (kind + (".exe" if os.name == "nt" else ""))
    if not exe.exists(): raise FileNotFoundError("%s engine is not built" % kind)
    ext = {"dwg": ".dwg", "ifc": ".ifc"}[kind]
    if len(raw) > 8 * 1024 * 1024: raise ValueError("file too large")
    with tempfile.TemporaryDirectory(prefix="aua_") as td:
        f = Path(td) / ("input" + ext); f.write_bytes(raw)
        r = subprocess.run([str(exe), str(f)], capture_output=True, timeout=60, cwd=td, check=False)
    try: out = json.loads(r.stdout.decode("utf-8-sig"))
    except ValueError: raise ValueError("%s engine produced no valid JSON (exit %s)" % (kind, r.returncode))
    out["engine_exit_code"] = r.returncode
    out["source_sha256"] = hashlib.sha256(raw).hexdigest()
    return out


def op_plans(p):
    kind = p.get("kind")
    if kind not in ("dwg", "ifc"): raise ValueError("kind must be dwg or ifc")
    out = _exe(kind, b64(p))
    # The engines state themselves that semantics/measurement are not authorised; never upgrade that.
    return {"engine": kind + ".exe", "inventory": _summarise(out), "full_report": out if p.get("full") else None,
            "measurement_authorized": bool(out.get("measurement_authorized", False)), "production_ready": bool(out.get("production_ready", False)),
            "semantic_complete": bool(out.get("semantic_complete", False)), "geometry_complete": bool(out.get("geometry_complete", False))}


def _summarise(o):
    return {k: v for k, v in o.items() if isinstance(v, (int, float, str, bool)) or (k in ("layers",) and isinstance(v, list) and len(v) <= 200)}


def op_file_read(p):
    """Leitores de ficheiros em Python puro (file_readers.py): texto, JSON, XML, DOCX, XLSX, XLS, DXF, RVT/RFA, NWD/NWC, DGN, imagens."""
    import file_readers
    r = file_readers.read(p.get("filename") or "", b64(p))
    r["engine"] = "file_readers"
    return r


def op_code(p):
    # Not in ISOLATED on purpose: the sandbox runs in its own session with its own wall-clock kill (<= code_exec.MAX_TIMEOUT s).
    # Killing a worker child instead would orphan that session. So a run is bounded by its timeout and is not cancellable.
    import code_exec
    return code_exec.execute(p.get("code"), timeout=p.get("timeout", 10), mem_mb=p.get("mem_mb", 512))


def op_status(p):
    out = {}
    for name in ("rc_pdf", "rc_ocr", "rc_vision", "rc_table", "rc577_science", "rc59_research", "rc_pdf_search"):
        try: mod(name); out[name] = "importable"
        except Exception as e: out[name] = "import failed: %s" % type(e).__name__
    try: shutil.which("tesseract") or mod("rc_ocr").executable(); out["tesseract"] = "found"
    except Exception: out["tesseract"] = "missing"
    out["dwg.exe"] = (ENG / "dwg" / "bin" / "Release" / "net10.0" / "dwg.exe").exists()
    out["ifc.exe"] = (ENG / "ifc" / "bin" / "Release" / "net10.0" / "ifc.exe").exists()
    try: out["stt"] = mod("stt").status()
    except Exception as e: out["stt"] = {"available": False, "error": type(e).__name__}
    try: out["code"] = mod("code_exec").status()
    except Exception as e: out["code"] = {"available": False, "error": type(e).__name__}
    with _ACT: jobs = dict(ACTIVE, by_class={c: {"pid": PIDS[c], "busy": LOCKS[c].locked()} for c in LOCKS})
    return {"jobs": jobs, "worker_version": VERSION, "python": sys.version.split()[0], "rc_dir": str(RC), "engines": out}


OPS = {"file.read": op_file_read, "pdf.read": op_pdf_read, "pdf.search": op_pdf_search, "ocr.read": op_ocr, "vision.observe": op_vision, "table.analyze": op_table,
       "science.eval": op_science, "construction.calc": op_calc, "research.search": op_research, "memory": op_memory, "plans.inspect": op_plans, "status": op_status,
       "audio.transcribe": op_audio, "code.run": op_code}


ISOLATED = {"file.read", "pdf.read", "pdf.search", "ocr.read", "vision.observe", "table.analyze", "plans.inspect", "science.eval", "audio.transcribe"}   # run in a killable child process (F18: science too; file.read from PR #3)
if os.environ.get("AUA_WORKER_TEST_OPS") == "1":
    ISOLATED.add("_test.sleep")
    OPS["_test.sleep"] = lambda p: (subprocess.Popen([sys.executable, "-c", "import time; time.sleep(600)"]), time.sleep(float(p.get("seconds", 600))), {"slept": True})[2]
    ISOLATED.add("_test.sleep_gpu"); JOB_CLASS["_test.sleep_gpu"] = "gpu"          # stands for a slow vision job (no model involved)
    OPS["_test.sleep_gpu"] = lambda p: (time.sleep(float(p.get("seconds", 5))), {"slept": True})[1]
JOB_TIMEOUT = float(os.environ.get("AUA_WORKER_JOB_TIMEOUT", "120"))
ACTIVE = {"pid": None, "cancelled": 0, "timeouts": 0, "completed": 0}   # totals (legacy shape); per-class pids below
PIDS = {"cpu": None, "gpu": None, "audio": None, "code": None}
_ACT = threading.Lock()


def _set_pid(cls, pid):
    with _ACT:
        PIDS[cls] = pid; ACTIVE["pid"] = PIDS["cpu"] or PIDS["gpu"] or PIDS["audio"]


def _count(name):
    with _ACT: ACTIVE[name] += 1


def kill_tree(proc):
    """Kill the job process AND its descendants (tesseract, .NET exes, model calls)."""
    try:
        if os.name == "nt": subprocess.run(["taskkill", "/F", "/T", "/PID", str(proc.pid)], capture_output=True, timeout=10)
        else: os.killpg(proc.pid, signal.SIGKILL)
    except Exception: pass
    try: proc.kill()
    except Exception: pass


def job_main():
    """Child entry: read {op, params} from stdin, run it, write the JSON result to the saved stdout fd."""
    out = os.dup(1); os.dup2(2, 1)          # engine prints must not corrupt the result channel
    req = json.loads(sys.stdin.buffer.read())
    try: msg = {"ok": True, "result": OPS[req["op"]](req.get("params") or {})}
    except (ValueError, KeyError, TypeError) as e: msg = {"ok": False, "kind": "rejected", "detail": str(e)[:300]}
    except subprocess.TimeoutExpired: msg = {"ok": False, "kind": "timeout"}
    except Exception as e: msg = {"ok": False, "kind": "failure", "detail": "%s: %s" % (type(e).__name__, str(e)[:200])}
    os.write(out, json.dumps(msg, ensure_ascii=False).encode()); os.close(out)


def run_isolated(handler, req, cls="cpu"):
    """Run a job in a child process; kill its whole tree if the client disconnects or the deadline passes."""
    kw = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)} if os.name == "nt" else {"start_new_session": True}
    proc = subprocess.Popen([sys.executable, "-B", str(Path(__file__).resolve()), "--job"], stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, **kw)
    _set_pid(cls, proc.pid); box = {}
    def comm():
        try: box["out"] = proc.communicate(json.dumps(req).encode())[0]
        except Exception as e: box["err"] = e
    th = threading.Thread(target=comm, daemon=True); th.start(); t0 = time.time(); reason = None
    conn = handler.connection
    while th.is_alive():
        th.join(0.2)
        if not th.is_alive(): break
        if time.time() - t0 > JOB_TIMEOUT: reason = "timeout"; break
        try:
            r, _, _ = select.select([conn], [], [], 0)
            if r and conn.recv(1, socket.MSG_PEEK) == b"": reason = "cancelled"; break
        except (OSError, ValueError): reason = "cancelled"; break
    if reason:
        kill_tree(proc); th.join(5); _count(reason + ("s" if reason == "timeout" else ""))
        _set_pid(cls, None)
        return reason, None
    _set_pid(cls, None); _count("completed")
    try: return "done", json.loads(box["out"].decode())
    except Exception: return "done", {"ok": False, "kind": "failure", "detail": "child produced no result (rc=%s)" % proc.returncode}


class H(BaseHTTPRequestHandler):
    server_version = "aurora-worker"
    def log_message(self, *a): pass
    def _send(self, code, obj):
        b = json.dumps(obj, ensure_ascii=False).encode()
        self.send_response(code); self.send_header("Content-Type", "application/json"); self.send_header("Content-Length", str(len(b))); self.end_headers(); self.wfile.write(b)
    def do_GET(self):
        if self.path != "/health": return self._send(404, {"error": "not found"})
        return self._send(200, {"ok": True, "service": "aurora-worker", "version": VERSION})

    def do_POST(self):
        if not TOKEN or not hmac.compare_digest(self.headers.get("X-Worker-Token", ""), TOKEN): return self._send(401, {"error": "unauthorized"})
        if self.path != "/run": return self._send(404, {"error": "not found"})
        try: n = int(self.headers.get("Content-Length", "0"))
        except ValueError: n = -1
        if not 0 < n <= MAX_REQ: return self._send(413, {"error": "bad size"})
        try: req = json.loads(self.rfile.read(n))
        except ValueError: return self._send(400, {"error": "invalid json"})
        fn = OPS.get(req.get("op")) if isinstance(req, dict) else None
        if not fn: return self._send(400, {"error": "unknown op"})
        if req.get("op") == "status":      # cheap, read-only: must answer even while a job runs (capability probes)
            return self._send(200, {"ok": True, "op": "status", "result": fn({}), "seconds": 0})
        cls = JOB_CLASS.get(req["op"], "cpu"); lock = LOCKS[cls]
        if not lock.acquire(blocking=False): return self._send(503, {"error": "worker busy", "busy": True, "class": cls})
        t0 = time.time()
        try:
            if req["op"] in ISOLATED:
                state, msg = run_isolated(self, req, cls)
                if state == "cancelled": return                      # client gone; child tree already killed, lock released below
                if state == "timeout": return self._send(504, {"ok": False, "error": "engine timeout"})
                if msg.get("ok"): return self._send(200, {"ok": True, "op": req["op"], "result": msg["result"], "seconds": round(time.time() - t0, 3)})
                if msg.get("kind") == "rejected": return self._send(422, {"ok": False, "error": "rejected", "detail": msg.get("detail", "")})
                if msg.get("kind") == "timeout": return self._send(504, {"ok": False, "error": "engine timeout"})
                return self._send(500, {"ok": False, "error": "engine failure", "detail": msg.get("detail", "")})
            res = fn(req.get("params") or {})
            self._send(200, {"ok": True, "op": req["op"], "result": res, "seconds": round(time.time() - t0, 3)})
        except (ValueError, KeyError, TypeError) as e:
            self._send(422, {"ok": False, "error": "rejected", "detail": str(e)[:300]})
        except subprocess.TimeoutExpired:
            self._send(504, {"ok": False, "error": "engine timeout"})
        except Exception as e:
            self._send(500, {"ok": False, "error": "engine failure", "detail": "%s: %s" % (type(e).__name__, str(e)[:200])})
        finally: lock.release()


if __name__ == "__main__":
    if "--job" in sys.argv: sys.exit(job_main())
    if not TOKEN: sys.exit("AUA_WORKER_TOKEN required")
    DATA.mkdir(parents=True, exist_ok=True)
    ThreadingHTTPServer(("127.0.0.1", PORT), H).serve_forever()
