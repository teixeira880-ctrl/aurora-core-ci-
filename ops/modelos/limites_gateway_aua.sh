#!/bin/bash
# O gateway só lê variáveis com o prefixo AUA_ (config._int): MAX_CONTEXT_CHARS=200000 estava a ser ignorado (ficava 24 000).
E=/etc/aurora/aurora.env; U=/opt/aurora/core/aurora_unified; T=$(date +%Y%m%d%H%M)
cp $E $E.antes_aua_$T; cp $U/config.py $U/config.py.antes_aua_$T
volta(){ cp $E.antes_aua_$T $E; cp $U/config.py.antes_aua_$T $U/config.py; systemctl restart aurora-gateway aurora-worker; echo "REVERTIDO: $1"; exit 1; }
sed -i '/^MAX_CONTEXT_CHARS=/d' $E
põe(){ grep -q "^$1=" $E && sed -i "s|^$1=.*|$1=$2|" $E || echo "$1=$2" >> $E; }
põe AUA_MAX_CONTEXT_CHARS 200000     # ~65k tokens do contexto do Ollama
põe AUA_MAX_TOKENS_CAP 8192          # máximo de tokens de resposta que um cliente pode pedir (era 1024)
põe AUA_GEN_TIMEOUT 240              # pedidos longos com o Qwen4 (pensa antes de responder) passavam os 75 s
põe AUA_QUEUE_WAIT 60                # espera na fila antes de recusar (era 20 s)
põe AUA_MAX_QUEUE 8                  # pedidos em fila (era 2) — a chave do ConstruPilot passou a 60/min
põe AUA_TOKENS_RESPOSTA 4096
python3 - <<'PY'
p = "/opt/aurora/core/aurora_unified/config.py"; s = open(p).read()
a = '_int("AUA_TOKENS_RESPOSTA", 2048)'
if a in s: s = s.replace(a, '_int("TOKENS_RESPOSTA", 4096)'); open(p, "w").write(s); print("config: TOKENS_RESPOSTA lido de AUA_TOKENS_RESPOSTA")
PY
cd /opt/aurora/core && /opt/aurora/venv/bin/python -m py_compile aurora_unified/config.py || volta "compila"
systemctl restart aurora-gateway aurora-worker; sleep 8
P=$(systemctl show -p MainPID --value aurora-gateway)
cd $U && /opt/aurora/venv/bin/python -c "
import os; os.environ.update(dict(l.strip().split('=',1) for l in open('/etc/aurora/aurora.env') if '=' in l and not l.startswith('#')))
import config; print('ativo: MAX_CONTEXT_CHARS', config.MAX_CONTEXT_CHARS, '| MAX_TOKENS_CAP', config.MAX_TOKENS_CAP, '| GEN_TIMEOUT', config.GEN_TIMEOUT, '| QUEUE_WAIT', config.QUEUE_WAIT, '| MAX_QUEUE', config.MAX_QUEUE, '| resposta', config.modelo_resposta('olá')[0])"
c=$(curl -s -o /dev/null -w '%{http_code}' -m 3 localhost:8790/health); [ "$c" = 200 ] || [ "$c" = 401 ] || volta "gateway"
echo "== teste pela rota do ConstruPilot (chave temporária com as mesmas permissões)"
set -a; . $E; set +a
cd $U && /opt/aurora/venv/bin/python - <<'PY'
import json, time, urllib.request, urllib.error, keystore
k = keystore.get("50b1227c9078"); tok, kid = keystore.create(label="teste-contexto-temporario", scopes=k["scopes"], rate_chat=60)
frase = "A cofragem da laje do piso 1 foi verificada e o betão C25/30 chega às oito da manhã. "
for n in (48000, 120000, 190000):
    txt = "O código da obra é MIRANTE-2290. " + frase * (n // len(frase)) + "\nQual é o código da obra?"
    rq = urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions", json.dumps({"model": "aurora-pro", "messages": [{"role": "user", "content": txt}], "max_tokens": 800}).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    t = time.time()
    try:
        r = json.load(urllib.request.urlopen(rq, timeout=400)); a = r["choices"][0]["message"]["content"]
        print("%7d caracteres: HTTP 200 em %.1fs tokens=%s → %s" % (len(txt), time.time() - t, r.get("usage", {}).get("prompt_tokens"), "certo" if "2290" in a else "errado: " + a[:80]))
    except urllib.error.HTTPError as e: print("%7d caracteres: HTTP %d em %.1fs → %s" % (len(txt), e.code, time.time() - t, e.read()[:200].decode("utf-8", "replace")))
keystore.revoke(kid, actor="claude"); print("chave temporária revogada")
PY
echo "== regressão"; R=$(bash /root/reg_check4.sh 2>&1 | grep -E "RESULTADO|FALHA"); echo "$R"; echo "$R" | grep -q "RESULTADO: 24/24" || volta "regressão"
echo FIM_C50
