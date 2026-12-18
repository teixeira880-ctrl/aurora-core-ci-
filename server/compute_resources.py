"""Compute resource registry: the CONTRACT for using more than one model server or GPU (Stage B). Pure data + validation + routing.

Today Aurora runs one local model server (Ollama, 127.0.0.1:11434) and the Guardian admits one inference at a time. This module
describes that situation as data, so that later stages can add GPUs on the same server, other servers on the LAN or rented GPUs
WITHOUT changing the request contracts. It is read-only in Stage B: the request path still calls the local server; the Guardian
status reports this registry so operators can see what Aurora believes it has.

Rules this contract enforces:
- Each backend declares its own devices and the VRAM of EACH device. VRAM is never summed across devices or servers: a model
  must fit on a single device unless the backend explicitly declares tensor parallelism (not supported yet: rejected).
- Credentials never live here: URLs with user-info or query strings are rejected (keys go to the environment's secret store).
- 'local' backends must be loopback. Rented backends must use HTTPS.
- Routing picks an available backend that serves the model AND the task and still has capacity; otherwise it returns None and
  the caller answers 503 (no silent fallback to a different model).
Configuration: AURORA_COMPUTE_BACKENDS (JSON list). Absent -> one local Ollama, identical to the current behaviour.
An invalid configuration is NOT used: the default is kept and the error is reported in the status (config_error).
"""
import ipaddress, json, os, re
from urllib.parse import urlsplit

SCHEMA_VERSION = 1
KINDS = {"ollama", "openai-compatible"}
LOCATIONS = {"local", "lan", "rented"}
TASKS = {"chat", "embeddings", "vision"}
STATES = {"available", "degraded", "draining", "down"}
_ID = re.compile(r"^[a-z0-9][a-z0-9-]{0,39}$")
_FIELDS = {"id", "kind", "url", "location", "devices", "models", "tasks", "max_concurrency", "state", "tensor_parallel"}
DEFAULT_MODELS = ["aurora-fast", "aurora-pro", "aurora-embed-m3", "aurora-vision"]


def _env_int(name, default):
    try: return int(os.environ.get(name, default))
    except ValueError: return default


def default_backends(max_active=None):
    return [{"id": "local-ollama", "kind": "ollama", "url": "http://127.0.0.1:11434", "location": "local", "devices": [],
             "models": [{"alias": m} for m in DEFAULT_MODELS], "tasks": sorted(TASKS),
             "max_concurrency": max(1, max_active if max_active is not None else _env_int("AURORA_GUARDIAN_MAX_ACTIVE", 1)), "state": "available"}]


def _loopback(host):
    if host == "localhost": return True
    try: return ipaddress.ip_address(host).is_loopback
    except ValueError: return False


