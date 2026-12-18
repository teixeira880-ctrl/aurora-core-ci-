"""Aurora document generation: Word (DOCX), Excel (XLSX) and PowerPoint (PPTX) files from a validated JSON spec. Pure stdlib (zipfile + XML
written by hand); no new dependency, the same approach as file_readers.py.

The spec may come from a model's output over user documents, so it is UNTRUSTED:
- only text, numbers and booleans are written: no formulas, hyperlinks, external relationships, images or macros;
- every string is escaped and stripped of characters that XML 1.0 forbids; a cell such as "=SUM(A1)" stays TEXT;
- sizes are capped (blocks, cells, characters, sheets) and the caller supplies the creation date, so the same spec
  always gives byte-identical output (fixed zip timestamps and member order).

Verified in the development container by reading the files back with independent loaders and LibreOffice (see
tests/test_office_writer.py). Opening in Microsoft Office itself is NOT verified.

  build_docx(spec) -> bytes      spec = {"title"?, "created"?, "blocks": [...]}
  build_xlsx(spec) -> bytes      spec = {"title"?, "created"?, "sheets": [{"name", "rows": [[...]]}]}
  build_pptx(spec) -> bytes      spec = {"title"?, "created"?, "slides": [{"title", "bullets"?, "text"?}]}
"""
import io, math, re, zipfile
from xml.sax.saxutils import escape

MAX_BLOCKS, MAX_ITEMS, MAX_TEXT, MAX_TOTAL_CHARS = 2000, 500, 32767, 2_000_000
MAX_SHEETS, MAX_ROWS, MAX_COLS, MAX_CELLS = 50, 100_000, 1000, 200_000
_ILLEGAL = re.compile("[\x00-\x08\x0b\x0c\x0e-\x1f\ud800-\udfff￾￿]")
_DATE = re.compile(r"\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z")
_ZIP_TIME = (1980, 1, 1, 0, 0, 0)
DEFAULT_CREATED = "2000-01-01T00:00:00Z"


class SpecError(ValueError):
    pass


class _Budget:
    def __init__(self): self.chars = 0

    def text(self, v, what):
        if not isinstance(v, str): raise SpecError("%s must be a string" % what)
        v = _ILLEGAL.sub("", v)
        if len(v) > MAX_TEXT: raise SpecError("%s longer than %d characters" % (what, MAX_TEXT))
        self.chars += len(v)
        if self.chars > MAX_TOTAL_CHARS: raise SpecError("document longer than %d characters in total" % MAX_TOTAL_CHARS)
        return v


def _x(s): return escape(s, {'"': "&quot;"})


def _created(spec):
    c = spec.get("created", DEFAULT_CREATED)
    if not isinstance(c, str) or not _DATE.fullmatch(c): raise SpecError("created must look like 2026-12-09T10:00:00Z")
    return c


def _zip(parts):
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w", zipfile.ZIP_DEFLATED) as z:
        for name, data in parts:
            zi = zipfile.ZipInfo(name, _ZIP_TIME); zi.compress_type = zipfile.ZIP_DEFLATED; zi.external_attr = 0o600 << 16
            z.writestr(zi, data if isinstance(data, bytes) else data.encode("utf-8"))
    return buf.getvalue()


XML = '<?xml version="1.0" encoding="UTF-8" standalone="yes"?>\n'
REL = "http://schemas.openxmlformats.org/officeDocument/2006/relationships"
PKG_REL = "http://schemas.openxmlformats.org/package/2006/relationships"


def _core(title, created):
    return (XML + '<cp:coreProperties xmlns:cp="http://schemas.openxmlformats.org/package/2006/metadata/core-properties" '
            'xmlns:dc="http://purl.org/dc/elements/1.1/" xmlns:dcterms="http://purl.org/dc/terms/" '
            'xmlns:xsi="http://www.w3.org/2001/XMLSchema-instance">'
            '<dc:title>%s</dc:title><dc:creator>Aurora</dc:creator>'
            '<dcterms:created xsi:type="dcterms:W3CDTF">%s</dcterms:created><dcterms:modified xsi:type="dcterms:W3CDTF">%s</dcterms:modified>'
            '</cp:coreProperties>' % (_x(title), created, created))


