"""Testes dos leitores de ficheiros da Aurora (aurora_unified/file_readers.py). Sem dependências além de Pillow.

Fixtures em ops/fixtures: medicoes.xls (gerado com xlwt e conferido com xlrd), planta_mm.dxf (gerado com ezdxf e conferido
com o ezdxf), plan_test.dxf (fixture do ConstruPilot), moradia_teste.rvt (contentor CFB gerado por ops/cfb_test_writer.py e
conferido com o olefile), caderno.docx (python-docx).
"""
import base64, io, json, os, sys, unittest, zipfile
HERE = os.path.dirname(os.path.abspath(__file__)); FX = os.path.join(HERE, "fixtures")
sys.path[:0] = [HERE, os.path.join(HERE, "..", "aurora_unified")]
import file_readers as F
import cfb_test_writer as W


def fx(name):
    with open(os.path.join(FX, name), "rb") as f: return f.read()


def xlsx_bytes():
    b = io.BytesIO(); z = zipfile.ZipFile(b, "w")
    z.writestr("[Content_Types].xml", "<Types/>")
    z.writestr("xl/workbook.xml", '<workbook xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main" '
               'xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><sheets>'
               '<sheet name="Mapa" sheetId="1" r:id="rId1"/></sheets></workbook>')
    z.writestr("xl/_rels/workbook.xml.rels", '<Relationships xmlns="http://schemas.openxmlformats.org/package/2006/relationships">'
               '<Relationship Id="rId1" Target="worksheets/sheet1.xml"/></Relationships>')
    z.writestr("xl/sharedStrings.xml", '<sst xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><si><t>Artigo</t></si>'
               '<si><t>Betão C25/30</t></si><si><t>Qtd</t></si></sst>')
    z.writestr("xl/worksheets/sheet1.xml", '<worksheet xmlns="http://schemas.openxmlformats.org/spreadsheetml/2006/main"><sheetData>'
               '<row r="1"><c r="A1" t="s"><v>0</v></c><c r="B1" t="s"><v>2</v></c></row>'
               '<row r="2"><c r="A2" t="s"><v>1</v></c><c r="B2"><v>12.5</v></c></row>'
               '<row r="3"><c r="B3"><f>B2*2</f><v>25</v></c></row></sheetData></worksheet>')
    z.close(); return b.getvalue()


