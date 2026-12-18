# Relatório de divergência da produção (S1): fase A

## Âmbito e limites
- **Não houve acesso ao servidor ativo.** O executor não tem credenciais da GPU Scaleway. Por decisão 8 do CEO, não pediu nem usou acesso.
- A comparação usa a **fotografia sanitizada** que o colaborador guardou no repositório, em `producao-gpu/`. A sua nota diz: 11/12/2026 03:44, hora de Paris; "cópia exata do que está a correr", sem segredos.
- Ramos comparados:
  - produção `bbbf1bc` (worktree `prod`);
  - Genesis `ee1a5ba`;
  - fase II `integration/aurora-genesis-phase2`.
- Resultado classificado como **comparação de fotografia**. Não é inventário ao vivo. O inventário ao vivo exige os comandos só de leitura da secção 5, executados pelo proprietário ou com a sua autorização.

## 1. Resultado
| Medida | Valor | Como foi obtido |
|---|---|---|
| Ficheiros só no servidor | **0** | `diff` ficheiro a ficheiro (`DIFFERENCE_MATRIX.md`) |
| Ficheiros só no Genesis | 137 (versionados) | idem |
| Ficheiros diferentes | 42: 27 de código e dados, 14 testes e `requirements.txt` | idem (a primeira contagem, 27, excluía testes e `requirements.txt`: achado D12 da revisão) |
| Funções do servidor ausentes no Genesis | **1**: `extras._vozid` | comparação de símbolos `def` por ficheiro |
| Funções substituídas de propósito | `visao_chat._ollama` → `extras.core_vision` (S11) | idem |

## 2. Patches locais identificados (aplicados no servidor, fora do Git)
| Patch | Instalador | Efeito no servidor | Estado na fase II |
|---|---|---|---|
| Visão no chat | `ops/visao/aplicar_visao.py` | imagens no `/v1/chat/completions` e `/v1/messages`, chamando o Ollama **diretamente** (contorna o Core, o Guardian e o F03) | **nativo** e passa pelo Core/Guardian com modelo `aurora-vision` e autorização F03. O instalador responde `JA_APLICADO`. Evidência `evidence/s11_red_ee1a5ba.txt` |
| DWG local | `ops/dwg/aplicar_dwg.py` | leitura DWG por LibreDWG → DXF | **nativo**, com as substituições do próprio instalador. Teste `ops/test_file_readers.DwgNative` |
| Identificação pela voz | `deploy/vozid/instalar_vozid.sh` | opções `inscrever_voz` / `minha_voz` em `extras.voice_in`; serviço em 127.0.0.1:8797; limiar `AURORA_VOZID_LIMIAR` 0,30 | **nativo** (`extras._check_voice_id`) com o mesmo comportamento. **Bloqueado no perfil comercial** (decisão 6). Teste `test_p2_vozid` 6/6; 6 erros no código antigo (`evidence/vozid_red_ee1a5ba.txt`) |
| Whisper em GPU | commit `c86447c` | STT large-v3-turbo em CUDA | preservado: o código de `extras._transcribe_sync` é o mesmo. Depende da instalação da GPU |
| Synthesia | `deploy/video/servico_video.py` | avatar falante com chave em `/etc/aurora/synthesia.key` | preservado, sem alteração; serviço pago externo, **não verificado** |

O commit `1a665d2` só acrescentou os ficheiros de instalação do vozid. O seu código nunca entrou em `extras.py` no Git. Por isso é divergência por patch e não perda na integração.

## 3. Serviços, modelos e configuração (da fotografia)
Ver `PRODUCTION_INVENTORY.md`. Pontos que afetam a migração:

1. **O ciclo noturno do servidor troca o modelo sozinho.**
   - `aurora-noturno.timer` corre às 00:00 (Europa/Paris) e chama `/root/noturno_src/ciclo_noturno.sh`, uma cópia fora do repositório.
   - Essa versão mantém o modelo novo se não houver regressão. Viola a **decisão 7** do CEO.
   - No repositório da fase II, o ciclo já só deixa `PENDENTE_APROVACAO`; a promoção exige `promover.sh` (testes `ops/noturno/test_aprovacao.py` 5/5).
   - O servidor só muda quando o proprietário instalar esta versão ou parar o temporizador. **Ação do proprietário recomendada já**, independentemente do resto da migração.
2. **Nomes de variáveis.** O servidor usa `AURORA_VISION_MODEL=qwen2.5vl:7b`; o Core da fase II lê `CORE_VISION_MODEL`, que por omissão também é `qwen2.5vl:7b`. Na migração, acrescentar `CORE_VISION_MODEL` ao `aurora.env`.
3. **`AUA_RACIOCINIO=1` não é o motor de raciocínio rejeitado.**
   - Encaminha perguntas longas ou difíceis para o alias `aurora-raciocinio`, que é `CORE_THINK_MODEL=qwen4` (`config.py:100`).
   - O pacote `aurora_unified/reasoning/` não é importado por nenhum módulo de produção (`test_p2_ceo_guards`, decisão 10).
4. **Modelo principal `qwen4:latest`, 36 GB, de origem desconhecida.** Bloqueado comercialmente (`LICENSE_REGISTER.md`).
5. Há sete variantes `aurora-4b-*`, produto do ciclo noturno. Nenhuma foi avaliada aqui.

## 4. Riscos da divergência
- Uma reinstalação a partir do Git **antes** desta fase perderia a visão no chat, o DWG e a identificação de voz. Com a fase II, nenhuma função do servidor fica sem equivalente.
- O servidor tem a visão a contornar o Guardian e o F03. Até à migração, o risco S11 continua **aberto em produção**.
- Depois de um rollback para `bbbf1bc` perde-se a autorização S10 dos extras (`ROLLBACK_PLAN.md`).

## 5. Inventário ao vivo: comandos só de leitura a autorizar
Executar no servidor como utilizador com leitura e guardar a saída **sem** `/etc/aurora/*.key` nem valores do `aurora.env`:
```
cd /opt/aurora/core && git status --short && git log -1 --format=%H 2>/dev/null
sha256sum aurora_unified/*.py server/*.py
systemctl list-units 'aurora-*' --no-pager; systemctl cat aurora-noturno.service
ollama list; ollama show qwen4 --modelfile | grep -v '^#'
ls -l /usr/share/ollama/.ollama/models/blobs | sort -k5 -n | tail -5   # o blob de 36 GB é o qwen4: o nome do ficheiro é o sha256
sed 's/=.*/=***/' /etc/aurora/aurora.env
ls /root/noturno_src && diff /root/noturno_src/ciclo_noturno.sh <repositório>/ops/noturno/ciclo_noturno.sh
nvidia-smi --query-gpu=name,memory.total,driver_version --format=csv
```
Com esta saída fecha-se o inventário ao vivo e a identificação do "qwen4".
