# Veredicto — Fase I

- **Integração:** feita. `integration/aurora-genesis-1.0` contém todos os ramos remotos. A regressão de software está verde, com exceções só de ambiente e intermitentes, todas explicadas.
- **Produto:** **não está pronto** para beta nem para lançamento. Os gates G1–G9 (`PUBLIC_BETA_PLAN.md`) não estão fechados.
- **Revisão independente:** PENDENTE (`FABLE_INDEPENDENT_REVIEW.md`).
- **Decisões pedidas ao proprietário:**
  1. fonte de verdade do servidor (S1);
  2. licenças MMAudio e "qwen4" (R2);
  3. pesquisa web: há duas instruções em conflito (a produção liga-a; a instrução ao executor é mantê-la desligada). Decidir se liga e se usa o recurso ao DuckDuckGo. Um deploy do Genesis tal como está desliga-a, salvo `AURORA_WEB_SEARCH=1`;
  4. agente do telemóvel e identificação vocal fora da beta até terem gate próprio;
  5. troca automática noturna de modelos: exigir aprovação humana.
