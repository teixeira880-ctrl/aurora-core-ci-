"""office_writer: DOCX/XLSX generation from an untrusted spec.

Oracles, in increasing independence:
1. Aurora's own reader (file_readers.py, written separately for PR #3).
2. openpyxl / python-docx (MIT, dev-only; skipped when not installed): content AND types read back.
3. LibreOffice headless conversion (skipped when soffice is absent): converted text compared with the spec.
None of these is Microsoft Office: opening in Word/Excel without a repair prompt is NOT verified here."""
import csv, hashlib, io, os, shutil, subprocess, sys, tempfile, unittest, zipfile
from pathlib import Path

AU = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(AU))
import office_writer as OW
import file_readers as FR

try:
    import openpyxl, docx  # noqa: F401
    HAVE_LOADERS = True
except ImportError: HAVE_LOADERS = False
SOFFICE = shutil.which("soffice")

NASTY = ["=SUM(A1:A2)", "+1+1", "-2+3", "@cmd", "a & b < c > d \"q\" 'a'", "]]> fim", "nul\x00here\x07bell", "olá\tmundo", "linha1\nlinha2"]
DOCX_SPEC = {"title": "Relatório de obra", "created": "2026-12-09T10:00:00Z", "blocks": [
    {"type": "heading", "level": 1, "text": "Resumo"},
    {"type": "paragraph", "text": "Betão C25/30 — volume total 46,224 m³ & mais <coisas>."},
    {"type": "bullets", "items": ["Laje 240 m²", "Espessura 18 cm", "=HYPERLINK(\"http://x\")"]},
    {"type": "heading", "level": 2, "text": "Quantidades"},
    {"type": "table", "rows": [["Elemento", "Volume (m³)"], ["Laje", 43.2], ["Desperdício 7%", 3.024], ["Total", "46,224"]]},
    {"type": "paragraph", "text": NASTY[6]}]}
XLSX_SPEC = {"title": "Mapa", "created": "2026-12-09T10:00:00Z", "sheets": [
    {"name": "Quantidades", "rows": [["Elemento", "Volume", "Confirmado"], ["Laje", 43.2, True], ["Viga", 7, False], ["Grande", 2 ** 60, None]]},
    {"name": "Texto perigoso", "rows": [[s] for s in NASTY]}]}


PPTX_SPEC = {"title": "Apresentação", "created": "2026-12-09T10:00:00Z", "slides": [
    {"title": "Obra Lote 2", "bullets": ["Betão: 46,224 m³", "Prazo & custo <estimados>", "=CMD()"]},
    {"title": "Notas", "text": "Texto livre\nsegunda linha"},
    {"title": "Riscos", "bullets": [NASTY[6]]}]}


def clean(s): return OW._ILLEGAL.sub("", s)


