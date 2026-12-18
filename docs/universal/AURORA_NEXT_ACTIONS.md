# Aurora — próximas ações e decisões do proprietário

Atualizado a 2026-12-09, ramo `claude/aurora-intelligence`.

## Em curso (executor)

1. **Benchmark e router: concluído.** Fiz a calibração, o Gate B e o held-out, e gravei a tabela de rotas (`docs/universal/evidence/bench/heldout/`). Nenhuma rota saiu da base aurora-pro: a regra pré-registada não selecionou o aurora-fast nem a faixa exata.
2. **Isolamento da execução de código: verificado só neste contentor Linux.** Passaram os 7 testes RealSandbox e os 14 testes de fuga. Falta verificar no Acer, em WSL2, o que depende de decisão do proprietário.
3. **Memória híbrida: medida e ligada no worker, desligada por defeito.** No teste, 37/44 contra 25/44 do método lexical (p = 0,0018). Ativar no Acer exige instalar o bge-m3 e definir `AUA_MEMORY_EMBED_DIR` (decisão 11).
4. **Avaliação do agente: concluída, resultado nulo.** No held-out, o agente acertou 20/30 e o modelo simples 23/30 (p = 0,55). Não é ligado. Para mostrar benefício, seria preciso um modelo que formule melhor ou um conjunto de tarefas novo e pré-registado em que a aritmética, e não a formulação, seja o fator limitante.

5. **Reasoning Engine: held-out real, teste primário rejeitado.**
   - Com verificação independente, as respostas erradas descem de 11 para 5 (6–0, p = 0,016).
   - Mas perdem-se 9 respostas certas, acima da margem pré-registada de 4.
   - Continua desligado e não é ligado a nenhuma rota (`evidence/reason/heldout/`).
   - **Próximo passo possível:** um verificador de unidades que não dependa das anotações do modelo, avaliado num conjunto **novo**, porque este held-out está gasto.
6. **Backend WASI de execução de código:**
   - neste contentor passa os 7 testes de isolamento;
   - no Acer não está verificado: o script não foi executado.
7. **Instalação do BGE-M3 no Acer:**
   - o script (`ops/acer/INSTALL_BGE_M3.ps1`) verifica recursos e hashes e deixa a flag desligada;
   - **não foi executado**, porque não há nenhuma máquina ligada a esta sessão.
8. **Laboratório:**
   - Linux reproduzido (100/101; a falha é só de Windows);
   - o script de Windows não foi executado.

## Decisões pendentes do proprietário

| # | Tema | Pedido | Onde |
|---|---|---|---|
| 1 | Revisão de alterações ao Core | Rota de streaming do Core, faixa de streaming do Guardian, alterações de contas e do Guard, planeador de residência de modelos (não ligado), recuperação por embeddings no worker e em `conversations.py` (desligada por defeito), agente: respostas numéricas, parsing tolerante a defeitos observados, `\\n` literal no `exact.eval` e nova descrição da ferramenta (o agente não está ligado) | `AURORA_ADVISOR_REVIEWS.md` (REVIEW_PENDING) |
| 2 | Gate 1 | Ordem de merge dos PRs #1, #2 e #3; autorizações do PR #3 (GPU alugada, armazenamento externo, envio de modelos a terceiros) | `INTEGRATION_PRS.md` |
| 3 | Revisão independente | Se a revisão pelo Advisor satisfaz o requisito. A identidade do modelo Advisor não está confirmada, por isso as revisões ficam REVIEW_PENDING | `AURORA_ADVISOR_REVIEWS.md` |
| 4 | Contas | Bloqueio por nome de utilizador; rotas públicas F03; contrato do modo Auto | `AURORA_CAPABILITY_MATRIX.md` |
| 5 | Rotas de voz e documentos | D1–D5: scopes novos, instalação do STT no Acer, conjunto de voz pt-PT, verificação no MS Office, limites | `proposals/MEDIA_AND_DOCS_ROUTES.md` |
| 6 | Execução de código | C1–C5: backend no Acer. O WASI é o preferido e passa o isolamento em Linux; falta executar `ops/sandbox_wasi/setup_wasi_runtime.ps1` no Acer e definir `AUA_CODE_SANDBOX`. Também ficam por decidir o scope, a rota, o uso no chat e o registo | `proposals/CODE_EXECUTION.md` |
| 12 | Limite de upload (correção do 413) | Os uploads JSON e base64 de BIM ficam limitados a 12 MB de corpo; os de 100 MB só por multipart. É uma alteração de comportamento | `evidence/gate_b_413fix/README.md` |
| 7 | Licenças | Licença do x264/x265 incluído no wheel do PyAV (não distribuir até confirmar); aceitar termos de repositórios HF restritos (SD3.5, LTX) é uma ação externa | `AURORA_LICENSE_AUDIT.md`, `AURORA_MULTIMODAL_PLAN.md` |
| 8 | GPU | Autorizar hardware para imagem, vídeo, música e afinação de modelos | `AURORA_GPU_REQUIREMENTS.md`, `AURORA_OWN_MODELS_PATH.md` |
| 9 | Cliente web | Ponte Electron/Capacitor ou decisão de CORS | `apps/aurora-universal/README.md` |
| 10 | Pesquisa online | `search.web` continua desativado por decisão anterior; reativar só por decisão explícita | — |
| 11 | Memória semântica | Instalar o bge-m3 ONNX no Acer (cerca de 2,2 GB, licença MIT declarada só no cartão) e definir `AUA_MEMORY_EMBED_DIR` no worker; a ligação já existe e está desligada por defeito | `evidence/memory/README.md` |
