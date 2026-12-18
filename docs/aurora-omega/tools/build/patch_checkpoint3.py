"""Checkpoint 3 corrections (Advisor review of checkpoint 2). Applied once, after build_model_candidates.py and build_lib_candidates.py.
Every ruling cites the provenance key it rests on."""
import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CAT = ROOT / "catalog/technologies.json"; PROV = ROOT / "licenses/provenance.json"
cat = json.loads(CAT.read_text(encoding="utf-8")); prov = json.loads(PROV.read_text(encoding="utf-8"))
stats = json.loads((ROOT / "evidence/hf_model_stats_2026-12-04.json").read_text(encoding="utf-8"))["models"]
by = {t["id"]: t for t in cat["technologies"]}

DOMAINS = ["Inteligência generalista", "Raciocínio avançado", "Matemática", "Programação", "Engenharia de software", "Visão artificial", "OCR",
  "Processamento documental", "Segmentação", "Reconstrução tridimensional", "Fotogrametria", "BIM", "CAD", "Geometria", "Engenharia civil",
  "Física", "Simulação estrutural", "Simulação energética", "Dinâmica de fluidos", "Otimização matemática", "Investigação científica",
  "Pesquisa na internet", "Agentes autónomos", "Utilização de computadores", "Memória", "Grafos de conhecimento", "Embeddings", "Reranking",
  "RAG", "Geração de imagens", "Geração de vídeo", "Geração de áudio", "Voz", "Geração de objetos 3D", "Animação", "Robótica",
  "Inteligência física", "Modelos de mundo", "Fine-tuning", "Aprendizagem por reforço", "Inferência distribuída", "Segurança",
  "Verificação formal", "Avaliação de modelos", "Aprendizagem contínua controlada"]
cat["domains"] = {str(i + 1): d for i, d in enumerate(DOMAINS)}

# 1. free-text domains -> the user's 45 numbered domains
DMAP = {"vision": [6], "documents": [7, 8], "geometry-3d": [10, 14], "llm": [1, 2], "vlm": [1, 6], "geometry-bim": [12, 14],
        "geometry-cad": [13, 14], "geometry-2d": [14], "simulation-mesh": [14, 17], "simulation-fem": [17, 15], "simulation-structural": [17, 15],
        "simulation-cfd": [19, 16], "simulation-energy": [18], "simulation-ml": [16, 17], "maths-symbolic": [3], "maths-numeric": [3],
        "maths-optimisation": [20, 3], "maths-solver": [43, 3], "maths-units": [3, 15], "maths-proof": [43], "knowledge-vector": [25, 29],
        "knowledge-graph": [26, 29], "agents": [23], "agents-web": [22], "observability": [44], "learning": [39],
        "infrastructure-serving": [41], "infrastructure-distributed": [41], "infrastructure-kernels": [41], "infrastructure-quantisation": [41],
        "multimedia-3d": [34, 35], "robotics": [36]}
SPECIFIC = {"sam2.1-hiera-large": [6, 9], "sam3": [6, 9], "sam3.1": [6, 9], "grounding-dino-base": [6, 9], "trellis.2-4b": [34], "hunyuan3d-2.1": [34],
            "flux.2-klein-4b": [30], "flux.2-dev": [30], "z-image-turbo": [30], "wan2.2-ti2v-5b-diffusers": [31], "whisper-large-v3-turbo": [33],
            "qwen3-tts-12hz-1.7b-base": [33, 32], "cosmos3-nano": [38, 37], "gr00t-n1.7-3b": [36, 37], "cosmos-reason2-2b": [37, 2],
            "colmap": [11, 10], "pypi-browser-use": [24, 22], "pypi-openhands-ai": [23, 5, 4], "pypi-crawl4ai": [22], "pypi-trl": [39, 40],
            "pypi-deepspeed": [39, 41], "isaaclab": [36, 40], "pypi-newton-physics": [16, 36], "pypi-lerobot": [36, 37], "pypi-sentence-transformers": [27],
            "qwen2.5-coder-7b-instruct": [1, 4], "geometrygymifc": [12, 14], "acadsharp": [13, 14], "pypi-graphrag": [26, 29], "pypi-z3-solver": [43, 3], "lean4": [43, 3]}
