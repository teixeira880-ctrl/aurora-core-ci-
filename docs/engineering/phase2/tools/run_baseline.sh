#!/bin/sh
# Runs every suite that the audit could execute on Linux and writes one log per suite to $OUT.
# Usage: run_baseline.sh <python-with-requirements(+lab)> <output-dir>
# Environment adaptations (same as the audit, documented in docs/audit/project-absolute/CHECKPOINT.md):
#   - admin_auth_test resolves the tree from its own path; supervisor_test still uses /home/claude/svtest and /mnt/user-data helpers.
#   - supervisor_test is run with a SIMULATED Ollama on 127.0.0.1:11434 (FAKE_OLLAMA_PORT) and no real tunnel.
# Nothing here performs real model inference.
set -u
PY=${1:?python}; OUT=${2:?outdir}; ROOT=$(cd "$(dirname "$0")/../../../.." && pwd)
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd); cd "$ROOT" || exit 1
run() { name=$1; shift; printf '%-22s ' "$name"; timeout 900 "$@" > "$OUT/$name.log" 2>&1; rc=$?; echo "rc=$rc"; echo "rc=$rc" >> "$OUT/$name.log"; }

run smoke_clone      "$PY" -B ops/smoke_clone.py
run buffered_sse     "$PY" -B aurora_unified/tests/test_buffered_sse.py
run revocation       "$PY" -B aurora_unified/tests/revocation_test.py
run admin_auth       "$PY" -B aurora_unified/tests/admin_auth_test.py   # resolves the tree from __file__ (no /home/claude/core needed)
run phase2_units     "$PY" -B -m unittest discover -s aurora_unified/tests -p 'test_p2_*.py' -v
(cd experimental/rc575 && timeout 900 "$PY" -B -m unittest discover > "$OUT/lab.log" 2>&1; echo "rc=$?" >> "$OUT/lab.log"); printf '%-22s %s\n' lab "$(tail -4 "$OUT/lab.log" | tr '\n' ' ')"

# supervisor: needs a simulated Ollama on 11434; started here and stopped afterwards
if [ -n "${FAKE_OLLAMA:-}" ]; then
  FAKE_OLLAMA_PORT=11434 "$PY" -I "$FAKE_OLLAMA" > "$OUT/fake_ollama.log" 2>&1 & FP=$!
  sleep 2; run supervisor "$PY" -B aurora_unified/tests/supervisor_test.py; kill $FP 2>/dev/null
else echo "supervisor SKIPPED: set FAKE_OLLAMA=<simulated ollama script>" | tee "$OUT/supervisor.log"; fi

if command -v dotnet >/dev/null; then
  run build_ifc dotnet build engines/ifc -c Release --nologo -v q
  run build_dwg dotnet build engines/dwg -c Release --nologo -v q
fi
grep -h -E '^[0-9]+/[0-9]+ aprovados|^Ran |^OK|^FAILED|PASS|FAIL' "$OUT"/*.log | grep -c FAIL | sed 's/^/FAIL lines: /'
