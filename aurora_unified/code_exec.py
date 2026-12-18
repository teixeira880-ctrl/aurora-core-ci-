"""Isolated Python execution for the product (mission priority 12). PREPARED, NOT VERIFIED; no gateway route and no chat wiring.

The isolation is not implemented here. This module validates the request, refuses unless a sandbox is configured AND passes a
functional probe, bounds the limits, and calls the sandbox's run(code, timeout=, mem_mb=).
- Linux: AUA_CODE_SANDBOX points at a sandbox module file. Today the only candidate is the benchmark grader's ops/bench/sandbox.py,
  which provides: an unprivileged uid, user/net/mount/pid namespaces, env -i, rlimits and a wall-clock kill.
  Its known limits: memory is capped per process (RLIMIT_AS), not per sandbox, because there is no cgroup v2; and every run shares
  one uid (65534), so the process cap is shared too. That is why the worker runs one execution at a time.
- WASI (Linux and Windows): AUA_CODE_SANDBOX points at ops/sandbox_wasi/sandbox_wasi.py. CPython compiled to WASI runs in
  wasmtime in a child process: no preopened directory, no socket API, empty environment, wasm memory/fuel/epoch limits and a
  hard kill. The canary checks a WASI backend must pass are fixed here (WASI_CHECKS), not by the backend.
- Windows (the Acer) without WASI: unavailable. Job Objects cap resources but isolate neither the filesystem nor the network, so
  nothing built on them alone is called isolated here. A real backend (WSL2, a Hyper-V sandbox, a separate Linux host) changes the
  installation and is an owner decision: see docs/universal/proposals/CODE_EXECUTION.md.

The probe runs a canary inside the sandbox and requires, from the canary's own view: the outside uid is not 0 (uid_map), no
network interface other than loopback, no outbound connection, and none of the protected paths visible. A sandbox that merely
starts is not enough.
"""
import importlib.util, json, os, sys, threading

MAX_CODE = 64 * 1024
MAX_TIMEOUT = 30
MAX_MEM_MB = 1024
_probe_lock = threading.Lock()
_probe = None                      # cached {"ok": bool, "reason": str, "checks": {...}}
_runner = None                     # injected for tests; otherwise loaded from AUA_CODE_SANDBOX


class CodeError(ValueError):
    pass


CANARY = r"""
import json, os, socket
c = {}
try:
    m = open("/proc/self/uid_map").read().split()
    c["outside_uid_not_root"] = len(m) >= 2 and m[1] != "0"
except OSError: c["outside_uid_not_root"] = False
try: c["only_loopback"] = [l.split(":")[0].strip() for l in open("/proc/net/dev").read().splitlines()[2:]] == ["lo"]
except OSError: c["only_loopback"] = False
try:
    socket.create_connection(("1.1.1.1", 53), timeout=2).close(); c["no_outbound"] = False
except Exception: c["no_outbound"] = True        # any failure means no connection (WASI has no getaddrinfo: AttributeError)
c["protected_paths_hidden"] = not any(os.path.exists(p) for p in PROTECTED)
import sys
c["wasi_guest"] = sys.platform == "wasi"
try: c["no_host_root"] = not os.listdir("/")
except OSError: c["no_host_root"] = True
print(json.dumps(c))
"""


def set_runner(fn):
    """Inject a runner (tests), or None to fall back to AUA_CODE_SANDBOX. Resets the probe cache."""
    global _runner, _probe
    _runner, _probe = fn, None


DEFAULT_CHECKS = ("outside_uid_not_root", "only_loopback", "no_outbound", "protected_paths_hidden")
WASI_CHECKS = ("wasi_guest", "no_host_root", "no_outbound", "protected_paths_hidden")


def _load_runner():
    if _runner is not None: return _runner
    path = os.environ.get("AUA_CODE_SANDBOX", "")
    if not path or not os.path.isfile(path): return None
    spec = importlib.util.spec_from_file_location("aua_code_sandbox", path)
    m = importlib.util.module_from_spec(spec); spec.loader.exec_module(m)
    if os.name == "nt" and getattr(m.run, "isolation", None) != "wasi": return None
    return m.run


def protected_paths():
    here = os.path.dirname(os.path.abspath(__file__))
    ps = [here, os.path.dirname(here)] + [os.environ[k] for k in ("AUA_DATA", "AUA_LOGS") if os.environ.get(k)]
    ps += [p for p in os.environ.get("AUA_CODE_PROTECTED", "").split(os.pathsep) if p]
    return sorted(set(ps))


def probe(force=False):
    global _probe
    with _probe_lock:
        if _probe is not None and not force: return _probe
        run = _load_runner()
        if run is None:
            _probe = {"ok": False, "checks": {}, "reason": "no isolated backend on Windows (configure the WASI sandbox)" if os.name == "nt"
                      else "no sandbox configured"}
            return _probe
        try:
            r = run("PROTECTED = %r\n%s" % (protected_paths(), CANARY), timeout=15, mem_mb=256)
            checks = json.loads(r["stdout"].strip().splitlines()[-1]) if r.get("status") == "ok" else {}
        except Exception as e:                          # a broken sandbox is unavailable, not a crash
            checks, r = {}, {"status": "error", "stderr": "%s: %s" % (type(e).__name__, e)}
        need = WASI_CHECKS if getattr(run, "isolation", None) == "wasi" else DEFAULT_CHECKS   # owned here, not by the backend
        ok = bool(checks) and all(checks.get(k) is True for k in need)
        _probe = {"ok": ok, "checks": checks, "isolation": getattr(run, "isolation", "linux-namespaces"),
                  "reason": "" if ok else ("canary failed: " + ",".join(k for k in need if checks.get(k) is not True) if checks
                                           else "canary did not run: %s" % str(r.get("stderr", ""))[-200:])}
        return _probe


def status():
    p = probe()
    return {"available": p["ok"], "reason": p["reason"], "max_timeout_s": MAX_TIMEOUT, "max_mem_mb": MAX_MEM_MB,
            "limits_note": "memory per process, not per sandbox; one shared sandbox uid; one execution at a time"}


def validate(code, timeout, mem_mb):
    if not isinstance(code, str) or not code.strip(): raise CodeError("code must be a non-empty string")
    if "\x00" in code: raise CodeError("code contains NUL")
    if len(code.encode("utf-8")) > MAX_CODE: raise CodeError("code larger than %d bytes" % MAX_CODE)
    try: timeout, mem_mb = float(timeout), int(mem_mb)
    except (TypeError, ValueError): raise CodeError("timeout and mem_mb must be numbers")
    if not (0 < timeout <= MAX_TIMEOUT): raise CodeError("timeout must be in (0, %d]" % MAX_TIMEOUT)
    if not (64 <= mem_mb <= MAX_MEM_MB): raise CodeError("mem_mb must be in [64, %d]" % MAX_MEM_MB)
    return code, timeout, mem_mb


def execute(code, timeout=10, mem_mb=512):
    code, timeout, mem_mb = validate(code, timeout, mem_mb)
    p = probe()
    if not p["ok"]: raise RuntimeError("code sandbox unavailable: " + p["reason"])
    r = _load_runner()(code, timeout=timeout, mem_mb=mem_mb)
    return {k: r.get(k) for k in ("status", "rc", "stdout", "stderr", "seconds")}
