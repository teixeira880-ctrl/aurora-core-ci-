# Arquitetura-alvo (proposta; sujeita à revisão independente, PENDENTE)

Princípio: **evoluir o que existe**. A proposta não reescreve o Gateway, os motores nem os serviços multimédia.

1. **Fonte de verdade única.** O servidor é instalado só a partir de um commit marcado do Genesis. Cada instalação regista o commit em `/health`.
2. **Escolha de modelo única.**
   - O `router.py` (com a tabela medida) absorve a heurística `modelo_resposta`, passando a escolher entre os modos FLASH, PRO, OMEGA, AUTONOMOUS e AUTO.
   - Cada modo é uma política (modelo, ferramentas, limites, verificação). Não é apresentado como um modelo fundacional.
   - Só muda de modelo uma regra que ganhe num held-out congelado.
3. **Tarefas multimédia como trabalhos contabilizados.**
   - Vídeo, 3D, imagem e voz passam por uma fila com custo estimado e custo real (GPU·s).
   - O débito de créditos é feito antes da execução, e há cancelamento.
   - Os extras passam a ter scope e motor próprios em `authz.STEP_RULES`.
4. **Persistência para a nuvem.**
   - SQLite por dono → PostgreSQL.
   - Ficheiros → armazenamento compatível com S3 (já existe o `tigris_store`).
   - Filas → Redis.
   - Vetores → pgvector, ou o bge-m3 já existente.
5. **Inferência separada do Gateway.**
   - Ollama ou llama.cpp para modelos pequenos.
   - vLLM para o modelo principal, quando houver tráfego que o justifique (medido).
   - Os serviços `deploy/*` passam a workers da fila.
6. **Aprendizagem controlada.** O ciclo noturno produz um candidato. A troca exige aprovação humana e fica registada com a versão.
7. **Contratos por produto.** `/v1` versionado, com tenants e chaves por produto (ConstruPilot, Finance, Infinity), sem monólito.
