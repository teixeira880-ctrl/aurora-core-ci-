"""Constrói o conjunto de treino da Aurora-27B (formato chat: {"messages": [...]}) a partir de fontes declaradas.

Regras (aplicadas antes de qualquer treino):
  1. Origem: cada fonte declara «origem» e «licenca». Textos escritos por modelos comerciais (Claude, ChatGPT/OpenAI,
     Gemini, ...) ficam fora: os termos desses serviços não permitem usá-los para treinar um modelo concorrente.
     Nas unidades de conhecimento conta o campo «proposto_por» de cada unidade.
  2. Exames: nenhuma pergunta dos conjuntos de teste/validação ou dos exames AC-* pode entrar no treino.
  3. Sem duplicados; divisão treino/validação fixa (hash do conteúdo), reprodutível.

Uso:
  python construir_dados.py --fontes fontes.json --saida dados/            # fontes locais
  python construir_dados.py --fontes fontes.json --saida dados/ --oasst2 10000 --aya 4000   # + conversas humanas OASST2 e Aya (Internet)
Saída: dados/treino.jsonl, dados/validacao.jsonl, dados/relatorio.json
"""
import argparse
import hashlib
import json
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]

ORIGENS_PROIBIDAS = re.compile(r"claude|anthropic|chatgpt|openai|\bgpt|gemini|google ai|copilot|mistral le chat|grok", re.I)
LINGUAS = {"pt", "fr", "es", "en"}

# Perguntas que nunca podem entrar no treino (exames e conjuntos de teste).
EXAMES = [ROOT / "ops/construction/btp_gen/teste.jsonl", ROOT / "ops/construction/btp_gen/validacao.jsonl"]


def norm(t):
    t = unicodedata.normalize("NFKD", t.lower())
    t = "".join(c for c in t if not unicodedata.combining(c))
    return re.sub(r"\W+", " ", t).strip()


