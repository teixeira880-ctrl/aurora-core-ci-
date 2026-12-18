#!/bin/bash
echo "== $(date -u +%FT%TZ) diag vLLM"
nvidia-smi --query-gpu=name,memory.used,memory.total,driver_version --format=csv
nvidia-smi --query-compute-apps=pid,process_name,used_memory --format=csv
curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys;[print("ollama",m["name"],round(m.get("size_vram",0)/1e9,1),"GB") for m in json.load(sys.stdin)["models"]]'
echo "-- vllm instalados"; for p in /root/venv*/bin/python /opt/*/venv/bin/python /opt/*/bin/python; do [ -x $p ] && $p -c "import vllm,sys;print(sys.argv[1],vllm.__version__)" $p 2>/dev/null; done
command -v docker && docker --version && docker ps --format '{{.Names}} {{.Image}} {{.Status}}'
echo "-- serviços"; systemctl list-units --type=service --no-pager | grep -iE "vllm|ollama|aurora|router" | cut -c1-110
ss -ltnp | grep -E ":(11434|11436|8790|8781|8000|8001|8794)\b" | awk '{print $4,$6}' | cut -c1-100
grep -rlE "vllm" /etc/systemd/system/*.service 2>/dev/null | head; for f in $(grep -rlE "vllm" /etc/systemd/system/*.service 2>/dev/null); do echo "## $f"; grep -E "ExecStart|Environment" $f | cut -c1-300; done
df -h / /scratch 2>/dev/null | tail -2; free -g | head -2; nproc
timeout 10 curl -sI https://huggingface.co | head -1
python3 -c "import torch;print('torch',torch.__version__)" 2>/dev/null
