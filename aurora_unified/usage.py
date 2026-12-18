"""Usage ledger. One JSON line per external request in DATA/usage/usage-YYYY-MM-DD.jsonl (UTC days).
Contains ONLY metadata: key id, endpoint, status, latency, model, engines, token counts, rejection reason.
Never prompts, responses, documents, tenants or full keys. Writer = gateway; reader = core admin (incremental tail)."""
import json, os, time
from collections import Counter, defaultdict, deque
import aua_defs as config

DIR = config.DATA / "usage"
RETENTION_DAYS = 100
LAT_CAP = 5000


def day_of(t): return time.strftime("%Y-%m-%d", time.gmtime(t))
def month_of(t): return time.strftime("%Y-%m", time.gmtime(t))


class Agg:
    __slots__ = ("req", "heavy", "ok", "err", "bad", "rej", "cancel", "ti", "to", "lat", "models", "engines", "first", "last")

    def __init__(self):
        self.req = self.heavy = self.ok = self.err = self.bad = self.rej = self.cancel = self.ti = self.to = 0
        self.lat = deque(maxlen=LAT_CAP); self.models = Counter(); self.engines = Counter(); self.first = self.last = 0

    def add(self, e):
        if e.get("m") == "TASK":                      # completion of an async task: tokens/models/engines only (the POST was counted)
            self.ti += e.get("ti", 0); self.to += e.get("to", 0); self.last = max(self.last, e["t"])
            if e.get("mo"): self.models[e["mo"]] += 1
            for x in e.get("en") or (): self.engines[x] += 1
            if e.get("s", 200) >= 500: self.err += 1
            return
        self.req += 1; self.last = max(self.last, e["t"]); self.first = self.first or e["t"]
        if e.get("rj"): self.rej += 1; return
        if not e.get("l"): self.heavy += 1
        s = e.get("s", 0)
        if s == 499: self.cancel += 1
        elif s >= 500: self.err += 1
        elif s >= 400: self.bad += 1
        else: self.ok += 1
        self.ti += e.get("ti", 0); self.to += e.get("to", 0)
        if e.get("ms") is not None: self.lat.append(e["ms"])
        if e.get("mo"): self.models[e["mo"]] += 1
        for x in e.get("en") or (): self.engines[x] += 1


def p95(v):
    v = sorted(v)
    return v[min(len(v) - 1, int(len(v) * 0.95))] if v else None


