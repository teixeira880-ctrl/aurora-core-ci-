"""Teste lado a lado: Wan2.2-TI2V-5B (motor atual) vs Wan2.2-T2V-A14B (candidato).
Mesmo prompt, ~5 s, 720p. Mede tempo e memória da placa. Não toca no serviço em produção.
Uso: python teste_wan.py <nome> <pasta_modelo> <saida.mp4>
"""
import sys, time, json, torch
from diffusers import AutoencoderKLWan, WanPipeline
from diffusers.utils import export_to_video

PROMPT = ("Vídeo realista filmado com telemóvel: um cão American Bully musculado, com uma grossa corrente de ouro ao pescoço, "
          "sentado à mesa numa cozinha moderna, a comer pedaços de frango assado de um prato branco. Luz natural da janela, "
          "bancada de mármore, movimento ligeiro de câmara na mão, detalhe realista do pelo, focinho a mastigar, 4K, natural.")
NEG = ("desenho, animação, 3D render, CGI, pintura, baixa qualidade, desfocado, distorcido, patas extra, deformado, texto, "
       "marca de água, legendas, imagem estática, cores saturadas em excesso")

nome, pasta, saida = sys.argv[1], sys.argv[2], sys.argv[3]
if "A14B" in nome:
    cfg = dict(height=720, width=1280, num_frames=81, num_inference_steps=40, guidance_scale=4.0, guidance_scale_2=3.0); fps = 16
else:
    cfg = dict(height=704, width=1280, num_frames=121, num_inference_steps=50, guidance_scale=5.0); fps = 24

t0 = time.time()
vae = AutoencoderKLWan.from_pretrained(pasta, subfolder="vae", torch_dtype=torch.float32)
pipe = WanPipeline.from_pretrained(pasta, vae=vae, torch_dtype=torch.bfloat16)
pipe.enable_model_cpu_offload()
t_carga = time.time() - t0
torch.cuda.reset_peak_memory_stats()
t1 = time.time()
g = torch.Generator("cpu").manual_seed(42)
try:
    frames = pipe(prompt=PROMPT, negative_prompt=NEG, generator=g, **cfg).frames[0]
except TypeError:
    cfg.pop("guidance_scale_2", None)
    frames = pipe(prompt=PROMPT, negative_prompt=NEG, generator=g, **cfg).frames[0]
t_ger = time.time() - t1
export_to_video(frames, saida, fps=fps)
print("RESULTADO", json.dumps({
    "modelo": nome, "carga_s": round(t_carga), "geracao_s": round(t_ger),
    "pico_vram_gb": round(torch.cuda.max_memory_allocated() / 1e9, 1),
    "resolucao": f"{cfg['width']}x{cfg['height']}", "frames": cfg["num_frames"], "fps": fps,
    "duracao_s": round(cfg["num_frames"] / fps, 1), "passos": cfg["num_inference_steps"], "saida": saida}), flush=True)
