#!/bin/bash
# Gate B integration regression in ONE command (Linux container; Ollama is SIMULATED: no model, no GPU).
# Complements run_baseline.sh (unit suites, lab, supervisor, .NET builds). Writes one log per suite to <outdir>.
#   run_gate_b_regression.sh <python-with-requirements> <outdir>
# Everything the suites used to need by hand is set up here: fixtures, disposable stacks, keys with EXPLICIT scopes,
# AUA_DATA/AUA_LOGS for the suites that import keystore in-process, the worker token/port and AUA_RC_DIR.
# Uses loopback ports 8000-8002 and 8012 and the data dirs the suites default to (/tmp/aua_d, /tmp/adm_d); stop any
# stack on those ports first. Never touches a real installation.
set -u
PY=${1:?python}; OUT=${2:?outdir}
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd); TOOLS="$ROOT/docs/engineering/phase2/tools"; TESTS="$ROOT/aurora_unified/tests"
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd); W=$(mktemp -d /tmp/gbreg.XXXXXX); FX="$W/fx"
stack() { "$PY" -B "$TOOLS/integration_stack.py" "$@"; }
pause() { "$PY" -c "import time; time.sleep($1)"; }
run() { name=$1; shift; timeout 900 "$@" > "$OUT/$name.log" 2>&1; rc=$?; echo "rc=$rc" >> "$OUT/$name.log"
        printf '%-16s rc=%s  %s\n' "$name" "$rc" "$(grep -h -E '^Ran |^OK|^FAILED|[0-9]+ ?/ ?[0-9]+|ok, [0-9]+ fail' "$OUT/$name.log" | tail -2 | tr '\n' ' ')" | tee -a "$OUT/SUMMARY.txt"; }
cleanup() { stack down --data /tmp/aua_d --logs /tmp/aua_l >/dev/null 2>&1; stack down --data /tmp/adm_d --logs /tmp/adm_l >/dev/null 2>&1
            stack down --data "$W/gd" --logs "$W/gl" >/dev/null 2>&1; pkill -f stub_ollama >/dev/null 2>&1
            for p in $(pgrep -f "python" 2>/dev/null); do case "$(readlink /proc/$p/cwd 2>/dev/null)" in "$W"*) kill "$p" 2>/dev/null;; esac; done; }
trap cleanup EXIT
cd "$ROOT" || exit 1
busy=$("$PY" -c "import socket
print(' '.join(str(p) for p in (8000,8001,8002,8012,8100,8101,8102,11434) if socket.socket().connect_ex(('127.0.0.1',p))==0))")
if [ -n "$busy" ]; then echo "loopback ports already in use: $busy (stop those processes first)"; exit 3; fi
dirty=$(git status --porcelain --untracked-files=no 2>/dev/null | wc -l)
: > "$OUT/SUMMARY.txt"; echo "commit $(git rev-parse --short HEAD 2>/dev/null) dirty_tracked_files=$dirty python $("$PY" -V 2>&1)" | tee -a "$OUT/SUMMARY.txt"
"$PY" -B "$TESTS/make_fixtures.py" "$FX" > /dev/null

run test_p2 "$PY" -B -m unittest discover -s "$TESTS" -p 'test_p2_*.py'

# Stack A (stub v2): parity + phase2_test
stack up --data /tmp/aua_d --logs /tmp/aua_l --fresh --stub v2 > /dev/null
stack key --data /tmp/aua_d --logs /tmp/aua_l --out /tmp/aua_key --label parity
stack key --data /tmp/aua_d --logs /tmp/aua_l --out "$W/kfull" --label p2-full
stack key --data /tmp/aua_d --logs /tmp/aua_l --out "$W/kbasic" --label p2-basic --scopes chat,calc,embeddings,orchestrate
run parity env AUA_DATA=/tmp/aua_d AUA_LOGS=/tmp/aua_l "$PY" -B "$TESTS/parity_test.py"
run phase2 env AUA_DATA=/tmp/aua_d AUA_LOGS=/tmp/aua_l AUA_P2_FX="$FX" AUA_KEY_FULL="$W/kfull" AUA_KEY_BASIC="$W/kbasic" "$PY" -B "$TESTS/phase2_test.py"
stack down --data /tmp/aua_d --logs /tmp/aua_l > /dev/null

# Worker alone on :8002 (token wtok), fixtures in ./fx
(cd "$W" && AUA_WORKER_TOKEN=wtok AUA_WORKER_PORT=8002 AUA_RC_DIR="$ROOT/experimental/rc575" AUA_DATA="$W/wd" exec "$PY" -B "$ROOT/aurora_unified/worker.py" > "$OUT/worker_server.log" 2>&1) & WP=$!
pause 3
(cd "$W" && run worker "$PY" -B "$TESTS/worker_test_container.py")
kill $WP 2>/dev/null; pause 1
run worker_cancel env AUA_RC_DIR="$ROOT/experimental/rc575" "$PY" -B "$TESTS/worker_cancel_test_container.py"

# Stack B (stub v2): admin keys, then restart on the SAME data for persistence
stack up --data /tmp/adm_d --logs /tmp/adm_l --fresh --stub v2 > /dev/null
run admin_keys env AUA_DATA=/tmp/adm_d AUA_LOGS=/tmp/adm_l "$PY" -B "$TESTS/admin_keys_test.py"
stack down --data /tmp/adm_d --logs /tmp/adm_l > /dev/null; stack up --data /tmp/adm_d --logs /tmp/adm_l --stub v2 > /dev/null
run admin_persist env AUA_DATA=/tmp/adm_d AUA_LOGS=/tmp/adm_l "$PY" -B "$TESTS/admin_persist_test.py"
stack down --data /tmp/adm_d --logs /tmp/adm_l > /dev/null

# Stack C (stub v1, STUB_DELAY=2): guardian
STUB_DELAY=2 stack up --data "$W/gd" --logs "$W/gl" --fresh --stub v1 > /dev/null
run guardian "$PY" -B "$TESTS/guardian_test_container.py"
stack down --data "$W/gd" --logs "$W/gl" > /dev/null

# STABLE/DEVELOPMENT channels on a throw-away git repo (its DEV processes are stopped by cleanup)
# The DEV stack's own regression calls chat, so the SIMULATED Ollama (stub v1) must answer on 11434 meanwhile.
bash "$TESTS/make_live_repo.sh" "$W/live" > /dev/null 2>&1
(cd "$W" && exec "$PY" -B "$TESTS/stub_ollama_SIMULATED.py" > "$OUT/channels_stub.log" 2>&1) & SP=$!
pause 2
run channels env AUA_LIVE_ROOT="$W/live" "$PY" -B "$TESTS/channels_test.py"
kill $SP 2>/dev/null
echo "logs: $OUT"
