#!/bin/bash
# /v1/images/generations e /v1/images/edits. Volta atrás se algo falhar.
for i in $(seq 1 120); do case "$(systemctl is-active aurora-noturno.service)" in active|activating) sleep 60;; *) break;; esac; done
for i in $(seq 1 120); do pgrep -f "[i]nstalar_pdf_grande.sh" >/dev/null || break; sleep 30; done   # não instalar ao mesmo tempo que o PDF grande
S=/opt/aurora-img/servico_imagem.py; U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; T=$(date +%Y%m%d%H%M)
echo "== $(date) API de imagens"
cp $S $S.antes_api_$T; cp $U/app.py $U/app.py.antes_img_$T
volta(){ cp $S.antes_api_$T $S; cp $U/app.py.antes_img_$T $U/app.py; systemctl restart aurora-img aurora-gateway; echo "REVERTIDO: $*"; exit 1; }
$PY /root/aplicar_imagens_api.py || volta "patch"
/opt/aurora-img/venv/bin/python -m py_compile $S && (cd /opt/aurora/core && $PY -m py_compile aurora_unified/app.py) || volta "compilação"
$PY -c "import httpx" || volta "httpx em falta no venv do gateway"
systemctl restart aurora-img aurora-gateway; sleep 8
vivo(){ c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); [ "$c" = 200 ] || [ "$c" = 401 ]; }
for i in 1 2 3 4 5 6 7 8; do vivo && break; sleep 3; done; vivo || volta "gateway não arrancou"
set -a; . /etc/aurora/aurora.env; set +a
cd $U && $PY - <<'PY' || volta "teste"
import json, base64, urllib.request, keystore, uuid
tok, kid = keystore.create("teste-imagens", ["chat", "vision"], 10)
H = {"Authorization": "Bearer " + tok}
def post(path, data, ct):
    r = urllib.request.Request("http://127.0.0.1:8790" + path, data, {**H, "Content-Type": ct})
    with urllib.request.urlopen(r, timeout=900) as f: return json.loads(f.read())
try:
    g = post("/v1/images/generations", json.dumps({"prompt": "modern two-storey house, white facade, wood cladding, garden, daylight, architectural photo", "size": "768x512"}).encode(), "application/json")
    img = base64.b64decode(g["data"][0]["b64_json"]); open("/root/teste_gerar.jpg", "wb").write(img); print("generations OK", len(img), "bytes")
    bnd = uuid.uuid4().hex; parts = []
    for k, v in (("prompt", "photorealistic architectural render, evening light, warm interior lights, landscaped garden"), ("size", "768x512"), ("response_format", "b64_json")):
        parts.append(("--%s\r\nContent-Disposition: form-data; name=\"%s\"\r\n\r\n%s\r\n" % (bnd, k, v)).encode())
    parts.append(("--%s\r\nContent-Disposition: form-data; name=\"image\"; filename=\"casa.jpg\"\r\nContent-Type: image/jpeg\r\n\r\n" % bnd).encode() + img + b"\r\n")
    parts.append(("--%s--\r\n" % bnd).encode())
    e = post("/v1/images/edits", b"".join(parts), "multipart/form-data; boundary=" + bnd)
    out = base64.b64decode(e["data"][0]["b64_json"]); open("/root/teste_editar.jpg", "wb").write(out); print("edits OK", len(out), "bytes")
finally:
    keystore.revoke(kid)
PY
echo "== regressão"; bash /root/reg_check4.sh > /root/reg_img.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_img.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || { grep -vE "^\s*(OK|ok|✓|PASS)" /root/reg_img.txt | tail -8 | cut -c1-250; volta "regressão $R"; }
echo "== $(date) FIM_IMG_API"
