"""Teste isolado (sem tocar na produção): PaddleOCR-VL-1.6 num PDF digitalizado e GUI-Owl-1.5-8B em capturas de ecrã reais.
Uso: python -I teste_vis.py <pasta_testes>
"""
import sys, os, json, time, torch, fitz
from PIL import Image
from transformers import AutoProcessor
D = sys.argv[1]
OCR = "/scratch/visao_modelos/PaddleOCR-VL-1.6"
OWL = "/scratch/visao_modelos/GUI-Owl-1.5-8B-Instruct"
res = {}

def gerar(model, proc, img, texto, maxt=1500):
    msgs = [{"role": "user", "content": [{"type": "image", "image": img}, {"type": "text", "text": texto}]}]
    ins = proc.apply_chat_template(msgs, tokenize=True, add_generation_prompt=True, return_dict=True, return_tensors="pt").to("cuda")
    t = time.time()
    with torch.inference_mode():
        out = model.generate(**ins, max_new_tokens=maxt, do_sample=False)
    txt = proc.batch_decode(out[:, ins["input_ids"].shape[1]:], skip_special_tokens=True)[0]
    return txt.strip(), round(time.time() - t, 1)

def carregar(path):
    try:
        from transformers import AutoModelForImageTextToText as A
        m = A.from_pretrained(path, dtype=torch.bfloat16, trust_remote_code=True)
    except Exception as e:
        print("  (ImageTextToText falhou:", type(e).__name__, str(e)[:150], "-> CausalLM)")
        from transformers import AutoModelForCausalLM as A
        m = A.from_pretrained(path, dtype=torch.bfloat16, trust_remote_code=True)
    return m.to("cuda").eval(), AutoProcessor.from_pretrained(path, trust_remote_code=True)

# 1) PaddleOCR-VL no PDF digitalizado (página -> imagem 200 dpi, como o leitor da Aurora faria)
torch.cuda.reset_peak_memory_stats()
m, p = carregar(OCR)
pg = fitz.open(os.path.join(D, "digitalizado.pdf"))[0].get_pixmap(dpi=200)
img = Image.frombytes("RGB", (pg.width, pg.height), pg.samples)
for tarefa in ["OCR:", "Table Recognition:"]:
    txt, s = gerar(m, p, img, tarefa)
    res["ocr_" + tarefa.split()[0].strip(":").lower()] = {"segundos": s, "texto": txt}
    print("== PaddleOCR-VL", tarefa, s, "s\n", txt[:3000], flush=True)
res["ocr_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 1)
del m; torch.cuda.empty_cache()

# 2) GUI-Owl nas capturas reais
torch.cuda.reset_peak_memory_stats()
m, p = carregar(OWL)
casos = [
    ("ecra_explorador.jpg", "Este é o ecrã do PC do utilizador. Descreve em português o que está aberto. Depois diz onde clicar (coordenadas x,y) para abrir o ficheiro VIDEOV4.cmd e onde clicar para atualizar a pasta. Responde em JSON: {\"descricao\":...,\"acoes\":[{\"alvo\":...,\"x\":...,\"y\":...}]}"),
    ("ecra_scaleway.jpg", "Ecrã da consola Scaleway. Que tamanho tem o volume no campo e qual o custo novo estimado? Onde se clica (x,y) para confirmar o aumento? Responde em JSON: {\"tamanho\":...,\"custo\":...,\"x\":...,\"y\":...}"),
]
for f, q in casos:
    im = Image.open(os.path.join(D, f)).convert("RGB")
    txt, s = gerar(m, p, im, q, 600)
    res["owl_" + f] = {"segundos": s, "tamanho_img": im.size, "resposta": txt}
    print("== GUI-Owl", f, im.size, s, "s\n", txt, flush=True)
res["owl_vram_gb"] = round(torch.cuda.max_memory_allocated() / 1e9, 1)
json.dump(res, open(os.path.join(D, "resultado_vis.json"), "w", encoding="utf-8"), ensure_ascii=False, indent=1)
print("RESULTADO_VRAM ocr=%s owl=%s" % (res["ocr_vram_gb"], res["owl_vram_gb"]))
