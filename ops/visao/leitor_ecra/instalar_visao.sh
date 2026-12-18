#!/bin/bash
# Leitor de documentos (PaddleOCR-VL-1.6) + leitor de ecrãs (GUI-Owl-1.5-8B) em produção.
# Modelos e venv no disco principal (o /scratch é temporário). Backup, testes reais, regressão 24/24, reversão automática.
set -u
V=/opt/aurora-visao; D=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M); B=/root/backup_visao_$T
mkdir -p $B $V/modelos && cp $D/orchestrator.py $D/app.py $B/ && echo "backup $B"
export PIP_CACHE_DIR=/scratch/pipcache TMPDIR=/scratch/tmp
for m in PaddleOCR-VL-1.6 GUI-Owl-1.5-8B-Instruct; do
  [ -f $V/modelos/$m/config.json ] || rsync -a --exclude .cache /scratch/visao_modelos/$m/ $V/modelos/$m/
done; du -sh $V/modelos/*
if [ ! -x $V/venv/bin/python ]; then
  python3 -m venv $V/venv && $V/venv/bin/pip install -q --upgrade pip
  $V/venv/bin/pip install -q torch torchvision --index-url https://download.pytorch.org/whl/cu124
  $V/venv/bin/pip install -q "transformers==5.27.1" accelerate pillow einops sentencepiece safetensors
fi
$V/venv/bin/python -c "import torch,transformers;print('venv ok torch',torch.__version__,'tf',transformers.__version__)" || { echo FALHA_VENV; exit 1; }
cp /root/servico_visao.py $V/servico_visao.py
ss -ltn | grep -q '127.0.0.1:8796 ' && ! systemctl is-active --quiet aurora-visao && { echo "FALHA: porta 8796 ocupada"; exit 1; }
cat > /etc/systemd/system/aurora-visao.service <<'U'
[Unit]
Description=Aurora leitor de documentos e ecras (PaddleOCR-VL + GUI-Owl)
After=network.target
[Service]
Environment=HF_HUB_OFFLINE=1
Environment=HF_HOME=/opt/aurora-visao/hf
Environment=PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
ExecStart=/opt/aurora-visao/venv/bin/python /opt/aurora-visao/servico_visao.py
Restart=always
RestartSec=5
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload && systemctl enable --now aurora-visao && systemctl restart aurora-visao; sleep 6
curl -s http://127.0.0.1:8796/; echo
# teste direto do serviço
/opt/aurora/venv/bin/python3 - <<'P'
import base64, json, urllib.request, time, fitz
def post(rota, d, t=300):
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8796" + rota, json.dumps(d).encode(), {"Content-Type": "application/json"}), timeout=t))
png = fitz.open("/root/vis/digitalizado.pdf")[0].get_pixmap(dpi=200).tobytes("png")
d = post("/ocr", {"imagem_base64": base64.b64encode(png).decode()}); t = d.get("texto", "")
print("servico /ocr", d.get("tempo_s"), "s | total certo:", "25 853,40" in t, "| artigos:", sum(a in t for a in ("1.1", "1.2", "2.1", "3.4", "4.2")), "/5")
d = post("/ecra", {"imagem_base64": base64.b64encode(open("/root/vis/ecra_scaleway.jpg", "rb").read()).decode(), "pergunta": "Que tamanho tem o volume no campo? Responde só com o número."})
print("servico /ecra", d.get("tempo_s"), "s |", d.get("resposta", "")[:80].replace("\n", " "))
P
# gateway
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
/opt/aurora/venv/bin/python3 /root/aplicar_visao.py $D && /opt/aurora/venv/bin/python3 -m py_compile $D/orchestrator.py $D/app.py || { echo FALHA_PATCH; cp $B/orchestrator.py $B/app.py $D/; exit 1; }
systemctl restart aurora-gateway; sleep 8
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import base64, json, urllib.request, keystore
tok, kid = keystore.create("teste-visao", ["orchestrate", "documents", "vision", "chat", "files"], 30)
def post(rota, d, t=400):
    r = urllib.request.Request("http://127.0.0.1:8790" + rota, json.dumps(d).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    try: return json.load(urllib.request.urlopen(r, timeout=t))
    except urllib.error.HTTPError as e: return {"http": e.code, "erro": e.read()[:300].decode("utf-8", "replace")}
try:
    pdf = base64.b64encode(open("/root/vis/digitalizado.pdf", "rb").read()).decode()
    d = post("/v1/aurora/run", {"input": "Qual é o total do auto de medição?", "files": [{"data_base64": pdf, "filename": "auto7.pdf"}]})
    print("gateway PDF digitalizado:", str(d.get("answer") or d)[:300].replace("\n", " "))
    print("  limites:", [x for x in (d.get("limits") or []) if "PaddleOCR" in x or "OCR" in x][:2])
    img = base64.b64encode(open("/root/vis/ecra_explorador.jpg", "rb").read()).decode()
    d = post("/v1/aurora/screen", {"image_base64": img, "question": "Onde clico para atualizar a pasta? Responde em JSON {x,y}."})
    print("gateway /v1/aurora/screen:", json.dumps(d, ensure_ascii=False)[:300])
finally:
    keystore.revoke(kid); print("chave de teste revogada")
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"
else
  echo "== REGRESSAO_FALHOU: reverter gateway"; cp $B/orchestrator.py $B/app.py $D/; systemctl restart aurora-gateway; sleep 8
  bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1
fi
