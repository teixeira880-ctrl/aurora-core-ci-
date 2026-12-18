"""Phase IV production inventory and THIRD_PARTY_NOTICES draft (DRAFT: approves nothing).
Inputs:
  * a Python environment with a CLEAN install of requirements.txt (argv[1]); every licence file is read from each
    distribution's own dist-info, so the notices match exactly what that install contains;
  * licence texts committed at ae894b0 (non-Python components and SPDX canonical texts), read with git show;
  * data/pydantic_core_2.50.5_crates.json (Cargo.lock of the PyPI sdist + crates.io licence field) and texts/.
Run from the repo root: python docs/construction-360/licences/make_inventory_p4.py <clean-env-python>"""
import hashlib, json, subprocess, sys
from collections import Counter
from pathlib import Path

HERE = Path(__file__).resolve().parent
REV, T = "ae894b0", "docs/aurora-omega/licenses/texts/"
DUMP = r'''
import importlib.metadata as m, json, sys
out = []
for d in sorted(m.distributions(), key=lambda d: d.metadata["Name"].lower()):
    md = d.metadata; files = []
    for f in d.files or []:
        s = str(f)
        if ".dist-info/" in s and any(k in s.upper() for k in ("LICEN", "COPYING", "NOTICE", "AUTHORS")):
            files.append({"path": s, "text": f.locate().read_bytes().decode("utf-8", "replace")})
    libs = sorted({str(f).split("/")[-1] for f in d.files or [] if ".libs/" in str(f) or str(f).endswith(".so") and "pdfium" in str(f)})
    out.append({"name": md["Name"], "version": d.version, "licence": md.get("License-Expression") or (md.get("License") or "").split("\n")[0][:80],
                "requires": d.requires or [], "licence_files": files, "bundled_native": libs})
json.dump({"python": sys.version.split()[0], "dists": out}, sys.stdout)
'''
env = json.loads(subprocess.run([sys.argv[1], "-I", "-c", DUMP], capture_output=True, check=True, text=True).stdout)
req = [l.split("==")[0].lower() for l in (HERE.parents[2] / "requirements.txt").read_text().splitlines() if "==" in l]
sha = lambda b: hashlib.sha256(b if isinstance(b, bytes) else b.encode()).hexdigest()
inv = {"_doc": "Clean install of requirements.txt (Python %s). direct = listed in requirements.txt; others are transitive. Licence = package metadata (License-Expression or License)." % env["python"],
       "dists": [{"name": d["name"], "version": d["version"], "direct": d["name"].lower().replace("_", "-") in [r.replace("_", "-") for r in req], "licence": d["licence"],
                  "licence_files": [{"path": f["path"], "sha256": sha(f["text"])} for f in d["licence_files"]], "bundled_native": d["bundled_native"]} for d in env["dists"]]}
