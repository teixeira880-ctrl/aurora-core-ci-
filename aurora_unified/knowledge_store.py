"""PERSISTENT knowledge store: authorised documents imported MANUALLY, searchable with provenance. EXPERIMENTAL, stdlib
(sqlite3 with FTS5; falls back to LIKE search where FTS5 is missing). The database is private and never versioned
(default aurora_unified/data/knowledge.sqlite3, ignored by git; override with AURORA_KNOWLEDGE_DB or --db).

No network access: documents are imported from files a person supplies, with a metadata file declaring source, licence,
version, jurisdiction and language (knowledge_ingest.register_source rules: no licence -> refused; standards metadata
only unless a licence evidence is declared). Text is stored ONLY when the declared licence allows storage; otherwise the
store keeps the hash and metadata, and entries written by people.
  text formats: .txt / .md (UTF-8; pages separated by form feed \\f, as pdftotext writes them). PDFs: extract the text
  outside (e.g. pdftotext) and import the .txt, keeping the PDF's sha256 in meta.original_sha256.
Search results always carry source, page, licence, version, jurisdiction and validation state; a passage's text is
returned only when the licence allows excerpts (otherwise the reference alone). A passage is "observed" text of its
source; nothing in the store is knowledge LEARNED by a model, and nothing is validated by being stored.

CLI:  python knowledge_store.py import --file doc.txt --meta doc.meta.json [--db path]
      python knowledge_store.py search "query" [--jurisdiction PT] [--authority manufacturer] [--db path]
      python knowledge_store.py sources [--db path]
      python knowledge_store.py verify --claims claims.json [--db path]   (faithfulness of cited quotes)
"""
import argparse, datetime, hashlib, json, os, sqlite3, sys
from pathlib import Path

import knowledge_ingest as ki

DEFAULT_DB = Path(__file__).resolve().parent / "data" / "knowledge.sqlite3"
MAX_FILE = 32 * 1024 * 1024
EXCERPT = 400
SCHEMA = """
CREATE TABLE IF NOT EXISTS sources (id INTEGER PRIMARY KEY, sha256 TEXT UNIQUE NOT NULL, original_sha256 TEXT, record TEXT NOT NULL,
  authority TEXT NOT NULL, jurisdiction TEXT NOT NULL, language TEXT NOT NULL, version TEXT NOT NULL, validation_state TEXT NOT NULL,
  imported_by TEXT NOT NULL, imported_at TEXT NOT NULL, text_stored INTEGER NOT NULL);
CREATE TABLE IF NOT EXISTS passages (id INTEGER PRIMARY KEY, source_id INTEGER NOT NULL REFERENCES sources(id), page TEXT NOT NULL, text TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS entries (id TEXT PRIMARY KEY, source_id INTEGER REFERENCES sources(id), record TEXT NOT NULL, validation_state TEXT NOT NULL);
CREATE TABLE IF NOT EXISTS reviews (entry_id TEXT NOT NULL, reviewer TEXT NOT NULL, role TEXT, decision TEXT NOT NULL, note TEXT, at TEXT NOT NULL);
"""


class StoreError(ValueError):
    pass


