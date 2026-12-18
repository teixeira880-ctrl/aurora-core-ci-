"""Phase II: individual review of the 49 current (tier-0) components against the owner's 11-point checklist.
An automatic pre-screen no longer yields COMMERCIAL_APPROVED: APPROVED requires (a) a permissive licence, (b) the licence
text shipped in the wheel on all four targets (linux/windows x cp3.12/cp3.13), (c) no bundled third-party native code,
or bundled code whose notices were read. Everything else is CONDITIONAL with the conditions found.
This is a technical review by the executor, not legal advice; approval.document stays empty (owner decision)."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CAT = ROOT / "catalog/technologies.json"
cat = json.loads(CAT.read_text(encoding="utf-8")); by = {t["id"]: t for t in cat["technologies"]}
wr = json.loads((ROOT / "evidence/wheel_review_2026-12-04.json").read_text(encoding="utf-8"))
TARGETS = ["linux-3.12-workers", "linux-3.13-workers", "windows-3.12-workers", "windows-3.13-workers"]
LAB = {"pypi-greenlet", "pypi-playwright", "pypi-reportlab", "pypi-wasmtime", "pypi-opencv-contrib-python", "pypi-charset-normalizer"}  # charset-normalizer: via reportlab; fixed in place 2026-12-04
DATE = "2026-12-04"
def item(v, ev=None): return {"value": v, "evidence": ev or []}
SPECIFIC = {
 "pypi-numpy": ("COMMERCIAL_CONDITIONAL", ["reproduce numpy's LICENSE.txt (it lists bundled OpenBLAS BSD-3, LAPACK BSD-3-Open-MPI and the GCC runtime under GPL-3.0-or-later WITH GCC-exception-3.1)",
     "Windows wheel also bundles msvcp140.dll (Microsoft Visual C++ runtime): redistribution under Microsoft's redistributable terms, not read here"],
     "bundled: libscipy_openblas (both OS), msvcp140.dll (Windows); GCC runtime exception permits proprietary combination"),
 "pypi-pillow": ("COMMERCIAL_CONDITIONAL", ["reproduce Pillow's LICENSE (bundled libraries' notices)",
     "FreeType is dual FTL/GPL-2: use under the FTL, whose credit clause requires acknowledging the FreeType Project in the documentation",
     "the LGPL/GPL text in the bundled xz notice covers the xz command-line tools and scripts, not liblzma (0BSD), which is what is bundled"],
     "Linux wheel bundles 18 shared libraries (libjpeg, libtiff, libpng, libwebp, libavif, freetype, harfbuzz, lcms2, openjp2, libxcb, zstd, brotli, liblzma...); Windows wheel links them into the extension module"),
 "pypi-certifi": ("COMMERCIAL_CONDITIONAL", ["MPL-2.0 (file-level copyleft): modifications to certifi's files must be published under MPL-2.0; unmodified use and distribution with notice is fine"],
     "CA bundle data under MPL-2.0"),
 "pypi-typing-extensions": (None, [], "PSF-2.0; the 'GPL' marker comes from the PSF licence history text, not a GPL grant"),
}
for t in cat["technologies"]:
    if t["tier"] != 0: continue
    c = t["commercial"]; cid = t["id"]
    rv = {"reviewer": "executor (technical review, not legal advice)", "date": DATE}
    if cid.startswith("pypi-"):
        name = cid[5:]
        rows = {k: wr[k].get(name) or wr[k].get(name.replace("-", "_")) for k in TARGETS if k in wr}
        rows = {k: v for k, v in rows.items() if v}
        lab = cid in LAB
        if lab: rows = {k: v for k, v in wr.items() if "lab" in k and (v.get(name) or v.get(name.replace("-", "_")))}
        rows = {k: (v if "version" in v else v.get(name) or v.get(name.replace("-", "_"))) for k, v in rows.items()}
        natives = sorted({n for v in rows.values() for n in v["bundled_native_libraries"]})
        files_all = all(v["licence_files"] > 0 for v in rows.values()) and rows
        decl = next(iter(rows.values()))["declared"] if rows else "?"
        rv.update(platforms=sorted(rows), code=item("%s; licence text shipped on %d/%d reviewed targets" % (decl, sum(v["licence_files"] > 0 for v in rows.values()), len(rows)), ["evidence/wheel_review_2026-12-04.json"]),
                  weights=item("n/a"), base_models=item("n/a"),
                  dependencies=item("bundled native libraries: %s" % (", ".join(natives) or "none")),
                  commercial_use=item("permitted by the licence"), hosting_saas=item("permitted"), api_commercialisation=item("permitted"),
                  fine_tuning=item("n/a"), redistribution=item("permitted with licence notice"), territory=item("no territorial restriction in the licence"),
                  attribution=item("retain the licence text and copyright notices"))
        sp = SPECIFIC.get(cid)
        if sp:
            rv["dependencies"]["value"] += " — " + sp[2]
            if sp[0]: c["state"] = sp[0]; c["conditions"] = sp[1] + (c.get("conditions") or [])
        elif c["state"] == "COMMERCIAL_APPROVED" and (not files_all or natives):
            c["state"] = "COMMERCIAL_CONDITIONAL"; c.setdefault("conditions", []).append("licence text not shipped on every target or bundled native code present: see review")
        if lab: t["integration"]["scope"] = "lab"; t["commercial"].setdefault("conditions", []).insert(0, "laboratory / development dependency only: excluded from the commercial installation (requirements/lab.txt, requirements/dev-test.txt)")
    else:
        ck = c.get("checks") or {}
        rv.update(code=item(t["licenses"]["code"]["declared"] if isinstance(t["licenses"].get("code"), dict) else str(t["licenses"].get("code"))),
                  weights=item(t["licenses"]["weights"]["declared"] if isinstance(t["licenses"].get("weights"), dict) else "n/a"),
                  base_models=item("; ".join(x for x in c.get("conditions", []) if "base model" in x) or "n/a"),
                  dependencies=item("binary distribution not inventoried (installer / NuGet dependencies / bundled runtimes)"),
                  commercial_use=item(ck.get("api_commercialisation", "unknown")), hosting_saas=item(ck.get("saas", "unknown")),
                  api_commercialisation=item(ck.get("api_commercialisation", "unknown")), fine_tuning=item(ck.get("fine_tuning", "n/a")),
                  redistribution=item(ck.get("redistribution", "unknown")), territory=item(ck.get("eu_pt_fr_territory", "unknown")), attribution=item(ck.get("attribution", "unknown")))
        if c["state"] == "COMMERCIAL_APPROVED":
            c["state"] = "COMMERCIAL_CONDITIONAL"
            c.setdefault("conditions", []).append("the upstream licence text was read, but the binary actually installed on the Acer (installer, NuGet package dependencies, bundled runtimes) was not inventoried: APPROVED only after that inventory")
    t["review"] = rv
cat["updated"] = DATE
CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
import collections
print(collections.Counter(t["commercial"]["state"] for t in cat["technologies"] if t["tier"] == 0))
print([t["id"] for t in cat["technologies"] if t["tier"] == 0 and t["commercial"]["state"] == "COMMERCIAL_APPROVED"])

# second pass: statically linked / embedded code that the licence-file scan cannot see
cat = json.loads(CAT.read_text(encoding="utf-8")); by = {t["id"]: t for t in cat["technologies"]}
EXTRA = {"pypi-pydantic-core": "compiled Rust extension: statically linked crates are not listed in the wheel; their licences were not inventoried (cargo metadata of the release tag)",
         "pypi-playwright": "the wheel embeds a Node.js runtime and the Playwright driver package (playwright/driver): their notices were not inventoried. Lab/test only",
         "pypi-greenlet": "lab/test dependency of playwright only"}
for k, v in EXTRA.items():
    c = by[k]["commercial"]
    if c["state"] == "COMMERCIAL_APPROVED": c["state"] = "COMMERCIAL_CONDITIONAL"
    if v not in c.setdefault("conditions", []): c["conditions"].append(v)
CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
