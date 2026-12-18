"""Aurora Commercial License Registry + Technology Catalogue tool. Standard library only.

  python3 docs/aurora-omega/tools/catalog_tool.py check                 # schema + policy consistency of the catalogue
  python3 docs/aurora-omega/tools/catalog_tool.py import-sbom <sbom.json> --scope core|optional
  python3 docs/aurora-omega/tools/catalog_tool.py render                # regenerates TECHNOLOGY_CATALOG.md and LICENSE_REGISTER.md
  python3 docs/aurora-omega/tools/catalog_tool.py gate --sbom <sbom.json> [--sbom ...] [--require-approval]

Source of truth: docs/aurora-omega/catalog/technologies.json. The Markdown files are GENERATED from it: do not edit them.

GATE (CI). Fails (exit 1) when a component of a production SBOM:
  - has no catalogue entry, or its declared licence differs from the catalogue (drift);
  - has a licence state other than COMMERCIAL_APPROVED / COMMERCIAL_CONDITIONAL;
  - (with --require-approval) has no documentary approval recorded by the owner.
The classification here is a TECHNICAL PRE-SCREEN by the executor, not legal advice. Doubt -> LEGAL_REVIEW_REQUIRED.
"""
import argparse, json, re, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CAT = ROOT / "catalog" / "technologies.json"
PROV = ROOT / "licenses" / "provenance.json"

LICENSE_STATES = ["COMMERCIAL_APPROVED", "COMMERCIAL_CONDITIONAL", "LEGAL_REVIEW_REQUIRED", "RESEARCH_ONLY", "BLOCKED"]
INTEGRATION_STATES = ["DISCOVERY", "CANDIDATE", "EXPERIMENTAL", "VALIDATED", "APPROVED", "PRODUCTION", "REJECTED"]
GRADES = ["shipped_text", "fetched_text", "registry_metadata", "card_metadata", "search_result", "unverified", "n/a"]
CHECKS = ["saas", "api_commercialisation", "model_as_a_service", "eu_pt_fr_territory", "revenue_or_user_limits", "redistribution",
          "fine_tuning", "derivatives", "outputs", "attribution", "source_disclosure"]
CHECK_VALUES = {"ok", "condition", "restricted", "blocked", "unknown", "n/a"}
PRODUCTION_OK = {"COMMERCIAL_APPROVED", "COMMERCIAL_CONDITIONAL"}

PERMISSIVE = {"MIT", "MIT-CMU", "Apache-2.0", "Apache-2.0 WITH LLVM-exception", "BSD-2-Clause", "BSD-3-Clause", "ISC", "PostgreSQL",
              "PSF-2.0", "Zlib", "0BSD", "CC0-1.0", "BSL-1.0", "Unlicense", "HPND", "Python-2.0"}
FILE_COPYLEFT = {"MPL-2.0", "EPL-2.0"}
ALIASES = {"apache 2.0": "Apache-2.0", "apache2.0": "Apache-2.0", "apache-2.0": "Apache-2.0", "apache software license": "Apache-2.0",
           "mit": "MIT", "mit license": "MIT", "bsd-3-clause": "BSD-3-Clause", "bsd license": "BSD-3-Clause",
           "mozilla public license 2.0 (mpl 2.0)": "MPL-2.0", "mpl-2.0": "MPL-2.0", "psf-2.0": "PSF-2.0", "mit-cmu": "MIT-CMU"}


def norm_part(s):
    s = s.strip().strip("()").strip()
    return ALIASES.get(s.lower(), s)


def classify_spdx(expr):
    """Pre-screen of a licence EXPRESSION. AND -> worst part, OR -> best part. Returns (state, reason)."""
    rank = {s: i for i, s in enumerate(LICENSE_STATES)}
    def one(lic):
        if lic in PERMISSIVE: return "COMMERCIAL_APPROVED", "permissive"
        if lic in FILE_COPYLEFT: return "COMMERCIAL_CONDITIONAL", "file-level copyleft: modified files of the component stay under its licence"
        if re.match(r"(L?GPL|AGPL)", lic): return "LEGAL_REVIEW_REQUIRED", "copyleft: obligations depend on distribution (on-premises) and process boundary"
        if re.search(r"(^|[-_ ])nc([-_ ]|$)", lic, re.I) or re.search(r"non-?commercial|research[- ]only|academic", lic, re.I):
            return "BLOCKED", "non-commercial / research-only terms"
        if lic.startswith("CC-BY-") and "SA" not in lic: return "COMMERCIAL_CONDITIONAL", "attribution required"
        return "LEGAL_REVIEW_REQUIRED", "licence not in the pre-approved list"
    if " OR " in expr:
        return min((one(norm_part(p)) for p in expr.split(" OR ")), key=lambda r: rank[r[0]])
    parts = [norm_part(p) for p in re.split(r" AND |;|,", expr) if p.strip()] if " WITH " not in expr else [norm_part(expr)]
    return max((one(p) for p in parts), key=lambda r: rank[r[0]])


