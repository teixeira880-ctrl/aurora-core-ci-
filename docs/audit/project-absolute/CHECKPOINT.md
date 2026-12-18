# Checkpoint da auditoria Project Absolute

Ramo: `audit/project-absolute`, criado a partir de `ac6ce63eefdf0bcf00bd31aa73980d66454ba0aa`. A `main` não foi alterada e o código de produção não foi modificado.

## Configuração efetiva (2026-12-03)

- **Executor.** Modelo configurado na sessão, confirmado com `get_session`. O esforço reportado é `medium` e o agente não o pode alterar.
- **Advisor.** Ativado pelo utilizador com `/advisor`. As consultas estão em `13-ADVISOR.md`.
- **Ambiente.** Contentor Linux efémero com Python 3.12 e .NET SDK 10.0.115 (instalado por apt). Sem Ollama, sem GPU e sem Cloudflare. Não houve inferência real.

## Estado

| Item | Estado |
|---|---|
| Evidência de execução (`evidence/`) | Concluída |
| Sondas (`tools/`) | Concluídas: `audit_probe.py`, `stub_model_probe.py`, `plans_probe.py`, `dwggen/` |
| Registo de constatações | `FINDINGS.md` (F01–F26, S01–S12) |
| Entregáveis 00–14 | Escritos |
| Revisão final do Advisor | Ver `13-ADVISOR.md` |

## Índice dos entregáveis

00 Relatório executivo · 01 Auditoria do código · 02 Arquitetura atual · 03 Arquitetura futura · 04 Segurança · 05 Benchmarks · 06 Motores de cálculo · 07 Modelos · 08 GPUs · 09 Investimento de 50 k€ · 10 Escalabilidade · 11 Riscos · 12 Roadmap · 13 Advisor · 14 Veredito

## Como retomar

1. Para reproduzir as sondas: `python -B docs/audit/project-absolute/tools/audit_probe.py`. Exige `requirements.txt` instalado.
2. Para a sonda simulada: `python -B docs/audit/project-absolute/tools/stub_model_probe.py`. Exige a porta 11434 livre.
3. Pendentes fora deste ambiente: inferência real (B3/B4), túnel real, instalação Windows/Acer (exige autorização própria) e dados reais do ConstruPilot (B1/B2).