def h(obj):
    return hashlib.sha256(json.dumps(obj, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def perguntas_de_exame(extra):
    out = set()
    for f in EXAMES + [Path(p) for p in extra]:
        if not f.exists():
            continue
        for line in open(f, encoding="utf-8"):
            line = line.strip()
            if not line:
                continue
            x = json.loads(line)
            for t in x.get("turnos") or []:
                out.add(norm(t))
            for k in ("pergunta", "prompt", "question"):
                if isinstance(x.get(k), str):
                    out.add(norm(x[k]))
    return out


def origem_proibida(origem):
    return bool(ORIGENS_PROIBIDAS.search(origem or ""))


def valida_chat(msgs):
    if not isinstance(msgs, list) or len(msgs) < 2:
        return False
    papeis = [m.get("role") for m in msgs]
    if any(r not in ("system", "user", "assistant") for r in papeis):
        return False
    if papeis[-1] != "assistant" or "user" not in papeis:
        return False
    return all(isinstance(m.get("content"), str) and m["content"].strip() for m in msgs)


def ler_chat(fonte):
    for line in open(fonte["caminho"], encoding="utf-8"):
        line = line.strip()
        if line:
            x = json.loads(line)
            yield x.get("messages"), x.get("origem") or fonte["origem"]


def ler_conhecimento(fonte):
    """Unidade de conhecimento → pergunta/resposta com fonte. A origem é a de cada unidade («proposto_por»)."""
    for line in open(fonte["caminho"], encoding="utf-8"):
        line = line.strip()
        if not line:
            continue
        u = json.loads(line)
        if not str(u.get("estado_validacao", "")).upper().startswith("VALIDADO"):
            yield None, "por validar"
            continue
        resposta = u["definicao"].strip()
        if u.get("limitacoes"):
            resposta += "\n\nLimitações: " + u["limitacoes"].strip()
        resposta += "\n\nFonte: " + u["fonte"].strip()
        msgs = [{"role": "user", "content": u["conceito"].strip() + "?"}, {"role": "assistant", "content": resposta}]
        yield msgs, u.get("proposto_por") or fonte["origem"]


def ler_oasst2(n, linguas=None):
    """Conversas escritas e classificadas por pessoas (OpenAssistant OASST2, Apache-2.0): o melhor ramo de cada árvore."""
    from datasets import load_dataset
    ds = load_dataset("OpenAssistant/oasst2", split="train")
    filhos = {}
    for r in ds:
        if r["parent_id"]:
            filhos.setdefault(r["parent_id"], []).append(r)
    total = 0
    for r in ds:
        if total >= n:
            break
        if r["parent_id"] is not None or (linguas and r["lang"] not in linguas) or r.get("deleted") or not r.get("review_result", True):
            continue
        msgs, atual = [], r
        while atual is not None:
            msgs.append({"role": "user" if atual["role"] == "prompter" else "assistant", "content": atual["text"]})
            seguintes = [f for f in filhos.get(atual["message_id"], []) if not f.get("deleted")]
            seguintes = [f for f in seguintes if f.get("rank") is not None] or seguintes
            atual = min(seguintes, key=lambda f: f.get("rank") if f.get("rank") is not None else 99) if seguintes else None
        while msgs and msgs[-1]["role"] != "assistant":
            msgs.pop()
        if valida_chat(msgs):
            total += 1
            yield msgs, "OpenAssistant OASST2 (pessoas)"


AYA_PRINCIPAIS = {"por", "fra", "spa", "eng"}


def ler_aya(n_principal):
    """Aya Dataset (Cohere Labs, Apache-2.0): pares pergunta/resposta escritos por pessoas em 65 línguas.
    Até n_principal exemplos por língua principal (pt, fr, es, en) e n_principal//6 nas restantes."""
    from datasets import load_dataset
    ds = None
    for nome in ("CohereLabs/aya_dataset", "CohereForAI/aya_dataset"):
        try:
            ds = load_dataset(nome, split="train")
            break
        except Exception as e:   # repositório renomeado: tenta o nome antigo
            ultimo = e
    if ds is None:
        raise SystemExit("Aya Dataset indisponível: %s" % ultimo)
    conta = {}
    for r in ds:
        lc = r.get("language_code") or "?"
        lim = n_principal if lc in AYA_PRINCIPAIS else max(1, n_principal // 6)
        if conta.get(lc, 0) >= lim:
            continue
        msgs = [{"role": "user", "content": (r.get("inputs") or "").strip()}, {"role": "assistant", "content": (r.get("targets") or "").strip()}]
        if valida_chat(msgs):
            conta[lc] = conta.get(lc, 0) + 1
            yield msgs, "Aya Dataset (pessoas)"


def construir(fontes, oasst2=0, exames_extra=(), frac_val=0.05, aya=0):
    exames = perguntas_de_exame(exames_extra)
    if not exames:
        raise SystemExit("Nenhuma pergunta de exame encontrada: indique os ficheiros com --exames (proteção contra contaminação)")
    vistos, treino, val = set(), [], []
    rel = {"fontes": [], "excluidos": {"origem_modelo_comercial": 0, "por_validar": 0, "pergunta_de_exame": 0,
                                        "formato_invalido": 0, "duplicado": 0}}
    geradores = []
    for f in fontes:
        if origem_proibida(f.get("origem")):
            rel["fontes"].append({**f, "usada": False, "motivo": "origem é um modelo comercial"})
            continue
        if not Path(f["caminho"]).exists():
            rel["fontes"].append({**f, "usada": False, "motivo": "ficheiro em falta"})
            continue
        if not f.get("licenca"):
            raise SystemExit("Fonte sem licença declarada: %s" % f["caminho"])
        ler = {"chat": ler_chat, "conhecimento": ler_conhecimento}[f["tipo"]]
        geradores.append((f, ler(f)))
    if oasst2:
        geradores.append(({"caminho": "OpenAssistant/oasst2", "tipo": "chat", "origem": "pessoas", "licenca": "Apache-2.0"}, ler_oasst2(oasst2)))
    if aya:
        geradores.append(({"caminho": "CohereLabs/aya_dataset", "tipo": "chat", "origem": "pessoas", "licenca": "Apache-2.0"}, ler_aya(aya)))
    for f, gen in geradores:
        n = 0
        for msgs, origem in gen:
            ex = rel["excluidos"]
            if msgs is None:
                ex["por_validar"] += 1; continue
            if origem_proibida(origem):
                ex["origem_modelo_comercial"] += 1; continue
            if not valida_chat(msgs):
                ex["formato_invalido"] += 1; continue
            if any(m["role"] == "user" and norm(m["content"]) in exames for m in msgs):
                ex["pergunta_de_exame"] += 1; continue
            k = h(msgs)
            if k in vistos:
                ex["duplicado"] += 1; continue
            vistos.add(k)
            (val if int(k[:8], 16) / 0xFFFFFFFF < frac_val else treino).append({"messages": msgs})
            n += 1
        rel["fontes"].append({**f, "usada": True, "exemplos": n})
    rel["treino"], rel["validacao"] = len(treino), len(val)
    return treino, val, rel


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--fontes", type=Path, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--oasst2", type=int, default=0, help="número de conversas OASST2 (0 = nenhuma)")
    ap.add_argument("--aya", type=int, default=0, help="Aya: máximo por língua principal (0 = nenhum)")
    ap.add_argument("--exames", nargs="*", default=[], help="ficheiros JSONL extra com perguntas de exame a excluir")
    ap.add_argument("--minimo", type=int, default=200, help="recusa treinar com menos exemplos do que isto")
    a = ap.parse_args(argv)
    fontes = json.loads(a.fontes.read_text(encoding="utf-8"))["fontes"]
    for f in fontes:
        p = Path(f["caminho"])
        f["caminho"] = str(p if p.is_absolute() else (a.fontes.parent / p).resolve())
    treino, val, rel = construir(fontes, a.oasst2, a.exames, aya=a.aya)
    a.saida.mkdir(parents=True, exist_ok=True)
    for nome, rows in (("treino.jsonl", treino), ("validacao.jsonl", val)):
        with open(a.saida / nome, "w", encoding="utf-8") as fh:
            for r in rows:
                fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    rel["sha256"] = {n: hashlib.sha256((a.saida / n).read_bytes()).hexdigest() for n in ("treino.jsonl", "validacao.jsonl")}
    (a.saida / "relatorio.json").write_text(json.dumps(rel, ensure_ascii=False, indent=1), encoding="utf-8")
    print(json.dumps(rel, ensure_ascii=False, indent=1))
    if len(treino) < a.minimo:
        print("ERRO: só %d exemplos de treino (mínimo %d). Junte dados próprios ou --oasst2." % (len(treino), a.minimo), file=sys.stderr)
        return 2
    return 0


if __name__ == "__main__":
    sys.exit(main())
