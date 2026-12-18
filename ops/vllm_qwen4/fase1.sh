#!/bin/bash
# Fase 1 (não toca na produção): descarrega o Qwen4-35B-A3B INT4 (AutoRound W4A16) para /scratch e mostra o router.
D=/scratch/vllm_qwen4; mkdir -p $D
echo "== router.py (só leitura)"; grep -vniE "key|token|secret|senha|password" /opt/aurora-vllm/router.py | head -150
echo "== visao_chat: chamadas ao Ollama"; grep -n "11434\|11436\|OLLAMA" /opt/aurora/core/aurora_unified/visao_chat.py | head
grep -n "CORE_OLLAMA_URL\|OLLAMA" /etc/aurora/aurora.env | grep -viE "key|token" 
if [ ! -f $D/download.ok ]; then
  nohup bash -c "HF_HUB_ENABLE_HF_TRANSFER=0 /opt/aurora-vllm/venv/bin/python -c \"
from huggingface_hub import snapshot_download
p=snapshot_download('chwar102145/Qwen4-35B-A3B-W4A16-G128-AutoRound', local_dir='$D/modelo', max_workers=16)
print('OK', p)\" > $D/download.log 2>&1 && touch $D/download.ok" >/dev/null 2>&1 &
  echo "download lançado (pid $!)"
fi
sleep 20; du -sh $D/modelo 2>/dev/null; tail -2 $D/download.log
/opt/aurora-vllm/venv/bin/python -c "import vllm.model_executor.models as m, pkgutil; print([x.name for x in pkgutil.iter_modules(m.__path__) if 'qwen4' in x.name])"
