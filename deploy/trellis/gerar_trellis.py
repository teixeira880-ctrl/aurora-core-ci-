"""Aurora — modelo 3D COM CORES de um objeto (TRELLIS, Microsoft, MIT). Recorta o objeto principal da foto automaticamente.
Uso: python gerar_trellis.py entrada.png saida.glb
"""
import os, sys
os.environ.setdefault("ATTN_BACKEND", "xformers")
os.environ.setdefault("SPCONV_ALGO", "native")
from PIL import Image
from trellis.pipelines import TrellisImageTo3DPipeline
from trellis.utils import postprocessing_utils

pipe = TrellisImageTo3DPipeline.from_pretrained(os.environ.get("AURORA_TRELLIS_REPO", "microsoft/TRELLIS-image-large"))
pipe.cuda()
out = pipe.run(Image.open(sys.argv[1]), seed=int(os.environ.get("AURORA_TRELLIS_SEED", "1")))
glb = postprocessing_utils.to_glb(out["gaussian"][0], out["mesh"][0], simplify=0.95, texture_size=1024)
glb.export(sys.argv[2])
print("ok")
