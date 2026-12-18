"""Builds SIZING_P3.md from candidates_p3.raw.json (HF API metadata at pinned revisions, collected 2026-12-04 with no
weight download) using aurora_unified/model_sizing.py. Run from the repo root: python docs/construction-360/models/make_sizing_p3.py"""
import json, sys
from pathlib import Path
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parents[2] / "aurora_unified"))
import model_sizing as ms

d = json.loads((HERE / "candidates_p3.raw.json").read_text())
def role(m, v):
    r = []
    if "OCR" in m: return ["document OCR (plans, datasheets)"]
    r.append("text reasoning")
    if v.get("vision"): r.append("vision (image input)")
    if "Coder" in m: r.append("coding")
    return r
L = ["# Candidatos a modelos self-hosted (Fase III): licenças, versões e dimensionamento de VRAM", "",
     "**Estimativas calculadas**, não medições. Fonte: API do Hugging Face com revisão fixada (sha). Os pesos são os bytes dos ficheiros `*.safetensors` da raiz.",
     "**Não foi descarregado nenhum peso, não foi usada nenhuma GPU e nenhum modelo foi avaliado nesta tabela.**",
     "A KV cache (bf16) foi calculada a partir de `config.json`. Fica **excluído**: ativações, espaço de trabalho do runtime, fragmentação e overheads de paralelismo.",
     "Por isso, \"cabe\" não é afirmado. Mostra-se a folga máxima. Capacidades de raciocínio, ferramentas e código = alegação do editor, **não avaliada aqui**.", "",
     "**Seleção dos 15:**",
     "1. Listagem da API do HF, os 60 mais descarregados por combinação licença (apache-2.0 / mit) × tarefa (text-generation / image-text-to-text), em `collect/listing_2026-12-04.json`.",
     "2. Só editores originais, por lista explícita de organizações em `fetch_meta.py`. Excluídos derivados de terceiros e quantizações (GGUF, AWQ, GPTQ, FP8, ...). As variantes NVFP4 da listagem (por exemplo `nvidia/Qwen3.6-35B-A3B-NVFP4` e `nvidia/Gemma-4-26B-A4B-NVFP4`, em `collect/listing_2026-12-04.json`) foram excluídas **à mão** pelo executor, não por um filtro, e **não foram avaliadas** (licença, revisão e qualidade). Por isso, em 24/48 GB não aparece nenhum candidato de visão ou de código em bf16; essas variantes ficam por avaliar.",
     "3. Escolha manual pelo executor: as versões mais recentes de cada família em vários escalões de tamanho, mais 2 modelos de OCR para documentos. **Não é uma seleção exaustiva nem uma classificação de qualidade.**",
     "Scripts: `collect/fetch_meta.py` (metadados e configuração) e `collect/licence_files.py` (licença completa, sha256 bruto e normalizado, marcador do texto-padrão: Apache \"END OF TERMS AND CONDITIONS\" e MIT \"THE SOFTWARE IS PROVIDED AS IS\"). Os textos com o mesmo hash normalizado são iguais.", "",
     "| Modelo | Revisão | Licença (ficheiro completo lido na revisão) | Parâmetros (safetensors) | Pesos publicados (GB) | KV 32k / 128k, 1 sequência (GB) | Papel provável |", "|---|---|---|---|---|---|---|"]
plans = {}
for m, v in d.items():
    model = {"id": m, "weights_bytes": v["weights_bytes"], "attention": v["attention"]}
    p32, p128 = ms.plan(model, 32768), ms.plan(model, 131072)
    plans[m] = p128
    lc = v.get("licence_check") or {}
    lic = ("%s; ficheiro completo sha256 `%s…` (normalizado `%s…`), texto-padrão %s" % (v["license_tag"], lc["sha256"][:10], lc["sha256_normalised_eol"][:10], "confirmado pelo marcador final" if lc["standard_marker_present"] else "**marcador ausente**")
           if lc.get("file") else "%s (só etiqueta: **sem ficheiro LICENSE na revisão**, verificar antes de aprovar)" % v["license_tag"])
    kv = "não estimada (atenção comprimida/esparsa ou específica: fórmula padrão não aplicável)" if p32["kv_gb"] is None else "%s / %s%s" % (p32["kv_gb"], p128["kv_gb"], (" + estado constante de " + "; ".join(p32["kv_not_estimated"])) if p32["kv_not_estimated"] else "")
    L.append("| `%s` | `%s` | %s | %.1f B | %s | %s | %s |" % (m, v["sha"][:12], lic, v["params_total"] / 1e9, p32["weights_gb"], kv, ", ".join(role(m, v))))
