"""Bounded real GPU QLoRA experiment; import is safe without GPU dependencies."""
from __future__ import annotations

import importlib.metadata
import json
import os
import platform
import re
import shutil
import time
from pathlib import Path

from lab import SYSTEM, digest, quota_check, require_provider_authorization, score, sha, write_json


def checkpoint_context(config, revision, data_manifest):
    return {"config_sha256": digest(config), "model_revision": revision,
            "dataset_manifest_sha256": digest(data_manifest)}


def validate_resume(source, context):
    source = Path(source)
    old = json.loads((source/"run.json").read_text(encoding="utf-8"))
    if old["context"] != context:
        raise ValueError("Resume refused: configuration, model revision or dataset changed")
    candidates = sorted((source/"checkpoints").glob("checkpoint-*"),
                        key=lambda p: int(p.name.split("-")[-1]))
    for candidate in reversed(candidates):
        manifest_path = candidate/"checkpoint-integrity.json"
        if not manifest_path.exists(): continue
        manifest = json.loads(manifest_path.read_text())
        required = {"trainer_state.json", "optimizer.pt", "scheduler.pt", "adapter_model.safetensors"}
        if not required.issubset(manifest): continue
        if any(Path(n).is_absolute() or ".." in Path(n).parts for n in manifest):
            raise ValueError("Unsafe checkpoint path")
        if any((candidate/n).is_symlink() or sha(candidate/n) != h for n,h in manifest.items()):
            raise ValueError("Corrupt checkpoint")
        return candidate
    raise ValueError("No complete verified checkpoint available")


