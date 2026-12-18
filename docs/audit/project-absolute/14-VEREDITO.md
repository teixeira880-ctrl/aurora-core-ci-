# Veredito final

**A Aurora está bem construída?** Sim, *como protótipo sério de nó único*, com disciplina de segurança acima da média e honestidade explícita sobre os seus limites (os motores declaram que não medem; o Guardian declara `factual_verification: false`). **Não** está construída, ainda, como plataforma multiempresa nem como motor de orçamentação comercial.

| Pergunta | Resposta (com evidência) |
|---|---|
| **O que funciona** | Smoke em Linux; autenticação administrativa 43/43; revogação 9/9; isolamento de ficheiros; allowlist do Core; cálculo Decimal exato; motores IFC/DWG compilados e executados; laboratório 100/101; 0 CVE. Ver S01–S12 |
| **O que não funciona** | Bloqueio global por falhas de autenticação (F01); ancoragem que aceita erros de unidade (F02); contorno de âmbito e modelo (F03); cálculo bloqueado pelo chat (F04); uma inferência de cada vez (F05); medição BIM/CAD inexistente (F09, F10) |
| **Não provado** | Qualidade e velocidade de inferência real, túnel e instalação Windows/Acer (N/V); todos os benchmarks históricos (HIST) |
| **Problemas mais graves** | F01 (DoS confirmado em loopback, exposto à Internet se o túnel estiver ativo) e F02 (orçamentos ×10 ou ÷100 rotulados como determinísticos) |
| **Preservar** | Guard/keystore, autenticação administrativa, worker isolado, motores .NET, Guardian como política de justiça, padrão "LLM interpreta, motor calcula", compatibilidade OpenAI/Anthropic |
| **Melhorar** | Unidades tipadas e limites; lanes separadas; servidor com batching; Postgres/Redis; organização/produto; segredos em Linux; CI; consolidação do laboratório |
| **Reconstrução integral?** | **Não.** A evolução incremental ([03](03-ARQUITETURA-FUTURA.md)) chega lá sem deitar fora componentes funcionais |
| **Como investir os 50 k€** | 10 k€ em correção, medição, validação e segurança; 17 k€ em produção inicial alugada; 23 k€ em reserva condicionada a dados ([09](09-INVESTIMENTO-50K.md)). **Não comprar GPU antes do B3** |
| **Verdadeiro potencial** | Uma camada de IA *verificável* para PME portuguesas: modelos pequenos e baratos para interpretar, motores determinísticos com proveniência para calcular, API comercial para casos difíceis. O diferencial para o ConstruPilot é **nunca inventar uma medida**, e o desenho atual já aponta nessa direção |
| **O que falta para produção comercial** | P0 completo; P1-1 a P1-9; B1/B2 aprovados; pentest; documentação jurídica (RGPD, DPA, licenças); operação reprodutível em Linux com backups testados; observabilidade por organização |

## Classificação dos componentes

| Componente | Classificação | Base |
|---|---|---|
| Gateway Unified | **Funcional, com defeito crítico** (F01, F03) | EXEC + SIM |
| Core | **Funcional, débito 1** (F05, F06, F16) | EXEC + COD |
| Orquestrador | **Funcional, inseguro para medições** (F02, F07, F08) | EXEC + SIM |
| Worker | **Funcional** (F15, F18 menores) | EXEC + COD |
| Supervisor | **50/52 em Linux com stubs; Windows N/V; sem backend de segredos em Linux** (F11) | EXEC com stubs + COD |
| Motores IFC/DWG | **Inventário funcional; medição inexistente** (F10) | EXEC |
| Motor de cálculo | **Correto mas mínimo** (F09) | EXEC |
| Dashboard | **Não validado** (só leitura) | COD |
| Laboratório | **Experimental, testado, duplicado** (F17, F26) | EXEC + AGT |
| Inferência / modelos | **Não verificado** | N/V |

**Resumo numa frase.** Uma boa fundação com dois defeitos P0 corrigíveis em dias e uma lacuna de plataforma (estado partilhado, multiempresa, débito, motor de medição) que se fecha em meses, não em anos, desde que o investimento siga as medições e não as anteceda.
