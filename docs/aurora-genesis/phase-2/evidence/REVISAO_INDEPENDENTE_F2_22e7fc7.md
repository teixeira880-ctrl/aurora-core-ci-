# Relatório do revisor (fase II, sobre `22e7fc7`)

Este é o relatório tal como foi entregue pelo agente revisor, só de leitura e lançado pelo executor. Foram retiradas apenas a linha de identificação do modelo e uma nota do revisor sobre a limpeza da sua área de trabalho temporária. Classificação: **revisão não independente** (ver `../FINAL_VERDICT.md`).

Os identificadores D/T deste relatório correspondem a **F2-D/F2-T** nos restantes documentos.

---

# Phase II independent audit: integration/aurora-genesis-phase2 @ 22e7fc7 vs ee1a5ba

Read-only; nothing was edited, committed or sent to a server. No model ran here, so all test evidence is **simulated** (fakes) unless marked otherwise.

## What I ran
- **Full regression** (`ops/regress_phase2.sh`): unified 596 OK (8 skips, all environment-conditional); every other suite OK apart from the known environment-only lines. No skip was added in the range (grep of the diff).
- **Red check** (HEAD tests copied into ee1a5ba, then removed): all fail there. s10 18F+1E, s11 1F+5E, review_fixes 1F+1E, ceo_guards 1F+5E, vozid 6E, `test_aprovacao` 1F+4E; websearch only fails on import (module absent). ee1a5ba baseline: 554 OK.
- **Mutations** (scratch copy): removing `require_extra`, the profile block, the vision-chat check, the voice check, the task-submission check, the WEB_ON gate or the voice-ID block each turns the suites red. Two mutants survive (T1, T2 below).
- **Other:** rollback rehearsal against `producao-gpu/opt-aurora-core` 6/6; licence tools give 245 entries/0 errors and 42 components/0 failures/66 warnings; no secrets found in `producao-gpu/` or the phase-2 files (env values are `***`).

## Defects
| ID | Sev | Where | Evidence |
|---|---|---|---|
| D1 | **High** | `aurora_unified/app.py:321`, `visao_chat.py:71-90` | **Run:** a key with only `chat`+`vision` posts a `file` part (docx, dxf, txt) to `/v1/chat/completions` and gets 200; the content is read by `file_readers` and sent upstream. Only `require_extra("image")` is checked, so the `documents`/`plans` scopes and `readfile` engine are bypassed on the new native path. No test covers it. |
| D2 | **High** | `ops/noturno/ciclo_noturno.sh:78,104` | **Run:** with `decisao.sh` absent beside the script, the source fails, `decisao_final` is "command not found", and no revert happens, even for a VOLTA night. The candidate was already swapped into `aurora-4b` at line 78. ee1a5ba reverted inline, so this is a fail-open regression. Code-read: a kill/timeout after line 78 also leaves the candidate live (the EXIT trap only kills the keep-alive). |
| D3 | Med | `ops/noturno/promover.sh:9-14` | `promover.sh` needs **no pre-existing approval file**; it writes `aprovar_$DATA` itself, so anything that can run it (cron, an agent) promotes. **Run:** if `ollama rm aurora-4b` fails, it still records approval, FICA and "promovida", rc=0, with no swap. If the `cp` fails, rc=1 with `aurora-4b` already removed (outage). |
| D4 | Med | `ops/noturno/decisao.sh:10` | **Run:** an `aprovar_$DATA` created before the cycle, or left by an earlier promotion that day, keeps a new candidate with no report read. Approval is not bound to the candidate digest. `test_cycle_uses_the_approval_gate` (`test_aprovacao.py:50`) is only a string match. |
| D5 | Med | `websearch.py:38-52`; `SECURITY_AUDIT.md:28,51` | **Run:** `redact()` passes names, street addresses, postcodes, national-format phones ("06 12 34 56 78", "21 345 67 89"), birth dates and health terms unchanged. "Já sem PII" is overstated. |
| D6 | Low | `SECURITY_AUDIT.md:29` | "Só URLs públicos depois da resolução DNS" is wrong: `Search._clean` calls `clean_url` only (no DNS); `public_url` has no caller outside tests. Impact is low because result URLs are never fetched. |
| D7 | Low | `extras.py:622`; `ops/test_extras.py` | An existing test was rewritten: `web:true` with web off used to abstain with "desativada"; now it is answered by the model with no notice (code-read). No source, no warning. |
| D8 | Low | `extras.py:522` | **Run:** in commercial profile, `inscrever_voz` runs transcription before the 403. No biometric data is sent, but the refusal is not before all work. |
| D9 | Low | `orchestrator.py:93-95` | **Run:** `plan(["dwg"])` is `['plans']` at ee1a5ba and `['readfile','chat']` at HEAD. `READ_SCOPE` has no `dwg`, so `s_readfile` demands `documents` while `KIND_SCOPE` says `plans`. A plans-only key loses DWG (code-read, fails closed). |
| D10 | Low | `profile.py:12-13,29`; `servico_video.py:21` | Any `AURORA_PROFILE` value other than exactly `commercial` silently means default. `commercial_env_problems` has no runtime caller. MMAudio stays on unless `AURORA_VIDEO_SOM=0` is set separately; the profile does not enforce it. |
| D11 | Low | `authz.py:40-41`; `extras.py:196` | `image` is not in `CHAT_STEPS`, but `image()` can call `run.chat` after vision/OCR, so refusal can come late (code-read). |
| D12 | Info | `DIFFERENCE_MATRIX.md:5` | The doc says 27 differing files; my `cmp` finds 42 (0 server-only is confirmed). |
| T1 | Test gap | `test_p2_s10_extras.py` | Removing the chat-model check for chat steps (`authz.py`, `pick_model`) leaves all suites green. My probe shows the protection works (403, nothing ran). There are no positive tests for agent, 3d or videogen. |
| T2 | Test gap | `extras.py:524` | Removing `WEB_ON` in `voice_in` leaves all suites green (it is redundant with `route()`). |

