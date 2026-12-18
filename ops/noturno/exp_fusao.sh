#!/bin/bash
# Experiência: a fusão LoRA chega ao GGUF? (não toca na produção)
set -x
E=/scratch/exp_fusao; rm -rf $E; mkdir -p $E
cd /root/treino_factual
/root/venv/bin/python - <<'PY'
import sys, torch, glob, os
sys.path.insert(0,"/root"); sys.argv=["x"]
import train_aurora_lora as T, merge_lora
from safetensors import safe_open
print("BASE", T.BASE)
merge_lora.fundir(T.BASE, "/scratch/noturno/lora/adapter", "/scratch/exp_fusao/merged")
pb = merge_lora._pasta_base(T.BASE)
k="model.layers.10.self_attn.q_proj.weight"
for d in (pb, "/scratch/exp_fusao/merged"):
    for f in glob.glob(d+"/*.safetensors"):
        with safe_open(f,"pt") as s:
            if k in s.keys(): t=s.get_tensor(k).float(); print(d[-40:], os.path.basename(f), t.flatten()[:4].tolist(), float(t.abs().mean()))
PY
cd /root/llama.cpp
for d in merged; do
  /root/venv-gguf/bin/python convert_hf_to_gguf.py $E/$d --outtype f16 --outfile $E/$d.f16.gguf 2>&1 | tail -2
  ./build/bin/llama-quantize $E/$d.f16.gguf $E/$d.q4.gguf Q4_K_M 2>&1 | tail -1
done
sha256sum $E/*.gguf | cut -c1-12
/root/venv-gguf/bin/python - <<'PY'
import sys; sys.path.insert(0,"/root/llama.cpp/gguf-py")
from gguf import GGUFReader
import numpy as np
a=GGUFReader("/scratch/exp_fusao/merged.f16.gguf")
n="blk.10.attn_q.weight"
t=[x for x in a.tensors if x.name==n][0]; print("f16 merged", np.asarray(t.data).flatten()[:4])
b=GGUFReader("/usr/share/ollama/.ollama/models/blobs/sha256-ec6ff7e7df4727d55114a40694216593b5631c3a82199ee8f0d858d4ec39b7ef")
print("prod tensores", len(b.tensors), [x.tensor_type.name for x in b.tensors[:3]])
PY
echo FIM_EXP
