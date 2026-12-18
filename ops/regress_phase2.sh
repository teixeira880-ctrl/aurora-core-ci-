#!/bin/bash
# Regressão da Genesis fase II: corre todas as suites unitárias presentes na árvore (não precisa de modelo nem de servidor).
#   PY=<python 3.12 com as dependências do Gateway> OUT=<pasta de saída> bash ops/regress_phase2.sh
# Resumo em $OUT/SUMMARY.txt. Falhas conhecidas de ambiente: dir_ops_treino_factual (precisa de torch),
# tools_selector (precisa de um servidor a correr); ops_test_stair_engine_cp e dir_ops_fase0 são pytest (rc=5 em unittest).
set -u; R=$(cd "$(dirname "$0")/.." && pwd); cd "$R"; H=$(git rev-parse --short HEAD)
PY=${PY:-python3}; O=${OUT:-/tmp/aurora_regress_$H}; mkdir -p "$O"; SUM=$O/SUMMARY.txt; : > "$SUM"
run(){ local name=$1; shift; ( "$@" ) > "$O/$name.log" 2>&1; local rc=$?; printf '%-34s rc=%s  %s\n' "$name" "$rc" "$(grep -E '^(Ran|OK|FAILED)' "$O/$name.log" | tr '\n' ' ')" >> "$SUM"; }
run unified_units bash -c "cd aurora_unified/tests && CODE_SANDBOX_TEST=$R/ops/bench/sandbox.py $PY -B -m unittest \$(ls test_*.py | sed 's/.py//')"
for t in ops/test_*.py; do run "ops_$(basename $t .py)" bash -c "cd ops && $PY -B -m unittest $(basename $t .py)"; done
for d in ops/bench/agent ops/bench/reason ops/bench/general; do [ -d $d ] && run "bench_$(basename $d)" bash -c "cd $d && $PY -B -m unittest discover -p 'test_*.py'"; done
[ -f ops/bench/test_sandbox.py ] && run bench_sandbox $PY -B -m unittest ops/bench/test_sandbox.py
[ -f ops/smoke_clone.py ] && run smoke_clone $PY ops/smoke_clone.py
python3 -m pytest --version >/dev/null 2>&1 && run pytest_all python3 -m pytest -q -p no:cacheprovider ops/test_stair_engine_cp.py ops/fase0
for d in ops/treino_factual ops/regressao ops/cerebro ops/noturno deploy/porteiro; do [ -d $d ] && run "dir_$(echo $d|tr / _)" bash -c "cd $d && $PY -B -m unittest discover -p 'test*.py'"; done
[ -f tools/selector_test.py ] && run tools_selector bash -c "cd tools && $PY -B selector_test.py"
python3 -m compileall -q aurora_unified server > "$O/compile.log" 2>&1; echo "compileall rc=$?" >> "$SUM"
echo "commit $H $(date -u +%FT%TZ)" >> "$SUM"; cat "$SUM"
