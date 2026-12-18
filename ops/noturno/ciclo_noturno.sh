#!/bin/bash
# Ciclo noturno da Aurora (00:00, Europe/Paris): professores PRÓPRIOS (motores ConstruPilot, 30B/DeepSeek, factos validados)
# ensinam a aurora-4b. A versão nova só entra em produção se, contra a atual:
#   (1) não falhar nenhum caso da regressão pelo gateway que a atual passa;
#   (2) parse dos motores (motor + parâmetros) >= atual;
#   (3) exame de factos (treinado) >= atual.
# Senão, volta automaticamente à anterior. Se passar, entra logo em produção sem aprovação (regra de 17/12), no Ollama e no vLLM,
# com a regressão repetida com a candidata no vLLM. Nenhum dado vem de APIs externas (as condições da Gemini/OpenAI/Anthropic
# proíbem treinar modelos concorrentes com as respostas delas).
export HOME=${HOME:-/root}
DATA=$(date +%Y%m%d); N=aurora-4b-n$DATA; O=/root/noturno; W=/scratch/noturno; S=/root/noturno_src
mkdir -p $O $W; exec > $O/log_$DATA.txt 2>&1
B=qwen3:4b-instruct-2507-q4_K_M; G=qwen3:30b-a3b-instruct-2507-q4_K_M
cp /root/treino_factual/*.py /root/destilacao_src/*.py $S/*.py $W/ 2>/dev/null; cd $W || exit 1
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!; trap "kill $VIVO" EXIT
f(){ echo "== $(date +%T) $*"; }
livre(){ for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(" ".join(x["name"] for x in json.load(sys.stdin).get("models",[])))'); do
  curl -s http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"keep_alive\":0}" >/dev/null; done; }
# 17/12: o qwen4 corre no vLLM (aurora-qwen4-vllm, porta 8802; a ponte 11437 traduz). Para o treino é parado (como antes o Ollama
# descarregava o qwen4); enquanto está parado a ponte manda os pedidos para o Ollama. producao() volta a ligá-lo.
producao(){ systemctl start aurora-qwen4-vllm 2>/dev/null && for i in $(seq 1 72); do curl -sf http://127.0.0.1:8802/health >/dev/null && break; sleep 5; done
  for m in $(grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL|CORE_THINK_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2); do
  curl -s -m 300 http://127.0.0.1:11436/api/generate -d "{\"model\":\"$m\",\"prompt\":\"ok\",\"keep_alive\":-1,\"options\":{\"num_predict\":1}}" >/dev/null; done; }
falha(){ echo "ERRO: $*"; [ -n "$TROCADO" ] && { ollama rm aurora-4b >/dev/null; ollama cp aurora-4b-antes-n$DATA aurora-4b; echo "voltei à anterior"; }; producao; echo "Noite $DATA: ERRO — $* (produção intacta)" > $O/relatorio_$DATA.txt; echo ESTADO=ERRO; exit 1; }

f "1. professores próprios"
python3 gerar_professor.py /root/destilacao/professor_$DATA.jsonl 6 || echo "aviso: gerar_professor falhou (continua sem os exemplos desta noite)"
[ -f $O/motores_teste.jsonl ] || python3 motores_professor.py teste $O/motores_teste.jsonl 120 || falha "teste dos motores"
cp $O/motores_teste.jsonl $W/; python3 motores_professor.py treino $W/motores_treino.jsonl 800 $DATA || falha "exemplos dos motores"

f "2. mistura (teste fixo excluído; ~25 % conversas gerais antigas para não esquecer o que já sabia)"
cat /root/destilacao/professor_*.jsonl /var/lib/aurora/data/destilacao/*.jsonl 2>/dev/null > $W/todos.jsonl
# 17/12: os registos crescem todas as noites e diluíam motores e factos (noites 12–16/12 perderam: parse 79 vs 116, factos 19 vs 35).
# Limita os registos às últimas ${MIX_MAX_REG:-1000} linhas e repete motores ×${MIX_REP_MOT:-2} (factos ×${MIX_REP_FAT:-1}). Ensaio 17/12: sem limite os registos já eram 9 800 linhas; com 1000+2×motores+factos ≈ 5 700 exemplos (11/12: 3 880).
FAT=""; for x in /root/aurora_f2/pares.jsonl /root/aurora_f2/pares_situacionais.jsonl; do [ -f $x ] && FAT="$FAT ${MIX_REP_FAT:-1}x$x"; done
rm -rf $W/sft; python3 construir_mix_dest.py $W/sft /root/destilacao/teste.jsonl /root/aurora_sft/train.jsonl $W/todos.jsonl@${MIX_MAX_REG:-1000} ${MIX_REP_MOT:-2}x$W/motores_treino.jsonl $FAT || falha "mistura"

f "3. treino (Qwen3-4B base + LoRA r=64, lr 1e-4, 2 épocas)"
livre; systemctl stop aurora-qwen4-vllm 2>/dev/null; curl -s -m 10 -X POST http://127.0.0.1:8794/libertar >/dev/null
export PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True; rm -rf $W/lora
/root/venv/bin/python /root/train_aurora_lora.py --data $W/sft --out $W/lora --max-samples 0 --epochs 2 --lr 1e-4 --rank 64 \
   --max-len 2048 --batch 2 --accum 8 --no-gguf || falha "treino"

f "4. fusão verificada + GGUF + $N"
cd /root && /root/venv/bin/python - <<'PY' || falha "fusão/GGUF"
import sys, shutil
from pathlib import Path
sys.path.insert(0, "/root"); sys.argv = ["x"]
import train_aurora_lora as T
from huggingface_hub import snapshot_download
md = Path("/scratch/noturno/lora/merged"); shutil.rmtree(md, ignore_errors=True)
sys.path.insert(0, "/root/treino_factual"); import merge_lora
merge_lora.fundir(T.BASE, "/scratch/noturno/lora/adapter", str(md))
src = Path(snapshot_download(T.BASE, allow_patterns=["tokenizer*", "vocab.json", "merges.txt", "special_tokens_map.json"]))
for f in src.iterdir():
    if f.is_file(): shutil.copy(f, md / f.name)
T.export_gguf(md, Path("/scratch/noturno/lora/gguf")); print("ok gguf")
PY
cd $W; Q=$(ls $W/lora/gguf/*q4_K_M.gguf | head -1); [ -f "$Q" ] || falha "GGUF em falta"
mkdir -p $O/gguf; cp $Q $O/gguf/$N.gguf
ollama show $B --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM $O/gguf/$N.gguf#" > $W/Modelfile.n; echo "PARAMETER num_ctx 8192" >> $W/Modelfile.n
ollama rm $N >/dev/null 2>&1; ollama create $N -f $W/Modelfile.n 2>&1 | tail -1
B1=$(ollama show $N --modelfile | sed -n 's#^FROM .*sha256-##p'); B2=$(ollama show aurora-4b --modelfile | sed -n 's#^FROM .*sha256-##p')
[ -n "$B1" ] && [ "$B1" != "$B2" ] || falha "$N tem os mesmos pesos da aurora-4b"

f "5. exames (atual vs nova)"
livre
for m in aurora-4b $N; do python3 avaliar_parse.py $W/motores_teste.jsonl $m $O/parse_${m}_$DATA.json; livre; done | tee $O/parse_$DATA.txt
for m in aurora-4b $N; do python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m | grep "^== \|^RESULTADO"; livre; done | tee $O/factos_$DATA.txt
producao

f "6. regressão pelo gateway (24 casos): atual, troca, nova"
R=/root/regressao; set -a; . /etc/aurora/aurora.env; set +a
export AUA_REG_SISTEMA="$(python3 - <<'PY'
import glob, json
reg = [json.loads(l) for f in sorted(glob.glob("/var/lib/aurora/data/destilacao/*.jsonl")) for l in open(f)]
s = reg[-1]["messages"][0]["content"] if reg else ""; i = s.find("envie/abra."); print(s[:i + len("envie/abra.")] if i > 0 else s)
PY
)"
recarregar(){ curl -s -m 300 http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null; }
python3 $R/regressao.py $R/noite_atual_$DATA.json | tail -3
ollama rm aurora-4b-antes-n$DATA >/dev/null 2>&1; ollama cp aurora-4b aurora-4b-antes-n$DATA || falha "cópia de segurança da aurora-4b"
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","keep_alive":0}' >/dev/null
TROCADO=1; ollama rm aurora-4b >/dev/null && ollama cp $N aurora-4b; recarregar
python3 $R/regressao.py $R/noite_nova_$DATA.json | tail -3

f "7. decisão"
python3 - "$DATA" "$N" <<'PY'
import json, re, sys
d, n = sys.argv[1], sys.argv[2]; R = "/root/regressao"; O = "/root/noturno"
a = {c["pergunta"]: c["passou"] for c in json.load(open(f"{R}/noite_atual_{d}.json"))["casos"]}
b = {c["pergunta"]: c["passou"] for c in json.load(open(f"{R}/noite_nova_{d}.json"))["casos"]}
reg = [p for p in a if a[p] and not b.get(p)]
pa = json.load(open(f"{O}/parse_aurora-4b_{d}.json")); pn = json.load(open(f"{O}/parse_{n}_{d}.json"))
fx = {}
for l in open(f"{O}/factos_{d}.txt"):
    m = re.match(r"== (\S+): treinado (\d+)/(\d+)", l)
    if m: fx[m.group(1)] = int(m.group(2))
fa, fn = fx.get("aurora-4b", -1), fx.get(n, -1)
valido = pa["tudo_certo"] > 0 and fa > 0 and len(a) > 0   # 17/12: exames estragados (Ollama reiniciado a meio) davam 0 >= 0 e promoviam às cegas
ok = valido and not reg and pn["tudo_certo"] >= pa["tudo_certo"] and fn >= fa and fn >= 0
linhas = [f"Noite {d} — candidata {n}",
          f"Regressão pelo gateway: atual {sum(a.values())}/{len(a)} | nova {sum(b.values())}/{len(b)} | regressões: {reg or 'nenhuma'}",
          f"Parse dos motores (motor+parâmetros): atual {pa['tudo_certo']}/{pa['n']} | nova {pn['tudo_certo']}/{pn['n']}",
          f"Exame de factos (treinado): atual {fa} | nova {fn}",
          "DECISÃO: " + ("FICA — a nova versão entra em produção" if ok else ("VOLTA — exames inválidos (a versão atual deu 0: motor de modelos indisponível?)" if not valido else "VOLTA — fica a versão anterior (pelo menos um critério falhou)"))]
open(f"{O}/relatorio_{d}.txt", "w").write("\n".join(linhas) + "\n"); open(f"{O}/decisao_{d}.txt", "w").write("FICA" if ok else "VOLTA")
print("\n".join(linhas))
PY
voltar_anterior(){ curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","keep_alive":0}' >/dev/null
  ollama rm aurora-4b >/dev/null && ollama cp aurora-4b-antes-n$DATA aurora-4b; recarregar; echo "voltei à versão anterior"; }
vllm_4b(){ systemctl restart aurora-vllm; for i in $(seq 1 60); do curl -sf http://127.0.0.1:8799/health >/dev/null && return 0; sleep 5; done; return 1; }
if [ "$(cat $O/decisao_$DATA.txt 2>/dev/null)" != "FICA" ]; then
  voltar_anterior
else
  # 17/12 (Martinho): sem erros nem regressão entra logo em produção, sem aprovação. Os clientes recebem a aurora-4b do vLLM
  # (/opt/aurora-vllm/aurora-4b.gguf, porta 8799), não a do Ollama: a candidata também tem de ir para lá, e a regressão
  # completa repete-se com ela no vLLM. Se não der 24/24, volta tudo à anterior.
  GV=/opt/aurora-vllm/aurora-4b.gguf
  producao   # a qwen4 no vLLM tem de estar ligada para a regressão
  cp -p $GV $GV.antes_n$DATA && cp $O/gguf/$N.gguf $GV.novo && mv $GV.novo $GV
  ok=0
  if vllm_4b; then for t in 1 2; do timeout 900 bash /root/reg_check4.sh > $O/reg_promocao_$DATA.txt 2>&1
    grep -m1 RESULTADO $O/reg_promocao_$DATA.txt | grep -q "24/24" && { ok=1; break; }; sleep 30; done; fi
  if [ $ok = 1 ]; then
    echo "PROMOVIDA: $N em produção no Ollama e no vLLM; regressão 24/24 com ela no vLLM. Anterior: aurora-4b-antes-n$DATA e $GV.antes_n$DATA" | tee -a $O/relatorio_$DATA.txt
    echo PROMOVIDA > $O/decisao_$DATA.txt; ls -1t $GV.antes_n* 2>/dev/null | tail -n +4 | xargs -r rm -f
  else
    mv $GV.antes_n$DATA $GV; vllm_4b; voltar_anterior
    echo "VOLTA_REGRESSAO: passou os exames mas com ela no vLLM a regressão deu $(grep -m1 RESULTADO $O/reg_promocao_$DATA.txt)" | tee -a $O/relatorio_$DATA.txt
    echo VOLTA_REGRESSAO > $O/decisao_$DATA.txt
  fi
fi
producao; ollama list | grep "^aurora-4b"
B3=$(ollama show aurora-4b --modelfile | sed -n 's#^FROM .*sha256-##p'); echo "aurora-4b em produção: ${B3:0:12}" | tee -a $O/relatorio_$DATA.txt
# limpeza: guarda só as 3 últimas noites (GGUF ~2,5 GB cada) — a versão em produção é sempre a «aurora-4b»
ls -1t $O/gguf/aurora-4b-n*.gguf 2>/dev/null | tail -n +4 | xargs -r rm -f
for m in $(ollama list | awk '{print $1}' | grep -E '^aurora-4b-(antes-)?n[0-9]{8}' | sed 's/:latest//' | sort -t n -k2 | head -n -6); do ollama rm $m >/dev/null; done
f "FIM"; cat $O/relatorio_$DATA.txt; echo ESTADO=PRONTO