def _app(name):
    return (XML + '<Properties xmlns="http://schemas.openxmlformats.org/officeDocument/2006/extended-properties">'
            '<Application>%s</Application></Properties>' % name)


def _root_rels(main):
    return (XML + '<Relationships xmlns="%s">'
            '<Relationship Id="rId1" Type="%s/officeDocument" Target="%s"/>'
            '<Relationship Id="rId2" Type="http://schemas.openxmlformats.org/package/2006/relationships/metadata/core-properties" Target="docProps/core.xml"/>'
            '<Relationship Id="rId3" Type="%s/extended-properties" Target="docProps/app.xml"/>'
            '</Relationships>' % (PKG_REL, REL, main, REL))


# ------------------------------------------------------------------ DOCX
W_NS = 'xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main" xmlns:r="%s"' % REL


def _run(text):
    """Paragraph runs: newlines become <w:br/>, tabs <w:tab/>; spaces preserved."""
    out = []
    for i, line in enumerate(text.split("\n")):
        if i: out.append("<w:br/>")
        for j, seg in enumerate(line.split("\t")):
            if j: out.append("<w:tab/>")
            if seg: out.append('<w:t xml:space="preserve">%s</w:t>' % _x(seg))
    return "<w:r>%s</w:r>" % "".join(out)


def _p(text, style=None, num=False):
    ppr = ""
    if style or num:
        ppr = "<w:pPr>%s%s</w:pPr>" % ('<w:pStyle w:val="%s"/>' % style if style else "",
                                        '<w:numPr><w:ilvl w:val="0"/><w:numId w:val="1"/></w:numPr>' if num else "")
    return "<w:p>%s%s</w:p>" % (ppr, _run(text) if text else "")


def _cell_text(v, b, what):
    if v is None: return ""
    if isinstance(v, bool): return "Sim" if v else "Não"
    if isinstance(v, (int, float)):
        if isinstance(v, float) and not math.isfinite(v): raise SpecError("%s: numbers must be finite" % what)
        return repr(v) if isinstance(v, float) else str(v)
    return b.text(v, what)


def _table(rows, header, b, where):
    if not isinstance(rows, list) or not rows or not all(isinstance(r, list) for r in rows): raise SpecError("%s: rows must be a non-empty list of lists" % where)
    ncol = max(len(r) for r in rows)
    if not 1 <= ncol <= 63: raise SpecError("%s: 1 to 63 columns" % where)
    if len(rows) * ncol > MAX_CELLS: raise SpecError("%s: too many cells" % where)
    width = 9000 // ncol
    grid = "".join('<w:gridCol w:w="%d"/>' % width for _ in range(ncol))
    trs = []
    for i, r in enumerate(rows):
        tcs = []
        for j in range(ncol):
            t = _cell_text(r[j] if j < len(r) else None, b, "%s cell %d,%d" % (where, i + 1, j + 1))
            rpr = '<w:rPr><w:b/></w:rPr>' if header and i == 0 else ""
            body = '<w:p><w:r>%s<w:t xml:space="preserve">%s</w:t></w:r></w:p>' % (rpr, _x(t)) if t else "<w:p/>"
            tcs.append('<w:tc><w:tcPr><w:tcW w:w="%d" w:type="dxa"/></w:tcPr>%s</w:tc>' % (width, body))
        trs.append("<w:tr>%s%s</w:tr>" % ('<w:trPr><w:tblHeader/></w:trPr>' if header and i == 0 else "", "".join(tcs)))
    borders = "".join('<w:%s w:val="single" w:sz="4" w:space="0" w:color="808080"/>' % s for s in ("top", "left", "bottom", "right", "insideH", "insideV"))
    return ('<w:tbl><w:tblPr><w:tblW w:w="0" w:type="auto"/><w:tblBorders>%s</w:tblBorders></w:tblPr><w:tblGrid>%s</w:tblGrid>%s</w:tbl>'
            % (borders, grid, "".join(trs)))


