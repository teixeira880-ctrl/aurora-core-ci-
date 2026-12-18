"""Aurora — «foto 3D» de uma cena (interior, rua, obra, paisagem): MoGe-2 (Microsoft, MIT) calcula a geometria de cada
ponto da foto e daqui sai uma malha GLB com as cores da própria foto (relevo que se pode rodar).

Uso: python foto3d.py entrada.jpg saida.glb
"""
import os, sys
import numpy as np
import torch
from PIL import Image
import trimesh

REPO = os.environ.get("AURORA_MOGE_REPO", "Ruicheng/moge-2-vitl-normal")
LADO = int(os.environ.get("AURORA_FOTO3D_LADO", "480"))         # resolução da malha (lado maior, em vértices)


def malha(img, pts, mask):
    h, w = mask.shape
    z = pts[..., 2]
    # cortar «paredes» falsas entre objetos a distâncias muito diferentes (bordas de profundidade)
    zz = np.where(mask, z, np.nan)
    rel = lambda a, b: np.abs(a - b) / np.maximum(np.minimum(a, b), 1e-6)
    corte_h = np.zeros_like(mask); corte_v = np.zeros_like(mask)
    with np.errstate(invalid="ignore"):
        corte_h[:, :-1] = rel(zz[:, :-1], zz[:, 1:]) > 0.06
        corte_v[:-1, :] = rel(zz[:-1, :], zz[1:, :]) > 0.06
    idx = np.arange(h * w).reshape(h, w)
    a, b, c, d = idx[:-1, :-1], idx[:-1, 1:], idx[1:, :-1], idx[1:, 1:]
    ok = mask[:-1, :-1] & mask[:-1, 1:] & mask[1:, :-1] & mask[1:, 1:] & ~corte_h[:-1, :-1] & ~corte_h[1:, :-1] & ~corte_v[:-1, :-1] & ~corte_v[:-1, 1:]
    faces = np.concatenate([np.stack([a[ok], c[ok], b[ok]], -1), np.stack([b[ok], c[ok], d[ok]], -1)])
    v = pts.reshape(-1, 3).astype(np.float32) * np.array([1, -1, -1], np.float32)   # câmara OpenCV -> Y para cima, olhar para -Z
    uv = np.stack(np.meshgrid((np.arange(w) + 0.5) / w, 1 - (np.arange(h) + 0.5) / h), -1).reshape(-1, 2)
    m = trimesh.Trimesh(vertices=v, faces=faces, process=False,
                        visual=trimesh.visual.TextureVisuals(uv=uv, image=img, material=trimesh.visual.material.SimpleMaterial(image=img)))
    m.remove_unreferenced_vertices()
    m.apply_translation(-m.bounds.mean(axis=0))
    m.apply_scale(2.0 / max(m.extents.max(), 1e-6))
    return m


def main(entrada, saida):
    from moge.model.v2 import MoGeModel
    dev = torch.device("cuda" if torch.cuda.is_available() else "cpu")
    model = MoGeModel.from_pretrained(REPO).to(dev).eval()
    img = Image.open(entrada).convert("RGB")
    k = LADO / max(img.size)
    if k < 1: img = img.resize((round(img.width * k), round(img.height * k)), Image.LANCZOS)
    x = torch.tensor(np.asarray(img) / 255.0, dtype=torch.float32, device=dev).permute(2, 0, 1)
    with torch.inference_mode():
        out = model.infer(x)
    pts = out["points"].float().cpu().numpy(); mask = out["mask"].cpu().numpy().astype(bool)
    mask &= np.isfinite(pts).all(-1)
    m = malha(img, pts, mask)
    m.export(saida)
    print("ok", len(m.vertices), "vértices", len(m.faces), "faces")


if __name__ == "__main__":
    main(sys.argv[1], sys.argv[2])
