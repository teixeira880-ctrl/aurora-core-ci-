"""Comparação AURORA CONSTRUCTION vs modelos de referência (ChatGPT/OpenAI, Claude/Anthropic, Gemini/Google).

USO: só AVALIAÇÃO. As respostas dos modelos externos não entram na memória nem em treino da Aurora
(os termos de utilização destes fornecedores proíbem usar as respostas para desenvolver modelos concorrentes).
Servem para: (1) medir a Aurora contra eles nas mesmas perguntas; (2) encontrar lacunas, que depois são
corrigidas com conhecimento retirado de FONTES OFICIAIS (unidades AC-KU validadas), nunca copiado das respostas.

Chaves só por variáveis de ambiente (nunca em ficheiros):
  AURORA_BASE, AURORA_KEY                     — Aurora (…/v1)
  OPENAI_API_KEY,    OPENAI_MODEL             — ChatGPT (API OpenAI)
  ANTHROPIC_API_KEY, ANTHROPIC_MODEL          — Claude (API Anthropic)
  GEMINI_API_KEY,    GEMINI_MODEL             — Gemini (endpoint compatível OpenAI da Google)
Um fornecedor sem chave é simplesmente ignorado.

  python compare_models.py AC-DIAG-05.json [AC-DIAG-04.json ...]
Saídas: compare_results.json (todas as respostas + nota automática) e compare_revisao_cega.csv
(respostas anónimas e baralhadas por pergunta, para correção por engenheiros sem saberem de que modelo é cada uma).
"""
import csv, json, os, random, sys, time
from pathlib import Path

import httpx

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import grade  # noqa: E402

SYSTEM = ("Responde em português de Portugal, de forma direta. Em cálculos mostra dados, fórmula e substituição, e termina com "
          "'Resposta final:' com valores e unidades. Se faltarem dados, pede-os. Jurisdição: Portugal (Eurocódigos NP EN).")
PACE_S = float(os.environ.get("COMPARE_PACE_S", "6.5"))   # respeita o limite da Aurora (10 pedidos pesados/min)


PREFER = {   # se *_MODEL não estiver definido: primeiro modelo desta lista que a conta tiver (consultado em /models)
    "openai": [r"^gpt-6\.2-sol$", r"^gpt-6\.1-sol$", r"^gpt-6(\.\d)?-astra$", r"^gpt-6", r"^gpt-5\.6-sol$", r"^gpt-5"],
    "gemini": [r"^(models/)?gemini-\d+(\.\d+)?-pro", r"^(models/)?gemini-\d+(\.\d+)?-flash"],
    "anthropic": [r"^claude-opus", r"^claude-sonnet"],
}


def pick_model(kind, base, key):
    import re
    try:
        h = {"x-api-key": key, "anthropic-version": "2023-06-01"} if kind == "anthropic" else {"Authorization": "Bearer " + key}
        r = httpx.get(base + "/models", headers=h, timeout=30, params={"limit": 100} if kind == "anthropic" else None); r.raise_for_status()
        ids = [m.get("id", "") for m in r.json().get("data", [])]
    except httpx.HTTPError as e:
        print("  não consegui listar os modelos de %s: %s" % (kind, str(e)[:120])); return None
    # versões mais recentes primeiro (ordenação natural dos números)
    ids.sort(key=lambda s: [int(x) if x.isdigit() else x for x in re.split(r"(\d+)", s)], reverse=True)
    cands = []
    for rx in PREFER[kind]:
        for i in ids:
            m = i.replace("models/", "")
            if re.search(rx, i) and not re.search(r"-(audio|image|tts|embed|realtime|search|mini|nano|lite|live|customtools)\b", i) and m not in cands:
                cands.append(m)
    return cands


def probe(kind, base, key, model):
    """Pedido mínimo: confirma que a conta pode usar o modelo (quota/plano) antes da comparação."""
    try:
        with httpx.Client(timeout=60) as c: ask(c, "anthropic" if kind == "anthropic" else "openai", base, key, model, "Responde só: ok")
        return True
    except httpx.HTTPError as e:
        print("  %s indisponível nesta conta (%s)" % (model, str(e).splitlines()[0][:90])); return False


def providers():
    out = {}
    if os.environ.get("AURORA_BASE") and os.environ.get("AURORA_KEY"):
        out["aurora"] = ("aurora", os.environ["AURORA_BASE"].rstrip("/"), os.environ["AURORA_KEY"], "aurora-pro")
    for name, env, kind, base in (("chatgpt", "OPENAI", "openai", "https://api.openai.com/v1"),
                                  ("gemini", "GEMINI", "gemini", "https://generativelanguage.googleapis.com/v1beta/openai"),
                                  ("claude", "ANTHROPIC", "anthropic", "https://api.anthropic.com/v1")):
        key = os.environ.get(env + "_API_KEY", "").strip()
        if not key: continue
        fixed = os.environ.get(env + "_MODEL", "").strip()
        model = next((m for m in ([fixed] if fixed else (pick_model(kind, base, key) or [])[:6]) if probe(kind, base, key, m)), None)
        if not model: print("  %s ignorado: nenhum modelo utilizável com esta chave" % name); continue
        print("  %s: modelo %s" % (name, model))
        out[name] = ("anthropic" if kind == "anthropic" else "openai", base, key, model)
    return out