L += ["", "## Só pesos: folga por perfil de VRAM (GB por GPU × n.º de GPUs)", "",
      "Mostra a capacidade total menos os pesos publicados. Negativo = os pesos não cabem, nem antes de KV e runtime. Multi-GPU assume divisão perfeita (tensor ou pipeline parallel), o que é otimista.", "",
      "| Modelo | " + " | ".join("%d×%d" % (p, n) for p in ms.PROFILES_GB for n in (1, 2, 4, 8)) + " |", "|---|" + "---|" * (len(ms.PROFILES_GB) * 4)]
for m, p in plans.items():
    cells = []
    for r in p["rows"]:
        h = float(r["capacity_gb"]) - float(p["weights_gb"])
        cells.append(("%.0f" % h) if h >= 0 else "✗")
    L.append("| `%s` | %s |" % (m, " | ".join(cells)))
L += ["", "## Leitura (só pesos: os pesos cabem **antes** de KV e runtime; não é uma afirmação de que o modelo corre)",
      "- **24 GB:** os pesos cabem para os 2 modelos de OCR (6,7 GB) e para o `gpt-oss-20b` (13,76 GB publicados; os `safetensors` têm partes em U8 empacotado). Os 27–35 B em bf16 precisam de uma versão quantizada, que é outro artefacto, com outra licença e revisão a verificar e qualidade não avaliada.",
      "- **48 GB:** os pesos cabem para o `gpt-oss-20b`. Os 27–31 B em bf16 (51–63 GB) não cabem.",
      "- **96 GB:** os pesos cabem para o Qwen3.6/3.8-27B, o Qwen3.6-35B-A3B, o Qwen3-Coder-30B, o Gemma 4 (31B e 26B-A4B) e o `gpt-oss-120b` (65 GB).",
      "- **141 GB:** mais folga para contexto longo e várias sequências. Os pesos do DeepSeek-V4-Flash (160 GB) só cabem a partir de 2 GPUs.",
      "- **288 GB / multi-GPU:** os pesos cabem para o GLM-5.3-Flash (328 GB) a partir de 2×288 ou 4×96; para o DeepSeek-V4.1-Flash (510 GB) a partir de 4×141 ou 2×288; para o V4-Pro (865 GB) a partir de 8×141 ou 4×288; para o GLM-5.2 (1,5 TB em bf16) só em 8×288 (ou multi-nó).",
      "- **Nenhuma GPU foi contratada.** A escolha final exige: aprovação de licença por item, avaliação no benchmark de construção (`docs/construction-360/model_eval/cases.v2.json`) e autorização de custos.",
      "- **Runtimes de serving** (por exemplo vLLM, SGLang, TensorRT-LLM, llama.cpp) são **novos itens de licença**: não foram avaliados nem aprovados, e cada um entra no manifesto antes de ser usado.",
      "- **Camadas de atenção linear (Qwen3.6 e Qwen3.8):** o `need_gb` destes modelos inclui só a KV das camadas de atenção completa. O estado por sequência das camadas lineares **não foi estimado** e acresce a esse valor.",
      "", "Gerado por `make_sizing_p3.py`, sem rede, a partir de `candidates_p3.raw.json`.",
      "", "**Reprodutibilidade de `candidates_p3.raw.json`:** a listagem e os metadados vêm de `collect/listing_2026-12-04.json` e `collect/fetch_meta.py`, e os textos de licença de `collect/licence_files.py`. Três passos foram executados **em linha** (não estão num script versionado): a soma dos bytes dos ficheiros `.safetensors` da raiz de cada repositório (`weights_bytes`), a derivação do `attention` a partir do `config.json` (`layer_types`, `num_key_value_heads`, `head_dim`, `sliding_window`) e a classificação `compressed` para as arquiteturas MLA/comprimidas. Os valores podem ser reverificados contra a API na revisão `sha` fixada."]
# ---- per-profile configurations (role -> largest candidate with non-negative headroom; size heuristic, NOT quality) ----
CTX, SEQ = 32768, 4
ROLES = {"text reasoning": lambda m, v: "OCR" not in m, "vision (image input)": lambda m, v: v.get("vision") and "OCR" not in m,
         "coding": lambda m, v: "Coder" in m, "document OCR": lambda m, v: "OCR" in m}
