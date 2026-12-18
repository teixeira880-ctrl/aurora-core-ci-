"""PDF até 40 MB: o gateway aceita-o e o orquestrador parte-o em blocos de páginas (≤ 6 MB) para o leitor de PDF
(que tem limite de 8 MiB), juntando o texto com a numeração de páginas original."""
import sys
U = "/opt/aurora/core/aurora_unified/"
a = open(U + "app.py").read(); o = open(U + "orchestrator.py").read()
if "_ler_pdf" in o: print("JA_APLICADO"); sys.exit(0)
def tr(s, x, y):
    assert s.count(x) == 1, "padrão: " + x[:70]
    return s.replace(x, y)
a = tr(a, '''            if not 0 < len(raw) <= config.MAX_FILE: raise ApiError(413, "request_too_large", "File too large")
            out.append((os_name(f.get("filename")), raw))''',
'''            lim = PDF_MAX if raw[:5] == b"%PDF-" else config.MAX_FILE   # PDFs grandes são partidos pelo orquestrador
            if not 0 < len(raw) <= lim: raise ApiError(413, "request_too_large", "File too large")
            out.append((os_name(f.get("filename")), raw))''')
a = tr(a, '''def _load_files(c, body, allow_inline=True):''', '''PDF_MAX = int(os.environ.get("AUA_PDF_MAX") or 40 * 1024 * 1024)


def _load_files(c, body, allow_inline=True):''')
a = tr(a, '''            end = time.monotonic() + (30 if path in UPLOAD else 10)''', '''            end = time.monotonic() + (30 if path in UPLOAD else 90 if cl > 4_000_000 else 10)   # pedidos grandes (PDF até 40 MB) têm mais tempo''')
o = tr(o, '''    doc = await run.worker("pdf.read", "pdf.read", data=worker_client.enc(raw), ocr=opts.get("ocr", "auto"), pages=opts.get("pages") or [])''',
'''    doc = await _ler_pdf(run, raw, opts)''')
o = tr(o, '''async def s_document(run, raw, name, text, opts, out):''', '''PDF_PARTE = 6 * 1024 * 1024


def _partir_pdf(raw):
    """Blocos de páginas consecutivas, cada um ≤ PDF_PARTE. Página sozinha maior que isso: imagem JPEG 150 dpi (perde-se o texto nativo, entra o OCR)."""
    import fitz
    src = fitz.open(stream=raw, filetype="pdf"); n = src.page_count; res = []; i = 0
    por = max(1, int(n * PDF_PARTE * 0.7 / max(1, len(raw))))
    def bloco(a, b):
        d = fitz.open(); d.insert_pdf(src, from_page=a, to_page=b - 1); return d.tobytes(garbage=3, deflate=True)
    while i < n:
        k = min(por, n - i)
        while True:
            b = bloco(i, i + k)
            if len(b) <= PDF_PARTE or k == 1: break
            k = max(1, k // 2)
        if len(b) > PDF_PARTE:
            d = fitz.open(); p = src[i]; pix = p.get_pixmap(dpi=150)
            np_ = d.new_page(width=p.rect.width, height=p.rect.height); np_.insert_image(np_.rect, stream=pix.tobytes("jpeg", jpg_quality=70))
            b = d.tobytes(deflate=True)
        res.append((i, b)); i += k
    return res, n


async def _ler_pdf(run, raw, opts):
    if len(raw) <= PDF_PARTE:
        return await run.worker("pdf.read", "pdf.read", data=worker_client.enc(raw), ocr=opts.get("ocr", "auto"), pages=opts.get("pages") or [])
    import asyncio
    partes, n = await asyncio.to_thread(_partir_pdf, raw); doc = None
    for ini, b in partes:
        d = await run.worker("pdf.read", "pdf.read", data=worker_client.enc(b), ocr=opts.get("ocr", "auto"), pages=[])
        for p in d["pages"]: p["page"] += ini
        if doc is None: doc = d
        else: doc["pages"] += d["pages"]; doc["complete_page_selection"] = doc.get("complete_page_selection", True) and d.get("complete_page_selection", True)
    doc["source_sha256"] = hashlib.sha256(raw).hexdigest(); doc["page_count"] = n
    return doc


async def s_document(run, raw, name, text, opts, out):''')
open(U + "app.py", "w").write(a); open(U + "orchestrator.py", "w").write(o); print("APLICADO")
