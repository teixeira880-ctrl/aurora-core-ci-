"""Registry metadata for model candidates: creation date, downloads, likes, parameter count and dtype from the safetensors index.
Standard library only; metadata only (no weights).   python3 docs/aurora-omega/tools/hf_stats.py > docs/aurora-omega/evidence/hf_model_stats_<date>.json
Parameter counts are what the Hub reports from the safetensors headers. They are NOT VRAM requirements."""
import json, sys, time, urllib.request
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
UA = {"User-Agent": "python-urllib-metadata-client"}
def get(u):
    with urllib.request.urlopen(urllib.request.Request(u, headers=UA), timeout=60) as r: return json.loads(r.read())
out = {"retrieved_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()), "source": "https://huggingface.co/api/models/{repo}", "models": {}}
for s in json.loads((ROOT / "catalog/sources.json").read_text(encoding="utf-8")):
    if s["type"] != "hf" or s["id"].startswith("base-"): continue
    try: m = get("https://huggingface.co/api/models/%s?expand[]=createdAt&expand[]=downloads&expand[]=likes&expand[]=safetensors&expand[]=usedStorage" % s["ref"])
    except Exception as e: print("ERR", s["ref"], e, file=sys.stderr); continue
    st = m.get("safetensors") or {}
    out["models"][s["id"]] = {"repo": s["ref"], "createdAt": m.get("createdAt"), "downloads_30d": m.get("downloads"), "likes": m.get("likes"),
                              "params_total": st.get("total"), "params_by_dtype": st.get("parameters"), "used_storage_bytes": m.get("usedStorage")}
json.dump(out, sys.stdout, indent=1)
