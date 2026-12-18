"""Exame real do ciclo noturno: perguntas reais da API (1/10, nunca usadas no treino) com a resposta de referência do professor.
O modelo avaliado responde; o juiz PRÓPRIO (qwen3 30B local) dá 0/1/2 comparando com a referência. Nada sai do servidor.
Uso: avaliar_real.py <modelo> [max=40]  → imprime «== <modelo>: real S/T (n perguntas)»."""
import glob, json, re, sys, urllib.request
M = sys.argv[1]; MAX = int(sys.argv[2]) if len(sys.argv) > 2 else 40
JUIZ = "qwen3:30b-a3b-instruct-2507-q4_K_M"
def ollama(modelo, msgs, n=700):
    d = {"model": modelo, "messages": msgs, "stream": False, "options": {"temperature": 0, "num_predict": n, "num_ctx": 8192}}
    r = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(d).encode(), {"Content-Type": "application/json"}), timeout=600)
    t = json.load(r)["message"]["content"]; return re.sub(r"<think>.*?</think>", "", t, flags=re.S).strip()
regs = []
for f in sorted(glob.glob("/var/lib/aurora/data/exame_real/*.jsonl")):
    for l in open(f, encoding="utf-8"):
        try:
            x = json.loads(l); ms = x["messages"]
            if len(ms) >= 2 and ms[-1]["role"] == "assistant" and any(m["role"] == "user" for m in ms): regs.append(ms)
        except Exception: continue
regs = regs[-MAX:]; s = 0
for ms in regs:
    perg, ref = ms[:-1], ms[-1]["content"]
    try: resp = ollama(M, [m for m in perg if m["role"] in ("system", "user", "assistant")][-6:])
    except Exception as e: resp = ""
    q = next(m["content"] for m in reversed(perg) if m["role"] == "user")
    juiz = [{"role": "system", "content": "És um avaliador rigoroso. Comparas uma resposta com a resposta de referência para a mesma pergunta. "
             "Nota 2 = correta e útil como a referência (ou melhor); 1 = parcialmente correta ou incompleta; 0 = errada, inventada, vazia ou noutra língua. "
             "Responde só com o número."},
            {"role": "user", "content": "PERGUNTA:\n%s\n\nRESPOSTA DE REFERÊNCIA:\n%s\n\nRESPOSTA AVALIADA:\n%s" % (q[:3000], ref[:3000], resp[:3000])}]
    try: nota = int(re.search(r"[012]", ollama(JUIZ, juiz, 8)).group(0))
    except Exception: nota = 0
    s += nota
print("== %s: real %d/%d (%d perguntas)" % (M, s, 2 * len(regs), len(regs)))