DOCX_STYLES = (XML + '<w:styles ' + W_NS + '>'
               '<w:docDefaults><w:rPrDefault><w:rPr><w:rFonts w:ascii="Calibri" w:hAnsi="Calibri" w:cs="Calibri"/><w:sz w:val="22"/><w:lang w:val="pt-PT"/></w:rPr></w:rPrDefault>'
               '<w:pPrDefault><w:pPr><w:spacing w:after="120"/></w:pPr></w:pPrDefault></w:docDefaults>'
               '<w:style w:type="paragraph" w:default="1" w:styleId="Normal"><w:name w:val="Normal"/></w:style>'
               '<w:style w:type="paragraph" w:styleId="Title"><w:name w:val="Title"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/><w:pPr><w:spacing w:after="240"/></w:pPr><w:rPr><w:b/><w:sz w:val="48"/></w:rPr></w:style>'
               + "".join('<w:style w:type="paragraph" w:styleId="Heading%d"><w:name w:val="heading %d"/><w:basedOn w:val="Normal"/><w:next w:val="Normal"/>'
                         '<w:pPr><w:keepNext/><w:spacing w:before="240" w:after="120"/><w:outlineLvl w:val="%d"/></w:pPr><w:rPr><w:b/><w:sz w:val="%d"/></w:rPr></w:style>'
                         % (n, n, n - 1, s) for n, s in ((1, 36), (2, 30), (3, 26)))
               + '<w:style w:type="paragraph" w:styleId="ListParagraph"><w:name w:val="List Paragraph"/><w:basedOn w:val="Normal"/><w:pPr><w:ind w:left="720"/></w:pPr></w:style>'
               '</w:styles>')
DOCX_NUMBERING = (XML + '<w:numbering %s><w:abstractNum w:abstractNumId="0"><w:multiLevelType w:val="singleLevel"/>'
                  '<w:lvl w:ilvl="0"><w:start w:val="1"/><w:numFmt w:val="bullet"/><w:lvlText w:val="•"/><w:lvlJc w:val="left"/>'
                  '<w:pPr><w:ind w:left="720" w:hanging="360"/></w:pPr></w:lvl></w:abstractNum>'
                  '<w:num w:numId="1"><w:abstractNumId w:val="0"/></w:num></w:numbering>' % W_NS)