(HERE / "data" / "inventory_p4.json").write_text(json.dumps(inv, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
crates = json.loads((HERE / "data" / "pydantic_core_2.50.5_crates.json").read_text())["crates"]

def git_text(f):
    return subprocess.run(["git", "show", "%s:%s%s" % (REV, T, f)], capture_output=True, check=True).stdout

NONPY = [("bge-m3 (BAAI), MIT: texto do repositório de código; a licença dos pesos só está provada pelo cartão", "bge-m3__code-text.txt"),
         ("CPython (PSF), PSF-2.0", "cpython__code-text.txt"),
         ("Granite 3.3 2B Instruct (IBM), Apache-2.0", "granite-3.3-2b-instruct__code-text.txt"),
         ("Ollama, MIT", "ollama__code-text.txt"),
         ("llama.cpp / ggml (incluído no Ollama), MIT", "llama.cpp__code.txt"),
         ("Qwen3-4B-Instruct-2507, Apache-2.0", "qwen3-4b-instruct-2507__weights.txt"),
         ("Tesseract OCR, Apache-2.0", "tesseract__code-text.txt"),
         ("tessdata, Apache-2.0", "tessdata__data-text.txt"),
         ("Texto canónico MPL-2.0 (certifi)", "spdx-MPL-2.0__canonical.txt"),
         ("Texto canónico Apache-2.0 (Granite, Qwen, Tesseract, tessdata, crates com opção Apache-2.0)", "spdx-Apache-2.0__canonical.txt")]
L = ["# THIRD_PARTY_NOTICES (RASCUNHO, NÃO APROVADO)", "",
     "Gerado por `make_inventory_p4.py`. **Nenhum componente fica aprovado por este ficheiro**: as aprovações são do proprietário, item a item, e o Commercial License Gate continua a recusar ativações comerciais sem `approval.document`.", "",
     "## Lacunas conhecidas (o rascunho continua incompleto)",
     "- **Qwen3-VL-4B-Instruct:** não há texto de licença versionado (prova só pelo cartão do modelo).",
     "- **Ollama:** só o MIT do Ollama e do llama.cpp/ggml. Os módulos Go incluídos no binário dependem da versão instalada, que o repositório não fixa. Para os listar é preciso o inventário do Acer, que exige autorização própria.",
     "- **pydantic_core:** as crates abaixo vêm do `Cargo.lock` (sobreaproximação: inclui crates de build e de outras plataformas). As linhas de copyright de cada crate não foram recolhidas; para as licenças MIT/BSD é preciso reproduzi-las.",
     "- **Bibliotecas nativas** dentro dos wheels (Pillow: `pillow.libs`; pypdfium2: `libpdfium.so`): os textos são os que os próprios wheels trazem (abaixo). A ausência de vulnerabilidades no PyPI **não cobre** estas bibliotecas nativas.", ""]
L += ["## Pacotes Python (instalação limpa de `requirements.txt`, Python %s)" % env["python"], "", "| Pacote | Versão | Direto | Licença (metadados) | Ficheiros de licença | Nativas incluídas |", "|---|---|---|---|---|---|"]
for d in inv["dists"]:
    L.append("| %s | %s | %s | %s | %d | %s |" % (d["name"], d["version"], "sim" if d["direct"] else "transitivo", d["licence"], len(d["licence_files"]), len(d["bundled_native"]) or "—"))
for d in env["dists"]:
    for f in d["licence_files"]:
        L += ["", "---", "", "### %s %s: `%s`" % (d["name"], d["version"], f["path"]), "", "sha256 `%s`" % sha(f["text"]), "", "```", f["text"].rstrip(), "```"]
L += ["", "## Crates Rust do pydantic_core 2.50.5 (`Cargo.lock` do sdist; licença segundo o crates.io)", "",
      "Contagem por licença: " + "; ".join("%s: %d" % kv for kv in Counter(c["license"] for c in crates).most_common()), "",
      "| Crate | Versão | Licença |", "|---|---|---|"] + ["| %s | %s | %s |" % (c["name"], c["version"], c["license"]) for c in crates]
for name in ("Unicode-3.0", "Unicode-DFS-2016"):
    t = (HERE / "texts" / (name + ".txt")).read_text(encoding="utf-8")
    L += ["", "### Texto %s (crates Unicode; origem em `texts/SOURCES.md`)" % name, "", "sha256 `%s`" % sha(t), "", "```", t.rstrip(), "```"]
L += ["", "## Componentes não Python e textos canónicos (versionados em `%s`)" % REV]
for title, f in NONPY:
    raw = git_text(f)
    L += ["", "---", "", "### %s" % title, "", "Fonte: `%s:%s%s`, sha256 `%s`" % (REV, T, f, sha(raw)), "", "```", raw.decode("utf-8", "replace").rstrip(), "```"]
(HERE / "THIRD_PARTY_NOTICES.draft.md").write_text("\n".join(L) + "\n", encoding="utf-8")
print("ok", len(inv["dists"]), "dists;", len(crates), "crates")
