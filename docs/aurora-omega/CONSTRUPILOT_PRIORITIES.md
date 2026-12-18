# Prioridades ConstruPilot

Estado: **proposta do executor**, para decisão do proprietário. As classificações abaixo são juízo qualitativo, **não medições**. Nenhuma tecnologia foi testada.

## Critérios (do pedido, por esta ordem)

1. Valor imediato para a ConstruPilot.
2. Diferenciação.
3. Facilidade de integração.
4. Custo operacional.
5. Maturidade.
6. Segurança.
7. Licenciamento.
8. Escalabilidade.

**Filtro prévio:** só entram tecnologias com licença `COMMERCIAL_CONDITIONAL` no catálogo. As que estão em `LEGAL_REVIEW_REQUIRED` aparecem à parte, quando o valor justifica a revisão.

**Atenção: o filtro considera só a licença dos pesos.** Para todos os modelos, a licença do **código** de inferência ainda está "not assessed" e tem de ser lida antes de qualquer teste.

Além disso, vários modelos da lista exigem código remoto (`auto_map`; ver `SECURITY_MODEL.md`): `paddleocr-vl-1.8`, `deepseek-ocr`, `deepseek-ocr-2`, `dots.ocr` e `florence-2-large`.

## Prioridade 1: documentos, geometria, cálculo determinístico, conhecimento

| # | Necessidade ConstruPilot | Já existe | Candidatos (licença condicional) | Porquê primeiro |
|---|---|---|---|---|
| 1 | Ler cadernos de encargos, medições, PDFs digitalizados | PDFium + Tesseract **só inglês** (`registry.py`, `ocr`) | `pypi-paddleocr`/`pp-ocrv5_server_rec`, `pypi-python-doctr`, `pypi-docling` + `docling-layout-heron`; VLM-OCR: `paddleocr-vl-1.8`, `granite-docling-258m`, `glm-ocr`, `lightonocr-3-1b`, `mineru2.5-pro-2605-1.2b` (os pesos são Apache-2.0, mas o pacote `pypi-mineru` que normalmente os executa está em revisão jurídica) | o OCR em português não existe hoje; é o maior défice funcional visível |
| 2 | Unidades e verificação dimensional | Decimal/racional | `pypi-pint` | pequeno, determinístico, sem GPU |
| 3 | Geometria 2D/3D a partir de IFC/DWG | inventários GeometryGymIFC/ACadSharp (`EXPERIMENTAL`) | `pypi-shapely`, `pypi-trimesh`, `pypi-manifold3d`, `pypi-ezdxf`; IFC completo: `pypi-ifcopenshell` (**revisão LGPL**) | é o passo que falta para `plans.interpretation` (hoje `UNAVAILABLE`) |
| 4 | Pesquisa semântica em documentos do projeto | pesquisa lexical, bge-m3 | `qwen3-embedding-0.6b`, `qwen3-reranker-0.6b`, `bge-reranker-v2-m3`, `pgvector`/`qdrant` | melhora a `evidence.search` sem mudar o contrato de citações verificadas |
| 5 | Otimização (planeamento, cortes, quantidades) | — | `pypi-highspy`, `pypi-ortools` | determinístico; o LLM só formula |
| 6 | Visão em fotografias de obra | qwen3-vl-4b | `sam2.1-hiera-large`, `grounding-dino-base`, `florence-2-large` | segmentação/deteção com licença condicional |

## Prioridade 2

- Reconstrução 3D e profundidade: `map-anything-apache-v1`, `moge-3-vitl`, `da3metric-large`. As alternativas populares estão bloqueadas (VGGT-1B, DA3-GIANT) ou em revisão jurídica (DUSt3R/MASt3R, que não declaram licença).
- LLM maior para raciocínio. Candidatos `qwen3.8-27b`, `gpt-oss-20b` e `granite-4.2-8b` (pendente de VRAM medida).
- Simulação: EnergyPlus (condição de nome) e as alternativas GPL em revisão (OpenFOAM, CalculiX, Gmsh).

## Prioridade 3

Geração de imagem, vídeo e 3D, voz, e robótica. Ficam em `DISCOVERY`.

## Em revisão jurídica, com valor alto para a ConstruPilot

| Tecnologia | Porquê vale a revisão |
|---|---|
| IfcOpenShell (LGPL-3.0+) | juízo do executor, não medido: a cobertura IFC parece mais ampla do que a do GeometryGymIFC (MIT) |
| Open CASCADE (LGPL-2.1 + exceção) | juízo do executor: núcleo B-rep usado por vários CAD abertos, incluindo o FreeCAD |
| MinerU (Apache + limiares) | o limiar de 100M MAU ou US$20M/mês está longe, mas a obrigação de atribuição em serviço online (secção 2 do texto obtido) aplica-se a qualquer serviço a terceiros; o incumprimento faz cessar a licença (secção 3) |

## Bloqueadas com valor e respetiva alternativa

| Bloqueada | Motivo | Alternativa no catálogo |
|---|---|---|
| HunyuanOCR | licença exclui a UE | `paddleocr-vl-1.8` |
| VGGT-1B / map-anything-v1 | CC-BY-NC | `map-anything-apache-v1` |
| Mistral Large 4 | cláusula MaaS | `mistral-small-3.2-24b-instruct-2506` |
| ERNIE-5.5-Flash-Preview | base exclui a UE | `qwen3.5-9b` |
