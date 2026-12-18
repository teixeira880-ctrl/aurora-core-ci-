"""Acrescenta o exame real ao ciclo noturno (passo 5) e à decisão (passo 7): a nova só fica se real >= atual
(critério aplicado com pelo menos 5 perguntas). Idempotente."""
import sys
f = sys.argv[1]; s = open(f, encoding="utf-8").read()
if "avaliar_real.py" in s: print("já tinha"); sys.exit(0)
pares = [
 ('for m in aurora-4b $N; do python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m | grep "^== \\|^RESULTADO"; livre; done | tee $O/factos_$DATA.txt\n',
  'for m in aurora-4b $N; do python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m | grep "^== \\|^RESULTADO"; livre; done | tee $O/factos_$DATA.txt\n'
  'for m in aurora-4b $N; do python3 avaliar_real.py $m 40; livre; done | tee $O/real_$DATA.txt   # perguntas reais da API, juiz próprio\n'),
 ('fa, fn = fx.get("aurora-4b", -1), fx.get(n, -1)\n',
  'fa, fn = fx.get("aurora-4b", -1), fx.get(n, -1)\n'
  'rx = {}\n'
  'try:\n'
  '    for l in open(f"{O}/real_{d}.txt"):\n'
  '        m = re.match(r"== (\\S+): real (\\d+)/(\\d+) \\((\\d+) perguntas\\)", l)\n'
  '        if m: rx[m.group(1)] = (int(m.group(2)), int(m.group(4)))\n'
  'except OSError: pass\n'
  'ra, rn = rx.get("aurora-4b", (-1, 0)), rx.get(n, (-1, 0))\n'
  'real_conta = ra[1] >= 5 and rn[1] >= 5\n'),
 ('ok = not reg and pn["tudo_certo"] >= pa["tudo_certo"] and fn >= fa and fn >= 0\n',
  'ok = not reg and pn["tudo_certo"] >= pa["tudo_certo"] and fn >= fa and fn >= 0 and (not real_conta or rn[0] >= ra[0])\n'),
 ('          f"Exame de factos (treinado): atual {fa} | nova {fn}",\n',
  '          f"Exame de factos (treinado): atual {fa} | nova {fn}",\n'
  '          (f"Exame real (perguntas da API, juiz próprio): atual {ra[0]}/{2*ra[1]} | nova {rn[0]}/{2*rn[1]}" if real_conta else f"Exame real: só {rn[1]} perguntas (mínimo 5) — critério ainda não aplicado"),\n'),
]
for a, b in pares:
    if s.count(a) != 1: sys.exit("FALHA: %d x %r" % (s.count(a), a[:70]))
    s = s.replace(a, b)
s = s.replace("#   (3) exame de factos (treinado) >= atual.\n", "#   (3) exame de factos (treinado) >= atual;\n#   (4) exame real (perguntas reais da API, nunca treinadas; juiz próprio) >= atual.\n")
open(f, "w", encoding="utf-8").write(s); print("ciclo_noturno.sh corrigido (exame real)")
