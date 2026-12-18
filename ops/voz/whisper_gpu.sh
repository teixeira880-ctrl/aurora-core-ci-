#!/bin/bash
# Transcrição da voz: Whisper large-v3-turbo na GPU (muito melhor com ruído/TV do que o «medium» em CPU) + vocabulário.
exec > /root/whisper_gpu.log 2>&1
export HOME=/root
U=/opt/aurora/core/aurora_unified; cp $U/extras.py $U/extras.py.antes-whisper
/opt/aurora/venv/bin/python - <<'PY' || { cp $U/extras.py.antes-whisper $U/extras.py; echo ESTADO=ERRO; exit 1; }
p = "/opt/aurora/core/aurora_unified/extras.py"; s = open(p, encoding="utf-8").read()
old = '''    if _WM is None: _WM = WhisperModel(os.environ.get("AURORA_WHISPER_VOZ", "medium"), device="cpu", compute_type="int8")'''
new = '''    if _WM is None:
        try: _WM = WhisperModel(os.environ.get("AURORA_WHISPER_VOZ_GPU", "large-v3-turbo"), device="cuda", compute_type="float16")
        except Exception: _WM = WhisperModel(os.environ.get("AURORA_WHISPER_VOZ", "medium"), device="cpu", compute_type="int8")'''
if old in s: s = s.replace(old, new)
else: assert "large-v3-turbo" in s, "linha do Whisper não encontrada"
o2 = 'VOCAB = ("Aurora, ConstruPilot. '
assert s.count(o2) == 1
s = s.replace(o2, 'VOCAB = ("Olá Aurora, Aurora, ConstruPilot, construpilot.pt, construpilot.fr, Chrome, WhatsApp. ')
open(p, "w", encoding="utf-8").write(s); print("ok")
PY
/opt/aurora/venv/bin/python -m py_compile $U/extras.py || { cp $U/extras.py.antes-whisper $U/extras.py; echo ESTADO=ERRO; exit 1; }
echo "== descarregar o modelo e testar na GPU"
/opt/aurora/venv/bin/python - <<'PY'
import time; t=time.time()
from faster_whisper import WhisperModel
m = WhisperModel("large-v3-turbo", device="cuda", compute_type="float16"); print("modelo GPU ok em %.0fs" % (time.time()-t))
PY
systemctl restart aurora-gateway; sleep 8; echo "gateway: $(systemctl is-active aurora-gateway)"
set -a; . /etc/aurora/aurora.env; set +a; export AUA_REG_SISTEMA="$(cat /root/sistema_1151.txt)"
python3 /root/regressao/regressao.py /root/regressao/whisper.json | grep -E "^FALHA|RESULTADO"
echo ESTADO=PRONTO