def load():
    return json.loads(CAT.read_text(encoding="utf-8"))


def save(cat):
    cat["technologies"].sort(key=lambda t: (t.get("tier", 9), t["id"]))
    CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def check(cat):
    errs, ids = [], set()
    prov = json.loads(PROV.read_text(encoding="utf-8")) if PROV.exists() else {}
    for t in cat["technologies"]:
        i = t.get("id", "?")
        if i in ids: errs.append("%s: duplicate id" % i)
        ids.add(i)
        for k in ("name", "organization", "kind", "official_source", "version", "licenses", "commercial", "integration", "approval"):
            if k not in t: errs.append("%s: missing %s" % (i, k))
        c = t.get("commercial", {})
        if c.get("state") not in LICENSE_STATES: errs.append("%s: bad licence state %r" % (i, c.get("state")))
        for ck, cv in (c.get("checks") or {}).items():
            if ck not in CHECKS: errs.append("%s: unknown check %s" % (i, ck))
            if (cv if isinstance(cv, str) else cv.get("v")) not in CHECK_VALUES: errs.append("%s: bad value for %s" % (i, ck))
        integ = t.get("integration", {})
        if integ.get("state") not in INTEGRATION_STATES: errs.append("%s: bad integration state" % i)
        for role, L in (t.get("licenses") or {}).items():
            if L in ("n/a",): continue
            if not isinstance(L, dict) or L.get("grade") not in GRADES: errs.append("%s: licence %s needs a grade" % (i, role)); continue
            for ev in L.get("evidence", []):
                if ev not in prov and not ev.startswith("sbom:"): errs.append("%s: evidence %s not in provenance.json" % (i, ev))
        # rules that keep the register honest
        grades = [L.get("grade") for L in (t.get("licenses") or {}).values() if isinstance(L, dict)]
        if c.get("state") == "COMMERCIAL_APPROVED" and any(g in ("search_result", "unverified") for g in grades):
            errs.append("%s: COMMERCIAL_APPROVED needs licence text evidence, not search/unverified" % i)
        if integ.get("state") in ("VALIDATED", "APPROVED", "PRODUCTION") and not integ.get("evidence"):
            errs.append("%s: integration state %s needs test evidence" % (i, integ.get("state")))
        if integ.get("in_production") and c.get("state") not in PRODUCTION_OK:
            errs.append("%s: in production with licence state %s" % (i, c.get("state")))
        if c.get("state") in ("BLOCKED", "RESEARCH_ONLY") and not t.get("alternatives"):
            errs.append("%s: blocked/research-only entries must name commercial alternatives" % i)
        if any((cv if isinstance(cv, str) else cv.get("v")) == "blocked" for cv in (c.get("checks") or {}).values()) and c.get("state") not in ("BLOCKED", "RESEARCH_ONLY"):
            errs.append("%s: a check is 'blocked' but the licence state is %s (must be BLOCKED or RESEARCH_ONLY)" % (i, c.get("state")))
        for d in t.get("domains") or []:
            if d != "dependency" and str(d) not in (cat.get("domains") or {}): errs.append("%s: unknown domain %r" % (i, d))
        if t.get("kind") == "model" and t.get("tier", 0) > 0 and t["licenses"].get("code") == "n/a":
            errs.append("%s: model code licence must be assessed or marked 'not assessed', not n/a" % i)
    for t in cat["technologies"]:
        for a in t.get("alternatives") or []:
            if a not in ids: errs.append("%s: alternative %s is not in the catalogue" % (t["id"], a))
    return errs


def sbom_components(path):
    b = json.loads(Path(path).read_text(encoding="utf-8"))
    for c in b["components"]:
        props = {p["name"]: p["value"] for p in c.get("properties", [])}
        cid = props.get("aurora:catalog_id") or ("pypi-" + c["name"].lower().replace("_", "-"))
        lic = (c.get("licenses") or [{"expression": ""}])[0].get("expression", "")
        yield cid, c, lic, props


