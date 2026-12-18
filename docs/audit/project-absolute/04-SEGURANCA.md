# Auditoria de segurança

**Âmbito.** Código na base `ac6ce63`, executado em Linux. Não foram testados o túnel Cloudflare real, o Windows/Acer nem a configuração externa. **Nenhum sistema é declarado seguro.** Este documento lista apenas o que foi verificado.

## Modelo de ameaça considerado

| Ator | Ponto de entrada |
|---|---|
| Atacante anónimo na Internet | Túnel → Gateway |
| Cliente legítimo malicioso | Chave válida com âmbitos restritos |
| Ficheiro hostil | PDF, imagem, IFC ou DWG |
| Processo local | Loopback, ficheiros de segredos |

## Constatações

| ID | Gravidade | Vetor | Estado | Classe |
|---|---|---|---|---|
| F01 | **Crítica** | Anónimo: 31 pedidos com chave inválida → 429 para todas as chaves válidas durante 60 s, repetível indefinidamente | Confirmado em loopback; exposição via túnel N/V | EXEC |
| F03 | Alta | Cliente: uma chave limitada a `aurora-fast`/`orchestrate` obtém chat livre em `aurora-pro` | Confirmado com stub | SIM |
| F02 | Alta (integridade) | Erro de unidade apresentado como cálculo determinístico | Confirmado | EXEC + SIM |
| F11 | Alta (Linux) | Segredos em texto claro em `/tmp`, com `chmod` depois de escrever (janela de corrida) | Código | COD |
| F16 | Média | Os routers de laboratório do Core fazem chamadas à Internet com a chave do Core; a superfície é maior do que o necessário | Código + rotas | EXEC + COD |
| F18 | Média | `science.eval` com expoente enorme demora 7 s sem timeout (exige o token do worker) | Medido pelo agente | AGT |
| F20 | Baixa | Resposta guardada em buffer até 16 MiB por pedido; com fila 6 o pico é cerca de 100 MiB | Código | COD |
| F19 | Baixa | `Content-Disposition` sem sanitização | Código | COD |
| — | Baixa | `exec_module` sem hash no laboratório (`aurora_rc572d1_semantic.py:7`) | Código | AGT |

## Controlos verificados como corretos

| Controlo | Evidência |
|---|---|
| Hash SHA-256 de chaves com 288 bits de entropia e tombstones resistentes a restauro | `revocation_test.log` 9/9 |
| Setup administrativo de uso único, cookie HttpOnly/SameSite, CSRF, Origin/Host, rejeição de `X-Forwarded-*`, 429 após 5 falhas, logs sem segredos | `admin_auth_test_adapted.log` 43/43 (cookie e CSRF redigidos) |
| Ficheiros: ID validado por regex, isolamento por owner, magic bytes, quota, TTL e apagamento por sobrescrita | `audit_probe.json` D; `files.py:55` |
| Allowlist Gateway→Core de 7 rotas | `core_client.py:8-9` |
| Serviços ligados em 127.0.0.1 | `run_gateway.py`, `service.py` |
| Worker: token hmac, isolamento em subprocesso, kill da árvore | `worker.py:211-241` |
| Motores: limite de 32 MB e hash antes e depois | `engines/ifc/Program.cs` |
| Dependências: 0 CVE conhecidos (pip-audit, NuGet `--vulnerable`) | `pip_audit_*.txt`, `nuget_vulnerable.txt` |
| Dashboard: 0 `innerHTML`, 56 `textContent` | grep (não testado num browser) |

## Correções recomendadas

1. **F01.** Procurar primeiro o hash da chave apresentada. Uma chave válida nunca é bloqueada. As falhas são contadas por chave apresentada (prefixo/hash) e por `CF-Connecting-IP`, aceite **só** quando o pedido vem do cloudflared local. O limite global fica apenas como disjuntor de último recurso, muito mais alto e sem afetar chaves válidas. *Aceitação:* com 1000 pedidos inválidos, uma chave válida continua a receber 200.
2. **F03.** O orquestrador recebe a chave e aplica `models` e `scopes` em cada passo. *Aceitação:* chave com `models=[aurora-fast]` → nenhum pedido upstream a outro modelo; chat via `run` exige o âmbito `chat`.
3. **F11.** Backend de segredos para Linux fora de `/tmp`, com `os.open(..., 0o600)` antes de escrever. *Aceitação:* o bandit B108 desaparece e o ficheiro nunca é legível por outro utilizador.
4. **F16.** Montar os routers de laboratório só com `AURORA_LAB=1`. *Aceitação:* o mapa de rotas de produção tem apenas as rotas usadas pelo Gateway e as administrativas.
5. **F18.** Limitar os expoentes e os dígitos em `frac()` e incluir `science.eval` em `ISOLATED`.
6. **Processo.** Adicionar CI com bandit, pip-audit e `dotnet list package --vulnerable` e um teste de regressão para F01–F03.
