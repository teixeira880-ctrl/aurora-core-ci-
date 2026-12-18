"""Add tier-1/2/3 MODEL candidates to technologies.json from provenance.json. Classification rules are explicit below."""
import json, sys
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CAT = ROOT / "catalog/technologies.json"; PROV = ROOT / "licenses/provenance.json"; SRC = ROOT / "catalog/sources.json"
cat = json.loads(CAT.read_text()); prov = json.loads(PROV.read_text()); src = json.loads(SRC.read_text())
existing = {t["id"] for t in cat["technologies"]}

# id -> (tier, domain, organisation)
T1, T2, T3 = 1, 2, 3
M = {
 # vision / segmentation / features
 "sam2.1-hiera-large": (T1, "vision"), "sam3": (T1, "vision"), "sam3.1": (T1, "vision"), "grounding-dino-base": (T1, "vision"),
 "dinov3-vitl16-pretrain-lvd1689m": (T1, "vision"), "dinov2-base": (T1, "vision"), "florence-2-large": (T1, "vision"),
 # documents / OCR
 **{k: (T1, "documents") for k in ["paddleocr-vl-1.8", "pp-ocrv5_server_rec", "pp-doclayoutv3_safetensors", "deepseek-ocr-2", "deepseek-ocr",
   "glm-ocr", "granite-docling-v2-2b", "granite-docling-258m", "docling-layout-heron", "docling-models", "olmocr-2-7b-1025",
   "mineru2.5-pro-2605-1.2b", "mineru2.5-2509-1.2b", "dots.ocr", "hunyuanocr", "trocr-base-printed", "lightonocr-3-1b", "lightonocr-2-1b",
   "unlimited-ocr-2", "chandra-ocr-2", "surya-ocr-2.5", "nvidia-nemotron-parse-2.0", "got-ocr-2.0-hf"]},
 # geometry / 3D reconstruction / depth
 **{k: (T1, "geometry-3d") for k in ["vggt-1b", "vggt-1b-commercial", "map-anything-apache-v1", "map-anything-v1",
   "dust3r_vitlarge_basedecoder_512_dpt", "mast3r_vitlarge_basedecoder_512_catmlpdpt_metric", "blast3r-matcher", "moge-3-vitl",
   "moge-2-vitl-normal", "da3metric-large", "da3-giant-1.1", "depth-anything-v2-small-hf", "depth-anything-v2-large", "depthpro2-l"]},
 # knowledge / retrieval
 **{k: (T1, "knowledge-retrieval") for k in ["bge-reranker-v2-m3", "qwen3-embedding-0.6b", "qwen3-embedding-8b", "qwen3-reranker-0.6b",
   "qwen3-reranker-8b", "qwen3-vl-embedding-2b", "qwen3-vl-reranker-2b", "colqwen2-v1.0", "colpali-v1.3", "colqwen2.5-v0.2",
   "nomic-embed-text-v2-moe", "gte-multilingual-base", "snowflake-arctic-embed-l-v2.0", "jina-embeddings-v3", "jina-reranker-v3.5",
   "mistral-multimodal-embed-1b", "embeddinggemma-2", "nemotron-3.5-rerank-1b-bf16", "mxbai-rerank-large-v2", "gte-moderncolbert-v1"]},
 # LLM / VLM
 **{k: (T2, "llm") for k in ["qwen3.8-27b", "qwen3.8-flash-next", "qwen4-35b-a3b", "qwen3.5-9b", "deepseek-v4.1-flash", "deepseek-v4-pro-0813",
   "nvidia-nemotron-3-nano-30b-a3b-bf16", "nvidia-nemotron-3.5-lightning-30b-a3b-nvfp4", "nvidia-nemotron-nano-9b-v2", "kimi-k3",
   "kimi-linear-48b-a3b-instruct", "gpt-oss-20b", "gpt-oss-120b", "glm-5.3-flash", "glm-5.3", "mistral-small-3.2-24b-instruct-2506",
   "mistral-large-4-1t-a52b", "mistral-medium-3.5-128b", "minimax-m3", "granite-4.2-8b", "granite-4.2-30b", "gemma-4-e4b-it",
   "gemma-4-31b-it", "phi-4", "phi-4-mini-instruct", "aion-1.0-instruct-2.3b", "olmo-3-7b-instruct", "aya-expanse-8b", "tiny-aya-global",
   "command-a-plus-05-2026-bf16", "lfm3-1.7b", "minicpm5-15b-a2.5b", "ernie-5.5-flash-preview", "llama-4-scout-17b-16e-instruct", "hy3",
   "step-3.7-flash", "seed-oss-36b-instruct"]},
 **{k: (T2, "vlm") for k in ["qwen3-vl-8b-instruct", "granite-vision-5.0-4b", "molmo3-8b", "lfm3-vl-2b", "internvl3_5-8b", "minicpm-v-4.7-1b"]},
 # multimedia / robotics (later phases)
 **{k: (T3, "multimedia") for k in ["flux.2-klein-4b", "flux.2-dev", "z-image-turbo", "wan2.2-ti2v-5b-diffusers", "trellis.2-4b",
   "whisper-large-v3-turbo", "qwen3-tts-12hz-1.7b-base", "hunyuan3d-2.1"]},
 **{k: (T3, "robotics") for k in ["cosmos3-nano", "gr00t-n1.7-3b", "cosmos-reason2-2b"]},
}
# whisper / speech is useful for site notes; keep tier 3 but flag in notes.

