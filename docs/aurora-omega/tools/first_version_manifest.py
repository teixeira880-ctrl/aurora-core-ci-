"""Licence approval manifest for the FIRST functional version (Phase IV). Read-only over the catalogue; stdlib only.

Scope: every catalogue entry whose integration.in_production is true (what the gateway, core and workers run today),
plus any id passed with --add (e.g. a component a new competence needs). One row per component, for INDIVIDUAL owner
approval; nothing is approved here. The registries already refuse new commercial activations of a COMMERCIAL_CONDITIONAL
component until approval.document is filled in the catalogue (model_registry.licence_gate, capability_catalog.maturity).

  python docs/aurora-omega/tools/first_version_manifest.py [--add ID ...] [--out FILE]   (default out: stdout)
"""
import argparse, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[3]
CAT = ROOT / "docs" / "aurora-omega" / "catalog" / "technologies.json"
NEEDS = {"COMMERCIAL_APPROVED": "none (licence permits use; keep notices)",
         "COMMERCIAL_CONDITIONAL": "owner approval document confirming each condition is met",
         "LEGAL_REVIEW_REQUIRED": "legal review; cannot be approved by the owner alone",
         "RESEARCH_ONLY": "not usable commercially", "BLOCKED": "not usable"}


def build(cat_path=CAT, add=()):
    d = json.loads(Path(cat_path).read_text(encoding="utf-8"))
    by = {t["id"]: t for t in d["technologies"]}
    missing = [i for i in add if i not in by]
    if missing: raise SystemExit("unknown catalogue id(s): %s" % ", ".join(missing))
    ids = sorted({t["id"] for t in d["technologies"] if (t.get("integration") or {}).get("in_production")} | set(add))
    rows = []
    for i in ids:
        t = by[i]; c = t.get("commercial") or {}; a = t.get("approval") or {}
        st = c.get("state")
        rows.append({"id": i, "name": t.get("name"), "organization": t.get("organization"), "state": st,
                     "conditions": c.get("conditions", []), "approval_needed": NEEDS.get(st, "unknown state: not usable"),
                     "approval": {"document": a.get("document"), "approved_by": a.get("approved_by"), "date": a.get("date")},
                     "usable_commercially_now": st == "COMMERCIAL_APPROVED" or (st == "COMMERCIAL_CONDITIONAL" and bool(a.get("document")))})
    summary = {}
    for r in rows: summary[r["state"]] = summary.get(r["state"], 0) + 1
    blocking = [r["id"] for r in rows if not r["usable_commercially_now"]]
    return {"object": "aurora.first_version_licence_manifest", "catalogue": str(Path(cat_path).relative_to(ROOT)) if Path(cat_path).is_relative_to(ROOT) else str(cat_path),
            "scope": "integration.in_production == true" + (" + " + ", ".join(add) if add else ""),
            "summary": {"components": len(rows), "by_state": summary, "awaiting_owner_approval": blocking},
            "rule": "no new commercial activation of a component listed in awaiting_owner_approval",
            "components": rows}


def main(argv=None):
    ap = argparse.ArgumentParser(); ap.add_argument("--add", nargs="*", default=[]); ap.add_argument("--out")
    a = ap.parse_args(argv)
    m = build(add=a.add)
    txt = json.dumps(m, indent=1, ensure_ascii=False) + "\n"
    if a.out: Path(a.out).write_text(txt, encoding="utf-8")
    else: sys.stdout.write(txt)
    return m


if __name__ == "__main__":
    main()
