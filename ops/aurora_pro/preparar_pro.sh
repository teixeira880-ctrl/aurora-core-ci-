#!/bin/bash
# Aurora Pro · preparação (não mexe no gateway nem nos serviços em produção):
#  1) venv próprio /opt/aurora-pro/venv (torch + transformers recentes + peft + trl + bitsandbytes), separado do venv do ciclo noturno;
#  2) descarga dos pesos Qwen/Qwen4-35B-A3B (Apache 2.0) para /scratch/hf, com o token HF que já está no servidor;
#  3) arranque da geração de dados RFT em fundo (professor = qwen4 local; espera que a linha de base do exame acabe).
set -u
P=/opt/aurora-pro; mkdir -p $P /scratch/hf /scratch/aurora_pro /scratch/aurora_pro_bruto; cp /root/pro_in/teste_isolamento.py /opt/aurora/exame/; cp /root/pro_in/gerar_rft.py /root/pro_in/treinar_pro.py $P/ 2>/dev/null
if [ ! -x $P/venv/bin/python ]; then
  python3 -m venv $P/venv && $P/venv/bin/pip install -q --upgrade pip && \
  $P/venv/bin/pip install -q torch --index-url https://download.pytorch.org/whl/cu128 && \
  $P/venv/bin/pip install -q -U transformers peft trl bitsandbytes accelerate datasets huggingface_hub hf_transfer tiktoken sentencepiece protobuf unsloth "gguf>=0.17.0" && $P/venv/bin/pip install -q --force-reinstall --no-deps --index-url https://download.pytorch.org/whl/cu128 "torchvision==0.26.0" && $P/venv/bin/pip install -q -U "transformers>=5.26.0" && echo "venv pronto" || echo FALHA_VENV
fi
$P/venv/bin/python -c "import torch,transformers,peft,trl,bitsandbytes;print('torch',torch.__version__,'cuda',torch.cuda.is_available(),'transformers',transformers.__version__,'peft',peft.__version__,'trl',trl.__version__)"
export HF_HOME=/scratch/hf HF_HUB_ENABLE_HF_TRANSFER=1 HF_TOKEN_PATH=/root/.cache/huggingface/token
nohup $P/venv/bin/python -c "from huggingface_hub import snapshot_download as s; print(s('Qwen/Qwen4-35B-A3B', local_dir='/scratch/hf/Qwen4-35B-A3B'))" > /root/pro_download.log 2>&1 &
echo "descarga em fundo (log /root/pro_download.log)"
# dados RFT em bruto ficam fora das pastas de treino; só entram em /scratch/aurora_pro depois de: teste_isolamento.py --filtrar bruto limpo
# dados RFT: só depois de a linha de base do exame acabar (a GPU serve primeiro o exame e a conversa)
nohup bash -c 'while pgrep -f "[c]orrer_exame.py" >/dev/null; do sleep 120; done; cd /opt/aurora/exame && python3 '$P'/gerar_rft.py /scratch/aurora_pro_bruto/rft_c1.jsonl 300 treino-c1 --k 4' > /root/pro_rft.log 2>&1 &
echo "geração RFT agendada (log /root/pro_rft.log)"
python3 /opt/aurora/exame/teste_isolamento.py && echo ISOLAMENTO_OK
echo FIM_PREPARAR
