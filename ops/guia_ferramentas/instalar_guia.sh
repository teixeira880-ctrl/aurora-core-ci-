#!/bin/bash
# Guia de uso de ferramentas no gateway (/v1/chat/completions com tools): uma mensagem de sistema curta e genérica.
# Mede antes/depois com o banco de 120 ferramentas; reverte se a regressão não der 24/24 ou se o banco piorar.
set -u
PY=/opt/aurora/venv/bin/python; A=/opt/aurora/core/aurora_unified/app.py; T=$(date +%Y%m%d%H%M)
ANTES=$(grep -oE "ferramenta certa [0-9]+" /root/fase2c.out | tail -1 | grep -oE "[0-9]+$"); echo "antes: $ANTES/24"
cp $A $A.antes_guia_$T
$PY - "$A" <<'P' || { cp $A.antes_guia_$T $A; echo PATCH_FALHOU; exit 1; }
import sys
f = sys.argv[1]; s = open(f).read()
a = '        p = translate.chat_request({**b, "stream": False})\n'
assert s.count(a) == 1 and "_GUIA_FERRAMENTAS" not in s
s = s.replace(a, '        if b.get("tools") and b.get("tool_choice") != "none":   # guia genérico de uso de ferramentas (17/12)\n'
              '            b = {**b, "messages": [{"role": "system", "content": _GUIA_FERRAMENTAS}] + list(b.get("messages") or [])}\n' + a)
g = '''_GUIA_FERRAMENTAS = ("Uso de ferramentas: se uma das ferramentas disponíveis faz o que o utilizador pede, chama-a já, neste turno, "
    "com os dados que o pedido dá; não peças confirmação nem dados opcionais. Escolhe a ferramenta cujo nome e descrição "
    "correspondem à ação pedida: criar → create_*/gerar; procurar → find_*/search_*; alterar → update_*/editar; calcular → o motor de "
    "cálculo dessa especialidade; estimar custo → estimate_*. Datas relativas (hoje, amanhã) passam-se como estão ou calculadas a partir da data atual. "
    "Só perguntas ao utilizador quando falta um dado obrigatório que nenhuma ferramenta consegue obter.")


'''
anc = '@app.post("/v1/chat/completions")'
assert s.count(anc) == 1
s = s.replace(anc, g + anc)
open(f, "w").write(s)
P
$PY -m py_compile $A || { cp $A.antes_guia_$T $A; echo COMPILACAO_FALHOU; exit 1; }
systemctl restart aurora-gateway; sleep 12
bash /root/reg_check4.sh > /root/reg_guia.txt 2>&1; R=$(grep -oE "[0-9]+/[0-9]+" /root/reg_guia.txt | tail -1); echo "regressão: $R"
$PY -W ignore /root/teste_120.py aurora-pro > /root/t120_guia.out 2>&1; cat /root/t120_guia.out | cut -c1-200
DEP=$(grep -oE "ferramenta certa [0-9]+" /root/t120_guia.out | tail -1 | grep -oE "[0-9]+$")
if [ "$R" != "24/24" ] || [ -z "$DEP" ] || [ "$DEP" -lt "${ANTES:-0}" ]; then cp $A.antes_guia_$T $A; systemctl restart aurora-gateway; sleep 10; echo "REVERTIDO (regressão $R, banco $ANTES → $DEP)"; else echo "GUIA_OK ($ANTES → $DEP)"; fi
echo FIM_GUIA