class Store:
    def __init__(self, recent=20000):
        self.day = defaultdict(lambda: defaultdict(Agg))      # day -> key id ("" = unauthenticated) -> Agg
        self.recent = deque(maxlen=recent)
        self.offsets = {}
        self.writer_day = None

    # ---- ingest
    def _ingest(self, e):
        self.day[day_of(e["t"])][e.get("k", "")].add(e); self.recent.append(e)

    def refresh(self):
        """Read new complete lines of the retained day files (idempotent, incremental)."""
        try: names = sorted(n for n in os.listdir(DIR) if n.startswith("usage-") and n.endswith(".jsonl"))
        except OSError: return
        for n in names[-RETENTION_DAYS:]:
            p = DIR / n; off = self.offsets.get(n, 0)
            try: size = p.stat().st_size
            except OSError: continue
            if size < off: off = 0
            if size == off: continue
            with open(p, "rb") as f:
                f.seek(off); chunk = f.read(size - off)
            cut = chunk.rfind(b"\n") + 1
            for line in chunk[:cut].splitlines():
                try: e = json.loads(line)
                except ValueError: continue
                if isinstance(e, dict) and isinstance(e.get("t"), (int, float)): self._ingest(e)
            self.offsets[n] = off + cut

    def purge_old(self):
        try:
            for n in os.listdir(DIR):
                if n.startswith("usage-") and n.endswith(".jsonl") and n[6:16] < day_of(time.time() - RETENTION_DAYS * 86400):
                    os.unlink(DIR / n)
        except OSError: pass

    # ---- writer (gateway)
    def record(self, key="", method="", path="", status=0, ms=None, model="", engines=(), tin=0, tout=0, rej="", rid="", light=False, er=""):
        e = {"t": round(time.time(), 3), "rid": rid, "k": key, "m": method, "p": path, "s": int(status)}
        if ms is not None: e["ms"] = int(ms)
        if model: e["mo"] = str(model)[:60]
        if engines: e["en"] = [str(x)[:30] for x in engines][:12]
        if tin or tout: e["ti"], e["to"] = int(tin), int(tout)
        if rej: e["rj"] = rej
        if light: e["l"] = 1
        if er: e["er"] = str(er)[:120]
        try:
            DIR.mkdir(parents=True, exist_ok=True)
            with open(DIR / ("usage-%s.jsonl" % day_of(e["t"])), "a", encoding="utf-8") as f: f.write(json.dumps(e, separators=(",", ":")) + "\n")
        except OSError: pass                       # accounting must never break serving
        self._ingest(e)

    # ---- queries
    def consumed(self, key, now=None):
        """Counters used for limit enforcement: today's heavy requests, today's and this month's tokens."""
        now = now or time.time(); d = day_of(now); m = month_of(now); req = tok = mtok = 0
        for dk, per in self.day.items():
            a = per.get(key)
            if a is None or not dk.startswith(m): continue
            mtok += a.ti + a.to
            if dk == d: req, tok = a.heavy, a.ti + a.to
        return {"day_requests": req, "day_tokens": tok, "month_tokens": mtok}

    def key_stats(self, key, now=None, series_days=14):
        now = now or time.time(); tot = Agg(); lat = []
        for per in self.day.values():
            a = per.get(key)
            if a is None: continue
            for f in ("req", "heavy", "ok", "err", "bad", "rej", "cancel", "ti", "to"): setattr(tot, f, getattr(tot, f) + getattr(a, f))
            tot.models.update(a.models); tot.engines.update(a.engines); lat.extend(a.lat); tot.last = max(tot.last, a.last)
        series = []
        for i in range(series_days - 1, -1, -1):
            dk = day_of(now - i * 86400); a = self.day.get(dk, {}).get(key)
            series.append({"day": dk, "requests": a.heavy if a else 0, "tokens": (a.ti + a.to) if a else 0})
        return {"requests": tot.req, "heavy_requests": tot.heavy, "ok": tot.ok, "errors": tot.err, "client_errors": tot.bad, "rejected": tot.rej,
                "cancelled": tot.cancel, "tokens_in": tot.ti, "tokens_out": tot.to, "tokens_total": tot.ti + tot.to,
                "models": dict(tot.models), "engines": dict(tot.engines), "mean_ms": round(sum(lat) / len(lat)) if lat else None,
                "p95_ms": p95(lat), "last_used": tot.last or None, "series": series, "consumed": self.consumed(key, now)}

    def totals(self, now=None, days=1):
        now = now or time.time(); out = Agg(); lat = []
        for i in range(days):
            for a in self.day.get(day_of(now - i * 86400), {}).values():
                for f in ("req", "heavy", "ok", "err", "bad", "rej", "cancel", "ti", "to"): setattr(out, f, getattr(out, f) + getattr(a, f))
                lat.extend(a.lat)
        return {"requests": out.req, "errors": out.err, "rejected": out.rej, "tokens_in": out.ti, "tokens_out": out.to,
                "mean_ms": round(sum(lat) / len(lat)) if lat else None, "p95_ms": p95(lat)}

    def per_minute(self, minutes=60, now=None):
        now = now or time.time(); b = [0] * minutes
        for e in reversed(self.recent):
            age = int((now - e["t"]) // 60)
            if age >= minutes: break
            b[minutes - 1 - age] += 1
        return b

    def feed(self, limit=100, key=None, status=None, since=0):
        out = []
        for e in reversed(self.recent):
            if e["t"] <= since: break
            if key is not None and e.get("k", "") != key: continue
            if status == "rejected" and not e.get("rj"): continue
            if status == "error" and not (e.get("s", 0) >= 500): continue
            out.append(e)
            if len(out) >= limit: break
        return out

    def history(self, days=14, now=None):
        now = now or time.time(); out = []
        for i in range(days - 1, -1, -1):
            dk = day_of(now - i * 86400); per = self.day.get(dk, {})
            row = {"day": dk, "requests": 0, "tokens_in": 0, "tokens_out": 0, "errors": 0, "rejected": 0, "by_key": {}}
            for k, a in per.items():
                row["requests"] += a.req; row["tokens_in"] += a.ti; row["tokens_out"] += a.to; row["errors"] += a.err; row["rejected"] += a.rej
                row["by_key"][k] = {"requests": a.req, "tokens": a.ti + a.to}
            out.append(row)
        return out
