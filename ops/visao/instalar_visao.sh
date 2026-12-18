#!/bin/bash
# Imagens e ficheiros nas rotas OpenAI/Anthropic da Aurora (modelo de visão local). Volta atrás sozinho se algo falhar.
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python; T=$(date +%Y%m%d%H%M)
echo "== $(date) instalar visão nas rotas compatíveis"
cp $U/app.py $U/app.py.antes_visao_$T
cp /root/visao_chat.py $U/visao_chat.py
$PY /root/aplicar_visao.py || { echo ERRO_PATCH; exit 1; }
cd /opt/aurora/core && $PY -m py_compile aurora_unified/app.py aurora_unified/visao_chat.py || { cp $U/app.py.antes_visao_$T $U/app.py; echo ERRO_COMPILA_REVERTIDO; exit 1; }
$PY -c "import fitz" 2>/dev/null && echo "pdf: fitz ok" || { $PY -c "import pypdf" 2>/dev/null && echo "pdf: pypdf ok" || echo "pdf: SEM LEITOR (instalar pymupdf)"; }
systemctl restart aurora-gateway; sleep 6
vivo(){ c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); [ "$c" = 200 ] || [ "$c" = 401 ]; }
for i in 1 2 3 4 5 6 7 8; do vivo && break; sleep 3; done
vivo || { cp $U/app.py.antes_visao_$T $U/app.py; systemctl restart aurora-gateway; echo ERRO_GATEWAY_REVERTIDO; exit 1; }
echo "gateway: ok"
# rota responde (sem chave → 401, não 500)
echo "sem chave: HTTP $(curl -s -o /dev/null -w '%{http_code}' -m 5 -X POST localhost:8790/v1/chat/completions -H 'Content-Type: application/json' -d '{"messages":[{"role":"user","content":[{"type":"text","text":"x"}]}]}')"
# teste real do motor de visão com uma imagem gerada (texto conhecido)
cd $U && $PY - <<'PY'
import base64, io, asyncio
from PIL import Image, ImageDraw, ImageFont
im = Image.new("RGB", (900, 400), "white"); d = ImageDraw.Draw(im)
try: f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 64)
except Exception: f = ImageFont.load_default()
d.rectangle([40, 40, 860, 360], outline="black", width=6); d.text((90, 150), "SALA 24,5 m2", fill="black", font=f)
b = io.BytesIO(); im.save(b, "PNG"); u = "data:image/png;base64," + base64.b64encode(b.getvalue()).decode()
import visao_chat
r = asyncio.run(visao_chat.openai({"messages": [{"role": "user", "content": [{"type": "text", "text": "Que texto está escrito nesta planta? Responde só com o texto."}, {"type": "image_url", "image_url": {"url": u}}]}]}, "teste"))
t = r["choices"][0]["message"]["content"]; print("VISAO_RESPOSTA:", t[:200])
print("VISAO_TESTE:", "PASSOU" if "24" in t and "SALA" in t.upper() else "FALHOU")
PY
echo "== regressão"
bash /root/reg_check3.sh 2>&1 | grep -E "RESULTADO|FALHA"
echo "== $(date) FIM_VISAO"
