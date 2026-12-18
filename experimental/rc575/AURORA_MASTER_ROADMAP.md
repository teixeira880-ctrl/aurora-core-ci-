# Roadmap Aurora 1.0

| Etapa | Entrega | Critério de passagem |
|---|---|---|
| Auditoria | Inventário, recuperação e reprodução RC5.7.4E | Evidências e hashes preservados, lacunas explícitas |
| RC5.7.5 | Rascunhos Python via Ollama local | Inferência real, erros tratados, contrato avaliado por testes separados |
| RC5.7.5A | Execução experimental restrita | Limites de memória, instruções e saída, sem diretórios, rede ou ambiente do anfitrião |
| RC5.7.5B | Correção neurossimbólica | Provas de contrato geram diagnóstico, nova execução com casos reservados |
| RC5.7.6 | Memória persistente | Registos transacionais, versões e proveniência, verificação de regressões e recuperação |
| RC5.7.7 | Generalização científica | Problemas inéditos em vários domínios, referências independentes e abstenção |
| RC5.8 | Integração experimental | API local versionada, testes de integração e controlo de permissões |
| RC5.9 | Benchmark independente | Casos e métrica externos ao gerador, testes reproduzíveis |
| Programação avançada | Projetos completos, frontend, backend, dados, testes, correção, desempenho e revisão defensiva | Tarefas reais verificadas em repositórios isolados |
| Agentes | Objetivos, planeamento, delegação, memória contextual, ferramentas e recuperação | Limites e permissões aplicados, trilha de auditoria, reinício testado |
| Multimodal | Imagem, fotografia, PDF, planta, documento, tabela, gráfico, áudio e vídeo | Evidência por modalidade com modelos locais e testes de degradação |
| Creative | Imagem, vídeo, voz, áudio, storyboard, montagem e consistência | Vídeo real de pelo menos cinco minutos, hardware medido e licenças comerciais verificadas |
| Studio | Interface de chat, investigação, programação, projetos, criação, documentos, agentes, memória, modelos e recursos | Fluxos completos e utilizáveis |
| Infraestrutura comercial | API, autenticação, isolamento, segurança, RGPD, subscrições, limites, escalabilidade, monitorização, backups, recuperação e GPU | Isolamento multiutilizador, restauro exercitado e critérios comerciais validados |
| 1.0 | Validação final | Benchmarks independentes de raciocínio, matemática, programação, investigação, multimodalidade, segurança, latência, memória, robustez, fiabilidade e ferramentas |

A aquisição de competências preserva código, contratos, avaliações e proveniência. As experiências atuais usam modelos locais com pesos fixos.

## Investigação de treino — Kaggle Lab

Implementação preparada em `research/kaggle_lab`. Critérios pendentes antes de qualquer lançamento: autorização do fornecedor compatível com a finalidade comercial, verificação de conta se exigida, quotas atuais, imagem CUDA compatível e privacidade. Depois: inferência de referência, treino QLoRA real, retoma numa segunda sessão, comparação antes/depois, revisão de engenharia externa e avaliação local do adaptador. Qwen3-4B é textual; interpretação visual de plantas é milestone distinto. Não integrar nem promover para produção com base na bateria sintética inicial.
