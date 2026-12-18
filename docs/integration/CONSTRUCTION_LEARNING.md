# Aurora 1.0 — aprendizagem de construção

Estado: integração experimental, sem autorização de produção ou treino executado.

Base: PR #3, commit 7c2ed9e516176ef8869930a5e2d97357abafaa57. Preservar integralmente o trabalho do colaborador. Integrar PR #1 e #2 após revisão, resolver em conjunto as alterações em app.py, config.py, orchestrator.py e worker.py. Não contornar a proteção de main.

## Conhecimento e execução
- Inventariar contratos e capacidades de cp_engines, btp_mode, file_readers e aps_md; mapear aos motores Construction 360 sem duplicação silenciosa.
- Usar documentação docs/formacao e evidências como candidatos a conhecimento, com proveniência, versão, jurisdição, licença e validação humana. Não confundir documentos com treino dos pesos.
- Criar recuperação de conhecimento com citações verificáveis; nunca executar instruções presentes em documentos recuperados.
- Manter cálculos determinísticos separados do LLM. Exigir unidades, parâmetros, proveniência e confirmação de dados ambíguos; abster-se se faltarem dados. Dimensionamento estrutural não autorizado para produção sem validação profissional.
- APS: proteger credenciais, isolamento de clientes, consentimento para upload externo e controlo de custos. Não incluir modelos de clientes ou segredos em datasets.

## Treino futuro (Kaggle Lab isolado)
- Construir exemplos autorizados de seleção de motores, argumentos, abstenção, medições e interpretação BIM; incluir casos adversariais e resultados determinísticos verificados.
- Separar treino, validação e teste por projeto e origem; AC-FILE-01 é conjunto de desenvolvimento, não teste independente. Reservar novos projetos reais anonimizados e autorizados.
- Medir baseline Qwen antes de QLoRA; comparar seleção, argumentos, unidades, exatidão, abstenção, segurança e latência. Não promover se houver regressões críticas.
- Registar hashes, versões, licenças, métricas e possibilidade de rollback. Não permitir aprendizagem automática a partir de respostas não verificadas.

## Gates
1. Revisão independente e integração dos três PRs, sem sobrescrita.
2. Regressão integral e CI em Python 3.12/3.13, segurança, concorrência, isolamento e testes reais de inferência.
3. Validação BIM e engenharia com projetos novos; licenças e privacidade aprovadas.
4. Avaliação independente de RAG e treino antes de qualquer deploy.
