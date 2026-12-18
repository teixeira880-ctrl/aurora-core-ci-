# Erros 400 do telemóvel — diagnóstico e correção (12/12/2026)

Diagnóstico (registo de uso, chave telemovel-android 21086185cbf7):
- 10/12: 60 x 400 (~2,6 s); 11/12: 386 x 400, quase todos em ~0,07 s (rejeição imediata no core), em rajadas
  (06 h UTC: 136; 09 h: 99) — padrão de repetição automática da app. 12/12 até às 10 h: 0.
- O gateway transformava qualquer 4xx do core em "Request rejected by Aurora core" e o registo só tinha o status,
  por isso não havia motivo.
- 42 rejeições por limite (429) a 11/12: limite rate_chat=10/min.

Correção instalada (backup /root/backup_erros400_202612121044, regressão 24/24):
- registo de uso passa a ter "er" = tipo|modelo da mensagem para respostas >= 400 (sem nomes de ficheiros nem texto do utilizador);
- telemovel-android: rate_chat 10 -> 60/min.
Próximo: quando aparecerem novos 400, ler o campo "er" e corrigir a causa (app ou core).