def import_sbom(cat, path, scope):
    by = {t["id"]: t for t in cat["technologies"]}
    n = 0
    for cid, c, lic, props in sbom_components(path):
        if cid in by:
            if not by[cid].get("integration", {}).get("scope") == "core" and scope == "core":
                by[cid]["integration"]["scope"] = "core"
            continue
        if not cid.startswith("pypi-"): continue      # non-Python entries are curated by hand
        state, why = classify_spdx(lic) if lic else ("LEGAL_REVIEW_REQUIRED", "no licence declared")
        files = json.loads(props.get("aurora:license_files", "[]"))
        grade = "shipped_text" if files else "registry_metadata"
        if state == "COMMERCIAL_APPROVED" and not files: state, why = "COMMERCIAL_CONDITIONAL", why + "; no licence text shipped in the wheel"
        t = {"id": cid, "name": c["name"], "organization": "PyPI project", "kind": "library", "tier": 0, "domains": ["dependency"],
             "official_source": "https://pypi.org/project/%s/%s/" % (c["name"], c["version"]),
             "version": {"value": c["version"], "grade": "shipped_text", "source": "installed distribution (pinned)"},
             "licenses": {"code": {"declared": lic or None, "grade": grade, "evidence": ["sbom:%s" % Path(path).name],
                                   "files": [f["stored_as"] for f in files if f.get("stored_as")]}, "weights": "n/a", "datasets": "n/a"},
             "commercial": {"state": state, "rationale": why + " (automatic pre-screen from the declared expression)",
                            "checks": {"attribution": "condition", "source_disclosure": "n/a" if state == "COMMERCIAL_APPROVED" else "unknown"}},
             "approval": {"document": None, "approved_by": None, "date": None},
             "integration": {"state": "PRODUCTION" if scope == "core" else "EXPERIMENTAL", "in_production": scope == "core", "scope": scope,
                             "evidence": "current installation (requirements*.txt)" if scope == "core" else None, "where": "requirements"}}
        if scope != "core": t["integration"]["state"] = "CANDIDATE"
        cat["technologies"].append(t); by[cid] = t; n += 1
    print("imported %d new dependency entries from %s" % (n, path))


def gate(cat, sboms, require_approval):
    by = {t["id"]: t for t in cat["technologies"]}
    fails, warns, seen = [], [], 0
    for path in sboms:
        for cid, c, lic, _ in sbom_components(path):
            seen += 1
            t = by.get(cid)
            if not t: fails.append("UNREGISTERED %s %s (%s)" % (cid, c["version"], lic or "no licence")); continue
            st = t["commercial"]["state"]
            if st not in PRODUCTION_OK: fails.append("%s %s: licence state %s" % (cid, c["version"], st))
            decl = (t["licenses"].get("code") or {}).get("declared") if isinstance(t["licenses"].get("code"), dict) else None
            if cid.startswith("pypi-") and decl is not None and lic and decl != lic:
                fails.append("DRIFT %s: SBOM declares %r, catalogue reviewed %r" % (cid, lic, decl))
            if cid.startswith("pypi-") and t["version"]["value"] != c["version"]:
                warns.append("version %s: SBOM %s, catalogue %s (re-import)" % (cid, c["version"], t["version"]["value"]))
            if not (t.get("approval") or {}).get("document"):
                (fails if require_approval else warns).append("NO DOCUMENTARY APPROVAL %s" % cid)
            if st == "COMMERCIAL_CONDITIONAL": warns.append("conditions apply %s: %s" % (cid, "; ".join(t["commercial"].get("conditions") or [t["commercial"].get("rationale", "")]))[:200])
    print("license gate: %d components checked, %d failures, %d warnings" % (seen, len(fails), len(warns)))
    for f in fails: print("FAIL " + f)
    for w in warns: print("warn " + w)
    return 1 if fails else 0


def md_escape(s): return str(s).replace("|", "\\|").replace("\n", " ")