class FileReaderTests(unittest.TestCase):
    def test_detect(self):
        self.assertEqual(F.detect("a.dxf", fx("plan_test.dxf")), "dxf")
        self.assertEqual(F.detect("x", xlsx_bytes()), "xlsx")
        self.assertEqual(F.detect("m.rvt", fx("moradia_teste.rvt")), "rvt")
        self.assertEqual(F.detect("m.xls", fx("medicoes.xls")), "xls")
        self.assertEqual(F.detect("c.docx", fx("caderno.docx")), "docx")
        self.assertEqual(F.detect("n.json", b'{"a":1}'), "json")
        self.assertEqual(F.detect("x.pdf", b"%PDF-1.7"), "pdf")

    def test_dxf_construpilot_fixture(self):
        r = F.read("plan_test.dxf", fx("plan_test.dxf")); s = r["summary"]
        self.assertEqual(s["unidades"], "m"); self.assertEqual(s["entidades"], 7)
        self.assertEqual(s["por_camada"]["PAREDES"]["comprimento_m"], 81.0); self.assertEqual(s["por_camada"]["PAREDES"]["area_fechada_m2"], 180.0)
        self.assertEqual(s["cotas"][0]["medida"], 12.0); self.assertIn("Sala 90 m²", s["textos"])

    def test_dxf_mm_blocks_arcs(self):   # valores conferidos com o ezdxf
        s = F.read("planta_mm.dxf", fx("planta_mm.dxf"))["summary"]
        self.assertEqual(s["unidades"], "mm"); self.assertEqual(s["por_camada"]["PAREDES"]["comprimento_m"], 31.0)
        self.assertEqual(s["por_camada"]["PAREDES"]["area_fechada_m2"], 40.0)
        self.assertAlmostEqual(s["por_camada"]["PILARES"]["area_fechada_m2"], 0.7854, places=4)
        self.assertAlmostEqual(s["por_camada"]["PORTAS"]["comprimento_m"], 1.4137, places=4)
        self.assertEqual(s["blocos_inseridos"], {"PORTA90": 3}); self.assertEqual(s["cotas"][0]["medida"], 8.0)
        self.assertEqual(s["textos"], ["Quarto 1\nÁrea 20 m²"])

    def test_dxf_without_units_says_so(self):
        dxf = "0\nSECTION\n2\nENTITIES\n0\nLINE\n8\nA\n10\n0\n20\n0\n11\n3\n21\n4\n0\nENDSEC\n0\nEOF\n".encode()
        r = F.read("x.dxf", dxf)
        self.assertEqual(r["summary"]["por_camada"]["A"]["comprimento_unid_desenho"], 5.0); self.assertTrue(any("Unidades" in l for l in r["limits"]))

    def test_xlsx(self):
        r = F.read("mapa.xlsx", xlsx_bytes())
        self.assertEqual(r["summary"]["folhas"][0]["nome"], "Mapa"); self.assertEqual(r["summary"]["formulas"], 1)
        self.assertIn("2: Betão C25/30 | 12.5", r["text"]); self.assertIn("3:  | 25", r["text"])

    def test_xls_biff8(self):   # conferido com o xlrd
        r = F.read("medicoes.xls", fx("medicoes.xls"))
        self.assertEqual([f["nome"] for f in r["summary"]["folhas"]], ["Medições", "Preços"])
        self.assertIn("2: Betão C25/30 | m3 | 12.5", r["text"]); self.assertIn("5: Nota com acentos: ação, coração", r["text"])
        self.assertIn("300: item 299 | 448.5", r["text"])

    def test_docx(self):
        r = F.read("caderno.docx", fx("caderno.docx"))
        self.assertEqual(r["summary"], {"paragrafos": 2, "tabelas": 1}); self.assertIn("Sapatas | 4", r["text"])

    def test_revit_container(self):
        r = F.read("moradia.rvt", fx("moradia_teste.rvt")); s = r["summary"]
        self.assertEqual(s["versao_revit"], "2024"); self.assertEqual(s["worksharing"], "Not enabled")
        self.assertNotIn("modelo_central", s); self.assertTrue(s["pre_visualizacao"]); self.assertIn("Global/Latest", s["exemplo_partes"])
        self.assertTrue(base64.b64decode(r["preview_png"]).startswith(b"\x89PNG")); self.assertTrue(any("IFC" in l for l in r["limits"]))

    def test_cfb_reader_mini_and_regular(self):
        raw = W.build({"Pequeno": b"a" * 100, "Grande": bytes(range(256)) * 40}, {"Pasta": {"Dentro": b"b" * 5000}})
        cf = F.CFB(raw)
        self.assertEqual(cf.read("Pequeno"), b"a" * 100); self.assertEqual(cf.read("Grande"), bytes(range(256)) * 40)
        self.assertEqual(cf.read("Pasta/Dentro"), b"b" * 5000)

    def test_dgn_and_navis(self):
        self.assertIn("DGN v7", F.read("p.dgn", bytes([0x08, 0x09, 0xFE, 0x02]) + b"\0" * 100)["summary"]["formato"])
        self.assertEqual(F.read("p.dgn", W.build({"Dgn~H": b"x" * 10}))["summary"]["formato"], "MicroStation DGN v8")
        self.assertIn("Navisworks", F.read("m.nwd", b"NWD-header" + b"\0" * 64)["summary"]["formato"])

    def test_images_other_formats(self):
        from PIL import Image
        for fmt, ext in (("WEBP", "webp"), ("TIFF", "tif"), ("BMP", "bmp"), ("GIF", "gif")):
            b = io.BytesIO(); Image.new("RGB", (30, 20), (10, 120, 200)).save(b, fmt)
            r = F.read("x." + ext, b.getvalue())
            self.assertEqual(r["kind"], "image_other"); self.assertEqual((r["summary"]["largura"], r["summary"]["altura"]), (30, 20))
            self.assertTrue(base64.b64decode(r["png"]).startswith(b"\x89PNG"))

    def test_text_json_xml_and_safety(self):
        self.assertIn("ação", F.read("n.txt", "ação".encode("cp1252"))["text"])
        self.assertEqual(F.read("d.json", b'{"type":"FeatureCollection","features":[1,2]}')["summary"]["geojson_features"], 2)
        self.assertEqual(F.read("d.xml", b"<obra><artigo>Betao</artigo><artigo>Aco</artigo></obra>")["summary"]["etiquetas_mais_frequentes"]["artigo"], 2)
        with self.assertRaises(ValueError): F.read("bomb.xml", b'<?xml version="1.0"?><!DOCTYPE l [<!ENTITY a "aaaa">]><l>&a;</l>')

    def test_large_file_context_is_cut_to_relevant_lines(self):   # AC-FILE-01 F03: conteúdo a mais é recusado pelo modelo local
        import orchestrator as o
        r = F.read("medicoes.xls", fx("medicoes.xls"))
        ctx, cut = o.file_context(r["text"], "Quantos m3 de betão C25/30 estão na folha Medições?")
        self.assertLessEqual(len(ctx), o.FILE_TEXT_BUDGET); self.assertIn("Betão C25/30 | m3 | 12.5", ctx); self.assertIsNotNone(cut)
        ctx, cut = o.file_context("curto", "x"); self.assertEqual((ctx, cut), ("curto", None))

    def test_orchestrator_plan_and_context(self):
        import asyncio, orchestrator as o
        self.assertEqual(o.plan("o que tem este desenho?", ["dxf"], {}), ["readfile", "chat"])
        self.assertEqual(o.plan("", ["image_other"], {}), ["image"])
        class Run:
            policy = type("AllowAll", (), {"require_scope": staticmethod(lambda s: s), "require_model": staticmethod(lambda m: m)})()   # integration with PR #1 (F03): s_readfile checks the scope
            async def worker(self, name, op, **p):
                return F.read(p["filename"], base64.b64decode(p["data"]))
        run = Run(); run.limits = []; out = {}
        asyncio.run(o.s_readfile(run, "plan_test.dxf", fx("plan_test.dxf"), "Qual a área?", out))
        self.assertEqual(out["file"]["kind"], "dxf"); self.assertIn("180", out["_filectx"])