def build_docx(spec):
    if not isinstance(spec, dict): raise SpecError("spec must be an object")
    b = _Budget(); created = _created(spec)
    title = b.text(spec.get("title") or "", "title")
    blocks = spec.get("blocks")
    if not isinstance(blocks, list) or not blocks: raise SpecError("blocks must be a non-empty list")
    if len(blocks) > MAX_BLOCKS: raise SpecError("more than %d blocks" % MAX_BLOCKS)
    body = [_p(title, "Title")] if title else []
    for i, bl in enumerate(blocks, 1):
        where = "block %d" % i
        if not isinstance(bl, dict): raise SpecError(where + " must be an object")
        t = bl.get("type")
        if t == "heading":
            lv = bl.get("level", 1)
            if lv not in (1, 2, 3) or isinstance(lv, bool): raise SpecError(where + ": level must be 1, 2 or 3")
            body.append(_p(b.text(bl.get("text"), where), "Heading%d" % lv))
        elif t == "paragraph": body.append(_p(b.text(bl.get("text"), where)))
        elif t == "bullets":
            items = bl.get("items")
            if not isinstance(items, list) or not items or len(items) > MAX_ITEMS: raise SpecError("%s: items must be a list of 1 to %d strings" % (where, MAX_ITEMS))
            body += [_p(b.text(it, where + " item"), "ListParagraph", num=True) for it in items]
        elif t == "table":
            hd = bl.get("header", True)
            if not isinstance(hd, bool): raise SpecError(where + ": header must be a boolean")
            body.append(_table(bl.get("rows"), hd, b, where)); body.append("<w:p/>")
        else: raise SpecError(where + ": type must be heading, paragraph, bullets or table")
    sect = '<w:sectPr><w:pgSz w:w="11906" w:h="16838"/><w:pgMar w:top="1417" w:right="1417" w:bottom="1417" w:left="1417" w:header="708" w:footer="708" w:gutter="0"/></w:sectPr>'
    doc = XML + '<w:document %s><w:body>%s%s</w:body></w:document>' % (W_NS, "".join(body), sect)
    ct = (XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/word/document.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.document.main+xml"/>'
          '<Override PartName="/word/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.styles+xml"/>'
          '<Override PartName="/word/numbering.xml" ContentType="application/vnd.openxmlformats-officedocument.wordprocessingml.numbering+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>')
    doc_rels = (XML + '<Relationships xmlns="%s"><Relationship Id="rId1" Type="%s/styles" Target="styles.xml"/>'
                '<Relationship Id="rId2" Type="%s/numbering" Target="numbering.xml"/></Relationships>' % (PKG_REL, REL, REL))
    return _zip([("[Content_Types].xml", ct), ("_rels/.rels", _root_rels("word/document.xml")), ("docProps/core.xml", _core(title, created)),
                 ("docProps/app.xml", _app("Aurora")), ("word/document.xml", doc), ("word/_rels/document.xml.rels", doc_rels),
                 ("word/styles.xml", DOCX_STYLES), ("word/numbering.xml", DOCX_NUMBERING)])


# ------------------------------------------------------------------ XLSX
_SHEET_BAD = re.compile(r"[\[\]:*?/\\]")


def _col(n):
    s = ""
    n += 1
    while n: n, r = divmod(n - 1, 26); s = chr(65 + r) + s
    return s


def _sheet_name(name, seen, b, i):
    if not isinstance(name, str) or not name.strip(): raise SpecError("sheet %d: name is required" % i)
    name = b.text(name, "sheet %d name" % i).strip()
    if _SHEET_BAD.search(name) or len(name) > 31 or name.startswith("'") or name.endswith("'") or name.lower() == "history":
        raise SpecError("sheet %d: name must have 1-31 characters, none of [ ] : * ? / \\, no leading/trailing apostrophe, not 'History'" % i)
    if name.lower() in seen: raise SpecError("sheet %d: duplicate name" % i)
    seen.add(name.lower()); return name


