"""Fusão LoRA → modelo completo, feita à mão (W += escala·B·A), sem depender do PeftModel.

Porquê: o PeftModel.from_pretrained(...).merge_and_unload() estava a devolver o modelo base sem alterações
(diferença 0 em todas as camadas), por isso todos os modelos «treinados» saíam iguais à base.
Aqui cada módulo do adaptador é somado explicitamente e no fim verifica-se que TODOS foram aplicados.

Uso: python merge_lora.py BASE_HF_ID_OU_PASTA ADAPTADOR SAIDA
"""
import glob, json, os, shutil, sys
import torch
from safetensors import safe_open
from safetensors.torch import save_file


def _pasta_base(base):
    if os.path.isdir(base): return base
    from huggingface_hub import snapshot_download
    return snapshot_download(base, allow_patterns=["*.safetensors", "*.json", "*.txt", "tokenizer*", "merges.txt", "vocab.json"])


def deltas(adaptador):
    cfg = json.load(open(os.path.join(adaptador, "adapter_config.json")))
    r, alfa = cfg["r"], cfg.get("lora_alpha", cfg["r"])
    escala = alfa / (r ** 0.5) if cfg.get("use_rslora") else alfa / r
    A, B = {}, {}
    with safe_open(os.path.join(adaptador, "adapter_model.safetensors"), "pt") as s:
        for k in s.keys():
            m = k.replace("base_model.model.", "", 1)
            if ".lora_A." in k: A[m.split(".lora_A.")[0]] = s.get_tensor(k)
            elif ".lora_B." in k: B[m.split(".lora_B.")[0]] = s.get_tensor(k)
    assert A and set(A) == set(B), "adaptador incompleto: %d A, %d B" % (len(A), len(B))
    return {mod + ".weight": (A[mod], B[mod]) for mod in A}, escala


def fundir(base, adaptador, saida):
    pb = _pasta_base(base); ds, escala = deltas(adaptador)
    os.makedirs(saida, exist_ok=True); feitos = set(); maxdif = 0.0
    for f in sorted(glob.glob(os.path.join(pb, "*.safetensors"))):
        out = {}
        with safe_open(f, "pt") as s:
            meta = s.metadata()
            for k in s.keys():
                w = s.get_tensor(k)
                if k in ds:
                    a, b = ds[k]
                    d = (b.float() @ a.float()) * escala
                    assert d.shape == w.shape, "forma diferente em %s: %s vs %s" % (k, tuple(d.shape), tuple(w.shape))
                    w2 = (w.float() + d).to(w.dtype)
                    maxdif = max(maxdif, (w2.float() - w.float()).abs().max().item()); w = w2; feitos.add(k)
                out[k] = w.contiguous()
        save_file(out, os.path.join(saida, os.path.basename(f)), metadata=meta or {"format": "pt"})
    for f in os.listdir(pb):
        if not f.endswith(".safetensors") and os.path.isfile(os.path.join(pb, f)): shutil.copy(os.path.join(pb, f), os.path.join(saida, f))
    falta = set(ds) - feitos
    assert not falta, "módulos do adaptador sem correspondência na base: %d (ex.: %s)" % (len(falta), sorted(falta)[:3])
    assert maxdif > 0, "a fusão não alterou nenhum peso"
    print("fusão: %d módulos aplicados, escala %.3g, diferença máxima %.4g" % (len(feitos), escala, maxdif), flush=True)
    return len(feitos), maxdif


if __name__ == "__main__":
    fundir(sys.argv[1], sys.argv[2], sys.argv[3])
