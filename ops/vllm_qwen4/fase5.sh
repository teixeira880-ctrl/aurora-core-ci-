#!/bin/bash
# Fase 5: passa o qwen4 (aurora-pro / raciocínio / visão / plantas) do Ollama para o vLLM. Com cópias e volta atrás automática.
set -u; D=/scratch/vllm_qwen4; T=$(date +%Y%m%d_%H%M%S); BK=/root/antes_vllm_$T; I=/root/vllm_in5
exec > $D/fase5.log 2>&1; mkdir -p $BK
f(){ echo "== $(date -u +%T) $*"; }
aquecer4b(){ curl -s -m 180 http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","stream":false,"keep_alive":-1,"options":{"num_predict":1}}' >/dev/null; }
reverter(){
  f "VOLTA ATRÁS: $*"
  cp -p $BK/router.py /opt/aurora-vllm/router.py; cp -p $BK/main.py /opt/aurora/core/server/main.py; cp -p $BK/leitor.py /opt/aurora-plantas/leitor.py
  cp -p $BK/aurora.env /etc/aurora/aurora.env; cp -p $BK/ciclo_noturno.sh /root/noturno_src/ciclo_noturno.sh
  rm -rf /etc/systemd/system/aurora-router.service.d/ponte.conf; systemctl daemon-reload
  systemctl restart aurora-router aurora-core aurora-gateway
  systemctl disable --now aurora-ponte aurora-qwen4-vllm 2>/dev/null; sleep 15
  curl -s -m 300 http://127.0.0.1:11434/api/generate -d '{"model":"qwen4:latest","prompt":"ok","stream":false,"keep_alive":-1,"options":{"num_predict":1}}' >/dev/null; aquecer4b
  sleep 20; timeout 900 bash /root/reg_check4.sh > /root/reg_volta_$T.txt 2>&1; grep -m1 "RESULTADO" /root/reg_volta_$T.txt
  nvidia-smi --query-gpu=memory.used --format=csv,noheader; f "FIM (revertido)"; exit 1; }
regressao(){ for t in 1 2; do timeout 900 bash /root/reg_check4.sh > /root/reg_vllm_$T.txt 2>&1; R=$(grep -m1 "RESULTADO" /root/reg_vllm_$T.txt); echo "$R"
  echo "$R" | grep -q "24/24" && return 0; sleep 30; done; grep -E "FALH|ERR" /root/reg_vllm_$T.txt | head -8; return 1; }

f "0. cópias em $BK"
cp -p /opt/aurora-vllm/router.py /opt/aurora/core/server/main.py /opt/aurora-plantas/leitor.py /etc/aurora/aurora.env /root/noturno_src/ciclo_noturno.sh $BK/
docker images | grep -q "vllm-openai.*qwen4" && [ -f $D/modelo/config.json ] || { echo "falta imagem ou modelo: nada mudado"; exit 1; }
f "linha de base: 6 pedidos aurora-pro em simultâneo ao core (capacidade atual)"
set -a; . /etc/aurora/aurora.env; set +a
simult(){ python3 - <<'PY'
import json, os, time, urllib.request, urllib.error, concurrent.futures as cf
def um(i):
    b = json.dumps({"model": "aurora-pro", "messages": [{"role": "user", "content": "Em 2 frases: para que serve uma junta de dilatação? (%d)" % i}], "max_tokens": 200}).encode()
    t = time.time()
    try:
        urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8781/v1/chat/completions", b, {"Content-Type": "application/json", "Authorization": "Bearer " + os.environ["AURORA_API_KEY"]}), timeout=300).read(); return 200, time.time() - t
    except urllib.error.HTTPError as e: return e.code, time.time() - t
    except Exception: return 0, time.time() - t
t = time.time()
with cf.ThreadPoolExecutor(6) as ex: r = list(ex.map(um, range(6)))
print("   6 em simultâneo: %.1fs no total; códigos %s; mais lento %.1fs" % (time.time() - t, [c for c, _ in r], max(s for _, s in r)))
PY
}
simult

f "1. vLLM do qwen4 (serviço aurora-qwen4-vllm, porta 8802)"
cat > /etc/systemd/system/aurora-qwen4-vllm.service <<U
[Unit]
Description=Aurora qwen4 (aurora-pro) no vLLM, INT4 AutoRound, porta 8802 (a ponte 11437 traduz a API do Ollama)
After=docker.service
Requires=docker.service
[Service]
ExecStartPre=-/usr/bin/docker rm -f aurora-qwen4
ExecStart=/usr/bin/docker run --rm --init --name aurora-qwen4 --gpus all --ipc=host --network host -v $D/modelo:/modelo:ro -e HF_HUB_OFFLINE=1 -e VLLM_NO_USAGE_STATS=1 vllm/vllm-openai:qwen4 /modelo --served-model-name qwen4:latest --host 127.0.0.1 --port 8802 --trust-remote-code --enable-prefix-caching --engram-config.cpu_offload true --gpu-memory-utilization 0.355 --max-model-len 98304 --max-num-seqs 16 --kv-cache-dtype fp8 --enable-auto-tool-choice --tool-call-parser qwen4 --reasoning-parser qwen4 --limit-mm-per-prompt '{"image":16,"video":0}'
ExecStop=/usr/bin/docker stop -t 60 aurora-qwen4
Restart=on-failure
RestartSec=20
TimeoutStartSec=600
[Install]
WantedBy=multi-user.target
U
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","keep_alive":0}' >/dev/null; sleep 5
systemctl daemon-reload; systemctl enable --now aurora-qwen4-vllm
for i in $(seq 1 60); do curl -sf http://127.0.0.1:8802/health >/dev/null && break; sleep 10; done
curl -sf http://127.0.0.1:8802/health >/dev/null || { journalctl -u aurora-qwen4-vllm --no-pager | tail -20; reverter "vLLM não arrancou"; }
nvidia-smi --query-gpu=memory.used --format=csv,noheader

f "2. ponte (serviço aurora-ponte, 11437, reserva no Ollama)"
cp $I/ponte_vllm.py /opt/aurora-vllm/ponte_vllm.py
cat > /etc/systemd/system/aurora-ponte.service <<'U'
[Unit]
Description=Aurora ponte Ollama→vLLM para o qwen4 (127.0.0.1:11437); o resto e a reserva seguem para o Ollama
After=network.target
[Service]
ExecStart=/usr/bin/python3 /opt/aurora-vllm/ponte_vllm.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload; systemctl enable --now aurora-ponte; sleep 3
curl -s -m 120 http://127.0.0.1:11437/api/chat -d '{"model":"qwen4:latest","stream":false,"think":false,"messages":[{"role":"user","content":"Diz só: ok"}]}' | head -c 200; echo
curl -s http://127.0.0.1:11437/ponte/estado; echo

f "3. router → ponte; core com capacidade 8; leitor pelo router"
python3 - <<'PY'
import re
p = "/opt/aurora-vllm/router.py"; s = open(p).read()
s = s.replace('OLLAMA = ("127.0.0.1", 11434)', 'OLLAMA = ("127.0.0.1", int(os.environ.get("ROUTER_OLLAMA_PORTA", "11434")))', 1)
assert "ROUTER_OLLAMA_PORTA" in s; open(p, "w").write(s)
p = "/opt/aurora/core/server/main.py"; s = open(p).read()
s = s.replace("capacity = asyncio.Semaphore(1)", 'capacity = asyncio.Semaphore(int(os.environ.get("CORE_CAPACIDADE", "1")))   # 17/12: >1 com o qwen4 no vLLM', 1)
assert "CORE_CAPACIDADE" in s; open(p, "w").write(s)
p = "/opt/aurora-plantas/leitor.py"; s = open(p).read()
s = s.replace('OLLAMA_NATIVO = "http://127.0.0.1:11434/api/chat"', 'OLLAMA_NATIVO = __import__("os").environ.get("LEITOR_OLLAMA", "http://127.0.0.1:11436/api/chat")', 1)
assert "LEITOR_OLLAMA" in s; open(p, "w").write(s)
PY
[ $? -eq 0 ] || reverter "patch falhou"
mkdir -p /etc/systemd/system/aurora-router.service.d
printf '[Service]\nEnvironment=ROUTER_OLLAMA_PORTA=11437\n' > /etc/systemd/system/aurora-router.service.d/ponte.conf
grep -q "^CORE_CAPACIDADE=" /etc/aurora/aurora.env && sed -i 's/^CORE_CAPACIDADE=.*/CORE_CAPACIDADE=8/' /etc/aurora/aurora.env || echo "CORE_CAPACIDADE=8" >> /etc/aurora/aurora.env
cp $I/ciclo_noturno.sh /root/noturno_src/ciclo_noturno.sh; bash -n /root/noturno_src/ciclo_noturno.sh || reverter "ciclo com erro"
systemctl daemon-reload; systemctl restart aurora-router; sleep 2; systemctl restart aurora-core aurora-gateway; sleep 15
curl -s -m 120 http://127.0.0.1:11436/v1/chat/completions -d '{"model":"qwen4:latest","messages":[{"role":"user","content":"Diz só: ok"}],"max_tokens":20}' | head -c 200; echo
curl -s http://127.0.0.1:11437/ponte/estado; echo

f "4. tira o qwen4 do Ollama e volta a pôr a aurora-4b do Ollama na GPU"
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"qwen4:latest","keep_alive":0}' >/dev/null; sleep 5; aquecer4b
curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys;[print("   ollama",m["name"],round(m.get("size_vram",0)/1e9,1),"GB VRAM de",round(m.get("size",0)/1e9,1)) for m in json.load(sys.stdin)["models"]]'
nvidia-smi --query-gpu=memory.used --format=csv,noheader