PERM = {"apache-2.0": "Apache-2.0", "mit": "MIT"}
OK = "ok"
def checks(**kw):
    base = dict(saas=OK, api_commercialisation=OK, model_as_a_service=OK, eu_pt_fr_territory=OK, revenue_or_user_limits=OK,
                redistribution="condition", fine_tuning=OK, derivatives="condition", outputs=OK, attribution="condition", source_disclosure="n/a")
    base.update(kw); return base
UNK = {k: "unknown" for k in ["saas", "api_commercialisation", "model_as_a_service", "eu_pt_fr_territory", "revenue_or_user_limits",
                              "redistribution", "fine_tuning", "derivatives", "outputs", "attribution"]}
UNK["source_disclosure"] = "unknown"
COMMON_COND = ["training-data provenance not assessed (copyright / EU AI Act transparency): open legal item",
               "trace the licence of every base model and bundled component (tokenizer, vision encoder) before promotion"]

# Special rulings, each grounded in the text or metadata named in its rationale.
SPECIAL = {
 "hunyuanocr": ("BLOCKED", "Tencent Hunyuan Community License (fetched text): the agreement states it does not apply in the European Union, the United Kingdom and South Korea; Aurora sells in Portugal and France", ["paddleocr-vl-1.8", "pp-ocrv5_server_rec"], dict(UNK, eu_pt_fr_territory="blocked")),
 "hunyuan3d-2.1": ("BLOCKED", "Tencent Hunyuan Community License (fetched text): territory excludes the EU, UK and South Korea", ["trellis.2-4b"], dict(UNK, eu_pt_fr_territory="blocked")),
 "blast3r-matcher": ("BLOCKED", "NAVER non-commercial licence (fetched text)", ["map-anything-apache-v1", "moge-3-vitl"], dict(UNK, api_commercialisation="blocked", saas="blocked")),
 "minimax-m3": ("BLOCKED", "MiniMax community licence (fetched text): non-commercial grant; commercial use needs separate authorisation; 'Built with MiniMax M3' attribution; authorisation required above US$20M yearly revenue", ["qwen3.8-27b", "gpt-oss-120b"], dict(UNK, api_commercialisation="blocked", saas="blocked", revenue_or_user_limits="restricted")),
 "flux.2-dev": ("BLOCKED", "card metadata names 'flux-non-commercial-license' (gated; text not read)", ["flux.2-klein-4b", "z-image-turbo"], dict(UNK, api_commercialisation="blocked")),
 "depthpro2-l": ("RESEARCH_ONLY", "Apple AMLR licence (fetched text): research use only", ["moge-2-vitl-normal", "da3metric-large"], dict(UNK, api_commercialisation="blocked", saas="blocked")),
 "mineru2.5-2509-1.2b": ("LEGAL_REVIEW_REQUIRED", "AGPL-3.0 declared in the card: network-use source disclosure must be assessed against Aurora's SaaS/API model", ["mineru2.5-pro-2605-1.2b"], checks(source_disclosure="restricted", saas="condition", api_commercialisation="condition")),
 "chandra-ocr-2": ("LEGAL_REVIEW_REQUIRED", "modified OpenRAIL-M (fetched text): use-based restrictions that pass down to users; attribution required, including on outputs", ["paddleocr-vl-1.8", "olmocr-2-7b-1025"], checks(outputs="restricted", attribution="restricted")),
 "surya-ocr-2.5": ("LEGAL_REVIEW_REQUIRED", "modified OpenRAIL-M (fetched text): use-based restrictions; attribution required, including on outputs", ["pp-ocrv5_server_rec", "paddleocr-vl-1.8"], checks(outputs="restricted", attribution="restricted")),
 "nvidia-nemotron-parse-2.0": ("LEGAL_REVIEW_REQUIRED", "OpenMDW-1.1 (fetched text), a non-SPDX model licence; tokenizer under CC-BY-4.0: owner review of a non-standard licence required", ["granite-docling-v2-2b"], checks()),
 "nemotron-3.5-rerank-1b-bf16": ("LEGAL_REVIEW_REQUIRED", "OpenMDW-1.1 (fetched text), a non-SPDX model licence", ["qwen3-reranker-0.6b", "bge-reranker-v2-m3"], checks()),
 "nvidia-nemotron-3.5-lightning-30b-a3b-nvfp4": ("LEGAL_REVIEW_REQUIRED", "OpenMDW-1.1 (fetched text), a non-SPDX model licence", ["qwen4-35b-a3b"], checks()),
 "cosmos3-nano": ("LEGAL_REVIEW_REQUIRED", "OpenMDW-1.1 declared in the card (text not stored)", [], dict(UNK)),
 "nvidia-nemotron-3-nano-30b-a3b-bf16": ("LEGAL_REVIEW_REQUIRED", "NVIDIA Nemotron Open Model License declared in the card (text not stored)", ["qwen4-35b-a3b"], dict(UNK)),
 "nvidia-nemotron-nano-9b-v2": ("LEGAL_REVIEW_REQUIRED", "NVIDIA Open Model License declared in the card; notice-file attribution; text not stored for this repo", ["qwen3.5-9b", "granite-4.2-8b"], dict(UNK)),
 "gr00t-n1.7-3b": ("LEGAL_REVIEW_REQUIRED", "NVIDIA Open Model License (fetched text): attribution via notice file; non-SPDX licence", [], checks()),
 "cosmos-reason2-2b": ("LEGAL_REVIEW_REQUIRED", "NVIDIA Open Model License declared in the card; repo gated (auto), text not stored", [], dict(UNK)),
 "qwen3.8-flash-next": ("LEGAL_REVIEW_REQUIRED", "Qwen Community License 1.0 (fetched text): above 100M MAU or US$20M monthly revenue the model name must be prominently displayed", ["qwen3.8-27b"], checks(revenue_or_user_limits="condition", attribution="restricted")),
 "kimi-k3": ("LEGAL_REVIEW_REQUIRED", "Kimi K3 licence, modified MIT (fetched text): an MaaS business above US$20M revenue over 12 months needs a separate agreement; 'Kimi K3' must be displayed above 100M MAU or US$20M monthly revenue. Whether Aurora's API is 'MaaS' (third-party control over inputs/parameters) needs legal reading", ["kimi-linear-48b-a3b-instruct", "deepseek-v4-pro-0813"], checks(model_as_a_service="restricted", revenue_or_user_limits="restricted", attribution="restricted")),
 "glm-5.3": ("LEGAL_REVIEW_REQUIRED", "GLM-5.3 licence, modified MIT (fetched text): MaaS operators above US$10B revenue over 12 months need Z.AI's security review. Threshold far above Aurora, but it is a non-standard licence", ["glm-5.3-flash"], checks(model_as_a_service="condition", revenue_or_user_limits="condition")),
 "mistral-large-4-1t-a52b": ("LEGAL_REVIEW_REQUIRED", "Mistral Ecosystem Open-Weight License (fetched text): any affiliate operating an MaaS business needs a separate commercial licence before commercial use, whatever the revenue; internal use exempt", ["mistral-small-3.2-24b-instruct-2506", "deepseek-v4-pro-0813"], checks(model_as_a_service="blocked", api_commercialisation="restricted")),
 "mistral-medium-3.5-128b": ("LEGAL_REVIEW_REQUIRED", "Modified MIT (fetched text): no rights if the company's monthly revenue exceeds US$20M", ["mistral-small-3.2-24b-instruct-2506"], checks(revenue_or_user_limits="restricted")),
 "lfm3-1.7b": ("LEGAL_REVIEW_REQUIRED", "LFM Open License v1.0 (fetched text): commercial use limited by a US$10M annual revenue threshold", ["qwen3.5-9b", "phi-4-mini-instruct"], checks(revenue_or_user_limits="restricted")),
 "lfm3-vl-2b": ("LEGAL_REVIEW_REQUIRED", "LFM Open License v1.0 (fetched text): US$10M annual revenue threshold", ["qwen3-vl-8b-instruct", "minicpm-v-4.7-1b"], checks(revenue_or_user_limits="restricted")),
 "sam3": ("LEGAL_REVIEW_REQUIRED", "custom licence ('other'); repo gated (manual): text not read", ["sam2.1-hiera-large"], dict(UNK)),
 "sam3.1": ("LEGAL_REVIEW_REQUIRED", "custom licence ('other'); repo gated (manual): text not read", ["sam2.1-hiera-large"], dict(UNK)),
 "dinov3-vitl16-pretrain-lvd1689m": ("LEGAL_REVIEW_REQUIRED", "'dinov3-license' declared; repo gated (manual): text not read", ["dinov2-base"], dict(UNK)),
 "vggt-1b-commercial": ("LEGAL_REVIEW_REQUIRED", "'vggt-aup-license' declared; repo gated (manual): text not read", ["map-anything-apache-v1"], dict(UNK)),
 "llama-4-scout-17b-16e-instruct": ("LEGAL_REVIEW_REQUIRED", "Llama 4 Community License declared; repo gated (manual): text not read. Any EU restriction on the multimodal rights must be checked in the text, not assumed", ["qwen4-35b-a3b", "gemma-4-31b-it"], dict(UNK)),
 "trocr-base-printed": ("LEGAL_REVIEW_REQUIRED", "no licence declared in the card metadata", ["pp-ocrv5_server_rec"], dict(UNK)),
 "dust3r_vitlarge_basedecoder_512_dpt": ("LEGAL_REVIEW_REQUIRED", "no licence declared in the HF card metadata; upstream code licence believed non-commercial (unverified)", ["map-anything-apache-v1"], dict(UNK)),
 "mast3r_vitlarge_basedecoder_512_catmlpdpt_metric": ("LEGAL_REVIEW_REQUIRED", "no licence declared in the HF card metadata; upstream code licence believed non-commercial (unverified)", ["map-anything-apache-v1"], dict(UNK)),
 "colpali-v1.3": ("LEGAL_REVIEW_REQUIRED", "adapter declared MIT, but its base vidore/colpaligemma-3b-pt-448-base derives from PaliGemma under Gemma terms", ["colqwen2-v1.0"], checks()),
 "gemma-4-e4b-it": ("LEGAL_REVIEW_REQUIRED", "card tag apache-2.0, but license_link points to a Gemma-4-specific page that redirects to a host not reachable here; terms not read", ["qwen3.5-9b", "granite-4.2-8b"], dict(UNK)),
 "gemma-4-31b-it": ("LEGAL_REVIEW_REQUIRED", "card tag apache-2.0, but license_link points to a Gemma-4-specific page not read", ["qwen3.8-27b"], dict(UNK)),
 "embeddinggemma-2": ("LEGAL_REVIEW_REQUIRED", "card tag apache-2.0 for a Gemma-family model; Gemma terms not read", ["qwen3-embedding-0.6b"], checks()),
}
NC_ALT = {"vggt-1b": ["map-anything-apache-v1"], "map-anything-v1": ["map-anything-apache-v1"], "da3-giant-1.1": ["da3metric-large"],
          "depth-anything-v2-large": ["depth-anything-v2-small-hf", "moge-2-vitl-normal"], "jina-embeddings-v3": ["qwen3-embedding-0.6b", "bge-m3"],
          "jina-reranker-v3.5": ["qwen3-reranker-0.6b", "bge-reranker-v2-m3"], "aya-expanse-8b": ["qwen3.5-9b", "command-a-plus-05-2026-bf16"],
          "tiny-aya-global": ["qwen3-4b-instruct-2507"]}

