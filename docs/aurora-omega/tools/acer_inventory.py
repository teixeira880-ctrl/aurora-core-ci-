"""READ-ONLY inventory of an Aurora installation (written for the Acer; runs on Windows or Linux). Standard library only.

    python acer_inventory.py [--root C:\\AuroraAPI] [--no-network] > inventory.json

What it does: reads hardware, OS, Python interpreters and their package lists, NVIDIA GPUs/VRAM (nvidia-smi query),
Ollama models (GET /api/tags on loopback), listening loopback ports, and the NAMES, sizes and SHA-256 of files under the
Aurora root (code and configuration), plus current CPU/RAM use.

What it never does: write, delete, install, start, stop or restart anything; read the CONTENT of secret-bearing files
(.env, *key*, *secret*, *token*, credential stores, data/ and logs/ directories); print environment variable values.
Every external command is a fixed, read-only query with a timeout. Output goes to stdout only; review it before sharing.
"""
import argparse, ctypes, hashlib, json, os, platform, re, shutil, socket, subprocess, sys, time, urllib.request
from pathlib import Path

SECRET = re.compile(r"(?i)(^\.env|key|secret|token|credential|password|passwd|\.pem$|\.pfx$|\.p12$)")
SKIP_DIRS = {".git", "__pycache__", "data", "logs", "backups", "node_modules", "models", ".venv", ".venv-vision", "dev"}
CODE_EXT = {".py", ".ps1", ".json", ".toml", ".cfg", ".ini", ".yml", ".yaml", ".txt", ".md", ".csproj", ".html", ".js", ".bat"}


def sh(cmd, timeout=20):
    """Fixed read-only query; returns stdout or None."""
    exe = shutil.which(cmd[0])
    if not exe: return None
    try: return subprocess.run([exe, *cmd[1:]], capture_output=True, text=True, timeout=timeout, stdin=subprocess.DEVNULL).stdout
    except (OSError, subprocess.SubprocessError): return None


