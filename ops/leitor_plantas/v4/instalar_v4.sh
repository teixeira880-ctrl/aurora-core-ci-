#!/bin/bash
# Leitor de plantas v4 na GPU: OCR (tesseract) a confirmar a visão nas páginas sem texto, semente fixa, DXF, nomes "I.S.".
# Instala, aplica na rota /v1/plans/read (aceita .dxf), regressão 24/24 e banco; reversão automática se a regressão ou o Conflans falharem.
set -u
PY=/opt/aurora/venv/bin/python; A=/opt/aurora/core/aurora_unified/app.py; T=$(date +%Y%m%d%H%M); L=/opt/aurora-plantas/leitor.py
echo "== dependências"
command -v tesseract >/dev/null || DEBIAN_FRONTEND=noninteractive apt-get install -y -q tesseract-ocr >/dev/null 2>&1
for l in por fra eng; do tesseract --list-langs 2>/dev/null | grep -qx $l || DEBIAN_FRONTEND=noninteractive apt-get install -y -q tesseract-ocr-$l >/dev/null 2>&1; done
tesseract --list-langs 2>/dev/null | grep -xE "por|fra|eng" | tr '\n' ' '; echo
$PY -c "import PIL" 2>/dev/null || $PY -m pip install -q pillow
$PY -c "import ezdxf" 2>/dev/null || $PY -m pip install -q ezdxf
$PY -c "import PIL, ezdxf; print('pillow', PIL.__version__, 'ezdxf', ezdxf.__version__)"
cp $L $L.v3_$T; cp $A $A.antes_v4_$T
cp /root/leitor_plantas4.py $L
volta(){ echo "REVERTER: $*"; cp $L.v3_$T $L; cp $A.antes_v4_$T $A; systemctl restart aurora-gateway; sleep 10; systemctl is-active aurora-gateway; echo FIM_V4; exit 1; }
$PY - "$A" <<'P' || volta "patch"
import sys
f = sys.argv[1]; s = open(f).read()
a = 'if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp"): raise ApiError(400, "invalid_request_error", "only PDF or image files")'
assert s.count(a) == 1
s = s.replace(a, 'if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp", ".dxf"): raise ApiError(400, "invalid_request_error", "only PDF, image or DXF files")')
b = '            L = _leitor_plantas(); import pymupdf\n'
assert s.count(b) == 1
s = s.replace(b, b + '            if ext == ".dxf": return [L.ler_dxf(p)], 1\n')
s = s.replace('"model": "aurora-plantas-v2"', '"model": "aurora-plantas-v4"')
s = s.replace('"Valores transcritos do texto do PDF (fonte=texto_pdf) ou lidos na imagem (fonte=imagem: confirmar). Nenhum cálculo."',
              '"Valores transcritos do texto do PDF/DXF (fonte=texto_pdf/texto_dxf). Páginas sem texto: só se entregam valores lidos igual pelo OCR e pela visão (fonte=imagem); o resto vai para ilegivel (a confirmar). Nenhum cálculo."')
open(f, "w").write(s)
P
$PY -m py_compile $A || volta "compilação"
systemctl restart aurora-gateway; sleep 10
for i in $(seq 1 15); do curl -s -m 3 -o /dev/null -w "%{http_code}" http://127.0.0.1:8790/health | grep -qE "200|401" && break; sleep 2; done
bash /root/reg_check4.sh > /root/reg_v4.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_v4.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || volta "regressão $R"
echo "== banco"
cd /root && $PY -W ignore /root/banco_v4.py || volta "banco v4 (Conflans PDF ou valor errado)"
echo "LEITOR_V4_OK"; echo FIM_V4
