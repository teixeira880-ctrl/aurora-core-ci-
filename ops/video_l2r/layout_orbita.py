"""Vídeo de layout de teste (como o editor 3D exportaria): órbita de 90° à volta da moradia de teste, 121 fotogramas, 24 fps, 1280×704."""
import math, os, subprocess, sys
import numpy as np
from PIL import Image, ImageDraw
W, H, N = 1280, 704, 121
OUT = sys.argv[1] if len(sys.argv) > 1 else "layout_casa.mp4"
L, P, A = 12, 8, 3
CENTRO = np.array([L / 2, P / 2, 1.6])
CAIXAS = []   # (pontos, cor, normal exterior ou None para o chão, camada 0=chão 1=volume 2=janela/porta)
def q(pts, cor, n=None, camada=1): CAIXAS.append((np.array(pts, float), cor, None if n is None else np.array(n, float), camada))
q([(-4, -4, 0), (L + 4, -4, 0), (L + 4, P + 4, 0), (-4, P + 4, 0)], (126, 142, 104), None, 0)
q([(L, -3, 0.01), (L + 3, -3, 0.01), (L + 3, P, 0.01), (L, P, 0.01)], (150, 150, 150), None, 0)
q([(0, 0, 0), (L, 0, 0), (L, 0, A), (0, 0, A)], (232, 228, 218), (0, -1, 0))
q([(L, P, 0), (0, P, 0), (0, P, A), (L, P, A)], (225, 221, 211), (0, 1, 0))
q([(L, 0, 0), (L, P, 0), (L, P, A), (L, P / 2, A + 2), (L, 0, A)], (210, 205, 195), (1, 0, 0))
q([(0, P, 0), (0, 0, 0), (0, 0, A), (0, P / 2, A + 2), (0, P, A)], (215, 210, 200), (-1, 0, 0))
q([(0, 0, A), (L, 0, A), (L, P / 2, A + 2), (0, P / 2, A + 2)], (168, 74, 52), (0, -2, 4))
q([(L, P, A), (0, P, A), (0, P / 2, A + 2), (L, P / 2, A + 2)], (158, 68, 48), (0, 2, 4))
for x0 in (1.2, 4.2, 8.6): q([(x0, 0, 1.0), (x0 + 1.6, 0, 1.0), (x0 + 1.6, 0, 2.3), (x0, 0, 2.3)], (70, 95, 120), (0, -1, 0), 2)
q([(6.4, 0, 0), (7.6, 0, 0), (7.6, 0, 2.2), (6.4, 0, 2.2)], (110, 72, 45), (0, -1, 0), 2)
q([(L, 2.5, 1.0), (L, 5.5, 1.0), (L, 5.5, 2.3), (L, 2.5, 2.3)], (70, 95, 120), (1, 0, 0), 2)
q([(0, 5.5, 1.0), (0, 2.5, 1.0), (0, 2.5, 2.3), (0, 5.5, 2.3)], (70, 95, 120), (-1, 0, 0), 2)
def fotograma(t):
    ang = math.radians(-50 + 90 * t); R = 21
    cam = CENTRO + np.array([R * math.sin(ang), -R * math.cos(ang), 6.5])
    fw = CENTRO - cam; fw /= np.linalg.norm(fw); rt = np.cross(fw, [0, 0, 1]); rt /= np.linalg.norm(rt); up = np.cross(rt, fw)
    im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im)
    hz = H * 0.40
    for i in range(H): d.line([(0, i), (W, i)], fill=(int(170 + 60 * i / H), int(200 + 40 * i / H), 235) if i < hz else (110, 130, 95))
    def pj(p):
        v = p - cam; z = v @ fw; f = 1150 / max(z, 0.1); return (W / 2 + (v @ rt) * f, H / 2 - (v @ up) * f), z
    vis = [(pts, cor, cam_) for pts, cor, n, cam_ in CAIXAS if n is None or n @ (cam - pts.mean(0)) > 0]
    for camada in (0, 1, 2):
        for pts, cor, _ in sorted([v for v in vis if v[2] == camada], key=lambda v: -np.linalg.norm(v[0].mean(0) - cam)):
            d.polygon([pj(p)[0] for p in pts], fill=cor, outline=(60, 60, 60))
    return im
os.makedirs("fotogramas", exist_ok=True)
for i in range(N): fotograma(i / (N - 1)).save(f"fotogramas/f{i:03d}.png")
fotograma(0).save("fotograma0.png")
subprocess.run(["ffmpeg", "-v", "error", "-y", "-framerate", "24", "-i", "fotogramas/f%03d.png", "-c:v", "libx264", "-pix_fmt", "yuv420p", "-crf", "16", OUT], check=True)
print("ok", OUT)
