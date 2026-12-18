# Inventário da produção (fotografia de 11/12/2026 03:44)

Fonte: `producao-gpu/` (LEIA-ME, `MODELOS.txt`, `systemd/`, `etc-aurora/aurora.env.sem-segredos`). **Não verificado ao vivo** (ver `PRODUCTION_DRIFT_REPORT.md` §5).

## Máquina
GPU Scaleway H100 (declarado no LEIA-ME). Versão `0.9.0-rc0.1`. Regressão declarada pelo colaborador: 24/24, não reproduzida aqui.

## Serviços (systemd)
| Serviço | Executável | Papel |
|---|---|---|
| `aurora-core` | `uvicorn server.main:app` em 127.0.0.1:8781 | Core + Guardian |
| `aurora-gateway` | `aurora_unified/run_gateway.py` | Gateway público |
| `aurora-worker` | `aurora_unified/worker.py` | memória por dono, transcrição |
| `aurora-img` | `/opt/aurora-img/servico_imagem.py` | geração de imagem (Z-Image-Turbo) |
| `aurora-video` | `/opt/aurora-video/servico_video.py` | vídeo (Wan 2.2), som (MMAudio), Synthesia |
| `aurora-vozid` | `/opt/aurora-vozid/vozid.py` | identificação pela voz (ECAPA) |
| `aurora-noturno` + timer 00:00 | `/root/noturno_src/ciclo_noturno.sh` | destilação/LoRA e **troca automática de modelo** |
| `aurora-autooff` + timer | `/opt/aurora/autooff.py` | desligar por inatividade |
| `ollama` (drop-ins) | `aurora.conf`, `aurora-contexto.conf` | contexto 64k, cache KV q8, flash attention |

## Modelos no Ollama
| Modelo | Tamanho | Uso |
|---|---|---|
| `qwen4:latest` | 36 GB | principal (`CORE_PRO_MODEL`, `AURORA_MODELO_PRINCIPAL`) e raciocínio (`CORE_THINK_MODEL`). **Origem e licença desconhecidas** |
| `aurora-4b` (+ 6 variantes datadas) | 2,5 GB cada | passos rápidos (`CORE_FAST_MODEL`) |
| `qwen2.5vl:7b` | 6,0 GB | visão (`AURORA_VISION_MODEL`) |
| `deepseek-r1:32b` | 19 GB | instalado, sem uso declarado |
| `qwen3:30b-a3b-instruct-2507-q4_K_M` | 18 GB | instalado |
| `qwen3:4b-instruct-2507-q4_K_M` · `granite3.3:2b` · `bge-m3` | 2,5 · 1,5 · 1,2 GB | base do aurora-4b · router · embeddings |

## Configuração (nomes; valores secretos substituídos)
- `AUA_TOKENS_RESPOSTA=4096` e `MAX_CONTEXT_CHARS=200000`.
- `AUA_RACIOCINIO=1` (alias `aurora-raciocinio`), `AUA_DESTILACAO=1` e `AUA_JSON_RAPIDO=1`.
- Também definidas: `AURORA_SEARXNG_URL`, `AURORA_OCR_LANGS` e `AURORA_3D_CMD`.
- Segredos presentes por nome: `AURORA_API_KEY`, `AUA_CORE_KEY`, `AUA_WORKER_TOKEN` e `AUA_SECRET_BACKEND`. **Os valores não estão no repositório nem neste relatório.**

## Excluído
Ambientes Python, dados, registos, pesos, cópias `*.antes*` e ficheiros de chaves. Também não há versões exatas das dependências Python: o SBOM do servidor fica por fazer com `pip freeze` no inventário ao vivo.
