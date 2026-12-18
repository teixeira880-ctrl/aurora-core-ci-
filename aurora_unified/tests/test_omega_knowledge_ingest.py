"""Knowledge ingestion (knowledge_ingest.py): licence gate, standards as metadata, drafts unreviewed. FICTITIOUS sources.
Run: python -B -m unittest discover -s tests -p 'test_omega_knowledge_ingest.py'"""
import sys, unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import knowledge_ingest as ki
import knowledge

FT = {"authority": "manufacturer", "title": "Ficha tecnica FICTICIA tinta XYZ", "reference": "fixture", "publisher": "Fabricante ficticio",
      "jurisdiction": "EU", "language": "pt", "version": "2025-03", "date": "2025-03-01", "licence": {"name": "uso interno autorizado (fixture)", "storage": True, "excerpts": True}}
FIELDS = {"id": "kn.materials.tinta_xyz_rendimento", "domain": "materials", "node": "materials.rendimentos", "concept": "Rendimento declarado tinta XYZ (ficticio)",
          "definition": "Rendimento por demao declarado pelo fabricante.", "methodology": "valor declarado", "variables": [{"symbol": "r", "meaning": "rendimento", "unit": "m2/l"}]}


class Ingest(unittest.TestCase):
    def test_manufacturer_draft_is_unreviewed_and_traceable(self):
        s = ki.register_source(b"%PDF fake bytes", FT)
        e = ki.draft_entry(s, FIELDS, page="2", extracted_by="model", excerpt="Rendimento: 10 a 12 m2/L por demao.")
        self.assertEqual((e["knowledge_class"], e["validation_state"], e["binding"], e["source"]["value_class"]), ("manufacturer", "unreviewed", False, "inferred"))
        self.assertEqual(len(e["source"]["sha256"]), 64); self.assertEqual(e["source"]["page"], "2")
        h = ki.draft_entry(s, dict(FIELDS, id="kn.materials.tinta_xyz_b"), page="2", extracted_by="human", extractor="tecnico-1")
        self.assertEqual(h["source"]["value_class"], "observed")

    def test_licence_gate_and_standards_metadata_only(self):
        with self.assertRaises(ki.IngestError): ki.register_source(b"x", dict(FT, licence=None))
        std = ki.register_source(b"x", dict(FT, authority="standard_body", title="Norma FICTICIA", licence={"name": "copyright", "storage": True, "excerpts": True}))
        self.assertEqual(std["licence"], {"name": "copyright", "storage": False, "excerpts": False, "evidence": None})   # metadata only by default
        lic = ki.register_source(b"x", dict(FT, authority="standard_body", title="Norma FICTICIA", licence={"name": "assinatura", "storage": True, "excerpts": False,
                                 "evidence": {"reference": "contrato FICTICIO n.1", "holder": "empresa ficticia", "scope": "uso interno"}}))
        self.assertEqual((lic["licence"]["storage"], lic["licence"]["excerpts"]), (True, False))            # declared licence evidence: storage allowed
        with self.assertRaises(ki.IngestError): ki.draft_entry(std, FIELDS, page="1", extracted_by="human", extractor="a", excerpt="texto da norma")
        s = ki.register_source(b"x", dict(FT, licence={"name": "sem excertos", "storage": True, "excerpts": False}))
        with self.assertRaises(ki.IngestError): ki.draft_entry(s, FIELDS, page="1", extracted_by="model", excerpt="abc")

    def test_regulatory_needs_jurisdiction_version_valid_from_and_never_binds_at_draft(self):
        leg = ki.register_source(b"x", dict(FT, authority="legislation", title="Diploma FICTICIO", jurisdiction="PT", valid_from="2025-01-01",
                                            licence={"name": "texto oficial", "storage": True, "excerpts": True}))
        e = ki.draft_entry(leg, dict(FIELDS, id="kn.regulation.diploma_ficticio", domain="regulation", node=None), page="art. 1", extracted_by="human", extractor="jurista-1")
        self.assertEqual((e["knowledge_class"], e["binding"], e["validation_state"]), ("regulatory", False, "unreviewed"))
        leg2 = dict(leg, valid_from=None)
        with self.assertRaises(knowledge.KnowledgeError): ki.draft_entry(leg2, dict(FIELDS, id="kn.regulation.x", domain="regulation", node=None), page="1", extracted_by="human", extractor="a")

    def test_provenance_cannot_be_overridden_and_standards_gate_is_rechecked(self):
        s = ki.register_source(b"x", FT)
        for k, v in (("licence", "MIT"), ("jurisdiction", "PT"), ("version", "9"), ("date", "2030-01-01"), ("binding", True), ("validation_state", "expert_reviewed")):
            with self.assertRaises(ki.IngestError, msg=k): ki.draft_entry(s, dict(FIELDS, **{k: v}), page="1", extracted_by="model")
        std = ki.register_source(b"x", dict(FT, authority="standard_body", title="Norma FICTICIA", licence={"name": "copyright", "storage": True, "excerpts": True}))
        forged = dict(std, licence=dict(std["licence"], excerpts=True))        # record edited after registration
        with self.assertRaises(ki.IngestError): ki.draft_entry(forged, FIELDS, page="1", extracted_by="model", excerpt="texto da norma")

    def test_inputs_required(self):
        s = ki.register_source(b"x", FT)
        with self.assertRaises(ki.IngestError): ki.draft_entry(s, FIELDS, page="", extracted_by="model")
        with self.assertRaises(ki.IngestError): ki.draft_entry(s, FIELDS, page="1", extracted_by="human")          # who read it?
        with self.assertRaises(ki.IngestError): ki.register_source(b"", FT)


if __name__ == "__main__":
    unittest.main()