def validate(backends):
    """Returns the normalised list or raises ValueError with the first problem found."""
    if not isinstance(backends, list) or not backends: raise ValueError("backends must be a non-empty list")
    seen, out = set(), []
    for b in backends:
        if not isinstance(b, dict): raise ValueError("each backend must be an object")
        unknown = set(b) - _FIELDS
        if unknown: raise ValueError("unknown field(s): %s" % ", ".join(sorted(unknown)))
        bid = b.get("id")
        if not isinstance(bid, str) or not _ID.match(bid): raise ValueError("invalid id")
        if bid in seen: raise ValueError("duplicate id %s" % bid)
        seen.add(bid)
        if b.get("kind") not in KINDS: raise ValueError("%s: kind must be one of %s" % (bid, sorted(KINDS)))
        loc = b.get("location")
        if loc not in LOCATIONS: raise ValueError("%s: location must be one of %s" % (bid, sorted(LOCATIONS)))
        u = urlsplit(str(b.get("url") or ""))
        if u.scheme not in ("http", "https") or not u.hostname: raise ValueError("%s: url must be http(s)://host[:port]" % bid)
        if u.username or u.password or u.query or u.fragment: raise ValueError("%s: url must not carry credentials or query strings" % bid)
        if loc == "local" and not _loopback(u.hostname): raise ValueError("%s: a local backend must be loopback" % bid)
        if loc == "rented" and u.scheme != "https": raise ValueError("%s: a rented backend must use https" % bid)
        if b.get("tensor_parallel"): raise ValueError("%s: tensor parallelism is not supported yet (VRAM is never pooled)" % bid)
        devices = b.get("devices", [])
        if not isinstance(devices, list): raise ValueError("%s: devices must be a list" % bid)
        dev = []
        for d in devices:
            if not isinstance(d, dict) or not isinstance(d.get("id"), str) or not isinstance(d.get("vram_mb"), int) or isinstance(d.get("vram_mb"), bool) or d["vram_mb"] <= 0:
                raise ValueError("%s: each device needs id and a positive integer vram_mb" % bid)
            dev.append({"id": d["id"], "vram_mb": d["vram_mb"], **({"name": str(d["name"])[:60]} if d.get("name") else {})})
        largest = max((d["vram_mb"] for d in dev), default=None)
        if not isinstance(b.get("models"), list): raise ValueError("%s: models must be a list" % bid)
        models = []
        for m in b["models"]:
            m = {"alias": m} if isinstance(m, str) else m
            if not isinstance(m, dict) or not isinstance(m.get("alias"), str): raise ValueError("%s: each model needs an alias" % bid)
            need = m.get("vram_mb_required")
            if need is not None:
                if not isinstance(need, int) or isinstance(need, bool) or need <= 0: raise ValueError("%s: vram_mb_required must be a positive integer" % bid)
                if largest is None: raise ValueError("%s: model %s declares VRAM but the backend declares no devices" % (bid, m["alias"]))
                if need > largest:
                    raise ValueError("%s: model %s needs %d MB, larger than any single device (%d MB); VRAM is not summed across devices"
                                     % (bid, m["alias"], need, largest))
            models.append({"alias": m["alias"], **({"vram_mb_required": need} if need is not None else {})})
        if not models: raise ValueError("%s: models must not be empty" % bid)
        tasks = b.get("tasks")
        if not isinstance(tasks, list) or not tasks or not set(tasks) <= TASKS: raise ValueError("%s: tasks must be a non-empty subset of %s" % (bid, sorted(TASKS)))
        mc = b.get("max_concurrency", 1)
        if not isinstance(mc, int) or isinstance(mc, bool) or not 1 <= mc <= 64: raise ValueError("%s: max_concurrency must be 1..64" % bid)
        st = b.get("state", "available")
        if st not in STATES: raise ValueError("%s: state must be one of %s" % (bid, sorted(STATES)))
        out.append({"id": bid, "kind": b["kind"], "url": b["url"], "location": loc, "devices": dev, "models": models, "tasks": sorted(set(tasks)),
                    "max_concurrency": mc, "state": st})
    return out


def load(raw=None, max_active=None):
    """(backends, config_error). raw None -> environment. Invalid -> default backends + the error text."""
    raw = os.environ.get("AURORA_COMPUTE_BACKENDS") if raw is None else raw
    if not raw: return validate(default_backends(max_active)), None
    try: return validate(json.loads(raw)), None
    except (ValueError, TypeError) as e: return validate(default_backends(max_active)), str(e)[:300]


def route(backends, model, task, active=None):
    """Backend for (model alias, task) with spare capacity, least loaded first; 'degraded' only when no 'available' one fits. None -> 503."""
    active = active or {}
    def fits(b): return task in b["tasks"] and any(m["alias"] == model for m in b["models"]) and active.get(b["id"], 0) < b["max_concurrency"]
    for wanted in ("available", "degraded"):
        c = [b for b in backends if b["state"] == wanted and fits(b)]
        if c: return min(c, key=lambda b: (active.get(b["id"], 0) / b["max_concurrency"], b["id"]))
    return None


def snapshot(backends, config_error=None):
    """Operator view. URLs are omitted (hosts of rented machines are not published)."""
    return {"schema_version": SCHEMA_VERSION, "mode": "contract_only_stage_b", "config_error": config_error,
            "vram_pooling": False, "backends": [{k: v for k, v in b.items() if k != "url"} for b in backends]}


BACKENDS, CONFIG_ERROR = load()
