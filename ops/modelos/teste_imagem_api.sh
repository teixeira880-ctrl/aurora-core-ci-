#!/bin/bash
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python
set -a; . /etc/aurora/aurora.env; set +a
cd $U && $PY - <<'PY'
import keystore
for k in keystore.list_keys():
    if k["id"] == "50b1227c9078":
        novas = list(dict.fromkeys(list(k.get("scopes") or []) + [s for s in ("vision", "files", "documents", "plans") if s in __import__("config").SCOPES]))
        keystore.update(k["id"], actor="claude", scopes=novas)
        print("chave", k["id"], k.get("label"), "permissões agora:", keystore.get(k["id"]).get("scopes"))
PY
echo "== pedidos com erro 400/403 de hoje (motivo)"
journalctl -u aurora-gateway --since today --no-pager 2>/dev/null | grep -E '" (400|403|413) ' | grep -oE '(POST|GET) [^ ]+ [^"]*" (400|403|413)' | sort | uniq -c | sort -rn | head -8
grep -h '"s": 4' /var/lib/aurora/data/usage/usage-2026-12-11.jsonl 2>/dev/null | python3 -c "
import sys,json,collections; c=collections.Counter()
for l in sys.stdin:
    r=json.loads(l); c[(r.get('k'),r.get('s'),r.get('p'))]+=1
for k,n in c.most_common(10): print(k,n)"
echo "== teste de ponta a ponta: imagem pela API (/v1/chat/completions e /v1/messages)"
$PY - <<'PY'
import base64, io, json, os, time, urllib.request, urllib.error
from PIL import Image, ImageDraw, ImageFont
im = Image.new("RGB", (1000, 600), "white"); d = ImageDraw.Draw(im)
try: f = ImageFont.truetype("/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf", 46)
except Exception: f = ImageFont.load_default()
d.rectangle([50, 50, 950, 550], outline="black", width=6); d.line([500, 50, 500, 550], fill="black", width=4)
d.text((120, 270), "COZINHA 14,2 m2", fill="black", font=f); d.text((560, 270), "SALA 28,5 m2", fill="black", font=f)
b = io.BytesIO(); im.save(b, "PNG"); b64 = base64.b64encode(b.getvalue()).decode()
import sys; sys.path.insert(0, "/opt/aurora/core/aurora_unified"); import keystore
_c = keystore.create(label="teste-imagem-temporario", scopes=["chat", "vision"], rate_chat=10)
key, _kid = _c

def chama(url, corpo):
    t = time.time(); rq = urllib.request.Request("http://127.0.0.1:8790" + url, json.dumps(corpo).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + key, "x-api-key": key, "anthropic-version": "2023-06-01"})
    try:
        r = json.load(urllib.request.urlopen(rq, timeout=300)); return r, time.time() - t
    except urllib.error.HTTPError as e: return {"erro": e.code, "msg": e.read()[:200].decode("utf-8", "replace")}, time.time() - t
q = "Que divisões e áreas tem esta planta? Responde numa linha."
r, s = chama("/v1/chat/completions", {"model": "aurora-pro", "messages": [{"role": "user", "content": [{"type": "text", "text": q}, {"type": "image_url", "image_url": {"url": "data:image/png;base64," + b64}}]}]})
t = r.get("choices", [{}])[0].get("message", {}).get("content") if "choices" in r else r
print("OpenAI  %.1fs:" % s, str(t)[:200]); print("IMG_OPENAI:", "PASSOU" if "choices" in r and "28" in str(t) and "14" in str(t) else "FALHOU")
r, s = chama("/v1/messages", {"model": "aurora-pro", "max_tokens": 300, "messages": [{"role": "user", "content": [{"type": "image", "source": {"type": "base64", "media_type": "image/png", "data": b64}}, {"type": "text", "text": q}]}]})
t = r.get("content", [{}])[0].get("text") if "content" in r else r
print("Anthropic %.1fs:" % s, str(t)[:200]); print("IMG_ANTHROPIC:", "PASSOU" if "content" in r and "28" in str(t) else "FALHOU")
keystore.revoke(_kid, actor="claude"); print("chave temporária revogada")
PY
nvidia-smi --query-gpu=memory.used,memory.free --format=csv,noheader; ollama ps | head -6
