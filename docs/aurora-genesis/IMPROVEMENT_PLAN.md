# Plano de melhoria (prioridades, por ordem)

Ordem: primeiro o que desbloqueia a beta; depois a inteligência medida; por fim o crescimento.

1. **Fonte de verdade (S1)**, com o colaborador da produção: reconciliar `producao-gpu/opt-aurora-core` com o Genesis, ficheiro a ficheiro (133 entradas), e instalar a partir de um commit marcado.
2. **Licenças (R2)**: identificar o "qwen4", substituir o MMAudio e aprovar formalmente cada componente.
3. **Extras como passos autorizados e contabilizados (S7, S8)**:
   - scopes e motores `video`, `3d`, `imagem`, `voz` e `web` em `authz.STEP_RULES`, para que os extras respeitem a lista de motores da chave e `require_chain` (S10);
   - portar a visão no chat como rota normal, com F03 e Guardian, em vez do patch `ops/visao/aplicar_visao.py` (S11);
   - custo em GPU·s no ledger.
4. **Agente do telemóvel (S2)**: modelo de ameaças; testes de que nenhuma ação sai sem confirmação; desligado por defeito na beta.
5. **Escolha de modelo única**: o router medido absorve a heurística da produção; modos FLASH, PRO, OMEGA, AUTONOMOUS e AUTO como políticas medidas.
6. **Regressão com modelo real reproduzível na GPU**: os 24 casos da produção mais os exames congelados (fase 0, general-v4), corridos pelo executor e com evidência gravada.
7. **Testes**:
   - corrigir o falso positivo de `ops/fase0/test_exame.py` (proposta: verificar o texto claro decifrando, não por substring do base64);
   - tornar o ensaio de clone determinístico;
   - criar um ambiente de CI com torch e OpenCV.
8. **Contas públicas**: registo por convite, email, recuperação, MFA e eliminação. Parte da API existente.
