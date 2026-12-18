#!/usr/bin/env bash
# Reproduction harness for the intermittent Gate B "phase2 48/49" failure (CI run 47373642687, head d26e770).
# Runs stack A (stub v2) + parity_test + phase2_test N times, WITHOUT retries, and records per iteration:
# every FAIL line of phase2_test, its duration, the load average, and processes/ports left behind after "stack down".
#   repro_phase2.sh <python> <outdir> <N> [load_workers]
# load_workers > 0 starts that many CPU busy-loop processes for the whole run (contention condition).
PY=${1:?python}; OUT=${2:?outdir}; N=${3:?iterations}; LOAD=${4:-0}
ROOT=$(cd "$(dirname "$0")/../../../.." && pwd); TOOLS="$ROOT/docs/engineering/phase2/tools"; TESTS="$ROOT/aurora_unified/tests"
mkdir -p "$OUT"; OUT=$(cd "$OUT" && pwd); W=$(mktemp -d /tmp/p2repro.XXXXXX); FX="$W/fx"
stack() { "$PY" -B "$TOOLS/integration_stack.py" "$@"; }
LP=(); for _ in $(seq 1 "$LOAD"); do "$PY" -c "while True: pass" & LP+=($!); done
trap 'kill "${LP[@]}" 2>/dev/null; stack down --data /tmp/aua_d --logs /tmp/aua_l >/dev/null 2>&1; pkill -f stub_ollama >/dev/null 2>&1' EXIT
cd "$ROOT" || exit 1
"$PY" -B "$TESTS/make_fixtures.py" "$FX" > /dev/null
: > "$OUT/RESULTS.tsv"; echo -e "iter\tstart_utc\tphase2_rc\tphase2_score\tphase2_s\tparity_rc\tload1\tleftover_ports\tfail_lines" >> "$OUT/RESULTS.tsv"
for i in $(seq 1 "$N"); do
  st=$(date -u +%H:%M:%S)
  stack up --data /tmp/aua_d --logs /tmp/aua_l --fresh --stub v2 > "$OUT/up_$i.log" 2>&1
  stack key --data /tmp/aua_d --logs /tmp/aua_l --out /tmp/aua_key --label parity >/dev/null
  stack key --data /tmp/aua_d --logs /tmp/aua_l --out "$W/kfull" --label p2-full >/dev/null
  stack key --data /tmp/aua_d --logs /tmp/aua_l --out "$W/kbasic" --label p2-basic --scopes chat,calc,embeddings,orchestrate >/dev/null
  env AUA_DATA=/tmp/aua_d AUA_LOGS=/tmp/aua_l "$PY" -B "$TESTS/parity_test.py" > "$OUT/parity_$i.log" 2>&1; prc=$?
  t0=$(date +%s.%N)
  env AUA_DATA=/tmp/aua_d AUA_LOGS=/tmp/aua_l AUA_P2_FX="$FX" AUA_KEY_FULL="$W/kfull" AUA_KEY_BASIC="$W/kbasic" "$PY" -B "$TESTS/phase2_test.py" > "$OUT/phase2_$i.log" 2>&1; rc=$?
  dt=$("$PY" -c "print(round($(date +%s.%N)-$t0,1))")
  cp /tmp/aua_l/gateway.log "$OUT/gateway_$i.log" 2>/dev/null
  stack down --data /tmp/aua_d --logs /tmp/aua_l > /dev/null 2>&1; sleep 1
  ports=$("$PY" -c "import socket
print(','.join(str(p) for p in (8000,8001,8002,8012,11434) if socket.socket().connect_ex(('127.0.0.1',p))==0) or '-')")
  fails=$(grep -E "^FAIL" "$OUT/phase2_$i.log" | cut -c1-160 | tr '\t\n' '  ')
  echo -e "$i\t$st\t$rc\t$(tail -1 "$OUT/phase2_$i.log")\t$dt\t$prc\t$(cut -d' ' -f1 /proc/loadavg)\t$ports\t${fails:--}" >> "$OUT/RESULTS.tsv"
done
cat "$OUT/RESULTS.tsv"
