#!/bin/bash
# Fim do ciclo de destilação (criar o modelo a partir do GGUF + avaliação + relatório), para quando só o «ollama create» falhou.
# Ciclo de destilação: os professores (30B e DeepSeek) ensinam a aurora-4b. Não troca o modelo de produção: só mede e relata.
exec > /root/destilacao_fim.log 2>&1
export HOME=${HOME:-/root}   # o ollama CLI falha sem HOME (systemd não o define)
D=/root/destilacao; W=/scratch/dest; S=/root/treino_factual; DATA=${DATA:-$(date -u +%Y%m%d)}; B=qwen3:4b-instruct-2507-q4_K_M; G=qwen3:30b-a3b-instruct-2507-q4_K_M
( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) & VIVO=$!; trap "kill $VIVO" EXIT
f(){ echo "== $(date -u +%T) $*"; }
cd $W || exit 1
cd $W; Q=$(ls $W/lora/gguf/*q4_K_M.gguf | head -1); N=aurora-4b-d$DATA
mkdir -p /root/destilacao/gguf; cp $Q /root/destilacao/gguf/$N.gguf   # guardado no disco permanente (o /scratch apaga-se)
ollama show $B --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM /root/destilacao/gguf/$N.gguf#" > $W/Modelfile.d; echo "PARAMETER num_ctx 8192" >> $W/Modelfile.d
ollama rm $N >/dev/null 2>&1; ollama create $N -f $W/Modelfile.d 2>&1 | tail -1
B1=$(ollama show $N --modelfile | sed -n 's#^FROM .*sha256-##p'); B2=$(ollama show aurora-4b --modelfile | sed -n 's#^FROM .*sha256-##p')
[ -n "$B1" ] && [ "$B1" != "$B2" ] || { echo "ERRO: $N tem os mesmos pesos da aurora-4b"; echo ESTADO=ERRO; exit 1; }
f "5. avaliação (aluno novo vs aurora-4b atual; 30B como referência nos factos)"
python3 juiz.py $D/teste.jsonl aurora-4b $N | tee $D/juiz_$DATA.txt
for m in aurora-4b $N $G; do python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m | grep "^== "; done | tee $D/factos_$DATA.txt
f "6. produção de volta"
for m in $(grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL|CORE_THINK_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2); do
  curl -s -m 300 http://127.0.0.1:11434/api/generate -d "{\"model\":\"$m\",\"prompt\":\"ok\",\"keep_alive\":-1,\"options\":{\"num_predict\":1}}" >/dev/null; done
{ echo "Destilação $DATA"; cat $D/resumo_$DATA.json $D/juiz_$DATA.txt $D/factos_$DATA.txt
  echo "Critério para a aurora-4b substituir os professores: nota do juiz ≥ 4,0 e factos ≥ os do 30B — decisão do utilizador, nunca automática."; } > $D/relatorio_$DATA.txt
f "FIM"; cat $D/relatorio_$DATA.txt; echo ESTADO=PRONTO