if __name__ == "__main__":
    unittest.main()


class FileContextStems(unittest.TestCase):
    def test_plural_finds_singular(self):
        import orchestrator as O
        lines = ["cab %d" % i for i in range(12)] + ["- outra %d" % i for i in range(200)] + ["- Mechanical Equipment (Equipamento mecânico): 47 elementos"]
        ctx, _ = O.file_context("\n".join(lines), "Quantos equipamentos mecânicos tem?", 600)
        self.assertIn("Equipamento mecânico", ctx)


class DwgNative(unittest.TestCase):
    """Genesis fase II: a leitura de DWG (conversão local LibreDWG -> DXF) passou a estar no código, em vez do patch
    ops/dwg/aplicar_dwg.py aplicado só no servidor. A conversão é substituída por um DXF conhecido; o LibreDWG não corre."""
    def test_dwg_is_read_through_the_dxf_reader(self):
        import dwg_libredwg
        orig = dwg_libredwg.dwg_to_dxf
        dwg_libredwg.dwg_to_dxf = lambda raw: (fx("plan_test.dxf"), {})
        try: r = F.read("planta.dwg", b"AC1032" + b"\0" * 64)
        finally: dwg_libredwg.dwg_to_dxf = orig
        self.assertEqual(r["summary"].get("convertido_de"), "DWG (LibreDWG local)")
