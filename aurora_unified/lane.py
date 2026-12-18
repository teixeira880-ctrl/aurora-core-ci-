"""Gateway admission lanes. Fair ordering across clients is done by the core's shared queue; these only bound what we forward."""
import asyncio, collections, contextlib, json, os, time
import config
from errors import overloaded


def _prod_busy():
    """DEVELOPMENT only: is the STABLE gateway serving clients right now? (its heartbeat file; stale/missing = not busy)"""
    try:
        hb = json.loads(open(config.YIELD_FILE, encoding="utf-8").read())
        if time.time() - hb.get("ts", 0) > 6: return False
        ln = hb.get("lane") or {}
        return bool(sum((hb.get("inflight") or {}).values()) or ln.get("active") or ln.get("waiting") or hb.get("tasks"))
    except (OSError, ValueError): return False


async def yield_to_production():
    if not config.YIELD_FILE: return
    end = time.monotonic() + config.YIELD_WAIT
    while _prod_busy():
        if time.monotonic() > end: raise overloaded(15, "gateway-yield")
        await asyncio.sleep(0.5)


class Lane:
    def __init__(self, concurrency, max_queue, wait, name="lane"):
        self.name = name
        self.sem, self.max_queue, self.wait, self.waiting, self.active = asyncio.Semaphore(concurrency), max_queue, wait, 0, 0
        self.concurrency, self.samples = concurrency, collections.deque(maxlen=1024)   # (queue_ms, exec_ms): observability only

    @contextlib.asynccontextmanager
    async def slot(self):
        await yield_to_production()
        if self.sem.locked() and self.waiting >= self.max_queue:
            raise overloaded(layer="gateway-lane:" + self.name)
        self.waiting += 1; self._s(); t0 = time.monotonic()
        try: await asyncio.wait_for(self.sem.acquire(), self.wait)
        except asyncio.TimeoutError: raise overloaded(layer="gateway-lane:" + self.name)
        finally: self.waiting -= 1; self._s()
        self.active += 1; self._s(); t1 = time.monotonic()
        try: yield
        finally:
            self.active -= 1; self.sem.release(); self._s()
            self.samples.append(((t1 - t0) * 1000, (time.monotonic() - t1) * 1000))

    def _s(self):
        if self is heavy: _sinal()

    def stats(self):
        def pct(i, q):
            v = sorted(s[i] for s in self.samples)
            return round(v[min(len(v) - 1, int(q * len(v)))], 1) if v else None
        return {"active": self.active, "waiting": self.waiting, "max_queue": self.max_queue, "concurrency": self.concurrency,
                "queue_ms": {"p50": pct(0, .5), "p95": pct(0, .95), "p99": pct(0, .99)}, "exec_ms": {"p50": pct(1, .5), "p95": pct(1, .95)},
                "samples": len(self.samples), "name": self.name}


PRIO = "/dev/shm/aurora_prioridade.json"   # lido pelos serviços de imagem/vídeo/3D: conversa e ConstruPilot primeiro


def _sinal():
    try:
        tmp = PRIO + ".tmp"
        with open(tmp, "w") as f: f.write(json.dumps({"ativos": heavy.active + heavy.waiting, "ts": time.time()}))
        os.replace(tmp, PRIO)
    except Exception: pass


def conversa_ocupada():
    try:
        with open(PRIO) as f: d = json.load(f)
        return d.get("ativos", 0) > 0 and time.time() - d.get("ts", 0) < 300
    except Exception: return False


async def media_espera(maximo=60):
    """Imagem e 3D esperam que acabem os pedidos de conversa / ConstruPilot (no máximo `maximo` s)."""
    fim = time.monotonic() + maximo
    while conversa_ocupada() and time.monotonic() < fim: await asyncio.sleep(0.5)


heavy = Lane(config.INFLIGHT, config.MAX_QUEUE + 4, config.QUEUE_WAIT, "heavy")   # model-backed work forwarded to the core (chat, embeddings)
calc = Lane(config.CALC_INFLIGHT, config.CALC_QUEUE, config.CALC_WAIT, "calc")   # deterministic engines: never behind inference
worker = Lane(1, 4, config.QUEUE_WAIT, "worker")              # CPU engine jobs (pdf, ocr, table, science, plans, memory): one at a time
worker_gpu = Lane(1, 4, config.QUEUE_WAIT, "worker-gpu")      # vision jobs (model-backed): one at a time, independent of CPU jobs
WORKER_GPU_OPS = frozenset({"vision.observe"})                # must match worker.JOB_CLASS (checked by a test)


def worker_lane(op): return worker_gpu if op in WORKER_GPU_OPS else worker