def ask(c, kind, base, key, model, q):
    if kind == "aurora":      # orquestrador completo: memória validada + motores determinísticos
        for t in range(3):
            r = c.post(base + "/aurora/run", headers={"Authorization": "Bearer " + key},
                       json={"input": q, "options": {"system": SYSTEM}})
            if r.status_code not in (429, 502, 503, 504) or t == 2: break
            time.sleep(35 if r.status_code == 429 else 10)
        r.raise_for_status(); return r.json().get("answer") or ""
    if kind == "openai":
        r = c.post(base + "/chat/completions", headers={"Authorization": "Bearer " + key},
                   json={"model": model, "messages": [{"role": "system", "content": SYSTEM}, {"role": "user", "content": q}]})
        r.raise_for_status(); return r.json()["choices"][0]["message"]["content"] or ""
    r = c.post(base + "/messages", headers={"x-api-key": key, "anthropic-version": "2023-06-01"},
               json={"model": model, "max_tokens": 1500, "system": SYSTEM, "messages": [{"role": "user", "content": q}]})
    r.raise_for_status(); return "".join(b.get("text", "") for b in r.json()["content"])


def main():
    benches = [json.loads((HERE / f).read_text(encoding="utf-8")) for f in sys.argv[1:]]
    prov = providers()
    if not benches or not prov: sys.exit(__doc__)
    out_p = HERE / "compare_results.json"
    res = json.loads(out_p.read_text(encoding="utf-8")) if out_p.exists() else {"results": []}
    res["results"] = [r for r in res["results"] if r["grade"] != "ERRO"]   # erros (rede, interrupção) são repetidos
    done = {(r["benchmark"], r["id"], r["model"]) for r in res["results"]}
    with httpx.Client(timeout=300) as c:
        for b in benches:
            for it in b["itens"]:
                for name, (kind, base, key, model) in prov.items():
                    if (b["benchmark"], it["id"], name) in done: continue
                    t0 = time.monotonic()
                    try: ans, err = ask(c, kind, base, key, model, it["pergunta"]), None
                    except httpx.HTTPError as e: ans, err = "", str(e)[:200]
                    g, why = grade.grade(ans, it["esperado"]) if not err else ("ERRO", err)
                    res["results"].append({"benchmark": b["benchmark"], "id": it["id"], "area": it["area"], "model": name,
                                           "model_id": model, "grade": g, "why": why, "ms": int((time.monotonic() - t0) * 1000),
                                           "answer": ans})
                    out_p.write_text(json.dumps(res, ensure_ascii=False, indent=1), encoding="utf-8")
                    print("%s %s %-8s %s" % (b["benchmark"], it["id"], name, g), flush=True)
                    if kind == "aurora": time.sleep(PACE_S)
    sc = {"OK": 1, "PARCIAL": .5}
    for name in prov:
        rs = [r for r in res["results"] if r["model"] == name]
        print("RESUMO %-8s %.1f/%d = %.0f %% (nota automática; rever à mão)" % (
            name, sum(sc.get(r["grade"], 0) for r in rs), len(rs), 100 * sum(sc.get(r["grade"], 0) for r in rs) / max(1, len(rs))))
    # folha de revisão cega para engenheiros
    rnd = random.Random(20261205); rows = []
    by = {}
    for r in res["results"]: by.setdefault((r["benchmark"], r["id"]), []).append(r)
    chave = []
    for (bn, iid), rs in sorted(by.items()):
        rs = rs[:]; rnd.shuffle(rs)
        for i, r in enumerate(rs):
            letra = "ABCDEFG"[i]
            rows.append({"benchmark": bn, "pergunta": iid, "resposta": letra, "texto": r["answer"], "nota_engenheiro (0/0,5/1)": "", "comentario": ""})
            chave.append({"benchmark": bn, "pergunta": iid, "resposta": letra, "modelo": r["model"]})
    with open(HERE / "compare_revisao_cega.csv", "w", newline="", encoding="utf-8-sig") as f:
        w = csv.DictWriter(f, fieldnames=list(rows[0]), delimiter=";"); w.writeheader(); w.writerows(rows)
    (HERE / "compare_chave_SO_COORDENADOR.json").write_text(json.dumps(chave, ensure_ascii=False, indent=1), encoding="utf-8")


if __name__ == "__main__":
    main()
