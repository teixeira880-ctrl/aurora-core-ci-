"""Disposable integration stack for the legacy container tests (admin_keys_test, admin_persist_test, parity_test,
phase2_test). Loopback only, throwaway data under /tmp (the paths those tests hard-code), SIMULATED Ollama on 11434.
Never touches a real installation. The tests themselves are NOT modified.

  python -B integration_stack.py up   --data /tmp/adm_d --logs /tmp/adm_l [--fresh] [--stub v1|v2]
  python -B integration_stack.py down
  python -B integration_stack.py key  --data /tmp/aua_d --logs /tmp/aua_l --out /tmp/aua_key [--scopes a,b]
"""
import argparse, json, os, shutil, signal, subprocess, sys, time, urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parents[4]; AU = ROOT / "aurora_unified"
PIDS = Path("/tmp/aua_integration_stack.pids")
CORE_KEY = "testcorekey"            # the legacy tests hard-code this core key; it exists only in this throwaway stack
WORKER_TOKEN = "integration-worker-token-not-secret-0000000000"


def env_for(data, logs):
    e = {k: v for k, v in os.environ.items() if not k.startswith(("AUA_", "AURORA_"))}
    e.update(AUA_ROOT=str(ROOT), AUA_DATA=data, AUA_LOGS=logs, AURORA_API_KEY=CORE_KEY, AUA_CORE_KEY=CORE_KEY,
             AUA_WORKER_TOKEN=WORKER_TOKEN, AUA_CORE_URL="http://127.0.0.1:8000", AUA_WORKER_URL="http://127.0.0.1:8002",
             AUA_GATEWAY_PORT="8001", AUA_WORKER_PORT="8002", PYTHONDONTWRITEBYTECODE="1")
    return e


def wait(url, t=40):
    end = time.time() + t
    while time.time() < end:
        try: urllib.request.urlopen(url, timeout=1); return True
        except urllib.error.HTTPError: return True
        except OSError: time.sleep(0.2)
    return False


def _port_busy(port):
    import socket
    s = socket.socket()
    try: return s.connect_ex(("127.0.0.1", port)) == 0
    finally: s.close()


def up(a):
    busy = [p for p in (11434, 8000, 8001, 8002) if _port_busy(p)]
    if busy:                                   # a stale process would answer the health checks and silently replace ours
        print(json.dumps({"up": False, "error": "ports already in use", "ports": busy})); return False
    if a.fresh:
        for d in (a.data, a.logs): shutil.rmtree(d, ignore_errors=True)
    for d in (a.data, a.logs): os.makedirs(d, exist_ok=True)
    e = env_for(a.data, a.logs)
    stub = (Path(__file__).resolve().parent / "stub_ollama_v2_SIMULATED.py") if a.stub == "v2" else (AU / "tests" / "stub_ollama_SIMULATED.py")
    cmds = [("ollama-SIMULATED", [sys.executable, "-B", str(stub)], ROOT),
            ("core", [sys.executable, "-B", "-m", "uvicorn", "server.main:app", "--host", "127.0.0.1", "--port", "8000", "--log-level", "warning"], ROOT),
            ("worker", [sys.executable, "-B", str(AU / "worker.py")], AU),
            ("gateway", [sys.executable, "-B", str(AU / "run_gateway.py")], AU)]
    pids = []
    for name, cmd, cwd in cmds:
        p = subprocess.Popen(cmd, cwd=str(cwd), env=e, stdout=open(os.path.join(a.logs, name + ".out"), "ab"), stderr=subprocess.STDOUT, start_new_session=True)
        pids.append(p.pid)
    PIDS.write_text(json.dumps(pids))
    ok = {n: wait(u) for n, u in (("ollama", "http://127.0.0.1:11434/api/tags"), ("core", "http://127.0.0.1:8000/health"),
                                  ("worker", "http://127.0.0.1:8002/health"), ("gateway", "http://127.0.0.1:8001/health"))}
    print(json.dumps({"up": ok, "pids": pids}))
    return all(ok.values())


def down(_a=None):
    if not PIDS.exists(): return
    for pid in json.loads(PIDS.read_text()):
        try: os.killpg(pid, signal.SIGTERM)
        except OSError: pass
    time.sleep(1.5)
    for pid in json.loads(PIDS.read_text()):
        try: os.killpg(pid, signal.SIGKILL)
        except OSError: pass
    PIDS.unlink()


def key(a):
    code = ("import sys,json; sys.path.insert(0,%r); import keystore, aua_defs; "
            "s=sys.argv[1].split(',') if sys.argv[1] else list(aua_defs.SCOPES); "
            "print(keystore.create(sys.argv[2], scopes=s, rate_chat=10000, max_conc=16)[0])") % str(AU)
    tok = subprocess.check_output([sys.executable, "-B", "-c", code, a.scopes or "", a.label], env=env_for(a.data, a.logs), cwd=str(AU), text=True).strip()
    Path(a.out).write_text(tok); os.chmod(a.out, 0o600)


if __name__ == "__main__":
    ap = argparse.ArgumentParser(); ap.add_argument("cmd", choices=["up", "down", "key"])
    ap.add_argument("--data"); ap.add_argument("--logs"); ap.add_argument("--fresh", action="store_true")
    ap.add_argument("--stub", choices=["v1", "v2"], default="v1", help="v2 = original stub + the F02 value/unit schema")
    ap.add_argument("--out"); ap.add_argument("--scopes", default=""); ap.add_argument("--label", default="integration")
    a = ap.parse_args()
    r = {"up": up, "down": down, "key": key}[a.cmd](a)
    sys.exit(0 if r in (None, True) else 1)
