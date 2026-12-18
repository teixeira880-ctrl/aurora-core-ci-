"""Verified backups of Aurora's data (keys, usage, config). Contains credentials (hashed admin password, key hashes): protected with Windows DPAPI
(current user) on Windows; on other systems the file is chmod 600 and the manifest says 'unprotected' (tests only). Never touches the model files."""
import hashlib, io, json, os, time, zipfile
from pathlib import Path
from . import procs

NT = os.name == "nt"
SENSITIVE = ("keys.json", "admin_auth.json", "ADMIN_SETUP_CODE.txt")
SKIP_DIRS = ("control",)           # runtime flags, never restored


def _dpapi(data, protect=True):
    import ctypes
    from ctypes import wintypes
    class BLOB(ctypes.Structure): _fields_ = [("cbData", wintypes.DWORD), ("pbData", ctypes.POINTER(ctypes.c_char))]
    buf = ctypes.create_string_buffer(data, len(data)); bi = BLOB(len(data), ctypes.cast(buf, ctypes.POINTER(ctypes.c_char))); bo = BLOB()
    f = ctypes.windll.crypt32.CryptProtectData if protect else ctypes.windll.crypt32.CryptUnprotectData
    if not (f(ctypes.byref(bi), None, None, None, None, 0, ctypes.byref(bo)) if protect else f(ctypes.byref(bi), None, None, None, None, 0, ctypes.byref(bo))): raise OSError("DPAPI falhou")
    try: return ctypes.string_at(bo.pbData, bo.cbData)
    finally: ctypes.windll.kernel32.LocalFree(bo.pbData)


class Backups:
    def __init__(self, m):
        self.m = m; self.dir = m.ROOT / "backups" / "control"; self.dir.mkdir(parents=True, exist_ok=True)

    def _files(self):
        out = []
        for p in sorted(self.m.DATA.rglob("*")):
            if p.is_file() and not any(part in SKIP_DIRS for part in p.relative_to(self.m.DATA).parts) and p.name not in ("gateway.json", "supervisor_state.json"):
                out.append(p)
        return out

    def create(self, label="manual", by="dashboard"):
        ts = time.strftime("%Y%m%d-%H%M%S"); base = "aurora-%s-%s" % (ts, "".join(c for c in label if c.isalnum() or c in "-_")[:20] or "manual"); n = 0
        while (self.dir / (base + (".zip.dpapi" if NT else ".zip"))).exists(): n += 1; base = "%s-%d" % (base.rsplit("-", 1)[0] if n > 1 else base, n)
        man = {"created": ts, "label": label, "files": {}, "protected": "dpapi" if NT else "none"}; bio = io.BytesIO()
        with zipfile.ZipFile(bio, "w", zipfile.ZIP_DEFLATED) as z:
            for p in self._files():
                rel = p.relative_to(self.m.DATA).as_posix(); b = p.read_bytes(); man["files"][rel] = {"sha256": hashlib.sha256(b).hexdigest(), "bytes": len(b), "sensitive": p.name in SENSITIVE}; z.writestr("data/" + rel, b)
            z.writestr("MANIFEST.json", json.dumps(man, indent=1))
        raw = bio.getvalue(); path = self.dir / (base + (".zip.dpapi" if NT else ".zip")); path.write_bytes(_dpapi(raw) if NT else raw)
        if not NT:
            try: os.chmod(path, 0o600)
            except OSError: pass
        self.m.log("backup_create", "", True, path.name, by); return self.info(path)

    def _open(self, path):
        raw = Path(path).read_bytes()
        if str(path).endswith(".dpapi"):
            if not NT: raise ValueError("backup protegido com DPAPI só pode ser aberto no Windows pelo mesmo utilizador")
            raw = _dpapi(raw, False)
        return zipfile.ZipFile(io.BytesIO(raw))

    def verify(self, name):
        p = self._path(name)
        try:
            with self._open(p) as z:
                man = json.loads(z.read("MANIFEST.json")); bad = []
                for rel, i in man["files"].items():
                    if hashlib.sha256(z.read("data/" + rel)).hexdigest() != i["sha256"]: bad.append(rel)
                return {"ok": not bad, "files": len(man["files"]), "corrupt": bad, "protected": man["protected"]}
        except Exception as e: return {"ok": False, "error": str(e)[:160]}

    def _path(self, name):
        p = (self.dir / Path(name).name)
        if not p.is_file(): raise ValueError("backup inexistente")
        return p

    def info(self, p):
        st = p.stat(); return {"name": p.name, "bytes": st.st_size, "created": time.strftime("%Y-%m-%d %H:%M:%S", time.localtime(st.st_mtime)), "protected": p.name.endswith(".dpapi")}

    def list(self): return [self.info(p) for p in sorted(self.dir.glob("aurora-*"), reverse=True)]

    def restore(self, name, by="dashboard"):
        p = self._path(name); v = self.verify(name)
        if not v["ok"]: raise ValueError("backup inválido: %s" % (v.get("error") or v.get("corrupt")))
        if self.m.st["gateway"]["state"] not in ("OFFLINE", "ERROR") or self.m.st["core"]["state"] not in ("OFFLINE", "ERROR"):
            raise ValueError("pare a Aurora antes de restaurar (core e gateway têm de estar desligados)")
        pre = self.create("pre-restore", by)
        with self._open(p) as z:
            for rel in json.loads(z.read("MANIFEST.json"))["files"]:
                dest = (self.m.DATA / rel).resolve()
                if self.m.DATA.resolve() not in dest.parents: raise ValueError("caminho inseguro no backup")
                dest.parent.mkdir(parents=True, exist_ok=True); data = z.read("data/" + rel)
                if rel == "revoked.json":            # tombstones are append-only: a restore may ADD revocations, never remove them (a rollback must not reactivate revoked keys)
                    try: cur = {t["id"]: t for t in json.loads(dest.read_text(encoding="utf-8")).get("revoked", [])}
                    except (OSError, ValueError, AttributeError): cur = {}
                    for t in json.loads(data).get("revoked", []): cur.setdefault(t["id"], t)
                    data = json.dumps({"revoked": list(cur.values())}, indent=1).encode()
                dest.write_bytes(data)
        self.m.log("backup_restore", "", True, "%s (cópia prévia: %s)" % (p.name, pre["name"]), by); return {"restored": p.name, "pre_restore": pre["name"]}

    def export_config(self):
        """Non-confidential configuration only: supervisor settings, ports, modes. No keys, no hashes, no secrets."""
        c = json.loads(json.dumps(self.m.cfg)); c["tunnel"].pop("named_token", None); return {"exported": time.strftime("%Y-%m-%d %H:%M:%S"), "config": c, "channel": "stable"}

    def prune(self):
        keep = int(self.m.cfg["backups"]["keep"]); auto = [p for p in sorted(self.dir.glob("aurora-*-auto*"))]
        for p in auto[:-keep] if keep > 0 else []:
            try: p.unlink()
            except OSError: pass

    async def auto_loop(self):
        import asyncio
        while True:
            await asyncio.sleep(600)
            try:
                b = self.m.cfg["backups"]
                if not b["auto"]: continue
                last = max([p.stat().st_mtime for p in self.dir.glob("aurora-*-auto*")] or [0])
                if time.time() - last > b["interval_h"] * 3600: self.create("auto", "supervisor"); self.prune()
            except Exception as e: self.m.log("backup_auto_error", "", False, repr(e)[:150])
