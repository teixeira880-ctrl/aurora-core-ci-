# Plano de benchmarks

Estado: **preparado, não executado**. Nesta fase só se autoriza preparação. A execução exige:

- a decisão do Gate B;
- autorização para usar o Acer ou outra máquina;
- licença do candidato diferente de `BLOCKED`/`RESEARCH_ONLY`.

## 1. Benchmarks que já existem no repositório

- `aurora_unified/bench/` e `aurora_unified/BENCH_AURORA_UNIFIED.ps1` (Unified);
- `experimental/rc575/AURORA_BENCHMARKS.json` e os `benchmark_*.py` do laboratório.

Os novos benchmarks reutilizam o mesmo formato de registo, mais `catalog_id` e digest.

## 2. Conjuntos de teste (a construir; sem dados de clientes)

| Domínio | Conjunto | Métrica principal | Verdade de referência |
|---|---|---|---|
| OCR PT | páginas sintéticas geradas com reportlab (já em `requirements-lab.txt`) em português, com tabelas e unidades, depois rasterizadas e degradadas | CER, WER; exatidão de números | texto gerador |
| Documentos | PDFs sintéticos com mapas de quantidades | F1 por célula de tabela | tabela geradora |
| Geometria IFC | ficheiros IFC públicos de exemplo, com licença verificada antes do uso | contagem e áreas face a valores calculados à mão | cálculo independente |
| Pesquisa | perguntas sobre os documentos sintéticos | recall@k, nDCG@10, citações verificadas | passagens marcadas |
| Cálculo | casos de `calculations.*` | igualdade exata | motor Decimal |
| LLM | extração fundamentada (o caminho de `orchestrator.py`) | % de valores fundamentados; abstenções corretas | fonte |

## 3. Medições de sistema (para `HARDWARE_REQUIREMENTS.md`)

Por modelo, quantização e dispositivo:

- pico de VRAM (pela ferramenta do fornecedor da GPU);
- RAM;
- tokens/s;
- latência p50/p95;
- tempo de carga;
- contexto testado.

**Regras:**

- três execuções no mínimo;
- registar a versão do motor e do controlador.

## 4. Regras de honestidade

- Um resultado só entra no catálogo (`integration.evidence`) com o comando, os dados e o registo bruto.
- Os resultados publicados por fornecedores entram com o grau `vendor_stated` e nunca substituem medições.
- Nenhum resultado é extrapolado de um modelo ou quantização para outro.
