#!/bin/sh
# Install the WASI code-sandbox runtime next to sandbox_wasi.py (./.runtime, git-ignored): wasmtime 51.0.0 (Apache-2.0 WITH
# LLVM-exception) and CPython 3.12.0 for WASI from VMware Labs webassembly-language-runtimes (pinned SHA-256, always checked).
# Usage: setup_wasi_runtime.sh PYTHON [LOCAL_PYTHON_WASM]. Enabling it is separate: AUA_CODE_SANDBOX=<path>/sandbox_wasi.py.
set -eu
PY=${1:?python}; LOCAL=${2:-}
HERE=$(cd "$(dirname "$0")" && pwd); RT="$HERE/.runtime"
SHA=e5dc5a398b07b54ea8fdb503bf68fb583d533f10ec3f930963e02b9505f7a763
URL="https://github.com/vmware-labs/webassembly-language-runtimes/releases/download/python%2F3.12.0%2B20231211-040d5a6/python-3.12.0.wasm"  # asset name not verified from here
mkdir -p "$RT"
"$PY" -m pip install --quiet --target "$RT" wasmtime==51.0.0
if [ -n "$LOCAL" ]; then cp "$LOCAL" "$RT/python.wasm"; else curl -fL -o "$RT/python.wasm" "$URL"; fi
echo "$SHA  $RT/python.wasm" | sha256sum -c -
echo "runtime ready: $RT (sandbox still OFF until AUA_CODE_SANDBOX is set)"
