#!/bin/bash
# Linha de base «aurora-4b é nossa»: a aurora-4b em produção contra a sua origem (Qwen3-4B base). Só mede; não muda nada.
D=/scratch/nossa4b; mkdir -p $D; exec > $D/base.log 2>&1
B=qwen3:4b-instruct-2507-q4_K_M
echo "== $(date -u +%T) estado do exame"
python3 - <<'PY'
import json, glob, os
B = "/var/lib/aurora/exame"; m = json.load(open(B + "/MANIFEST.json")); print("versão", m["versao"], "| dev", m["dev"].get("n"), "| reservado", m["reservado"].get("n"), "usado:", m["reservado"].get("usado", "?"))
for f in sorted(glob.glob(B + "/resultados/*/*.jsonl")):
    r = [json.loads(l) for l in open(f)]; print("  ", f.split("resultados/")[1], sum(x.get("certo", 0) for x in r), "/", len(r))
PY
ollama list | grep -E "^(aurora-4b|qwen3:4b)" | awk '{print $1, $3, $4}'
cd $D && cp /root/treino_factual/*.py /root/destilacao_src/*.py /root/noturno_src/*.py . 2>/dev/null
echo "== $(date -u +%T) parse dos motores (120)"
for m in $B aurora-4b; do python3 avaliar_parse.py /root/noturno/motores_teste.jsonl $m $D/parse_$(echo $m | tr ':/' '__').json 2>&1 | tail -1; done
echo "== $(date -u +%T) factos"
for m in $B aurora-4b; do python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m 2>&1 | grep "^== \|^RESULTADO"; done
echo "== $(date -u +%T) exame dev (200 perguntas; pára sozinho durante o ciclo noturno e retoma)"
python3 /opt/aurora/exame/correr_exame.py dev $B,aurora-4b 2>&1 | tail -25
curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$B\",\"keep_alive\":0}" >/dev/null
echo "== $(date -u +%T) FIM"
