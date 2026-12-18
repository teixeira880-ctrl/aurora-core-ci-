# Encaminhamento inteligente

Estado: **desenho**.

Princípio do pedido: *o LLM não faz o que um motor determinístico faz melhor.*

## 1. Estado atual

O encaminhamento tem hoje duas camadas.

**Plano por tipo de ficheiro e intenção** (`aurora_unified/orchestrator.py`):

- `kind_of()` (linha 82) identifica o ficheiro pelos bytes mágicos e pela extensão.
- `intent()` (linha 92) usa expressões regulares para detetar betão/volume e derivadas/integrais.
- `plan()` (linha 99) produz a cadeia de passos: documento → extração → cálculo; imagem; tabela; plantas.
- Os motores determinísticos calculam e o LLM só faz a interpretação (`extract`).
- `grounded()` (linha 29) rejeita valores que não estão na fonte.

**Escolha de backend** (contrato de computação, commit `185b779`, `server/compute_resources.py:110` `route()`, pendente do Gate B):

- escolhe um backend disponível que sirva o modelo **e** a tarefa e que tenha capacidade livre;
- sem backend, devolve `None` e o chamador responde 503;
- não há fallback silencioso para outro modelo.

## 2. Proposta: três decisões, por esta ordem

1. **Motor ou modelo?** Uma tabela de regras versionada substitui as regex soltas de `intent()`. Cada regra tem:
   - padrão;
   - capacidade;
   - motor determinístico;
   - condições numéricas.
   Se existe um motor determinístico para a capacidade, o LLM limita-se a extrair parâmetros, e cada parâmetro passa por `grounded()`.
2. **Que modelo?** Por capacidade, uma lista ordenada de aliases do Model Registry, filtrada por:
   - licença (só `APPROVED`/`CONDITIONAL` com documento);
   - tarefa;
   - contexto exigido;
   - idioma.
   Os pesos da ordenação vêm de benchmarks registados, nunca de memória.
3. **Onde?** `route()` do contrato de computação, inalterado.

**Abstenção:** quando nenhuma combinação satisfaz as restrições, a resposta é uma abstenção explícita (já é o comportamento do orquestrador para valores não fundamentados), nunca um modelo diferente sem aviso.

### Ordem de preferência por domínio (proposta, a validar com benchmarks)

| Pedido | 1.º | 2.º | LLM |
|---|---|---|---|
| Volumes, áreas, tabelas | motor Decimal / racional (já existe) | — | só extrai parâmetros |
| Unidades | Pint (`pypi-pint`, candidato) | — | não |
| Otimização | HiGHS / OR-Tools (candidatos) | — | formula, não resolve |
| Leitura de PDF | PDFium (já existe) | OCR (Tesseract; candidatos PaddleOCR, docTR) | só para documentos complexos (candidatos VLM-OCR) |
| IFC/DWG | GeometryGymIFC / ACadSharp (já existem) | IfcOpenShell (LGPL, revisão) | nunca mede |
| Pesquisa | lexical (já existe) | embeddings + reranker (candidatos) | resume com citações verificadas |

## 3. Invariantes (testes futuros)

1. Para cada capacidade com `deterministic=true`, um teste confirma que o valor devolvido vem do motor e não do texto do LLM.
2. Um alias fora de licença nunca é escolhido, mesmo que seja o único disponível; o resultado é 503 ou uma abstenção.
3. As regras de intenção têm testes positivos e negativos em português e inglês.

## 4. Não validado

- Nenhuma ordenação de modelos foi medida.
- A tabela acima é uma proposta.