class Validation(unittest.TestCase):
    def test_refusals(self):
        bad_docx = [None, {}, {"blocks": []}, {"blocks": [{"type": "script", "text": "x"}]}, {"blocks": [{"type": "heading", "level": 4, "text": "x"}]},
                    {"blocks": [{"type": "heading", "level": True, "text": "x"}]}, {"blocks": [{"type": "paragraph", "text": 5}]},
                    {"blocks": [{"type": "paragraph", "text": "x" * (OW.MAX_TEXT + 1)}]}, {"blocks": [{"type": "table", "rows": []}]},
                    {"blocks": [{"type": "table", "rows": [[float("nan")]]}]}, {"blocks": [{"type": "paragraph", "text": "x"}], "created": "ontem"},
                    {"blocks": [{"type": "paragraph", "text": "x"}] * (OW.MAX_BLOCKS + 1)}]
        for s in bad_docx:
            with self.subTest(s=str(s)[:60]), self.assertRaises(OW.SpecError): OW.build_docx(s)
        bad_xlsx = [{"sheets": []}, {"sheets": [{"name": "a/b", "rows": []}]}, {"sheets": [{"name": "x" * 32, "rows": []}]},
                    {"sheets": [{"name": "A", "rows": []}, {"name": "a", "rows": []}]}, {"sheets": [{"name": "History", "rows": []}]},
                    {"sheets": [{"name": "'q", "rows": []}]}, {"sheets": [{"name": "A", "rows": [[{"f": "SUM(A1)"}]]}]},
                    {"sheets": [{"name": "A", "rows": [[float("inf")]]}]}, {"sheets": [{"name": "A", "rows": [[0] * (OW.MAX_COLS + 1)]}]},
                    {"sheets": [{"name": "A", "rows": [[0] * 1000] * 201}]}]
        for s in bad_xlsx:
            with self.subTest(s=str(s)[:60]), self.assertRaises(OW.SpecError): OW.build_xlsx(s)

    def test_pptx_refusals(self):
        for s in ({"slides": []}, {"slides": [{}]}, {"slides": [{"title": 3}]}, {"slides": [{"title": "a", "bullets": "x"}]},
                  {"slides": [{"title": "a", "bullets": ["x"] * (OW.MAX_BULLETS + 1)}]}, {"slides": [{"title": "a"}] * (OW.MAX_SLIDES + 1)}):
            with self.subTest(s=str(s)[:60]), self.assertRaises(OW.SpecError): OW.build_pptx(s)

    def test_deterministic_and_no_active_content(self):
        for build, spec in ((OW.build_docx, DOCX_SPEC), (OW.build_xlsx, XLSX_SPEC), (OW.build_pptx, PPTX_SPEC)):
            a, b = build(spec), build(dict(spec))
            self.assertEqual(hashlib.sha256(a).hexdigest(), hashlib.sha256(b).hexdigest())
            z = zipfile.ZipFile(io.BytesIO(a))
            self.assertTrue(all(i.date_time == (1980, 1, 1, 0, 0, 0) for i in z.infolist()))
            allxml = b"".join(z.read(n) for n in z.namelist())
            for bad in (b"<f>", b"TargetMode=\"External\"", b"hyperlink", b"vbaProject", b"oleObject", b"<w:fldSimple", b"instrText"):
                self.assertNotIn(bad, allxml)
            for n in z.namelist():                       # every part is well-formed XML
                FR._safe_xml(z.read(n))


class OwnReader(unittest.TestCase):
    def test_docx(self):
        t = FR.read_docx(OW.build_docx(DOCX_SPEC))["text"]
        for s in ("Relatório de obra", "Resumo", "46,224 m³ & mais <coisas>.", "=HYPERLINK(\"http://x\")", "Laje | 43.2", "Total | 46,224", "nulherebell"):
            self.assertIn(s, t)

    def test_xlsx(self):
        r = FR.read_xlsx(OW.build_xlsx(XLSX_SPEC))
        self.assertEqual(r["summary"]["formulas"], 0)
        self.assertIn("2: Laje | 43.2 | True", r["text"]); self.assertIn("=SUM(A1:A2)", r["text"]); self.assertIn(str(2 ** 60), r["text"])


