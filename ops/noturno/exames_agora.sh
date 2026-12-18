#!/bin/bash
# Exames da nova versão (fusão refeita de manhã) contra a produção. Não troca a produção.
cp /root/noturno_src/ciclo_noturno.sh /root/noturno_src/ciclo_noturno.sh.bak_1211
cd /root/noturno_src
python3 - <<'PY'
p="/root/noturno_src/ciclo_noturno.sh"; s=open(p).read()
s=s.replace('echo "PARAMETER num_ctx 8192"','echo "PARAMETER num_ctx 32768"')
s=s.replace('md = Path("/scratch/noturno/lora/merged"); shutil.rmtree(md, ignore_errors=True)',
 'md = Path("/scratch/noturno/lora/merged"); shutil.rmtree(md, ignore_errors=True); shutil.rmtree("/scratch/noturno/lora/gguf", ignore_errors=True)')
s=s.replace('mkdir -p $O/gguf; cp $Q $O/gguf/$N.gguf',
 'mkdir -p $O/gguf; cp $Q $O/gguf/$N.gguf; echo "sha nova $(sha256sum $Q | cut -c1-12)  produção $(ollama show aurora-4b --modelfile | sed -n \'s#^FROM .*sha256-##p\' | cut -c1-12)"')
open(p,"w").write(s)
PY
grep -n "num_ctx\|sha nova\|rmtree" ciclo_noturno.sh | cut -c1-160; bash -n ciclo_noturno.sh && echo SINTAXE_OK
O=/root/noturno; X=aurora-4b-x20261210
ollama show aurora-4b --modelfile | grep -v '^#' | sed "s#^FROM .*#FROM /scratch/exp_fusao/merged.q4.gguf#" > /scratch/exp_fusao/Modelfile.x
ollama rm $X >/dev/null 2>&1; ollama create $X -f /scratch/exp_fusao/Modelfile.x 2>&1 | tail -1
echo "sha x: $(ollama show $X --modelfile | sed -n 's#^FROM .*sha256-##p' | cut -c1-12)"
D=/scratch/exp_fusao/ex; mkdir -p $D; cp /root/treino_factual/*.py /root/destilacao_src/*.py $D/ 2>/dev/null; cd $D
ls $O/motores_teste.jsonl /root/aurora_f2/exame.jsonl
for m in aurora-4b $X; do echo "== parse $m"; python3 avaliar_parse.py $O/motores_teste.jsonl $m /scratch/exp_fusao/parse_$m.json 2>&1 | tail -3; done
for m in aurora-4b $X; do echo "== factos $m"; python3 avaliar_factos.py /root/aurora_f2/exame.jsonl $m 2>&1 | grep "^== \|^RESULTADO"; done
echo FIM_EXAMES
