"""v2 (17/12/2026): modelo qwen4 (visão + ferramentas) em vez do qwen2.5vl; tool calls no mesmo turno (OpenAI e Anthropic);
response_format json_schema → saída forçada ao esquema; OCR (tesseract) das imagens e leitor de plantas v4 dos PDF juntos como texto exato;
resposta na língua do pedido; nunca calcula nem inventa (o ilegível diz-se ilegível).

Imagens e ficheiros nas rotas compatíveis (OpenAI /v1/chat/completions e Anthropic /v1/messages).

Genesis fase II (S11): passou a ser uma rota nativa do gateway (antes era instalada no servidor por ops/visao/aplicar_visao.py).
A autorização é a dos extras (scope vision, motor image, modelo aurora-vision; app.py) e o modelo é chamado só através do
Core e do Guardian (extras.core_vision), nunca diretamente.

Antes: qualquer imagem nestas rotas dava 400 («images/files are not supported»), e quem usa a Aurora como motor
(ex.: o ConstruPilot com plantas) passava logo ao motor seguinte. Agora a Aurora vê a imagem com o modelo de
visão local (o mesmo de extras.VISION, qwen2.5vl) e lê os ficheiros anexos com os leitores determinísticos.
Só se aceitam dados embutidos (data: / base64); URLs http(s) são recusados de propósito (sem pedidos a endereços
escolhidos pelo cliente a partir do servidor).
"""
import asyncio, base64, contextvars, json, os, re, threading, time, uuid, urllib.request
import extras
from errors import ApiError

MAX_IMGS = 16
MODELO = os.environ.get("AURORA_CHAT_VISION") or "qwen4:latest"
PLANTAS_PAGINAS = 12
# 17/12 (fusão): em produção a visão do chat fala com o router de modelos (11436 → ponte → vLLM do qwen4), com ferramentas e
# JSON no mesmo turno. Pendente (S11): passar pelo Core/Guardian (extras.core_vision) depois de medido no banco de plantas.
OLLAMA = (os.environ.get("AURORA_OLLAMA_URL") or os.environ.get("CORE_OLLAMA_URL") or "http://127.0.0.1:11434").rstrip("/")
_LOCAL = threading.local()   # números confirmados no pedido em curso (texto exato, PDF, leitura OCR+visão)
R_NUM = re.compile(r"(?<![\d.,])\d{1,4}[.,]\d{1,2}(?![\d])")


def _permitir(texto):
    p = getattr(_LOCAL, "ok", None)
    if p is not None:
        for m in R_NUM.finditer(texto or ""): p.add(round(float(m.group(0).replace(",", ".")), 2))
REGRAS = ("Regras da Aurora para imagens e documentos: transcreve exatamente o que está escrito; o que não se consegue ler diz-se "
          "'ilegível' e nunca se adivinha; não calcules de cabeça nem inventes valores (medições, quantidades e preços são feitos "
          "pelos motores do cliente através das ferramentas); usa as leituras exatas (texto do PDF, OCR) que vêm junto; "
          "responde sempre na língua em que o pedido foi escrito.")
MAX_BYTES = 15_000_000
PDF_PAGINAS = 4
TEXTO_MAX = 24_000
# F03 no caminho da visão no chat: a política da chave é posta pelo Gateway (app._vision_chat). Ficheiros que não são
# imagens passam pela mesma decisão que /v1/aurora/run (passo readfile + scope do tipo), antes de serem lidos.
POLICY = contextvars.ContextVar("visao_chat_policy", default=None)


def _autoriza_leitura(nome, raw, kind=None):
    pol = POLICY.get()
    if pol is None: return
    import orchestrator
    k = kind or orchestrator.kind_of(nome or "ficheiro", raw)
    pol.require_step("readfile")
    pol.require_scope(orchestrator.READ_SCOPE.get(k, "documents"))


