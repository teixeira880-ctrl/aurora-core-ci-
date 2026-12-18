#!/bin/bash
# Estilo das respostas do chat direto (/v1/chat/completions sem mensagem de sistema do cliente):
# português de Portugal, respostas diretas, sem fórmulas LaTeX, números à portuguesa. Cópia + testes + regressão + reversão.
F=/opt/aurora/core/server/main.py; T=$(date +%Y%m%d%H%M); PY=/opt/aurora/venv/bin/python
cp $F $F.antes_estilo_$T
$PY - "$F" <<'PY' || { echo PATCH_FALHOU; cp $F.antes_estilo_$T $F; exit 1; }
import sys
f=sys.argv[1]; s=open(f).read()
ancora='    payload["model"] = MODELS[model]\n    payload["stream"] = False\n'
assert s.count(ancora)==1, "ancora %d"%s.count(ancora); assert "ESTILO_AURORA" not in s
bloco=('    # ESTILO_AURORA: só quando o cliente não mandou mensagem de sistema própria\n'
 '    if os.environ.get("CORE_ESTILO", "1") == "1" and model in ("aurora-pro", "aurora-fast", "aurora-raciocinio") \\\n'
 '            and not any(m.get("role") == "system" for m in payload.get("messages") or []):\n'
 '        payload["messages"] = [{"role": "system", "content": (\n'
 '            "Responde na língua da pergunta. Em português escreve sempre português de Portugal: trata por tu ou de forma impessoal, "\n'
 '            "nunca «você»; usa «percentagem», «betão», «equipa», «facto», nunca as formas do Brasil. "\n'
 '            "Sê direta e curta: primeiro o resultado, depois só os passos necessários. "\n'
 '            "Não uses LaTeX nem fórmulas entre $; escreve as contas em texto simples (ex.: 80,90 × 12,5 = 1 011,25). "\n'
 '            "Números à maneira portuguesa e francesa: vírgula decimal e espaço nos milhares (1 042, nunca 1.042).")}] \\\n'
 '            + list(payload.get("messages") or [])\n')
open(f,"w").write(s.replace(ancora,bloco+ancora))
PY
$PY -m py_compile $F || { echo COMPILACAO_FALHOU; cp $F.antes_estilo_$T $F; exit 1; }
volta(){ echo "REVERTER: $*"; cp $F.antes_estilo_$T $F; systemctl restart aurora-core; sleep 8; systemctl is-active aurora-core; exit 1; }
systemctl restart aurora-core; sleep 8
for i in $(seq 1 20); do curl -s -m 3 -o /dev/null http://127.0.0.1:8781/health && break; sleep 2; done
set -a; . /etc/aurora/aurora.env; set +a
cd /opt/aurora/core/aurora_unified && $PY - <<'PY' || volta "testes de estilo"
import json,time,re,urllib.request,keystore
k,kid=keystore.create(label="teste-estilo-temp",scopes=["chat"],rate_chat=30)
P=[("pt","Vou fazer 80,90 m² de parede em bloco de 50×20 cm (12,5 blocos por m²). Quantos blocos compro com 3% de perdas?",["1 042","1042"]),
   ("pt","Uma escada vence 3,76 m de altura e cada espelho pode ter no máximo 17,50 cm. Quantos degraus (espelhos) são precisos e com que altura cada um?",["22"]),
   ("pt","Um telhado com 23% de inclinação e 11,10 m de vão horizontal. Quanto sobe na vertical?",["2,55"]),
   ("fr","Quelle est la hauteur minimale d'un garde-corps en France pour un balcon ?",[]),
   ("es","¿Cuántos sacos de cemento de 25 kg necesito para 1 m³ de hormigón?",[]),
   ("pt","Escreve um email curto a um cliente a marcar uma visita à obra amanhã às 10h.",[])]
bons=0
try:
  for m in ("aurora-pro","aurora-fast"):
    for lg,q,esp in P:
      t=time.time()
      r=json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/chat/completions",json.dumps({"model":m,"temperature":0.1,"max_tokens":600,"messages":[{"role":"user","content":q}]}).encode(),{"Content-Type":"application/json","Authorization":"Bearer "+k}),timeout=300))
      ch=r["choices"][0]; a=re.sub(r"<think>.*?</think>","",ch["message"]["content"] or "",flags=re.S)
      prob=[]
      if not a.strip(): prob.append("vazia")
      if "$" in a or "{,}" in a or "\\frac" in a: prob.append("latex")
      if lg=="pt" and re.search(r"\bvocê\b|porcentagem|\bconcreto\b",a,re.I): prob.append("pt-br")
      if esp and not any(e in a for e in esp): prob.append("resultado?")
      if ch.get("finish_reason")=="length": prob.append("cortada")
      ok = not prob; bons+=ok
      print("%-11s %s %5.1fs %4s tok %s | %s"%(m,lg,time.time()-t,(r.get("usage") or {}).get("completion_tokens"),"OK" if ok else ",".join(prob),a[:150].replace("\n"," ")))
finally: keystore.revoke(kid)
print("ESTILO %d/12"%bons); assert bons>=10
PY
bash /root/reg_check4.sh > /root/reg_estilo.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_estilo.txt | tail -1); echo "regressão: $R"
[ "$R" = "24/24" ] || { tail -12 /root/reg_estilo.txt | cut -c1-200; volta "regressão $R"; }
echo "ESTILO_OK (cópia: $F.antes_estilo_$T)"
