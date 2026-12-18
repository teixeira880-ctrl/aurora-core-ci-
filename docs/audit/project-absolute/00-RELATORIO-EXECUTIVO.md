# Relatório executivo: auditoria Project Absolute

**Base:** `ac6ce63` · **Ramo:** `audit/project-absolute` · **Data:** 2026-12-03 · **Ambiente:** contentor Linux sem GPU, sem Ollama e sem túnel.

Os identificadores F/S remetem para [`FINDINGS.md`](FINDINGS.md). As classes de evidência são EXEC, SIM, COD, AGT, HIST e N/V.

## Resposta curta

A Aurora é uma **base bem desenhada e honesta sobre os seus limites**, mas ainda não é uma plataforma. O núcleo de segurança e de controlo funciona e foi reproduzido em Linux:

- autenticação administrativa 43/43;
- revogação 9/9;
- isolamento de ficheiros;
- allowlist Gateway→Core;
- cálculo exato em Decimal;
- motores IFC/DWG que declaram não medir.

O padrão "o LLM interpreta, o motor calcula, na dúvida abstém-se" é o certo para o ConstruPilot (S09).

A distância até à produção comercial é grande e tem três origens:

1. **Uma vulnerabilidade de negação de serviço** confirmada em loopback (F01, P0, EXEC). Fica explorável pela Internet **se** o túnel estiver ativo; o túnel não foi verificado aqui (N/V).
2. **A ancoragem de números aceita erros de unidade** e devolve-os com o rótulo `deterministic`. Por exemplo, 18 mm resulta em 43,2 m³ em vez de 4,32 m³: a falha da função é EXEC, o caso de ponta a ponta é SIM (F02, P0). Para um produto de orçamentação, isto é o defeito mais grave.
3. **A arquitetura é de nó único, com uma inferência de cada vez**, sem modelo multiempresa (F05, F12, F21). A visão "motor central para 10 produtos" exige uma camada de plataforma que ainda não existe.

**Não é necessária uma reconstrução integral.** Gateway, autenticação, keystore, worker isolado, motores .NET e Guardian são preserváveis. É preciso substituir o estado em ficheiro e em memória, separar o caminho determinístico do caminho de inferência e construir o motor de medição, que hoje não existe.

## O que funciona (executado aqui)

| Área | Resultado | Ref. |
|---|---|---|
| Ensaio de clone (4 serviços) | OK em Linux | S01 |
| Autenticação administrativa, CSRF, Origin e cookies | 43/43 | S02 |
| Revogação com tombstones | 9/9 | S03 |
| Isolamento de ficheiros entre chaves | outra chave → 404 | S04 |
| Cálculo de betão em Decimal | 6/6 vetores válidos exatos; 10 inválidos rejeitados (400); 1 implausível (5000 cm) aceite | S05 |
| SSE / compatibilidade OpenAI e Anthropic | 12/12 | S12 |
| Laboratório | 100/101 (a falha só ocorre em Windows) | S11 |
| Motores IFC/DWG (.NET 10) | compilam com 0 avisos; 9/9 IFC; DWG sintético | F10, S07 |
| Dependências | 0 CVE (pip-audit, NuGet); licenças permissivas | S10 |

## O que não funciona ou não está provado

| Problema | Prioridade | Classe |
|---|---|---|
| Bloqueio global após 30 falhas de autenticação: qualquer cliente anónimo derruba todos os clientes | P0 | EXEC (loopback); exposição via túnel N/V |
| Erro de unidade aceite como `deterministic`: ×10 com 18 mm (função EXEC, ponta a ponta SIM); ÷100 com "0,18 m" (só função, EXEC) | P0 | EXEC + SIM |
| Âmbito e modelo da chave contornados por `/v1/aurora/run` | P1 | SIM |
| Cálculo de 10 ms passa a 29 s atrás de chats lentos; 503 com 32 pedidos | P1 | EXEC + SIM |
| Uma inferência de cada vez em toda a plataforma | P1 | COD |
| Motor de cálculo com uma única fórmula; sem medição BIM/CAD | P1 | EXEC |
| Sem multiempresa, sem quotas por produto, sem estado partilhado | P1 | COD |
| Sem backend de segredos em Linux | P1 | COD |
| Qualidade de inferência real e túnel | — | **N/V** (sem GPU nem Ollama) |
| 17 dos 22 harnesses não portáveis; sem CI | P2 | EXEC |

## Investimento de 50 000 € (resumo; ver [09](09-INVESTIMENTO-50K.md))

**Não comprar hardware já.** O gargalo atual é de software (F01–F05, F12), não de GPU: com `Semaphore(1)`, uma GPU maior não aumenta o número de utilizadores servidos.

| Fase | Montante | Destino |
|---|---|---|
| 1. Meses 0–3 | 10 k€ | Correção P0/P1, benchmarks B3/B4 em GPU alugada à hora (1,5 k€), validação B1/B2, pentest limitado |
| 2. Meses 3–12 | 17 k€ | Servidor GPU dedicado mensal, Postgres/Redis, API externa com teto, apoio jurídico |
| 3. Reserva | 23 k€ | Compra de uma estação com RTX PRO 6000 96 GB só se as medições o justificarem; senão, mais 12 meses de aluguer; 5 k€ de contingência |

## Próximos passos (P0)

1. Corrigir F01: procurar a chave antes de contar falhas e contar falhas por hash da chave apresentada e por `CF-Connecting-IP`, aceite só de cloudflared local (o IP de origem é sempre 127.0.0.1).
2. Corrigir F02: o parse tem de devolver a unidade lida no texto, convertida e verificada pelo motor. A espessura tem de ter limites de plausibilidade. Na dúvida, a resposta é abstenção.
3. Corrigir F03 (P1, barato, fazer já): o orquestrador passa a respeitar os `models` e os `scopes` da chave.
4. Executar o benchmark real (ver [05](05-BENCHMARKS.md)) antes de qualquer decisão de hardware.

## Limitações desta auditoria

- Sem GPU, sem Ollama e sem túnel: **não foi executada nenhuma inferência real**.
- O Windows/Acer, o monorepo empresarial e o lado consumidor do ConstruPilot não foram auditados.
- A cobertura de leitura está em [01](01-AUDITORIA-CODIGO.md#cobertura).
- Os preços têm fonte e data. Tudo o que não tem fonte é estimativa.
