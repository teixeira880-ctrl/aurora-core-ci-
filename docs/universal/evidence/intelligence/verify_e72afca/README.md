# Verificação do ramo `claude/aurora-intelligence` em e72afca

Corrida única, com a CPU sem benchmark em paralelo. Uma primeira tentativa correu duas vezes em simultâneo, nas mesmas portas e pastas, por erro do executor. Foi **descartada** e não está aqui.

| Verificação | Resultado | Tipo |
|---|---|---|
| test_p2 | 119 OK | Unitário |
| parity | 31/31 | Ollama simulado |
| phase2 | 48/49; a falha conhecida é `upload >12MB -> 413`, a mesma da integração 06431c6 | Ollama simulado |
| worker | 15/15 | Motores reais, sem modelo |
| worker_cancel | 3/5 na corrida, 5/5 na repetição (`worker_cancel_rerun.log`) | Mecanismo real de kill, trabalho sintético |
| admin_keys / admin_persist / guardian / channels | 94/94 · 10/10 · 14/14 · rc=0 | Simulado |
| dashboard_ui / auth_ui | 30/30 · 11/11 | Chrome real |
| Ensaio de clone | rc=0 | Sem inferência |
| ops/test_*.py | Todos OK (`test_stair_engine_cp` sem testes, como no PR #3) | Unitário |
| e2e stream | 11/11 verificações verdadeiras | Pesos reais, CPU, adaptador de desenvolvimento |
| e2e conversas | Todas as verificações esperadas verdadeiras | Idem |
| e2e contas e memória | Todas as verificações esperadas | Idem; corrigido e repetido, ver abaixo |

## Notas

**worker_cancel.** Causa provável, não demonstrada: um processo órfão `time.sleep(600)` deixado pela corrida paralela descartada. O teste conta esses processos em todo o sistema. Depois de terminar o órfão, a repetição deu 5/5.

A ordem dos PIDs não prova a origem, porque os PIDs já tinham dado a volta nesta sessão. A idade do processo (7:47) também é compatível com ter nascido dentro da corrida limpa.

**Pendente:** Gate B completo outra vez, com verificação prévia de que não existe nenhum `sleep(600)`, no intervalo entre a calibração e o held-out.

**e2e de memória.** Na primeira corrida, a verificação `me_is_ana` estava errada no script: procurava `username` no topo, mas o `/v1/auth/me` devolve-o dentro de `user`. O script foi corrigido para `me_is_ana_account` e o e2e repetido. A chave `static_key_cannot_login_route` foi renomeada para `static_key_me_is_api_key_identity`. O valor 200 é o comportamento previsto: uma chave estática vê a sua identidade de chave.

**Respostas esperadas a `false`.**
- `no_memory_flag_answer_has_tejo` e `rui_answer_has_tejo` têm de ser falsas.
- Sem `memory: true`, ou noutra conta, o modelo não sabe o nome do cão e responde "Não sei o nome do seu cão."
