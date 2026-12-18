# Aurora Omega — fase 1 (investigação, inventário, avaliação, desenho)

Ramo `claude/zealous-hawking-hiq6uw`. Não altera `main` nem código de produção. Nenhum modelo foi descarregado ou instalado, nenhum código externo foi executado e não houve custos.

## Regra que prevalece

Gate de licença comercial. Nenhuma tecnologia entra em produção sem aprovação documental da licença. Em caso de dúvida jurídica, a integração comercial fica bloqueada. A classificação deste ramo é uma **triagem técnica, não parecer jurídico**.

## Entregáveis

| Documento | Conteúdo |
|---|---|
| `TECHNOLOGY_CATALOG.md` | gerado; inclui a cobertura dos 45 domínios |
| `LICENSE_REGISTER.md` | gerado; estados de licença e condições |
| `catalog/technologies.json` | catálogo legível por máquina (fonte de verdade) |
| `MODEL_REGISTRY_ARCHITECTURE.md` | — |
| `CAPABILITY_REGISTRY_ARCHITECTURE.md` | — |
| `INTELLIGENT_ROUTING.md` | — |
| `COMPUTE_ARCHITECTURE.md` | — |
| `LEARNING_LAB.md` | — |
| `HARDWARE_REQUIREMENTS.md` | — |
| `CONSTRUPILOT_PRIORITIES.md` | — |
| `BENCHMARK_PLAN.md` | — |
| `SECURITY_MODEL.md` | — |
| `INTEGRATION_ROADMAP.md` | — |
| `ADVISOR_REVIEW.md` | — |
| `sbom/*.cdx.json` | SBOM CycloneDX |
| `licenses/` | textos, sha256 e proveniência |
| `.github/workflows/license-gate.yml` | gate no CI |
| `tools/` | ferramentas, todas só com biblioteca padrão |
| `tools/build/` | geradores com as regras de classificação |

## Números (2026-12-04)

**Entradas:** 245.

| Por nível | N.º |
|---|---|
| 0 (instalação atual) | 49 |
| 1 | 90 |
| 2 | 88 |
| 3 | 18 |

| Por tipo | N.º |
|---|---|
| modelos | 127 |
| bibliotecas | 92 |
| aplicações | 22 |
| outros | 4 |

| Estado de licença | N.º |
|---|---|
| `COMMERCIAL_APPROVED` | 20 |
| `COMMERCIAL_CONDITIONAL` | 161 |
| `LEGAL_REVIEW_REQUIRED` | 47 |
| `BLOCKED` | 16 |
| `RESEARCH_ONLY` | 1 |

**Aprovações documentais registadas:** 0.

Na fase II, os 49 componentes de nível 0 foram revistos um a um (campo `review`). O estado `COMMERCIAL_APPROVED` passou a exigir licença permissiva, texto da licença incluído em todos os alvos revistos e nenhum código nativo incluído por rever. Vários pré-aprovados automáticos passaram a `COMMERCIAL_CONDITIONAL`, e os números acima refletem essa revisão. Pormenor em `phase2/DEPENDENCIES.md` e `evidence/wheel_review_2026-12-04.json`.

Integração: nenhuma tecnologia nova passa de `CANDIDATE`.

**Grau da evidência de licença** (por componente):

| Componente | Grau | N.º |
|---|---|---|
| Código | texto incluído no pacote instalado | 29 |
| Código | texto obtido da fonte oficial | 32 |
| Código | metadados do registo | 55 |
| Código | não verificado (sobretudo código de modelos) | 120 |
| Pesos | texto obtido | 43 |
| Pesos | metadados da ficha do modelo | 81 |
| Pesos | não verificado | 3 |
| Dados de treino | não avaliados | 127 |

**Textos guardados:** 111 de fontes oficiais e 88 incluídos em wheels Python, todos com sha256.

## Limites conhecidos desta fase

- O SBOM foi gerado em Linux com Python 3.13. A produção é Windows com Python 3.12, por isso as wheels podem diferir.
- O workflow `license-gate.yml` **nunca correu** (só corre em `workflow_dispatch` ou em PR para `main`). Hoje a aprovação documental é **um aviso, não uma falha**; `--require-approval` fica por ativar no passo 1 do roteiro.
- Repositórios com acesso condicionado (gated: sam3, dinov3, vggt-commercial, llama4, flux.2-dev) e a página Gemma 4 (redireciona para um domínio não autorizado neste ambiente) não foram lidos. Estão em revisão ou bloqueados.
- **Ascendência dos modelos:** traçada onde a ficha do modelo declara um modelo-base (primeiro nível; segundo nível onde mudou o resultado). Fez-se também um varrimento das fichas à procura de famílias com licença restritiva (`evidence/card_sweep_2026-12-04.json`). Modelos que não declaram base podem ter ascendência não detetada.
- **Hardware:** a contagem de parâmetros do registo não é VRAM.
- "Project Mastery", "Construction Intelligence" e "Omega" não aparecem em `main`; este ramo não interage com eles.

## Checkpoints

| Commit | Conteúdo |
|---|---|
| `0ee6a95` | registo de licenças da instalação atual, SBOM, gate |
| `f3a8ce5` | triagem de 118 modelos e 78 bibliotecas candidatas |
| `d6bee02` | modelos-base, regra MaaS, domínios, campos em falta |
| `46ba649` | documentos de arquitetura, componente do PaddleOCR-VL |
| último commit do ramo | revisão final do Advisor: bases do nível 0, varrimento de fichas, correções |
