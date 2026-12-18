#!/bin/bash
# Fase 7: a regressão deixa de pedir o qwen4 diretamente ao Ollama; o Guardian aceita mais pedidos em fila por cliente.
T=$(date +%H%M%S); exec > /scratch/vllm_qwen4/fase7.log 2>&1
f(){ echo "== $(date -u +%T) $*"; }
cp -p /root/reg_check4.sh /root/reg_check4.sh.antes_vllm_$T; cp -p /etc/aurora/aurora.env /root/aurora.env.antes_fila_$T
sed -i 's#http://127.0.0.1:11434/v1/chat/completions#http://127.0.0.1:11436/v1/chat/completions#g' /root/reg_check4.sh
grep -c "11436/v1/chat" /root/reg_check4.sh; grep -n "11434" /root/regressao/regressao.py | head -3
for kv in AURORA_GUARDIAN_MAX_QUEUE=16 AURORA_GUARDIAN_MAX_QUEUE_PER=8; do k=${kv%%=*}
  grep -q "^$k=" /etc/aurora/aurora.env && sed -i "s/^$k=.*/$kv/" /etc/aurora/aurora.env || echo "$kv" >> /etc/aurora/aurora.env; done
grep -n "GUARDIAN\|CAPACIDADE" /etc/aurora/aurora.env
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"qwen4:latest","keep_alive":0}' >/dev/null
systemctl restart aurora-core; sleep 12
set -a; . /etc/aurora/aurora.env; set +a
python3 - <<'PY'
import json, os, time, urllib.request, urllib.error, concurrent.futures as cf
def um(i):
    b = json.dumps({"model": "aurora-pro", "messages": [{"role": "user", "content": "Em 2 frases: para que serve uma junta de dilatação? (%d)" % i}], "max_tokens": 200}).encode()
    t = time.time()
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8781/v1/chat/completions", b, {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["AURORA_API_KEY"]}), timeout=300).read(); return 200, time.time() - t
    except urllib.error.HTTPError as e: return e.code, time.time() - t
    except Exception: return 0, time.time() - t
for n in (12, 16):
    t = time.time()
    with cf.ThreadPoolExecutor(n) as ex: r = list(ex.map(um, range(n)))
    print("   %d em simultâneo: %.1fs no total; códigos %s; mais lento %.1fs" % (n, time.time() - t, sorted(c for c, _ in r), max(s for _, s in r)))
PY
f "regressão"; ok=0
for t in 1 2; do timeout 900 bash /root/reg_check4.sh > /root/reg_fila_$T.txt 2>&1; R=$(grep -m1 RESULTADO /root/reg_fila_$T.txt); echo "$R"; echo "$R" | grep -q "24/24" && { ok=1; break; }; sleep 20; done
if [ $ok = 0 ]; then f "VOLTA ATRÁS (fila e regressão)"; cp -p /root/aurora.env.antes_fila_$T /etc/aurora/aurora.env; cp -p /root/reg_check4.sh.antes_vllm_$T /root/reg_check4.sh; systemctl restart aurora-core; sleep 12; fi
curl -s http://127.0.0.1:11437/ponte/estado; echo
curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys;[print("ollama",m["name"],round(m.get("size_vram",0)/1e9,1),"GB VRAM") for m in json.load(sys.stdin)["models"]]'
nvidia-smi --query-gpu=memory.used --format=csv,noheader
systemctl is-active aurora-qwen4-vllm aurora-ponte aurora-router aurora-core aurora-gateway; systemctl is-enabled aurora-qwen4-vllm aurora-ponte
f FIM
