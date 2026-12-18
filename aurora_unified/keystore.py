"""Single key store (aurora_unified/data/keys.json): SHA-256 hashes + metadata only, never the key itself.
New keys: 'chavedatuaaurora_' + 288 random bits. Keys issued earlier ('cpk_') keep working untouched.
States: active | suspended (reversible) | revoked (irreversible) | expired (derived). Every read hits the file (mtime-cached),
so suspend/revoke/limit edits take effect on the next request without a restart. Written by the core admin layer and the CLI."""
import contextlib, hashlib, hmac, json, os, secrets, time
import aua_defs as config
from aua_defs import PREFIX, ALL_PREFIXES

KEYS = config.DATA / "keys.json"
LOCK = config.DATA / "keys.lock"
_cache = {"sig": None, "data": None}
LIMIT_FIELDS = ("rate_chat", "rate_steps", "max_steps", "max_conc", "daily_requests", "daily_tokens", "monthly_tokens")
DEFAULTS = {"rate_chat": 10, "rate_steps": 120, "max_steps": 24, "max_conc": 2}
TEXT_FIELDS = ("label", "client", "description")
MAX_EVENTS = 300


class KeyError_(Exception):
    pass


def _hash(k): return hashlib.sha256(k.encode()).hexdigest()


def _sig():
    try: st = KEYS.stat(); return (st.st_mtime_ns, st.st_size)
    except OSError: return None


def _load():
    sig = _sig()
    if sig is not None and _cache["sig"] == sig: return _cache["data"]
    d = {"keys": []}
    try:
        x = json.loads(KEYS.read_text(encoding="utf-8"))
        if isinstance(x, dict) and isinstance(x.get("keys"), list): d = x
    except (OSError, ValueError): pass
    _apply_tombstones(d)
    _cache["sig"], _cache["data"] = sig, d
    return d


def _tomb(): return config.DATA / "revoked.json"


def _apply_tombstones(d):
    """Append-only list of revoked key ids: a key revoked once can never become active again, even if keys.json is later replaced by an older backup/rollback."""
    try: ts = {t["id"]: t for t in json.loads(_tomb().read_text(encoding="utf-8")).get("revoked", [])}
    except (OSError, ValueError, AttributeError): return
    for e in d["keys"]:
        t = ts.get(e.get("id"))
        if t and e.get("status") != "revoked": e["status"], e["revoked_at"] = "revoked", t.get("at") or int(time.time())


def _write_tombstones(d):
    try: cur = {t["id"]: t for t in json.loads(_tomb().read_text(encoding="utf-8")).get("revoked", [])}
    except (OSError, ValueError, AttributeError): cur = {}
    new = False
    for e in d["keys"]:
        if e.get("status") == "revoked" and e.get("id") not in cur: cur[e["id"]] = {"id": e["id"], "at": e.get("revoked_at") or int(time.time()), "label": e.get("label")}; new = True
    if new or not _tomb().exists():
        tmp = _tomb().with_suffix(".tmp"); tmp.write_text(json.dumps({"revoked": list(cur.values())}, indent=1), encoding="utf-8"); os.replace(tmp, _tomb())


def _save(d):
    config.DATA.mkdir(parents=True, exist_ok=True)
    tmp = KEYS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2), encoding="utf-8")
    os.replace(tmp, KEYS)
    _write_tombstones(d)
    _cache["sig"] = None


