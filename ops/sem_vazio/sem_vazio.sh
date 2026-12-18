#!/bin/bash
# aurora-pro devolvia conteúdo vazio (finish=length) quando o qwen4 gastava todos os tokens a raciocinar (visto em FR e ES).
# Correção: se a resposta do aurora-pro vier vazia, repete o pedido com o raciocínio desligado. Cópia de segurança + regressão + reversão automática.
F=/opt/aurora/core/server/main.py; T=$(date +%Y%m%d%H%M); PY=/opt/aurora/venv/bin/python
Q="Quelle est la hauteur minimale d'un garde-corps en France pour un balcon ?"
echo "== 1. qual opção desliga o raciocínio no qwen4 (rota OpenAI do Ollama)"
MODO=$($PY - "$Q" <<'PY'
import json,sys,httpx
q=sys.argv[1]; base={"model":"qwen4:latest","stream":False,"max_tokens":400,"messages":[{"role":"user","content":q}]}
op={"reasoning_effort":{"reasoning_effort":"none"},"think":{"think":False},"no_think":None}
for nome,extra in op.items():
    p=json.loads(json.dumps(base))
    if extra: p.update(extra)
    else: p["messages"][-1]["content"]+=" /no_think"
    try:
        r=httpx.post("http://127.0.0.1:11434/v1/chat/completions",json=p,timeout=120).json(); c=r["choices"][0]["message"].get("content") or ""
    except Exception as e: c=""; print("  ",nome,"erro",str(e)[:80],file=sys.stderr)
    print("  ",nome,"->",repr(c[:90]),file=sys.stderr)
    if c.strip(): print(nome); break
PY
)
echo "modo escolhido: [$MODO]"; [ -n "$MODO" ] || { echo "NENHUMA_OPCAO_FUNCIONA — nada alterado"; exit 1; }
echo "== 2. aplicar"
cp $F $F.antes_semvazio_$T
$PY - "$F" "$MODO" <<'PY' || { echo "PATCH_FALHOU"; cp $F.antes_semvazio_$T $F; exit 1; }
import sys
f,modo=sys.argv[1],sys.argv[2]; s=open(f).read()
ancora='        result["model"] = model\n        stats["success"] += 1\n'
assert s.count(ancora)==1, "ancora %d"%s.count(ancora)
assert "SEM_VAZIO" not in s
if modo=="no_think": ajuste='            _ms = [dict(m) for m in _p2.get("messages") or []]\n            for _m in reversed(_ms):\n                if _m.get("role") == "user" and isinstance(_m.get("content"), str): _m["content"] = _m["content"].rstrip() + " /no_think"; break\n            _p2["messages"] = _ms\n'
elif modo=="think": ajuste='            _p2["think"] = False\n'
else: ajuste='            _p2["reasoning_effort"] = "none"\n'
bloco=('        # SEM_VAZIO: se o modelo gastou todos os tokens a raciocinar e a resposta veio vazia, repete sem raciocínio\n'
 '        try: _c = (((result.get("choices") or [{}])[0].get("message") or {}).get("content"))\n'
 '        except Exception: _c = "x"\n'
 '        if model == "aurora-pro" and not str(_c or "").strip():\n'
 '            _p2 = dict(payload)\n'+ajuste+
 '            try:\n'
 '                async with httpx.AsyncClient(timeout=180, trust_env=False) as _cl:\n'
 '                    _r2 = await _cl.post(OLLAMA + "/v1/chat/completions", json=_p2)\n'
 '                if not _r2.is_error and isinstance(_r2.json(), dict): result = _r2.json()\n'
 '            except httpx.HTTPError: pass\n')
open(f,"w").write(s.replace(ancora,bloco+ancora))
PY
$PY -m py_compile $F || { echo COMPILACAO_FALHOU; cp $F.antes_semvazio_$T $F; exit 1; }
volta(){ echo "REVERTER: $*"; cp $F.antes_semvazio_$T $F; systemctl restart aurora-core; sleep 8; systemctl is-active aurora-core; exit 1; }
systemctl restart aurora-core; sleep 8
for i in $(seq 1 20); do curl -s -m 3 -o /dev/null http://127.0.0.1:8781/health && break; sleep 2; done
echo "== 3. testes PT / FR / ES / email"
set -a; . /etc/aurora/aurora.env; set +a
cd /opt/aurora/core/aurora_unified && $PY - <<'PY' || volta "teste de linguas"
import json,time,urllib.request,keystore
k,kid=keystore.create(label="teste-semvazio-temp",scopes=["chat"],rate_chat=20)
P=["Tenho 3 paredes de 4,5 m por 2,7 m. Quantos m² de parede tenho ao todo?","Quelle est la hauteur minimale d'un garde-corps en France pour un balcon ?",
   "¿Cuántos sacos de cemento de 25 kg necesito para 1 m³ de hormigón?","Escreve um email curto a um cliente a marcar uma visita à obra amanhã às 10h."]
ok=0
try:
  for q in P:
    t=time.time(); r=json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions",json.dumps({"model":"aurora-pro","messages":[{"role":"user","content":q}],"max_tokens":400}).encode(),{"Content-Type":"application/json","Authorization":"Bearer "+k}),timeout=300))
    a=r["choices"][0]["message"]["content"] or ""; ok+=bool(a.strip()); print("  %.1fs"%(time.time()-t),q[:30],"->",a[:110].replace("\n"," "))
finally: keystore.revoke(kid)
print("respostas não vazias: %d/4"%ok); assert ok==4
PY
echo "== 4. regressão"
bash /root/reg_check4.sh > /root/reg_semvazio.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_semvazio.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || { tail -12 /root/reg_semvazio.txt | cut -c1-200; volta "regressão $R"; }
echo "SEM_VAZIO_OK (cópia: $F.antes_semvazio_$T)"
