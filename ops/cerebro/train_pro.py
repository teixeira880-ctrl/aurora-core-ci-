"""Aurora Pro: QLoRA 4-bit no Qwen3-32B (dois modos). Mantém o raciocínio <think> dos exemplos do DeepSeek e marca cada pergunta com
/think ou /no_think, para o modelo aprender quando pensar. Reutiliza ChatDataset/collator/export_gguf de /root/train_aurora_lora.py.
Uso: python train_pro.py --data DIR --out DIR [--base Qwen/Qwen3-32B] [--epochs 1] [--lr 1e-4] [--rank 32] [--max-len 4096]"""
import argparse, json, math, os, random, shutil, sys, time
from pathlib import Path
sys.path.insert(0, "/root")
import torch, train_aurora_lora as T


def carregar(path, seed):
    rows = []
    for l in Path(path).read_text(encoding="utf-8").splitlines():
        if not l.strip(): continue
        msgs = [dict(m) for m in json.loads(l)["messages"]]
        pensa = any(m["role"] == "assistant" and "</think>" in m["content"] for m in msgs)
        for m in reversed(msgs):
            if m["role"] == "user": m["content"] = m["content"].rstrip() + (" /think" if pensa else " /no_think"); break
        rows.append(msgs)
    random.Random(seed).shuffle(rows); return rows


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--data", required=True); ap.add_argument("--out", required=True)
    ap.add_argument("--base", default="Qwen/Qwen3-32B"); ap.add_argument("--epochs", type=float, default=1.0)
    ap.add_argument("--lr", type=float, default=1e-4); ap.add_argument("--rank", type=int, default=32)
    ap.add_argument("--max-len", type=int, default=4096); ap.add_argument("--accum", type=int, default=16)
    a = ap.parse_args()
    from transformers import AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig, Trainer, TrainingArguments
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training, PeftModel
    out = Path(a.out); out.mkdir(parents=True, exist_ok=True)
    tok = AutoTokenizer.from_pretrained(a.base); tok.pad_token = tok.pad_token or tok.eos_token
    tr = T.ChatDataset(carregar(Path(a.data) / "train.jsonl", 42), tok, a.max_len); va = T.ChatDataset(carregar(Path(a.data) / "valid.jsonl", 42)[:300], tok, a.max_len)
    print(f"Pro: {len(tr)} exemplos ({tr.skipped} ignorados), validação {len(va)}", flush=True)
    q = BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4", bnb_4bit_compute_dtype=torch.bfloat16, bnb_4bit_use_double_quant=True)
    model = AutoModelForCausalLM.from_pretrained(a.base, quantization_config=q, dtype=torch.bfloat16, attn_implementation="sdpa", device_map={"": 0})
    model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
    model = get_peft_model(model, LoraConfig(r=a.rank, lora_alpha=a.rank * 2, lora_dropout=0.05, bias="none", task_type="CAUSAL_LM",
                                             target_modules=["q_proj", "k_proj", "v_proj", "o_proj", "gate_proj", "up_proj", "down_proj"]))
    model.print_trainable_parameters()
    steps = math.ceil(len(tr) / a.accum * a.epochs)
    import inspect; ok = set(inspect.signature(TrainingArguments.__init__).parameters)
    args = TrainingArguments(**{k: v for k, v in dict(output_dir=str(out / "checkpoints"), per_device_train_batch_size=1, per_device_eval_batch_size=1,
        gradient_accumulation_steps=a.accum, num_train_epochs=a.epochs, learning_rate=a.lr, lr_scheduler_type="cosine",
        warmup_steps=max(1, steps * 3 // 100), bf16=True, logging_steps=5, eval_strategy="steps", eval_steps=max(20, steps // 5),
        save_strategy="steps", save_steps=max(50, steps // 5), save_total_limit=1, report_to="none", remove_unused_columns=False,
        optim="paged_adamw_8bit", seed=42).items() if k in ok})
    t = Trainer(model=model, args=args, train_dataset=tr, eval_dataset=va, data_collator=T.make_collator(tok.pad_token_id))
    antes = t.evaluate()["eval_loss"]; t.train(); depois = t.evaluate()["eval_loss"]
    print(f"Perda de validação: antes {antes:.4f} → depois {depois:.4f}", flush=True)
    model.save_pretrained(out / "adapter"); tok.save_pretrained(out / "adapter")
    del model, t; torch.cuda.empty_cache()
    print("A fundir em bf16 (CPU)…", flush=True)
    base = AutoModelForCausalLM.from_pretrained(a.base, dtype=torch.bfloat16, device_map={"": "cpu"})
    merged = PeftModel.from_pretrained(base, out / "adapter").merge_and_unload(); merged.save_pretrained(out / "merged", safe_serialization=True)
    from huggingface_hub import snapshot_download
    src = Path(snapshot_download(a.base, allow_patterns=["tokenizer*", "vocab.json", "merges.txt", "special_tokens_map.json"]))
    for f in src.iterdir():
        if f.is_file(): shutil.copy(f, out / "merged" / f.name)
    (out / "resumo.json").write_text(json.dumps({"base": a.base, "exemplos": len(tr), "eval_loss_antes": antes, "eval_loss_depois": depois}, indent=1))
    T.export_gguf(out / "merged", out / "gguf"); print("✅ FIM Pro", flush=True)


if __name__ == "__main__":
    main()