cfg = []
for prof in ms.PROFILES_GB:
    for n in (1, 2, 4, 8):
        row = {"profile_gb": prof, "gpus": n, "ctx": CTX, "sequences": SEQ, "roles": {}}
        for role, ok in ROLES.items():
            best = None
            for m, v in d.items():
                if not ok(m, v): continue
                p_ = ms.plan({"id": m, "weights_bytes": v["weights_bytes"], "attention": v["attention"]}, CTX, sequences=SEQ, gpus=(n,))
                r = [x for x in p_["rows"] if x["profile_gb"] == prof][0]
                usable = (r["headroom_gb"] is not None and float(r["headroom_gb"]) >= 0) or (r["headroom_gb"] is None and r["weights_fit_raw"])
                key = (r["headroom_gb"] is not None, v["params_total"])        # estimated KV first, then size
                if usable and (best is None or key > (best[2]["headroom_gb"] is not None, best[1]["params_total"])):
                    best = (m, v, r, p_)
            if best:
                m, v, r, p_ = best
                row["roles"][role] = {"candidate": m, "revision": v["sha"], "weights_gb": p_["weights_gb"], "kv_gb": p_["kv_gb"],
                                      "need_gb": r["need_gb"], "headroom_before_runtime_gb": r["headroom_gb"], "fits": r["fits"],
                                      "kv_note": ("KV not estimated (non-standard attention): weights only" if p_["kv_gb"] is None else
                                                  "need_gb omits the constant per-sequence state of %d linear-attention layers (not estimated)" % sum(g["layers"] for g in v["attention"]["groups"] if g["kind"] == "linear")
                                                  if any(g["kind"] == "linear" for g in v["attention"]["groups"]) else None)}
            else:
                row["roles"][role] = None
        big = None
        for m, v in d.items():
            if "OCR" in m: continue
            p_ = ms.plan({"id": m, "weights_bytes": v["weights_bytes"], "attention": v["attention"]}, CTX, sequences=SEQ, gpus=(n,))
            r = [x for x in p_["rows"] if x["profile_gb"] == prof][0]
            if p_["kv_gb"] is None and r["weights_fit_raw"] and (big is None or v["params_total"] > big[1]["params_total"]): big = (m, v, p_, r)
        row["largest_weights_only_text"] = None if not big else {"candidate": big[0], "revision": big[1]["sha"], "weights_gb": big[2]["weights_gb"],
            "weights_headroom_gb": "%.2f" % (float(big[3]["capacity_gb"]) - float(big[2]["weights_gb"])), "kv_note": "KV not estimated (non-standard attention)"}
        cfg.append(row)
(HERE / "CONFIGS_P3.json").write_text(json.dumps({"_doc": "Per-profile configurations computed by make_sizing_p3.py. ESTIMATES. Per role: the LARGEST candidate (by parameters) whose weights + KV (ctx %d, %d sequences, bf16) leave non-negative headroom before runtime overhead; for non-standard attention, weights only. Size heuristic, not a quality ranking; fits = not_claimed (no runtime overhead declared). Nothing was run on a GPU." % (CTX, SEQ), "configs": cfg}, indent=1, ensure_ascii=False), encoding="utf-8")
L += ["", "## Configurações por perfil (contexto %d, %d sequências; primeiro os candidatos com KV estimada e, entre eles, o maior com folga ≥ 0 antes de runtime; **heurística de tamanho e não de qualidade**)" % (CTX, SEQ), "",
      "| Perfil | Raciocínio (texto) | Visão | Código | OCR | Texto maior: só pesos, KV não estimada |", "|---|---|---|---|---|---|"]
for row in cfg:
    cell = lambda x: "—" if not x else "`%s` (precisa %s GB; folga %s)" % (x["candidate"].split("/")[1], x["need_gb"] or (x["weights_gb"] + "+KV?"), x["headroom_before_runtime_gb"] or "?")
    b = row["largest_weights_only_text"]
    L.append("| %d GB × %d | %s | %s |" % (row["profile_gb"], row["gpus"], " | ".join(cell(row["roles"][r]) for r in ROLES),
                                         "—" if not b else "`%s` (pesos %s GB; folga só de pesos %s)" % (b["candidate"].split("/")[1], b["weights_gb"], b["weights_headroom_gb"])))
L += ["", "Detalhe em `CONFIGS_P3.json`. `fits` = `not_claimed` em todas as linhas: nenhum overhead de runtime foi declarado, e o overhead depende do runtime e da configuração escolhidos."]
(HERE / "SIZING_P3.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("ok", len(plans))
