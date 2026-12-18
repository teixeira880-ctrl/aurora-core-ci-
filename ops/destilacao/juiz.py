"""Concordância aluno ↔ professor: em exemplos que o aluno NUNCA viu no treino, o 30B dá uma nota de 1 a 5 à resposta do aluno
comparada com a do professor (correção e utilidade, não o estilo). Uso: python juiz.py teste.jsonl modelo_aluno [modelo ...]"""
import json, re, sys, urllib.request
from pathlib import Path
J = "qwen3:30b-a3b-instruct-2507-q4_K_M"
ex = [json.loads(l) for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if l.strip()]


def chat(model, msgs, n, temp=0, fmt=None):
    c = {"model": model, "messages": msgs, "stream": False, "options": {"temperature": temp, "num_predict": n}, "keep_alive": "10m"}
    if fmt: c["format"] = fmt
    r = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(c).encode(), {"Content-Type": "application/json"})
    with urllib.request.urlopen(r, timeout=600) as f: return json.loads(f.read())["message"]["content"]


for aluno in sys.argv[2:]:
    notas = []
    for e in ex:
        m = e["messages"]; q = [x for x in m if x["role"] != "assistant"]; ref = m[-1]["content"]
        try:
            a = re.sub(r"<think>[\s\S]*?</think>", "", chat(aluno, q, 1200)).strip()
            p = ("Pergunta:\n" + q[-1]["content"][:3000] + "\n\nResposta de referência:\n" + ref[:4000] + "\n\nResposta a avaliar:\n" + a[:4000] +
                 "\n\nDá uma nota de 1 a 5 à resposta a avaliar: 5 = tão correta e útil como a referência; 3 = parcialmente certa ou incompleta; "
                 "1 = errada, vazia ou noutra língua. Ignora diferenças de estilo. Responde só em JSON: {\"nota\": n}")
            n = int(json.loads(chat(J, [{"role": "user", "content": p}], 50, 0, "json")).get("nota", 1))
        except Exception: n = 1
        notas.append(max(1, min(5, n)))
    print("== JUIZ %s: média %.2f em %d exemplos (5 = igual ao professor) | notas 4-5: %d %%" % (aluno, sum(notas) / max(1, len(notas)), len(notas), 100 * sum(x >= 4 for x in notas) // max(1, len(notas))), flush=True)