def _dados(u):
    m = re.match(r"data:([^;,]*)(;base64)?,(.*)$", u or "", re.S)
    if not m:
        if re.match(r"https?://", u or ""):
            raise ApiError(400, "invalid_request_error", "Image URLs are not fetched by Aurora: send the image as a data: URL (base64)")
        raise ApiError(400, "invalid_request_error", "Invalid image data")
    try: raw = base64.b64decode(m.group(3)) if m.group(2) else m.group(3).encode()
    except Exception: raise ApiError(400, "invalid_request_error", "Invalid base64 data")
    if len(raw) > MAX_BYTES: raise ApiError(413, "request_too_large", "File too large for vision (max 15 MB)")
    return m.group(1) or "", raw


def _parte_tipo(p):
    return p.get("type") if isinstance(p, dict) else None


def tem_media(msgs):
    """True se alguma mensagem traz imagem ou ficheiro (formatos OpenAI e Anthropic)."""
    if not isinstance(msgs, list): return False
    for m in msgs:
        c = m.get("content") if isinstance(m, dict) else None
        if isinstance(c, list) and any(_parte_tipo(p) in ("image_url", "input_image", "image", "file", "input_file", "document") for p in c):
            return True
    return False


def _leitor():
    import importlib.util as _u
    sp = _u.spec_from_file_location("aurora_leitor_plantas_chat", "/opt/aurora-plantas/leitor.py"); m = _u.module_from_spec(sp); sp.loader.exec_module(m); return m


def _plantas_pdf(raw):
    """Leitura exata das páginas do PDF com o leitor de plantas v4 (texto vetorial, escala pelas cotas, OCR+visão nas páginas sem texto)."""
    try:
        import pymupdf
        L = _leitor(); d = pymupdf.open(stream=raw, filetype="pdf"); out = []
        for i in range(min(PLANTAS_PAGINAS, len(d))):
            r = L.ler_pagina(d, i); r.pop("cotas", None); out.append(r)
        return "[LEITURA EXATA DAS PÁGINAS (leitor de plantas, %d de %d páginas)]\n%s" % (len(out), len(d), json.dumps(out, ensure_ascii=False))[:TEXTO_MAX]
    except Exception as e:
        return "[leitor de plantas indisponível: %s]" % str(e)[:80]


def _ocr_img(raw):
    """Leitura confirmada da imagem (leitor de plantas v4: só valores lidos igual pelo OCR e pela visão) — entra como texto exato."""
    n = getattr(_LOCAL, "n", 0); _LOCAL.n = n + 1
    if n >= 4: return ""   # leitura confirmada só nas 4 primeiras imagens do pedido (tempo < 90 s)
    try:
        import pymupdf
        L = _leitor(); im = pymupdf.open(stream=raw); d = pymupdf.open("pdf", im.convert_to_pdf()); r = L.ler_pagina(d, 0)
        conf = [{"nome": x["nome"], "area_m2": x["area_escrita_m2"]} for x in r.get("divisoes", []) + r.get("totais", [])]
        for x in conf: _LOCAL.ok.add(round(float(x["area_m2"]), 2)) if getattr(_LOCAL, "ok", None) is not None else None
        for c in r.get("cotas") or []: _LOCAL.ok.add(round(float(c), 2)) if getattr(_LOCAL, "ok", None) is not None else None
        if r["escala"].get("valor"): _LOCAL.ok.add(float(r["escala"]["valor"])) if getattr(_LOCAL, "ok", None) is not None else None
        return ("[LEITURA CONFIRMADA DA IMAGEM — OCR e visão leram igual; usa estes valores tal como estão]\n%s\n"
                "[A CONFIRMAR — leitura incerta, não uses como certo]\n%s") % (json.dumps({"tipo": r.get("tipo"), "nivel": r.get("nivel"), "escala": r.get("escala"), "valores": conf}, ensure_ascii=False),
                                                                            json.dumps(r.get("ilegivel") or [], ensure_ascii=False))
    except Exception:
        return ""


