"""Liga o serviço aurora-visao (127.0.0.1:8796) ao orquestrador e ao gateway. Idempotente.
- orchestrator.py: páginas de PDF sem texto nativo -> PaddleOCR-VL (até 8 páginas / 240 s); imagens: OCR PaddleOCR-VL antes do OCR antigo (só inglês).
  Se o serviço falhar, tudo continua como antes.
- app.py: POST /v1/aurora/screen (scope vision) {image_base64, question} -> {answer, model, coordinates:"0-1000"} via GUI-Owl.
Uso: python3 aplicar_visao.py /opt/aurora/core/aurora_unified"""
import sys, pathlib, re
D = pathlib.Path(sys.argv[1])
o = D / "orchestrator.py"; s = o.read_text(encoding="utf-8")
HELP = '''

VISAO = "http://127.0.0.1:8796"


def _visao_post(rota, dados, timeout):
    import urllib.request
    req = urllib.request.Request(VISAO + rota, json.dumps(dados).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(req, timeout=timeout) as r: return json.load(r)


async def _visao_ocr(img_bytes, tarefa="ocr", timeout=90):
    """Texto de uma imagem pelo PaddleOCR-VL (multilíngue). Devolve "" se o serviço não estiver disponível."""
    import asyncio
    try:
        d = await asyncio.to_thread(_visao_post, "/ocr", {"imagem_base64": base64.b64encode(img_bytes).decode(), "tarefa": tarefa}, timeout)
        return (d.get("texto") or "").strip()
    except Exception:
        return ""


async def _ocr_digitalizadas(run, raw, pages, maxpag=8, orcamento=150):
    """Páginas sem texto nativo: PaddleOCR-VL. O OCR anterior do worker fica quando este falha ou excede o orçamento."""
    vazias = [p for p in pages if not (p.get("native_text") or "").strip()]
    if not vazias: return
    import asyncio, fitz
    try: src = fitz.open(stream=raw, filetype="pdf")
    except Exception: return
    base0 = min(p["page"] for p in pages) == 0; t0 = time.time(); feitas = 0
    for p in vazias[:maxpag]:
        if time.time() - t0 > orcamento: break
        i = p["page"] if base0 else p["page"] - 1
        if not 0 <= i < src.page_count: continue
        png = await asyncio.to_thread(lambda i=i: src[i].get_pixmap(dpi=200).tobytes("png"))
        txt = await _visao_ocr(png)
        if txt and (len(txt) >= 20 or not (p.get("ocr_text") or "").strip()):
            p["ocr_text"] = txt; p["ocr_engine"] = "paddleocr-vl-1.6"; p.pop("ocr_mean_confidence", None); feitas += 1
    if feitas: run.limits.append("%d página(s) digitalizada(s) lidas pelo PaddleOCR-VL (multilíngue, tabelas)." % feitas)
    if len(vazias) > feitas: run.limits.append("%d página(s) digitalizada(s) ficaram com o OCR antigo (só inglês)." % (len(vazias) - feitas))
'''
if "_ocr_digitalizadas" not in s:
    rep = [
        ('    doc = await _ler_pdf(run, raw, opts)\n    pages = doc["pages"]\n',
         '    doc = await _ler_pdf(run, raw, opts)\n    pages = doc["pages"]\n    await _ocr_digitalizadas(run, raw, pages)\n'),
        ('async def s_image_ocr_only(run, raw, text, opts, out):\n    try:\n        ocr = await run.worker("ocr", "ocr.read", data=worker_client.enc(raw), layout="auto")\n    except ApiError:\n        ocr = {"status": "error", "text": ""}\n',
         'async def s_image_ocr_only(run, raw, text, opts, out):\n    vtxt = await _visao_ocr(raw)\n    if vtxt: ocr = {"status": "observed", "text": vtxt, "engine": "paddleocr-vl-1.6"}\n    else:\n      try:\n        ocr = await run.worker("ocr", "ocr.read", data=worker_client.enc(raw), layout="auto")\n      except ApiError:\n        ocr = {"status": "error", "text": ""}\n'),
        ('    run.limits.append("OCR só em inglês; texto noutras línguas pode degradar.")\n    sysx = opts.get("system")',
         '    if not ocr.get("engine"): run.limits.append("OCR só em inglês; texto noutras línguas pode degradar.")\n    sysx = opts.get("system")'),
        ('        ocr = await run.worker("ocr", "ocr.read", data=worker_client.enc(raw), layout="auto")\n        out["ocr"] = {"status": ocr["status"], "text": ocr.get("text", "")}\n        if vis["status"]',
         '        vtxt = await _visao_ocr(raw)\n        ocr = {"status": "observed", "text": vtxt, "engine": "paddleocr-vl-1.6"} if vtxt else await run.worker("ocr", "ocr.read", data=worker_client.enc(raw), layout="auto")\n        out["ocr"] = {"status": ocr["status"], "text": ocr.get("text", "")}\n        if vis["status"]'),
        ('            run.limits.append("OCR só em inglês; texto noutras línguas pode degradar.")\n    out["status"] = "completed" if vis["status"]',
         '            if not ocr.get("engine"): run.limits.append("OCR só em inglês; texto noutras línguas pode degradar.")\n    out["status"] = "completed" if vis["status"]'),
        ('\n\nasync def _ler_pdf(run, raw, opts):', HELP + '\n\nasync def _ler_pdf(run, raw, opts):'),
    ]
    for a, b in rep:
        n = s.count(a)
        if n != 1: sys.exit("FALHA orchestrator: %d x %r" % (n, a[:80]))
        s = s.replace(a, b)
    o.write_text(s, encoding="utf-8"); print("orchestrator.py corrigido")
