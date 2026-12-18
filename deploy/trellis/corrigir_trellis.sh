#!/bin/bash
# completa a instalação do TRELLIS (faltava o open3d) e repete o teste. Registo em /root/corrigir_trellis.log
exec > /root/corrigir_trellis.log 2>&1
export PATH=$HOME/.local/bin:$PATH
D=/opt/aurora-trellis
uv pip install --python $D/venv/bin/python open3d || { echo ESTADO=FALHOU; exit 1; }
cp /root/trellis/libertar_gpu.py $D/libertar_gpu.py
cat > $D/gerar.sh <<'S'
#!/bin/bash
# uso: gerar.sh entrada.png saida.glb
export HF_HOME=/opt/aurora-trellis/hf PYTHONPATH=/opt/aurora-trellis/TRELLIS PYTORCH_CUDA_ALLOC_CONF=expandable_segments:True
python3 /opt/aurora-trellis/libertar_gpu.py >&2
exec /opt/aurora-trellis/venv/bin/python /opt/aurora-trellis/gerar_trellis.py "$1" "$2"
S
chmod +x $D/gerar.sh
t0=$(date +%s); $D/gerar.sh /root/teste_img.jpg /root/teste_trellis.glb && ls -la /root/teste_trellis.glb && echo "tempo: $(( $(date +%s)-t0 )) s" && echo ESTADO=PRONTO || { rm -f $D/gerar.sh; echo ESTADO=FALHOU; }
