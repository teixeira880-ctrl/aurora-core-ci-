"""Key store for the ConstruPilot gateway. Only SHA-256 hashes are persisted."""
import hashlib, hmac, json, os, secrets, time
from pathlib import Path

DATA = Path(os.environ.get("AURORA_GW_DATA") or Path(__file__).resolve().parent / "data")
KEYS = DATA / "keys.json"
PREFIX = "cpk_"
MAX_TOKEN_LEN = 200


def _hash(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def _load() -> dict:
    try:
        d = json.loads(KEYS.read_text(encoding="utf-8"))
        if isinstance(d, dict) and isinstance(d.get("keys"), list):
            return d
    except (OSError, ValueError):
        pass
    return {"keys": []}


def _save(d: dict) -> None:
    DATA.mkdir(parents=True, exist_ok=True)
    tmp = KEYS.with_suffix(".tmp")
    tmp.write_text(json.dumps(d, indent=2), encoding="utf-8")
    os.replace(tmp, KEYS)


def create(label: str = "construpilot"):
    key = PREFIX + secrets.token_urlsafe(32)  # 256 bits of entropy
    h = _hash(key)
    d = _load()
    d["keys"].append({"id": h[:12], "hash": h, "label": label, "created": int(time.time()),
                      "status": "active", "expires_at": None})
    _save(d)
    return key, h[:12]


def revoke(key_id: str | None = None, all_keys: bool = False) -> int:
    d = _load()
    n = 0
    for e in d["keys"]:
        if e["status"] == "active" and (all_keys or e["id"] == key_id):
            e["status"] = "revoked"
            e["revoked_at"] = int(time.time())
            n += 1
    _save(d)
    return n


def rotate(label: str = "construpilot", grace_seconds: int = 0):
    """Create a new key; old active keys are revoked now, or expire after the grace period."""
    d = _load()
    now = int(time.time())
    for e in d["keys"]:
        if e["status"] == "active":
            if grace_seconds > 0:
                e["expires_at"] = now + grace_seconds
            else:
                e["status"] = "revoked"
                e["revoked_at"] = now
    _save(d)
    return create(label)


def verify(token: str):
    """Return the key id if the token is a valid active key, else None."""
    if not token or len(token) > MAX_TOKEN_LEN or not token.startswith(PREFIX):
        return None
    h = _hash(token)
    now = time.time()
    found = None
    for e in _load()["keys"]:
        if hmac.compare_digest(h, e.get("hash", "")):
            if e.get("status") == "active" and (e.get("expires_at") is None or e["expires_at"] > now):
                found = e["id"]
    return found


def list_keys():
    return [{k: v for k, v in e.items() if k != "hash"} for e in _load()["keys"]]