for t in cat["technologies"]:
    if t["id"] in SPECIFIC: t["domains"] = SPECIFIC[t["id"]]; continue
    new = []
    for d in t.get("domains") or []:
        if d == "knowledge-retrieval": new += [28] if "rerank" in t["id"] else [27, 29] if t["id"].startswith("col") else [27]
        elif isinstance(d, str) and d in DMAP: new += DMAP[d]
        else: new.append(d)
    t["domains"] = list(dict.fromkeys(new))

# 2. model code licence is a separate item; base models traced (first level, plus second level where it changed the outcome)
for t in cat["technologies"]:
    if t["kind"] != "model" or t["tier"] == 0: continue
    if t["licenses"].get("code") == "n/a":
        t["licenses"]["code"] = {"declared": "not assessed (inference/training code is licensed separately from the weights)", "grade": "unverified", "evidence": []}
    r = prov.get(t["id"] + "__weights", {}); b = r.get("base_model")
    bases = [b] if isinstance(b, str) else (b or [])
    if not bases: continue
    keys = ["base-%s__weights" % x.lower().replace("/", "--") for x in bases]
    found = [k for k in keys if k in prov]
    t["licenses"]["weights"]["evidence"] = list(dict.fromkeys(t["licenses"]["weights"]["evidence"] + found))
    t["commercial"]["conditions"] = [c for c in t["commercial"]["conditions"] if not c.startswith("base model(s) to trace")]
    if found:
        t["commercial"]["conditions"].append("first-level base model(s) traced: " + "; ".join("%s = %s" % (prov[k]["ref"], prov[k].get("declared") or "none declared") for k in found) + " (card metadata); deeper ancestry not traced")

def rule(cid, state, why, alts, integ=None, **chk):
    t = by[cid]; c = t["commercial"]; c["state"] = state; c["rationale"] = why; t["alternatives"] = alts
    c["checks"].update(chk)
    if state in ("BLOCKED", "RESEARCH_ONLY", "LEGAL_REVIEW_REQUIRED") and not c["conditions"][0].startswith("not usable"):
        c["conditions"].insert(0, "not usable commercially until the state changes by documented review")
    if integ: t["integration"]["state"] = integ

rule("colqwen2.5-v0.2", "BLOCKED", "adapter declared MIT, but its base vidore/colqwen2.5-base derives from Qwen/Qwen2.5-VL-3B-Instruct, whose fetched licence is the Qwen RESEARCH LICENSE AGREEMENT: 'FOR NON-COMMERCIAL PURPOSES ONLY'", ["colqwen2-v1.0"], "REJECTED", api_commercialisation="blocked", derivatives="blocked")
by["colqwen2.5-v0.2"]["licenses"]["weights"]["evidence"].append("base-qwen--qwen2.5-vl-3b-instruct__weights")
rule("ernie-5.5-flash-preview", "BLOCKED", "card declares apache-2.0, but its base baidu/ERNIE-5.5-Flash-Base is under the ERNIE 5.5 Flash Base Model License (fetched text), whose Territory excludes the European Union, the United Kingdom and South Korea and whose Commercial Use needs separate written authorisation. Whether the Apache tag on the derivative overrides this is a legal question: blocked until reviewed", ["qwen3.5-9b", "granite-4.2-8b"], "REJECTED", eu_pt_fr_territory="blocked")
rule("nomic-embed-text-v2-moe", "LEGAL_REVIEW_REQUIRED", "card declares apache-2.0; its base nomic-ai/nomic-embed-text-v2-moe-unsupervised declares no licence (and that base's own base nomic-ai/nomic-xlm-2048 declares none either)", ["qwen3-embedding-0.6b", "bge-m3"], "CANDIDATE")
by["nomic-embed-text-v2-moe"]["licenses"]["weights"]["evidence"].append("base-nomic-ai--nomic-xlm-2048__weights")
rule("mistral-large-4-1t-a52b", "BLOCKED", "Mistral Ecosystem Open-Weight License (fetched text), s.2: an affiliate that operates a Model as a Service business needs a separate commercial licence. MaaS = third-party access 'for inference ... via API ... with meaningful control over the inputs, parameters'. Aurora's public surface (chat.completions, responses, messages in aurora_unified/registry.py SPEC) passes client messages and parameters to the model, which matches. Only the exclusion for 'end-user products with model capabilities solely embedded within specific features' might cover a ConstruPilot feature; that needs legal review", ["mistral-small-3.2-24b-instruct-2506", "deepseek-v4-pro-0813"], "REJECTED")

