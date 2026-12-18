#!/bin/bash
# Regression for integration/aurora-genesis-1.0: runs every unit suite present in the tree (no live model needed).
set -u; S=$SCRATCH; R=$S/genesis; cd $R; H=$(git rev-parse --short HEAD); O=$S/regs/genesis_$H; mkdir -p $O
PY=$S/v312/bin/python; SUM=$O/SUMMARY.txt; : > $SUM
run(){ local name=$1; shift; ( "$@" ) > $O/$name.log 2>&1; local rc=$?; printf '%-34s rc=%s  %s\n' "$name" "$rc" "$(grep -E '^(Ran|OK|FAILED)' $O/$name.log | tr '\n' ' ')" >> $SUM; }
[ -d aurora_unified/tests ] && run unified_units bash -c "cd aurora_unified/tests && CODE_SANDBOX_TEST=$R/ops/bench/sandbox.py $PY -B -m unittest \$(ls test_*.py | sed 's/.py//')"
for t in ops/test_*.py; do run "ops_$(basename $t .py)" bash -c "cd ops && $PY -B -m unittest $(basename $t .py)"; done
for d in ops/bench/agent ops/bench/reason ops/bench/general; do [ -d $d ] && run "bench_$(basename $d)" bash -c "cd $d && $PY -B -m unittest discover -p 'test_*.py'"; done
[ -f ops/bench/test_sandbox.py ] && run bench_sandbox $PY -B -m unittest ops/bench/test_sandbox.py
[ -f ops/smoke_clone.py ] && run smoke_clone python3 ops/smoke_clone.py
[ -f ops/test_stair_engine_cp.py ] && run ops_stair_pytest python3 -m pytest -q ops/test_stair_engine_cp.py
for d in ops/fase0 ops/treino_factual ops/regressao ops/cerebro deploy/porteiro; do [ -d $d ] && run "dir_$(echo $d|tr / _)" bash -c "cd $d && $PY -B -m unittest discover -p 'test*.py'"; done
[ -d tools ] && [ -f tools/selector_test.py ] && run tools_selector bash -c "cd tools && $PY -B selector_test.py"
python3 -m compileall -q aurora_unified server > $O/compile.log 2>&1; echo "compileall rc=$?" >> $SUM
echo "commit $H $(date -u +%FT%TZ)" >> $SUM; echo DONE > $O/DONE
