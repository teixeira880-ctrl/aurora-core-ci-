#!/bin/bash
# Rota POST /v1/plans/read no gateway da Aurora (scope "plans"): leitor de plantas v2 (texto exato do PDF + escala pelas cotas + visão qwen4 + JSON Schema).
# Cópia + compilação + reinício + regressão 24/24 + teste no Conflans; reversão automática se algo falhar.
set -u
A=/opt/aurora/core/aurora_unified/app.py; T=$(date +%Y%m%d%H%M); PY=/opt/aurora/venv/bin/python
cp /root/leitor_plantas2.py /opt/aurora-plantas/leitor.py
cp $A $A.antes_plantas_$T
$PY - "$A" <<'P' || { echo PATCH_FALHOU; cp $A.antes_plantas_$T $A; exit 1; }
import sys, re
f = sys.argv[1]; s = open(f).read(); assert "/v1/plans/read" not in s
a1 = '("POST", "/v1/aurora/run"): "orchestrate"'
assert s.count(a1) == 1, "ROUTES"
s = s.replace(a1, a1 + ', ("POST", "/v1/plans/read"): "plans"')
m = re.search(r'UPLOAD = \{([^}]*)\}', s); assert m, "UPLOAD"
s = s.replace(m.group(0), 'UPLOAD = {' + m.group(1) + ', "/v1/plans/read"}')
a2 = '@app.post("/v1/aurora/run")'
assert s.count(a2) == 1, "aurora/run"
bloco = '''_PLANTAS_SEM = None
def _leitor_plantas():
    import importlib.util as _u
    sp = _u.spec_from_file_location("aurora_leitor_plantas", "/opt/aurora-plantas/leitor.py"); m = _u.module_from_spec(sp); sp.loader.exec_module(m); return m


@app.post("/v1/plans/read")
async def plans_read(request: Request):
    """Leitura de plantas: {"file": {"filename", "data_base64"}, "pages": [1, 2] opcional}. Devolve uma leitura validada por página."""
    global _PLANTAS_SEM
    import asyncio as _aio, base64 as _b64, tempfile as _tf, os as _os, time as _t
    c = _ctx(request); b = await _json(request); f = b.get("file") or {}
    if not f.get("data_base64"): raise ApiError(400, "invalid_request_error", "file.data_base64 is required")
    nome = str(f.get("filename") or "planta.pdf"); ext = _os.path.splitext(nome)[1].lower() or ".pdf"
    if ext not in (".pdf", ".png", ".jpg", ".jpeg", ".webp"): raise ApiError(400, "invalid_request_error", "only PDF or image files")
    try: raw = _b64.b64decode(f["data_base64"], validate=False)
    except Exception: raise ApiError(400, "invalid_request_error", "invalid base64")
    if len(raw) > 60_000_000: raise ApiError(413, "invalid_request_error", "file too large")
    pags = b.get("pages")
    if _PLANTAS_SEM is None: _PLANTAS_SEM = _aio.Semaphore(1)
    t0 = _t.time()
    with _tf.TemporaryDirectory() as d:
        p = _os.path.join(d, "f" + ext); open(p, "wb").write(raw)
        def run():
            L = _leitor_plantas(); import pymupdf
            doc = pymupdf.open("pdf", pymupdf.open(p).convert_to_pdf()) if ext != ".pdf" else pymupdf.open(p)
            idx = [int(x) - 1 for x in pags] if isinstance(pags, list) and pags else list(range(len(doc)))
            idx = [i for i in idx if 0 <= i < len(doc)][:60]
            return [L.ler_pagina(doc, i) for i in idx], len(doc)
        async with _PLANTAS_SEM:
            paginas, total = await _aio.to_thread(run)
    return JSONResponse({"object": "plans.reading", "model": "aurora-plantas-v2", "filename": nome, "page_count": total,
                         "pages": paginas, "seconds": round(_t.time() - t0, 1),
                         "rules": "Valores transcritos do texto do PDF (fonte=texto_pdf) ou lidos na imagem (fonte=imagem: confirmar). Nenhum cálculo."},
                        headers={"X-Request-Id": c["rid"]})


'''
s = s.replace(a2, bloco + a2)
open(f, "w").write(s)
P
$PY -m py_compile $A || { echo COMPILACAO_FALHOU; cp $A.antes_plantas_$T $A; exit 1; }
volta(){ echo "REVERTER: $*"; cp $A.antes_plantas_$T $A; systemctl restart aurora-gateway; sleep 8; systemctl is-active aurora-gateway; exit 1; }
systemctl restart aurora-gateway; sleep 10
for i in $(seq 1 15); do curl -s -m 3 -o /dev/null -w "%{http_code}" http://127.0.0.1:8790/health | grep -q 200 && break; sleep 2; done
echo "== regressão"
bash /root/reg_check4.sh > /root/reg_plantas.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_plantas.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || { tail -8 /root/reg_plantas.txt | cut -c1-200; volta "regressão $R"; }
echo "== teste da rota no Conflans (p17, p18, p19)"
set -a; . /etc/aurora/aurora.env; set +a
cd /opt/aurora/core/aurora_unified && $PY -W ignore - <<'P' || volta "teste da rota"
import json, base64, time, urllib.request, keystore
k, kid = keystore.create(label="teste-rota-plantas-temp", scopes=["plans"], rate_chat=10)
try:
    b64 = base64.b64encode(open("/scratch/banco_plantas/originais/Conflans_PC.pdf", "rb").read()).decode()
    t = time.time()
    r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/plans/read", json.dumps({"file": {"filename": "Conflans_PC.pdf", "data_base64": b64}, "pages": [17, 18, 19]}).encode(),
              {"Content-Type": "application/json", "Authorization": "Bearer " + k}), timeout=600))
    ref = {17: [280.3, 10.61, 14.4, 6.6, 3.43], 18: sorted([15.1, 10.2, 4.47, 29.98, 12.23, 5.4, 31.49, 3.18, 1.22, 3.35, 31.49, 1.22, 15.1, 10.2, 4.47, 3.35, 47.61, 65.83, 65.83]),
           19: sorted([14.09, 9.89, 4.29, 29.1, 11.63, 5.4, 28.55, 3.18, 1.22, 3.25, 28.55, 1.22, 14.09, 9.89, 4.29, 3.25, 46.13, 59.52, 61.29])}
    ok = True
    for p in r["pages"]:
        v = sorted(round(d["area_escrita_m2"], 2) for d in p["divisoes"] + p["totais"] if d.get("area_escrita_m2") is not None)
        certo = v == sorted(ref[p["pagina"]]) and p["escala"]["valor"] == 100
        ok &= certo; print("  p%d: %d valores, escala %s, %s, %.1fs" % (p["pagina"], len(v), p["escala"]["valor"], "CERTO" if certo else "DIFERENTE %s" % v, p["_segundos"]))
    print("  total %.1fs" % (time.time() - t)); assert ok
finally:
    keystore.revoke(kid)
P
echo "ROTA_PLANTAS_OK (cópia: $A.antes_plantas_$T)"