# 3. statements written from memory, not from a fetched source
UNV = {"pypi-shapely": "permissive (registry metadata). unverified: wheels may bundle GEOS (LGPL-2.1) — confirm in the SBOM at install",
       "pypi-scipy": "permissive (registry classifier). unverified: wheels may bundle OpenBLAS / gfortran runtime — confirm in the SBOM",
       "pypi-cvxpy": "permissive (registry metadata). unverified: some solver back-ends carry other licences — inventory the ones installed",
       "pypi-openseespy": "licence text not retrieved (the tried URL returned 404). unverified: OpenSees licence terms for commercial use",
       "pypi-crawl4ai": "permissive (registry metadata). unverified: any attribution request in the project README",
       "pypi-langfuse": "SDK only (registry metadata). unverified: licence of the self-hosted server and any enterprise directories",
       "pypi-openhands-ai": "registry metadata only. unverified: whether the repository has separately licensed directories",
       "cgal": "GPL-3.0-or-later / LGPL-3.0-or-later per package (fetched LICENSE.md). unverified: availability and cost of a commercial licence (would cost money: not authorised)",
       "pypi-torch": "permissive compound expression (registry metadata). unverified: licences of the NVIDIA CUDA runtime wheels that the CUDA builds pull in",
       "pypi-paddleocr": "permissive (registry metadata). unverified: licence of the PaddlePaddle framework it depends on",
       "pypi-rapidocr": "permissive (registry metadata). unverified: provenance/licence of the converted OCR models it ships",
       "isaaclab": "BSD-3-Clause itself (fetched text). unverified: it runs on NVIDIA Isaac Sim, whose licence was not read",
       "freecad": "LGPL-2.1 (fetched text). unverified: licences of embedded third-party parts",
       "pypi-langgraph": "permissive (registry metadata)", "pypi-vllm": "permissive (registry metadata). unverified: platform support (Linux/CUDA)",
       "pypi-onnxruntime": "permissive (registry metadata)", "pypi-docling": "permissive (registry metadata). Models it downloads are catalogued separately (docling-models, docling-layout-heron)",
       "pypi-nemo-toolkit": "permissive (registry classifier). Checkpoints carry their own licences", "pypi-lerobot": "permissive (registry metadata). Datasets and policies carry their own licences",
       "pypi-nvidia-physicsnemo": "permissive (registry metadata). Checkpoints carry their own licences", "calculix": "GPL-2.0 (text from a GitHub mirror, not the official site). Separate-process use still needs review",
       "llama.cpp": "permissive (fetched text)", "pypi-graphiti-core": "permissive (registry metadata). Needs a graph database with its own licence",
       "ros2": "rclcpp is Apache-2.0 (fetched text). Each ROS 2 package has its own licence: distribution-wide mix not inventoried"}
for k, v in UNV.items(): by[k]["commercial"]["rationale"] = v
LGPL_RULE = "if the installed wheel/binary bundles LGPL or GPL components, the entry moves to LEGAL_REVIEW_REQUIRED (the rule applied to opencv-contrib-python)"

# 4. remaining catalogue fields, explicit when not assessed; maturity and weight size from registry metadata
NA = "not assessed"
for t in cat["technologies"]:
    if t["tier"] == 0: continue
    if t["kind"] != "model" and LGPL_RULE not in t["commercial"]["conditions"]: t["commercial"]["conditions"].append(LGPL_RULE)
    a = {k: NA for k in ("dependencies", "security", "benchmarks", "compatibility", "cost", "benefit", "risk")}
    a["maturity"] = NA
    a["security"] = "not assessed: no code executed; the SECURITY_MODEL admission checks apply before any execution"
    a["cost"] = "licence fee: none declared for the states shown; operating cost not measured"
    s = stats.get(t["id"])
    if s:
        a["maturity"] = "registry metadata %s: created %s, downloads (last 30 days) %s, likes %s" % (stats and "2026-12-04", (s["createdAt"] or "?")[:10], s["downloads_30d"], s["likes"])
        if s["params_total"]:
            dt = ", ".join("%s" % k for k in (s["params_by_dtype"] or {}))
            t["hardware"] = {"summary": "%.2f B parameters (%s) per the Hub's safetensors metadata — weight size, not VRAM" % (s["params_total"] / 1e9, dt), "grade": "registry_metadata"}
    t["assessment"] = a
cat["updated"] = "2026-12-04"
CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print("patched")