else: print("orchestrator.py já tinha")

a = D / "app.py"; t = a.read_text(encoding="utf-8")
if "/v1/aurora/screen" not in t:
    m = '("POST", "/v1/aurora/run"): "orchestrate",'
    if t.count(m) != 1: sys.exit("FALHA app.py scopes")
    t = t.replace(m, m + ' ("POST", "/v1/aurora/screen"): "vision",')
    rota = '''

@app.post("/v1/aurora/screen")
async def aurora_screen(request: Request):
    """Lê uma captura de ecrã com o GUI-Owl-1.5-8B: descreve e devolve onde clicar (coordenadas 0-1000)."""
    import asyncio, orchestrator
    b = await _json(request)
    img = str(b.get("image_base64") or "")
    if img.startswith("data:"): img = img.split(",", 1)[-1]
    if not img: raise ApiError(400, "invalid_request_error", "image_base64 is required")
    try: base64.b64decode(img[:4000] + "=" * (-len(img[:4000]) % 4))
    except Exception: raise ApiError(400, "invalid_request_error", "Invalid base64 data")
    q = str(b.get("question") or "Descreve o ecrã e diz onde clicar para continuar.")[:2000]
    try: d = await asyncio.to_thread(orchestrator._visao_post, "/ecra", {"imagem_base64": img, "pergunta": q}, 180)
    except Exception: raise ApiError(503, "engine_unavailable", "Leitor de ecrã indisponível neste momento", {"Retry-After": "30"})
    if d.get("erro"): raise ApiError(503, "engine_unavailable", "Leitor de ecrã: " + str(d["erro"])[:120], {"Retry-After": "30"})
    return {"object": "aurora.screen", "answer": d.get("resposta", ""), "model": d.get("motor"), "coordinates": "0-1000", "seconds": d.get("tempo_s")}
'''
    t = t.rstrip("\n") + "\n" + rota
    if not re.search(r"^import .*\bbase64\b", t, re.M): t = "import base64\n" + t
    a.write_text(t, encoding="utf-8"); print("app.py corrigido")
else: print("app.py já tinha")
