#!/bin/bash
# Serviço aurora-l2r (127.0.0.1:8795) + /v1/videos com o modelo aurora-arch-l2r. Backup, regressão 24/24 obrigatória, reversão automática.
set -u
D=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M); B=/root/backup_l2r_$T
[ -f /opt/aurora-ltx/modelos/l2r/ltx-2.5-22b-ic-lora-layout-to-render-1.0.safetensors ] || { echo FALHA_SEM_PESOS; exit 1; }
ss -ltn | grep -q ':8795 ' && ! systemctl is-active --quiet aurora-l2r && { echo FALHA_PORTA_8795_OCUPADA; exit 1; }
mkdir -p $B && cp $D/app.py $B/ && echo "backup em $B"
cp /root/servico_l2r.py /opt/aurora-ltx/servico_l2r.py
cat > /etc/systemd/system/aurora-l2r.service <<'U'
[Unit]
Description=Aurora video fotorrealista a partir do layout 3D (LTX-2.5 + Layout to Render) 127.0.0.1:8795
After=network.target aurora-img.service
[Service]
Environment=PYTHONUNBUFFERED=1 L2R_OFFLOAD=cpu
ExecStart=/usr/bin/python3 /opt/aurora-ltx/servico_l2r.py
Restart=always
RestartSec=10
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload; systemctl enable --now aurora-l2r; sleep 3
curl -sf -m 5 http://127.0.0.1:8795/saude || { echo FALHA_SERVICO; journalctl -u aurora-l2r -n 20 --no-pager; systemctl disable --now aurora-l2r; exit 1; }; echo
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
/opt/aurora/venv/bin/python3 /root/aplicar_l2r_api.py $D || { echo FALHA_APLICAR; cp $B/app.py $D/; exit 1; }
/opt/aurora/venv/bin/python3 -m py_compile $D/app.py || { echo FALHA_SINTAXE; cp $B/app.py $D/; exit 1; }
systemctl restart aurora-gateway; sleep 8
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24|FALH|FAIL" | tail -3
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"
else echo "== REGRESSAO_FALHOU: reverter"; cp $B/app.py $D/; systemctl restart aurora-gateway; systemctl disable --now aurora-l2r; sleep 8; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; exit 1; fi
echo "== teste ponta a ponta pela API (como o ConstruPilot)"
cd $D && set -a && . /etc/aurora/aurora.env && set +a && /opt/aurora/venv/bin/python3 - <<'P'
import json, time, uuid, urllib.request, keystore
tok, kid = keystore.create("teste-l2r", ["orchestrate"], 30)
try:
    bd = uuid.uuid4().hex; partes = []
    for k, v in (("model", "aurora-arch-l2r"), ("prompt", "Single-storey house, white rendered walls, red clay tile roof, wooden door, late-afternoon light, slow camera orbit"), ("size", "1280x704")):
        partes.append(f'--{bd}\r\nContent-Disposition: form-data; name="{k}"\r\n\r\n{v}\r\n'.encode())
    partes.append(f'--{bd}\r\nContent-Disposition: form-data; name="layout_video"; filename="layout.mp4"\r\nContent-Type: video/mp4\r\n\r\n'.encode() + open("/root/l2r/layout_casa.mp4", "rb").read() + b"\r\n")
    partes.append(f"--{bd}--\r\n".encode())
    H = {"Authorization": "Bearer " + tok}
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/videos", b"".join(partes), {**H, "Content-Type": "multipart/form-data; boundary=" + bd}), timeout=120))
    print("criado:", r); t = time.time()
    while time.time() - t < 1500:
        e = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/videos/" + r["id"], headers=H), timeout=30))
        if e["status"] in ("completed", "failed"): break
        time.sleep(10)
    print("estado final:", e, "em", int(time.time() - t), "s")
    if e["status"] == "completed":
        v = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/videos/" + r["id"] + "/content", headers=H), timeout=120).read()
        open("/root/l2r/api_final.mp4", "wb").write(v); print("mp4 pela API:", len(v), "bytes")
finally: keystore.revoke(kid)
P
