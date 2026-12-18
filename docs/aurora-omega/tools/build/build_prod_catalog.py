import json
from pathlib import Path
O = Path(__file__).resolve().parents[2]

POLICY = """Regra que prevalece sobre todos os programas: **nenhuma tecnologia entra em produção sem aprovação documental da respetiva licença.**

- **Licenças preferidas.** MIT, Apache-2.0, BSD, PostgreSQL e ISC (e equivalentes permissivas: PSF-2.0, Zlib, 0BSD, CC0, BSL-1.0, MIT-CMU).
- **Avaliação caso a caso.** LGPL, GPL, AGPL, licenças comunitárias e licenças específicas de modelos ficam em `LEGAL_REVIEW_REQUIRED` até avaliação. O pressuposto é o caso mais estrito: **distribuição on-premises** (instalação em máquinas do cliente), não só SaaS.
- **Bloqueadas por defeito.** Licenças não comerciais, académicas ou só de investigação; restrições territoriais incompatíveis com Portugal, França ou a UE; e restrições incompatíveis com SaaS, com a comercialização de APIs ou com o modelo de negócio.
- **Na dúvida, bloqueia.** Qualquer dúvida jurídica mantém a integração comercial bloqueada até revisão especializada.
- **Pré-triagem técnica.** Esta classificação é uma triagem feita pelo executor e **não é parecer jurídico**. O campo `approval` é preenchido só pelo titular, com o documento de aprovação.
- **Propriedade intelectual.** Nenhum código proprietário da Aurora ou da ConstruPilot é publicado para cumprir uma licença sem autorização expressa. Onde isso pudesse ser exigido, o estado é `LEGAL_REVIEW_REQUIRED` ou `BLOCKED`.

Graus de evidência:
- `shipped_text`: texto incluído no pacote instalado.
- `fetched_text`: texto obtido da fonte oficial, com sha256 em `licenses/provenance.json`.
- `registry_metadata`: declaração SPDX no registo (PyPI ou NuGet).
- `card_metadata`: declaração no model card, numa revisão fixada.
- `search_result`: resultado de pesquisa, não suficiente para aprovar.
- `unverified`: não verificado."""

CATALOG = """Catálogo versionado de tecnologias. Fonte única: `catalog/technologies.json`.

Estados de integração:
- `DISCOVERY`: identificada.
- `CANDIDATE`: potencialmente adequada.
- `EXPERIMENTAL`: em testes.
- `VALIDATED`: avaliada com evidências.
- `APPROVED`: aprovada para um uso específico.
- `PRODUCTION`: integrada e monitorizada.
- `REJECTED`: inadequada.

**Nesta fase nenhuma tecnologia nova passa de `CANDIDATE`**, porque não foram autorizados testes. Os requisitos de hardware são declarados pelos fornecedores, salvo indicação `measured`."""

APACHE_MODEL_CHECKS = {"saas": "ok", "api_commercialisation": "ok", "model_as_a_service": "ok", "eu_pt_fr_territory": "ok",
                       "revenue_or_user_limits": "ok", "redistribution": "condition", "fine_tuning": "ok", "derivatives": "condition",
                       "outputs": "ok", "attribution": "condition", "source_disclosure": "n/a"}
PERM_CODE_CHECKS = {"saas": "ok", "api_commercialisation": "ok", "eu_pt_fr_territory": "ok", "revenue_or_user_limits": "ok",
                    "redistribution": "condition", "derivatives": "ok", "attribution": "condition", "source_disclosure": "n/a"}
NOAPP = {"document": None, "approved_by": None, "date": None}


def code(declared, grade, ev, **kw): return dict(declared=declared, grade=grade, evidence=ev, **kw)


def model(cid, name, org, repo, declared, ev_w, size, scope, alias, extra_ev=(), notes="", alts=()):
    lic_w = code(declared, "fetched_text" if any("weights" in e for e in ev_w) and declared != "MIT" and "LICENSE" in notes else "card_metadata", list(ev_w))
    return {"id": cid, "name": name, "organization": org, "kind": "model", "tier": 0, "domains": [1],
            "official_source": "https://huggingface.co/" + repo,
            "version": {"value": "HF revision in provenance.json; served via Ollama (%s)" % alias, "grade": "card_metadata", "source": "HF API + models/manifest.json"},
            "licenses": {"code": "n/a", "weights": lic_w,
                         "datasets": {"declared": "training data not distributed; provenance not assessed", "grade": "unverified", "evidence": []}},
            "commercial": {"state": "COMMERCIAL_CONDITIONAL",
                           "conditions": ["keep the %s licence text and any NOTICE with every distribution" % declared,
                                          "training-data provenance not assessed (copyright/EU AI Act transparency): open legal item",
                                          "quantised Ollama build is a derivative: record the Ollama tag and digest"],
                           "rationale": "weights under %s per the official model card at a pinned revision" % declared,
                           "checks": dict(APACHE_MODEL_CHECKS)},
            "approval": dict(NOAPP),
            "integration": {"state": "PRODUCTION" if scope == "core" else "EXPERIMENTAL", "in_production": scope == "core", "scope": scope,
                            "evidence": "installed on the Acer (models/manifest.json); real-inference quality not validated in Project Absolute" if scope == "core" else None,
                            "where": alias},
            "hardware": {"summary": "Ollama blob %.2f GB on disk; VRAM not measured" % (size / 1e9), "grade": "measured(disk only)"},
            "alternatives": list(alts), "notes": notes}