def build_xlsx(spec):
    if not isinstance(spec, dict): raise SpecError("spec must be an object")
    b = _Budget(); created = _created(spec)
    title = b.text(spec.get("title") or "", "title")
    sheets = spec.get("sheets")
    if not isinstance(sheets, list) or not 1 <= len(sheets) <= MAX_SHEETS: raise SpecError("sheets must be a list of 1 to %d sheets" % MAX_SHEETS)
    strings, sidx, cells_total, seen, parts_sheets = [], {}, 0, set(), []
    for i, sh in enumerate(sheets, 1):
        if not isinstance(sh, dict): raise SpecError("sheet %d must be an object" % i)
        name = _sheet_name(sh.get("name"), seen, b, i)
        rows = sh.get("rows")
        if not isinstance(rows, list) or len(rows) > MAX_ROWS or not all(isinstance(r, list) for r in rows): raise SpecError("sheet %d: rows must be a list of lists (max %d)" % (i, MAX_ROWS))
        xml_rows, maxc = [], 0
        for ri, r in enumerate(rows, 1):
            if len(r) > MAX_COLS: raise SpecError("sheet %d row %d: more than %d columns" % (i, ri, MAX_COLS))
            cells_total += len(r)
            if cells_total > MAX_CELLS: raise SpecError("more than %d cells" % MAX_CELLS)
            cs = []
            for ci, v in enumerate(r):
                ref = "%s%d" % (_col(ci), ri); bold = ' s="1"' if ri == 1 and sh.get("header", True) is True else ""
                if v is None: continue
                if isinstance(v, bool): cs.append('<c r="%s" t="b"%s><v>%d</v></c>' % (ref, bold, v))
                elif isinstance(v, int) and abs(v) <= 2 ** 53: cs.append('<c r="%s"%s><v>%d</v></c>' % (ref, bold, v))
                elif isinstance(v, float):
                    if not math.isfinite(v): raise SpecError("sheet %d cell %s: numbers must be finite" % (i, ref))
                    cs.append('<c r="%s"%s><v>%s</v></c>' % (ref, bold, repr(v)))
                elif isinstance(v, (int, str)):            # big ints stay exact as text; strings are never formulas
                    t = str(v) if isinstance(v, int) else b.text(v, "sheet %d cell %s" % (i, ref))
                    if t not in sidx: sidx[t] = len(strings); strings.append(t)
                    cs.append('<c r="%s" t="s"%s><v>%d</v></c>' % (ref, bold, sidx[t]))
                else: raise SpecError("sheet %d cell %s: only text, numbers, booleans or null" % (i, ref))
                maxc = max(maxc, ci + 1)
            if cs: xml_rows.append('<row r="%d">%s</row>' % (ri, "".join(cs)))
        dim = "A1:%s%d" % (_col(maxc - 1), max(len(rows), 1)) if maxc else "A1"
        pane = ('<sheetViews><sheetView workbookViewId="0"><pane ySplit="1" topLeftCell="A2" activePane="bottomLeft" state="frozen"/></sheetView></sheetViews>'
                if sh.get("header", True) is True and rows else '<sheetViews><sheetView workbookViewId="0"/></sheetViews>')
        parts_sheets.append((name, XML + '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="%s">'
                             '<dimension ref="%s"/>%s<sheetFormatPr defaultRowHeight="15"/><sheetData>%s</sheetData></worksheet>' % (REL, dim, pane, "".join(xml_rows))))
    n = len(parts_sheets)
    wb = (XML + '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" xmlns:r="%s"><sheets>%s</sheets></workbook>'
          % (REL, "".join('<sheet name="%s" sheetId="%d" r:id="rId%d"/>' % (_x(nm), k, k) for k, (nm, _) in enumerate(parts_sheets, 1))))
    wb_rels = (XML + '<Relationships xmlns="%s">%s<Relationship Id="rId%d" Type="%s/styles" Target="styles.xml"/>'
               '<Relationship Id="rId%d" Type="%s/sharedStrings" Target="sharedStrings.xml"/></Relationships>'
               % (PKG_REL, "".join('<Relationship Id="rId%d" Type="%s/worksheet" Target="worksheets/sheet%d.xml"/>' % (k, REL, k) for k in range(1, n + 1)),
                  n + 1, REL, n + 2, REL))
    sst = (XML + '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" count="%d" uniqueCount="%d">%s</sst>'
           % (len(strings), len(strings), "".join('<si><t xml:space="preserve">%s</t></si>' % _x(s) for s in strings)))
    styles = (XML + '<styleSheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main">'
              '<fonts count="2"><font><sz val="11"/><name val="Calibri"/></font><font><b/><sz val="11"/><name val="Calibri"/></font></fonts>'
              '<fills count="2"><fill><patternFill patternType="none"/></fill><fill><patternFill patternType="gray125"/></fill></fills>'
              '<borders count="1"><border><left/><right/><top/><bottom/><diagonal/></border></borders>'
              '<cellStyleXfs count="1"><xf numFmtId="0" fontId="0" fillId="0" borderId="0"/></cellStyleXfs>'
              '<cellXfs count="2"><xf numFmtId="0" fontId="0" fillId="0" borderId="0" xfId="0"/><xf numFmtId="0" fontId="1" fillId="0" borderId="0" xfId="0" applyFont="1"/></cellXfs>'
              '<cellStyles count="1"><cellStyle name="Normal" xfId="0" builtinId="0"/></cellStyles></styleSheet>')
    ct = (XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/>'
          '<Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/xl/workbook.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sheet.main+xml"/>'
          + "".join('<Override PartName="/xl/worksheets/sheet%d.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.worksheet+xml"/>' % k for k in range(1, n + 1))
          + '<Override PartName="/xl/styles.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.styles+xml"/>'
          '<Override PartName="/xl/sharedStrings.xml" ContentType="application/vnd.openxmlformats-officedocument.spreadsheetml.sharedStrings+xml"/>'
          '<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>')
    parts = [("[Content_Types].xml", ct), ("_rels/.rels", _root_rels("xl/workbook.xml")), ("docProps/core.xml", _core(title, created)),
             ("docProps/app.xml", _app("Aurora")), ("xl/workbook.xml", wb), ("xl/_rels/workbook.xml.rels", wb_rels),
             ("xl/styles.xml", styles), ("xl/sharedStrings.xml", sst)]
    parts += [("xl/worksheets/sheet%d.xml" % k, x) for k, (_, x) in enumerate(parts_sheets, 1)]
    return _zip(parts)