def run(root, output, run_id, resume_root=None):
    require_provider_authorization()
    root, output = Path(root), Path(output)
    if not re.fullmatch(r"[a-zA-Z0-9_-]{1,64}", run_id): raise ValueError("Invalid run id")
    config = json.loads((root/"config.json").read_text())
    if config["budget_eur"] != 0 or config["publish"] is not False:
        raise ValueError("Only private zero-budget runs allowed")
    if not 1 <= config["max_steps"] <= 2000 or not 1 <= config["session_minutes"] <= 480:
        raise ValueError("Run limits exceeded")
    quota = json.loads((root/"quota.json").read_text())
    quota_check(quota, config["session_minutes"]/60)
    if output.exists(): raise ValueError("Use a new output directory; do not overwrite evidence")
    os.environ.update(HF_HUB_DISABLE_TELEMETRY="1", WANDB_DISABLED="true", TOKENIZERS_PARALLELISM="false")
    # Imports are delayed so the host can validate data/checkpoints without installing ML packages.
    import torch
    from torch.utils.data import Dataset
    from huggingface_hub import model_info
    from transformers import (AutoModelForCausalLM, AutoTokenizer, BitsAndBytesConfig,
                              Trainer, TrainerCallback, TrainingArguments, set_seed)
    from peft import LoraConfig, get_peft_model, prepare_model_for_kbit_training
    torch_version=tuple(int(n) for n in torch.__version__.split('+')[0].split('.')[:2])
    if torch_version < (2,6): raise RuntimeError("PyTorch >=2.6 required for safe Trainer checkpoint loading")
    if not torch.cuda.is_available(): raise RuntimeError("CUDA GPU required; CPU/TPU fallback disabled")
    if torch.cuda.get_device_properties(0).total_memory < 12*1024**3:
        raise RuntimeError("At least 12 GiB GPU memory required for this initial configuration")
    set_seed(config["seed"])
    manifest = json.loads((root/"data"/"manifest.json").read_text())
    for name,h in manifest["files"].items():
        if name not in {"train.json", "dev.json", "test.json"} or sha(root/"data"/name) != h:
            raise ValueError("Dataset integrity failure")
    rows = {n: json.loads((root/"data"/f"{n}.json").read_text()) for n in ("train", "dev", "test")}
    # A resumed run resolves the original immutable revision, not the current upstream main.
    revision = (json.loads((Path(resume_root)/"run.json").read_text())["context"]["model_revision"]
                if resume_root else model_info(config["model_id"], revision=config["model_revision"]).sha)
    if not re.fullmatch(r"[0-9a-f]{40}", revision): raise ValueError("Immutable model revision required")
    context = checkpoint_context(config, revision, manifest)
    previous_checkpoint = validate_resume(resume_root, context) if resume_root else None
    output.mkdir(parents=True)
    started = time.monotonic()
    record = {"run_id": run_id, "context": context, "configuration": config, "status": "loading",
              "inference": "real CUDA, no fixtures", "python": platform.python_version(),
              "packages": {n: importlib.metadata.version(n) for n in
                           ("torch", "transformers", "peft", "accelerate", "bitsandbytes", "safetensors")},
              "gpu": torch.cuda.get_device_name(0), "visible_gpus": torch.cuda.device_count(),
              "training_gpus": 1, "quota_observation": quota, "production_ready": False}
    write_json(output/"run.json", record)
    try:
        dtype = torch.bfloat16 if torch.cuda.is_bf16_supported() else torch.float16
        tokenizer = AutoTokenizer.from_pretrained(config["model_id"], revision=revision, trust_remote_code=False)
        tokenizer.pad_token = tokenizer.eos_token
        tokenizer.padding_side = "right"
        model = AutoModelForCausalLM.from_pretrained(
            config["model_id"], revision=revision, trust_remote_code=False, use_safetensors=True,
            quantization_config=BitsAndBytesConfig(load_in_4bit=True, bnb_4bit_quant_type="nf4",
                bnb_4bit_use_double_quant=True, bnb_4bit_compute_dtype=dtype),
            device_map={"": 0}, torch_dtype=dtype)
        model.config.use_cache = False

        def prompt_ids(prompt):
            return tokenizer.apply_chat_template(
                [{"role":"system", "content":SYSTEM}, {"role":"user", "content":prompt}],
                tokenize=True, add_generation_prompt=True, enable_thinking=False)

        def evaluate():
            results = []
            model.eval()
            for row in rows["test"]:
                remaining=config["session_minutes"]*60-(time.monotonic()-started)
                if remaining <= 0: raise TimeoutError("Session budget exhausted during evaluation")
                ids = prompt_ids(row["prompt"])
                if len(ids) > config["max_length"]: raise ValueError("Test prompt too long")
                inputs = torch.tensor([ids], device="cuda:0")
                t0 = time.monotonic()
                with torch.inference_mode():
                    generated = model.generate(input_ids=inputs, attention_mask=torch.ones_like(inputs),
                        max_new_tokens=config["max_new_tokens"], do_sample=False,
                        max_time=min(30,remaining),
                        pad_token_id=tokenizer.pad_token_id, eos_token_id=tokenizer.eos_token_id)
                text = tokenizer.decode(generated[0, len(ids):], skip_special_tokens=True)
                results.append({"id":row["id"], "category":row["category"], "text":text,
                                "passed":score(text,row["expected"]), "seconds":time.monotonic()-t0})
            return {"passed":sum(x["passed"] for x in results), "total":len(results), "cases":results,
                    "test_sha256":sha(root/"data"/"test.json"), "metric":"strict JSON and exact argument equality"}

        if resume_root:
            evaluation = json.loads((Path(resume_root)/"evaluation.json").read_text())
            if evaluation["before"]["test_sha256"] != sha(root/"data"/"test.json"):
                raise ValueError("Baseline test set changed")
        else:
            evaluation = {"before":evaluate(), "after":None, "external_engineering_review":False}
        write_json(output/"evaluation.json", evaluation)
        model = prepare_model_for_kbit_training(model, use_gradient_checkpointing=True)
        model = get_peft_model(model, LoraConfig(r=config["lora_r"], lora_alpha=config["lora_alpha"],
                    lora_dropout=0.05, target_modules=["q_proj", "k_proj", "v_proj", "o_proj"],
                    bias="none", task_type="CAUSAL_LM"))

        class Examples(Dataset):
            def __init__(self, examples):
                self.items=[]
                for row in examples:
                    prefix = prompt_ids(row["prompt"])
                    answer = json.dumps(row["expected"], ensure_ascii=False)
                    suffix = tokenizer.encode(answer, add_special_tokens=False) + [tokenizer.eos_token_id]
                    ids = prefix + suffix
                    if len(ids) > config["max_length"]: raise ValueError("Training truncation refused")
                    self.items.append({"input_ids":ids,"attention_mask":[1]*len(ids),
                                       "labels":[-100]*len(prefix)+suffix})
            def __len__(self): return len(self.items)
            def __getitem__(self, index): return self.items[index]

        def collate(examples):
            width=max(len(e["input_ids"]) for e in examples)
            return {k:torch.tensor([e[k]+[pad]*(width-len(e[k])) for e in examples])
                    for k,pad in (("input_ids",tokenizer.pad_token_id),("attention_mask",0),("labels",-100))}

        class Guard(TrainerCallback):
            def on_step_end(self, args, state, control, **kwargs):
                if time.monotonic()-started >= config["session_minutes"]*60:
                    control.should_training_stop=True; control.should_save=True
                return control
            def on_save(self, args, state, control, **kwargs):
                directory=Path(args.output_dir)/f"checkpoint-{state.global_step}"
                hashes={str(p.relative_to(directory)):sha(p) for p in directory.rglob("*") if p.is_file()}
                write_json(directory/"checkpoint-integrity.json", hashes)
                return control

        resume_path=None
        if previous_checkpoint:
            target=output/"checkpoints"/previous_checkpoint.name
            shutil.copytree(previous_checkpoint,target)
            resume_path=str(target)
        args=TrainingArguments(output_dir=str(output/"checkpoints"), max_steps=config["max_steps"],
             per_device_train_batch_size=1, per_device_eval_batch_size=1,
             gradient_accumulation_steps=config["gradient_accumulation_steps"],
             learning_rate=config["learning_rate"], warmup_ratio=0.05,
             fp16=dtype==torch.float16, bf16=dtype==torch.bfloat16,
             gradient_checkpointing=True, optim="paged_adamw_8bit", save_strategy="steps",
             save_steps=config["save_steps"], save_total_limit=2, logging_steps=1,
             eval_strategy="steps", eval_steps=config["save_steps"], report_to=[],
             push_to_hub=False, save_safetensors=True, seed=config["seed"], data_seed=config["seed"],
             dataloader_num_workers=0, remove_unused_columns=False)
        trainer=Trainer(model=model,args=args,train_dataset=Examples(rows["train"]),
                        eval_dataset=Examples(rows["dev"]),data_collator=collate,callbacks=[Guard()])
        model.train()
        trainer.train(resume_from_checkpoint=resume_path)
        evaluation["after"]=evaluate()
        evaluation["delta_passed"]=evaluation["after"]["passed"]-evaluation["before"]["passed"]
        evaluation["promotion_allowed"]=False
        write_json(output/"evaluation.json",evaluation)
        export=output/"export"; export.mkdir()
        model.save_pretrained(export,safe_serialization=True)
        record.update(status="completed", global_step=trainer.state.global_step,
                      wall_seconds=time.monotonic()-started, max_gpu_memory_bytes=torch.cuda.max_memory_allocated(0),
                      promotion_allowed=False)
        write_json(output/"run.json",record)
        for name in ("evaluation.json","run.json"): shutil.copyfile(output/name,export/name)
        names=("adapter_config.json","adapter_model.safetensors","evaluation.json","run.json")
        write_json(export/"export-manifest.json",{"files":{n:sha(export/n) for n in names},"publish":False})
        print(json.dumps({"status":"completed", "before":evaluation["before"]["passed"],
                          "after":evaluation["after"]["passed"], "total":evaluation["after"]["total"],
                          "steps":trainer.state.global_step, "export":str(export)}))
    except Exception as exc:
        # Exception messages may contain external service details. Persist only the error class.
        record.update(status="failed", error_type=type(exc).__name__, wall_seconds=time.monotonic()-started)
        write_json(output/"run.json",record)
        raise
