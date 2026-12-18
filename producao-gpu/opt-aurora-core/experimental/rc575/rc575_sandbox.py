from functools import lru_cache
import hashlib
from pathlib import Path
import sys
from threading import Lock

RUNTIME = Path(__file__).resolve().parent / ".runtime"
PYTHON_DIGEST = "e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763"
OUTPUT_LIMIT = 16384
RUNTIME_LOCK = Lock()


@lru_cache(maxsize=1)
def _load_runtime():
    sys.path.insert(0, str(RUNTIME))
    try:
        import wasmtime
    finally:
        sys.path.pop(0)
    binary = (RUNTIME / "python.wasm").read_bytes()
    if hashlib.sha256(binary).hexdigest() != PYTHON_DIGEST:
        raise ValueError("Unexpected Python WASI runtime")
    config = wasmtime.Config()
    config.consume_fuel = True
    engine = wasmtime.Engine(config)
    module = wasmtime.Module(engine, binary)
    return wasmtime, engine, module


def run_guest(source):
    if not isinstance(source, str) or len(source.encode()) > 32768 or "\0" in source:
        raise ValueError("Invalid source size or content")
    with RUNTIME_LOCK:
        wasmtime, engine, module = _load_runtime()
    store = wasmtime.Store(engine)
    store.set_fuel(1_000_000_000)
    store.set_limits(memory_size=64 * 1024**2, instances=1, memories=1, tables=1)
    wasi = wasmtime.WasiConfig()
    wasi.argv = ["python", "-I", "-S", "-B", "-c", source]
    output = {"stdout": bytearray(), "stderr": bytearray()}

    def capture(stream, data):
        remaining = OUTPUT_LIMIT - len(output[stream])
        if remaining > 0:
            output[stream].extend(data[:remaining])
        return len(data)

    wasi.stdout_custom = lambda data: capture("stdout", data)
    wasi.stderr_custom = lambda data: capture("stderr", data)
    store.set_wasi(wasi)
    linker = wasmtime.Linker(engine)
    linker.define_wasi()
    exit_code = 0
    trap = None
    try:
        linker.instantiate(store, module).exports(store)["_start"](store)
    except wasmtime.ExitTrap as error:
        exit_code = error.code
    except wasmtime.Trap as error:
        exit_code = 1
        trap = error.trap_code.name if error.trap_code is not None else "HOST_ERROR"
    return dict(exit_code=exit_code, trap=trap, **{
        key: value.decode("utf-8", errors="replace") for key, value in output.items()
    })