new = []
by_src = {s["id"]: s for s in src if s["type"] == "hf"}
for cid, (tier, dom) in M.items():
    if cid in existing: continue
    s = by_src[cid]; key = cid + "__weights"; r = prov[key]
    decl = r.get("declared"); decl_s = ", ".join(decl) if isinstance(decl, list) else (decl or "none declared")
    if r.get("license_name"): decl_s += " (%s)" % r["license_name"]
    has_text = bool(r.get("stored_as"))
    grade = "fetched_text" if has_text else ("card_metadata" if decl else "unverified")
    conditions = list(COMMON_COND)
    if cid in SPECIAL:
        state, why, alts, chk = SPECIAL[cid]
    elif decl == "cc-by-nc-4.0":
        state, why, alts, chk = "BLOCKED", "CC-BY-NC-4.0 declared in the card: non-commercial", NC_ALT[cid], dict(UNK, api_commercialisation="blocked", saas="blocked")
    elif (isinstance(decl, str) and decl in PERM) or cid == "docling-models":
        state, alts, chk = "COMMERCIAL_CONDITIONAL", [], checks()
        why = "%s declared in the official model card at a pinned revision%s" % (decl_s, "; licence file fetched" if has_text else "; repo licence file not present, canonical SPDX text applies")
        if not has_text: conditions.insert(0, "licence only in card metadata: confirm the repo licence (and any base model) before promotion")
        if r.get("base_model"): conditions.append("base model(s) to trace: %s" % r["base_model"])
    else:
        sys.exit("unclassified: %s %s" % (cid, decl))
    if state in ("BLOCKED", "RESEARCH_ONLY", "LEGAL_REVIEW_REQUIRED"): conditions = ["not usable commercially until the state changes by documented review"] + conditions
    gated = r.get("gated")
    t = {"id": cid, "name": s["ref"].split("/")[1], "organization": s["ref"].split("/")[0], "kind": "model", "tier": tier, "domains": [dom],
         "official_source": "https://huggingface.co/%s" % s["ref"],
         "version": {"value": "HF revision %s (lastModified %s)" % ((r.get("revision") or "?")[:12], r.get("last_modified")), "grade": "registry_metadata", "source": "HF API /api/models"},
         "licenses": {"code": "n/a",
                      "weights": {"declared": decl_s, "grade": grade, "evidence": [key]},
                      "datasets": {"declared": "training data not assessed", "grade": "unverified", "evidence": []}},
         "commercial": {"state": state, "conditions": conditions, "rationale": why, "checks": chk},
         "approval": {"document": None, "approved_by": None, "date": None},
         "integration": {"state": "CANDIDATE" if state in ("COMMERCIAL_CONDITIONAL", "LEGAL_REVIEW_REQUIRED") else "REJECTED" if state == "BLOCKED" else "DISCOVERY",
                         "in_production": False, "scope": None, "evidence": None, "where": None},
         "hardware": {"summary": "not assessed (no vendor figure recorded; nothing installed or measured)", "grade": "n/a"},
         "alternatives": alts, "notes": ("gated: %s" % gated) if gated else ""}
    if tier == 3: t["integration"]["state"] = "DISCOVERY" if state != "BLOCKED" else "REJECTED"
    new.append(t)
cat["technologies"].extend(new)
cat["technologies"].sort(key=lambda t: (t.get("tier", 9), t["id"]))
cat["updated"] = "2026-12-04"
CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n")
from collections import Counter
print(len(new), Counter(t["commercial"]["state"] for t in new), Counter(t["integration"]["state"] for t in new))
