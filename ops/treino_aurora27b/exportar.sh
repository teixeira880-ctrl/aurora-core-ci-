#!/usr/bin/env bash
# Junta o adaptador ao Qwen3.8-27B, converte para GGUF e cria o modelo «aurora-27b» no Ollama da GPU.
# O modelo base (qwen3.8:27b) fica instalado: a comparação faz-se com TESTAR_CEREBRO.cmd aurora-27b.
# Uso: bash exportar.sh /root/aurora27b
set -euo pipefail
DIR=${1:-/root/aurora27b}
PY=${PY:-python3}
exec > >(tee -a "$DIR/exportar.log") 2>&1
echo "== $(date -u +%FT%TZ) exportar $DIR"
test -f "$DIR/adaptador/adapter_config.json" || { echo "Falta $DIR/adaptador (corra treinar.py sem --passos)"; exit 1; }

echo "== juntar adaptador"
"$PY" - "$DIR" <<'EOF'
import sys, torch, transformers as T
from peft import PeftModel
d = sys.argv[1]
cls = next(getattr(T, c) for c in ("AutoModelForMultimodalLM", "AutoModelForImageTextToText", "AutoModelForCausalLM") if hasattr(T, c))
base = cls.from_pretrained("Qwen/Qwen3.8-27B", dtype=torch.bfloat16, device_map="cpu")
m = PeftModel.from_pretrained(base, d + "/adaptador").merge_and_unload()
m.save_pretrained(d + "/junto", safe_serialization=True, max_shard_size="5GB")
T.AutoTokenizer.from_pretrained(d + "/adaptador").save_pretrained(d + "/junto")
try:
    T.AutoProcessor.from_pretrained("Qwen/Qwen3.8-27B").save_pretrained(d + "/junto")
except Exception as e:
    print("processador não copiado:", e)
EOF

echo "== llama.cpp (conversão)"
if [ ! -d /root/llama.cpp ]; then git clone --depth 1 https://github.com/ggml-org/llama.cpp /root/llama.cpp; fi
"$PY" -m pip install -q -r /root/llama.cpp/requirements/requirements-convert_hf_to_gguf.txt

VRAM_MB=$(nvidia-smi --query-gpu=memory.total --format=csv,noheader,nounits | head -1 | tr -d ' ')
GGUF="$DIR/aurora-27b-q8_0.gguf"
"$PY" /root/llama.cpp/convert_hf_to_gguf.py "$DIR/junto" --outtype q8_0 --outfile "$GGUF"
if [ "${VRAM_MB:-0}" -lt 40000 ]; then
  echo "== GPU < 40 GB: quantizar para Q4_K_M"
  cmake -S /root/llama.cpp -B /root/llama.cpp/build -DGGML_CUDA=OFF >/dev/null && cmake --build /root/llama.cpp/build --target llama-quantize -j >/dev/null
  /root/llama.cpp/build/bin/llama-quantize "$GGUF" "$DIR/aurora-27b-q4_K_M.gguf" Q4_K_M
  GGUF="$DIR/aurora-27b-q4_K_M.gguf"
fi

echo "== modelo Ollama aurora-27b (modelo de conversa e parâmetros do qwen3.8:27b)"
ollama show --modelfile qwen3.8:27b | grep -v -E '^(FROM|#)' > "$DIR/Modelfile.base"
{ echo "FROM $GGUF"; cat "$DIR/Modelfile.base"; } > "$DIR/Modelfile"
ollama create aurora-27b -f "$DIR/Modelfile"
ollama list | grep aurora-27b
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-27b","prompt":"Explica em 3 frases o que é uma laje aligeirada.","stream":false}' \
 | "$PY" -c 'import json,sys; r=json.load(sys.stdin); print("tokens/s = %.1f" % (r["eval_count"]/r["eval_duration"]*1e9)); print(r["response"][:300])'
echo "== PRONTO: no PC, correr ops\\gpu\\TESTAR_CEREBRO.cmd aurora-27b"
