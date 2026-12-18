"""Leitor de plantas da Aurora (v4).
v4: páginas sem texto passam por OCR (tesseract) E pela visão; um valor só é entregue se os dois leitores independentes o lerem igual —
o resto vai para 'ilegivel' como "a confirmar". Semente fixa no modelo (respostas repetíveis).
Ordem de confiança: 1) texto exato da camada vetorial do PDF; 2) visão do qwen4 (página inteira + recortes ampliados) para o que não tem texto;
3) o modelo NUNCA escreve números que não estejam no texto do PDF ou que não leu na imagem — tudo o que vem só da imagem fica marcado fonte='imagem'.
Escala: escrita na página; senão deduzida das cotas (comprimento da linha de cota no papel ÷ valor escrito), arredondada à escala normalizada mais próxima.
Saída: JSON validado contra ESQUEMA (jsonschema) — se o modelo falhar, devolve-se só a parte determinística, nunca JSON inválido."""
import base64, json, math, re, statistics, sys, time
import httpx, pymupdf
from jsonschema import Draft202012Validator

OCR_LINGUAS = "por+fra+eng"
OLLAMA_NATIVO = __import__("os").environ.get("LEITOR_OLLAMA", "http://127.0.0.1:11436/api/chat"); MODELO = "qwen4:latest"
ESCALAS = [1, 2, 5, 10, 20, 25, 50, 75, 100, 125, 150, 200, 250, 500, 1000, 2000, 2500, 5000, 10000, 20000, 25000]
R_AREA = re.compile(r"(?<![\d.,])(\d{1,4}(?:[  ]\d{3})*(?:,\d{1,3}|\.\d{3}(?=\s*m)|\.\d{1,2})?)\s*m\s*(?:²|2\b)")
R_ESC = re.compile(r"(?i)(?:escala|[ée]chelle|scale|esc\.)\s*:?\s*1\s*[:/]\s*(\d{1,5})")
R_ESC_SOLTA = re.compile(r"\b1\s*[:/]\s*(\d{1,5})\b")
R_GENERICO = re.compile(r"(?i)\s*(?:[áa]rea|surface|superf[íi]cie|sup\.?|s\.?|a\.?|sh|su)\s*")
R_COTA = re.compile(r"^\s*(\d{1,3}[.,]\d{2})\s*$")

DIV = {"type": "object", "additionalProperties": False, "required": ["nome", "area_escrita_m2", "fonte"],
       "properties": {"nome": {"type": "string"}, "area_escrita_m2": {"type": ["number", "null"]},
                      "fonte": {"enum": ["texto_pdf", "imagem", "texto_dxf"]}, "grupo": {"type": ["string", "null"]}}}
ESQUEMA = {"type": "object", "additionalProperties": False,
  "required": ["pagina", "tipo", "nivel", "escala", "divisoes", "totais", "cotas", "avisos", "ilegivel"],
  "properties": {
    "pagina": {"type": "integer"}, "tipo": {"enum": ["planta", "corte", "alcado", "implantacao", "situacao", "quadro", "outro"]},
    "nivel": {"type": ["string", "null"]},
    "escala": {"type": "object", "additionalProperties": False, "required": ["valor", "fonte"],
               "properties": {"valor": {"type": ["integer", "null"]}, "fonte": {"enum": ["escrita", "deduzida_cotas", "desconhecida"]},
                              "detalhe": {"type": ["string", "null"]}}},
    "divisoes": {"type": "array", "items": DIV},
    "totais": {"type": "array", "items": DIV},
    "cotas": {"type": "array", "items": {"type": "number"}},
    "avisos": {"type": "array", "items": {"type": "string"}},
    "ilegivel": {"type": "array", "items": {"type": "string"}}}}
VALIDA = Draft202012Validator(ESQUEMA)

def num(s):
    s = s.replace(" ", "").replace("\u202f", "").replace("\xa0", "")
    if re.fullmatch(r"\d{1,3}\.\d{3}", s): s = s.replace(".", "")   # «1.234 m²» = milhares (PT)
    return float(s.replace(",", "."))

