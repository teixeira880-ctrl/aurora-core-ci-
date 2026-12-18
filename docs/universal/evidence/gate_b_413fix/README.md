# Correção da falha 413 do Gate B (2026-12-09)

**Causa:** o commit `bde671c` (BIM até 100 MB) subiu `MAX_UPLOAD` de 12 MB para 102 MB. O middleware aplicava esse limite às **cinco** rotas de upload, apesar de o comentário dizer "only /v1/files". Assim, um corpo JSON de 13 MB em `/v1/files` passava o limite e já não recebia 413.

**Correção (sem enfraquecer limites):**
- `app.upload_limit(path, content-type)` aplica o limite BIM (`MAX_UPLOAD`) **só a uploads multipart para `/v1/files`**.
- Os outros corpos de upload, JSON/base64 em qualquer rota de upload, voltam ao limite anterior de 12 MB (`MAX_UPLOAD_OTHER`).
- O handler usa o mesmo predicado `is_multipart`.
- O teste `phase2_test` não foi alterado.

**Mudança de comportamento:** um ficheiro BIM enviado em JSON/base64 fica limitado pelos 12 MB do corpo, cerca de 9 MB de ficheiro. Ficheiros BIM maiores têm de ir em multipart, que é o que o cliente `control.py` já usa. É uma alteração ao Guard e fica REVIEW_PENDING.

**Evidência:**
- `test_upload_limit.py`: 4 testes unitários OK.
- Gate B em `c2f1583`, mais esta alteração ainda sem commit (`dirty=2`): phase2 **49/49** (antes 48/49); test_p2 119 OK; parity 31/31; worker 15/15; worker_cancel 5/5; admin 94/94 e 10/10; guardian 14/14; channels rc=0.

**Não verificado:** um upload multipart BIM real acima de 12 MB através do stack HTTP. O predicado está coberto por testes unitários, mas o caminho completo não foi exercido.