# ------------------------------------------------------------------ PPTX (slides: title + bullet points + optional notes-free body)
P_NS = ('xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" xmlns:r="%s" '
        'xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main"' % REL)
MAX_SLIDES, MAX_BULLETS = 200, 30
_EMU_W, _EMU_H = 12192000, 6858000                     # 16:9


def _sp(i, name, ph, x, y, cx, cy, paras):
    return ('<p:sp><p:nvSpPr><p:cNvPr id="%d" name="%s"/><p:cNvSpPr><a:spLocks noGrp="1"/></p:cNvSpPr><p:nvPr>%s</p:nvPr></p:nvSpPr>'
            '<p:spPr><a:xfrm><a:off x="%d" y="%d"/><a:ext cx="%d" cy="%d"/></a:xfrm></p:spPr>'
            '<p:txBody><a:bodyPr/><a:lstStyle/>%s</p:txBody></p:sp>' % (i, name, ph, x, y, cx, cy, paras))


def _apara(text, size, bold=False, bullet=False):
    ppr = '<a:pPr marL="342900" indent="-342900"><a:buFont typeface="Arial"/><a:buChar char="•"/></a:pPr>' if bullet else '<a:pPr><a:buNone/></a:pPr>'
    rpr = '<a:rPr lang="pt-PT" sz="%d"%s dirty="0"/>' % (size, ' b="1"' if bold else "")
    runs = "".join('<a:r>%s<a:t>%s</a:t></a:r>' % (rpr, _x(seg)) if k == 0 else '<a:br>%s</a:br><a:r>%s<a:t>%s</a:t></a:r>' % (rpr, rpr, _x(seg))
                   for k, seg in enumerate(text.split("\n")))
    return "<a:p>%s%s</a:p>" % (ppr, runs or '<a:endParaRPr lang="pt-PT"/>')


_GRP = ('<p:nvGrpSpPr><p:cNvPr id="1" name=""/><p:cNvGrpSpPr/><p:nvPr/></p:nvGrpSpPr>'
        '<p:grpSpPr><a:xfrm><a:off x="0" y="0"/><a:ext cx="0" cy="0"/><a:chOff x="0" y="0"/><a:chExt cx="0" cy="0"/></a:xfrm></p:grpSpPr>')