class Store:
    def __init__(self, path=None):
        self.path = Path(path or os.environ.get("AURORA_KNOWLEDGE_DB") or DEFAULT_DB)
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.db = sqlite3.connect(str(self.path))
        self.db.executescript(SCHEMA)
        try:
            self.db.execute("CREATE VIRTUAL TABLE IF NOT EXISTS passages_fts USING fts5(text, content='passages', content_rowid='id')")
            self.fts = True
        except sqlite3.OperationalError:
            self.fts = False
        self.db.commit()

    def close(self): self.db.close()

    # ---------- import ----------
    def import_document(self, content, meta, imported_by):
        if not str(imported_by or "").strip(): raise StoreError("imported_by: who imports the document (recorded)")
        if len(content) > MAX_FILE: raise StoreError("file over %d bytes" % MAX_FILE)
        src = ki.register_source(content, meta)                       # licence gate and metadata checks (raises IngestError)
        if self.db.execute("SELECT 1 FROM sources WHERE sha256=?", (src["sha256"],)).fetchone(): raise StoreError("already imported (same sha256)")
        store_text = bool(src["licence"]["storage"])
        pages = []
        if store_text:
            try: text = bytes(content).decode("utf-8")
            except UnicodeDecodeError: raise StoreError("text formats only (.txt/.md UTF-8); extract PDF text outside and import the .txt")
            pages = [p for p in text.split("\f")]
        cur = self.db.execute("INSERT INTO sources (sha256, original_sha256, record, authority, jurisdiction, language, version, validation_state, imported_by, imported_at, text_stored)"
                              " VALUES (?,?,?,?,?,?,?,?,?,?,?)",
                              (src["sha256"], meta.get("original_sha256"), json.dumps(src, ensure_ascii=False), src["authority"], src["jurisdiction"], src["language"],
                               src["version"], "unreviewed", str(imported_by)[:120], _now(), int(store_text)))
        sid = cur.lastrowid
        first = int(meta.get("first_page", 1))
        for i, p in enumerate(pages):
            for para in [x.strip() for x in p.split("\n\n") if x.strip()]:
                c = self.db.execute("INSERT INTO passages (source_id, page, text) VALUES (?,?,?)", (sid, str(first + i), para))
                if self.fts: self.db.execute("INSERT INTO passages_fts (rowid, text) VALUES (?,?)", (c.lastrowid, para))
        self.db.commit()
        return {"source_id": sid, "sha256": src["sha256"], "text_stored": store_text, "passages": self.db.execute("SELECT COUNT(*) FROM passages WHERE source_id=?", (sid,)).fetchone()[0],
                "licence": src["licence"], "validation_state": "unreviewed"}

    # ---------- entries and reviews ----------
    def add_entry(self, source_id, fields, page, extracted_by, extractor=None, excerpt=None):
        row = self.db.execute("SELECT record FROM sources WHERE id=?", (source_id,)).fetchone()
        if not row: raise StoreError("unknown source")
        e = ki.draft_entry(json.loads(row[0]), fields, page, extracted_by, excerpt=excerpt, extractor=extractor)
        self.db.execute("INSERT INTO entries (id, source_id, record, validation_state) VALUES (?,?,?,?)", (e["id"], source_id, json.dumps(e, ensure_ascii=False), e["validation_state"]))
        self.db.commit()
        return e

    def add_contribution(self, converted):
        """Stores a knowledge entry produced by contributions.convert (kind knowledge_entry). It has no document source:
        its provenance is the contributor. It is re-validated and always starts unreviewed and non-binding."""
        import knowledge
        if not isinstance(converted, dict) or converted.get("kind") != "knowledge_entry": raise StoreError("only contributions.convert knowledge_entry artefacts")
        e = dict(converted["artefact"], validation_state="unreviewed", binding=False)
        knowledge.validate(e)
        if self.db.execute("SELECT 1 FROM entries WHERE id=?", (e["id"],)).fetchone(): raise StoreError("entry already stored")
        self.db.execute("INSERT INTO entries (id, source_id, record, validation_state) VALUES (?,?,?,?)", (e["id"], None, json.dumps(e, ensure_ascii=False), "unreviewed"))
        self.db.commit()
        return e

    def review(self, entry_id, reviewer, decision, role=None, note=None):
        """Records a person's review. State follows knowledge.py: 'expert_reviewed' needs >= 2 approvals by distinct
        reviewers who are not the contributor/extractor; one approval -> 'single_source'; any rejection -> 'rejected'."""
        if decision not in ("approve", "reject"): raise StoreError("decision: approve | reject")
        row = self.db.execute("SELECT record FROM entries WHERE id=?", (entry_id,)).fetchone()
        if not row: raise StoreError("unknown entry")
        e = json.loads(row[0])
        author = ((e.get("contributor") or {}).get("id") or (e.get("contributor") or {}).get("name")) if isinstance(e.get("contributor"), dict) else e.get("contributor")
        if reviewer in (author, e["source"].get("extractor")): raise StoreError("a contributor or extractor cannot review their own entry")
        if decision == "approve" and "contribution_agreement" in e and not e["contribution_agreement"]:
            raise StoreError("professional contribution without a recorded contribution agreement: it stays unreviewed (rejection is still allowed)")
        self.db.execute("INSERT INTO reviews VALUES (?,?,?,?,?,?)", (entry_id, str(reviewer)[:120], role, decision, note, _now()))
        revs = self.db.execute("SELECT reviewer, decision FROM reviews WHERE entry_id=?", (entry_id,)).fetchall()
        if any(d == "reject" for _, d in revs): st = "rejected"
        else:
            n = len({r for r, d in revs if d == "approve"})
            st = "expert_reviewed" if n >= 2 else "single_source"
        e["validation_state"] = st
        e["reviews"] = [{"reviewer": r, "decision": d} for r, d in revs]
        self.db.execute("UPDATE entries SET record=?, validation_state=? WHERE id=?", (json.dumps(e, ensure_ascii=False), st, entry_id))
        self.db.commit()
        return st

    # ---------- search ----------
    def search(self, query, jurisdiction=None, authority=None, limit=10):
        q = str(query or "").strip()
        if not q: raise StoreError("empty query")
        if self.fts:
            terms = " OR ".join('"%s"' % t.replace('"', "") for t in q.split() if t)
            rows = self.db.execute("SELECT p.id, p.source_id, p.page, p.text, bm25(passages_fts) FROM passages_fts JOIN passages p ON p.id = passages_fts.rowid"
                                   " WHERE passages_fts MATCH ? ORDER BY bm25(passages_fts) LIMIT 200", (terms,)).fetchall()
        else:
            like = "%" + q.split()[0] + "%"
            rows = [r + (0,) for r in self.db.execute("SELECT id, source_id, page, text FROM passages WHERE text LIKE ? LIMIT 200", (like,)).fetchall()]
        out = []
        for pid, sid, page, text, score in rows:
            s = self.db.execute("SELECT record, validation_state FROM sources WHERE id=?", (sid,)).fetchone()
            src = json.loads(s[0])
            if jurisdiction and src["jurisdiction"] != jurisdiction: continue
            if authority and src["authority"] != authority: continue
            hit = {"source": {"title": src["title"], "reference": src["reference"], "authority": src["authority"], "version": src["version"],
                              "date": src["date"], "jurisdiction": src["jurisdiction"], "sha256": src["sha256"], "licence": src["licence"]["name"]},
                   "page": page, "validation_state": s[1], "value_class": "observed (text of the source; not validated)", "rank": round(float(score), 4)}
            hit["excerpt"] = text[:EXCERPT] if src["licence"]["excerpts"] else None
            if hit["excerpt"] is None: hit["excerpt_withheld"] = "licence does not allow excerpts: consult the source at the page given"
            out.append(hit)
            if len(out) >= limit: break
        entries = [json.loads(r[0]) for r in self.db.execute("SELECT record FROM entries").fetchall()]
        ent = [{"id": e["id"], "concept": e["concept"], "validation_state": e["validation_state"], "knowledge_class": e["knowledge_class"],
                "source": e["source"].get("reference"), "page": e["source"].get("page")}
               for e in entries if any(t.lower() in (e["concept"] + " " + e["definition"]).lower() for t in q.split())]
        return {"query": q, "engine": "fts5_bm25" if self.fts else "like", "passages": out, "entries": ent[:limit],
                "note": "retrieved text from authorised documents; not knowledge learned by a model; not validated by being found"}

    def verify_claims(self, claims):
        """Faithfulness check (Phase IV §7): each claim {sha256, page, quote} is SUPPORTED only when the quote, after whitespace and
        case normalisation, occurs in a stored passage of that source and page. Lexical, not semantic: a paraphrase is reported
        not_found and needs a person. Sources whose licence forbids storing text are reported unverifiable (no text to compare)."""
        if not isinstance(claims, list) or not claims: raise StoreError("claims: non-empty list of {sha256, page, quote}")
        norm = lambda t: " ".join(str(t).lower().split())
        out = []
        for c in claims:
            if not isinstance(c, dict) or not all(str(c.get(k) or "").strip() for k in ("sha256", "page", "quote")):
                out.append({"claim": c, "status": "invalid_claim", "detail": "sha256, page and quote are required"}); continue
            row = self.db.execute("SELECT id, text_stored FROM sources WHERE sha256=?", (c["sha256"],)).fetchone()
            if not row: st = "unknown_source"
            elif not row[1]: st = "unverifiable_text_not_stored"
            else:
                q = norm(c["quote"])
                texts = [norm(r[0]) for r in self.db.execute("SELECT text FROM passages WHERE source_id=? AND page=?", (row[0], str(c["page"])))]
                st = "supported" if len(q) >= 12 and any(q in t for t in texts) else ("quote_too_short" if len(q) < 12 else "not_found")
            out.append({"claim": {k: c[k] for k in ("sha256", "page", "quote")}, "status": st})
        n = sum(o["status"] == "supported" for o in out)
        return {"claims": out, "supported": n, "total": len(out), "faithful": n == len(out),
                "method": "exact normalised substring on the cited page; paraphrases are not accepted automatically"}

    def sources(self):
        return [dict(json.loads(r[0]), id=r[1], text_stored=bool(r[2]), imported_by=r[3]) for r in self.db.execute("SELECT record, id, text_stored, imported_by FROM sources")]


