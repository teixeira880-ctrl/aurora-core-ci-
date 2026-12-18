#!/bin/bash
set -u; S=$SCRATCH; R=$S/genesis; cd $R; H=$(git rev-parse --short HEAD); O=$S/regs/gfull_$H; mkdir -p $O
stray=$(ps -eo pid=,args= | grep -E "sleep\(600\)|time\.sleep|uvicorn|run_gateway|ollama_llamacpp_adapter|bench/general/run\.py|run_agent_eval|integration_stack" | grep -v -E "grep|full_regress")
port=$( (ss -ltnp 2>/dev/null || netstat -ltnp 2>/dev/null) | grep -E ":(11434|8001|8002|8003|8765)\b")
if [ -n "$stray$port" ]; then printf 'PRECHECK_FAIL\n%s\n%s\n' "$stray" "$port" | tee $O/precheck.txt; exit 2; fi
echo "PRECHECK_OK $(date -u +%FT%TZ) commit $H dirty=$(git status --porcelain --untracked-files=no | wc -l)" | tee $O/precheck.txt
# 1. unit suites of aurora_unified (with the real sandbox) and of the benches
(cd aurora_unified/tests && CODE_SANDBOX_TEST=$R/ops/bench/sandbox.py $S/v312/bin/python -B -m unittest $(ls test_*.py | sed 's/.py//') > $O/unified_units.log 2>&1; echo rc=$? >> $O/unified_units.log)
$S/v312/bin/python -B -m unittest ops/bench/test_sandbox.py > $O/bench_units.log 2>&1; echo rc=$? >> $O/bench_units.log
(cd ops/bench/general && $S/v312/bin/python -B -m unittest test_general > $O/bench_general.log 2>&1; echo rc=$? >> $O/bench_general.log)
# 2. baseline (includes the clone rehearsal ops/smoke_clone.py)
bash docs/engineering/phase2/tools/run_baseline.sh python3 $O/baseline > $O/baseline.out 2>&1
# 3. Gate B
rm -f /home/claude/core /home/claude/aua /home/claude/p2; ln -s $R /home/claude/core; ln -s $R/aurora_unified /home/claude/aua; ln -s /home/claude/p2.parked-by-session /home/claude/p2
bash docs/engineering/phase2/tools/run_gate_b_regression.sh python3 $O/gate_b > $O/gate_b.out 2>&1; echo rc=$? >> $O/gate_b.out
rm -f /home/claude/core /home/claude/aua /home/claude/p2
ps -eo pid=,args= | grep -E "sleep\(600\)|uvicorn|run_gateway" | grep -v grep > $O/postcheck_strays.txt
echo REGRESS_DONE > $O/DONE
