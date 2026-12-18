"""Target of the desktop shortcut «AURORA» and of the logon task: makes sure supervisor + tray are running (idempotent), then optionally opens the dashboard.
Starting the supervisor does NOT start the Aurora engines unless the startup mode says so (manual/auto/server)."""
import os, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(os.environ.get("AUA_ROOT") or Path(__file__).resolve().parent.parent); PORT = int(os.environ.get("AUA_SV_PORT", "8090")); NT = os.name == "nt"


def healthy():
    try:
        with urllib.request.urlopen("http://127.0.0.1:%d/health" % PORT, timeout=2) as r: return r.status == 200
    except Exception: return False


def pyw():
    if not NT: return sys.executable
    for c in (ROOT / ".venv" / "Scripts" / "pythonw.exe", Path(sys.executable).with_name("pythonw.exe")):
        if c.exists(): return str(c)
    return sys.executable


def detached(args):
    kw = {"creationflags": 0x08000000 | 0x00000008 | 0x00000200} if NT else {"start_new_session": True}
    (ROOT / "aurora_unified" / "logs").mkdir(parents=True, exist_ok=True)
    return subprocess.Popen([pyw(), *args], cwd=str(ROOT), stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL, **kw)


def ensure(open_browser=False, tray=True):
    started = False
    if not healthy():
        detached(["-m", "supervisor.service"]); started = True
        for _ in range(60):
            if healthy(): break
            time.sleep(0.5)
    if tray and NT: detached(["-m", "supervisor.tray"])                    # tray has its own single-instance mutex
    if open_browser and healthy():
        try: os.startfile("http://127.0.0.1:%d" % PORT) if NT else None
        except OSError: pass
    return {"supervisor": healthy(), "started": started}


if __name__ == "__main__":
    a = sys.argv[1:]; r = ensure(open_browser="--open" in a, tray="--no-tray" not in a); sys.exit(0 if r["supervisor"] else 1)
