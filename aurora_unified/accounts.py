"""Individual user accounts and login sessions.

Design (no new isolation machinery: accounts reuse the per-key machinery the gateway already enforces):
- Each account owns ONE keystore record, created with the account. Its token is discarded at creation and never shown, so the
  record cannot be used as an API key; it only carries the account's policy (scopes, models, engines, rate and token limits).
  A session resolves to that record, so conversations, files, tasks and memory are isolated per account by the existing
  `owner` derivation, and every quota and F03 check applies per account.
- Accounts are created by the administrator (CLI); there is no public self-registration in this version.
- Passwords: scrypt (n=2^14, r=8, p=1), per-user random salt; 12..256 characters. Unknown usernames cost the same hash work.
- Sessions: opaque random tokens "aus_" + 43 chars; only their SHA-256 is stored. Idle expiry 12 h, absolute 7 days, at most
  20 per account (oldest dropped). Changing the password or disabling the account ends every session.
- Login has its OWN failure limiter in the gateway (per client and per username), separate from the API-key F01 limiter, so
  junk API traffic cannot disable logins and vice versa; at most LOGIN_CONCURRENCY password hashes run at once (fail fast).
  Per-username limits let a third party delay a known user's logins by at most one window (owner decision, documented).
- The policy record is labelled "account:<username>". keystore.rotate_key refuses it (it is not an API key). If it is revoked
  (e.g. "revoke all keys" or a rollback), login answers 403 account_unavailable and the administrator re-provisions it with
  `accounts.py reprovision <user_id>`, which creates a new record with the same policy.
"""
import hashlib, hmac, os, re, secrets, sqlite3, threading, time

import aua_defs, keystore

SESSION_PREFIX = "aus_"
LABEL = "account:"
USER_RE = re.compile(r"^[a-z0-9][a-z0-9._-]{2,63}$")
MIN_PW, MAX_PW = 12, 256
IDLE, ABSOLUTE, MAX_SESSIONS = 12 * 3600, 7 * 86400, 20
_lock = threading.Lock(); _ready = set()
_DUMMY_SALT = secrets.token_bytes(16)


class AccountError(ValueError):
    pass


def _db_path():
    aua_defs.DATA.mkdir(parents=True, exist_ok=True); return aua_defs.DATA / "accounts.db"


def _conn():
    path = _db_path(); c = sqlite3.connect(path, timeout=2, isolation_level=None)
    c.execute("PRAGMA foreign_keys=ON")
    if str(path) in _ready: return c                       # schema and WAL set once per process, not on every request
    c.execute("PRAGMA journal_mode=WAL")
    c.execute("CREATE TABLE IF NOT EXISTS users(id TEXT PRIMARY KEY, username TEXT UNIQUE NOT NULL, pw TEXT NOT NULL, key_id TEXT NOT NULL,"
              " created REAL NOT NULL, disabled INTEGER NOT NULL DEFAULT 0, pw_changed REAL NOT NULL)")
    c.execute("CREATE TABLE IF NOT EXISTS sessions(hash TEXT PRIMARY KEY, user_id TEXT NOT NULL REFERENCES users(id) ON DELETE CASCADE,"
              " created REAL NOT NULL, last REAL NOT NULL)")
    c.execute("CREATE INDEX IF NOT EXISTS sessions_user ON sessions(user_id)")
    _ready.add(str(path)); return c


def _pw_hash(pw, salt): return hashlib.scrypt(pw.encode("utf-8"), salt=salt, n=2 ** 14, r=8, p=1, dklen=32, maxmem=64 * 2 ** 20)


def _pw_record(pw):
    if not isinstance(pw, str) or not MIN_PW <= len(pw) <= MAX_PW: raise AccountError("password must have %d to %d characters" % (MIN_PW, MAX_PW))
    salt = secrets.token_bytes(16); return "scrypt$%s$%s" % (salt.hex(), _pw_hash(pw, salt).hex())


