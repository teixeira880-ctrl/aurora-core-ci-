#!/bin/bash
echo "== $(date -u +%T) repor aurora-4b na GPU"
curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","keep_alive":0}' >/dev/null; sleep 8
timeout 180 curl -s http://127.0.0.1:11434/api/generate -d '{"model":"aurora-4b","prompt":"ok","stream":false,"keep_alive":-1,"options":{"num_predict":1}}' | head -c 80; echo
curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys;[print("ollama",m["name"],round(m.get("size_vram",0)/1e9,1),"GB VRAM de",round(m.get("size",0)/1e9,1)) for m in json.load(sys.stdin)["models"]]'
nvidia-smi --query-gpu=memory.used --format=csv,noheader
echo "== regressão completa"; timeout 900 bash /root/reg_check4.sh > /root/reg_pos_ensaio.txt 2>&1
grep -nE "[0-9]+/24|PASSOU|FALHOU|RESULTADO|total|SONDA" /root/reg_pos_ensaio.txt | tail -15
ls -t /root/reg_*.txt 2>/dev/null | head -3
echo FIM_REPOR
