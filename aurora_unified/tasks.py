"""Async tasks with progress and cancellation. Owner-scoped. Cancel = stop waiting; the lane stays held until the core is idle."""
import asyncio, time, uuid
import config
from errors import ApiError

_T = {}


def _gc():
    now = time.time()
    for k in [k for k, v in _T.items() if v["status"] in ("completed", "failed", "cancelled") and now - v["updated"] > config.TASK_TTL]:
        _T.pop(k, None)


def _budget(kind):
    """Open-task budget class (Stage B, F04): deterministic calculations never compete with model-backed tasks for a client's slots."""
    return "calc" if kind == "calculation" else "model"


def create(owner, kind, coro_factory, max_open=4, key_id=None, on_done=None):
    _gc()
    b = _budget(kind)
    if sum(1 for t in _T.values() if t["owner"] == owner and t["status"] in ("queued", "running") and _budget(t["type"]) == b) >= max_open:
        raise ApiError(429, "rate_limit_exceeded", "Too many open tasks", {"Retry-After": "10"})
    tid = "task_" + uuid.uuid4().hex[:20]
    t = {"id": tid, "object": "aurora.task", "owner": owner, "type": kind, "status": "queued", "progress": 0.0,
         "created": int(time.time()), "updated": time.time(), "result": None, "error": None, "key_id": key_id}
    _T[tid] = t

    def progress(p, status=None):
        t["progress"] = p; t["updated"] = time.time()
        if status and t["status"] not in ("cancelled",): t["status"] = status

    async def runner():
        try:
            progress(0.05, "running")
            t["result"] = await coro_factory(progress)
            if t["status"] != "cancelled": t["status"] = "completed"; t["progress"] = 1.0
        except asyncio.CancelledError:
            t["status"] = "cancelled"; raise
        except ApiError as e:
            t["status"], t["error"] = "failed", {"code": e.code, "message": e.message}
        except Exception:
            t["status"], t["error"] = "failed", {"code": "internal_error", "message": "Task failed"}
        t["updated"] = time.time()
        if on_done:
            try: on_done(t)
            except Exception: pass
    t["_job"] = asyncio.create_task(runner())
    return t


def view(t):
    return {k: v for k, v in t.items() if k not in ("owner", "_job", "key_id")}


def get(owner, tid):
    t = _T.get(tid)
    if not t or t["owner"] != owner: raise ApiError(404, "not_found", "Task not found")   # same answer for foreign tasks
    return t


def cancel(owner, tid):
    t = get(owner, tid)
    if t["status"] in ("queued", "running"):
        t["_job"].cancel(); t["status"] = "cancelled"; t["updated"] = time.time()
    return t


def running_for(key_id=None):
    """Metadata only (no inputs/results) of open tasks, optionally of one key."""
    now = time.time()
    return [{"id": t["id"], "key": t.get("key_id"), "type": t["type"], "status": t["status"], "age_s": int(now - t["created"])}
            for t in _T.values() if t["status"] in ("queued", "running") and (key_id is None or t.get("key_id") == key_id)]


def cancel_key(key_id):
    n = 0
    for t in list(_T.values()):
        if t.get("key_id") == key_id and t["status"] in ("queued", "running"):
            t["_job"].cancel(); t["status"] = "cancelled"; t["updated"] = time.time(); n += 1
    return n
