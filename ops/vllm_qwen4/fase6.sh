#!/bin/bash
# Fase 6: o Guardian do core só deixa 1 pedido ativo (AURORA_GUARDIAN_MAX_ACTIVE=1) — sobe para 8. Volta atrás se a regressão falhar.
T=$(date +%H%M%S); exec > /scratch/vllm_qwen4/fase6.log 2>&1
f(){ echo "== $(date -u +%T) $*"; }
f "quem pede o qwen4 diretamente ao Ollama"; grep -n "11434" /root/reg_check4.sh | cut -c1-200 | head -5
journalctl -u ollama --since "18:44" --until "18:50" --no-pager | grep -iE "qwen4|load" | cut -c1-180 | head -5
cp -p /etc/aurora/aurora.env /root/aurora.env.antes_guardian_$T
grep -q "^AURORA_GUARDIAN_MAX_ACTIVE=" /etc/aurora/aurora.env && sed -i 's/^AURORA_GUARDIAN_MAX_ACTIVE=.*/AURORA_GUARDIAN_MAX_ACTIVE=8/' /etc/aurora/aurora.env || { tail -c1 /etc/aurora/aurora.env | od -c | grep -q '\\n' || echo >> /etc/aurora/aurora.env; echo "AURORA_GUARDIAN_MAX_ACTIVE=8" >> /etc/aurora/aurora.env; }
grep -n "GUARDIAN\|CAPACIDADE" /etc/aurora/aurora.env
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
for n in (6, 12):
    t = time.time()
    with cf.ThreadPoolExecutor(n) as ex: r = list(ex.map(um, range(n)))
    print("   %d em simultâneo: %.1fs no total; códigos %s; mais lento %.1fs" % (n, time.time() - t, sorted(c for c, _ in r), max(s for _, s in r)))
PY
f "regressão"; ok=0
for t in 1 2; do timeout 900 bash /root/reg_check4.sh > /root/reg_guardian_$T.txt 2>&1; R=$(grep -m1 RESULTADO /root/reg_guardian_$T.txt); echo "$R"; echo "$R" | grep -q "24/24" && { ok=1; break; }; sleep 20; done
if [ $ok = 0 ]; then f "VOLTA ATRÁS"; cp -p /root/aurora.env.antes_guardian_$T /etc/aurora/aurora.env; systemctl restart aurora-core; sleep 12; fi
curl -s http://127.0.0.1:11437/ponte/estado; echo
curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys;[print("ollama",m["name"],round(m.get("size_vram",0)/1e9,1),"GB VRAM") for m in json.load(sys.stdin)["models"]]'
nvidia-smi --query-gpu=memory.used --format=csv,noheader; f FIM