def linhas(page, tp=None):
    out = []; vistos = set()
    for b in page.get_text("dict", textpage=tp)["blocks"]:
        for l in b.get("lines", []):
            t = "".join(s["text"] for s in l["spans"]).strip()
            chave = (t, tuple(round(v) for v in l["bbox"]))
            if t and chave not in vistos:
                vistos.add(chave); out.append({"t": t, "bb": pymupdf.Rect(l["bbox"]), "tam": max(s["size"] for s in l["spans"]), "dir": l.get("dir", (1, 0))})
    return out

def pares_area(ls, vmax=2.6):
    """Pares (nome, área) a partir do texto exato. Nome = texto na mesma linha antes do número, ou a linha logo acima."""
    pares = []
    for i, l in enumerate(ls):
        ini = 0
        for m in R_AREA.finditer(l["t"]):
            v = num(m.group(1)); antes = l["t"][ini:m.start()].strip(" :-–=("); ini = m.end()
            if len(antes) > 90: antes = antes[-90:].split(" ", 1)[-1]
            nome = antes if re.search(r"[A-Za-zÀ-ÿ]", antes) else None
            generico = nome if nome and R_GENERICO.fullmatch(nome) else None
            if not nome or generico:
                d = l["dir"]; up = (d[1], -d[0]); cl = ((l["bb"].x0 + l["bb"].x1) / 2, (l["bb"].y0 + l["bb"].y1) / 2); h = max(l["tam"], 3); melhor = None
                for o in ls:
                    if o is l or R_AREA.search(o["t"]) or not re.search(r"[A-Za-zÀ-ÿ]\.?[A-Za-zÀ-ÿ]", o["t"]): continue
                    if abs(o["dir"][0] - d[0]) > 0.1 or abs(o["dir"][1] - d[1]) > 0.1: continue
                    co = ((o["bb"].x0 + o["bb"].x1) / 2, (o["bb"].y0 + o["bb"].y1) / 2); dv = (co[0] - cl[0], co[1] - cl[1])
                    vv = dv[0] * up[0] + dv[1] * up[1]; u = abs(dv[0] * d[0] + dv[1] * d[1])
                    if 0.4 * h <= vv <= vmax * h and u <= 4 * h:
                        custo = vv + 0.5 * u + 3 * abs(o["tam"] - l["tam"])
                        if melhor is None or custo < melhor[0]: melhor = (custo, o["t"])
                nome = melhor[1] if melhor else generico
            pares.append({"nome": nome or "(sem nome)", "area_escrita_m2": v, "fonte": "texto_pdf", "y": l["bb"].y0, "x": l["bb"].x0})
    return pares

def escala_escrita(ls):
    txt = " | ".join(l["t"] for l in ls)
    for m in R_ESC.finditer(txt):
        if int(m.group(1)) in ESCALAS: return int(m.group(1)), m.group(0)
    return None, None

def escala_cotas(page, ls):
    """Para cada cota escrita (ex. 4,50), procura o segmento de linha paralelo mais próximo; escala = valor ÷ comprimento no papel."""
    segs = []
    for d in page.get_drawings():
        for it in d.get("items", []):
            if it[0] == "l":
                p, q = it[1], it[2]
                if abs(p.y - q.y) < 0.3 or abs(p.x - q.x) < 0.3: segs.append((p, q))
    if len(segs) > 60000: segs = segs[:60000]
    rs = []
    for l in ls:
        m = R_COTA.match(l["t"])
        if not m: continue
        v = num(m.group(1));
        if not 0.2 <= v <= 60: continue
        c = pymupdf.Point((l["bb"].x0 + l["bb"].x1) / 2, (l["bb"].y0 + l["bb"].y1) / 2); horiz = abs(l["dir"][0]) >= abs(l["dir"][1])
        best = None
        for p, q in segs:
            if horiz != (abs(p.y - q.y) < 0.3): continue
            L = math.hypot(q.x - p.x, q.y - p.y)
            if L < 8: continue
            mid = pymupdf.Point((p.x + q.x) / 2, (p.y + q.y) / 2)
            dperp = abs(mid.y - c.y) if horiz else abs(mid.x - c.x); dpar = abs(mid.x - c.x) if horiz else abs(mid.y - c.y)
            if dperp <= 3 * l["tam"] and dpar <= L / 2:
                if best is None or dperp < best[0]: best = (dperp, L)
        if best:
            mm_papel = best[1] * 25.4 / 72; rs.append(v * 1000 / mm_papel)
    if len(rs) < 3: return None, "cotas insuficientes (%d)" % len(rs)
    snap = [min(ESCALAS, key=lambda s: abs(math.log(s / r))) for r in rs if r > 0]
    moda = statistics.mode(snap); n = snap.count(moda)
    return (moda, "%d de %d cotas concordam" % (n, len(snap))) if n / len(snap) >= 0.5 else (None, "cotas discordam (%s)" % sorted(set(snap))[:6])

