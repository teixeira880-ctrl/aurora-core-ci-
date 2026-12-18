"""Leitores de ficheiros da Aurora, em Python puro (sem dependências novas): os formatos usados no ConstruPilot.

Lê localmente: texto (TXT/MD), CSV, JSON, XML, DOCX, XLSX, XLS (BIFF8), DXF (ASCII), imagens (PNG, JPG, WEBP, TIFF, BMP, GIF)
e o contentor OLE/CFB de RVT/RFA/DGN v8/NWC (metadados, lista de partes e pré-visualização).
PDF, DWG e IFC continuam nos motores próprios da Aurora (rc_pdf, dwg.exe, ifc.exe).

Limites declarados: a geometria e as famílias de RVT/RFA, o modelo de NWD/NWC e os elementos de DGN estão em formatos
proprietários comprimidos que não se leem sem a Autodesk/Bentley — o leitor diz isso e propõe exportar IFC/DXF.
Todos os leitores têm limites de tamanho (anti zip-bomb, anti XML expansion) e nunca executam conteúdo do ficheiro.
"""
from __future__ import annotations

import base64
import io
import json
import math
import re
import struct
import zipfile
import xml.etree.ElementTree as ET

MAX_TEXT = 12000            # texto devolvido ao modelo
MAX_UNZIP = 60 * 1024 * 1024
MAX_MEMBERS = 5000
MAX_ROWS = 300

READ_KINDS = ("text", "json", "xml", "docx", "xlsx", "xls", "dxf", "dwg", "rvt", "rfa", "nwd", "nwc", "dgn", "image_other")
EXT_KIND = {".txt": "text", ".md": "text", ".log": "text", ".csv": "csv", ".json": "json", ".geojson": "json", ".xml": "xml",
            ".docx": "docx", ".xlsx": "xlsx", ".xlsm": "xlsx", ".xls": "xls", ".dxf": "dxf", ".dwg": "dwg", ".ifc": "ifc",
            ".rvt": "rvt", ".rfa": "rfa", ".rte": "rvt", ".nwd": "nwd", ".nwc": "nwc", ".dgn": "dgn", ".pdf": "pdf",
            ".png": "image", ".jpg": "image", ".jpeg": "image", ".webp": "image_other", ".tif": "image_other",
            ".tiff": "image_other", ".bmp": "image_other", ".gif": "image_other"}
OLE = b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"


def detect(name, raw):
    n = (name or "").lower(); ext = "." + n.rsplit(".", 1)[-1] if "." in n else ""
    if raw.startswith(b"%PDF-"): return "pdf"
    if raw.startswith(b"\x89PNG") or raw.startswith(b"\xff\xd8\xff"): return "image"
    if raw[:4] == b"RIFF" and raw[8:12] == b"WEBP" or raw[:4] in (b"II*\x00", b"MM\x00*") or raw[:2] == b"BM" or raw[:4] == b"GIF8":
        return "image_other"
    if raw.startswith(b"AC10") and ext in (".dwg", ""): return "dwg"
    if raw.startswith(b"ISO-10303-21"): return "ifc"
    if raw.startswith(b"PK\x03\x04"):
        if ext in (".docx", ".xlsx", ".xlsm"): return EXT_KIND[ext]
        try:
            names = set(zipfile.ZipFile(io.BytesIO(raw)).namelist())
            if "word/document.xml" in names: return "docx"
            if "xl/workbook.xml" in names: return "xlsx"
        except zipfile.BadZipFile: pass
        return "unknown"
    if raw.startswith(OLE):
        return EXT_KIND.get(ext) if ext in (".xls", ".rvt", ".rfa", ".rte", ".dgn", ".nwc", ".nwd") else "ole"
    if ext in EXT_KIND: return EXT_KIND[ext]
    head = raw[:2048].lstrip()
    if head[:1] in (b"{", b"["): return "json"
    if head.startswith(b"<?xml"): return "xml"
    if re.match(rb"\s*0\s*\r?\n\s*SECTION", raw[:64]): return "dxf"
    return "unknown"


# ------------------------------------------------------------------ texto
def decode(raw):
    if raw.startswith(b"\xff\xfe") or raw.startswith(b"\xfe\xff"): return raw.decode("utf-16")
    for enc in ("utf-8-sig", "cp1252"):
        try: return raw.decode(enc)
        except UnicodeDecodeError: continue
    return raw.decode("latin-1")