@contextlib.contextmanager
def _locked():
    """Cross-process lock (gateway/core/CLI): O_EXCL lock file with stale-lock recovery."""
    config.DATA.mkdir(parents=True, exist_ok=True)
    end = time.time() + 5; fd = None
    while fd is None:
        try: fd = os.open(LOCK, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
        except FileExistsError:
            try:
                if time.time() - LOCK.stat().st_mtime > 10: LOCK.unlink()
            except OSError: pass
            if time.time() > end: raise KeyError_("key store busy")
            time.sleep(0.02)
    try:
        _cache["sig"] = None
        yield
    finally:
        os.close(fd)
        with contextlib.suppress(OSError): LOCK.unlink()


def _event(e, kind, detail=""):
    ev = e.setdefault("events", [])
    ev.append({"t": int(time.time()), "type": kind, "detail": str(detail)[:200]})
    del ev[:-MAX_EVENTS]


def state(e, now=None):
    now = now or time.time()
    if e.get("status") == "revoked": return "revoked"
    if e.get("status") == "suspended": return "suspended"
    if e.get("expires_at") is not None and e["expires_at"] <= now: return "expired"
    return "active"


def _new_record(token, label, **o):
    h = _hash(token); now = int(time.time())
    scopes = [s for s in (o.get("scopes") or config.DEFAULT_SCOPES) if s in config.SCOPES]
    e = {"id": h[:12], "hash": h, "label": label, "client": o.get("client") or label, "description": o.get("description") or "",
         "created": now, "created_by": o.get("created_by") or "cli", "status": "active", "expires_at": o.get("expires_at"),
         "scopes": scopes, "models": _names(o.get("models"), config.MODELS), "engines": _names(o.get("engines"), config.ENGINES),
         "delegate_tenants": bool(o.get("delegate_tenants")), "internal": bool(o.get("internal")), "events": [],
         "hint": token[:len(config.PREFIX) + 4] + "…" + token[-4:]}       # masked preview only (prefix + 4 + last 4); the full secret is never stored, only its SHA-256
    for f in LIMIT_FIELDS:
        v = o.get(f)
        e[f] = _int(v, f) if v not in (None, "") else DEFAULTS.get(f, 0)    # 0 = unlimited for daily/monthly
    return e


def _int(v, name):
    try: v = int(v)
    except (TypeError, ValueError): raise KeyError_("%s must be an integer" % name)
    if v < 0 or v > 10**12: raise KeyError_("%s out of range" % name)
    if name in ("rate_chat", "rate_steps", "max_steps", "max_conc") and v < 1: raise KeyError_("%s must be >= 1" % name)
    return v


def _names(v, allowed):
    if not v: return []
    if not isinstance(v, (list, tuple)): raise KeyError_("list expected")
    bad = [x for x in v if x not in allowed]
    if bad: raise KeyError_("unknown value: %s" % ", ".join(map(str, bad))[:80])
    return list(dict.fromkeys(v))


def _expiry(v):
    if v in (None, "", 0): return None
    try: v = int(v)
    except (TypeError, ValueError): raise KeyError_("expires_at must be an epoch")
    if v <= time.time(): raise KeyError_("expires_at must be in the future")
    return v


def create(label="construpilot", scopes=config.DEFAULT_SCOPES, rate_chat=10, **o):
    """Returns (full_key, key_id). The full key exists only in this return value."""
    label = str(label or "").strip()[:80]
    if not label: raise KeyError_("name required")
    o["expires_at"] = _expiry(o.get("expires_at"))
    token = PREFIX + secrets.token_urlsafe(36)           # 288 bits
    e = _new_record(token, label, scopes=scopes, rate_chat=rate_chat, **o)
    for f in ("client", "description"): e[f] = str(e[f])[:200]
    with _locked():
        d = _load(); d["keys"].append(e); _event(e, "created", "by " + e["created_by"]); _save(d)
    return token, e["id"]


def _find(d, key_id):
    e = next((x for x in d["keys"] if x["id"] == key_id), None)
    if not e: raise KeyError_("key not found")
    return e


def lookup(token):
    """-> (public entry | None, reason). reason: None | invalid | suspended | revoked | expired."""
    if not token or len(token) > 200 or not token.startswith(ALL_PREFIXES): return None, "invalid"
    h = _hash(token)
    for e in _load()["keys"]:
        if hmac.compare_digest(h, e.get("hash", "")):
            st = state(e)
            pub = {k: v for k, v in e.items() if k not in ("hash", "events")}
            return (pub, None) if st == "active" else (pub, st)
    return None, "invalid"


def verify(token):
    e, why = lookup(token)
    return e if why is None else None


def public(e):
    d = {k: v for k, v in e.items() if k != "hash"}
    d["state"] = state(e)
    d.setdefault("client", e.get("label")); d.setdefault("description", ""); d.setdefault("models", []); d.setdefault("engines", [])
    for f in ("daily_requests", "daily_tokens", "monthly_tokens"): d.setdefault(f, 0)
    return d


def get(key_id): return public(_find(_load(), key_id))
def list_keys(): return [public(e) for e in _load()["keys"]]


def update(key_id, actor="cli", **f):
    """Edit name/client/description/permissions/limits/models/engines/validity. Not allowed on revoked keys."""
    with _locked():
        d = _load(); e = _find(d, key_id)
        if e["status"] == "revoked": raise KeyError_("revoked keys cannot be changed")
        ch = []
        for n, v in f.items():
            if v is None and n != "expires_at": continue
            if n in TEXT_FIELDS:
                v = str(v).strip()[:200]
                if n == "label" and not v: raise KeyError_("name required")
                e[n] = v
            elif n == "scopes":
                bad = [x for x in v if x not in config.SCOPES]
                if bad: raise KeyError_("unknown permission: " + ",".join(map(str, bad))[:60])
                e[n] = list(dict.fromkeys(v))
            elif n in LIMIT_FIELDS: e[n] = _int(v, n)
            elif n == "models": e[n] = _names(v, config.MODELS)
            elif n == "engines": e[n] = _names(v, config.ENGINES)
            elif n == "delegate_tenants": e[n] = bool(v)
            elif n == "expires_at": e[n] = _expiry(v)
            else: continue
            ch.append(n)
        if ch: _event(e, "updated", actor + ": " + ",".join(ch))
        _save(d)
        return public(e)


def suspend(key_id, actor="cli"):
    with _locked():
        d = _load(); e = _find(d, key_id)
        if e["status"] == "revoked": raise KeyError_("revoked keys cannot be changed")
        e["status"], e["suspended_at"] = "suspended", int(time.time()); _event(e, "suspended", actor); _save(d)
        return public(e)


def reactivate(key_id, actor="cli"):
    with _locked():
        d = _load(); e = _find(d, key_id)
        if e["status"] == "revoked": raise KeyError_("revoked keys can never be reactivated")
        if e["status"] != "suspended": raise KeyError_("only suspended keys can be reactivated")
        e["status"] = "active"; e.pop("suspended_at", None); _event(e, "reactivated", actor); _save(d)
        return public(e)


def revoke(key_id=None, all_keys=False, actor="cli"):
    """Irreversible. Returns the number of keys revoked."""
    with _locked():
        d, n = _load(), 0
        for e in d["keys"]:
            if e["status"] != "revoked" and (all_keys or e["id"] == key_id):
                e["status"], e["revoked_at"] = "revoked", int(time.time()); _event(e, "revoked", actor); n += 1
        _save(d)
        return n


def rotate_key(key_id, grace_seconds=0, actor="cli"):
    """New key inheriting configuration. Old key keeps working for grace_seconds (0 = revoked now). -> (full_key, new_id)."""
    grace = _int(grace_seconds, "grace_seconds")
    if grace > 90 * 86400: raise KeyError_("grace period too long (max 90 days)")
    with _locked():
        d = _load(); old = _find(d, key_id)
        if str(old.get("label", "")).startswith("account:"):   # accounts.py policy record: not an API key, must never yield a token
            raise KeyError_("account policy records cannot be rotated; use accounts.py reprovision")
        if old["status"] != "active" or state(old) != "active": raise KeyError_("only active keys can be rotated")
        token = PREFIX + secrets.token_urlsafe(36)
        o = {k: old.get(k) for k in LIMIT_FIELDS + ("scopes", "models", "engines", "delegate_tenants", "client", "description", "internal")}
        o.update(created_by=actor)
        new = _new_record(token, old["label"], expires_at=old.get("expires_at"), **o)
        new["rotated_from"] = old["id"]; _event(new, "created", "rotation of " + old["id"])
        now = int(time.time())
        if grace > 0:
            old["expires_at"] = now + grace if old.get("expires_at") is None else min(old["expires_at"], now + grace)
            _event(old, "rotated", "%s: new=%s, old valid for %ds" % (actor, new["id"], grace))
        else:
            old["status"], old["revoked_at"] = "revoked", now; _event(old, "rotated", "%s: new=%s, old revoked" % (actor, new["id"]))
        old["rotated_to"] = new["id"]
        d["keys"].append(new); _save(d)
        return token, new["id"]


def rotate(grace_seconds=0, scopes=None, rate_chat=None, **limits):
    """Legacy CLI behaviour: rotate the first active key (kept for control.py)."""
    d = _load()
    old = next((e for e in d["keys"] if state(e) == "active"), None)
    if not old: return create(scopes=scopes or config.DEFAULT_SCOPES, rate_chat=rate_chat or 10, **{k: v for k, v in limits.items() if v})
    tok, nid = rotate_key(old["id"], grace_seconds)
    ch = {k: v for k, v in dict(scopes=scopes, rate_chat=rate_chat, **limits).items() if v}
    if ch: update(nid, **ch)
    return tok, nid