def recortes(page, n=3, zoom=2.4):
    out = []; W, H = page.rect.width, page.rect.height
    for r in range(n):
        for c in range(n):
            rect = pymupdf.Rect(max(0, (c - .06) * W / n), max(0, (r - .06) * H / n), min(W, (c + 1.06) * W / n), min(H, (r + 1.06) * H / n))
            z = min(zoom, 1800 / max(rect.width, rect.height))
            out.append(page.get_pixmap(matrix=pymupdf.Matrix(z, z), clip=rect, alpha=False).tobytes("png"))
    return out

def _tess(png, psm=11):
    import subprocess
    r = subprocess.run(["tesseract", "stdin", "stdout", "--psm", str(psm), "-l", OCR_LINGUAS], input=png, capture_output=True, timeout=120)
    return r.stdout.decode("utf-8", "ignore")

def ler_ocr(page):
    """Leitor independente do modelo: tesseract em recortes ampliados (3 grelhas). Para cada número decimal guarda quantas vezes aparece
    (máximo entre grelhas, para não contar o mesmo rótulo duas vezes). Sem tesseract: vazio (nada é confirmado)."""
    from concurrent.futures import ThreadPoolExecutor
    try:
        nat = [im[2] / max(page.rect.width, 1) * 72 for im in page.get_images(full=True)]   # resolução nativa da imagem da página
        dpi = int(round(min(300, max(nat)))) if nat else 200
        import io
        from PIL import Image
        base = Image.open(io.BytesIO(page.get_pixmap(dpi=dpi, alpha=False).tobytes("png"))).convert("L"); W, H = base.size
        tarefas = []
        for n in (2, 3, 4):
            for r in range(n):
                for c in range(n):
                    cr = base.crop((int(max(0, (c - .08) * W / n)), int(max(0, (r - .08) * H / n)), int(min(W, (c + 1.08) * W / n)), int(min(H, (r + 1.08) * H / n))))
                    cr = cr.resize((cr.width * 3, cr.height * 3), Image.LANCZOS); b = io.BytesIO(); cr.save(b, "PNG")
                    tarefas.append((n, b.getvalue()))
        with ThreadPoolExecutor(8) as ex: textos = list(ex.map(lambda t: (t[0], _tess(t[1])), tarefas))
        por_grelha = {}
        for n, t in textos:
            cnt = por_grelha.setdefault(n, {})
            for m in re.finditer(r"(?<![\d.,])\d{1,4}[.,]\d{1,2}(?![\d])", t): v = round(num(m.group(0)), 2); cnt[v] = cnt.get(v, 0) + 1
        conta = {}
        for cnt in por_grelha.values():
            for v, k in cnt.items(): conta[v] = max(conta.get(v, 0), k)
        texto = "\n".join(t for _, t in textos)
        return {"texto": texto, "conta": conta, "numeros": set(conta), "estado": "OCR ok (%d recortes)" % len(tarefas)}
    except Exception as e:
        return {"texto": "", "conta": {}, "numeros": set(), "estado": "OCR indisponível: " + str(e)[:60]}

R_TOTAL = re.compile(r"(?i)total|s\.?d\.?p|surface de plancher|[áa]rea bruta|implanta[çc][ãa]o|emprise")
UNID_DXF = {1: ("polegadas", 0.0254), 2: ("pés", 0.3048), 4: ("mm", 0.001), 5: ("cm", 0.01), 6: ("m", 1.0)}

