#!/bin/bash
# Disco maior (depois de aumentar o volume na Scaleway) + DeepSeek-R1 32B como 3.º modelo do híbrido (perguntas de raciocínio).
H=/root/deepseek; C=/opt/aurora/core; E=/etc/aurora/aurora.env; T=qwen3:30b-a3b-instruct-2507-q4_K_M
exec > /root/deepseek.log 2>&1
touch /var/lib/aurora/data/usage/instalacao.jsonl
echo "== 1. disco"; lsblk /dev/sda -o NAME,SIZE; df -h / | tail -1
growpart /dev/sda 1; resize2fs /dev/sda1; df -h / | tail -1
LIVRE=$(df --output=avail -BG / | tail -1 | tr -dc 0-9); [ "$LIVRE" -ge 50 ] || { echo "ERRO: só ${LIVRE} GB livres — nada descarregado"; echo ESTADO=ERRO; exit 1; }
echo "== 2. deepseek-r1:32b"
( while pgrep -f "ollama pull" >/dev/null; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 60; done ) &
ollama pull deepseek-r1:32b 2>&1 | tail -2 || { echo ESTADO=ERRO; exit 1; }
df -h / | tail -1
echo "== 3. código (main.py/config.py do repositório; 2 linhas no orchestrator instalado)"
for f in server/main.py aurora_unified/config.py; do b=$(basename $f)
  cmp -s $C/$f $H/orig_$b || { echo "DIFERENTE do repositório: $f — nada alterado"; echo ESTADO=ERRO; exit 1; }; done
for f in server/main.py aurora_unified/config.py aurora_unified/orchestrator.py; do cp -p $C/$f $C/$f.antes_deepseek; done
cp $H/main.py $C/server/main.py; cp $H/config.py $C/aurora_unified/config.py
repor(){ echo "ERRO: reposto"; for f in server/main.py aurora_unified/config.py aurora_unified/orchestrator.py; do cp -p $C/$f.antes_deepseek $C/$f; done; echo ESTADO=ERRO; exit 1; }
/opt/aurora/venv/bin/python - <<'PY' || repor
p = "/opt/aurora/core/aurora_unified/orchestrator.py"; s = open(p).read()
a = 'p = {"model": "aurora-pro" if model == "aurora-pro" else "aurora-fast",'
b = 'ans, fr = await run.chat(msgs, 512)\n'
assert s.count(a) == 1 and s.count(b) == 1, "linhas do orchestrator não encontradas"
s = s.replace(a, 'p = {"model": model if model in ("aurora-pro", "aurora-fast", "aurora-raciocinio") else "aurora-fast",')
s = s.replace(b, 'ans, fr = await run.chat(msgs, *config.modelo_resposta(text)); ans = config.sem_raciocinio(ans)   # híbrido: raciocínio para pedidos difíceis\n')
open(p, "w").write(s); print("orchestrator alterado")
PY
/opt/aurora/venv/bin/python -m py_compile $C/server/main.py $C/aurora_unified/config.py $C/aurora_unified/orchestrator.py || repor
cp -p $E $E.antes_deepseek
set_env(){ grep -q "^$1=" $E && sed -i "s|^$1=.*|$1=$2|" $E || echo "$1=$2" >> $E; }
set_env CORE_THINK_MODEL deepseek-r1:32b; set_env AUA_RACIOCINIO 1
for s in aurora-core aurora-gateway aurora-worker; do systemctl restart $s; done; sleep 6
for s in aurora-core aurora-gateway aurora-worker; do echo "$s $(systemctl is-active $s)"; done
curl -s -m 300 http://127.0.0.1:11434/api/generate -d '{"model":"deepseek-r1:32b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null
ollama ps; nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader
echo "== 4. teste do Core (os 3 modelos)"
K=$(grep ^AURORA_API_KEY= $E | cut -d= -f2-)
for m in aurora-fast aurora-pro aurora-raciocinio; do
  T0=$(date +%s.%N); R=$(curl -s -m 300 http://127.0.0.1:8781/v1/chat/completions -H "Authorization: Bearer $K" -H "Content-Type: application/json" \
    -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"Uma viga simplesmente apoiada de 5 m tem uma carga uniforme de 10 kN/m. Qual o momento máximo? Responde em português, numa frase.\"}],\"max_tokens\":2048,\"temperature\":0}")
  echo "$m $(python3 -c "print(round($(date +%s.%N)-$T0,1))") s: $(echo "$R" | python3 -c 'import json,sys,re; d=json.load(sys.stdin); t=d["choices"][0]["message"]["content"]; t=re.sub(r"<think>[\s\S]*?</think>","",t); print(t.strip()[:220].replace(chr(10)," "))' 2>&1)"
done
echo ESTADO=PRONTO