def memory():
    if os.name == "nt":
        class MS(ctypes.Structure):
            _fields_ = [("dwLength", ctypes.c_ulong), ("dwMemoryLoad", ctypes.c_ulong), ("ullTotalPhys", ctypes.c_ulonglong),
                        ("ullAvailPhys", ctypes.c_ulonglong), ("ullTotalPageFile", ctypes.c_ulonglong), ("ullAvailPageFile", ctypes.c_ulonglong),
                        ("ullTotalVirtual", ctypes.c_ulonglong), ("ullAvailVirtual", ctypes.c_ulonglong), ("ullAvailExtendedVirtual", ctypes.c_ulonglong)]
        m = MS(); m.dwLength = ctypes.sizeof(MS)
        if ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(m)):
            return {"total_mb": m.ullTotalPhys // 2**20, "available_mb": m.ullAvailPhys // 2**20, "load_percent": m.dwMemoryLoad}
        return None
    try:
        info = dict(l.split(":", 1) for l in Path("/proc/meminfo").read_text().splitlines() if ":" in l)
        kb = lambda k: int(info[k].split()[0])
        return {"total_mb": kb("MemTotal") // 1024, "available_mb": kb("MemAvailable") // 1024}
    except (OSError, KeyError, ValueError): return None


def cpu():
    out = {"logical_cpus": os.cpu_count(), "machine": platform.machine(), "processor": platform.processor()}
    if os.name != "nt":
        try:
            t = Path("/proc/cpuinfo").read_text(); m = re.search(r"model name\s*:\s*(.+)", t)
            if m: out["model"] = m.group(1).strip()
            out["load_avg"] = os.getloadavg()
        except OSError: pass
    return out


def gpus():
    q = sh(["nvidia-smi", "--query-gpu=index,name,memory.total,memory.used,driver_version,utilization.gpu", "--format=csv,noheader,nounits"])
    if q is None: return {"nvidia_smi": "not found"}
    rows = []
    for line in q.strip().splitlines():
        p = [x.strip() for x in line.split(",")]
        if len(p) == 6: rows.append(dict(zip(("index", "name", "vram_total_mb", "vram_used_mb", "driver", "util_percent"), p)))
    return {"nvidia_smi": "found", "gpus": rows, "source": "nvidia-smi (measured on this machine)"}


def pythons(root):
    found = {}
    cands = [sys.executable]
    if os.name == "nt":
        lst = sh(["py", "-0p"]) or ""
        cands += [l.split()[-1] for l in lst.splitlines() if l.strip().endswith(".exe")]
    for v in (".venv", ".venv-vision"):
        for sub in ("Scripts/python.exe", "bin/python"):
            p = Path(root) / v / sub
            if p.exists(): cands.append(str(p))
    for exe in dict.fromkeys(cands):
        try:
            ver = subprocess.run([exe, "-V"], capture_output=True, text=True, timeout=10).stdout.strip()
            pk = subprocess.run([exe, "-m", "pip", "list", "--format=json", "--disable-pip-version-check"], capture_output=True, text=True, timeout=60).stdout
            found[exe] = {"version": ver, "packages": {d["name"]: d["version"] for d in json.loads(pk or "[]")}}
        except (OSError, subprocess.SubprocessError, ValueError) as e:
            found[exe] = {"error": type(e).__name__}
    return found


def ollama(no_net):
    if no_net: return {"skipped": "--no-network"}
    try:
        with urllib.request.urlopen("http://127.0.0.1:11434/api/tags", timeout=5) as r: d = json.loads(r.read())
        return {"models": [{"name": m.get("name"), "size_mb": (m.get("size") or 0) // 2**20, "digest": m.get("digest"),
                            "details": m.get("details")} for m in d.get("models", [])]}
    except Exception as e: return {"reachable": False, "error": type(e).__name__}


def ports():
    out = {}
    for p in (8000, 8001, 8002, 8090, 8100, 8101, 8102, 11434, 11435):
        s = socket.socket(); s.settimeout(0.3)
        try: out[p] = s.connect_ex(("127.0.0.1", p)) == 0
        finally: s.close()
    return out


def tree(root):
    root = Path(root); files = []
    if not root.is_dir(): return {"root": str(root), "exists": False}
    for dp, dns, fns in os.walk(root):
        dns[:] = [d for d in dns if d not in SKIP_DIRS and not d.startswith(".venv")]
        for fn in fns:
            p = Path(dp) / fn; rel = str(p.relative_to(root)).replace("\\", "/")
            entry = {"path": rel, "bytes": p.stat().st_size}
            if SECRET.search(fn): entry["content"] = "not read (secret-bearing name)"
            elif p.suffix.lower() in CODE_EXT and entry["bytes"] < 5 * 2**20:
                entry["sha256"] = hashlib.sha256(p.read_bytes()).hexdigest()
            files.append(entry)
    present = {d: (root / d).exists() for d in sorted(SKIP_DIRS)}
    ver = (root / "VERSION").read_text().strip() if (root / "VERSION").is_file() else None
    return {"root": str(root), "exists": True, "VERSION": ver, "files": len(files), "entries": files, "excluded_dirs_present": present}


def main():
    ap = argparse.ArgumentParser(); ap.add_argument("--root", default="C:\\AuroraAPI" if os.name == "nt" else os.getcwd())
    ap.add_argument("--no-network", action="store_true"); a = ap.parse_args()
    t0 = time.time()
    rep = {"tool": "acer_inventory 1.0 (read-only)", "utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
           "os": {"system": platform.system(), "release": platform.release(), "version": platform.version()},
           "hostname_sha256": hashlib.sha256(socket.gethostname().encode()).hexdigest()[:16],
           "cpu": cpu(), "memory": memory(), "gpu": gpus(),
           "disk": dict(zip(("total_gb", "used_gb", "free_gb"), (x // 2**30 for x in shutil.disk_usage(a.root if Path(a.root).exists() else "."))))
           , "tools": {k: bool(shutil.which(k)) for k in ("ollama", "tesseract", "dotnet", "git", "cloudflared", "nvidia-smi")},
           "pythons": pythons(a.root), "ollama": ollama(a.no_network), "loopback_ports_open": ports(), "aurora_tree": tree(a.root),
           "env_names_aurora": sorted(k for k in os.environ if k.startswith(("AUA_", "AURORA_")))}
    rep["seconds"] = round(time.time() - t0, 2)
    json.dump(rep, sys.stdout, indent=1, default=str)


if __name__ == "__main__":
    main()