@unittest.skipUnless(HAVE_LOADERS, "openpyxl/python-docx not installed (dev-only oracles)")
class IndependentLoaders(unittest.TestCase):
    def test_openpyxl_values_and_types(self):
        wb = openpyxl.load_workbook(io.BytesIO(OW.build_xlsx(XLSX_SPEC)))
        self.assertEqual(wb.sheetnames, ["Quantidades", "Texto perigoso"])
        q = [[c.value for c in r] for r in wb["Quantidades"].iter_rows()]
        self.assertEqual(q, [["Elemento", "Volume", "Confirmado"], ["Laje", 43.2, True], ["Viga", 7, False], ["Grande", str(2 ** 60), None]])
        self.assertTrue(wb["Quantidades"]["A1"].font.b)
        t = wb["Texto perigoso"]
        for i, s in enumerate(NASTY, 1):
            c = t.cell(row=i, column=1)
            self.assertEqual(c.data_type, "s"); self.assertEqual(c.value, clean(s))   # text, never a formula
        self.assertEqual(wb.properties.title, "Mapa")

    def test_python_docx_structure(self):
        d = docx.Document(io.BytesIO(OW.build_docx(DOCX_SPEC)))
        paras = [(p.style.name, p.text) for p in d.paragraphs if p.text]
        self.assertEqual(paras[0], ("Title", "Relatório de obra"))
        self.assertIn(("Heading 1", "Resumo"), paras); self.assertIn(("Heading 2", "Quantidades"), paras)
        self.assertIn(("List Paragraph", "Laje 240 m²"), paras)
        self.assertEqual(len(d.tables), 1)
        self.assertEqual([[c.text for c in r.cells] for r in d.tables[0].rows][-1], ["Total", "46,224"])
        self.assertEqual(d.core_properties.title, "Relatório de obra")
        self.assertEqual(d.core_properties.created.year, 2026)

    def test_python_pptx_structure(self):
        try: import pptx
        except ImportError: self.skipTest("python-pptx not installed")
        pr = pptx.Presentation(io.BytesIO(OW.build_pptx(PPTX_SPEC)))
        got = [[(sh.name, sh.text_frame.text.replace("\x0b", "\n")) for sh in sl.shapes] for sl in pr.slides]
        self.assertEqual(got[0], [("Title", "Obra Lote 2"), ("Content", "Betão: 46,224 m³\nPrazo & custo <estimados>\n=CMD()")])
        self.assertEqual(got[1], [("Title", "Notas"), ("Content", "Texto livre\nsegunda linha")])
        self.assertEqual(got[2][1][1], clean(NASTY[6]))
        self.assertEqual(pr.core_properties.title, "Apresentação")


@unittest.skipUnless(SOFFICE, "LibreOffice not installed")
class LibreOffice(unittest.TestCase):
    def convert(self, data, ext, to):
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / ("in." + ext); src.write_bytes(data)
            r = subprocess.run([SOFFICE, "-env:UserInstallation=file://%s/profile" % d, "--headless", "--convert-to", to, "--outdir", d, str(src)],
                               capture_output=True, text=True, timeout=180)
            out = [p for p in Path(d).iterdir() if p.name.startswith("in.") and p.suffix != "." + ext]
            self.assertTrue(out, r.stdout + r.stderr)
            return out[0].read_text(encoding="utf-8", errors="replace")

    def test_docx_to_text(self):
        t = self.convert(OW.build_docx(DOCX_SPEC), "docx", "txt:Text (encoded):UTF8")
        for s in ("Relatório de obra", "Resumo", "46,224 m³ & mais <coisas>.", "Laje 240 m²", "46,224"):
            self.assertIn(s, t)

    def test_pptx_to_pdf_text(self):
        try: import pypdf
        except ImportError: self.skipTest("pypdf not installed")
        with tempfile.TemporaryDirectory() as d:
            src = Path(d) / "in.pptx"; src.write_bytes(OW.build_pptx(PPTX_SPEC))
            subprocess.run([SOFFICE, "-env:UserInstallation=file://%s/profile" % d, "--headless", "--convert-to", "pdf", "--outdir", d, str(src)],
                           capture_output=True, timeout=180)
            r = pypdf.PdfReader(str(Path(d) / "in.pdf"))
            self.assertEqual(len(r.pages), 3)
            t = [pg.extract_text() for pg in r.pages]
        self.assertIn("Obra Lote 2", t[0]); self.assertIn("Prazo & custo <estimados>", t[0]); self.assertIn("=CMD()", t[0])
        self.assertIn("segunda linha", t[1])

    def test_xlsx_first_sheet_to_csv(self):
        t = self.convert(OW.build_xlsx(XLSX_SPEC), "xlsx", "csv:Text - txt - csv (StarCalc):44,34,76")
        rows = list(csv.reader(io.StringIO(t.lstrip("﻿"))))
        self.assertEqual(rows[0], ["Elemento", "Volume", "Confirmado"])
        self.assertEqual(rows[1][:2], ["Laje", "43.2"]); self.assertIn(rows[1][2].upper(), ("TRUE", "VERDADEIRO"))


if __name__ == "__main__":
    unittest.main()
