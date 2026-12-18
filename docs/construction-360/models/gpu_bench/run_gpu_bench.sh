#!/usr/bin/env bash
# GPU benchmark PREPARED in Phase IV, NEVER RUN (no GPU in the lab container; no paid service may be hired without the
# owner's approval of provider, price and usage limit). Runs on a machine the owner authorises.
#   run_gpu_bench.sh <model_dir_or_hf_id> <outdir> [tp=1] [max_model_len=32768] [kv_dtype=auto|fp8]
# Records: nvidia-smi (driver, GPUs, memory), vLLM version, server log (it reports the KV cache size it allocated),
# peak memory per GPU sampled every second, latency/throughput at concurrency 1/4/16 for 3 prompt/output shapes,
# (tool-use cases against the same server need run_tooluse.py --openai, NOT implemented yet). Nothing is retried.
set -u
M=${1:?model}; OUT=${2:?outdir}; TP=${3:-1}; LEN=${4:-32768}; KV=${5:-auto}; PORT=8411
mkdir -p "$OUT"
{ nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv; python -c "import vllm; print('vllm', vllm.__version__)"; } > "$OUT/env.txt" 2>&1
nvidia-smi --query-gpu=index,memory.used --format=csv,noheader -l 1 > "$OUT/mem_samples.csv" & SMI=$!
vllm serve "$M" --port $PORT --tensor-parallel-size "$TP" --max-model-len "$LEN" --kv-cache-dtype "$KV" > "$OUT/server.log" 2>&1 & SRV=$!
trap 'kill $SMI $SRV 2>/dev/null' EXIT
until curl -sf localhost:$PORT/v1/models >/dev/null; do kill -0 $SRV 2>/dev/null || { echo "server died"; exit 1; }; sleep 2; done
for shape in "512 128" "4096 256" "16384 512"; do set -- $shape
  for c in 1 4 16; do
    vllm bench serve --base-url http://localhost:$PORT --model "$M" --dataset-name random --random-input-len $1 --random-output-len $2 \
      --num-prompts $((c * 8)) --max-concurrency $c --save-result --result-dir "$OUT" --result-filename "bench_in$1_out$2_c$c.json" >> "$OUT/bench.log" 2>&1
  done
done
grep -iE "KV cache|GPU blocks|memory" "$OUT/server.log" > "$OUT/kv_reported.txt"
echo "done: compare kv_reported.txt and mem_samples.csv with model_sizing.plan() for the same model, context and dtype"
