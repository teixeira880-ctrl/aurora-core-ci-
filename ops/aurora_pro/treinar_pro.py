"""Aurora Pro · ciclo de treino LoRA sobre Qwen/Qwen4-35B-A3B (Apache 2.0) com os dados RFT verificados, segundo a receita
oficial da Unsloth para o Qwen4 (FastModel, especialistas em NF4, LoRA na atenção; visão, especialistas e engram congelados).
Modos:
  --verificar   4 exemplos genéricos (ou os primeiros RFT), 2 passos: mede a memória e confirma que o ciclo funciona.
  (sem opção)   treina com todos os exemplos RFT filtrados e grava o adaptador (+ adaptador GGUF para o Ollama).
Regras: só fora do ciclo noturno; liberta os modelos do Ollama antes de carregar (voltam a pedido); não mexe no vLLM, no gateway
nem no aurora-4b; o adaptador só entra em produção depois de bater o modelo de origem no exame reservado."""
import glob, json, os, subprocess, sys, time, urllib.request
os.environ.setdefault("UNSLOTH_DISABLE_STATISTICS", "1")
BASE = "/scratch/hf/Qwen4-35B-A3B"; MAXLEN = 3072


def livre():
    try:
        for m in json.load(urllib.request.urlopen("http://127.0.0.1:11434/api/ps", timeout=10)).get("models", []):
            urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/api/generate", json.dumps({"model": m["name"], "keep_alive": 0}).encode(),
                                                          {"Content-Type": "application/json"}), timeout=60).read()
    except Exception as e: print("aviso ollama:", e)


def main():
    verificar = "--verificar" in sys.argv
    while subprocess.run(["systemctl", "is-active", "--quiet", "aurora-noturno.service"]).returncode == 0: time.sleep(60)
    if subprocess.run(["python3", "/opt/aurora/exame/teste_isolamento.py"]).returncode != 0: sys.exit("isolamento do exame falhou: não treino")
    from unsloth import FastModel            # tem de vir antes do transformers/trl
    import torch
    from datasets import Dataset
    from transformers import AutoTokenizer
    from trl import SFTConfig, SFTTrainer
    linhas = [json.loads(l) for f in sorted(glob.glob("/scratch/aurora_pro/rft_*.jsonl")) for l in open(f, encoding="utf-8")]
    if not linhas and verificar:   # antes de haver dados: 4 exemplos genéricos (não são do exame)
        linhas = [{"messages": [{"role": "user", "content": f"Quanto é {a} + {a}?"}, {"role": "assistant", "content": f"{a} + {a} = {2 * a}\nRESPOSTA: {2 * a}"}]} for a in (3, 7, 11, 19)]
    if not linhas: sys.exit("sem dados RFT filtrados em /scratch/aurora_pro")
    if verificar: linhas = linhas[:4]
    tok = AutoTokenizer.from_pretrained(BASE, trust_remote_code=True)
    ids, cortados = [], 0
    for l in linhas:      # preparar antes de carregar o modelo (as camadas descarregadas usam a RAM)
        r = tok.apply_chat_template(l["messages"], tokenize=True, return_dict=True)
        seq = r["input_ids"]
        if hasattr(seq, "tolist"): seq = seq.tolist()
        while seq and isinstance(seq[0], list): seq = seq[0]          # o tokenizador pode devolver um lote de 1: [[...]]
        if len(seq) <= MAXLEN: ids.append({"input_ids": seq})
        else: cortados += 1
    print(f"exemplos: {len(ids)} (fora por passarem {MAXLEN} tokens: {cortados}); tokens do 1.º: {len(ids[0]['input_ids']) if ids else 0}", flush=True)
    livre(); torch.cuda.empty_cache()
    model, proc = FastModel.from_pretrained(model_name=BASE, max_seq_length=MAXLEN, load_in_4bit=True, full_finetuning=False,
                                            trust_remote_code=True, offload_layers="auto")
    print("memória GPU após carregar: %.1f GB" % (torch.cuda.memory_allocated() / 1e9), flush=True)
    model = FastModel.get_peft_model(model, finetune_vision_layers=False, finetune_language_layers=True, finetune_attention_modules=True,
                                     finetune_mlp_modules=False, r=32, lora_alpha=32, lora_dropout=0, bias="none",
                                     use_gradient_checkpointing="unsloth", random_state=3407)
    dia = time.strftime("%Y%m%d"); out = f"/scratch/aurora_pro/ciclo_{dia}" + ("_verif" if verificar else "")
    args = SFTConfig(output_dir=out, max_length=MAXLEN, packing=False, per_device_train_batch_size=1, gradient_accumulation_steps=8,
                     num_train_epochs=1, max_steps=2 if verificar else -1, learning_rate=1e-4, lr_scheduler_type="cosine", warmup_ratio=0.03,
                     logging_steps=5, save_strategy="no", report_to=[], bf16=True)
    tr = SFTTrainer(model=model, args=args, train_dataset=Dataset.from_list(ids), processing_class=getattr(proc, "tokenizer", proc))
    t = time.time(); tr.train()
    print("treino: %.0f s | pico de memória %.1f GB" % (time.time() - t, torch.cuda.max_memory_allocated() / 1e9), flush=True)
    model.save_pretrained(out + "/adapter"); proc.save_pretrained(out + "/adapter")
    try: model.save_pretrained_gguf(out + "/adapter_gguf", proc, save_method="lora", quantization_method="q8_0"); print("adaptador GGUF gravado")
    except Exception as e: print("aviso GGUF:", type(e).__name__, str(e)[:200])
    json.dump({"base": "Qwen/Qwen4-35B-A3B", "exemplos": len(ids), "fora_por_tamanho": cortados, "lora": {"r": 32, "alpha": 32, "alvos": "atenção (receita Unsloth)"},
               "lr": 1e-4, "dados": "RFT verificado por regra; professor = o próprio modelo de origem; sem modelos comerciais", "verificacao": verificar},
              open(out + "/ciclo.json", "w"), indent=1, ensure_ascii=False)
    print("FIM_TREINO", out)


if __name__ == "__main__":
    main()