def render(cat):
    techs = cat["technologies"]
    def lic(t, role):
        L = t["licenses"].get(role)
        if L in (None, "n/a"): return "n/a"
        if isinstance(L, str): return L
        return "%s (%s)" % (L.get("declared") or L.get("name") or "?", L.get("grade"))
    head = "<!-- GENERATED by tools/catalog_tool.py render from catalog/technologies.json. Do not edit. -->\n\n"
    # LICENSE_REGISTER
    out = [head + "# Commercial License Register\n", cat["policy_text_pt"], "",
           "Estados: " + ", ".join("`%s`" % s for s in LICENSE_STATES) + ".", "",
           "| Estado | N.º |", "|---|---|"]
    for s in LICENSE_STATES: out.append("| %s | %d |" % (s, sum(t["commercial"]["state"] == s for t in techs)))
    out += ["", "## Em produção ou instaladas", "", "| ID | Versão | Código | Pesos | Dados | Estado | Condições / razão | Aprovação documental |", "|---|---|---|---|---|---|---|---|"]
    rows = lambda pred: [t for t in techs if pred(t)]
    for t in rows(lambda t: t["integration"].get("scope") in ("core", "optional")):
        out.append("| %s | %s | %s | %s | %s | **%s** | %s | %s |" % (t["id"], md_escape(t["version"]["value"]), md_escape(lic(t, "code")), md_escape(lic(t, "weights")),
                   md_escape(lic(t, "datasets")), t["commercial"]["state"], md_escape("; ".join(t["commercial"].get("conditions") or []) or t["commercial"].get("rationale", ""))[:260],
                   t["approval"].get("document") or "pendente"))
    out += ["", "## Candidatas e restantes", "", "| ID | Código | Pesos | Dados | Estado | Razão | Alternativas |", "|---|---|---|---|---|---|---|"]
    for t in rows(lambda t: t["integration"].get("scope") not in ("core", "optional")):
        out.append("| %s | %s | %s | %s | **%s** | %s | %s |" % (t["id"], md_escape(lic(t, "code")), md_escape(lic(t, "weights")), md_escape(lic(t, "datasets")),
                   t["commercial"]["state"], md_escape(t["commercial"].get("rationale", ""))[:220], ", ".join(t.get("alternatives") or [])))
    (ROOT / "LICENSE_REGISTER.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    # TECHNOLOGY_CATALOG
    out = [head + "# Technology Catalog\n", cat["catalog_text_pt"], "",
           "| Estado de integração | N.º |", "|---|---|"]
    for s in INTEGRATION_STATES: out.append("| %s | %d |" % (s, sum(t["integration"]["state"] == s for t in techs)))
    for tier, title in ((0, "Dependências da instalação atual"), (1, "Nível 1 — prioridade ConstruPilot"), (2, "Nível 2"), (3, "Nível 3 — fases posteriores")):
        sel = [t for t in techs if t.get("tier") == tier]
        if not sel: continue
        out += ["", "## " + title, "", "| ID | Nome | Organização | Versão (grau) | Domínios | Integração | Licença | Hardware | Notas |", "|---|---|---|---|---|---|---|---|---|"]
        for t in sel:
            hw = t.get("hardware") or {}
            hws = ("%s (%s)" % (hw.get("summary"), hw.get("grade"))) if hw.get("summary") else "—"
            out.append("| %s | %s | %s | %s (%s) | %s | %s | %s | %s | %s |" % (t["id"], md_escape(t["name"]), md_escape(t["organization"]), md_escape(t["version"]["value"]),
                       t["version"].get("grade"), ", ".join(map(str, t.get("domains") or [])), t["integration"]["state"], t["commercial"]["state"], md_escape(hws), md_escape(t.get("notes", ""))[:200]))
    doms = cat.get("domains") or {}
    if doms:
        out += ["", "## Cobertura dos 45 domínios", "", "| N.º | Domínio | Entradas | Licença aprovada/condicional | Exemplos |", "|---|---|---|---|---|"]
        for k, name in doms.items():
            sel = [t for t in techs if str(k) in map(str, t.get("domains") or [])]
            ok = [t for t in sel if t["commercial"]["state"] in PRODUCTION_OK]
            out.append("| %s | %s | %d | %d | %s |" % (k, name, len(sel), len(ok), ", ".join(t["id"] for t in ok[:4]) or "—"))
    (ROOT / "TECHNOLOGY_CATALOG.md").write_text("\n".join(out) + "\n", encoding="utf-8")
    print("rendered %d entries" % len(techs))


def main():
    ap = argparse.ArgumentParser(); sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("check"); sub.add_parser("render")
    p = sub.add_parser("import-sbom"); p.add_argument("sbom"); p.add_argument("--scope", choices=["core", "optional"], required=True)
    p = sub.add_parser("gate"); p.add_argument("--sbom", action="append", required=True); p.add_argument("--require-approval", action="store_true")
    a = ap.parse_args()
    cat = load()
    if a.cmd == "import-sbom": import_sbom(cat, a.sbom, a.scope); save(cat); return
    errs = check(cat)
    if a.cmd == "check":
        for e in errs: print("ERROR " + e)
        print("catalogue: %d entries, %d errors" % (len(cat["technologies"]), len(errs))); sys.exit(1 if errs else 0)
    if errs:
        for e in errs: print("ERROR " + e)
        sys.exit(1)
    if a.cmd == "render": render(cat)
    if a.cmd == "gate": sys.exit(gate(cat, a.sbom, a.require_approval))


if __name__ == "__main__":
    main()