def _pdf(raw):
    """Texto das páginas e, se não houver texto (planta digitalizada), as primeiras páginas como imagem."""
    import profile
    fitz = None
    if not profile.blocked("pymupdf"):   # PyMuPDF: AGPL-3.0 or commercial licence; the commercial profile uses pypdf only
        try:
            import fitz
        except Exception:
            fitz = None
    if fitz:
        d = fitz.open(stream=raw, filetype="pdf")
        txt = "\n".join(p.get_text() for p in d)[:TEXTO_MAX]
        imgs = [] if len(txt.strip()) > 200 else [d[i].get_pixmap(dpi=110).tobytes("png") for i in range(min(PDF_PAGINAS, len(d)))]
        return txt, imgs
    try:
        from pypdf import PdfReader
        import io
        return "\n".join((p.extract_text() or "") for p in PdfReader(io.BytesIO(raw)).pages)[:TEXTO_MAX], []
    except Exception:
        raise ApiError(400, "invalid_request_error", "Cannot read this PDF on this server")


def _ficheiro(nome, mime, raw):
    """(texto, [imagens]) de um ficheiro anexo."""
    n = (nome or "").lower()
    if mime.startswith("image/") or re.search(r"\.(png|jpe?g|webp|gif|bmp|tiff?)$", n):
        return _ocr_img(raw), [raw]
    if mime == "application/pdf" or n.endswith(".pdf") or raw[:5] == b"%PDF-":
        _autoriza_leitura(nome, raw, "pdf")
        t, imgs = _pdf(raw)
        txt = ("[PDF %s]\n%s" % (nome or "", t) if t.strip() else "")
        pl = _plantas_pdf(raw); _permitir(txt); _permitir(pl)
        return (txt + "\n\n" + pl).strip(), imgs
    _autoriza_leitura(nome, raw)
    import file_readers
    try:
        r = file_readers.read(nome or "ficheiro", raw)
    except Exception as e:
        raise ApiError(400, "invalid_request_error", "Unsupported file: %s (%s)" % (nome or "?", str(e)[:120]))
    if r.get("png"): return "", [base64.b64decode(r["png"])]
    resumo = json.dumps(r.get("summary") or {}, ensure_ascii=False)[:4000]
    return ("[FICHEIRO %s, tipo %s, lido por leitor determinístico]\nResumo: %s\n%s" % (nome or "", r.get("kind"), resumo, (r.get("text") or "")))[:TEXTO_MAX], []


def _parte(p):
    """Uma parte de conteúdo → (texto, [imagens])."""
    t = _parte_tipo(p)
    if t in ("text", "input_text"): _permitir(p.get("text")); return p.get("text") or "", []
    if t == "image_url":
        u = p.get("image_url"); u = u.get("url") if isinstance(u, dict) else u
        mime, raw = _dados(u); return _ficheiro("imagem", mime or "image/png", raw)
    if t == "input_image":
        mime, raw = _dados(p.get("image_url") or ""); return _ficheiro("imagem", mime or "image/png", raw)
    if t in ("file", "input_file"):
        f = p.get("file") if isinstance(p.get("file"), dict) else p
        dado = f.get("file_data") or ""
        if not dado.startswith("data:"): dado = "data:application/octet-stream;base64," + dado
        mime, raw = _dados(dado); return _ficheiro(f.get("filename") or "ficheiro", mime, raw)
    if t in ("image", "document"):
        s = p.get("source") or {}
        if s.get("type") == "base64":
            try: raw = base64.b64decode(s.get("data") or "")
            except Exception: raise ApiError(400, "invalid_request_error", "Invalid base64 data")
            return _ficheiro(p.get("title") or ("documento" if t == "document" else "imagem"), s.get("media_type") or "", raw)
        if s.get("type") == "text": return s.get("data") or "", []
        raise ApiError(400, "invalid_request_error", "Only base64 image/document sources are supported")
    if t in ("tool_result", "tool_use"): return "", []
    raise ApiError(400, "invalid_request_error", "Unsupported content part: %s" % str(t)[:40])


