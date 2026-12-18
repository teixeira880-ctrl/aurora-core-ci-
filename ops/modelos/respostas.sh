#!/bin/bash
# Respostas cortadas a meio: orçamento da resposta normal 512 → 2048 tokens (configurável). Volta atrás se a regressão piorar.
U=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M); cp $U/config.py $U/config.py.antes_tokens_$T
python3 - <<'PY'
p = "/opt/aurora/core/aurora_unified/config.py"; s = open(p).read()
a = '    return 512, "aurora-pro"\n'
assert s.count(a) == 1
s = s.replace(a, '    return _int("AUA_TOKENS_RESPOSTA", 2048), "aurora-pro"   # 512 cortava as respostas a meio com o Qwen4\n')
open(p, "w").write(s); print("ok")
PY
cd /opt/aurora/core && /opt/aurora/venv/bin/python -m py_compile aurora_unified/config.py || { cp $U/config.py.antes_tokens_$T $U/config.py; echo ERRO_COMPILA; exit 1; }
systemctl restart aurora-gateway aurora-worker; sleep 8
echo "gateway HTTP $(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health)"
echo "== tempos com o Qwen4 (pedido do vídeo)"
python3 - <<'PY'
import json, time, urllib.request
m = [l.split("=",1)[1].strip() for l in open("/etc/aurora/aurora.env") if l.startswith("CORE_PRO_MODEL=")][0]
sis = open("/root/sistema_1190.txt").read()
for q, mt in [("o que conheces de construção?", 2048), ("uma casa de 200m2 em L num terreno de 1500m2 faz todo o dossier", 2048), ("ok percebi faz o que consegues", 4096)]:
    b = json.dumps({"model": m, "messages": [{"role":"system","content":sis},{"role":"user","content":q}], "max_tokens": mt, "temperature": 0}).encode()
    t = time.time(); r = json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:11434/v1/chat/completions", b, {"Content-Type":"application/json"}), timeout=600))
    c = r["choices"][0]; u = r.get("usage", {})
    print("%-45s %5.1fs fim=%s saida=%s tokens think=%s" % (q[:45], time.time()-t, c.get("finish_reason"), u.get("completion_tokens"), "<think>" in (c["message"].get("content") or "") or bool(c["message"].get("reasoning"))))
PY
echo "== regressão"; R=$(bash /root/reg_check4.sh 2>&1 | grep -E "RESULTADO|FALHA"); echo "$R"
echo "$R" | grep -q "RESULTADO: 24/24" || { cp $U/config.py.antes_tokens_$T $U/config.py; systemctl restart aurora-gateway aurora-worker; echo REVERTIDO; }
echo FIM_TOKENS
