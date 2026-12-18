# Decisão final do ciclo noturno (Genesis fase II, decisão 7 do CEO): nenhum modelo substitui o de produção sem aprovação
# humana. A candidata pode ser testada no lugar da aurora-4b durante a noite (é assim que a regressão pelo gateway a mede),
# mas no fim do ciclo volta SEMPRE a anterior. Uma candidata que passou todos os critérios fica PENDENTE_APROVACAO e só
# entra em produção pela mão de uma pessoa: promover.sh AAAAMMDD <impressão>, com a impressão (sha256 curto) escrita no
# relatório dessa noite. Não há ficheiro de aprovação que o ciclo leia (revisão independente da fase II, D4).
# Resultado em $O/decisao_$DATA.txt: VOLTA (critério falhou), PENDENTE_APROVACAO (passou, aguarda pessoa) ou ERRO_SEM_DECISAO.
# Usa ollama e, se existir, recarregar (definida em ciclo_noturno.sh).
impressao_modelo(){ ollama show "$1" --modelfile 2>/dev/null | sed -n 's#^FROM .*sha256-##p' | head -1 | cut -c1-12; }
reverter_noturno(){   # repõe a aurora-4b guardada antes da troca desta noite
  ollama rm aurora-4b >/dev/null 2>&1
  ollama cp "aurora-4b-antes-n$1" aurora-4b || { echo "ERRO: não consegui repor aurora-4b-antes-n$1"; return 1; }
  if type recarregar >/dev/null 2>&1; then recarregar; fi
}
decisao_final(){
  local DATA=$1 O=$2 d
  d=$(cat "$O/decisao_$DATA.txt" 2>/dev/null)
  [ -n "$d" ] || d=ERRO_SEM_DECISAO
  if [ "$d" = "FICA" ]; then
    d=PENDENTE_APROVACAO
    echo "DECISÃO FINAL: PENDENTE_APROVACAO — a candidata passou os critérios; fica a anterior até uma pessoa aprovar." >> "$O/relatorio_$DATA.txt"
    echo "Candidata aurora-4b-n$DATA, impressão $(impressao_modelo "aurora-4b-n$DATA")." >> "$O/relatorio_$DATA.txt"
    echo "Para a pôr em produção (depois de ler este relatório): ops/noturno/promover.sh $DATA <impressão>" >> "$O/relatorio_$DATA.txt"
  fi
  echo "$d" > "$O/decisao_$DATA.txt"
  reverter_noturno "$DATA" && echo "voltei à versão anterior ($d)"
}
