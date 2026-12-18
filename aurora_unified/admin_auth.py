"""Administrative password for the dashboard — credential #1 of three independent ones:
 (1) admin password (this file, hash only)  (2) internal component credentials (core key / worker token)  (3) client API keys (keys.json).
First-run / recovery: a one-time SETUP CODE is written to data/ADMIN_SETUP_CODE.txt (readable only by whoever can read the local files of this
computer). The dashboard accepts it only from localhost. No default password exists. Nothing secret is ever logged."""
import hashlib, hmac, json, os, secrets, sys, time
from pathlib import Path
import aua_defs

DATA = aua_defs.DATA
AUTH = DATA / "admin_auth.json"
CODE = DATA / "ADMIN_SETUP_CODE.txt"
MIN_LEN = 12
_ALPHA = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"


def _hash(pw, salt, algo="scrypt"):
    pw = pw.encode("utf-8")
    if algo == "scrypt": return hashlib.scrypt(pw, salt=salt, n=2 ** 14, r=8, p=1, dklen=32)
    return hashlib.pbkdf2_hmac("sha256", pw, salt, 600_000, 32)


def _algo(): return "scrypt" if hasattr(hashlib, "scrypt") else "pbkdf2"


def _write(path, text):
    DATA.mkdir(parents=True, exist_ok=True); tmp = path.with_suffix(path.suffix + ".tmp"); tmp.write_text(text, encoding="utf-8")
    try: os.chmod(tmp, 0o600)
    except OSError: pass
    os.replace(tmp, path)


def configured():
    try: return bool(json.loads(AUTH.read_text(encoding="utf-8")).get("hash"))
    except (OSError, ValueError): return False


def check_policy(pw):
    pw = str(pw or "")
    if len(pw) < MIN_LEN: return "a palavra-passe deve ter pelo menos %d caracteres" % MIN_LEN
    if len(pw) > 256: return "palavra-passe demasiado longa"
    if len(set(pw)) < 5: return "palavra-passe demasiado repetitiva"
    return None


def set_password(pw):
    err = check_policy(pw)
    if err: raise ValueError(err)
    salt = secrets.token_bytes(16); a = _algo()
    _write(AUTH, json.dumps({"algo": a, "salt": salt.hex(), "hash": _hash(pw, salt, a).hex(), "updated": int(time.time()), "version": 1}))


def verify(pw):
    try: d = json.loads(AUTH.read_text(encoding="utf-8")); salt = bytes.fromhex(d["salt"]); want = bytes.fromhex(d["hash"])
    except (OSError, ValueError, KeyError): return False
    try: got = _hash(str(pw or ""), salt, d.get("algo", "scrypt"))
    except (ValueError, AttributeError): return False
    return hmac.compare_digest(got, want)


def new_setup_code():
    c = "".join(secrets.choice(_ALPHA) for _ in range(12)); c = "-".join((c[:4], c[4:8], c[8:]))
    _write(CODE, "Código de configuração da palavra-passe administrativa da Aurora (uso único).\n"
                 "Introduza-o em http://127.0.0.1:8000 -> Definir palavra-passe. Apague este ficheiro depois de usar.\n%s\n" % c)
    return c


def ensure_setup_code():
    """Called at core start: while no password exists, a code must be available locally."""
    if not configured() and not CODE.exists(): new_setup_code()


def check_code(given):
    try: lines = [l.strip() for l in CODE.read_text(encoding="utf-8").splitlines() if l.strip()]
    except OSError: return False
    return bool(lines) and hmac.compare_digest(str(given or "").strip().upper().encode(), lines[-1].upper().encode())


def consume_code():
    try: CODE.unlink()
    except OSError: pass


def setup_with_code(code, pw):
    if not check_code(code): return False
    set_password(pw); consume_code(); return True


def reset():
    """Local recovery (needs access to this computer): does NOT delete the current password; issues a new one-time code that can replace it."""
    new_setup_code(); return str(CODE)


def main(a):
    cmd = a[0] if a else "status"
    if cmd == "status": print(json.dumps({"password_configured": configured(), "setup_code_file_present": CODE.exists(), "setup_code_file": str(CODE)}, indent=2)); return 0
    if cmd == "reset":
        p = reset(); print("Novo código de configuração gravado em:\n  %s\nAbra http://127.0.0.1:8000 e escolha «Definir palavra-passe». A palavra-passe atual mantém-se válida até lá." % p); return 0
    print("uso: control.py admin status|reset"); return 2
