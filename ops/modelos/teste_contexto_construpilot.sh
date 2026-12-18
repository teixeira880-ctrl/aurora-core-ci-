#!/bin/bash
U=/opt/aurora/core/aurora_unified; PY=/opt/aurora/venv/bin/python
echo "== valores ativos no processo do gateway"
P=$(systemctl show -p MainPID --value aurora-gateway); tr '\0' '\n' < /proc/$P/environ | grep -E "^(MAX_CONTEXT_CHARS|GEN_TIMEOUT|MAX_TOKENS_CAP|QUEUE_WAIT|MAX_QUEUE|INFLIGHT|AUA_TOKENS_RESPOSTA|MAX_BODY)=" || echo "(nenhuma destas variáveis no ambiente do gateway → valores por omissão do código)"
systemctl cat aurora-gateway | grep -E "EnvironmentFile|Environment="
echo "== teste com a mesma rota e permissões da chave construpilot (chave temporária)"
set -a; . /etc/aurora/aurora.env; set +a
cd $U && $PY - <<'PY'
import json, time, urllib.request, urllib.error, keystore
k = keystore.get("50b1227c9078")
tok, kid = keystore.create(label="teste-contexto-temporario", scopes=k["scopes"], rate_chat=60)
frase = "A cofragem da laje do piso 1 foi verificada e o betão C25/30 chega às oito da manhã. "
for n in (20000, 48000, 120000):
    txt = "O código da obra é MIRANTE-2290. " + frase * (n // len(frase)) + "\nQual é o código da obra?"
    corpo = {"model": "aurora-pro", "messages": [{"role": "system", "content": "Responde em português."}, {"role": "user", "content": txt}], "max_tokens": 800}
    rq = urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions", json.dumps(corpo).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + tok})
    t = time.time()
    try:
        r = json.load(urllib.request.urlopen(rq, timeout=400)); a = r["choices"][0]["message"]["content"]
        print("%7d caracteres: HTTP 200 em %.1fs tokens=%s → %s" % (len(txt), time.time() - t, r.get("usage", {}).get("prompt_tokens"), "certo" if "2290" in a else "errado: " + a[:80]))
    except urllib.error.HTTPError as e:
        print("%7d caracteres: HTTP %d em %.1fs → %s" % (len(txt), e.code, time.time() - t, e.read()[:250].decode("utf-8", "replace")))
keystore.revoke(kid, actor="claude"); print("chave temporária revogada")
PY
echo "== erros do gateway na última hora (construpilot)"
grep '"k": "50b1227c9078"' /var/lib/aurora/data/usage/usage-2026-12-11.jsonl | python3 -c "
import sys,json,collections; c=collections.Counter()
for l in sys.stdin: r=json.loads(l); c[r.get('s')]+=1
print(dict(c))"
