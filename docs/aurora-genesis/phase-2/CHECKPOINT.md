# Checkpoint: fase II

## Ramo e commits
- Ramo `integration/aurora-genesis-phase2`, criado a partir de `integration/aurora-genesis-1.0` @ `ee1a5ba`.
- Não toca na `main` nem nos ramos dos colaboradores. Sem force-push.

| Commit | Conteúdo |
|---|---|
| `751f756` | S10: autorização central dos extras |
| `97e83a9` | S11: visão nativa pelo Core/Guardian; DWG nativo |
| `8786e4b` | decisões 4, 6, 7 e 10 do CEO: perfil comercial, ciclo noturno com aprovação, motor de raciocínio desligado |
| `e3ddc19` | fase E (pesquisa web) e correções da revisão independente |
| `76e31f7` | identificação de voz nativa (bloqueada no perfil comercial); ensaio de rollback |
| `22e7fc7` | documentos da fase II; `ops/regress_phase2.sh` |
| `7c0e6d8` | causa do teste instável `ops/fase0` corrigida |
| `6d85b53` | checkpoint |
| `7505fc5` | correções da revisão da fase II (F2-D1–D4, D8–D10, D12, T1) |
| `5021450` | veredicto final e resumo executivo |
| `af8da8b` | pontos do Advisor: vozid fora do ciclo de eventos, drop-in do serviço de vídeo, testes F2-D8/D9, classificação da revisão |

## Regressão final em `af8da8b` (árvore limpa, `dirty=0`)
Comando: `PY=<python 3.12> bash ops/regress_phase2.sh`.

- **Unified:** 604 OK (8 ignorados).
- **ops:** as mesmas suites da tabela abaixo, todas OK.
- **pytest (escadas + fase0):** OK, sem falhas.
- **noturno:** 8 OK.
- **Gate B no mesmo commit:** test_p2 175, paridade 31/31, phase2 49/49, worker 15/15, cancelamento 5/5, admin_keys 94/94, admin_persist 10/10, guardian 14/14, channels OK.
- **Base:** smoke, buffered_sse, revocation, admin_auth, phase2_units, IFC e DWG OK. Laboratório: 97, com 1 erro por falta de `cv2`.

### Regressão anterior em `22e7fc7`

| Suite | Resultado |
|---|---|
| Unified | 596 OK (8 ignorados) |
| ops (10 suites) | 192 OK |
| bench: agent 2, reason 6, general 18 (5 ignorados), sandbox 14 | OK |
| smoke_clone · compileall | OK |
| cerebro 3 · noturno 5 | OK |
| pytest (escadas + fase0) | 1 falha: o falso positivo, corrigido em `7c0e6d8` (8/8 depois) |

Falhas de ambiente, não do código:
- `ops/treino_factual`: falta `torch`.
- `tools/selector_test`: precisa de um servidor a correr.

Já corridas nesta fase (registo em `e3ddc19`) e não repetidas em `22e7fc7`:
- suites do Gate B: test_p2 161, paridade 31/31, phase2 49/49, worker 15/15, cancelamento 5/5, admin_keys 94/94, admin_persist 10/10, guardian 14/14;
- laboratório: 97, com 1 erro por falta de `cv2`.

## Testes ignorados (nenhum esconde uma falha)
| Testes | Motivo |
|---|---|
| `test_office_writer.IndependentLoaders` (3) | oráculos `openpyxl` e `python-docx` só de desenvolvimento, não instalados |
| `test_omega_plans_flow.Dxf.test_against_ezdxf_oracle` | oráculo `ezdxf` não instalado |
| teste de ficheiros IFC reais externos | `AURORA_IFC_REAL_DIR` não definido (ficheiros de 3 a 13 MB não versionados) |
| `test_stt.RealInference` e `RealWorker` (2) | sem modelo Whisper nem WAV (`STT_MODEL`/`STT_WAV`) |
| `bench/general.GraderValidation` (5) | sem `BENCH_DATA` |
| `test_code_exec.RealSandbox` (7) | correm na regressão (com `CODE_SANDBOX_TEST`) e passam |

## Evidência "a vermelho" (os testes novos falham no código anterior `ee1a5ba`)
Ficheiros em `evidence/`:
- `s10_red_ee1a5ba.txt`
- `s11_red_ee1a5ba.txt`
- `review_fixes_red_ee1a5ba.txt`
- `vozid_red_ee1a5ba.txt`

Ensaio de rollback: `evidence/rollback_rehearsal_e3ddc19.txt`.

## O que não foi feito e porquê
- **Servidor:** inventário ao vivo e hash do `qwen4`. Sem acesso autorizado (decisão 8).
- **GPU e custos:** testes de carga, inferência multimodal real e custos. Sem GPU nem autorização de despesa.
- **Fornecedores externos:** pagamentos em sandbox e e-mail. Exigem escolher um fornecedor e criar uma conta.
- **Fórmulas Excel no servidor:** especificado e possível, mas não implementado por prioridade.
- **Achados abertos:** F1-D2, F1-V1, F1-P1, F2-D5 (PII da pesquisa), F2-D7, F2-D11 (`SECURITY_AUDIT.md` §4).
