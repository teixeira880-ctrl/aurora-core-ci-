# Plano de instalação e migração

**Nada disto foi executado em servidores.** Cada passo marcado 🔒 exige autorização expressa do proprietário (decisão 8). O plano parte da fase II (`integration/aurora-genesis-phase2`), não da `main`.

## 0. Pré-requisitos (bloqueiam a instalação)
1. Gate P2-A a GO: inventário ao vivo (`PRODUCTION_DRIFT_REPORT.md` §5) e identificação do `qwen4`.
2. Aprovação formal de licenças por componente (`LICENSE_REGISTER.md`).
3. Decisão sobre o perfil: `AURORA_PROFILE=commercial` para qualquer beta pública. O perfil por omissão serve só para uso interno.

## 1. Instalação limpa (máquina nova, recomendado)
1. 🔒 Criar uma máquina GPU de ensaio, com custo a aprovar. Não usar a de produção.
2. `git clone` → `git checkout <commit aprovado>`; venv Python 3.12; `pip install -r` dos requisitos do Gateway e do Core.
3. Copiar `/etc/aurora/aurora.env` da produção pelo canal de segredos do proprietário, nunca pelo Git, e acrescentar:
   - `CORE_VISION_MODEL=qwen2.5vl:7b` (o servidor usa `AURORA_VISION_MODEL`);
   - `AURORA_PROFILE=commercial` se for beta;
   - `AURORA_WEB_SEARCH` ausente (decisão 4);
   - `AURORA_VIDEO_SOM=0` enquanto o MMAudio estiver bloqueado.
   - **O serviço de vídeo não lê o `aurora.env`** (`producao-gpu/systemd/aurora-video.service` não tem `EnvironmentFile`).
     - O perfil e o interruptor do som chegam-lhe pelo drop-in `deploy/video/aurora-video-comercial.conf`, com as instruções no próprio ficheiro.
     - Verificar com `systemctl show aurora-video -p Environment`.
4. Serviços: os mesmos ficheiros `producao-gpu/systemd/`, exceto `aurora-noturno`.
   - É substituído pela versão do repositório: copiar `ciclo_noturno.sh` **e** `decisao.sh` para a mesma pasta. Sem `decisao.sh`, o ciclo para antes de trocar o modelo.
   - O ciclo repõe sempre o modelo anterior.
   - Uma candidata aprovada nos critérios fica `PENDENTE_APROVACAO`. Só entra em produção com `promover.sh AAAAMMDD <impressão>`, usando a impressão que vem no relatório dessa noite.
5. Modelos: `ollama pull` dos modelos aprovados; `qwen4` **só** depois de identificado e licenciado.
6. Verificação:
   - `ops/smoke_clone.py`;
   - regressão completa (`PY=<venv>/bin/python bash ops/regress_phase2.sh`);
   - um pedido real por capacidade, segundo `MULTIMODAL_EVIDENCE.md`;
   - registar as saídas como evidência VERIFIED_REAL.

## 2. Migração na máquina atual (alternativa)
1. 🔒 Janela de manutenção anunciada. Cópia de `/opt/aurora/core`, `/etc/aurora` e da pasta de dados (`AUA_DATA`).
2. Guardar `extras.py.antes-vozid` e os outros `*.antes*` existentes. Não apagar nada (decisão 2).
3. `git fetch` e `git checkout <commit aprovado>` em `/opt/aurora/core`. Os patches locais ficam cobertos: visão, DWG e vozid são nativos.
4. Acrescentar as variáveis do passo 1.3. Reiniciar `aurora-core`, `aurora-worker` e `aurora-gateway`, por esta ordem.
5. 🔒 Parar `aurora-noturno.timer` e instalar a versão do repositório.
6. Verificar com o passo 1.6. Se algum teste real falhar, seguir `ROLLBACK_PLAN.md`.

## 3. Compatibilidade de dados
- O formato de chaves, uso e revogação é compatível nos dois sentidos. Foi ensaiado sem servidores entre a fase II e `bbbf1bc`: 6/6, `evidence/rollback_rehearsal_e3ddc19.txt`.
- Contas (`accounts.py`) e conversas (`conversations.py`) só existem no Genesis. Não há dados destes na produção a migrar.