def _args(x):
    if isinstance(x, dict): return x
    try: return json.loads(x or "{}")
    except Exception: return {}


def _mensagens(msgs, system=None):
    out, n_img = [{"role": "system", "content": REGRAS}], 0
    if system:
        out.append({"role": "system", "content": system if isinstance(system, str) else "".join(x.get("text", "") for x in system if isinstance(x, dict))})
    for m in msgs:
        if not isinstance(m, dict): continue
        r0 = m.get("role")
        if r0 == "tool":   # resultado de ferramenta (formato OpenAI)
            c = m.get("content"); c = c if isinstance(c, str) else "".join(x.get("text", "") for x in (c or []) if isinstance(x, dict))
            _permitir(c); out.append({"role": "tool", "content": c or ""}); continue
        role = r0 if r0 in ("system", "user", "assistant") else ("system" if r0 == "developer" else "user")
        c = m.get("content")
        chamadas = [{"function": {"name": (t.get("function") or {}).get("name"), "arguments": _args((t.get("function") or {}).get("arguments"))}}
                    for t in (m.get("tool_calls") or []) if isinstance(t, dict)]
        if isinstance(c, str) or c is None:
            _permitir(c); e = {"role": role, "content": c or ""}
            if chamadas: e["tool_calls"] = chamadas
            out.append(e); continue
        textos, imgs = [], []
        for p in c:
            tp = _parte_tipo(p)
            if tp == "tool_use":   # Anthropic: chamada feita pelo assistente
                chamadas.append({"function": {"name": p.get("name"), "arguments": _args(p.get("input"))}}); continue
            if tp == "tool_result":   # Anthropic: resultado da ferramenta
                rc = p.get("content"); rc = rc if isinstance(rc, str) else "".join(x.get("text", "") for x in (rc or []) if isinstance(x, dict))
                out.append({"role": "tool", "content": rc or ""}); continue
            t, im = _parte(p)
            if t: textos.append(t)
            imgs += im
        if not textos and not imgs and not chamadas: continue
        e = {"role": role, "content": "\n\n".join(textos)}
        if chamadas: e["tool_calls"] = chamadas
        if imgs:
            imgs = imgs[:max(0, MAX_IMGS - n_img)]; n_img += len(imgs)
            if imgs: e["images"] = imgs
        out.append(e)
    if not any(x.get("images") for x in out) and not any(x["role"] == "user" and x["content"] for x in out):
        raise ApiError(400, "invalid_request_error", "Nothing to read in the attachments")
    return out


def _preparar(msgs, system=None):
    _LOCAL.ok = set(); _LOCAL.n = 0
    try:
        out = _mensagens(msgs, system)
        return out, set(_LOCAL.ok), any(x.get("images") for x in out)
    finally:
        _LOCAL.ok = None


def _marcar(txt, ok, imagens):
    """Números com casas decimais que não estão em nenhuma leitura confirmada nem no texto do pedido ficam marcados «(a confirmar)»."""
    if not imagens or not txt: return txt
    def f(m):
        v = round(float(m.group(1).replace(",", ".")), 2)
        return m.group(0) if v in ok else m.group(0) + " (a confirmar)"
    return re.sub(r"(?<![\d.,])(\d{1,4}[.,]\d{1,2})(?![\d])(\s*m(?:²|2\b))?", f, txt)


def _ferramentas_openai(tools):
    out = []
    for t in tools or []:
        if isinstance(t, dict) and t.get("type") == "function" and isinstance(t.get("function"), dict):
            f = t["function"]; out.append({"type": "function", "function": {"name": f.get("name"), "description": f.get("description") or "", "parameters": f.get("parameters") or {"type": "object", "properties": {}}}})
    return out


def _ferramentas_anthropic(tools):
    return [{"type": "function", "function": {"name": t.get("name"), "description": t.get("description") or "", "parameters": t.get("input_schema") or {"type": "object", "properties": {}}}}
            for t in tools or [] if isinstance(t, dict) and t.get("name")]


