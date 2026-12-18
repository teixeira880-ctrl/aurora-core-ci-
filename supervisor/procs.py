"""Process helpers: ownership by (pid, create_time, command-line marker), loopback checks, hidden/detached spawn, graceful tree termination."""
import json, os, subprocess, time
from pathlib import Path
import psutil

NT = os.name == "nt"
LOOP = ("127.0.0.1", "::1")


def listeners(port):
    out = []
    try:
        for c in psutil.net_connections(kind="tcp"):
            if c.status == "LISTEN" and c.laddr and c.laddr.port == port: out.append({"addr": c.laddr.ip, "pid": c.pid})
    except (psutil.AccessDenied, OSError): pass
    return out


def proc_of(rec):
    """The psutil.Process for a registry record only if it is still the SAME process (pid reuse safe)."""
    if not rec or not rec.get("pid"): return None
    try:
        p = psutil.Process(rec["pid"])
        if abs(p.create_time() - rec.get("created", 0)) > 2: return None
        if rec.get("marker") and rec["marker"].lower() not in " ".join(p.cmdline()).lower().replace("\\", "/"): return None
        return p if p.is_running() and p.status() != psutil.STATUS_ZOMBIE else None
    except psutil.Error: return None


def describe(pid):
    try:
        p = psutil.Process(pid); return {"pid": pid, "name": p.name(), "cmd": " ".join(p.cmdline())[:300], "created": p.create_time()}
    except psutil.Error: return {"pid": pid, "name": "?", "cmd": "", "created": 0}


def rotate(log, keep=3, limit=5_000_000):
    try:
        if log.exists() and log.stat().st_size > limit:
            for i in range(keep, 0, -1):
                a, b = log.with_suffix(log.suffix + ".%d" % (i - 1)) if i > 1 else log, log.with_suffix(log.suffix + ".%d" % i)
                if a.exists(): os.replace(a, b)
    except OSError: pass


HANDLES = {}                 # pid -> Popen, kept so that we can report HOW a process we started ended (exit code) instead of just "gone"


def exit_code(pid):
    h = HANDLES.get(pid) if pid else None
    return None if h is None else h.poll()


def spawn(cmd, env, cwd, log, marker):
    """Detached + no window: the process survives the supervisor and any terminal; it is re-adopted by (pid, create_time) after a supervisor restart."""
    log = Path(log); log.parent.mkdir(parents=True, exist_ok=True); rotate(log)
    kw = {"creationflags": 0x08000000 | 0x00000008 | 0x00000200} if NT else {"start_new_session": True}   # NO_WINDOW | DETACHED | NEW_PROCESS_GROUP
    f = open(log, "ab")
    p = subprocess.Popen([str(c) for c in cmd], cwd=str(cwd), env=env, stdout=f, stderr=subprocess.STDOUT, stdin=subprocess.DEVNULL, **kw)
    f.close(); HANDLES[p.pid] = p; time.sleep(0.2)
    try: created = psutil.Process(p.pid).create_time()
    except psutil.Error: created = time.time()
    return {"pid": p.pid, "created": created, "marker": marker, "cmd": [Path(str(cmd[0])).name] + [str(c) for c in cmd[1:]][:6], "started": int(time.time())}


def terminate(p, grace=12):
    """Stop the process and its children: polite first, forceful after `grace` seconds."""
    try: procs = [p] + p.children(recursive=True)
    except psutil.Error: procs = [p]
    for x in procs:
        try: x.terminate()
        except psutil.Error: pass
    gone, alive = psutil.wait_procs(procs, timeout=grace)
    for x in alive:
        try: x.kill()
        except psutil.Error: pass
    psutil.wait_procs(alive, timeout=5)
    return not any(x.is_running() for x in procs if x.pid)


def read_json(p, default):
    try: return json.loads(Path(p).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError): return default


def write_json(p, obj):
    p = Path(p); p.parent.mkdir(parents=True, exist_ok=True); tmp = p.with_suffix(p.suffix + ".tmp")
    tmp.write_text(json.dumps(obj, indent=2, ensure_ascii=False), encoding="utf-8"); os.replace(tmp, p)
