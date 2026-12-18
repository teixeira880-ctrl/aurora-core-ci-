#!/bin/bash
# Ollama: 1 → 3 pedidos em paralelo (drop-in systemd). Mede antes/depois com 6 pedidos simultâneos; reverte se a memória
# passar 76 GB, se a regressão não der 24/24 ou se ficar mais lento.
set -u
F=/etc/systemd/system/ollama.service.d/zz-paralelo.conf; N=${1:-3}
carregar(){ for m in qwen4:latest aurora-4b:latest; do curl -s -m 300 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":-1}" >/dev/null; done; }
medir(){ /opt/aurora/venv/bin/python - <<'P'
import json, time, urllib.request, concurrent.futures as cf
def um(i):
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps({"model": "qwen4:latest", "stream": False, "think": False,
        "messages": [{"role": "user", "content": "Explica em 5 frases o que é uma laje aligeirada (pedido %d)." % i}], "options": {"num_predict": 200, "temperature": 0}}).encode(),
        {"Content-Type": "application/json"}), timeout=600))
    return time.time() - t
t = time.time()
with cf.ThreadPoolExecutor(6) as ex: ts = sorted(ex.map(um, range(6)))
print("6 pedidos simultâneos: total %.1fs, cada um mediana %.1fs, máx %.1fs" % (time.time() - t, ts[3], ts[-1]))
P
}
echo "== antes (paralelo atual)"; systemctl show ollama -p Environment --value | tr ' ' '\n' | grep PARALLEL
nvidia-smi --query-gpu=memory.used --format=csv,noheader; A=$(medir); echo "$A"
mkdir -p /etc/systemd/system/ollama.service.d; printf "[Service]\nEnvironment=OLLAMA_NUM_PARALLEL=%s\n" $N > $F
systemctl daemon-reload; systemctl restart ollama; sleep 8; carregar
MEM=$(nvidia-smi --query-gpu=memory.used --format=csv,noheader,nounits | head -1); echo "== depois (paralelo $N): memória $MEM MiB"; ollama ps
D=$(medir); echo "$D"
bash /root/reg_check4.sh > /root/reg_par.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_par.txt | tail -1); echo "regressão: $R"
ta=$(echo "$A" | grep -oE "total [0-9.]+" | grep -oE "[0-9.]+"); td=$(echo "$D" | grep -oE "total [0-9.]+" | grep -oE "[0-9.]+")
if [ "$MEM" -gt 76000 ] || [ "$R" != "24/24" ] || [ "$(echo "$td > $ta" | bc)" = 1 ]; then
  rm -f $F; systemctl daemon-reload; systemctl restart ollama; sleep 8; carregar; echo "REVERTIDO (mem $MEM, regressão $R, $ta s → $td s)"
else echo "PARALELO_OK ($ta s → $td s)"; fi
echo FIM_PAR
