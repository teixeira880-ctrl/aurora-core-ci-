"""Mistura para o treino: ~70 % pares factuais + ~30 % conversas gerais do mix anterior (para não esquecer o resto).
Uso: python construir_mix.py pares.jsonl /root/aurora_sft/train.jsonl SAIDA_DIR"""
import json, random, sys
from pathlib import Path

SYS = "És a Aurora AI, a assistente da ConstruPilot. Respondes na língua de quem te escreve, de forma clara, correta e útil."
pares, geral, out = Path(sys.argv[1]), Path(sys.argv[2]), Path(sys.argv[3]); out.mkdir(parents=True, exist_ok=True)
rnd = random.Random(11)
fact = [json.loads(l) for l in pares.read_text(encoding="utf-8").splitlines() if l.strip()]
rnd.shuffle(fact)
conv = [{"messages": [{"role": "system", "content": SYS}, {"role": "user", "content": x["pergunta"]}, {"role": "assistant", "content": x["resposta"]}]} for x in fact]
n_geral = round(len(conv) * 0.3 / 0.7)
gl = geral.read_text(encoding="utf-8").splitlines(); rnd.shuffle(gl)
gen = [json.loads(l) for l in gl[: n_geral * 2] if l.strip()][:n_geral]
todos = conv + gen; rnd.shuffle(todos)
nv = max(50, len(todos) // 20)
(out / "valid.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in todos[:nv]), encoding="utf-8")
(out / "train.jsonl").write_text("".join(json.dumps(x, ensure_ascii=False) + "\n" for x in todos[nv:]), encoding="utf-8")
print(f"MIX: factuais {len(conv)}, gerais {len(gen)}, treino {len(todos) - nv}, validação {nv}")
