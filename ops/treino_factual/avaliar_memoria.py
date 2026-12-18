"""Diagnóstico: o modelo responde certo às perguntas TAL COMO estavam no treino? (memorização, não generalização)
Uso: python avaliar_memoria.py pares.jsonl knowledge.jsonl modelo [n]"""
import json, random, sys, urllib.request
from pathlib import Path
from factos import numeros
pares = [json.loads(l) for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if l.strip()]
kb = {e["id"]: e for e in (json.loads(l) for l in Path(sys.argv[2]).read_text(encoding="utf-8").splitlines() if l.strip())}
mod = sys.argv[3]; n = int(sys.argv[4]) if len(sys.argv) > 4 else 80
random.Random(5).shuffle(pares); ok = tot = 0
for p in pares:
    alvo = numeros(p["resposta"]) & numeros(kb[p["kb_id"]].get("definicao"))
    if not alvo: continue
    corpo = {"model": mod, "messages": [{"role": "user", "content": p["pergunta"]}], "stream": False, "options": {"temperature": 0, "num_predict": 900}}
    r = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(corpo).encode(), {"Content-Type": "application/json"})
    try:
        with urllib.request.urlopen(r, timeout=300) as f: a = json.loads(f.read())["message"]["content"]
    except Exception: a = ""
    tot += 1; ok += bool(numeros(a) & alvo)
    if tot == n: break
print(f"== MEMORIA {mod}: {ok}/{tot} = {100*ok/max(1,tot):.0f} % (perguntas iguais às do treino)", flush=True)