def _cap(t):
    return t if len(t) <= MAX_TEXT else t[:MAX_TEXT] + "\n[… cortado: %d caracteres no total]" % len(t)


def read_text(raw):
    t = decode(raw)
    return {"summary": {"caracteres": len(t), "linhas": t.count("\n") + 1}, "text": _cap(t)}


def read_json(raw):
    t = decode(raw)
    try: d = json.loads(t)
    except ValueError as e: return {"summary": {"json_valido": False, "erro": str(e)[:120]}, "text": _cap(t)}
    s = {"json_valido": True, "tipo": type(d).__name__}
    if isinstance(d, dict): s["chaves"] = list(d)[:50]
    if isinstance(d, list): s["elementos"] = len(d)
    if isinstance(d, dict) and d.get("type") == "FeatureCollection": s["geojson_features"] = len(d.get("features") or [])
    return {"summary": s, "text": _cap(json.dumps(d, ensure_ascii=False, indent=1))}


def _safe_xml(raw):
    if re.search(rb"<!DOCTYPE[^>]*\[|<!ENTITY", raw[:200000]): raise ValueError("XML com DTD/entidades recusado por segurança")
    return ET.fromstring(raw)


def _local(tag): return tag.rsplit("}", 1)[-1]


def read_xml(raw):
    root = _safe_xml(raw)
    counts = {}
    for el in root.iter(): counts[_local(el.tag)] = counts.get(_local(el.tag), 0) + 1
    texts = [" ".join(el.text.split()) for el in root.iter() if el.text and el.text.strip()]
    return {"summary": {"raiz": _local(root.tag), "elementos": sum(counts.values()),
                        "etiquetas_mais_frequentes": dict(sorted(counts.items(), key=lambda x: -x[1])[:20])},
            "text": _cap("\n".join(texts))}


# ------------------------------------------------------------------ Office Open XML
def _zip(raw):
    z = zipfile.ZipFile(io.BytesIO(raw))
    infos = z.infolist()
    if len(infos) > MAX_MEMBERS or sum(i.file_size for i in infos) > MAX_UNZIP: raise ValueError("arquivo comprimido demasiado grande")
    return z


W = "{http://schemas.openxmlformats.org/wordprocessingml/2006/main}"


def read_docx(raw):
    z = _zip(raw); root = _safe_xml(z.read("word/document.xml"))
    body = root.find(W + "body"); lines = []; n_par = n_tab = 0
    for el in (body if body is not None else []):
        if el.tag == W + "p":
            t = "".join(x.text or "" for x in el.iter(W + "t"))
            if t.strip(): lines.append(t); n_par += 1
        elif el.tag == W + "tbl":
            n_tab += 1
            for tr in el.iter(W + "tr"):
                cells = ["".join(x.text or "" for x in tc.iter(W + "t")).strip() for tc in tr.iter(W + "tc")]
                lines.append(" | ".join(cells))
    return {"summary": {"paragrafos": n_par, "tabelas": n_tab}, "text": _cap("\n".join(lines))}


S = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"
R = "{http://schemas.openxmlformats.org/officeDocument/2006/relationships}"


def _col_idx(ref):
    m = re.match(r"([A-Z]+)(\d+)", ref); c = 0
    for ch in m.group(1): c = c * 26 + ord(ch) - 64
    return c - 1, int(m.group(2))