def _now(): return datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def main(argv=None):
    ap = argparse.ArgumentParser(description="Aurora knowledge store (manual import of authorised documents)")
    ap.add_argument("--db")
    sub = ap.add_subparsers(dest="cmd", required=True)
    a = sub.add_parser("import"); a.add_argument("--file", required=True); a.add_argument("--meta", required=True); a.add_argument("--by", required=True)
    b = sub.add_parser("search"); b.add_argument("query"); b.add_argument("--jurisdiction"); b.add_argument("--authority")
    sub.add_parser("sources")
    v = sub.add_parser("verify"); v.add_argument("--claims", required=True, help="JSON file: list of {sha256, page, quote}")
    ns = ap.parse_args(argv)
    st = Store(ns.db)
    try:
        if ns.cmd == "import":
            fp = Path(ns.file)
            if fp.stat().st_size > MAX_FILE: raise StoreError("file too large")
            res = st.import_document(fp.read_bytes(), json.loads(Path(ns.meta).read_text(encoding="utf-8")), ns.by)
        elif ns.cmd == "search": res = st.search(ns.query, ns.jurisdiction, ns.authority)
        elif ns.cmd == "verify": res = st.verify_claims(json.loads(Path(ns.claims).read_text(encoding="utf-8")))
        else: res = st.sources()
        print(json.dumps(res, indent=1, ensure_ascii=False))
    except (StoreError, ki.IngestError, ValueError) as e:
        print(json.dumps({"ok": False, "error": str(e)}, ensure_ascii=False)); return 2
    finally:
        st.close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
