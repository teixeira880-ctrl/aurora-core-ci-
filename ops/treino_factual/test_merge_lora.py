import json, os, sys, torch
from safetensors.torch import save_file
sys.path.insert(0, os.path.dirname(__file__))
import merge_lora as M


def test_fusao_aplica_todos_os_modulos(tmp_path):
    base, ad, out = tmp_path / "base", tmp_path / "ad", tmp_path / "out"
    base.mkdir(); ad.mkdir()
    W = torch.zeros(4, 6, dtype=torch.bfloat16)
    save_file({"model.layers.0.self_attn.q_proj.weight": W, "model.norm.weight": torch.ones(4)}, str(base / "model.safetensors"))
    (base / "config.json").write_text("{}")
    A, B = torch.ones(2, 6), torch.ones(4, 2) * 0.5
    save_file({"base_model.model.model.layers.0.self_attn.q_proj.lora_A.weight": A,
               "base_model.model.model.layers.0.self_attn.q_proj.lora_B.weight": B}, str(ad / "adapter_model.safetensors"))
    (ad / "adapter_config.json").write_text(json.dumps({"r": 2, "lora_alpha": 4}))
    n, dif = M.fundir(str(base), str(ad), str(out))
    from safetensors import safe_open
    with safe_open(str(out / "model.safetensors"), "pt") as s: w = s.get_tensor("model.layers.0.self_attn.q_proj.weight").float()
    assert n == 1 and abs(w[0, 0].item() - 2.0) < 1e-2 and (out / "config.json").exists()   # escala 2 × (0,5·1·2) = 2


def test_modulo_sem_correspondencia_falha(tmp_path):
    base, ad = tmp_path / "base", tmp_path / "ad"; base.mkdir(); ad.mkdir()
    save_file({"model.x.weight": torch.zeros(2, 2)}, str(base / "model.safetensors"))
    save_file({"base_model.model.model.y.lora_A.weight": torch.ones(1, 2), "base_model.model.model.y.lora_B.weight": torch.ones(2, 1)}, str(ad / "adapter_model.safetensors"))
    (ad / "adapter_config.json").write_text(json.dumps({"r": 1, "lora_alpha": 1}))
    try: M.fundir(str(base), str(ad), str(tmp_path / "o")); assert False
    except AssertionError as e: assert "sem correspondência" in str(e)
