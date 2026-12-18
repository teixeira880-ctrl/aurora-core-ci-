"""Teste isolado (venv próprio em /scratch, sem tocar no aurora-img):
Z-Image-Turbo (produção) vs Qwen-Image-2512 (Apache-2.0) vs FLUX.2 klein 4B (Apache-2.0).
1) mesmo prompt nos três; 2) cartaz com texto em português; 3) edição de foto (klein; Z-Image img2img como referência).
Carrega um modelo de cada vez e liberta a memória a seguir. Uso: python -I teste_img.py <pasta>
"""
import sys, os, gc, json, time, torch
from PIL import Image
D = sys.argv[1]; R = {}
CENA = ("Fotografia realista de uma moradia moderna portuguesa em construção ao fim da tarde, estrutura de betão e tijolo, "
        "andaimes, betoneira, céu limpo, luz dourada, fotografia de telemóvel, alto detalhe")
CARTAZ = ('Cartaz publicitário moderno de uma empresa de construção. Título grande em cima: "OBRAS SEM SURPRESAS". '
          'Por baixo: "Orçamento grátis em 24 horas". Em baixo, rodapé: "construpilot.pt". Fundo com casa moderna, cores azul e laranja, tipografia limpa')
EDICAO = "Muda a cozinha para uma cozinha rústica de madeira e pedra, mantendo o cão, a corrente e o prato iguais"
H = W = 1024

def guarda(nome, img, t):
    p = os.path.join(D, nome + ".png"); img.save(p); R[nome] = {"segundos": round(t, 1), "vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 1)}
    print("OK", nome, R[nome], flush=True)

def liberta(p):
    del p; gc.collect(); torch.cuda.empty_cache(); torch.cuda.reset_peak_memory_stats()

def corre(nome, pipe, **kw):
    t = time.time(); img = pipe(**kw).images[0]; guarda(nome, img, time.time() - t)

g = lambda: torch.Generator("cuda").manual_seed(7)
foto = Image.open(os.path.join(D, "foto_cao.jpg")).convert("RGB").resize((1024, 576))

# Z-Image-Turbo (a mesma pasta que a produção usa, só leitura)
try:
    from diffusers import ZImagePipeline
    p = ZImagePipeline.from_pretrained("Tongyi-MAI/Z-Image-Turbo", torch_dtype=torch.bfloat16, cache_dir="/opt/aurora-img/hf/hub").to("cuda")
    for n, pr in [("zimage_cena", CENA), ("zimage_cartaz", CARTAZ)]:
        corre(n, p, prompt=pr, height=H, width=W, num_inference_steps=9, guidance_scale=0.0, generator=g())
    liberta(p)
except Exception as e:
    print("ERRO zimage", type(e).__name__, str(e)[:300], flush=True)

# Qwen-Image-2512
try:
    from diffusers import QwenImagePipeline
    p = QwenImagePipeline.from_pretrained("/scratch/img_modelos/Qwen-Image-2512", torch_dtype=torch.bfloat16)
    p.enable_model_cpu_offload()  # ~58 GB: não cabe ao lado do Ollama
    for n, pr in [("qwen_cena", CENA), ("qwen_cartaz", CARTAZ)]:
        corre(n, p, prompt=pr, negative_prompt=" ", height=H, width=W, num_inference_steps=40, true_cfg_scale=4.0, generator=g())
    liberta(p)
except Exception as e:
    print("ERRO qwen", type(e).__name__, str(e)[:300], flush=True)

# FLUX.2 klein 4B (texto->imagem e edição com referência)
try:
    from diffusers import Flux2KleinPipeline
    p = Flux2KleinPipeline.from_pretrained("/scratch/img_modelos/FLUX.2-klein-4B", torch_dtype=torch.bfloat16).to("cuda")
    for n, pr in [("klein_cena", CENA), ("klein_cartaz", CARTAZ)]:
        corre(n, p, prompt=pr, height=H, width=W, num_inference_steps=4, guidance_scale=1.0, generator=g())
    corre("klein_edicao", p, prompt=EDICAO, image=[foto], height=576, width=1024, num_inference_steps=4, guidance_scale=1.0, generator=g())
    liberta(p)
except Exception as e:
    print("ERRO klein", type(e).__name__, str(e)[:300], flush=True)

json.dump(R, open(os.path.join(D, "resultado_img.json"), "w", encoding="utf-8"), indent=1)
print("FIM_IMG", json.dumps(R))
