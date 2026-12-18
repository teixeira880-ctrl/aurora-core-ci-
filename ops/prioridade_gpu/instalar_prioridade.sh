#!/bin/bash
set -u
D=/opt/aurora/core/aurora_unified; V=/opt/aurora-video/servico_video.py; B=/root/backup_prioridade_$(date +%Y%m%d%H%M)
mkdir -p $B && cp $D/lane.py $D/extras.py $D/app.py $V $B/ && echo "backup $B"
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
/opt/aurora/venv/bin/python3 /root/aplicar_prioridade.py $D $V && /opt/aurora/venv/bin/python3 -m py_compile $D/lane.py $D/extras.py $D/app.py && /opt/aurora-video/venv/bin/python -m py_compile $V \
  || { echo FALHA_PATCH; cp $B/lane.py $B/extras.py $B/app.py $D/; cp $B/servico_video.py $V; exit 1; }
systemctl restart aurora-gateway; sleep 8
# vídeo: só reinicia se não estiver a gerar (modelo fora da GPU = parado há 10 min)
VP=$(systemctl show -p MainPID --value aurora-video); for i in $(seq 1 60); do
  MEM=$(nvidia-smi --query-compute-apps=pid,used_memory --format=csv,noheader,nounits | awk -F', ' -v p=$VP '$1==p{print $2}'); MEM=${MEM:-0}
  [ "$MEM" -lt 3000 ] && { systemctl restart aurora-video; echo "aurora-video reiniciado (estava parado)"; break; }
  echo "vídeo a trabalhar ($MEM MiB), espero"; sleep 30; done
sleep 3; systemctl is-active aurora-video aurora-gateway
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import json, time, threading, urllib.request, keystore
tok, kid = keystore.create("teste-prioridade", ["chat", "orchestrate"], 30)
H = {"Content-Type": "application/json", "Authorization": "Bearer " + tok}
def post(rota, d, t=300):
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790" + rota, json.dumps(d).encode(), H), timeout=t))
res = {}
def conversa():
    t = time.time(); post("/v1/chat/completions", {"model": "aurora-pro", "messages": [{"role": "user", "content": "Explica em 6 frases o que é uma laje aligeirada."}], "max_tokens": 400}); res["conversa"] = time.time() - t
def imagem():
    time.sleep(0.5); t = time.time(); post("/v1/images/generations", {"prompt": "casa moderna em construção, fotografia", "size": "1024x1024"}); res["imagem"] = time.time() - t
try:
    a, b = threading.Thread(target=conversa), threading.Thread(target=imagem); a.start(); b.start(); a.join(); b.join()
    print("conversa %.1fs | imagem (começou 0,5 s depois) %.1fs — a imagem esperou pela conversa: %s" % (res.get("conversa", -1), res.get("imagem", -1), res.get("imagem", 0) + 0.5 >= res.get("conversa", 99)))
finally: keystore.revoke(kid)
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"
else echo "== REGRESSAO_FALHOU: reverter"; cp $B/lane.py $B/extras.py $B/app.py $D/; cp $B/servico_video.py $V; systemctl restart aurora-gateway aurora-video; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; fi
