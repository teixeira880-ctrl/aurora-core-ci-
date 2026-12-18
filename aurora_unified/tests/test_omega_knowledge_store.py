"""Persistent knowledge store (knowledge_store.py): manual import, licence gate, FTS search with provenance, reviews.
FICTITIOUS documents only. Run: python -B -m unittest discover -s tests -p 'test_omega_knowledge_store.py'"""
import json, sys, tempfile, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import knowledge_store as ks
import knowledge_ingest as ki

DOC = ("FICHA TECNICA FICTICIA - argamassa de reboco XYZ\n\nConsumo declarado: 1,5 kg/m2 por mm de espessura.\n\n"
       "Aplicacao em duas camadas.\f"
       "Pagina 2\n\nTempo de secagem entre camadas: ver condicoes de obra.\n\nNao aplicar sobre suporte gelado.").encode()
META = {"authority": "manufacturer", "title": "Ficha tecnica FICTICIA argamassa XYZ", "reference": "fixture", "publisher": "Fabricante ficticio",
        "jurisdiction": "EU", "language": "pt", "version": "2025-01", "date": "2025-01-10",
        "licence": {"name": "uso interno autorizado (fixture)", "storage": True, "excerpts": True}}
FIELDS = {"id": "kn.materials.argamassa_xyz_consumo", "domain": "materials", "node": None, "concept": "Consumo declarado argamassa XYZ (ficticio)",
          "definition": "Consumo por m2 e por mm declarado pelo fabricante.", "methodology": "valor declarado",
          "variables": [{"symbol": "c", "meaning": "consumo", "unit": "kg/m2/mm"}]}


class Store(unittest.TestCase):
    def setUp(self):
        self.p = Path(tempfile.mkdtemp(prefix="kstore-")) / "k.sqlite3"
        self.s = ks.Store(self.p)

    def tearDown(self): self.s.close()

    def test_import_persist_search_with_provenance(self):
        r = self.s.import_document(DOC, META, imported_by="tecnico-1")
        self.assertEqual((r["text_stored"], r["validation_state"]), (True, "unreviewed"))
        self.assertGreaterEqual(r["passages"], 5)
        self.s.close(); self.s = ks.Store(self.p)                        # persistence across connections
        h = self.s.search("consumo espessura")
        self.assertTrue(h["passages"]); top = h["passages"][0]
        self.assertEqual((top["page"], top["source"]["version"], top["source"]["jurisdiction"]), ("1", "2025-01", "EU"))
        self.assertIn("1,5 kg/m2", top["excerpt"]); self.assertIn("not knowledge learned", h["note"])
        self.assertEqual(self.s.search("suporte gelado")["passages"][0]["page"], "2")
        with self.assertRaises(ks.StoreError): self.s.import_document(DOC, META, imported_by="tecnico-1")      # same sha256

    def test_licence_controls_storage_and_excerpts(self):
        with self.assertRaises(ki.IngestError): self.s.import_document(DOC, dict(META, licence=None), imported_by="x")
        std = dict(META, authority="standard_body", title="Norma FICTICIA", licence={"name": "copyright", "storage": True, "excerpts": True})
        r = self.s.import_document(DOC, std, imported_by="x")
        self.assertEqual((r["text_stored"], r["passages"]), (False, 0))                                   # metadata only
        lic = dict(META, title="Norma FICTICIA licenciada", authority="standard_body", licence={"name": "assinatura", "storage": True, "excerpts": False,
                   "evidence": {"reference": "contrato FICTICIO", "holder": "empresa", "scope": "uso interno"}})
        self.s.import_document(DOC + b" ", lic, imported_by="x")
        hit = [p for p in self.s.search("argamassa")["passages"] if p["source"]["title"] == "Norma FICTICIA licenciada"][0]
        self.assertIsNone(hit["excerpt"]); self.assertIn("excerpt_withheld", hit)                         # stored, searchable, not reproduced

    def test_faithfulness_of_cited_quotes(self):
        r = self.s.import_document(DOC, META, imported_by="tecnico-1")
        std = self.s.import_document(DOC + b"  ", dict(META, authority="standard_body", title="Norma FICTICIA 2",
                                     licence={"name": "copyright", "storage": True, "excerpts": True}), imported_by="x")
        v = self.s.verify_claims([
            {"sha256": r["sha256"], "page": "1", "quote": "consumo declarado:  1,5 KG/m2 por mm"},          # supported (normalised)
            {"sha256": r["sha256"], "page": "2", "quote": "Consumo declarado: 1,5 kg/m2 por mm"},           # wrong page
            {"sha256": r["sha256"], "page": "1", "quote": "Consumo declarado: 2,5 kg/m2 por mm"},           # altered number
            {"sha256": std["sha256"], "page": "1", "quote": "Consumo declarado: 1,5 kg/m2"},                # text not stored
            {"sha256": "0" * 64, "page": "1", "quote": "qualquer coisa citada"},
            {"sha256": r["sha256"], "page": "1", "quote": "1,5"},                                            # too short to prove anything
            {"sha256": r["sha256"], "page": "1"}])
        self.assertEqual([c["status"] for c in v["claims"]], ["supported", "not_found", "not_found", "unverifiable_text_not_stored",
                                                               "unknown_source", "quote_too_short", "invalid_claim"])
        self.assertEqual((v["supported"], v["total"], v["faithful"]), (1, 7, False))
        with self.assertRaises(ks.StoreError): self.s.verify_claims([])

    def test_entries_and_reviews(self):
        r = self.s.import_document(DOC, META, imported_by="tecnico-1")
        e = self.s.add_entry(r["source_id"], FIELDS, page="1", extracted_by="model")
        self.assertEqual((e["validation_state"], e["source"]["value_class"]), ("unreviewed", "inferred"))
        self.assertEqual(self.s.review(e["id"], "eng-a", "approve"), "single_source")
        self.assertEqual(self.s.review(e["id"], "eng-a", "approve"), "single_source")                     # same reviewer twice: still one
        self.assertEqual(self.s.review(e["id"], "eng-b", "approve"), "expert_reviewed")
        e2 = self.s.add_entry(r["source_id"], dict(FIELDS, id="kn.materials.argamassa_xyz_b"), page="1", extracted_by="human", extractor="tecnico-1")
        with self.assertRaises(ks.StoreError): self.s.review(e2["id"], "tecnico-1", "approve")             # no self-review
        self.assertEqual(self.s.search("consumo")["entries"][0]["validation_state"], "expert_reviewed")

    def test_cli(self):
        d = Path(tempfile.mkdtemp(prefix="kcli-")); (d / "a.txt").write_bytes(DOC); (d / "a.json").write_text(json.dumps(META))
        self.assertEqual(ks.main(["--db", str(d / "k.sqlite3"), "import", "--file", str(d / "a.txt"), "--meta", str(d / "a.json"), "--by", "t"]), 0)
        self.assertEqual(ks.main(["--db", str(d / "k.sqlite3"), "search", "secagem"]), 0)


if __name__ == "__main__":
    unittest.main()
