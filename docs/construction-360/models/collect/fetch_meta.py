import json, sys, urllib.request
UA={"User-Agent":"python-urllib-metadata-client"}
def get(u, raw=False):
    r=urllib.request.urlopen(urllib.request.Request(u,headers=UA),timeout=30).read()
    return r if raw else json.loads(r)
C=["Qwen/Qwen3.8-27B","Qwen/Qwen3.6-27B","Qwen/Qwen3.6-35B-A3B","Qwen/Qwen3-Coder-30B-A3B-Instruct","google/gemma-4-31B-it","google/gemma-4-26B-A4B-it",
   "openai/gpt-oss-20b","openai/gpt-oss-120b","zai-org/GLM-5.3-Flash","zai-org/GLM-5.2","deepseek-ai/DeepSeek-V4-Flash","deepseek-ai/DeepSeek-V4.1-Flash",
   "deepseek-ai/DeepSeek-V4-Pro","deepseek-ai/DeepSeek-OCR","baidu/Unlimited-OCR-2"]
res={}
for m in C:
    try:
        i=get("https://huggingface.co/api/models/"+m)
        sha=i["sha"]; files=[s["rfilename"] for s in i.get("siblings",[])]
        lic_files=[f for f in files if f.upper().startswith(("LICENSE","LICENCE"))]
        lic_head=None
        if lic_files:
            t=get("https://huggingface.co/%s/resolve/%s/%s"%(m,sha,lic_files[0]),raw=True)[:20000].decode("utf-8","replace")
            lic_head=" ".join(t.split()[:12]); lic_len=len(t)
        cfg=json.loads(get("https://huggingface.co/%s/resolve/%s/config.json"%(m,sha),raw=True)) if "config.json" in files else {}
        tc=cfg.get("text_config",cfg)
        st=i.get("safetensors") or {}
        res[m]={"sha":sha,"license_tag":(i.get("cardData") or {}).get("license"),"license_file":lic_files,"license_head":lic_head,
                "gated":i.get("gated"),"last_modified":i.get("lastModified"),"params_total":st.get("total"),"dtypes":st.get("parameters"),
                "arch":cfg.get("architectures"),"layers":tc.get("num_hidden_layers"),"hidden":tc.get("hidden_size"),"heads":tc.get("num_attention_heads"),
                "kv_heads":tc.get("num_key_value_heads"),"head_dim":tc.get("head_dim"),"experts":tc.get("num_experts") or tc.get("n_routed_experts") or tc.get("num_local_experts"),
                "experts_per_tok":tc.get("num_experts_per_tok"),"kv_lora_rank":tc.get("kv_lora_rank"),"qk_rope_head_dim":tc.get("qk_rope_head_dim"),
                "max_pos":tc.get("max_position_embeddings"),"sliding_window":tc.get("sliding_window"),"layer_types":(sorted(set(tc["layer_types"])) if isinstance(tc.get("layer_types"),list) else None),
                "n_full_attn":(sum(1 for x in tc["layer_types"] if "full" in x) if isinstance(tc.get("layer_types"),list) else None),"vision":"vision_config" in cfg}
    except Exception as e:
        res[m]={"error":repr(e)[:200]}
    print(m, json.dumps(res[m])[:600], file=sys.stderr)
json.dump(res,open("candidates_meta.json","w"),indent=1)
