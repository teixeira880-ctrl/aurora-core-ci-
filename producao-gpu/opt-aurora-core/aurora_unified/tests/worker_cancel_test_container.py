"""LABEL: kill mechanism REAL (Linux process tree); the 'work' is a SYNTHETIC sleep op (AUA_WORKER_TEST_OPS=1, second worker on :8012)."""
import httpx, os, subprocess, sys, time
HERE = os.path.dirname(os.path.abspath(__file__)); W = "http://127.0.0.1:8012/run"; H = {"X-Worker-Token": "tw"}
env = dict(os.environ, AUA_WORKER_TOKEN="tw", AUA_WORKER_PORT="8012", AUA_WORKER_TEST_OPS="1", AUA_WORKER_JOB_TIMEOUT="4", AUA_DATA="/tmp/aua_wt", AUA_RC_DIR=os.environ.get("AUA_RC_DIR", "/mnt/user-data/uploads/AuroraAPI/experimental/rc575"))
srv = subprocess.Popen([sys.executable, os.path.join(HERE, "..", "worker.py")], env=env); time.sleep(2)
res = []
def t(n, ok, i=""): res.append(bool(ok)); print(("PASS " if ok else "FAIL ") + n, i)
def sleepers(): return int(subprocess.run("pgrep -fc 'time.sleep\\(600\\)'", shell=True, capture_output=True, text=True).stdout.strip() or 0)
def jobs(): return httpx.post(W, json={"op": "status"}, headers=H).json()["result"]["jobs"]
try:
    # 1. client disconnects mid-job -> child + grandchild killed, worker free again
    try: httpx.post(W, json={"op": "_test.sleep", "params": {"seconds": 60}}, headers=H, timeout=1.5)
    except httpx.TimeoutException: pass
    time.sleep(1.5)
    t("disconnect kills job child AND grandchild", sleepers() == 0, sleepers())
    t("worker counts the cancellation", jobs()["cancelled"] == 1 and jobs()["pid"] is None, jobs())
    r = httpx.post(W, json={"op": "science.eval", "params": {"expression": "1/3+1/6"}}, headers=H, timeout=20)
    t("worker accepts new work right after cancel (lock released)", r.status_code in (200, 422), r.status_code)
    # 2. deadline -> 504 and tree killed
    r = httpx.post(W, json={"op": "_test.sleep", "params": {"seconds": 60}}, headers=H, timeout=20); time.sleep(0.5)
    t("job deadline -> 504 and tree killed", r.status_code == 504 and sleepers() == 0 and jobs()["timeouts"] == 1, (r.status_code, sleepers()))
    # 3. normal job through the isolated path still returns a result
    r = httpx.post(W, json={"op": "table.analyze", "params": {"data": "eCx5CjEsMg==", "operation": "sum", "column": "y"}}, headers=H, timeout=30)
    t("isolated op returns normally (table.analyze)", r.status_code in (200, 422), r.status_code)
finally:
    srv.terminate()
print(sum(res), "/", len(res)); sys.exit(0 if all(res) else 1)
