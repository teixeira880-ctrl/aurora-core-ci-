# Decisões técnicas — Fase II

## Etapa A

### D-A1 — Falhas de autenticação contadas por cliente, por chave e globalmente; chave válida primeiro (F01)

- **Decisão.** `keystore.lookup` corre antes de qualquer contagem. O `FailureLimiter` (`aurora_unified/authlimit.py`) só atua sobre pedidos sem chave válida.
- **Porquê.** O antigo deque global permitia que qualquer pessoa bloqueasse todas as chaves com 31 pedidos. Com esta ordem, uma chave válida nunca é afetada.
- **Tabela fixa sem eviction (4096 slots, blake2b com sal por processo).** Com memória limitada, um atacante podia rodar IPs para expulsar o próprio contador e ganhar crédito novo; aqui isso não acontece. O preço são colisões ocasionais entre clientes não autenticados, que só os tornam mais restritivos.
- **IPv6 agrupado por /64.** É a unidade mínima que um operador costuma atribuir a um cliente.
- **Cabeçalhos de proxy.** São ignorados por omissão. Só são lidos com `AUA_CLIENT_IP_HEADER` definido **e** com o par TCP em `AUA_TRUSTED_PROXIES`. Um cliente não consegue falsificar a sua origem.
- **Disjuntor global (600/60 s).** Afeta apenas pedidos não autenticados. Limita o custo de uma inundação distribuída sem afetar quem tem chave.
- **429 do limitador sem escrita no ledger.** Uma inundação não se pode transformar em escrita em disco.
- **Rejeitado.** Abrandar ou bloquear depois da consulta à chave. Com 288 bits de entropia, adivinhar é inviável; a ameaça real era a negação de serviço.

| Variável | Omissão | Efeito |
|---|---|---|
| `AUA_FAIL_PER_CLIENT` | 30 | Falhas por cliente por janela de 60 s |
| `AUA_FAIL_PER_KEY` | 30 | Falhas por chave conhecida (revogada, suspensa ou expirada) |
| `AUA_FAIL_GLOBAL` | 600 | Disjuntor para todos os não autenticados |
| `AUA_CLIENT_IP_HEADER` | vazio | Por exemplo `CF-Connecting-IP` atrás do cloudflared. **Configuração externa: requer autorização** |
| `AUA_TRUSTED_PROXIES` | `127.0.0.1,::1` | Pares TCP cujo cabeçalho é aceite |

`FAIL_LIMIT` em `config.py` fica como nome legado e já não é usado pelo Guard.

### D-A2 — Política de autorização única, com negação por defeito (F03)

- **Decisão.** `aurora_unified/authz.py`: `Policy(key)` é o único lugar onde se decide âmbito, modelo e motor.
- **`STEP_RULES`.** Mapeia cada passo para (âmbito, motor). Um passo sem regra é recusado.
- **Modelos.** São verificados pelo alias Aurora e nunca pelo nome upstream. Um nome desconhecido é recusado. Uma lista vazia significa «todos», para manter compatibilidade com as chaves existentes.
- **`orchestrate`.** Apenas autoriza usar o orquestrador; não concede os âmbitos dos passos. Esta era a raiz do F03.
- **Cadeias forçadas.** As cadeias de `/v1/images/analyze` e de documentos são autoritárias: `options.engines` do cliente não as substitui.
- **Novo alias `aurora-vision`.** Dá nome ao modelo de visão do worker, para que possa ser autorizado ou negado por chave.

### D-A3 — Entradas de cálculo validadas deterministicamente antes de qualquer `deterministic: true` (F02)

- **Decisão.** O leitor determinístico (`units.py`, `calc_inputs.py`) é a fonte das entradas. O LLM só confirma, e tem de devolver valor e unidade tal como estão escritos.
- **Desacordo e ambiguidade.** Desacordo leva à abstenção (`llm_disagreement`). Ambiguidade também.
- **Decimal ponta a ponta.** Os fatores de conversão são exatos (mm = 0,001 m) e não há tolerância de vírgula flutuante a justificar. A comparação com o LLM é feita por igualdade exata de Decimal, já em SI.
- **Números ambíguos.** «1.240» e «1,240», com parte inteira diferente de zero, abstêm-se. Em PT o ponto é separador de milhares e em EN é decimal, e não há forma segura de decidir.
- **Unidades.** Não se inventam. Um número sem unidade leva à abstenção (`missing_unit`). A única inferência é «desperdício ausente → 0 %», sempre anotada na resposta.
- **Plausibilidade** (`_DEFAULT_LIMITS`, sobreposição com `AUA_CALC_LIMITS` em JSON):

  | Grandeza | Limites | Justificação |
  |---|---|---|
  | Espessura | 0,03–3,00 m | Abaixo de 3 cm já não é laje de betão corrente, e é aí que cai o erro mm↔cm. Acima de 3 m é típico de cm lidos como m |
  | Área | 0,01–200 000 m² | Acima disto não é um elemento único |
  | Comprimento/largura | 0,01–2000 m | |
  | Desperdício | 0–25 % | Valores típicos de obra ficam abaixo de 10 %; acima de 25 % é provável erro de entrada |

  Fora dos limites → `out_of_range`, que pode ser confirmado com `confirm_out_of_range: true`. A confirmação levanta **apenas** o limite: o acordo com o LLM e as restantes verificações mantêm-se (teste `test_confirmation_is_not_a_bypass_for_the_old_llm_answer`). Um JSON malformado em `AUA_CALC_LIMITS` é ignorado e ficam os limites de origem.
