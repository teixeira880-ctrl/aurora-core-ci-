"""Per-component wheel review across target trees (pip install --target ... --platform ... --only-binary): declared licence,
shipped licence files, bundled native libraries and licence-text markers. Nothing is executed. Standard library only.
  python3 tools/wheel_review.py TREE [TREE ...] > evidence/wheel_review_<date>.json"""
import json, re, sys
from importlib import metadata
from pathlib import Path
MARKERS = {"GPL": r"GNU GENERAL PUBLIC LICENSE|\bGPL-?[23]", "LGPL": r"GNU (LESSER|LIBRARY) GENERAL PUBLIC|\bLGPL",
           "GCC_RUNTIME_EXCEPTION": r"GCC Runtime Library Exception", "FREETYPE_FTL": r"FreeType Project LICENSE",
           "ADVERTISING_CREDIT": r"advertis|acknowledg", "MPL": r"Mozilla Public License", "PATENT_GRANT": r"patent"}
def review(tree):
    out = {}
    for d in metadata.distributions(path=[tree]):
        name = d.metadata["Name"].lower()
        if name in ("pip", "setuptools", "wheel"): continue
        files = [str(f) for f in d.files or []]
        lic = [f for f in files if ".dist-info/licenses/" in f or re.search(r"(?i)/(licen[cs]e|copying|notice)[^/]*$", f)]
        natives = sorted({f for f in files if re.search(r"\.(dll|so(\.\d+)*|dylib)$", f) and not re.search(r"\.cpython-|\.abi3\.|\.pyd$|_cffi", f)})
        found = set()
        for f in lic:
            try: txt = (Path(tree) / f).read_text(encoding="utf-8", errors="replace")
            except OSError: continue
            for k, rx in MARKERS.items():
                if re.search(rx, txt, re.I): found.add(k)
        out[name] = {"version": d.version, "declared": d.metadata.get("License-Expression") or d.metadata.get("License") if len(d.metadata.get("License") or "") < 120 else "long text",
                     "licence_files": len(lic), "bundled_native_libraries": natives, "markers": sorted(found)}
    return out
res = {Path(t).name: review(t) for t in sys.argv[1:]}
json.dump(res, sys.stdout, indent=1, sort_keys=True)
