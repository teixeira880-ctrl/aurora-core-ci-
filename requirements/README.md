# Grupos de dependências

| Grupo | Ficheiro | Instalação comercial | Conteúdo |
|---|---|---|---|
| Core (servidor, gateway, Unified, supervisor) | `requirements.txt` | **sim** | sem alterações |
| Workers de produção | `requirements/workers.txt` | **sim** | `pypdfium2`; o Pillow já vem do Core |
| Motores de construção | `engines/**/*.csproj` (NuGet) | sim | ACadSharp, GeometryGymIFC e System.*; ver `docs/aurora-omega/catalog/production_manifest.json` |
| Inferência | externa (Ollama e modelos) | sim | não usa pip; modelos em `models/manifest.json` |
| Visão | Pillow (Core) e modelo de visão via Ollama | sim | não há pacotes pip próprios |
| Conhecimento | `rank-bm25` e `numpy` (Core) | sim | o embedding é servido pelo Ollama (bge-m3) |
| Laboratório experimental | `requirements/lab.txt` | **não** | `wasmtime`, `playwright`, `reportlab`, `opencv-contrib-python` |
| Desenvolvimento e testes | `requirements/dev-test.txt` | **não** | `playwright`, `reportlab` |

`requirements-lab.txt` mantém-se só como ponto de entrada compatível e equivale a `requirements/lab.txt`.

## OpenCV

O `opencv-contrib-python` só é importado por `experimental/rc575/rc_video.py` e `benchmark_creative.py`. Nenhum motor do worker de produção o importa: isso foi verificado com uma análise AST dos imports transitivos dos 7 motores carregados por `aurora_unified/worker.py`.

Por isso saiu do caminho comercial sem perda de funções. Se for preciso processar vídeo em produção, as alternativas avaliadas estão em `docs/aurora-omega/phase2/DEPENDENCIES.md`.
