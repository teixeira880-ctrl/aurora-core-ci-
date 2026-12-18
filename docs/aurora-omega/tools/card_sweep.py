"""Sweep of COMMERCIAL_CONDITIONAL models at their pinned revision (metadata only, nothing executed):
- README mentions of model families whose licences are restricted elsewhere in this register (possible undeclared base);
- config.json 'auto_map' (loading needs repository code: trust_remote_code).
  python3 docs/aurora-omega/tools/card_sweep.py > docs/aurora-omega/evidence/card_sweep_<date>.json"""
import json, re, sys, time, urllib.error, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "python-urllib-metadata-client"}
FAMILIES = re.compile(r"Qwen2\.5-VL-(3B|72B)|qwen-research|ERNIE[- ]?5\.5|PaliGemma|Gemma|Llama|Hunyuan|non-commercial|cc-by-nc|research only|research-only", re.I)
def get(u):
    try:
        with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r: return r.status, r.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as e: return e.code, ""
cat = json.loads((ROOT / "catalog/technologies.json").read_text(encoding="utf-8"))
prov = json.loads((ROOT / "licenses/provenance.json").read_text(encoding="utf-8"))
out = {"retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "models": {}}
for t in cat["technologies"]:
    if t["kind"] != "model" or t["commercial"]["state"] != "COMMERCIAL_CONDITIONAL": continue
    r = prov.get(t["id"] + "__weights") or {}
    repo, rev = r.get("ref"), r.get("revision")
    if not repo or not rev: continue
    st, md = get("https://huggingface.co/%s/raw/%s/README.md" % (repo, rev))
    hits = sorted({m.group(0) for m in FAMILIES.finditer(md)})
    cs, cfg = get("https://huggingface.co/%s/raw/%s/config.json" % (repo, rev))
    auto = None
    if cs == 200:
        try: auto = json.loads(cfg).get("auto_map")
        except ValueError: auto = "unparseable"
    out["models"][t["id"]] = {"repo": repo, "revision": rev, "readme_status": st, "family_mentions": hits, "config_status": cs, "auto_map": auto}
json.dump(out, sys.stdout, indent=1)
