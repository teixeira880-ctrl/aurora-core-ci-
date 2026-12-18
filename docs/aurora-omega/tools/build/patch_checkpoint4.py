"""Checkpoint 4: PaddleOCR-VL-1.8 component traced; models that need custom code (auto_map / trust_remote_code) flagged for SECURITY_MODEL review."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CAT = ROOT / "catalog/technologies.json"
cat = json.loads(CAT.read_text(encoding="utf-8")); by = {t["id"]: t for t in cat["technologies"]}
t = by["paddleocr-vl-1.8"]
t["licenses"]["weights"]["evidence"].append("base-baidu--ernie-4.5-0.3b-pt__weights")
t["commercial"]["conditions"].append("model card tags ERNIE4.5 as a component; the probable base baidu/ERNIE-4.5-0.3B-PT is Apache-2.0 (fetched text) — which ERNIE 4.5 checkpoint is used is not stated (unverified)")
t["commercial"]["conditions"].append("config.json declares auto_map to repository code (modeling_paddleocr_vl.py): loading with transformers needs trust_remote_code — security review of that code at the pinned revision before execution")
CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
