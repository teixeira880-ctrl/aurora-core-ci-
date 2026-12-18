# Learning Lab — arquitetura

Estado: **desenho**. Regra do pedido: o laboratório é isolado e **nada é promovido automaticamente para produção**.

## 1. Estado atual

- **Canal de desenvolvimento.** `aurora_unified/aua_defs.py:19-21` define `AUA_CHANNEL` (`stable` ou `development`). Um processo de desenvolvimento nunca toca nos dados de outra árvore (chaves, ficheiros, ledger). `aurora_unified/lane.py` faz o canal de desenvolvimento ceder ao tráfego de produção.
- **Experiências.** `experimental/rc575/` tem experiências, benchmarks e um registo de riscos próprios.
- **Dependências** (separadas em 2026-12-04, ver `phase2/DEPENDENCIES.md`). `requirements/workers.txt` tem só o que os workers de produção importam (`pypdfium2`). `requirements/lab.txt` tem o experimental: `wasmtime`, usado apenas pelo sandbox experimental, que está desativado por política; `playwright`; `reportlab`; `opencv-contrib-python`. A `opencv-contrib-python` está em `LEGAL_REVIEW_REQUIRED`: a wheel inclui FFmpeg, e Qt5 nas variantes Linux não-headless.

## 2. Proposta

| Elemento | Regra |
|---|---|
| Ambiente | venv e diretório de dados próprios. Sem chaves de produção. Rede de saída limitada a registos de pacotes e a `huggingface.co` só para metadados e pesos aprovados para teste |
| Admissão de uma tecnologia | licença no catálogo diferente de `BLOCKED`/`RESEARCH_ONLY`; revisão de segurança (`SECURITY_MODEL.md` §2); SBOM gerado no próprio laboratório |
| Dados | só conjuntos de teste sintéticos ou documentos com autorização escrita. Nenhum dado de cliente |
| Resultados | gravados num registo de benchmarks com `catalog_id`, versão/digest, hardware, comando e data |
| Promoção | `CANDIDATE` → `EXPERIMENTAL` → `VALIDATED` só com evidência no registo. `APPROVED` exige decisão humana escrita. `PRODUCTION` exige aprovação documental da licença (`--require-approval`) e o Gate da etapa |
| Fine-tuning | só sobre pesos cuja licença permita derivados (`checks.fine_tuning = ok`). O modelo derivado é uma entrada nova do catálogo com `base_model` |

**Separação implementada** (2026-12-04): `requirements/workers.txt` (comercial) e `requirements/lab.txt` (experimental). O `requirements-lab.txt` ficou como atalho de compatibilidade. O gate de CI corre os grupos core e workers como bloqueantes, e o lab só como informativo.

## 3. Invariantes (testes futuros)

1. Nenhum código do laboratório é importado por `server/`, `gateway/` ou `aurora_unified/` (teste de importação).
2. Um processo com `AUA_CHANNEL=development` recusa arrancar com o diretório de dados do canal estável (já parcialmente coberto em `aua_defs.py:21`).
3. A passagem de estado de integração no catálogo acima de `CANDIDATE` exige `integration.evidence` (já imposto por `catalog_tool.py check`).

## 4. Decisões do proprietário

- ~~Aprovar a separação de `requirements-lab.txt`~~: autorizada e feita na fase II.
- Definir onde corre o laboratório: no Acer, no canal `development`, ou noutra máquina. Correr no Acer exige autorização própria.