def _pw_ok(pw, rec):
    try: algo, salt, h = rec.split("$")
    except ValueError: return False
    if algo != "scrypt" or not isinstance(pw, str) or len(pw) > MAX_PW: return False
    return hmac.compare_digest(_pw_hash(pw, bytes.fromhex(salt)).hex(), h)


def _sh(token): return hashlib.sha256(token.encode()).hexdigest()


# ---------------------------------------------------------------- administration (CLI)
def create_user(username, password, scopes=("chat",), rate_chat=10, **limits):
    """Returns the new user id. The linked policy record's token is discarded here."""
    username = (username or "").strip().lower()
    if not USER_RE.match(username): raise AccountError("username: 3-64 chars, a-z 0-9 . _ - (starting with a letter or digit)")
    rec = _pw_record(password)
    with _lock:
        c = _conn()
        try:
            if c.execute("SELECT 1 FROM users WHERE username=?", (username,)).fetchone(): raise AccountError("username already exists")
            _token, kid = keystore.create(LABEL + username, scopes=list(scopes), rate_chat=rate_chat, **limits)
            del _token                                     # never stored, never shown: the record is a policy carrier only
            uid = "usr_" + secrets.token_hex(10); now = time.time()
            c.execute("INSERT INTO users(id,username,pw,key_id,created,disabled,pw_changed) VALUES(?,?,?,?,?,0,?)", (uid, username, rec, kid, now, now))
            return uid
        finally: c.close()


def reprovision(user_id):
    """New policy record for an account whose record was revoked; same scopes, models, engines and limits. Sessions end."""
    with _lock:
        c = _conn()
        try:
            row = c.execute("SELECT username,key_id FROM users WHERE id=?", (user_id,)).fetchone()
            if not row: raise AccountError("user not found")
            old = keystore.get(row[1])
            if old.get("state") == "active": raise AccountError("the account's policy record is still active")
            o = {k: old.get(k) for k in keystore.LIMIT_FIELDS + ("scopes", "models", "engines")}
            _token, kid = keystore.create(LABEL + row[0], created_by="accounts.reprovision", **o); del _token
            c.execute("UPDATE users SET key_id=? WHERE id=?", (kid, user_id)); c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
            return kid
        finally: c.close()


def set_disabled(user_id, disabled=True):
    with _lock:
        c = _conn()
        try:
            if c.execute("UPDATE users SET disabled=? WHERE id=?", (1 if disabled else 0, user_id)).rowcount != 1: raise AccountError("user not found")
            if disabled: c.execute("DELETE FROM sessions WHERE user_id=?", (user_id,))
        finally: c.close()


def list_users():
    c = _conn()
    try:
        return [{"id": i, "username": u, "key_id": k, "created": cr, "disabled": bool(d),
                 "sessions": c.execute("SELECT COUNT(*) FROM sessions WHERE user_id=?", (i,)).fetchone()[0]}
                for i, u, k, cr, d in c.execute("SELECT id,username,key_id,created,disabled FROM users ORDER BY created")]
    finally: c.close()