def read_xlsx(raw):
    z = _zip(raw)
    wb = _safe_xml(z.read("xl/workbook.xml"))
    rels = {r.get("Id"): r.get("Target") for r in _safe_xml(z.read("xl/_rels/workbook.xml.rels"))}
    shared = []
    if "xl/sharedStrings.xml" in z.namelist():
        for si in _safe_xml(z.read("xl/sharedStrings.xml")).iter(S + "si"):
            shared.append("".join(t.text or "" for t in si.iter(S + "t")))
    sheets, lines, formulas = [], [], 0
    for sh in wb.iter(S + "sheet"):
        name = sh.get("name"); tgt = rels.get(sh.get(R + "id"), "")
        path = tgt.lstrip("/") if tgt.startswith("/") else "xl/" + tgt
        if path not in z.namelist(): continue
        rows = {}
        for c in _safe_xml(z.read(path)).iter(S + "c"):
            ref = c.get("r"); t = c.get("t"); v = c.find(S + "v"); f = c.find(S + "f")
            if f is not None: formulas += 1
            if t == "s" and v is not None: val = shared[int(v.text)]
            elif t == "inlineStr": val = "".join(x.text or "" for x in c.iter(S + "t"))
            elif t == "b" and v is not None: val = v.text == "1"
            elif v is not None:
                try: val = float(v.text); val = int(val) if val.is_integer() else val
                except (TypeError, ValueError): val = v.text
            else: continue
            ci, ri = _col_idx(ref); rows.setdefault(ri, {})[ci] = val
        sheets.append({"nome": name, "linhas_com_dados": len(rows), "colunas": (max((max(r) for r in rows.values()), default=-1) + 1)})
        lines.append("### Folha: %s" % name)
        for ri in sorted(rows)[:MAX_ROWS]:
            r = rows[ri]; lines.append("%d: %s" % (ri, " | ".join("" if r.get(i) is None else str(r[i]) for i in range(max(r) + 1))))
    return {"summary": {"folhas": sheets, "formulas": formulas}, "text": _cap("\n".join(lines))}