def ler_dxf(caminho):
    """DXF/DWG convertido: lê o texto exato (TEXT, MTEXT, atributos e texto dentro de blocos) e as cotas (DIMENSION). Nada é desenhado nem calculado:
    as áreas são as escritas; as cotas são o valor que a própria cota mostra (texto sobreposto, se existir)."""
    import ezdxf, math as _m
    t0 = time.time(); d = ezdxf.readfile(caminho); msp = d.modelspace(); avisos = []
    nome_u, fator = UNID_DXF.get(d.header.get("$INSUNITS", 0), ("sem unidade declarada", None))
    ents = list(msp)
    for ins in msp.query("INSERT"):
        ents += list(ins.attribs)
        try: ents += [e for e in ins.virtual_entities() if e.dxftype() in ("TEXT", "MTEXT", "ATTRIB")]
        except Exception: pass
    ls = []
    for e in ents:
        tp = e.dxftype()
        if tp not in ("TEXT", "MTEXT", "ATTRIB"): continue
        h = float(e.dxf.get("char_height" if tp == "MTEXT" else "height", 1) or 1)
        ang = _m.radians(e.dxf.get("rotation", 0) or 0)
        hx = 0.0; vy = 0.0   # deslocamento do ponto de inserção conforme o alinhamento (texto centrado, à direita…)
        if tp == "MTEXT":
            x, y = e.dxf.insert[0], e.dxf.insert[1]; at = e.dxf.get("attachment_point", 1) or 1
            hx = {1: 0, 2: .5, 3: 1}.get((at - 1) % 3 + 1, 0); vy = {0: 0, 1: .5, 2: 1}.get((at - 1) // 3, 0)
        else:
            try: pl = e.get_placement(); al, pt = pl[0], pl[1]; x, y = pt[0], pt[1]; nm = al.name
            except Exception: x, y = e.dxf.insert[0], e.dxf.insert[1]; nm = "LEFT"
            hx = .5 if ("CENTER" in nm or "MIDDLE" == nm) else (1 if "RIGHT" in nm else 0); vy = .5 if "MIDDLE" in nm else (1 if "TOP" in nm else 0)
        partes = e.plain_text().split("\n") if tp == "MTEXT" else [e.dxf.text]
        n_l = len([t for t in partes if t.strip()]) or 1; k2 = 0
        for t in partes:
            t = t.strip()
            if not t: continue
            larg = h * 0.6 * len(t); x0 = x - hx * larg
            topo = y + vy * h * 1.6 * n_l if tp == "MTEXT" else y + vy * h
            yy = -(topo - (k2 + 1) * h * (1.6 if tp == "MTEXT" else 1))   # eixo y do PDF (para baixo); base da linha
            ls.append({"t": t, "bb": pymupdf.Rect(x0, yy - h, x0 + larg, yy), "tam": h, "dir": (_m.cos(ang), -_m.sin(ang))}); k2 += 1
    if ls:   # normaliza o tamanho do texto (~8 unidades, como num PDF) para a procura do nome ao lado da área não depender das unidades do desenho
        k = 8.0 / max(statistics.median(l["tam"] for l in ls), 1e-9)
        for l in ls: l["bb"] = pymupdf.Rect(l["bb"].x0 * k, l["bb"].y0 * k, l["bb"].x1 * k, l["bb"].y1 * k); l["tam"] *= k
    pares = pares_area(ls, vmax=4.5)   # nos DXF o nome costuma estar a ~3-4 alturas de letra acima da área
    res = {"pagina": 1, "tipo": "planta" if pares else "outro", "nivel": None,
           "escala": {"valor": None, "fonte": "desconhecida", "detalhe": "DXF em verdadeira grandeza; unidades: %s" % nome_u},
           "divisoes": [], "totais": [], "cotas": [], "avisos": avisos, "ilegivel": []}
    esc, det = escala_escrita(ls)
    if esc: res["escala"] = {"valor": esc, "fonte": "escrita", "detalhe": det + "; DXF em verdadeira grandeza; unidades: %s" % nome_u}
    for p in pares:
        dd = {"nome": p["nome"], "area_escrita_m2": p["area_escrita_m2"], "fonte": "texto_dxf", "grupo": None}
        (res["totais"] if R_TOTAL.search(p["nome"]) else res["divisoes"]).append(dd)
    cotas = []
    for e in msp.query("DIMENSION"):
        txt = (e.dxf.get("text", "") or "").strip()
        if txt and txt != "<>" and re.fullmatch(r"\d{1,4}(?:[.,]\d{1,3})?", txt): cotas.append(num(txt))
        else:
            try:
                v = float(e.get_measurement())
                cotas.append(round(v * fator, 3) if fator else round(v, 3))
            except Exception: pass
    if fator is None and cotas: avisos.append("DXF sem unidades declaradas: cotas no valor do desenho")
    res["cotas"] = sorted(set(cotas))[:400]
    if not ls: avisos.append("DXF sem texto: áreas não escritas no desenho")
    erros = [x.message for x in VALIDA.iter_errors(res)]
    if erros: res["avisos"].append("JSON inválido: " + "; ".join(erros)[:200])
    res["_segundos"] = round(time.time() - t0, 1)
    return res

def img(b): return {"type": "image_url", "image_url": {"url": "data:image/png;base64," + base64.b64encode(b).decode()}}

def pedir_modelo(conteudo, esquema, max_tokens=8000):
    """API nativa do Ollama: raciocínio desligado (resposta direta), imagens em base64, saída forçada ao JSON Schema (format)."""
    texto = "\n".join(c["text"] for c in conteudo if c["type"] == "text")
    imagens = [c["image_url"]["url"].split(",", 1)[1] for c in conteudo if c["type"] == "image_url"]
    corpo = {"model": MODELO, "stream": False, "think": False, "format": esquema, "options": {"temperature": 0, "seed": 42, "num_predict": max_tokens},
             "messages": [{"role": "system", "content": "És um leitor de plantas de arquitetura. Transcreves exatamente o que está escrito. Nunca calculas nem inventas valores; o que não se lê vai para 'ilegivel'. Respondes só com JSON."},
                          {"role": "user", "content": texto, "images": imagens}]}
    r = httpx.post(OLLAMA_NATIVO, json=corpo, timeout=300).json()
    return json.loads(r["message"]["content"])

CLASSE = {"type": "object", "additionalProperties": False, "required": ["tipo", "nivel", "papel"],
  "properties": {"tipo": ESQUEMA["properties"]["tipo"], "nivel": {"type": ["string", "null"]},
                 "papel": {"type": "array", "items": {"type": "object", "additionalProperties": False, "required": ["i", "papel", "grupo"],
                           "properties": {"i": {"type": "integer"}, "papel": {"enum": ["divisao", "total", "outro"]}, "grupo": {"type": ["string", "null"]}}}}}}

def ler_pagina(doc, i, usar_visao=True):
    t0 = time.time(); page = doc[i]; ls = linhas(page); avisos = []
    pares = pares_area(ls); esc, det = escala_escrita(ls); fonte_esc = "escrita" if esc else None
    if not esc:
        esc, det = escala_cotas(page, ls); fonte_esc = "deduzida_cotas" if esc else "desconhecida"
    cotas = sorted({num(m.group(1)) for l in ls for m in [R_COTA.match(l["t"])] if m})[:400]
    res = {"pagina": i + 1, "tipo": "outro", "nivel": None, "escala": {"valor": esc, "fonte": fonte_esc, "detalhe": det},
           "divisoes": [], "totais": [], "cotas": cotas, "avisos": avisos, "ilegivel": []}
    full = page.get_pixmap(dpi=150, alpha=False).tobytes("png")
    if pares:
        lista = "\n".join("%d. %s — %s m²" % (k, p["nome"], ("%.2f" % p["area_escrita_m2"]).replace(".", ",")) for k, p in enumerate(pares))
        try:
            cl = pedir_modelo([{"type": "text", "text": "Texto exato desta página (pares nome — área escrita), na ordem em que aparecem:\n" + lista +
                    "\n\nVê a imagem. Diz o tipo de página e o nível (ex.: Rez-de-chaussée, R+1). Para cada par i diz se é uma divisão, um total "
                    "(apartamento, lote, superfície total, SDP…) ou outro, e o grupo a que pertence (ex.: apartamento 3P, lote B) se houver. Não mudes números."}, img(full)], CLASSE, 4000)
            res["tipo"], res["nivel"] = cl["tipo"], cl["nivel"]; papel = {x["i"]: x for x in cl["papel"]}
            for k, p in enumerate(pares):
                x = papel.get(k, {"papel": "divisao", "grupo": None}); d = {"nome": p["nome"], "area_escrita_m2": p["area_escrita_m2"], "fonte": "texto_pdf", "grupo": x.get("grupo")}
                (res["totais"] if x["papel"] == "total" else res["divisoes"]).append(d)   # nenhuma área escrita se perde
        except Exception as e:
            avisos.append("classificação pelo modelo falhou (%s); pares do texto entregues sem classificar" % str(e)[:80]); res["tipo"] = "planta"
            res["divisoes"] = [{"nome": p["nome"], "area_escrita_m2": p["area_escrita_m2"], "fonte": "texto_pdf", "grupo": None} for p in pares]
    elif usar_visao:
        ocr = ler_ocr(page)   # leitor 1: OCR (independente do modelo)
        try:                  # leitor 2: visão do modelo
            out = pedir_modelo([{"type": "text", "text": "Esta página não tem texto legível por computador. Lê-a pela imagem (vista geral + 9 recortes ampliados). "
                    "Transcreve tipo, nível, escala escrita, divisões com a área escrita, totais, cotas (em metros) tal como escritas. "
                    "Em 'escala' põe fonte='escrita' só se a leres escrita; senão valor null e fonte 'desconhecida'. Página n.º %d." % (i + 1)}, img(full)] +
                    [img(b) for b in recortes(page)], ESQUEMA, 8000)
        except Exception as e:
            out = None; avisos.append("leitura por imagem falhou: %s" % str(e)[:100])
        res["tipo"] = (out or {}).get("tipo") or "outro"; res["nivel"] = (out or {}).get("nivel")
        if not esc:
            m = R_ESC.search(ocr["texto"])
            if m and int(m.group(1)) in ESCALAS: res["escala"] = {"valor": int(m.group(1)), "fonte": "escrita", "detalhe": "lida por OCR: " + m.group(0)[:40]}
            elif out and out["escala"].get("fonte") == "escrita" and out["escala"].get("valor") in (ocr["numeros"] or {None}):
                res["escala"] = out["escala"]
        cont = dict(ocr["conta"])   # quantas vezes o OCR leu cada número nesta página
        for k in ("divisoes", "totais"):
            for d in (out or {}).get(k, []):
                v = d.get("area_escrita_m2")
                if v is None: continue
                v = round(float(v), 2)
                if cont.get(v, 0) > 0:
                    cont[v] -= 1; res[k].append({"nome": d.get("nome") or "(sem nome)", "area_escrita_m2": v, "fonte": "imagem", "grupo": d.get("grupo")})
                else:
                    res["ilegivel"].append("a confirmar: %s %s m² (só a visão leu este valor)" % (d.get("nome") or "?", ("%.2f" % v).replace(".", ",")))
        res["cotas"] = sorted(set(c for c in ((out or {}).get("cotas") or []) if isinstance(c, (int, float)) and round(c, 2) in ocr["numeros"]))[:400]
        avisos.append("página sem texto: valores entregues só quando OCR e visão leram igual (%s)" % ocr["estado"])
    erros = [e.message for e in VALIDA.iter_errors(res)]
    if erros:
        res = {"pagina": i + 1, "tipo": "outro", "nivel": None, "escala": {"valor": esc, "fonte": fonte_esc or "desconhecida", "detalhe": det},
               "divisoes": [], "totais": [], "cotas": cotas, "avisos": ["JSON do modelo rejeitado: " + "; ".join(erros)[:200]], "ilegivel": []}
    res["_segundos"] = round(time.time() - t0, 1)
    return res

if __name__ == "__main__":
    f = sys.argv[1]; pags = [int(x) - 1 for x in sys.argv[2].split(",")] if len(sys.argv) > 2 else None
    if f.lower().endswith(".dxf"):
        print(json.dumps(ler_dxf(f), ensure_ascii=False)); sys.exit(0)
    if f.lower().endswith((".png", ".jpg", ".jpeg", ".webp")):
        im = pymupdf.open(f); doc = pymupdf.open("pdf", im.convert_to_pdf())   # imagem sem texto: só visão
    else:
        doc = pymupdf.open(f)
    for i in (pags or range(len(doc))):
        print(json.dumps(ler_pagina(doc, i), ensure_ascii=False))