techs = []
def lib(cid, name, org, src, ver, declared, grade, ev, scope, files=None, state="COMMERCIAL_APPROVED", rationale="permissive", conditions=None, notes="", kind="library", domains=("dependency",)):
    t = {"id": cid, "name": name, "organization": org, "kind": kind, "tier": 0, "domains": list(domains), "official_source": src,
         "version": {"value": ver, "grade": grade if grade != "fetched_text" else "registry_metadata", "source": "manifest"},
         "licenses": {"code": code(declared, grade, ev, **({"files": files} if files else {})), "weights": "n/a", "datasets": "n/a"},
         "commercial": {"state": state, "rationale": rationale, "checks": dict(PERM_CODE_CHECKS), **({"conditions": conditions} if conditions else {})},
         "approval": dict(NOAPP),
         "integration": {"state": "PRODUCTION" if scope == "core" else "EXPERIMENTAL", "in_production": scope == "core", "scope": scope,
                         "evidence": "current installation" if scope == "core" else None, "where": "installation"},
         "notes": notes}
    techs.append(t)

lib("acadsharp", "ACadSharp", "DomCR (Albert Domenech)", "https://github.com/DomCR/ACadSharp", "3.8.35", "MIT", "fetched_text",
    ["acadsharp__code", "acadsharp__code-text"], "optional", notes="DWG/DXF reader used by engines/dwg; text fetched at the commit named in the nuspec")
lib("geometrygymifc", "GeometryGymIFC_Core", "Geometry Gym Pty Ltd", "https://github.com/GeometryGym/GeometryGymIFC", "26.9.23", "MIT", "registry_metadata",
    ["geometrygymifc__code"], "optional", state="COMMERCIAL_CONDITIONAL",
    rationale="MIT declared in the nuspec; the repository has no LICENSE file at the published commit 7fd30e21",
    conditions=["obtain the copyright notice for the attribution file (nuspec copyright: 'Copyright (c) 2016 Geometry Gym Pty Ltd')"],
    notes="IFC reader used by engines/ifc")
lib("system-memory", "System.Memory", "Microsoft", "https://www.nuget.org/packages/System.Memory/4.6.3", "4.6.3", "MIT", "registry_metadata", ["system-memory__code"], "optional",
    state="COMMERCIAL_CONDITIONAL", rationale="MIT declared in the nuspec", conditions=["include the .NET MIT notice"])
lib("system-text-encoding-codepages", "System.Text.Encoding.CodePages", "Microsoft", "https://www.nuget.org/packages/System.Text.Encoding.CodePages/9.0.6", "9.0.6", "MIT",
    "registry_metadata", ["system-text-encoding-codepages__code"], "optional", state="COMMERCIAL_CONDITIONAL", rationale="MIT declared in the nuspec", conditions=["include the .NET MIT notice"])
lib("dotnet-runtime", ".NET runtime and SDK", "Microsoft / .NET Foundation", "https://github.com/dotnet/runtime", "10.x (build on the Acer not recorded)", "MIT", "fetched_text",
    ["dotnet-runtime__code-text"], "optional", kind="framework", notes="runtime third-party notices (THIRD-PARTY-NOTICES.TXT) not yet collected")
lib("cpython", "CPython", "Python Software Foundation", "https://github.com/python/cpython", "3.12.x", "PSF-2.0", "fetched_text", ["cpython__code-text"], "core", kind="framework")
lib("ollama", "Ollama", "Ollama", "https://github.com/ollama/ollama", "not recorded in the repository", "MIT", "fetched_text", ["ollama__code-text"], "core", kind="application",
    notes="model server on loopback. Bundles llama.cpp/ggml (MIT); bundled third-party notices not collected")
lib("tesseract", "Tesseract OCR", "tesseract-ocr", "https://github.com/tesseract-ocr/tesseract", "not recorded in the repository", "Apache-2.0", "fetched_text",
    ["tesseract__code-text"], "optional", kind="application", domains=(7,))
lib("tessdata", "Tesseract trained data (eng, por)", "tesseract-ocr", "https://github.com/tesseract-ocr/tessdata", "not recorded in the repository", "Apache-2.0", "fetched_text",
    ["tessdata__data-text", "tessdata-fast__data-text"], "optional", kind="data", domains=(7,), notes="which tessdata variant (tessdata/_fast/_best) is installed on the Acer is not recorded")