# ------------------------------------------------------------------ OLE / Compound File (XLS, RVT, RFA, DGN v8, NWC)
class CFB:
    """Leitor mínimo de Compound File Binary (MS-CFB), só leitura."""
    def __init__(self, raw):
        if not raw.startswith(OLE): raise ValueError("não é um ficheiro OLE/CFB")
        self.raw = raw
        self.ss = 1 << struct.unpack_from("<H", raw, 30)[0]; self.mss = 1 << struct.unpack_from("<H", raw, 32)[0]
        n_fat, dir_start, = struct.unpack_from("<II", raw, 44)[:1] + struct.unpack_from("<I", raw, 48)
        self.mini_cut = struct.unpack_from("<I", raw, 56)[0]
        minifat_start, n_minifat, difat_start, n_difat = struct.unpack_from("<IIII", raw, 60)
        difat = list(struct.unpack_from("<109I", raw, 76))
        s = difat_start; guard = 0
        while s < 0xFFFFFFFA and guard < 10000:
            blk = struct.unpack_from("<%dI" % (self.ss // 4), raw, self._off(s)); difat += list(blk[:-1]); s = blk[-1]; guard += 1
        self.fat = []
        for sec in difat[:n_fat]:
            if sec >= 0xFFFFFFFA: continue
            self.fat += list(struct.unpack_from("<%dI" % (self.ss // 4), raw, self._off(sec)))
        self.entries = []
        d = self._chain(dir_start)
        for i in range(len(d) // 128):
            e = d[i * 128:(i + 1) * 128]
            nlen = struct.unpack_from("<H", e, 64)[0]
            name = e[:max(0, nlen - 2)].decode("utf-16-le", "replace")
            typ = e[66]; start = struct.unpack_from("<I", e, 116)[0]; size = struct.unpack_from("<Q", e, 120)[0]
            left, right, child = struct.unpack_from("<III", e, 68)
            self.entries.append({"name": name, "type": typ, "start": start, "size": size, "left": left, "right": right, "child": child})
        root = self.entries[0]
        self.ministream = self._chain(root["start"])[:root["size"]] if root["start"] < 0xFFFFFFFA else b""
        self.minifat = []
        if n_minifat:
            mf = self._chain(minifat_start); self.minifat = list(struct.unpack_from("<%dI" % (len(mf) // 4), mf))
        self.paths = {}
        self._walk(root["child"], "")

    def _off(self, sec): return (sec + 1) * self.ss

    def _chain(self, start, mini=False):
        out = bytearray(); s = start; seen = 0
        fat, size = (self.minifat, self.mss) if mini else (self.fat, self.ss)
        while s < 0xFFFFFFFA and seen < 10 ** 6:
            if mini: out += self.ministream[s * size:(s + 1) * size]
            else: out += self.raw[self._off(s):self._off(s) + size]
            if s >= len(fat): break
            s = fat[s]; seen += 1
        return bytes(out)

    def _walk(self, idx, prefix, depth=0):
        stack = [(idx, prefix, depth)]
        while stack:
            i, pre, dp = stack.pop()
            if i >= len(self.entries) or i == 0xFFFFFFFF or dp > 50: continue
            e = self.entries[i]; path = (pre + "/" + e["name"]).lstrip("/")
            if e["type"] == 2: self.paths[path] = i
            elif e["type"] == 1: self.paths[path + "/"] = i; stack.append((e["child"], path, dp + 1))
            stack += [(e["left"], pre, dp + 1), (e["right"], pre, dp + 1)]

    def streams(self): return sorted(p for p in self.paths if not p.endswith("/"))

    def read(self, path):
        e = self.entries[self.paths[path]]
        mini = e["size"] < self.mini_cut
        return self._chain(e["start"], mini)[:e["size"]]


def _preview_png(data):
    i = data.find(b"\x89PNG\r\n\x1a\n")
    if i < 0: return None
    j = data.find(b"IEND", i)
    return data[i:j + 8] if j > 0 else None


def read_revit(raw, kind):
    cf = CFB(raw); names = cf.streams(); info = {}
    bfi = next((p for p in names if p.endswith("BasicFileInfo")), None)
    if bfi:
        b = cf.read(bfi)
        txt = b.decode("utf-16-le", "ignore")
        for key, rx in (("versao_revit", r"Format:[ \t]*(\d{4})"), ("build", r"Build:[ \t]*([^\r\n\x00]+)"),
                        ("caminho_ultimo_registo", r"Last Save Path:[ \t]*([^\r\n\x00]+)"), ("modelo_central", r"Central Model Path:[ \t]*([^\r\n\x00]+)"),
                        ("worksharing", r"Worksharing:[ \t]*([^\r\n\x00]+)")):
            m = re.search(rx, txt)
            v = re.split(r"[\r\n\x00\u0a0d\u0d0a]", m.group(1))[0].strip() if m else ""   # \u0a0d: CR/LF desalinhados em ficheiros antigos
            if v: info[key] = v[:200]
        if "versao_revit" not in info and re.match(r"(20\d\d)(0[3-9]|1[0-2])\d\d", info.get("build", "")):
            info["versao_revit_provavel"] = "%d (deduzida da data do build; o ficheiro não indica a versão)" % (int(info["build"][:4]) + 1)
        if "versao_revit" not in info:
            m = re.search(r"Autodesk Revit (\d{4})", txt) or re.search(rb"Autodesk Revit (\d{4})", b)
            if m: info["versao_revit"] = m.group(1) if isinstance(m.group(1), str) else m.group(1).decode()
    prev = next((p for p in names if "Preview" in p), None)
    png = _preview_png(cf.read(prev)) if prev else None
    out = {"summary": {"formato": "Revit (%s)" % kind.upper(), **info, "partes_internas": len(names),
                       "pre_visualizacao": bool(png), "exemplo_partes": names[:25]},
           "text": "Ficheiro Revit %s. %s" % (kind.upper(), "; ".join("%s: %s" % kv for kv in info.items())),
           "limits": ["A geometria, as famílias e os parâmetros do Revit estão em partes comprimidas proprietárias: não se leem sem a Autodesk. "
                      "Para medir ou listar elementos, exporte o modelo para IFC (Revit: Ficheiro > Exportar > IFC) ou DWG/DXF."]}
    if png: out["preview_png"] = base64.b64encode(png).decode()
    return out


def read_ole_generic(raw, kind):
    cf = CFB(raw); names = cf.streams()
    prev = next((p for p in names if "preview" in p.lower() or "thumbnail" in p.lower()), None)
    png = _preview_png(cf.read(prev)) if prev else None
    lab = {"dgn": "MicroStation DGN v8", "nwc": "Navisworks NWC", "nwd": "Navisworks NWD"}.get(kind, "OLE")
    out = {"summary": {"formato": lab, "partes_internas": len(names), "exemplo_partes": names[:25], "pre_visualizacao": bool(png)},
           "text": "Ficheiro %s com %d partes internas." % (lab, len(names)),
           "limits": ["Os elementos de %s estão num formato proprietário: exporte para IFC ou DXF para a Aurora os ler." % lab]}
    if png: out["preview_png"] = base64.b64encode(png).decode()
    return out


def read_dgn(raw):
    if raw.startswith(OLE): return read_ole_generic(raw, "dgn")
    if len(raw) > 4 and raw[0] in (0x08, 0xC8) and raw[1] == 0x09 and raw[2] == 0xFE and raw[3] == 0x02:
        return {"summary": {"formato": "MicroStation DGN v7 (ISFF)"}, "text": "Ficheiro DGN v7.",
                "limits": ["DGN v7 identificado; a leitura dos elementos não está implementada: exporte para DXF ou IFC."]}
    return {"summary": {"formato": "DGN não reconhecido"}, "text": "", "limits": ["Cabeçalho DGN não reconhecido."]}


def read_navis(raw, kind):
    if raw.startswith(OLE): return read_ole_generic(raw, kind)
    return {"summary": {"formato": "Navisworks %s" % kind.upper(), "bytes": len(raw)}, "text": "Ficheiro Navisworks %s." % kind.upper(),
            "limits": ["Formato Navisworks proprietário: a Aurora identifica o ficheiro mas não lê o modelo; exporte para IFC ou DWG."]}


# ------------------------------------------------------------------ XLS (BIFF8)
def _rk(v):
    x = (struct.unpack("<d", struct.pack("<Q", (v & 0xFFFFFFFC) << 32))[0]) if not v & 2 else float(v >> 2 if v < 2 ** 31 else (v >> 2) - 2 ** 30)
    return x / 100 if v & 1 else x


def read_xls(raw):
    cf = CFB(raw)
    wbp = next((p for p in cf.streams() if p.split("/")[-1] in ("Workbook", "Book")), None)
    if not wbp: raise ValueError("folha de cálculo XLS sem 'Workbook'")
    d = cf.read(wbp)
    recs, i = [], 0
    while i + 4 <= len(d):
        rid, ln = struct.unpack_from("<HH", d, i); recs.append((rid, d[i + 4:i + 4 + ln])); i += 4 + ln
    sheets, sst, cells, cur = [], [], {}, -1
    # SST com CONTINUE: junta os registos e lê as cadeias (cada fragmento pode mudar o flag de compressão)
    k = 0
    while k < len(recs):
        rid, data = recs[k]
        if rid == 0x85:   # BOUNDSHEET
            nlen, flag = data[6], data[7]
            sheets.append(data[8:8 + nlen * (2 if flag & 1 else 1)].decode("utf-16-le" if flag & 1 else "latin-1"))
        elif rid == 0xFC:
            parts = [data]; k2 = k + 1
            while k2 < len(recs) and recs[k2][0] == 0x3C: parts.append(recs[k2][1]); k2 += 1
            sst = _sst(parts); k = k2 - 1
        elif rid == 0x809 and len(data) >= 4 and struct.unpack_from("<H", data, 2)[0] == 0x10: cur += 1   # BOF de folha
        elif cur >= 0:
            sh = cells.setdefault(cur, {})
            if rid == 0xFD and len(data) >= 10:
                r, c, _, idx = struct.unpack_from("<HHHI", data); sh[(r, c)] = sst[idx] if idx < len(sst) else ""
            elif rid == 0x203 and len(data) >= 14:
                r, c, _ = struct.unpack_from("<HHH", data); sh[(r, c)] = struct.unpack_from("<d", data, 6)[0]
            elif rid == 0x27E and len(data) >= 10:
                r, c, _, v = struct.unpack_from("<HHHI", data); sh[(r, c)] = _rk(v)
            elif rid == 0xBD and len(data) >= 6:
                r, c0 = struct.unpack_from("<HH", data); n = (len(data) - 6) // 6
                for j in range(n): sh[(r, c0 + j)] = _rk(struct.unpack_from("<I", data, 4 + j * 6 + 2)[0])
            elif rid == 0x06 and len(data) >= 14:
                r, c, _ = struct.unpack_from("<HHH", data)
                if data[12:14] != b"\xff\xff": sh[(r, c)] = struct.unpack_from("<d", data, 6)[0]
            elif rid == 0x204 and len(data) >= 8:
                r, c, _, n = struct.unpack_from("<HHHH", data); flag = data[8] if len(data) > 8 else 0
                sh[(r, c)] = data[9:9 + n * (2 if flag & 1 else 1)].decode("utf-16-le" if flag & 1 else "latin-1", "replace")
        k += 1
    lines, info = [], []
    for si, name in enumerate(sheets):
        sh = cells.get(si, {}); info.append({"nome": name, "celulas": len(sh)})
        lines.append("### Folha: %s" % name)
        for r in sorted({r for r, _ in sh})[:MAX_ROWS]:
            cols = [c for rr, c in sh if rr == r]
            vals = [sh.get((r, c)) for c in range(max(cols) + 1)]
            lines.append("%d: %s" % (r + 1, " | ".join("" if v is None else (str(int(v)) if isinstance(v, float) and v.is_integer() else str(v)) for v in vals)))
    return {"summary": {"folhas": info}, "text": _cap("\n".join(lines))}


def _sst(parts):
    out = []
    total = struct.unpack_from("<I", parts[0], 4)[0]; pi, pos = 0, 8
    def need():
        nonlocal pi, pos
        if pos >= len(parts[pi]) and pi + 1 < len(parts): pi += 1; pos = 0
    while len(out) < total and pi < len(parts):
        need()
        if pos + 3 > len(parts[pi]): break
        n = struct.unpack_from("<H", parts[pi], pos)[0]; flag = parts[pi][pos + 2]; pos += 3
        rich = struct.unpack_from("<H", parts[pi], pos)[0] if flag & 8 else 0; pos += 2 if flag & 8 else 0
        ext = struct.unpack_from("<I", parts[pi], pos)[0] if flag & 4 else 0; pos += 4 if flag & 4 else 0
        s = ""; wide = flag & 1
        while len(s) < n:
            if pos >= len(parts[pi]):
                pi += 1; pos = 0
                if pi >= len(parts): break
                wide = parts[pi][0] & 1; pos = 1
            w = 2 if wide else 1; take = min(n - len(s), (len(parts[pi]) - pos) // w)
            s += parts[pi][pos:pos + take * w].decode("utf-16-le" if wide else "latin-1", "replace"); pos += take * w
        out.append(s); skip = rich * 4 + ext
        while skip > 0 and pi < len(parts):
            avail = len(parts[pi]) - pos; t = min(avail, skip); pos += t; skip -= t
            if skip > 0: pi += 1; pos = 0
    return out


# ------------------------------------------------------------------ DXF (ASCII)
UNITS = {0: None, 1: ("in", 0.0254), 2: ("ft", 0.3048), 4: ("mm", 0.001), 5: ("cm", 0.01), 6: ("m", 1.0)}


def _mtext_clean(s):
    s = re.sub(r"\\[Pp]", "\n", s); s = re.sub(r"\\[A-Za-z][^;\\{}]*;", "", s); s = re.sub(r"[{}]", "", s)
    return s.replace("\\~", " ").strip()


def read_dxf(raw):
    if raw.startswith(b"AutoCAD Binary DXF"):
        return {"summary": {"formato": "DXF binário"}, "text": "", "limits": ["DXF binário: guarde como DXF ASCII para a Aurora o ler."]}
    lines = decode(raw).splitlines()
    pairs = [(lines[i].strip(), lines[i + 1].rstrip("\r")) for i in range(0, len(lines) - 1, 2)]
    hdr, layers, ents, blocks = {}, set(), [], set()
    section = None; cur = None; var = None; in_block = False
    for code, val in pairs:
        if code == "0":
            if cur is not None and section == "ENTITIES" and not in_block: ents.append(cur)
            cur = None
            if val == "SECTION": section = "?"; continue
            if val == "ENDSEC": section = None; continue
            if val == "BLOCK": in_block = True
            elif val == "ENDBLK": in_block = False
            if section == "ENTITIES" or (section == "BLOCKS" and not in_block and val not in ("BLOCK", "ENDBLK")):
                cur = {"type": val, "layer": "0", "pts": []}
            elif section == "TABLES" and val == "LAYER": cur = {"type": "LAYERDEF"}
            continue
        if section == "?" and code == "2": section = val; continue
        if section == "HEADER":
            if code == "9": var = val
            elif var in ("$INSUNITS", "$ACADVER", "$MEASUREMENT"): hdr[var] = val.strip()
            continue
        if section == "TABLES" and cur is not None and cur.get("type") == "LAYERDEF" and code == "2": layers.add(val.strip()); continue
        if section == "BLOCKS" and in_block and code == "2" and cur is None: blocks.add(val.strip()); continue
        if cur is None: continue
        if code == "8": cur["layer"] = val.strip()
        elif code in ("10", "20", "11", "21"):
            try: v = float(val)
            except ValueError: continue
            if code == "10": cur["pts"].append([v, None])
            elif code == "20" and cur["pts"]: cur["pts"][-1][1] = v
            elif code == "11": cur["p2"] = [v, None]
            elif code == "21" and "p2" in cur: cur["p2"][1] = v
        elif code in ("40", "42", "50", "51", "70", "90"):
            try: cur.setdefault(code, float(val)) if code != "42" or cur["type"] == "DIMENSION" else cur.setdefault("bulge", True)
            except ValueError: pass
        elif code in ("13", "23", "14", "24") and cur["type"] == "DIMENSION":
            try: cur["d" + code] = float(val)
            except ValueError: pass
        elif (code == "1" and cur["type"] in ("TEXT", "MTEXT", "DIMENSION", "ATTRIB")) or (code == "3" and cur["type"] == "MTEXT"):
            cur["text"] = cur.get("text", "") + val
        elif code == "2" and cur["type"] == "INSERT": cur["block"] = val.strip()
    if cur is not None and section == "ENTITIES": ents.append(cur)
    try: ucode = int(float(hdr.get("$INSUNITS", "0")))
    except ValueError: ucode = 0
    unit = UNITS.get(ucode)
    f = unit[1] if unit else None
    def conv(x, p=1): return round(x * (f ** p), 4) if f else round(x, 4)
    per_layer, texts, dims, inserts, areas = {}, [], [], {}, []
    def L(e): return per_layer.setdefault(e["layer"], {"entidades": 0, "comprimento": 0.0, "area_fechada": 0.0})
    for e in ents:
        pl = L(e); pl["entidades"] += 1; t = e["type"]; pts = [p for p in e["pts"] if p[1] is not None]
        if t == "LINE" and pts and e.get("p2") and e["p2"][1] is not None:
            pl["comprimento"] += math.dist(pts[0], e["p2"])
        elif t in ("LWPOLYLINE",) and len(pts) >= 2:
            closed = int(e.get("70", 0)) & 1
            seg = sum(math.dist(pts[i], pts[i + 1]) for i in range(len(pts) - 1)) + (math.dist(pts[-1], pts[0]) if closed else 0)
            pl["comprimento"] += seg
            if closed:
                a = abs(sum(pts[i][0] * pts[(i + 1) % len(pts)][1] - pts[(i + 1) % len(pts)][0] * pts[i][1] for i in range(len(pts)))) / 2
                pl["area_fechada"] += a; areas.append({"camada": e["layer"], "area": a, "aproximada_por_arcos": bool(e.get("bulge"))})
        elif t == "CIRCLE" and "40" in e:
            pl["comprimento"] += 2 * math.pi * e["40"]; pl["area_fechada"] += math.pi * e["40"] ** 2
        elif t == "ARC" and "40" in e:
            sweep = (e.get("51", 0) - e.get("50", 0)) % 360; pl["comprimento"] += math.radians(sweep) * e["40"]
        elif t in ("TEXT", "MTEXT", "ATTRIB") and e.get("text"): texts.append(_mtext_clean(e["text"]))
        elif t == "DIMENSION":
            m = e.get("42")
            if m is None and all(k in e for k in ("d13", "d23", "d14", "d24")):   # cota linear sem valor gravado: distância entre os pontos
                m = math.dist((e["d13"], e["d23"]), (e["d14"], e["d24"]))
            txt = _mtext_clean(e.get("text", ""))
            if m is not None and txt in ("", "<>"): txt = None
            elif m is not None and "<>" in txt: txt = txt.replace("<>", ("%g" % round(m, 4)))
            dims.append({"camada": e["layer"], "medida": None if m is None else conv(m), "texto": txt or None})
        elif t == "INSERT": inserts[e.get("block", "?")] = inserts.get(e.get("block", "?"), 0) + 1
    camadas = {k: {"entidades": v["entidades"], "comprimento" + ("_m" if f else "_unid_desenho"): conv(v["comprimento"]),
                   "area_fechada" + ("_m2" if f else "_unid2"): conv(v["area_fechada"], 2)} for k, v in sorted(per_layer.items())}
    tipos = {}
    for e in ents: tipos[e["type"]] = tipos.get(e["type"], 0) + 1
    summary = {"versao": hdr.get("$ACADVER"), "unidades": unit[0] if unit else "não definidas ($INSUNITS=%s)" % ucode,
               "entidades": len(ents), "tipos": tipos, "camadas_definidas": sorted(layers)[:200], "por_camada": camadas,
               "blocos_inseridos": dict(sorted(inserts.items(), key=lambda x: -x[1])[:50]),
               "cotas": dims[:100], "textos": texts[:200],
               "areas_fechadas" + ("_m2" if f else "_unid2"): [round(conv(a["area"], 2), 4) for a in sorted(areas, key=lambda a: -a["area"])[:50]]}
    lim = []
    if not f: lim.append("Unidades do desenho não definidas: comprimentos e áreas estão em unidades de desenho (confirmar se são mm ou m).")
    if any(a["aproximada_por_arcos"] for a in areas): lim.append("Polilinhas com arcos: a área foi aproximada pelas cordas.")
    if inserts: lim.append("Os blocos inseridos são contados, mas a geometria dentro deles não entra nos comprimentos e áreas.")
    if any(t in tipos for t in ("SPLINE", "ELLIPSE", "HATCH", "POLYLINE")): lim.append("SPLINE, ELLIPSE, HATCH e POLYLINE antigas são contadas mas não medidas.")
    txt = ["Desenho DXF (%s), unidades: %s, %d entidades." % (summary["versao"], summary["unidades"], len(ents))]
    txt += ["Camada %s: %s" % (k, v) for k, v in camadas.items()]
    if dims: txt.append("Cotas" + (" (m)" if f else "") + ": " + "; ".join(str(d["texto"] or d["medida"]) for d in dims[:60]))
    if texts: txt.append("Textos: " + " | ".join(texts[:150]))
    if inserts: txt.append("Blocos inseridos: " + "; ".join("%s ×%d" % kv for kv in list(inserts.items())[:40]))
    return {"summary": summary, "text": _cap("\n".join(txt)), "limits": lim}


# ------------------------------------------------------------------ imagens noutros formatos
def to_png(raw):
    from PIL import Image
    Image.MAX_IMAGE_PIXELS = 60_000_000
    im = Image.open(io.BytesIO(raw)); fmt = im.format; size = im.size
    try: im.seek(0)
    except EOFError: pass
    im = im.convert("RGBA" if im.mode in ("RGBA", "LA", "P") else "RGB")
    b = io.BytesIO(); im.save(b, "PNG")
    return b.getvalue(), {"formato_original": fmt, "largura": size[0], "altura": size[1]}


# ------------------------------------------------------------------ entrada única
def read(name, raw):
    kind = detect(name, raw)
    if kind == "text": r = read_text(raw)
    elif kind == "json": r = read_json(raw)
    elif kind == "xml": r = read_xml(raw)
    elif kind == "docx": r = read_docx(raw)
    elif kind == "xlsx": r = read_xlsx(raw)
    elif kind == "xls": r = read_xls(raw)
    elif kind == "dxf": r = read_dxf(raw)
    elif kind == "dwg":   # DWG → DXF local e gratuito (LibreDWG, processo separado), depois o leitor de DXF
        import dwg_libredwg
        dxf, est = dwg_libredwg.dwg_to_dxf(raw); r = read_dxf(dxf)
        r.setdefault("summary", {})["convertido_de"] = "DWG (LibreDWG local)"
        r.setdefault("limits", []).append("DWG convertido localmente para DXF (LibreDWG); confirme cotas críticas no original.")
    elif kind in ("rvt", "rfa"): r = read_revit(raw, kind)
    elif kind in ("nwd", "nwc"): r = read_navis(raw, kind)
    elif kind == "dgn": r = read_dgn(raw)
    elif kind == "image_other":
        png, info = to_png(raw); r = {"summary": info, "text": "", "png": base64.b64encode(png).decode()}
    elif kind == "ole": r = read_ole_generic(raw, "ole")
    else: raise ValueError("formato não suportado pelos leitores (%s)" % kind)
    r.setdefault("limits", []); r["kind"] = kind
    return r
