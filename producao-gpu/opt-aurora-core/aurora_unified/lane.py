"""Gateway admission lanes. Fair ordering across clients is done by the core's shared queue; these only bound what we forward."""
import asyncio, contextlib, json, time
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
        if time.monotonic() > end: raise overloaded(15)
        await asyncio.sleep(0.5)


class Lane:
    def __init__(self, concurrency, max_queue, wait):
        self.sem, self.max_queue, self.wait, self.waiting, self.active = asyncio.Semaphore(concurrency), max_queue, wait, 0, 0

    @contextlib.asynccontextmanager
    async def slot(self):
        await yield_to_production()
        if self.sem.locked() and self.waiting >= self.max_queue:
            raise overloaded()
        self.waiting += 1
        try: await asyncio.wait_for(self.sem.acquire(), self.wait)
        except asyncio.TimeoutError: raise overloaded()
        finally: self.waiting -= 1
        self.active += 1
        try: yield
        finally:
            self.active -= 1; self.sem.release()

    def stats(self): return {"active": self.active, "waiting": self.waiting, "max_queue": self.max_queue}


heavy = Lane(config.INFLIGHT, config.MAX_QUEUE + 4, config.QUEUE_WAIT)   # model-backed work forwarded to the core
worker = Lane(1, 4, config.QUEUE_WAIT)                                    # one engine job at a time (worker enforces too)