# ---------------------------------------------------------------- sessions
def login(username, password, now=None):
    """-> {"token", "user_id", "username", "expires_at"} | None (bad credentials) | {"unavailable": True} (credentials right,
    but the account's policy record is not active: the administrator must re-provision it). Same hash work whether or not
    the user exists."""
    now = time.time() if now is None else now; username = (username or "").strip().lower() if isinstance(username, str) else ""
    c = _conn()
    try: row = c.execute("SELECT id,pw,disabled FROM users WHERE username=?", (username,)).fetchone() if USER_RE.match(username) else None
    finally: c.close()
    if row is None:
        _pw_hash(password if isinstance(password, str) else "", _DUMMY_SALT); return None
    uid, rec, disabled = row
    if not _pw_ok(password, rec) or disabled: return None
    c = _conn()
    try: kid = c.execute("SELECT key_id FROM users WHERE id=?", (uid,)).fetchone()[0]
    finally: c.close()
    try: st = keystore.get(kid).get("state")
    except Exception: st = None
    if st != "active": return {"unavailable": True}
    token = SESSION_PREFIX + secrets.token_urlsafe(32)
    with _lock:
        c = _conn()
        try:
            c.execute("INSERT INTO sessions(hash,user_id,created,last) VALUES(?,?,?,?)", (_sh(token), uid, now, now))
            c.execute("DELETE FROM sessions WHERE user_id=? AND hash NOT IN (SELECT hash FROM sessions WHERE user_id=? ORDER BY created DESC LIMIT ?)",
                      (uid, uid, MAX_SESSIONS))
        finally: c.close()
    return {"token": token, "user_id": uid, "username": username, "expires_at": int(now + min(IDLE, ABSOLUTE))}


def lookup_session(token, now=None):
    """-> (policy key record | None, reason, user | None). reason as keystore.lookup: None | invalid | suspended | revoked | expired."""
    now = time.time() if now is None else now
    if not isinstance(token, str) or not token.startswith(SESSION_PREFIX) or len(token) > 100: return None, "invalid", None
    h = _sh(token); c = _conn()
    try:
        row = c.execute("SELECT s.user_id,s.created,s.last,u.username,u.key_id,u.disabled FROM sessions s JOIN users u ON u.id=s.user_id WHERE s.hash=?", (h,)).fetchone()
        if row is None: return None, "invalid", None
        uid, created, last, uname, kid, disabled = row
        if now - last > IDLE or now - created > ABSOLUTE:
            c.execute("DELETE FROM sessions WHERE hash=?", (h,)); return None, "invalid", None
        if now - last > 60: c.execute("UPDATE sessions SET last=? WHERE hash=?", (now, h))      # sliding idle expiry, bounded writes
    finally: c.close()
    try: key = keystore.get(kid)
    except Exception: return None, "invalid", None
    user = {"id": uid, "username": uname}
    if disabled: return key, "suspended", user
    st = key.get("state")
    return (key, None, user) if st == "active" else (key, st, user)


def logout(token):
    c = _conn()
    try: c.execute("DELETE FROM sessions WHERE hash=?", (_sh(token),))
    finally: c.close()


def change_password(user_id, old, new, keep_token=None):
    """Ends every other session of the account."""
    rec = _pw_record(new)
    with _lock:
        c = _conn()
        try:
            row = c.execute("SELECT pw FROM users WHERE id=?", (user_id,)).fetchone()
            if not row or not _pw_ok(old, row[0]): raise AccountError("current password is wrong")
            c.execute("UPDATE users SET pw=?, pw_changed=? WHERE id=?", (rec, time.time(), user_id))
            c.execute("DELETE FROM sessions WHERE user_id=? AND hash<>?", (user_id, _sh(keep_token) if keep_token else ""))
        finally: c.close()


if __name__ == "__main__":                     # administrator CLI: python accounts.py create <username>   (password asked, never echoed)
    import getpass, json, sys
    a = sys.argv[1:]
    if a[:1] == ["create"] and len(a) == 2:
        pw = getpass.getpass("Palavra-passe (min. %d caracteres): " % MIN_PW)
        if pw != getpass.getpass("Repita: "): sys.exit("As palavras-passe não coincidem.")
        print(create_user(a[1], pw))
    elif a[:1] == ["list"]: print(json.dumps(list_users(), indent=1))
    elif a[:1] in (["disable"], ["enable"]) and len(a) == 2: set_disabled(a[1], a[0] == "disable"); print("ok")
    elif a[:1] == ["reprovision"] and len(a) == 2: print(reprovision(a[1]))
    else: sys.exit("uso: accounts.py create <utilizador> | list | disable <id> | enable <id> | reprovision <id>")
