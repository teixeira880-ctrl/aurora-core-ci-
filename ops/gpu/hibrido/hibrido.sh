#!/bin/bash
# Híbrido: respostas com o 30B (aurora-pro); passos internos em JSON com a aurora-4b (aurora-fast), contexto 8k (menos memória).
H=/root/hibrido; C=/opt/aurora/core; E=/etc/aurora/aurora.env
touch /var/lib/aurora/data/usage/instalacao.jsonl
cp $H/ronda3.sh /root/treino_factual/ronda3.sh && echo "ronda3.sh atualizado (no fim volta a carregar os dois modelos)"
# main.py e config.py: iguais ao repositório → substituídos; orchestrator.py instalado é mais antigo → só se altera a linha do llm_json
for f in server/main.py aurora_unified/config.py; do b=$(basename $f)
  cmp -s $C/$f $H/orig_$b || { echo "DIFERENTE do repositório: $f — nada alterado"; exit 1; }; done
for f in server/main.py aurora_unified/config.py aurora_unified/orchestrator.py; do cp -p $C/$f $C/$f.antes_hibrido; done
cp $H/main.py $C/server/main.py; cp $H/config.py $C/aurora_unified/config.py
/opt/aurora/venv/bin/python - <<'PY' || { echo "ERRO no orchestrator: reposto"; for f in server/main.py aurora_unified/config.py aurora_unified/orchestrator.py; do cp -p /opt/aurora/core/$f.antes_hibrido /opt/aurora/core/$f; done; exit 1; }
p = "/opt/aurora/core/aurora_unified/orchestrator.py"; s = open(p).read()
a = '{"role": "user", "content": user[:config.MAX_CONTEXT_CHARS]}], 300, True)'
assert s.count(a) == 1, "linha do llm_json não encontrada"
assert 'json_mode=False, model="aurora-pro"' in s and 'p = {"model": "aurora-pro" if model == "aurora-pro" else "aurora-fast"' in s, "chat() instalado não aceita o modelo"
s = s.replace(a, '{"role": "user", "content": user[:config.MAX_CONTEXT_CHARS]}], 300, True, config.JSON_MODEL)')
open(p, "w").write(s); print("orchestrator: llm_json → config.JSON_MODEL")
PY
if ! /opt/aurora/venv/bin/python -m py_compile $C/server/main.py $C/aurora_unified/config.py $C/aurora_unified/orchestrator.py; then
  echo "ERRO a compilar: reposto"; for f in server/main.py aurora_unified/config.py aurora_unified/orchestrator.py; do cp -p $C/$f.antes_hibrido $C/$f; done; exit 1; fi
cp -p $E $E.antes_hibrido
set_env(){ grep -q "^$1=" $E && sed -i "s|^$1=.*|$1=$2|" $E || echo "$1=$2" >> $E; }
set_env CORE_PRO_MODEL qwen3:30b-a3b-instruct-2507-q4_K_M
set_env AURORA_MODELO_PRINCIPAL qwen3:30b-a3b-instruct-2507-q4_K_M
set_env CORE_FAST_MODEL aurora-4b
set_env AUA_JSON_RAPIDO 1
grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL|AUA_JSON_RAPIDO|AURORA_MODELO_PRINCIPAL)=' $E
# aurora-4b com contexto 8k: ~4 GB em vez de 12 GB na GPU
M=/root/aurora_lora/gguf/Modelfile.v2; grep -q "num_ctx" $M || echo "PARAMETER num_ctx 8192" >> $M
ollama create aurora-4b -f $M 2>&1 | tail -1
for s in aurora-core aurora-gateway aurora-worker; do systemctl restart $s; done; sleep 6
for s in aurora-core aurora-gateway aurora-worker; do echo "$s $(systemctl is-active $s)"; done
for m in qwen3:30b-a3b-instruct-2507-q4_K_M aurora-4b; do curl -s -m 180 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"ok\",\"keep_alive\":-1,\"options\":{\"num_predict\":1}}" >/dev/null; done
ollama ps; nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
K=$(grep ^AURORA_API_KEY= $E | cut -d= -f2-)
for m in aurora-fast aurora-pro; do
  T0=$(date +%s.%N); R=$(curl -s -m 180 http://127.0.0.1:8781/v1/chat/completions -H "Authorization: Bearer $K" -H "Content-Type: application/json" \
    -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"Olá! Responde numa frase: como te chamas?\"}],\"max_tokens\":60}")
  echo "$m $(python3 -c "print(round($(date +%s.%N)-$T0,1))") s: $(echo "$R" | python3 -c 'import json,sys; d=json.load(sys.stdin); print(d.get("model"), "|", d["choices"][0]["message"]["content"][:120])' 2>&1)"
done
systemctl list-timers aurora-ronda3.timer --no-pager | sed -n 2p
echo ESTADO=PRONTO
