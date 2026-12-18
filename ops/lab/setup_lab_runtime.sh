#!/bin/sh
# Reproduce the experimental lab (experimental/rc575) on Linux: Wasmtime 51.0.0 + Python WASI 3.12.0 (pinned SHA-256), then run
# the suite. Usage: setup_lab_runtime.sh PYTHON [LOCAL_PYTHON_WASM]
#   PYTHON            interpreter with the lab's other deps (numpy, opencv-python-headless for test_rc_creative)
#   LOCAL_PYTHON_WASM an already downloaded python.wasm; without it the script tries the release URL below.
# The hash is ALWAYS checked; nothing is installed outside experimental/rc575/.runtime (git-ignored).
set -eu
PY=${1:?python}; LOCAL=${2:-}
ROOT=$(cd "$(dirname "$0")/../.." && pwd); RT="$ROOT/experimental/rc575/.runtime"
SHA=e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763
URL="https://github.com/vmware-labs/webassembly-language-runtimes/releases/download/python%2F3.12.0%2B20231211-040d5a6/python-3.12.0.wasm"  # asset name NOT verified from here (download refused)
mkdir -p "$RT"
"$PY" -m pip install --quiet --target "$RT" wasmtime==51.0.0
if [ -n "$LOCAL" ]; then cp "$LOCAL" "$RT/python.wasm"; else curl -fL -o "$RT/python.wasm" "$URL"; fi
echo "$SHA  $RT/python.wasm" | sha256sum -c -
cd "$ROOT/experimental/rc575" && "$PY" -B -m unittest discover
