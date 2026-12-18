#!/bin/bash
# Instala o reconhecimento da voz do dono na GPU e liga-o ao gateway (extras.voice_in), com cópia de segurança e verificação.
exec > /root/instalar_vozid.log 2>&1
set -u; export HOME=/root
V=/opt/aurora-vozid; mkdir -p $V
echo "== 1. ambiente (torch CPU + speechbrain)"
[ -x $V/venv/bin/python ] || python3 -m venv $V/venv
$V/venv/bin/pip install -q --upgrade pip
$V/venv/bin/pip install -q torch torchaudio --index-url https://download.pytorch.org/whl/cpu && $V/venv/bin/pip install -q "speechbrain>=1.0" numpy || { echo ESTADO=ERRO; exit 1; }
cp /root/vozid_in/vozid.py $V/
cat > /etc/systemd/system/aurora-vozid.service <<'U'
[Unit]
Description=Aurora - reconhecimento da voz do dono (local)
After=network.target
[Service]
Environment=HOME=/root
ExecStart=/opt/aurora-vozid/venv/bin/python /opt/aurora-vozid/vozid.py
Restart=always
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload; systemctl enable --now aurora-vozid
for i in $(seq 1 60); do curl -s -m 2 -X POST http://127.0.0.1:8797/verificar -d '{"dono":"x","wav_b64":""}' >/dev/null && break; sleep 5; done
echo "   serviço: $(systemctl is-active aurora-vozid)"
echo "== 2. ligar ao gateway (extras.voice_in)"
U=/opt/aurora/core/aurora_unified; cp $U/extras.py $U/extras.py.antes-vozid
/opt/aurora/venv/bin/python - <<'PY' || { echo "ERRO patch: reposto"; cp $U/extras.py.antes-vozid $U/extras.py; echo ESTADO=ERRO; exit 1; }
p = "/opt/aurora/core/aurora_unified/extras.py"; s = open(p, encoding="utf-8").read()
if "_vozid(" in s: print("já ligado"); raise SystemExit(0)
old = '''    try: texto, lingua = await asyncio.to_thread(_transcribe_sync, raw)
    except Exception as e: raise ApiError(502, "engine_failure", "voz: transcrição falhou (%s)" % type(e).__name__)
    if not texto: raise ApiError(400, "no_speech", "Não percebi o áudio.")'''
assert s.count(old) == 1, "bloco do voice_in não encontrado"
new = old + '''
    o_ = body.get("options") or {}
    if o_.get("inscrever_voz"):   # «ensinar a minha voz»: guarda a amostra (impressão de voz só neste servidor)
        r_ = await asyncio.to_thread(_vozid, "/inscrever", c.get("owner"), raw)
        if not r_.get("ok"): raise ApiError(400, "voz_falhou", "Não consegui guardar a amostra da voz (%s)." % r_.get("erro"))
    if o_.get("minha_voz"):   # escuta em segundo plano: só aceita a voz do dono (se a voz estiver ensinada)
        r_ = await asyncio.to_thread(_vozid, "/verificar", c.get("owner"), raw)
        if r_.get("inscrito") and float(r_.get("score") or 0) < float(os.environ.get("AURORA_VOZID_LIMIAR", "0.30")):
            raise ApiError(400, "outra_voz", "Não é a voz do dono (%.2f)." % float(r_.get("score") or 0))'''
s = s.replace(old, new)
helper = '''

def _vozid(caminho, dono, raw):
    try:
        b = json.dumps({"dono": dono or "", "wav_b64": base64.b64encode(raw).decode()}).encode()
        with urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8797" + caminho, b, {"Content-Type": "application/json"}), timeout=30) as f:
            return json.loads(f.read())
    except urllib.error.HTTPError as e:
        try: return json.loads(e.read())
        except Exception: return {"erro": "HTTP %s" % e.code}
    except Exception as e: return {"erro": type(e).__name__}
'''
i = s.index("async def voice_in(")
s = s[:i] + helper.lstrip("\n") + "\n\n" + s[i:]
open(p, "w", encoding="utf-8").write(s); print("ligado")
PY
/opt/aurora/venv/bin/python -m py_compile $U/extras.py || { echo "ERRO compilar: reposto"; cp $U/extras.py.antes-vozid $U/extras.py; echo ESTADO=ERRO; exit 1; }
systemctl restart aurora-gateway; sleep 8; echo "   gateway: $(systemctl is-active aurora-gateway)"
echo "== 3. regressão do gateway (24 casos)"
cd /opt/aurora/core/aurora_unified && python3 /root/regressao/regressao.py /root/regressao/vozid.json | tail -2
echo ESTADO=PRONTO
