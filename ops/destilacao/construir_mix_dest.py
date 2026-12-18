"""Mistura da destilação: exemplos dos professores (produção + gerados) + pares factuais + ~20 % conversas gerais.
Os exemplos de teste (teste.jsonl) nunca entram no treino. Uso: python construir_mix_dest.py SAIDA teste.jsonl geral.jsonl ficheiros...
Cada ficheiro aceita, opcionalmente, «Nx» à frente (repete os exemplos N vezes, p. ex. 3x/root/aurora_f2/pares.jsonl) e «@MAX»
no fim (usa só as últimas MAX linhas, p. ex. todos.jsonl@1500). Sem prefixo nem sufixo o comportamento é o de antes.
(17/12: as noites de 12 a 16/12 perderam para a produção porque os registos de conversa crescem todas as noites e diluíam
os motores e os factos; o ciclo passa agora a limitar os registos e a reforçar os motores e os factos.)"""
import re
import json, random, sys
from pathlib import Path
out, teste, geral = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
SYS = "És a Aurora AI, a assistente da ConstruPilot. Respondes na língua de quem te escreve, de forma clara, correta e útil."
chave = lambda m: next((x["content"] for x in reversed(m) if x["role"] == "user"), "")[:500]
proibidas = {chave(json.loads(l)["messages"]) for l in teste.read_text(encoding="utf-8").splitlines() if l.strip()} if teste.exists() else set()
ex, vistos = [], set()
for arg in sys.argv[4:]:
    m = re.match(r"^(\d+)x(.+?)(?:@(\d+))?$", arg) or re.match(r"^()(.+?)(?:@(\d+))?$", arg)
    rep, f, mx = int(m.group(1) or 1), m.group(2), int(m.group(3) or 0)
    linhas = [l for l in Path(f).read_text(encoding="utf-8").splitlines() if l.strip()]
    if mx: linhas = linhas[-mx:]
    antes = len(ex)
    for l in linhas:
        d = json.loads(l)
        if "messages" not in d and "pergunta" in d:   # pares factuais
            d = {"messages": [{"role": "system", "content": SYS}, {"role": "user", "content": d["pergunta"]}, {"role": "assistant", "content": d["resposta"]}]}
        k = chave(d["messages"])
        if k in proibidas or k in vistos: continue
        vistos.add(k); ex.append({"messages": d["messages"]})
    ex.extend(ex[antes:] * (rep - 1))
    print("  %s: %d exemplos x%d" % (Path(f).name, len(ex) - antes, rep))
rnd = random.Random(17); n_ger = len(ex) // 4
gl = geral.read_text(encoding="utf-8").splitlines(); rnd.shuffle(gl)
todos = ex + [json.loads(l) for l in gl[:n_ger] if l.strip()]; rnd.shuffle(todos)
nv = max(1, min(max(50, len(todos) // 25), len(todos) // 10))
(out / "valid.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in todos[:nv]), encoding="utf-8")
(out / "train.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in todos[nv:]), encoding="utf-8")
print("MIX_DEST: professor+factos %d, gerais %d, treino %d, validação %d, teste excluído %d" % (len(ex), n_ger, len(todos) - nv, nv, len(proibidas)))
