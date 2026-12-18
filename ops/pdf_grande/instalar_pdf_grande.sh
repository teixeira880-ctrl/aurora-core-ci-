#!/bin/bash
# Espera o ciclo noturno acabar (não reinicia o gateway a meio dele), instala, testa com um PDF de ~20 MB e corre a regressão.
echo "== $(date) à espera do ciclo noturno"
for i in $(seq 1 300); do case "$(systemctl is-active aurora-noturno.service)" in active|activating|reloading) sleep 60;; *) break;; esac; done
echo "== $(date) instalar PDF grande"
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; $PY -c "import fitz" 2>/dev/null || TMPDIR=/scratch PIP_CACHE_DIR=/scratch/pipcache $PY -m pip install -q pymupdf || { echo ERRO_PYMUPDF; exit 1; }
 E=/etc/aurora/aurora.env; T=$(date +%Y%m%d%H%M)
cp $U/app.py $U/app.py.antes_pdf_$T; cp $U/orchestrator.py $U/orchestrator.py.antes_pdf_$T; cp $E $E.antes_pdf_$T; chmod 600 $E.antes_pdf_$T
volta(){ echo "-- registos do gateway:"; journalctl -u aurora-gateway --since "-5 min" --no-pager | tail -30 | cut -c1-250; cp $U/app.py.antes_pdf_$T $U/app.py; cp $U/orchestrator.py.antes_pdf_$T $U/orchestrator.py; cp $E.antes_pdf_$T $E; systemctl restart aurora-gateway; echo "REVERTIDO: $*"; exit 1; }
$PY /root/aplicar_pdf_grande.py || volta "patch"
cd /opt/aurora/core && $PY -m py_compile aurora_unified/app.py aurora_unified/orchestrator.py || volta "compilação"
B=$(grep -oP '^AUA_MAX_BODY=\K[0-9]+' $E || echo 0); echo "AUA_MAX_BODY atual: $B"
if [ "$B" -lt 60000000 ]; then grep -q '^AUA_MAX_BODY=' $E && sed -i 's/^AUA_MAX_BODY=.*/AUA_MAX_BODY=60000000/' $E || echo 'AUA_MAX_BODY=60000000' >> $E; fi
systemctl restart aurora-gateway; sleep 6
vivo(){ c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); [ "$c" = 200 ] || [ "$c" = 401 ]; }
for i in 1 2 3 4 5 6 7 8; do vivo && break; sleep 3; done; vivo || volta "gateway não arrancou"; sleep 15
set -a; . $E; set +a
cd $U && $PY - <<'PY' || volta "teste PDF grande"
import json, os, base64, urllib.request, keystore, fitz
d = fitz.open()
for i in range(30):
    p = d.new_page(); p.insert_text((72, 72), "Pagina %d - Rua da Fonte 8B, Ponta Delgada" % (i + 1), fontsize=14)
    pix = fitz.Pixmap(fitz.csRGB, 500, 450, os.urandom(500 * 450 * 3), False); p.insert_image(fitz.Rect(72, 100, 500, 500), pixmap=pix)
raw = d.tobytes(); print("PDF de teste: %.1f MB" % (len(raw) / 1e6))
tok, kid = keystore.create("teste-pdf", ["chat", "orchestrate", "files", "documents"], 10)
try:
    b = json.dumps({"input": "Quantas páginas tem e qual é a morada?", "files": [{"filename": "teste.pdf", "data_base64": base64.b64encode(raw).decode()}]}).encode()
    r = urllib.request.Request("http://127.0.0.1:8790/v1/aurora/run", b, {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    with urllib.request.urlopen(r, timeout=600) as f: j = json.loads(f.read())
    pc = (j.get("document") or {}).get("page_count"); print("páginas lidas:", pc, "| estado:", j.get("status"), "|", str(j.get("answer"))[:150].replace("\n", " "))
    assert pc == 30
finally:
    keystore.revoke(kid)
PY
echo "== regressão"; bash /root/reg_check4.sh > /root/reg_pdf.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_pdf.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || { grep -vE "^\s*(OK|ok|✓|PASS)" /root/reg_pdf.txt | tail -10 | cut -c1-250; volta "regressão $R"; }
echo "== $(date) FIM_PDF"
