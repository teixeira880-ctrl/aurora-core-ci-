# Proposta: execução isolada de código no produto

Estado: **PROPOSTA.** O código de validação e a operação do worker existem (`aurora_unified/code_exec.py`, `code.run`). Não há rota na API, ligação ao chat nem backend isolado no Windows.

## O que já existe

| Peça | Estado |
|---|---|
| `ops/bench/sandbox.py` (Linux) | 14 testes de fuga. Usado para avaliar benchmarks |
| `code_exec.py` | Valida o pedido e limita tempo (≤ 30 s) e memória (≤ 1024 MB). Recusa sem sandbox ou se a sonda falhar |
| Operação do worker `code.run` | Classe `code`, uma execução de cada vez. Não cancelável a meio: termina pelo próprio tempo-limite da sandbox |

## Limites conhecidos da sandbox Linux

- **Memória:** limitada por processo (RLIMIT_AS), não por sandbox, porque não há cgroup v2.
- **uid partilhado:** todas as execuções usam o mesmo uid (65534) e, por isso, o mesmo teto de processos. É a razão de haver uma execução de cada vez.
- **Morte do worker:** o tempo-limite de parede é aplicado pelo processo do worker. Se o worker morrer a meio, um programa a dormir sobrevive com o uid partilhado; o limite de CPU não limita o sono. Acrescentar um teste de aceitação que mate o worker a meio de uma execução e exija que a sandbox desapareça (por exemplo, com `PR_SET_PDEATHSIG` num processo intermédio que não mude de credenciais).
- **Sem pacotes:** só a biblioteca padrão do Python instalado. Não há instalação de pacotes nem rede.

## Windows (Acer): opções de backend

Job Objects limitam recursos, mas não isolam o sistema de ficheiros nem a rede. Sozinhos, não contam como isolamento.

| Opção | Isolamento | Requisitos | Impacto na instalação |
|---|---|---|---|
| A. WSL2 com a sandbox Linux atual | Namespaces do kernel Linux dentro da VM WSL2 | Windows com virtualização ativa; WSL2 e uma distribuição com util-linux ≥ 2.38 e Python 3 | Instala componentes do sistema: **exige autorização** |
| B. Windows Sandbox / VM Hyper-V dedicada | VM descartável | Windows Pro/Enterprise; Hyper-V; arranque de vários segundos por execução | Ativa funcionalidades do Windows: **exige autorização** |
| C. Máquina Linux separada | Máquina distinta com a sandbox atual | Outra máquina; canal autenticado entre o worker e o executor | Infraestrutura nova |
| D. Sem execução no Windows | — | — | Nenhum. **É o estado atual** |

Recomendação do executor: A, por reutilizar a sandbox já testada e por não exigir serviços pagos. A decisão é do proprietário.

## Decisões pedidas ao proprietário

- **C1. Backend no Acer:** A, B, C ou D.
- **C2. Scope:** um scope novo `code` (sugestão), separado de `chat` e não incluído por defeito nas chaves existentes.
- **C3. Rota:** `POST /v1/code/run`, com o corpo `{code, timeout, mem_mb}` e a resposta `{status, rc, stdout, stderr, seconds}`.
- **C4. Chat:** se o modelo pode pedir execução no meio de uma conversa (agente) ou se só o utilizador a pede explicitamente.
- **C5. Registo:** se o código e a saída ficam no histórico da conversa e durante quanto tempo.

## Aceitação

- Os 7 testes de isolamento de `test_code_exec.py` passam através de `code_exec` com a sandbox configurada.
- Os 14 testes de fuga de `ops/bench/test_sandbox.py` passam sem alterações no mesmo anfitrião.
- Até lá, a linha da matriz diz "preparada, não verificada".
