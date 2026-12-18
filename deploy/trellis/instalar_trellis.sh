#!/bin/bash
# Instala o TRELLIS (Microsoft, MIT): modelo 3D com cores a partir de uma foto de um objeto.
# Python 3.10 próprio (uv) + torch 2.4/cu121, como no repositório oficial. Registo em /root/instalar_trellis.log
exec > /root/instalar_trellis.log 2>&1
set -x
D=/opt/aurora-trellis; mkdir -p $D/hf
export HF_HOME=$D/hf
command -v uv >/dev/null || { curl -LsSf https://astral.sh/uv/install.sh | sh; }
export PATH=$HOME/.local/bin:$PATH
[ -d $D/TRELLIS/.git ] || git clone -q --recurse-submodules https://github.com/microsoft/TRELLIS.git $D/TRELLIS || { echo ESTADO=FALHOU; exit 1; }
[ -x $D/venv/bin/python ] || uv venv --python 3.10 $D/venv || { echo ESTADO=FALHOU; exit 1; }
P="uv pip install --python $D/venv/bin/python"
$P torch==2.4.0 torchvision==0.19.0 --index-url https://download.pytorch.org/whl/cu121 || { echo ESTADO=FALHOU; exit 1; }
$P pillow imageio imageio-ffmpeg tqdm easydict opencv-python-headless scipy ninja rembg onnxruntime trimesh open3d xatlas pyvista pymeshfix igraph \
   "transformers<4.50" setuptools wheel || { echo ESTADO=FALHOU; exit 1; }
$P "git+https://github.com/EasternJournalist/utils3d.git@9a4eb15e4021b67b12c460c7057d642626897ec8" || { echo ESTADO=FALHOU; exit 1; }
$P xformers==0.0.27.post2 --index-url https://download.pytorch.org/whl/cu121 || { echo ESTADO=FALHOU; exit 1; }
$P spconv-cu120 || { echo ESTADO=FALHOU; exit 1; }
$P kaolin -f https://nvidia-kaolin.s3.us-east-2.amazonaws.com/torch-2.4.0_cu121.html || echo "kaolin falhou (opcional)"
# extensões CUDA compiladas (precisam do nvcc)
command -v nvcc >/dev/null || ls /usr/local/cuda*/bin/nvcc 2>/dev/null || apt-get install -y -q nvidia-cuda-toolkit
export PATH=/usr/local/cuda/bin:$PATH
$P --no-build-isolation "git+https://github.com/NVlabs/nvdiffrast.git" || { echo ESTADO=FALHOU; exit 1; }
mkdir -p /tmp/extensions && cd /tmp/extensions
[ -d diffoctreerast ] || git clone -q --recurse-submodules https://github.com/JeffreyXiang/diffoctreerast.git
$P --no-build-isolation ./diffoctreerast || echo "diffoctreerast falhou"
[ -d mip-splatting ] || git clone -q https://github.com/autonomousvision/mip-splatting.git
$P --no-build-isolation ./mip-splatting/submodules/diff-gaussian-rasterization/ || { echo ESTADO=FALHOU; exit 1; }
cp /root/trellis/gerar_trellis.py $D/gerar_trellis.py
cat > $D/gerar.sh <<'S'
#!/bin/bash
# uso: gerar.sh entrada.png saida.glb
export HF_HOME=/opt/aurora-trellis/hf PYTHONPATH=/opt/aurora-trellis/TRELLIS
exec /opt/aurora-trellis/venv/bin/python /opt/aurora-trellis/gerar_trellis.py "$1" "$2"
S
chmod +x $D/gerar.sh
echo "== teste"
T=/root/teste_img.jpg
t0=$(date +%s); $D/gerar.sh "$T" /root/teste_trellis.glb && ls -la /root/teste_trellis.glb && echo "tempo: $(( $(date +%s)-t0 )) s" && echo ESTADO=PRONTO || { rm -f $D/gerar.sh; echo ESTADO=FALHOU; }
