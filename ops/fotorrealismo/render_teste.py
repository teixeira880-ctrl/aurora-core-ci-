"""Imagem de teste parecida com um render 3D simples (materiais em cor lisa, luz direcional): moradia térrea com telhado de 2 águas."""
import numpy as np
from PIL import Image, ImageDraw
W, H = 1536, 1024
import numpy as np
CAM, ALVO = np.array([22.0, -16.0, 9.0]), np.array([6.0, 4.0, 1.8])
fw = ALVO - CAM; fw /= np.linalg.norm(fw); rt = np.cross(fw, [0, 0, 1]); rt /= np.linalg.norm(rt); up = np.cross(rt, fw)
def proj(p):
    v = np.array(p, float) - CAM; x, y, z = v @ rt, v @ up, v @ fw
    f = 1350 / z; return (W / 2 + x * f, H / 2 - y * f), z
im = Image.new("RGB", (W, H)); d = ImageDraw.Draw(im)
for i in range(H): d.line([(0, i), (W, i)], fill=(int(170 + 60 * i / H), int(200 + 40 * i / H), 235) if i < H * 0.42 else (110, 130, 95))
def poli(pts, cor): d.polygon([proj(p)[0] for p in pts], fill=cor, outline=(60, 60, 60))
L, P, A = 12, 8, 3   # comprimento, profundidade, altura
poli([(-4, -4, 0), (L + 4, -4, 0), (L + 4, P + 4, 0), (-4, P + 4, 0)], (126, 142, 104))          # relva
poli([(L, -3, 0.01), (L + 3, -3, 0.01), (L + 3, P, 0.01), (L, P, 0.01)], (150, 150, 150))        # caminho
poli([(0, 0, 0), (L, 0, 0), (L, 0, A), (0, 0, A)], (232, 228, 218))                              # fachada (reboco)
poli([(L, 0, 0), (L, P, 0), (L, P, A), (L, P / 2, A + 2), (L, 0, A)], (210, 205, 195))           # empena
poli([(0, 0, A), (L, 0, A), (L, P / 2, A + 2), (0, P / 2, A + 2)], (168, 74, 52))                # telhado (telha)
for x0 in (1.2, 4.2, 8.6):                                                                       # janelas
    poli([(x0, -0.01, 1.0), (x0 + 1.6, -0.01, 1.0), (x0 + 1.6, -0.01, 2.3), (x0, -0.01, 2.3)], (70, 95, 120))
poli([(6.4, -0.01, 0), (7.6, -0.01, 0), (7.6, -0.01, 2.2), (6.4, -0.01, 2.2)], (110, 72, 45))    # porta (madeira)
poli([(L + 0.01, 2.5, 1.0), (L + 0.01, 5.5, 1.0), (L + 0.01, 5.5, 2.3), (L + 0.01, 2.5, 2.3)], (70, 95, 120))
im.save("render_3d_teste.png"); print("ok", im.size)
