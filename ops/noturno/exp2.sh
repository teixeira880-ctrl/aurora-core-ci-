#!/bin/bash
E=/scratch/exp_fusao
PB=$(ls -d /root/.cache/huggingface/hub/models--Qwen--Qwen3-4B-Instruct-2507/snapshots/*/ | head -1)
cd /root/llama.cpp
/root/venv-gguf/bin/python convert_hf_to_gguf.py $PB --outtype f16 --outfile $E/base.f16.gguf > $E/conv_base.txt 2>&1
./build/bin/llama-quantize $E/base.f16.gguf $E/base.q4.gguf Q4_K_M > /dev/null 2>&1
rm -f $E/*.f16.gguf
sha256sum $E/*.q4.gguf | cut -c1-12,65-
cd /root/llama.cpp; git log -1 --format="llama.cpp %h %ci"; ls -la --time-style=+%d/%H:%M build/bin/llama-quantize
grep -n "aurora-4b" /root/noturno_src/ciclo_noturno.sh | grep -i "create\|cp \|promov" | head
grep -rln "ollama create aurora-4b " /root/*.sh /root/noturno_src 2>/dev/null | head
echo FIM_EXP2