_THEME = (XML + '<a:theme xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main" name="Aurora"><a:themeElements>'
          '<a:clrScheme name="Aurora"><a:dk1><a:srgbClr val="000000"/></a:dk1><a:lt1><a:srgbClr val="FFFFFF"/></a:lt1>'
          '<a:dk2><a:srgbClr val="1F2937"/></a:dk2><a:lt2><a:srgbClr val="F3F4F6"/></a:lt2>'
          + "".join('<a:accent%d><a:srgbClr val="%s"/></a:accent%d>' % (k, c, k) for k, c in enumerate(("2563EB", "0D9488", "D97706", "DC2626", "7C3AED", "4B5563"), 1))
          + '<a:hlink><a:srgbClr val="2563EB"/></a:hlink><a:folHlink><a:srgbClr val="7C3AED"/></a:folHlink></a:clrScheme>'
          '<a:fontScheme name="Aurora"><a:majorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:majorFont>'
          '<a:minorFont><a:latin typeface="Calibri"/><a:ea typeface=""/><a:cs typeface=""/></a:minorFont></a:fontScheme>'
          '<a:fmtScheme name="Aurora"><a:fillStyleLst>' + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 + '</a:fillStyleLst>'
          '<a:lnStyleLst>' + '<a:ln w="9525"><a:solidFill><a:schemeClr val="phClr"/></a:solidFill></a:ln>' * 3 + '</a:lnStyleLst>'
          '<a:effectStyleLst>' + '<a:effectStyle><a:effectLst/></a:effectStyle>' * 3 + '</a:effectStyleLst>'
          '<a:bgFillStyleLst>' + '<a:solidFill><a:schemeClr val="phClr"/></a:solidFill>' * 3 + '</a:bgFillStyleLst></a:fmtScheme>'
          '</a:themeElements></a:theme>')