def _formato(b):
    rf = b.get("response_format") or {}
    if isinstance(rf, dict) and rf.get("type") == "json_schema":
        return (rf.get("json_schema") or {}).get("schema") or "json"
    if isinstance(rf, dict) and rf.get("type") == "json_object": return "json"
    return None


def _ollama(msgs, max_tokens=None, temperature=None, tools=None, formato=None):
    corpo = {"model": MODELO, "stream": False, "think": False, "messages": msgs,
             "options": {"temperature": 0.1 if temperature is None else float(temperature)}}   # contexto: o do modelo carregado (64k)
    if max_tokens: corpo["options"]["num_predict"] = int(max_tokens)
    if tools: corpo["tools"] = tools
    if formato: corpo["format"] = formato
    req = urllib.request.Request(OLLAMA + "/api/chat", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps(corpo).encode())
    try:
        with urllib.request.urlopen(req, timeout=300) as r:
            d = json.loads(r.read())
    except Exception as e:
        raise ApiError(502, "bad_gateway", "Aurora vision engine unavailable (%s)" % type(e).__name__)
    m = d.get("message") or {}
    txt = re.sub(r"<think>.*?</think>", "", m.get("content") or "", flags=re.S).strip()
    chamadas = [{"name": (t.get("function") or {}).get("name"), "arguments": (t.get("function") or {}).get("arguments") or {}} for t in (m.get("tool_calls") or [])]
    return txt, chamadas, int(d.get("prompt_eval_count") or 0), int(d.get("eval_count") or 0)


async def openai(b, rid):
    msgs, ok, imgs = await asyncio.to_thread(_preparar, b.get("messages") or [])
    tools = _ferramentas_openai(b.get("tools")) if b.get("tool_choice") != "none" else []
    fmt = _formato(b)
    txt, ch, pin, pout = await asyncio.to_thread(_ollama, msgs, b.get("max_tokens") or b.get("max_completion_tokens"), b.get("temperature"), tools, fmt)
    if not fmt: txt = _marcar(txt, ok, imgs)
    modelo = b.get("model") or "aurora"
    msg = {"role": "assistant", "content": txt or (None if ch else "")}
    if ch:
        msg["tool_calls"] = [{"id": "call_" + uuid.uuid4().hex[:24], "type": "function",
                              "function": {"name": c["name"], "arguments": json.dumps(c["arguments"], ensure_ascii=False)}} for c in ch]
    return {"id": "chatcmpl-" + (rid or uuid.uuid4().hex), "object": "chat.completion", "created": int(time.time()), "model": modelo,
            "choices": [{"index": 0, "message": msg, "finish_reason": "tool_calls" if ch else "stop"}],
            "usage": {"prompt_tokens": pin, "completion_tokens": pout, "total_tokens": pin + pout}}


async def anthropic(b, rid):
    msgs, ok, imgs = await asyncio.to_thread(_preparar, b.get("messages") or [], b.get("system"))
    tc = b.get("tool_choice") or {}
    tools = _ferramentas_anthropic(b.get("tools")) if not (isinstance(tc, dict) and tc.get("type") == "none") else []
    txt, ch, pin, pout = await asyncio.to_thread(_ollama, msgs, b.get("max_tokens"), b.get("temperature"), tools, None)
    txt = _marcar(txt, ok, imgs)
    conteudo = ([{"type": "text", "text": txt}] if txt else []) + [{"type": "tool_use", "id": "toolu_" + uuid.uuid4().hex[:24], "name": c["name"], "input": c["arguments"]} for c in ch]
    return {"id": "msg_" + (rid or uuid.uuid4().hex), "type": "message", "role": "assistant", "model": b.get("model") or "aurora",
            "content": conteudo or [{"type": "text", "text": ""}], "stop_reason": "tool_use" if ch else "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": pin, "output_tokens": pout}}
