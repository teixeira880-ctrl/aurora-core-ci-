#!/bin/bash
# Instala a «foto 3D» (MoGe-2, Microsoft, MIT). Registo em /root/instalar_foto3d.log
exec > /root/instalar_foto3d.log 2>&1
set -x
D=/opt/aurora-foto3d; mkdir -p $D/hf
[ -x $D/venv/bin/python ] || python3 -m venv $D/venv
$D/venv/bin/pip install -q --upgrade pip
$D/venv/bin/pip install -q torch torchvision || { echo ESTADO=FALHOU; exit 1; }
$D/venv/bin/pip install -q "git+https://github.com/microsoft/MoGe.git" trimesh pillow numpy || { echo ESTADO=FALHOU; exit 1; }
cp /root/foto3d/foto3d.py $D/foto3d.py
cat > $D/foto3d.sh <<'S'
#!/bin/bash
# uso: foto3d.sh entrada.jpg saida.glb
HF_HOME=/opt/aurora-foto3d/hf exec /opt/aurora-foto3d/venv/bin/python /opt/aurora-foto3d/foto3d.py "$1" "$2"
S
chmod +x $D/foto3d.sh
echo "== teste"
T=$(ls -t /root/imagem/*.jpg /root/teste_img.jpg 2>/dev/null | head -1)
t0=$(date +%s); $D/foto3d.sh "$T" /root/teste_foto3d.glb && ls -la /root/teste_foto3d.glb && echo "tempo: $(( $(date +%s)-t0 )) s" && echo ESTADO=PRONTO || echo ESTADO=FALHOU
