"""Afina o Qwen3.8-27B com LoRA nos dados de construir_dados.py → adaptador da Aurora-27B (pesos nossos).

GPU com 70 GB ou mais: LoRA em bf16. Abaixo disso: QLoRA em 4 bits (bitsandbytes).
Só o modelo de linguagem é treinado; a parte de visão fica igual à do Qwen.

Uso (na GPU):
  python treinar.py --dados dados/ --saida /root/aurora27b --passos 5     # ensaio curto: verifica memória e camadas treinadas
  python treinar.py --dados dados/ --saida /root/aurora27b                # treino completo
"""
import argparse
import json
import sys
from pathlib import Path

BASE = "Qwen/Qwen3.8-27B"


def vram_gb():
    import torch
    return torch.cuda.get_device_properties(0).total_memory / 2**30 if torch.cuda.is_available() else 0.0


def carregar_modelo(base, quatro_bits):
    import torch
    import transformers as T
    kw = {"dtype": torch.bfloat16, "device_map": "auto", "attn_implementation": "sdpa"}
    if quatro_bits:
        kw["quantization_config"] = T.BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                                                         bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
    ultimo = None
    for cls in ("AutoModelForMultimodalLM", "AutoModelForImageTextToText", "AutoModelForCausalLM"):
        if hasattr(T, cls):
            try:
                return getattr(T, cls).from_pretrained(base, **kw)
            except (ValueError, KeyError) as e:   # classe sem mapeamento para esta arquitetura: tenta a seguinte
                ultimo = e
    raise SystemExit("Não foi possível carregar %s: %s" % (base, ultimo))


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--dados", type=Path, required=True)
    ap.add_argument("--saida", type=Path, required=True)
    ap.add_argument("--base", default=BASE)
    ap.add_argument("--passos", type=int, default=-1, help="limite de passos (ensaio); -1 = épocas completas")
    ap.add_argument("--epocas", type=float, default=2.0)
    ap.add_argument("--rank", type=int, default=16)
    ap.add_argument("--lr", type=float, default=1e-4)
    ap.add_argument("--max-len", type=int, default=4096)
    a = ap.parse_args(argv)

    rel = json.loads((a.dados / "relatorio.json").read_text(encoding="utf-8"))
    if not rel.get("treino"):
        raise SystemExit("Sem exemplos de treino (ver relatorio.json)")
    from datasets import load_dataset
    from peft import LoraConfig
    from transformers import AutoTokenizer
    from trl import SFTConfig, SFTTrainer

    g = vram_gb()
    quatro_bits = g < 70
    print("GPU: %.0f GB → %s" % (g, "QLoRA 4 bits" if quatro_bits else "LoRA bf16"), flush=True)
    ds = load_dataset("json", data_files={"train": str(a.dados / "treino.jsonl"), "eval": str(a.dados / "validacao.jsonl")})
    # Prompt = conversa até à última pergunta; completion = última resposta. A perda conta só a resposta
    # (não exige marcas especiais no modelo de conversa do Qwen).
    ds = ds.map(lambda x: {"prompt": x["messages"][:-1], "completion": x["messages"][-1:]}, remove_columns=["messages"])
    tok = AutoTokenizer.from_pretrained(a.base)
    modelo = carregar_modelo(a.base, quatro_bits)

    lora = LoraConfig(r=a.rank, lora_alpha=2 * a.rank, lora_dropout=0.05, task_type="CAUSAL_LM",
                      target_modules="all-linear", exclude_modules=r".*(visual|vision|mtp|lm_head).*")
    cfg = SFTConfig(
        output_dir=str(a.saida / "checkpoints"), num_train_epochs=a.epocas, max_steps=a.passos,
        per_device_train_batch_size=1, gradient_accumulation_steps=16, learning_rate=a.lr, lr_scheduler_type="cosine",
        warmup_steps=10, bf16=__import__("torch").cuda.is_available(), gradient_checkpointing=True, max_length=a.max_len, completion_only_loss=True,
        logging_steps=5, eval_strategy="steps", eval_steps=50, save_steps=200, save_total_limit=2, report_to=[], seed=7,
    )
    tr = SFTTrainer(model=modelo, args=cfg, train_dataset=ds["train"], eval_dataset=ds["eval"], processing_class=tok, peft_config=lora)
    tr.model.print_trainable_parameters()
    tr.train()
    met = tr.evaluate()
    destino = a.saida / ("adaptador_ensaio" if a.passos > 0 else "adaptador")
    tr.model.save_pretrained(destino)
    tok.save_pretrained(destino)
    (destino / "treino_aurora.json").write_text(json.dumps({
        "base": a.base, "quatro_bits": quatro_bits, "rank": a.rank, "lr": a.lr, "epocas": a.epocas, "passos": a.passos,
        "dados_sha256": rel["sha256"], "exemplos": {"treino": rel["treino"], "validacao": rel["validacao"]}, "avaliacao": met,
    }, indent=1), encoding="utf-8")
    print("Adaptador gravado em", destino, "· perda de validação", met.get("eval_loss"))
    return 0


if __name__ == "__main__":
    sys.exit(main())
