"""Duelo: o candidato (ex.: Aurora Pro) contra cada professor, em perguntas de teste nunca vistas. Um juiz escolhe a melhor resposta
(ordem trocada à sorte). Uso: python duelo.py teste.jsonl candidato rival1 [rival2 ...]"""
import json, random, re, sys, urllib.request
from pathlib import Path
J = "qwen3:30b-a3b-instruct-2507-q4_K_M"
ex = [json.loads(l) for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if l.strip()]
cand, rivais = sys.argv[2], sys.argv[3:]


def chat(model, msgs, n, temp=0, fmt=None):
    c = {"model": model, "messages": msgs, "stream": False, "options": {"temperature": temp, "num_predict": n}, "keep_alive": "10m"}
    if fmt: c["format"] = fmt
    r = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(c).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=900) as f: t = json.loads(f.read())["message"]["content"]
    t = re.sub(r"<think>[\s\S]*?</think>", "", t); return re.sub(r"^[\s\S]*?</think>", "", t).strip()


rnd = random.Random(9)
for rival in rivais:
    v = e = d = 0
    for x in ex:
        q = [m for m in x["messages"] if m["role"] != "assistant"]; pq = q[-1]["content"]
        try:
            a, b = chat(cand, q, 6000), chat(rival, q, 6000)
            troca = rnd.random() < 0.5; r1, r2 = (b, a) if troca else (a, b)
            p = ("Pergunta:\n" + pq[:3000] + "\n\nResposta 1:\n" + r1[:4000] + "\n\nResposta 2:\n" + r2[:4000] +
                 "\n\nQual é melhor (correção técnica/científica, completude, língua da pergunta)? Responde só em JSON: {\"melhor\": 1, 2 ou 0 se empate}")
            m = int(json.loads(chat(J, [{"role": "user", "content": p}], 30, 0, "json")).get("melhor", 0))
        except Exception: m = 0
        ganha = (m == 2) if troca else (m == 1); perde = (m == 1) if troca else (m == 2)
        v += ganha; d += perde; e += not (ganha or perde)
    n = max(1, v + e + d)
    print("== DUELO %s vs %s: vitórias %d, empates %d, derrotas %d → ganha ou empata %d %%" % (cand, rival, v, e, d, 100 * (v + e) // n), flush=True)