- **Decisão pendente do utilizador.** Aplicar a plausibilidade também ao endpoint tipado `/v1/calculations` (estado atual) ou só ao caminho NL. Ver QUALITY_GATE_A §6.
- **`science`.** Passa a `unverified` e não determinística: só verifica a presença dos dados.
- **`table`.** Só é determinística com mapeamento determinístico.

### D-A4 — Níveis de validação; plausibilidade como aviso no endpoint tipado (fecho do Gate A)

- **Decisão do utilizador.** Sem limites universais arbitrários; separar validade matemática, dimensional, plausibilidade técnica, conformidade regulamentar e aprovação profissional (`plausibility.py`).
- **Endpoint tipado.**
  - Rejeita só o que já rejeitava, ou seja, o contrato do motor do Core.
  - O invulgar dá 200 com avisos estruturados.
  - Os campos novos são aditivos (`validation.schema=2`).
- **Texto livre.** Abstém-se e pede confirmação fora da faixa do elemento. A confirmação nunca levanta erros de unidade, dimensão, papel ou ambiguidade.
- **Faixas.** São dados (`plausibility.RULES`) indexados por material e elemento, e evoluem acrescentando linhas. **São heurísticas e não normas.**
- **Rejeitado.** Um limite novo de dígitos ou magnitude: seria uma quebra de contrato e não garantia exatidão. A exatidão passa a ser detetada (`numerical_exactness`).
- **Risco.** Um cliente que confirma sempre anula a pergunta no texto livre.

### D-A5 — Cabeçalho de IP só com um valor e só de proxy confiável

Detalhes em [CLOUDFLARE_CLIENT_IP.md](CLOUDFLARE_CLIENT_IP.md).

### D-A6 — Papel por palavra-chave anterior só com adjacência

Foi encontrado pelo `phase2_test`. Uma palavra-chave separada por outras palavras não atribui o papel; nesse caso a grandeza fica sem papel e aplicam-se as regras conservadoras.

## Etapa B

### D-B1 — Isolar por classes de admissão no processo existente, não por novos serviços

- **Decisão.** Cada classe tem o seu `Scheduler` no Guardian: `compute` e `inference`. O gateway tem uma lane de cálculo. O worker tem um lock por classe (`cpu`/`gpu`). Os orçamentos de tarefas são por classe.
- **Porquê.** Há quatro pontos de serialização (CONCURRENCY_ARCHITECTURE §1) e todos são **filas**, não falta de CPU. Separar as filas resolve o F04 sem acrescentar processos, rede ou estado distribuído.
- **Rejeitado: aumentar `MAX_ACTIVE` ou o `Semaphore(1)`.** Isso deixaria entrar mais inferência na mesma GPU sem medição. O pedido proíbe-o expressamente.
- **Rejeitado: um microserviço de cálculo.** Daria isolamento de execução, mas a sobreposição medida mostra que o teto (~350–440/s) é suficiente para o volume atual. O contrato para motores pesados resolve o resto (WORKLOAD_ISOLATION §3).

### D-B2 — Classe por lista explícita; o desconhecido vai para a classe conservadora

Uma rota só é `compute` depois de o handler ser lido. A classificação nunca vem de um cabeçalho do cliente. Os leases são recusados fora da classe `inference`.

### D-B3 — Concorrência CPU do worker mantém-se em 1

Há operações em processo com segurança entre threads não verificada (`science.eval`, `research.search`, `memory`) e a RSS dos processos filhos não foi medida. Ganha-se o isolamento entre classes sem arriscar a memória.

### D-B4 — Contrato de recursos sem ligação ao caminho de pedidos

O contrato multi-GPU é dados, validação e encaminhamento, reportado no estado. Só será ligado ao caminho de inferência com um segundo backend real e medições (COMPUTE_EXPANSION_PLAN §3). Assim não se introduz complexidade distribuída sem necessidade demonstrada.

### D-B5 — Disjuntor diferido

Medido com o modelo pendurado:
- os cálculos não são afetados;
- a inferência em fila falha em 20–30 s;
- o pedido em serviço termina em ≤ ~95 s.

Nada fica pendente indefinidamente. Um disjuntor só reduziria o tempo até falhar da inferência seguinte e precisa de um sinal de saúde por backend: entra com o D-B4.

### D-B6 — `/ready` mantém o significado e acrescenta `capabilities`

`status`/`core` continuam a significar «Core e servidor de modelos saudáveis» (503 quando o modelo está em baixo). `capabilities.calculations` e `capabilities.inference` são aditivos. Mudar o código de estado seria uma quebra de contrato para quem já monitoriza `/ready`.

## Alterações de arquitetura (Etapa A)

Fluxo de um pedido:
1. Guard: chave → limitador de falhas.
2. `authz.Policy`.
3. Rota.
4. Orquestrador: `require_chain` antes de executar e `pick_model` por passo.
5. Concreto:
   1. `resolve_concrete` (determinístico);
   2. LLM com o esquema novo;
   3. `llm_agrees`;
   4. Core `compute` com cadeias Decimal.

Os motores do Core, o gateway legado, o Supervisor e o Dashboard não foram alterados. A única linha fora do Unified é `server/admin_api.py:144` (texto de integração sem `aurora-vision`).

A flag `deterministic` de uma execução descreve só o passo que produziu a resposta final: `deterministic`, `result` e `parsed` são limpos antes de cada passo (D-A3).
