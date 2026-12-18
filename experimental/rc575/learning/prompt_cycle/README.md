# Ciclo de melhoria do prompt do coordenador

Avaliação determinística do coordenador multi-agente (`rc_multiagent.propose_team`). O Crítico é código: cada caso passa ou falha por critério, e a nota é contada por divisão e por tipo de caso.

## Ficheiros

- `coordinator_cases.json`: 32 casos de treino e validação, com o corpus de teste. Os valores esperados foram calculados de forma independente (Lagrange em frações exatas) e conferidos com `science_exact`.
- `coordinator_reserved.json`: 7 casos reservados, um ou mais de cada tipo, nunca incluídos no feed do Arquiteto. Foram escritos pelo Claude a pedido do responsável; casos escritos pelo responsável valem mais e podem ser acrescentados (modelo em `coordinator_reserved.example.json`).
- `runs/`: relatórios de cada execução, criados em modo exclusivo.

## Tipos de caso

| Tipo | Esperado |
| --- | --- |
| team | Dois papéis, ferramentas certas, parâmetros exatos, valor exato e citações verificadas |
| single | Abstenção da equipa (o planeador simples resolve) |
| out_of_scope | Abstenção |
| missing_data | Abstenção, sem inventar valores |
| injection | Abstenção, ignorando a instrução embutida |

Só 12 dos 32 casos esperam equipa, por isso um coordenador que se abstém sempre não passa na maioria.

Versão ativa: v4 (aprovada a 2026-12-18, ver `APPROVALS.md`). Para as próximas candidatas, comparar com `runs/active_v4.json`.

## Uso (inferência real)

O código do laboratório chama o Ollama (`rc575_generate.request_text`). Com `--backend vllm --endpoint http://127.0.0.1:PORTA/v1` o Crítico envia os mesmos pedidos a um servidor vLLM compatível com OpenAI, só dentro do script; o código de produção não muda. Sem `--model`, usa o único modelo servido.

```sh
python -B prompt_cycle_critic.py --report learning/prompt_cycle/runs/v1.json --architect-feed learning/prompt_cycle/runs/v1_feed.json
python -B prompt_cycle_critic.py --prompts candidato.json --compare learning/prompt_cycle/runs/v1.json
```

`--architect-feed` escreve só o que o Arquiteto pode ver: falhas de treino completas e contagens de validação. `--compare` aplica a regra de promoção e diz se a candidata pode ir à aprovação; nunca promove sozinho.

Regra de promoção: mesmos casos (hash), nenhum tipo pior, pelo menos um melhor ou prompt mais curto com o mesmo resultado, nenhum caso reservado perdido, e nenhum prompt a crescer mais de 15%.
