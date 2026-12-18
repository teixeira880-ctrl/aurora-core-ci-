"""Checkpoint 5 (final Advisor review): tier-0 base models traced; card/config sweep results (evidence/card_sweep_2026-12-04.json)."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CAT = ROOT / "catalog/technologies.json"; PROV = ROOT / "licenses/provenance.json"
cat = json.loads(CAT.read_text(encoding="utf-8")); prov = json.loads(PROV.read_text(encoding="utf-8")); by = {t["id"]: t for t in cat["technologies"]}
sweep = json.loads((ROOT / "evidence/card_sweep_2026-12-04.json").read_text(encoding="utf-8"))["models"]
for t in cat["technologies"]:
    if t["kind"] != "model" or t["tier"] != 0: continue
    b = (prov.get(t["id"] + "__weights") or {}).get("base_model")
    bases = [b] if isinstance(b, str) else (b or [])
    keys = [k for k in ("base-%s__weights" % x.lower().replace("/", "--") for x in bases) if k in prov]
    if keys:
        t["licenses"]["weights"]["evidence"] = list(dict.fromkeys(t["licenses"]["weights"]["evidence"] + keys))
        t["commercial"]["conditions"].append("first-level base model(s) traced: " + "; ".join("%s = %s" % (prov[k]["ref"], prov[k].get("declared")) for k in keys) + " (card metadata)")
    elif not bases:
        t["commercial"]["conditions"].append("the model card declares no base model: ancestry not traced")
for cid, s in sweep.items():
    t = by[cid]
    if s.get("auto_map"):
        msg = "config.json declares auto_map: loading with transformers needs repository code (trust_remote_code) — security review at the pinned revision before execution (SECURITY_MODEL.md)"
        if msg not in t["commercial"]["conditions"] and not any("auto_map" in c for c in t["commercial"]["conditions"]): t["commercial"]["conditions"].append(msg)
by["dots.ocr"]["commercial"]["conditions"].append("the model card thanks Qwen2.5-VL and other projects but declares no base model: whether components derive from Qwen2.5-VL (some sizes are under the Qwen research licence) is unverified")
by["molmo3-8b"]["commercial"]["conditions"].append("the card sweep found the phrase 'non-commercial' in the README; its context was not resolved (unverified) — read before promotion")
by["flux.2-klein-4b"]["commercial"]["conditions"].append("the card states the 4B models are Apache-2.0 while the FLUX.2 [klein] 9B models are under the FLUX Non-Commercial License: only the 4B variant is covered by this entry")
CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