lib("cloudflared", "cloudflared", "Cloudflare", "https://github.com/cloudflare/cloudflared", "not recorded in the repository", "Apache-2.0", "fetched_text", ["cloudflared__code-text"], "optional",
    kind="application", notes="client only; the Cloudflare SERVICE has its own terms (out of scope of a code licence)")
lib("wasm-language-runtimes", "python.wasm (WASI)", "VMware Labs", "https://github.com/vmware-labs/webassembly-language-runtimes", "3.12.0+20231211-040d5a6", "Apache-2.0",
    "fetched_text", ["wasm-language-runtimes__code-text"], "optional", kind="framework", notes="also carries CPython (PSF-2.0); sandbox for rc575 lab")

techs += [
 model("bge-m3", "BGE-M3 (aurora-embed-m3)", "BAAI", "BAAI/bge-m3", "MIT", ["bge-m3__weights", "bge-m3__code-text"], 1157672605, "core", "bge-m3:latest",
       notes="FINDING: config/licenses/bge-m3.txt (the file Ollama ships) is an UNFILLED MIT template ('[year] [fullname]'); upstream text 'Copyright (c) 2022 staoxiao' stored"),
 model("granite-3.3-2b-instruct", "Granite 3.3 2B Instruct (aurora-fast)", "IBM", "ibm-granite/granite-3.3-2b-instruct", "Apache-2.0", ["granite-3.3-2b-instruct__weights", "spdx-Apache-2.0__canonical"], 1545321637, "core", "granite3.3:2b",
       notes="HF repo ships no LICENSE file; card declares apache-2.0; config/licenses/granite3.3_2b.txt equals Apache-2.0 (whitespace only)"),
 model("qwen3-4b-instruct-2507", "Qwen3-4B-Instruct-2507 (aurora-pro)", "Alibaba Qwen", "Qwen/Qwen3-4B-Instruct-2507", "Apache-2.0", ["qwen3-4b-instruct-2507__weights"], 2497293803, "core", "qwen3:4b-instruct-2507-q4_K_M",
       notes="LICENSE fetched from the HF repo at the pinned revision"),
 model("qwen3-vl-4b-instruct", "Qwen3-VL-4B-Instruct (aurora-vision)", "Alibaba Qwen", "Qwen/Qwen3-VL-4B-Instruct", "Apache-2.0", ["qwen3-vl-4b-instruct__weights", "spdx-Apache-2.0__canonical"], 3337225651, "optional", "qwen3-vl:4b-instruct-q4_K_M",
       notes="HF repo ships no LICENSE file; card declares apache-2.0"),
 model("granite-3.3-8b-instruct", "Granite 3.3 8B Instruct", "IBM", "ibm-granite/granite-3.3-8b-instruct", "Apache-2.0", ["granite-3.3-8b-instruct__weights", "spdx-Apache-2.0__canonical"], 4942891653, "optional", "granite3.3:8b (unused by aliases)"),
 model("mistral-7b-instruct-v0.3", "Mistral 7B Instruct v0.3", "Mistral AI", "mistralai/Mistral-7B-Instruct-v0.3", "Apache-2.0", ["mistral-7b-instruct-v0.3__weights", "spdx-Apache-2.0__canonical"], 4372824384, "optional", "mistral:7b (unused by aliases)",
       notes="ASSUMPTION: Ollama tag mistral:7b corresponds to v0.3 (Ollama library page not checked); config/licenses/mistral_7b.txt is Apache-2.0"),
 model("qwen2.5-coder-7b-instruct", "Qwen2.5-Coder-7B-Instruct", "Alibaba Qwen", "Qwen/Qwen2.5-Coder-7B-Instruct", "Apache-2.0", ["qwen2.5-coder-7b-instruct__weights"], 4683087561, "optional", "qwen2.5-coder:7b (lab)"),
 model("qwen2.5-7b-instruct", "Qwen2.5-7B-Instruct", "Alibaba Qwen", "Qwen/Qwen2.5-7B-Instruct", "Apache-2.0", ["qwen2.5-7b-instruct__weights"], 4683087332, "optional", "qwen2.5:7b (unused by aliases)",
       notes="other Qwen2.5 sizes (3B, 72B) use a DIFFERENT Qwen licence: licences are per variant"),
 model("qwen3-4b", "Qwen3-4B", "Alibaba Qwen", "Qwen/Qwen3-4B", "Apache-2.0", ["qwen3-4b__weights"], 2497293931, "optional", "qwen3:4b (unused by aliases)"),
]
for t in techs:
    if t["kind"] == "model": t["licenses"]["weights"]["grade"] = "fetched_text" if any(e.endswith("__weights") for e in t["licenses"]["weights"]["evidence"]) and (O / "licenses/texts" / (t["id"] + "__weights.txt")).exists() else "card_metadata"

cat = {"schema_version": 1, "updated": "2026-12-04", "policy_text_pt": POLICY, "catalog_text_pt": CATALOG, "technologies": techs}
(O / "catalog/technologies.json").write_text(json.dumps(cat, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
print(len(techs))
