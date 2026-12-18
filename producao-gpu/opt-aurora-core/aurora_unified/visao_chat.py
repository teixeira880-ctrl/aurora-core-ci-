"""Imagens e ficheiros nas rotas compatíveis (OpenAI /v1/chat/completions e Anthropic /v1/messages).

Antes: qualquer imagem nestas rotas dava 400 («images/files are not supported»), e quem usa a Aurora como motor
(ex.: o ConstruPilot com plantas) passava logo ao motor seguinte. Agora a Aurora vê a imagem com o modelo de
visão local (o mesmo de extras.VISION, qwen2.5vl) e lê os ficheiros anexos com os leitores determinísticos.
Só se aceitam dados embutidos (data: / base64); URLs http(s) são recusados de propósito (sem pedidos a endereços
escolhidos pelo cliente a partir do servidor).
"""
import asyncio, base64, json, re, time, uuid, urllib.request
import extras
from errors import ApiError

MAX_IMGS = 8
MAX_BYTES = 15_000_000
PDF_PAGINAS = 4
TEXTO_MAX = 24_000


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


def _pdf(raw):
    """Texto das páginas e, se não houver texto (planta digitalizada), as primeiras páginas como imagem."""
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
        return "", [raw]
    if mime == "application/pdf" or n.endswith(".pdf") or raw[:5] == b"%PDF-":
        t, imgs = _pdf(raw)
        return ("[PDF %s]\n%s" % (nome or "", t) if t.strip() else ""), imgs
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
    if t in ("text", "input_text"): return p.get("text") or "", []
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


def _mensagens(msgs, system=None):
    out, n_img = [], 0
    if system:
        out.append({"role": "system", "content": system if isinstance(system, str) else "".join(x.get("text", "") for x in system if isinstance(x, dict))})
    for m in msgs:
        if not isinstance(m, dict): continue
        role = m.get("role") if m.get("role") in ("system", "user", "assistant") else ("system" if m.get("role") == "developer" else "user")
        c = m.get("content")
        if isinstance(c, str) or c is None:
            out.append({"role": role, "content": c or ""}); continue
        textos, imgs = [], []
        for p in c:
            t, im = _parte(p)
            if t: textos.append(t)
            imgs += im
        e = {"role": role, "content": "\n\n".join(textos)}
        if imgs:
            imgs = imgs[:max(0, MAX_IMGS - n_img)]; n_img += len(imgs)
            if imgs: e["images"] = [base64.b64encode(extras._shrink(i)).decode() for i in imgs]
        out.append(e)
    if not any(x.get("images") for x in out) and not any(x["role"] == "user" and x["content"] for x in out):
        raise ApiError(400, "invalid_request_error", "Nothing to read in the attachments")
    return out


def _ollama(msgs, max_tokens=None, temperature=None):
    corpo = {"model": extras.VISION, "stream": False, "messages": msgs,
             "options": {"temperature": 0.2 if temperature is None else float(temperature), "num_ctx": 16384}}
    if max_tokens: corpo["options"]["num_predict"] = int(max_tokens)
    req = urllib.request.Request(extras.OLLAMA + "/api/chat", method="POST", headers={"Content-Type": "application/json"},
                                 data=json.dumps(corpo).encode())
    try:
        with urllib.request.urlopen(req, timeout=240) as r:
            d = json.loads(r.read())
    except Exception as e:
        raise ApiError(502, "bad_gateway", "Aurora vision engine unavailable (%s)" % type(e).__name__)
    txt = ((d.get("message") or {}).get("content") or "").strip()
    return txt, int(d.get("prompt_eval_count") or 0), int(d.get("eval_count") or 0)


async def openai(b, rid):
    msgs = _mensagens(b.get("messages") or [])
    txt, pin, pout = await asyncio.to_thread(_ollama, msgs, b.get("max_tokens") or b.get("max_completion_tokens"), b.get("temperature"))
    modelo = b.get("model") or "aurora"
    return {"id": "chatcmpl-" + (rid or uuid.uuid4().hex), "object": "chat.completion", "created": int(time.time()), "model": modelo,
            "choices": [{"index": 0, "message": {"role": "assistant", "content": txt}, "finish_reason": "stop"}],
            "usage": {"prompt_tokens": pin, "completion_tokens": pout, "total_tokens": pin + pout}}


async def anthropic(b, rid):
    msgs = _mensagens(b.get("messages") or [], b.get("system"))
    txt, pin, pout = await asyncio.to_thread(_ollama, msgs, b.get("max_tokens"), b.get("temperature"))
    return {"id": "msg_" + (rid or uuid.uuid4().hex), "type": "message", "role": "assistant", "model": b.get("model") or "aurora",
            "content": [{"type": "text", "text": txt}], "stop_reason": "end_turn", "stop_sequence": None,
            "usage": {"input_tokens": pin, "output_tokens": pout}}