f "5. regressão 24 casos"
regressao || reverter "regressão não deu 24/24"
curl -s http://127.0.0.1:11437/ponte/estado; echo
f "6. 6 pedidos em simultâneo depois da mudança"; set -a; . /etc/aurora/aurora.env; set +a; simult
f "7. banco das 120 ferramentas pelo gateway"
cd /opt/aurora/core/aurora_unified && timeout 1500 /opt/aurora/venv/bin/python /root/teste_120.py aurora-pro 2>&1 | tail -1
f "8. Conflans p18 pela rota de plantas"; timeout 600 /opt/aurora/venv/bin/python - <<'PY'
import json, base64, os, sys, urllib.request
sys.path.insert(0, "/opt/aurora/core/aurora_unified")
for l in open("/etc/aurora/aurora.env"):
    if "=" in l and not l.startswith("#"): k, v = l.strip().split("=", 1); os.environ.setdefault(k, v.strip('"'))
import keystore
k, kid = keystore.create(label="teste-plantas-vllm", scopes=["plans"], rate_chat=10)
try:
    for f in ("/scratch/banco_plantas/imagens/conflans_p18_150.png",):
        c = {"file": {"filename": os.path.basename(f), "data_base64": base64.b64encode(open(f, "rb").read()).decode()}}
        r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/plans/read", json.dumps(c).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + k}), timeout=600))
        p = r["pages"][0]; print("   p18 imagem:", sorted(round(d["area_escrita_m2"], 2) for d in p["divisoes"] + p["totais"] if d.get("area_escrita_m2") is not None), "a confirmar", len(p["ilegivel"]), "%.0fs" % p["_segundos"])
finally: keystore.revoke(kid)
PY
curl -s http://127.0.0.1:11437/ponte/estado; echo
nvidia-smi --query-gpu=memory.used --format=csv,noheader
f "FIM (qwen4 no vLLM em produção; cópias em $BK)"
