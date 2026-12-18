"""Lista de perguntas para o «melhor de»: perguntas reais de produção + fichas da KB (com o valor exigido) + perguntas geradas.
Exclui as perguntas de teste. Uso: python perguntas_cerebro.py SAIDA.jsonl teste.jsonl [ficheiros de produção/gerados ...] --kb pares.jsonl knowledge.jsonl"""
import json, random, sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parent))
from factos import numeros
args = sys.argv[1:]; kb_args = args[args.index("--kb") + 1:] if "--kb" in args else []; args = args[:args.index("--kb")] if "--kb" in args else args
out, teste, fontes = Path(args[0]), Path(args[1]), args[2:]
SYS = "És a Aurora AI, a assistente da ConstruPilot. Respondes na língua de quem te escreve, de forma clara, correta e útil."
q_de = lambda m: next((x["content"] for x in reversed(m) if x["role"] == "user"), "")
proib = {q_de(json.loads(l)["messages"])[:500] for l in teste.read_text(encoding="utf-8").splitlines() if l.strip()} if teste.exists() else set()
itens, vistos = [], set()
def junta(it):
    k = q_de(it["messages"])[:500]
    if k and k not in proib and k not in vistos: vistos.add(k); itens.append(it)
for f in fontes:
    for l in Path(f).read_text(encoding="utf-8").splitlines():
        if l.strip(): junta({"messages": [m for m in json.loads(l)["messages"] if m["role"] != "assistant"]})
if len(kb_args) == 2:
    kb = {e["id"]: e for e in (json.loads(l) for l in Path(kb_args[1]).read_text(encoding="utf-8").splitlines() if l.strip())}
    for l in Path(kb_args[0]).read_text(encoding="utf-8").splitlines():
        if not l.strip(): continue
        p = json.loads(l); vals = sorted(numeros(p["resposta"]) & numeros(kb.get(p["kb_id"], {}).get("definicao")))
        if vals: junta({"messages": [{"role": "system", "content": SYS}, {"role": "user", "content": p["pergunta"]}], "kb_valores": [str(v) for v in vals]})
random.Random(23).shuffle(itens)
out.write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in itens), encoding="utf-8")
print("PERGUNTAS=%d (kb %d)" % (len(itens), sum(1 for x in itens if x.get("kb_valores"))))