def build_pptx(spec):
    """spec = {"title"?, "created"?, "slides": [{"title": str, "bullets": [str]?, "text": str?}]} -> bytes."""
    if not isinstance(spec, dict): raise SpecError("spec must be an object")
    b = _Budget(); created = _created(spec)
    title = b.text(spec.get("title") or "", "title")
    slides = spec.get("slides")
    if not isinstance(slides, list) or not 1 <= len(slides) <= MAX_SLIDES: raise SpecError("slides must be a list of 1 to %d slides" % MAX_SLIDES)
    parts_slides = []
    for i, sl in enumerate(slides, 1):
        where = "slide %d" % i
        if not isinstance(sl, dict): raise SpecError(where + " must be an object")
        st = b.text(sl.get("title", ""), where + " title")
        bullets = sl.get("bullets", [])
        if not isinstance(bullets, list) or len(bullets) > MAX_BULLETS: raise SpecError("%s: bullets must be a list of at most %d strings" % (where, MAX_BULLETS))
        bullets = [b.text(x, where + " bullet") for x in bullets]
        text = b.text(sl.get("text", ""), where + " text")
        if not (st or bullets or text): raise SpecError(where + " is empty")
        body = "".join(_apara(x, 2000, bullet=True) for x in bullets) + (_apara(text, 1800) if text else "")
        shapes = _sp(2, "Title", '<p:ph type="title"/>', 609600, 304800, _EMU_W - 1219200, 1143000, _apara(st, 3600, bold=True))
        if body: shapes += _sp(3, "Content", '<p:ph idx="1"/>', 609600, 1600200, _EMU_W - 1219200, _EMU_H - 2209800, body)
        parts_slides.append(XML + '<p:sld %s><p:cSld><p:spTree>%s%s</p:spTree></p:cSld><p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sld>' % (P_NS, _GRP, shapes))
    n = len(parts_slides)
    master = (XML + '<p:sldMaster %s><p:cSld><p:bg><p:bgRef idx="1001"><a:schemeClr val="bg1"/></p:bgRef></p:bg><p:spTree>%s</p:spTree></p:cSld>'
              '<p:clrMap bg1="lt1" tx1="dk1" bg2="lt2" tx2="dk2" accent1="accent1" accent2="accent2" accent3="accent3" accent4="accent4" accent5="accent5" accent6="accent6" hlink="hlink" folHlink="folHlink"/>'
              '<p:sldLayoutIdLst><p:sldLayoutId id="2147483649" r:id="rId1"/></p:sldLayoutIdLst></p:sldMaster>' % (P_NS, _GRP))
    layout = (XML + '<p:sldLayout %s type="obj" preserve="1"><p:cSld name="Title and Content"><p:spTree>%s</p:spTree></p:cSld>'
              '<p:clrMapOvr><a:masterClrMapping/></p:clrMapOvr></p:sldLayout>' % (P_NS, _GRP))
    pres = (XML + '<p:presentation %s><p:sldMasterIdLst><p:sldMasterId id="2147483648" r:id="rId1"/></p:sldMasterIdLst>'
            '<p:sldIdLst>%s</p:sldIdLst><p:sldSz cx="%d" cy="%d"/><p:notesSz cx="6858000" cy="9144000"/></p:presentation>'
            % (P_NS, "".join('<p:sldId id="%d" r:id="rId%d"/>' % (255 + k, k + 2) for k in range(1, n + 1)), _EMU_W, _EMU_H))
    rel = lambda rid, typ, tgt: '<Relationship Id="%s" Type="%s/%s" Target="%s"/>' % (rid, REL, typ, tgt)
    pres_rels = (XML + '<Relationships xmlns="%s">%s%s%s</Relationships>'
                 % (PKG_REL, rel("rId1", "slideMaster", "slideMasters/slideMaster1.xml"), rel("rId2", "theme", "theme/theme1.xml"),
                    "".join(rel("rId%d" % (k + 2), "slide", "slides/slide%d.xml" % k) for k in range(1, n + 1))))
    master_rels = XML + '<Relationships xmlns="%s">%s%s</Relationships>' % (PKG_REL, rel("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"), rel("rId2", "theme", "../theme/theme1.xml"))
    layout_rels = XML + '<Relationships xmlns="%s">%s</Relationships>' % (PKG_REL, rel("rId1", "slideMaster", "../slideMasters/slideMaster1.xml"))
    slide_rels = XML + '<Relationships xmlns="%s">%s</Relationships>' % (PKG_REL, rel("rId1", "slideLayout", "../slideLayouts/slideLayout1.xml"))
    pml = "application/vnd.openxmlformats-officedocument.presentationml"
    ct = (XML + '<Types xmlns="http://schemas.openxmlformats.org/package/2006/content-types">'
          '<Default Extension="rels" ContentType="application/vnd.openxmlformats-package.relationships+xml"/><Default Extension="xml" ContentType="application/xml"/>'
          '<Override PartName="/ppt/presentation.xml" ContentType="%s.presentation.main+xml"/>'
          '<Override PartName="/ppt/slideMasters/slideMaster1.xml" ContentType="%s.slideMaster+xml"/>'
          '<Override PartName="/ppt/slideLayouts/slideLayout1.xml" ContentType="%s.slideLayout+xml"/>'
          '<Override PartName="/ppt/theme/theme1.xml" ContentType="application/vnd.openxmlformats-officedocument.theme+xml"/>'
          '%s<Override PartName="/docProps/core.xml" ContentType="application/vnd.openxmlformats-package.core-properties+xml"/>'
          '<Override PartName="/docProps/app.xml" ContentType="application/vnd.openxmlformats-officedocument.extended-properties+xml"/></Types>'
          % (pml, pml, pml, "".join('<Override PartName="/ppt/slides/slide%d.xml" ContentType="%s.slide+xml"/>' % (k, pml) for k in range(1, n + 1))))
    parts = [("[Content_Types].xml", ct), ("_rels/.rels", _root_rels("ppt/presentation.xml")), ("docProps/core.xml", _core(title, created)),
             ("docProps/app.xml", _app("Aurora")), ("ppt/presentation.xml", pres), ("ppt/_rels/presentation.xml.rels", pres_rels),
             ("ppt/slideMasters/slideMaster1.xml", master), ("ppt/slideMasters/_rels/slideMaster1.xml.rels", master_rels),
             ("ppt/slideLayouts/slideLayout1.xml", layout), ("ppt/slideLayouts/_rels/slideLayout1.xml.rels", layout_rels),
             ("ppt/theme/theme1.xml", _THEME)]
    for k, x in enumerate(parts_slides, 1): parts += [("ppt/slides/slide%d.xml" % k, x), ("ppt/slides/_rels/slide%d.xml.rels" % k, slide_rels)]
    return _zip(parts)
