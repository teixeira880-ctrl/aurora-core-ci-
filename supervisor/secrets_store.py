"""Internal credentials (credential #2: core key, worker token, tray token, optional named-tunnel token) in the Windows Credential Manager
(DPAPI-protected, per Windows user, no plaintext file). Nothing here is ever logged or written to disk by this code.
Linux/test: backend 'testfile' only when AUA_SECRET_BACKEND=testfile (never on Windows)."""
import json, os, secrets as _s, sys
from pathlib import Path

NT = os.name == "nt"
PREFIX = "Aurora/"


class SecretError(Exception): pass


def _backend():
    if NT: return "wincred"
    if os.environ.get("AUA_SECRET_BACKEND") == "testfile": return "testfile"
    raise SecretError("sem armazenamento seguro neste sistema (só Windows Credential Manager)")


if NT:
    import ctypes
    from ctypes import wintypes as W

    class _FT(ctypes.Structure): _fields_ = [("lo", W.DWORD), ("hi", W.DWORD)]

    class _CRED(ctypes.Structure):
        _fields_ = [("Flags", W.DWORD), ("Type", W.DWORD), ("TargetName", W.LPWSTR), ("Comment", W.LPWSTR), ("LastWritten", _FT), ("CredentialBlobSize", W.DWORD),
                    ("CredentialBlob", ctypes.POINTER(ctypes.c_ubyte)), ("Persist", W.DWORD), ("AttributeCount", W.DWORD), ("Attributes", ctypes.c_void_p),
                    ("TargetAlias", W.LPWSTR), ("UserName", W.LPWSTR)]

    _adv = ctypes.WinDLL("advapi32", use_last_error=True)
    _adv.CredWriteW.argtypes = [ctypes.POINTER(_CRED), W.DWORD]; _adv.CredWriteW.restype = W.BOOL
    _adv.CredReadW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD, ctypes.POINTER(ctypes.POINTER(_CRED))]; _adv.CredReadW.restype = W.BOOL
    _adv.CredDeleteW.argtypes = [W.LPCWSTR, W.DWORD, W.DWORD]; _adv.CredDeleteW.restype = W.BOOL
    _adv.CredFree.argtypes = [ctypes.c_void_p]


def _tf():
    d = Path(os.environ.get("AUA_SECRET_DIR") or "/tmp/aurora_testsecrets"); d.mkdir(parents=True, exist_ok=True); return d / "store.json"


def get(name):
    b = _backend()
    if b == "testfile":
        try: return json.loads(_tf().read_text()).get(name)
        except (OSError, ValueError): return None
    p = ctypes.POINTER(_CRED)()
    if not _adv.CredReadW(PREFIX + name, 1, 0, ctypes.byref(p)): return None
    try:
        c = p.contents; return bytes(ctypes.string_at(c.CredentialBlob, c.CredentialBlobSize)).decode("utf-8")
    finally: _adv.CredFree(p)


def set(name, value):
    b = _backend(); value = str(value)
    if b == "testfile":
        try: d = json.loads(_tf().read_text())
        except (OSError, ValueError): d = {}
        d[name] = value; _tf().write_text(json.dumps(d)); os.chmod(_tf(), 0o600); return
    raw = value.encode("utf-8")
    if len(raw) > 2000: raise SecretError("segredo demasiado grande")
    buf = (ctypes.c_ubyte * len(raw)).from_buffer_copy(raw)
    c = _CRED(); c.Type = 1; c.TargetName = PREFIX + name; c.CredentialBlobSize = len(raw); c.CredentialBlob = ctypes.cast(buf, ctypes.POINTER(ctypes.c_ubyte))
    c.Persist = 2; c.UserName = "aurora"                      # CRED_PERSIST_LOCAL_MACHINE: survives reboots, bound to this Windows user
    if not _adv.CredWriteW(ctypes.byref(c), 0): raise SecretError("falha ao gravar no Credential Manager (erro %d)" % ctypes.get_last_error())


def delete(name):
    b = _backend()
    if b == "testfile":
        try: d = json.loads(_tf().read_text()); d.pop(name, None); _tf().write_text(json.dumps(d))
        except (OSError, ValueError): pass
        return
    _adv.CredDeleteW(PREFIX + name, 1, 0)


def ensure(name, nbytes=32):
    """Returns the secret, generating a random one (never shown, never logged) on first use."""
    v = get(name)
    if v: return v
    v = _s.token_urlsafe(nbytes); set(name, v); return v


def available():
    try: _backend(); return True
    except SecretError: return False
