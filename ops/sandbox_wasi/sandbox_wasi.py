"""WASI code sandbox for code_exec (AUA_CODE_SANDBOX=<this file>). Works on Linux and Windows. Off unless configured.

Isolation model: CPython compiled to WASI (python.wasm, sha256-pinned) runs inside wasmtime in a CHILD process.
- no filesystem: no directory is preopened, so the guest sees no host path;
- no network: WASI preview1 has no socket API, the guest cannot open connections;
- empty environment and argv; stdin closed;
- limits: wasm linear memory (store limits, mem_mb), fuel (instruction budget), epoch deadline, output cap;
- hard kill: the parent kills the child process at the wall-clock timeout (covers host calls such as sleep, where fuel
  and epochs do not advance).
Runtime files (wasmtime wheel contents + python.wasm) live in AUA_WASI_RUNTIME (default: ./.runtime next to this file),
installed by setup_wasi_runtime.sh/.ps1; they are never committed.
"""
import hashlib, json, os, subprocess, sys, time

PYTHON_WASM_SHA256 = "e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763"
WASMTIME_VERSION = "51.0.0"
OUTPUT_LIMIT = 64 * 1024
FUEL_PER_SECOND = 400_000_000
HERE = os.path.dirname(os.path.abspath(__file__))
ISOLATION = "wasi"
REQUIRED_CHECKS = ("wasi_guest", "no_outbound", "protected_paths_hidden", "no_host_root")   # informative; code_exec owns the list


def runtime_dir():
    return os.environ.get("AUA_WASI_RUNTIME") or os.path.join(HERE, ".runtime")


def run(code, timeout=10, mem_mb=512):
    t0 = time.monotonic()
    rt = runtime_dir()
    env = {"AUA_WASI_RUNTIME": rt, "PYTHONIOENCODING": "utf-8"}
    if os.name == "nt":
        env.update({k: os.environ[k] for k in ("SYSTEMROOT", "SystemRoot", "TEMP", "TMP") if k in os.environ})
    req = json.dumps({"code": code, "mem_mb": int(mem_mb), "fuel": int(FUEL_PER_SECOND * float(timeout)), "timeout": float(timeout)})
    p = subprocess.Popen([sys.executable, "-I", "-S", os.path.abspath(__file__), "--child"], stdin=subprocess.PIPE,
                         stdout=subprocess.PIPE, stderr=subprocess.PIPE, env=env, cwd=rt if os.path.isdir(rt) else None)
    try:
        out, err = p.communicate(req.encode(), timeout=float(timeout) + 5)   # + startup (module compile is cached by the OS page cache only)
    except subprocess.TimeoutExpired:
        p.kill(); p.communicate()
        return {"status": "timeout", "rc": None, "stdout": "", "stderr": "", "seconds": round(time.monotonic() - t0, 2)}
    try: r = json.loads(out.decode("utf-8", "replace").strip().splitlines()[-1])
    except (ValueError, IndexError):
        return {"status": "error", "rc": p.returncode, "stdout": "", "stderr": err.decode("utf-8", "replace")[-OUTPUT_LIMIT:],
                "seconds": round(time.monotonic() - t0, 2)}
    r["seconds"] = round(time.monotonic() - t0, 2)
    return r


run.required_checks = REQUIRED_CHECKS
run.isolation = ISOLATION


def _child():
    import threading
    req = json.loads(sys.stdin.read())
    rt = os.environ["AUA_WASI_RUNTIME"]
    sys.path.insert(0, rt)
    import wasmtime
    if getattr(wasmtime, "__version__", WASMTIME_VERSION) != WASMTIME_VERSION:
        raise SystemExit("unexpected wasmtime version")
    wasm = open(os.path.join(rt, "python.wasm"), "rb").read()
    if hashlib.sha256(wasm).hexdigest() != PYTHON_WASM_SHA256: raise SystemExit("unexpected python.wasm")
    cfg = wasmtime.Config(); cfg.consume_fuel = True; cfg.epoch_interruption = True
    eng = wasmtime.Engine(cfg)
    mod = wasmtime.Module(eng, wasm)
    st = wasmtime.Store(eng)
    st.set_fuel(req["fuel"])
    st.set_limits(memory_size=req["mem_mb"] * 1024 * 1024, instances=1, memories=1, tables=4)
    st.set_epoch_deadline(1)
    threading.Timer(req["timeout"], eng.increment_epoch).start()
    w = wasmtime.WasiConfig()
    w.argv = ["python", "-I", "-S", "-B", "-c", req["code"]]
    buf = {"stdout": bytearray(), "stderr": bytearray()}
    def cap(k, data):
        room = OUTPUT_LIMIT - len(buf[k])
        if room > 0: buf[k].extend(data[:room])
        return len(data)
    w.stdout_custom = lambda d: cap("stdout", d)
    w.stderr_custom = lambda d: cap("stderr", d)
    st.set_wasi(w)
    lk = wasmtime.Linker(eng); lk.define_wasi()
    status, rc = "ok", 0
    try: lk.instantiate(st, mod).exports(st)["_start"](st)
    except wasmtime.ExitTrap as e: rc = e.code; status = "ok" if rc == 0 else "error"
    except wasmtime.Trap as e:
        name = e.trap_code.name if e.trap_code is not None else "HOST"
        status = "timeout" if name in ("OUT_OF_FUEL", "INTERRUPT") else "error"; rc = None
        buf["stderr"].extend(("\n[trap %s]" % name).encode())
    except wasmtime.WasmtimeError as e:
        status, rc = "error", None; buf["stderr"].extend(("\n[wasmtime %s]" % str(e)[:200]).encode())
    print(json.dumps({"status": status, "rc": rc, **{k: v.decode("utf-8", "replace") for k, v in buf.items()}}))
    sys.stdout.flush(); os._exit(0)


if __name__ == "__main__" and sys.argv[1:] == ["--child"]:
    _child()
