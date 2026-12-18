import json
from pathlib import Path
ROOT = Path(__file__).resolve().parents[2]
CAT = ROOT / "catalog/technologies.json"; PROV = ROOT / "licenses/provenance.json"
cat = json.loads(CAT.read_text()); prov = json.loads(PROV.read_text())
ids = {t["id"] for t in cat["technologies"]}
C, L, B, R = "COMMERCIAL_CONDITIONAL", "LEGAL_REVIEW_REQUIRED", "BLOCKED", "RESEARCH_ONLY"
# id, name, org, source, tier, domain, evidence keys, declared, state, rationale, alternatives, extra checks
P = lambda n: "pypi-%s__code-meta" % n
rows = [
 # geometry / CAD / BIM
 ("pypi-ifcopenshell", "IfcOpenShell", "IfcOpenShell", "https://github.com/IfcOpenShell/IfcOpenShell", 1, "geometry-bim", [P("ifcopenshell"), "ifcopenshell-src__code"], "LGPL-3.0-or-later", L, "LGPL-3.0: relinking/replacement and notice obligations depend on how Aurora distributes it (Python import, bundled binaries in an on-premises installer); key component for IFC, worth a specialised review rather than avoidance", ["geometrygymifc"], {"source_disclosure": "condition", "redistribution": "condition"}),
 ("pypi-pythonocc-core", "pythonocc-core / Open CASCADE (OCCT)", "tpaviot / Open Cascade SAS", "https://github.com/Open-Cascade-SAS/OCCT", 1, "geometry-cad", [P("pythonocc-core"), "occt__code", "occt-exception__code"], "LGPL-2.1 with OCCT exception (OCCT); LGPL (pythonocc)", L, "LGPL-2.1 with the OCCT exception (fetched text): obligations for modified OCCT sources and relinking must be assessed for an on-premises distribution", [], {"source_disclosure": "condition"}),
 ("pypi-shapely", "Shapely", "Shapely", "https://github.com/shapely/shapely", 1, "geometry-2d", [P("shapely")], "BSD-3-Clause", C, "permissive (registry metadata); wheel bundles GEOS (LGPL-2.1) — check in the SBOM when installed", [], {}),
 ("pypi-open3d", "Open3D", "isl-org", "https://github.com/isl-org/Open3D", 1, "geometry-3d", [P("open3d")], "MIT", C, "permissive (registry metadata); bundled third-party libraries not inventoried", [], {}),
 ("pypi-trimesh", "trimesh", "mikedh", "https://github.com/mikedh/trimesh", 1, "geometry-3d", [P("trimesh")], "MIT (classifier)", C, "permissive (registry classifier)", [], {}),
 ("pypi-ezdxf", "ezdxf", "mozman", "https://github.com/mozman/ezdxf", 1, "geometry-cad", [P("ezdxf")], "MIT (classifier)", C, "permissive (registry classifier); DXF only, complements ACadSharp", [], {}),
 ("pypi-manifold3d", "manifold3d", "elalish", "https://github.com/elalish/manifold", 1, "geometry-3d", [P("manifold3d")], "Apache-2.0 (classifier)", C, "permissive (registry classifier)", [], {}),
 ("pypi-gmsh", "Gmsh", "gmsh.info", "https://gmsh.info", 2, "simulation-mesh", [P("gmsh")], "GPL-2.0-or-later", L, "GPL-2.0+: linking it into a distributed product brings GPL obligations; running it as a separate process may not — requires legal review of the architecture", [], {"source_disclosure": "restricted"}),
 ("cgal", "CGAL", "CGAL / GeometryFactory", "https://github.com/CGAL/cgal", 2, "geometry-3d", ["cgal__code"], "GPL-3.0-or-later / LGPL-3.0-or-later per package (fetched LICENSE.md); commercial licence sold separately", L, "packages are GPL or LGPL; a commercial licence exists but would cost money (not authorised)", ["pypi-manifold3d", "pypi-trimesh"], {"source_disclosure": "restricted"}),
 ("libredwg", "LibreDWG", "GNU", "https://github.com/LibreDWG/libredwg", 2, "geometry-cad", ["libredwg__code"], "GPL-3.0", L, "GPL-3.0 (fetched text): linking into Aurora would impose GPL on the combined work; ACadSharp (MIT) is already in production", ["acadsharp"], {"source_disclosure": "restricted"}),
 ("freecad", "FreeCAD", "FreeCAD", "https://github.com/FreeCAD/FreeCAD", 2, "geometry-cad", ["freecad__code"], "LGPL-2.1", L, "LGPL-2.1 (fetched text); embeds OCCT and other GPL/LGPL parts", ["pypi-pythonocc-core"], {"source_disclosure": "condition"}),
 ("colmap", "COLMAP", "colmap", "https://github.com/colmap/colmap", 2, "geometry-3d", [], "not verified (licence file not found at the tried path)", L, "licence text not retrieved: unverified", ["map-anything-apache-v1"], None),
 # simulation / engineering
 ("dolfinx", "FEniCSx DOLFINx", "FEniCS", "https://github.com/FEniCS/dolfinx", 2, "simulation-fem", ["dolfinx__code"], "LGPL-3.0", L, "LGPL-3.0 (fetched text)", [], {"source_disclosure": "condition"}),
 ("pypi-openseespy", "OpenSeesPy", "OpenSees / UC Berkeley", "https://github.com/OpenSees/OpenSees", 2, "simulation-structural", [P("openseespy")], "not verified (PyPI declares only 'LICENSE.md')", L, "licence text not retrieved; OpenSees uses a university licence whose commercial terms must be read", [], None),
 ("calculix", "CalculiX", "G. Dhondt", "https://www.calculix.de", 2, "simulation-fem", ["calculix__code"], "GPL-2.0 (fetched from a GitHub mirror)", L, "GPL-2.0 (text from a mirror, not the official site); separate-process use still needs review", [], {"source_disclosure": "restricted"}),
 ("code-aster", "code_aster", "EDF", "https://code-aster.org", 2, "simulation-fem", [], "not verified (GPL expected; official repository not reachable here)", L, "unverified", [], None),
 ("openfoam", "OpenFOAM (Foundation)", "OpenFOAM Foundation", "https://github.com/OpenFOAM/OpenFOAM-dev", 2, "simulation-cfd", ["openfoam__code"], "GPL-3.0", L, "GPL-3.0 (fetched text); usually run as a separate solver process — architecture must be reviewed", [], {"source_disclosure": "restricted"}),
 ("energyplus", "EnergyPlus", "US DOE / NREL", "https://github.com/NREL/EnergyPlus", 2, "simulation-energy", ["energyplus__code"], "BSD-3-Clause with an added name-use clause (fetched text)", C, "BSD-3 with clause (4): the software must be referred to as 'EnergyPlus version X' and the name may not be used in product names or advertising without DOE consent", [], {"attribution": "restricted"}),
 ("pypi-eppy", "eppy", "santoshphilip", "https://github.com/santoshphilip/eppy", 2, "simulation-energy", [P("eppy")], "MIT (registry)", C, "permissive (registry metadata)", [], {}),
 ("pypi-nvidia-physicsnemo", "PhysicsNeMo", "NVIDIA", "https://github.com/NVIDIA/physicsnemo", 3, "simulation-ml", [P("nvidia-physicsnemo")], "Apache-2.0", C, "permissive (registry metadata); pretrained checkpoints have their own licences", [], {}),
 # mathematics / optimisation
 ("pypi-sympy", "SymPy", "SymPy", "https://github.com/sympy/sympy", 1, "maths-symbolic", [P("sympy")], "BSD", C, "permissive (registry metadata)", [], {}),
 ("pypi-scipy", "SciPy", "SciPy", "https://github.com/scipy/scipy", 1, "maths-numeric", [P("scipy")], "BSD (classifier)", C, "permissive; wheels bundle OpenBLAS/gfortran runtime — check in the SBOM", [], {}),
 ("pypi-ortools", "OR-Tools", "Google", "https://github.com/google/or-tools", 1, "maths-optimisation", [P("ortools")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("pypi-z3-solver", "Z3", "Microsoft Research", "https://github.com/Z3Prover/z3", 1, "maths-solver", [P("z3-solver")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-highspy", "HiGHS", "ERGO-Code", "https://github.com/ERGO-Code/HiGHS", 1, "maths-optimisation", [P("highspy")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-cvxpy", "CVXPY", "cvxpy", "https://github.com/cvxpy/cvxpy", 1, "maths-optimisation", [P("cvxpy")], "Apache-2.0", C, "permissive; solver back-ends have their own licences (some GPL or commercial)", [], {}),
 ("pypi-pint", "Pint", "hgrecco", "https://github.com/hgrecco/pint", 1, "maths-units", [P("pint")], "BSD-3-Clause", C, "permissive (registry metadata)", [], {}),
 ("lean4", "Lean 4", "Lean FRO", "https://github.com/leanprover/lean4", 3, "maths-proof", ["lean4__code"], "Apache-2.0", C, "permissive (fetched text)", [], {}),
 # documents
 ("pypi-docling", "Docling", "docling-project", "https://github.com/docling-project/docling", 1, "documents", [P("docling")], "MIT", C, "permissive (registry metadata); downloads models with their own licences (see docling-models, docling-layout-heron)", [], {}),
 ("pypi-paddleocr", "PaddleOCR", "PaddlePaddle", "https://github.com/PaddlePaddle/PaddleOCR", 1, "documents", [P("paddleocr")], "Apache-2.0", C, "permissive (registry metadata); depends on PaddlePaddle framework (not inventoried)", [], {}),
 ("pypi-python-doctr", "docTR", "Mindee", "https://github.com/mindee/doctr", 1, "documents", [P("python-doctr")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("pypi-rapidocr", "RapidOCR", "RapidAI", "https://github.com/RapidAI/RapidOCR", 1, "documents", [P("rapidocr")], "Apache-2.0", C, "permissive (registry metadata); ships converted PaddleOCR models", [], {}),
 ("pypi-mineru", "MinerU", "OpenDataLab", "https://github.com/opendatalab/MinerU", 1, "documents", [P("mineru"), "mineru-src__code"], "MinerU Open Source License (Apache-2.0 plus additional terms; fetched text)", L, "Apache-2.0 plus: separate commercial licence above 100M MAU or US$20M monthly revenue, and an online-service attribution obligation; rights terminate automatically on breach", ["pypi-docling", "pypi-paddleocr"], {"revenue_or_user_limits": "restricted", "attribution": "restricted"}),
 # knowledge
 ("qdrant", "Qdrant (server)", "Qdrant", "https://github.com/qdrant/qdrant", 1, "knowledge-vector", ["qdrant__code"], "Apache-2.0", C, "permissive (fetched text)", [], {}),
 ("pypi-qdrant-client", "qdrant-client", "Qdrant", "https://github.com/qdrant/qdrant-client", 1, "knowledge-vector", [P("qdrant-client")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("milvus", "Milvus (server)", "Zilliz / LF AI", "https://github.com/milvus-io/milvus", 2, "knowledge-vector", ["milvus__code"], "Apache-2.0", C, "permissive (fetched text)", [], {}),
 ("pypi-pymilvus", "pymilvus", "Milvus", "https://github.com/milvus-io/pymilvus", 2, "knowledge-vector", [P("pymilvus")], "Apache-2.0 (classifier)", C, "permissive (registry classifier)", [], {}),
 ("pgvector", "pgvector (PostgreSQL extension)", "pgvector", "https://github.com/pgvector/pgvector", 1, "knowledge-vector", ["pgvector-ext__code"], "PostgreSQL License", C, "permissive (fetched text)", [], {}),
 ("pypi-pgvector", "pgvector-python", "pgvector", "https://github.com/pgvector/pgvector-python", 1, "knowledge-vector", [P("pgvector")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("apache-age", "Apache AGE", "Apache Software Foundation", "https://github.com/apache/age", 2, "knowledge-graph", ["apache-age__code"], "Apache-2.0", C, "permissive (fetched text)", [], {}),
 ("pypi-graphiti-core", "Graphiti", "Zep", "https://github.com/getzep/graphiti", 2, "knowledge-graph", [P("graphiti-core")], "Apache-2.0", C, "permissive (registry metadata); needs a graph database with its own licence", [], {}),
 ("pypi-graphrag", "GraphRAG", "Microsoft", "https://github.com/microsoft/graphrag", 2, "knowledge-graph", [P("graphrag")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-sentence-transformers", "sentence-transformers", "Hugging Face", "https://github.com/huggingface/sentence-transformers", 1, "knowledge-retrieval", [P("sentence-transformers")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 # agents
 ("pypi-openhands-ai", "OpenHands", "All Hands AI", "https://github.com/All-Hands-AI/OpenHands", 2, "agents", [P("openhands-ai")], "MIT (registry)", C, "PyPI metadata only; repository may hold separately licensed directories — read before use", [], {}),
 ("pypi-browser-use", "Browser Use", "browser-use", "https://github.com/browser-use/browser-use", 2, "agents", [P("browser-use")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-langgraph", "LangGraph", "LangChain", "https://github.com/langchain-ai/langgraph", 2, "agents", [P("langgraph")], "MIT", C, "permissive (registry metadata); the hosted platform is a separate commercial service", [], {}),
 ("pypi-smolagents", "smolagents", "Hugging Face", "https://github.com/huggingface/smolagents", 2, "agents", [P("smolagents"), "smolagents-src__code"], "Apache-2.0 (fetched text)", C, "permissive (fetched text)", [], {}),
 ("pypi-dspy", "DSPy", "Stanford NLP", "https://github.com/stanfordnlp/dspy", 2, "agents", [P("dspy"), "dspy-src__code"], "MIT (fetched text)", C, "permissive (fetched text)", [], {}),
 ("pypi-crewai", "CrewAI", "crewAI Inc.", "https://github.com/crewAIInc/crewAI", 2, "agents", [P("crewai"), "crewai-src__code"], "MIT (fetched text)", C, "permissive (fetched text)", [], {}),
 ("pypi-pydantic-ai", "Pydantic AI", "Pydantic", "https://github.com/pydantic/pydantic-ai", 2, "agents", [P("pydantic-ai")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("deerflow", "DeerFlow", "ByteDance", "https://github.com/bytedance/deer-flow", 2, "agents", ["deerflow__code"], "MIT", C, "permissive (fetched text)", [], {}),
 ("pypi-crawl4ai", "Crawl4AI", "unclecode", "https://github.com/unclecode/crawl4ai", 2, "agents-web", [P("crawl4ai")], "Apache-2.0", C, "permissive (registry metadata); the README has historically asked for attribution — read before use", [], {}),
 ("pypi-mcp", "Model Context Protocol SDK", "MCP project", "https://github.com/modelcontextprotocol/python-sdk", 2, "agents", [P("mcp")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-langfuse", "Langfuse SDK", "Langfuse", "https://github.com/langfuse/langfuse", 2, "observability", [P("langfuse")], "MIT (SDK)", C, "SDK only; the self-hosted server has enterprise directories under another licence — not assessed", [], {}),
 # learning
 ("pypi-unsloth", "Unsloth", "Unsloth AI", "https://github.com/unslothai/unsloth", 2, "learning", [P("unsloth")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("pypi-axolotl", "Axolotl", "axolotl-ai-cloud", "https://github.com/axolotl-ai-cloud/axolotl", 2, "learning", [P("axolotl"), "axolotl-src__code"], "Apache-2.0 (fetched text)", C, "permissive (fetched text)", [], {}),
 ("pypi-trl", "TRL", "Hugging Face", "https://github.com/huggingface/trl", 2, "learning", [P("trl")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("pypi-peft", "PEFT", "Hugging Face", "https://github.com/huggingface/peft", 2, "learning", [P("peft")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("pypi-nemo-toolkit", "NeMo", "NVIDIA", "https://github.com/NVIDIA/NeMo", 2, "learning", [P("nemo-toolkit")], "Apache-2.0 (classifier)", C, "permissive (registry classifier); NVIDIA checkpoints carry their own licences", [], {}),
 ("pypi-deepspeed", "DeepSpeed", "Microsoft", "https://github.com/deepspeedai/DeepSpeed", 2, "learning", [P("deepspeed")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("pypi-torch", "PyTorch", "PyTorch Foundation", "https://github.com/pytorch/pytorch", 2, "learning", [P("torch")], "Apache-2.0 AND BSD-3-Clause AND MIT and others (registry expression)", C, "permissive compound expression; CUDA wheels pull NVIDIA runtime libraries under the NVIDIA EULA (redistribution terms to check)", [], {}),
 ("pypi-transformers", "Transformers", "Hugging Face", "https://github.com/huggingface/transformers", 2, "learning", [P("transformers")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 # infrastructure
 ("pypi-vllm", "vLLM", "vLLM project", "https://github.com/vllm-project/vllm", 2, "infrastructure-serving", [P("vllm")], "Apache-2.0", C, "permissive (registry metadata); Linux/CUDA, not Windows-native", [], {}),
 ("pypi-sglang", "SGLang", "SGLang project", "https://github.com/sgl-project/sglang", 2, "infrastructure-serving", [P("sglang")], "Apache-2.0 (classifier)", C, "permissive (registry classifier)", [], {}),
 ("pypi-tensorrt-llm", "TensorRT-LLM", "NVIDIA", "https://github.com/NVIDIA/TensorRT-LLM", 2, "infrastructure-serving", [P("tensorrt-llm")], "NVIDIA Software License Agreement, Apache-2.0 and others (registry)", L, "includes components under the NVIDIA Software License Agreement: proprietary terms not read", ["pypi-vllm", "pypi-sglang"], None),
 ("llama.cpp", "llama.cpp / ggml", "ggml-org", "https://github.com/ggml-org/llama.cpp", 1, "infrastructure-serving", ["llama.cpp__code"], "MIT", C, "permissive (fetched text); Ollama already embeds it", [], {}),
 ("pypi-llama-cpp-python", "llama-cpp-python", "abetlen", "https://github.com/abetlen/llama-cpp-python", 2, "infrastructure-serving", [P("llama-cpp-python")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-ray", "Ray", "Anyscale", "https://github.com/ray-project/ray", 2, "infrastructure-distributed", [P("ray")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 ("pypi-triton", "Triton (compiler)", "OpenAI / Triton", "https://github.com/triton-lang/triton", 2, "infrastructure-kernels", [P("triton")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-onnxruntime", "ONNX Runtime", "Microsoft", "https://github.com/microsoft/onnxruntime", 1, "infrastructure-serving", [P("onnxruntime")], "MIT", C, "permissive (registry metadata); runs on Windows CPU", [], {}),
 ("pypi-flash-attn", "FlashAttention", "Dao-AILab", "https://github.com/Dao-AILab/flash-attention", 2, "infrastructure-kernels", [P("flash-attn")], "BSD (classifier)", C, "permissive (registry classifier)", [], {}),
 ("pypi-bitsandbytes", "bitsandbytes", "bitsandbytes-foundation", "https://github.com/bitsandbytes-foundation/bitsandbytes", 2, "infrastructure-quantisation", [P("bitsandbytes")], "MIT", C, "permissive (registry metadata)", [], {}),
 ("pypi-accelerate", "Accelerate", "Hugging Face", "https://github.com/huggingface/accelerate", 2, "infrastructure-distributed", [P("accelerate")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
 # creative / robotics (later)
 ("blender", "Blender", "Blender Foundation", "https://github.com/blender/blender", 3, "multimedia-3d", ["blender__code"], "GPL (fetched COPYING)", L, "GPL: scripting it as a separate application versus bundling it are different cases; review required", [], {"source_disclosure": "restricted"}),
 ("ros2", "ROS 2 (core: rclcpp)", "Open Robotics", "https://github.com/ros2", 3, "robotics", ["ros2-rclcpp__code"], "Apache-2.0 (rclcpp only; each ROS 2 package has its own licence)", C, "core client library is Apache-2.0 (fetched text); distribution-wide licence mix not inventoried", [], {}),
 ("pypi-lerobot", "LeRobot", "Hugging Face", "https://github.com/huggingface/lerobot", 3, "robotics", [P("lerobot")], "Apache-2.0", C, "permissive (registry metadata); datasets and policies carry their own licences", [], {}),
 ("isaaclab", "Isaac Lab", "NVIDIA / Isaac Lab developers", "https://github.com/isaac-sim/IsaacLab", 3, "robotics", ["isaaclab__code"], "BSD-3-Clause (fetched text)", L, "BSD-3 itself, but it runs on NVIDIA Isaac Sim, whose licence was not read", [], None),
 ("pypi-newton-physics", "Newton", "Newton physics project", "https://github.com/newton-physics/newton", 3, "robotics", [P("newton-physics")], "Apache-2.0", C, "permissive (registry metadata)", [], {}),
]
UNK = {k: "unknown" for k in ["saas", "api_commercialisation", "model_as_a_service", "eu_pt_fr_territory", "revenue_or_user_limits", "redistribution", "fine_tuning", "derivatives", "outputs", "attribution", "source_disclosure"]}
def checks(extra):
    if extra is None: return dict(UNK)
    b = dict(saas="ok", api_commercialisation="ok", model_as_a_service="n/a", eu_pt_fr_territory="ok", revenue_or_user_limits="ok", redistribution="condition", fine_tuning="n/a", derivatives="condition", outputs="ok", attribution="condition", source_disclosure="n/a")
    b.update(extra); return b
added, skipped = 0, []
for (cid, name, org, url, tier, dom, ev, decl, state, why, alts, extra) in rows:
    if cid in ids: skipped.append(cid); continue
    ev = [e for e in ev if e in prov]
    has_text = any(prov[e].get("sha256") for e in ev)
    grade = "fetched_text" if has_text else ("registry_metadata" if ev else "unverified")
    ver = next((prov[e].get("latest_version") for e in ev if prov[e].get("latest_version")), None)
    cond = ["transitive dependencies and bundled binaries not inventoried: build an SBOM when it is installed in the Learning Lab",
            "Windows/Python 3.12 availability not checked"]
    if state != C: cond.insert(0, "not usable commercially until the state changes by documented review")
    if not has_text and state == C: cond.insert(0, "licence from registry metadata only: read the shipped licence file at install time")
    cat["technologies"].append({"id": cid, "name": name, "organization": org, "kind": "library" if cid.startswith("pypi-") else "application",
        "tier": tier, "domains": [dom], "official_source": url,
        "version": {"value": ("latest on PyPI %s" % ver) if ver else "default branch at retrieval (see provenance)", "grade": "registry_metadata" if ev else "unverified", "source": "PyPI JSON API / raw.githubusercontent.com"},
        "licenses": {"code": {"declared": decl, "grade": grade, "evidence": ev}, "weights": "n/a", "datasets": "n/a"},
        "commercial": {"state": state, "conditions": cond, "rationale": why, "checks": checks(extra)},
        "approval": {"document": None, "approved_by": None, "date": None},
        "integration": {"state": "DISCOVERY" if tier == 3 else "CANDIDATE", "in_production": False, "scope": None, "evidence": None, "where": None},
        "hardware": {"summary": "not assessed", "grade": "n/a"}, "alternatives": alts, "notes": ""})
    added += 1
cat["technologies"].sort(key=lambda t: (t.get("tier", 9), t["id"]))
CAT.write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n")
print("added", added, "skipped (already catalogued)", skipped)
