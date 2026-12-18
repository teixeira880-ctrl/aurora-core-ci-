#!/bin/bash
D=/scratch/vllm_qwen4
echo "== download"; ls $D/download.ok 2>/dev/null; du -sh $D/modelo; tail -c 300 $D/download.log; echo
python3 -c "import json;c=json.load(open('$D/modelo/config.json'));print('arch',c.get('architectures'),'model_type',c.get('model_type'))"
echo "== suporte no vLLM 0.35 instalado"
/opt/aurora-vllm/venv/bin/python - <<'PY' 2>&1 | tail -3
import json
from vllm import ModelRegistry
a=json.load(open('/scratch/vllm_qwen4/modelo/config.json'))['architectures'][0]
print(a, 'SUPORTADO' if a in ModelRegistry.get_supported_archs() else 'NAO_SUPORTADO')
PY
echo "== docker + GPU"
dpkg -l | grep -E "nvidia-container-toolkit" | awk '{print $2,$3}'; docker info 2>/dev/null | grep -i -E "runtimes|default runtime"
docker images --format '{{.Repository}}:{{.Tag}} {{.Size}}' | grep -i vllm
if ! docker images | grep -q "vllm-openai.*qwen4"; then nohup docker pull vllm/vllm-openai:qwen4 > $D/pull.log 2>&1 & echo "pull lançado"; fi
sleep 25; tail -3 $D/pull.log 2>/dev/null