**Not defects:**
- No gateway module calls Ollama directly (grep plus static test).
- `aurora_unified/reasoning/` is imported nowhere.
- The phone agent is reachable only through `extras.route`.
- `/v1/responses` with an image returns 400 (run).
- `ops/regressao/trocar_r3.sh:18` (older, unscheduled) still swaps `aurora-4b` with no approval.

## Gates
**P2-A Production reproducibility: CONDITIONAL GO**
- Requirements: drift, inventory, plans, rollback.
- Evidence: 0 server-only files reproduced; rollback 6/6 reproduced (real for data format, simulated for infrastructure).
- Failures: no live inventory; file count mismatch (D12); deployment never executed.
- Risk: the server still runs the old nightly cycle and the direct-Ollama vision patch.

**P2-B Licences: CONDITIONAL GO (register only); NO-GO for commercial use**
- Evidence: catalogue and gate figures reproduced.
- Failures: `qwen4` unidentified; 42 components without documentary approval; D10.
- Nothing was verified online; the register says so.

**P2-C Central authorisation: S10 GO; S11 NO-GO until D1 is fixed**
- S10 evidence: red on ee1a5ba, mutations caught, refusals before any engine on `/v1/aurora/run` and `/v1/tasks` (run). Gaps T1, D11.
- S11 evidence: vision goes through the Core as `aurora-vision` (fake Core). D1 is a confirmed scope bypass.

**P2-D Vision and multimodal: CONDITIONAL GO (code only)**
- No model ran. The docs label this honestly as IMPLEMENTED/SIMULATED; I found no capability falsely marked verified.
- Risk: vision now shares the Core's single slot, and behaviour under load is unmeasured.
- DWG conversion is simulated; D9.

**P2-E Web search: CONDITIONAL GO to stay off; NO-GO to enable**
- Off by default (`extras.py:21`); commercial profile returns 403 before any search (run).
- Failures: D5, D6, D7; no real search was ever run.

**P2-F Commercial readiness: NO-GO**
- The doc itself lists what is missing: password recovery, e-mail verification, MFA, account deletion, plans, payments.
- Profile blocks for agent, web, PyMuPDF and voice ID are verified by run and mutation. D10, D8.

**P2-G Capacity: NO-GO**
- Nothing measured; plan only (stated honestly).

**P2-H Model evaluation: NO-GO**
- Plan only; no evaluation was run. The promotion rule depends on D2–D4.

**P2-I Security, privacy, resilience: CONDITIONAL GO**
- Crash accounting fix verified red and green.
- Open: D1, D2, D5; no restore test or monitoring; GDPR deletion/export missing (all documented).

## Overall
- **Official reference (CEO decision 1): CONDITIONAL GO.** The branch is a strict improvement on ee1a5ba for S10 and loses no server function. Fix D1 and D2 first; both are small. D3 and D4 should follow before the nightly cycle is installed anywhere.
- **Public beta: NO-GO.** No real inference on any capability, capacity and cost unmeasured, main model unlicensed, account and GDPR features missing, and production still runs the pre-phase-II code.
