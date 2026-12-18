"""AMALIA vs aurora-4b-r3 (ou outro), SEM mexer na produção: fala direto com o Ollama da GPU.
1) Exame de desenvolvimento da fase 0 (59 perguntas, correção por regra, McNemar).
2) Duelo em português europeu (perguntas abertas, juiz = 3.º modelo, ordem trocada à sorte).
Uso: python3 comparar.py CANDIDATO CONTROLO JUIZ SAIDA.json"""
import json, os, random, re, sys, urllib.request
sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "fase0"))
import exame, estatistica
OL = os.environ.get("OLLAMA", "http://127.0.0.1:11434")
cand, ctrl, juiz, saida = sys.argv[1:5]
SYS = "És a Aurora, uma assistente de IA. Responde na língua da pergunta, em português de Portugal quando for português. Sê correta e concisa."

def chat(model, msgs, n=1500, temp=0, fmt=None):
    c = {"model": model, "messages": msgs, "stream": False, "keep_alive": "10m", "options": {"temperature": temp, "num_predict": n}}
    if fmt: c["format"] = fmt
    r = urllib.request.Request(OL + "/api/chat", json.dumps(c).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=900) as f: t = json.loads(f.read())["message"]["content"]
    return re.sub(r"^[\s\S]*?</think>", "", re.sub(r"<think>[\s\S]*?</think>", "", t)).strip()

def resp(model, q):
    try: return chat(model, [{"role": "system", "content": SYS}, {"role": "user", "content": q}])
    except Exception as e: return "ERRO %s" % e

# 1) exame
itens = exame.gerar(exame.QUOTAS_DEV, exame.SEMENTE_DEV, "D"); res = {"exame": {}, "duelo": {}}
ac = {cand: [], ctrl: []}; por_tipo = {}
for it in itens:
    for m in (cand, ctrl):
        ok = exame.corrigir(it, resp(m, it["pergunta"])); ac[m].append(ok)
        por_tipo.setdefault(it["tipo"], {}).setdefault(m, []).append(ok)
mc = estatistica.decisao(ac[ctrl], ac[cand])
res["exame"] = {"n": len(itens), cand: sum(ac[cand]), ctrl: sum(ac[ctrl]), "mcnemar": mc,
                "por_tipo": {t: {m: "%d/%d" % (sum(v), len(v)) for m, v in d.items()} for t, d in por_tipo.items()}}
print("== EXAME (%d): %s %d | %s %d | dif %+.1f pts p=%.3f" % (len(itens), cand, sum(ac[cand]), ctrl, sum(ac[ctrl]), mc["dif_pontos"], mc["p"]), flush=True)
for t, d in res["exame"]["por_tipo"].items(): print("   %-16s %s" % (t, d), flush=True)

# 2) duelo pt-PT
PT = [l.strip() for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "perguntas_ptpt.txt"), encoding="utf-8") if l.strip()]
rnd = random.Random(11); v = e = d = 0; casos = []
for q in PT:
    a, b = resp(cand, q), resp(ctrl, q); troca = rnd.random() < 0.5; r1, r2 = (b, a) if troca else (a, b)
    p = ("Pergunta:\n" + q + "\n\nResposta 1:\n" + r1[:4000] + "\n\nResposta 2:\n" + r2[:4000] +
         "\n\nQual é melhor? Critérios: correção, utilidade e PORTUGUÊS EUROPEU correto (penaliza brasileirismos: «você» excessivo, «tela», «ônibus», gerúndio «estou fazendo», «trem», «banheiro»). "
         "Responde só em JSON: {\"melhor\": 1, 2 ou 0 se empate}")
    try: m = int(json.loads(chat(juiz, [{"role": "user", "content": p}], 60, 0, "json")).get("melhor", 0))
    except Exception: m = 0
    g = (m == 2) if troca else (m == 1); pr = (m == 1) if troca else (m == 2)
    v += g; d += pr; e += not (g or pr); casos.append({"pergunta": q, cand: a, ctrl: b, "vencedor": cand if g else ctrl if pr else "empate"})
res["duelo"] = {"juiz": juiz, "vitorias_" + cand: v, "empates": e, "vitorias_" + ctrl: d, "casos": casos}
print("== DUELO pt-PT (%d, juiz %s): %s ganha %d | empate %d | %s ganha %d" % (len(PT), juiz, cand, v, e, ctrl, d), flush=True)
json.dump(res, open(saida, "w"), ensure_ascii=False, indent=1)
