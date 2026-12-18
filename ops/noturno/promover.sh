#!/bin/bash
# Promoção MANUAL de uma candidata do ciclo noturno (decisão 7 do CEO). Uso: promover.sh AAAAMMDD IMPRESSAO
# IMPRESSAO é o sha256 curto da candidata, escrito no relatório dessa noite: quem promove tem de o ter lido, e a aprovação
# fica ligada a ESSA candidata (se o modelo mudou entretanto, recusa). Só aceita noites PENDENTE_APROVACAO.
# Guarda a atual antes de trocar; se a troca falhar repõe-na; só regista a aprovação depois de confirmar a troca.
set -u
DATA=${1:?uso: promover.sh AAAAMMDD IMPRESSAO}; IMP=${2:?uso: promover.sh AAAAMMDD IMPRESSAO (ver relatorio_AAAAMMDD.txt)}
O=${NOTURNO_DIR:-/root/noturno}; APROV_DIR=${NOTURNO_APROV_DIR:-/etc/aurora/noturno}; C="aurora-4b-n$DATA"; A="aurora-4b-antes-promocao-$DATA"
. "$(dirname "$0")/decisao.sh" || { echo "decisao.sh em falta"; exit 2; }
[[ "$DATA" =~ ^[0-9]{8}$ ]] || { echo "data inválida"; exit 2; }
[ "$(cat "$O/decisao_$DATA.txt" 2>/dev/null)" = "PENDENTE_APROVACAO" ] || { echo "a noite $DATA não está PENDENTE_APROVACAO"; exit 3; }
CI=$(impressao_modelo "$C"); [ -n "$CI" ] || { echo "candidata $C não existe"; exit 4; }
[ "$CI" = "$IMP" ] || { echo "impressão $IMP não corresponde à candidata ($CI): nada foi trocado"; exit 4; }
grep -q "impressão $CI" "$O/relatorio_$DATA.txt" 2>/dev/null || { echo "o relatório desta noite não tem esta impressão: nada foi trocado"; exit 4; }
ollama rm "$A" >/dev/null 2>&1
ollama cp aurora-4b "$A" || { echo "não consegui guardar a atual: nada foi trocado"; exit 5; }
ollama rm aurora-4b >/dev/null || { echo "não consegui retirar a atual: nada foi trocado"; exit 5; }
if ! ollama cp "$C" aurora-4b || [ "$(impressao_modelo aurora-4b)" != "$CI" ]; then
  ollama rm aurora-4b >/dev/null 2>&1; ollama cp "$A" aurora-4b; echo "a troca falhou: reposta a anterior"; exit 6
fi
mkdir -p "$APROV_DIR"; echo "aprovado por ${SUDO_USER:-${USER:-?}} em $(date -u +%FT%TZ): $C ($CI)" >> "$APROV_DIR/aprovacoes.log"
echo FICA > "$O/decisao_$DATA.txt"; echo "promovida: $C ($CI); anterior guardada como $A"
