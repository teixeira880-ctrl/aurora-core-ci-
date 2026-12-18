#!/bin/bash
# Edição de fotos com FLUX.2 klein 4B no serviço aurora-img. Modelo copiado para o disco principal (o /scratch é temporário).
# Backup, teste direto ao /editar, regressão 24/24, reversão automática.
set -u
S=/opt/aurora-img/servico_imagem.py; B=$S.antes_klein_$(date +%Y%m%d%H%M); M=/opt/aurora-img/modelos/FLUX.2-klein-4B
cp $S $B; echo "backup $B"
mkdir -p /opt/aurora-img/modelos
if [ ! -f $M/model_index.json ]; then
  rsync -a --exclude '.cache' /scratch/img_modelos/FLUX.2-klein-4B/ $M/ && echo "modelo copiado: $(du -sh $M | cut -f1)"
fi
/opt/aurora-img/venv/bin/python -c "from diffusers import Flux2KleinPipeline; print('Flux2KleinPipeline OK')" 2>&1 | tail -1
if ! /opt/aurora-img/venv/bin/python -c "from diffusers import Flux2KleinPipeline" 2>/dev/null; then
  echo "diffusers 0.43 sem klein: instalo diffusers igual ao do teste numa cópia do venv"; 
  cp -a /opt/aurora-img/venv /opt/aurora-img/venv.antes_klein
  /opt/aurora-img/venv/bin/pip install -q "git+https://github.com/huggingface/diffusers" 2>&1 | tail -2
  /opt/aurora-img/venv/bin/python -c "from diffusers import Flux2KleinPipeline, ZImagePipeline; print('diffusers atualizado OK')" || { echo FALHA_DIFFUSERS; rm -rf /opt/aurora-img/venv; mv /opt/aurora-img/venv.antes_klein /opt/aurora-img/venv; exit 1; }
fi
cp /root/servico_imagem.py $S
/opt/aurora-img/venv/bin/python -m py_compile $S || { echo FALHA_SINTAXE; cp $B $S; exit 1; }
systemctl restart aurora-img; sleep 5; curl -s http://127.0.0.1:8793/; echo
python3 - <<'P'
import base64, json, urllib.request, time
img = base64.b64encode(open("/root/img_teste/foto_cao.jpg","rb").read()).decode()
for motor in ("auto", "zimage"):
    t = time.time()
    r = urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8793/editar", json.dumps({"prompt": "Muda a cozinha para uma cozinha rústica de madeira e pedra, mantendo o cão, a corrente e o prato iguais", "imagem_base64": img, "motor": motor}).encode(), {"Content-Type": "application/json"}), timeout=600)
    d = json.load(r); open("/root/img_teste/prod_edicao_%s.jpg" % motor, "wb").write(base64.b64decode(d["base64"]))
    print("editar", motor, "->", d.get("motor"), d.get("largura"), d.get("altura"), "servidor %ss" % d.get("tempo_s"), "total %.1fs" % (time.time() - t))
P
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"; rm -rf /opt/aurora-img/venv.antes_klein 2>/dev/null
else
  echo "== REGRESSAO_FALHOU: reverter"; cp $B $S
  [ -d /opt/aurora-img/venv.antes_klein ] && { rm -rf /opt/aurora-img/venv; mv /opt/aurora-img/venv.antes_klein /opt/aurora-img/venv; }
  systemctl restart aurora-img; sleep 5; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1
fi
