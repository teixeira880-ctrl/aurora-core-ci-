# Roadmap P0–P4

Esforço em pessoa-dia (pd). São **estimativas** para um programador que conheça o código. O custo é externo e monetário; o custo de pessoal interno não está incluído.

## P0: antes de qualquer exposição comercial

| ID | Causa | Impacto | Solução | Custo | Esforço | Dependências | Critério de aceitação |
|---|---|---|---|---|---|---|---|
| P0-1 (F01) | Contador `_fail` global (`app.py:90-105`) | Qualquer anónimo bloqueia todos os clientes | Procurar primeiro a chave; contar falhas por chave apresentada e por `CF-Connecting-IP` confiável; disjuntor global alto que nunca bloqueia chaves válidas | 0 € | 1–2 pd | — | Com 1000 pedidos inválidos, a chave válida recebe 200; teste no CI |
| P0-2 (F02, F08, F09) | Ancoragem só por presença; números sem unidade; sem limites | Orçamentos ×10 ou ÷100 com rótulo `deterministic` | Esquema de parse `{value, unit}`; ancoragem do par valor e unidade; parser PT (1.240,5); limites por domínio; abstenção em ambiguidade | 0 € | 4–6 pd | — | Bateria com 18 mm, 0,18 m, 18 cm, 1.240,5 m2 e troca área/espessura: 0 errados com rótulo `deterministic` |

## P1: necessário para produção comercial

| ID | Causa | Impacto | Solução | Custo | Esforço | Dependências | Critério de aceitação |
|---|---|---|---|---|---|---|---|
| P1-1 (F04) | O cálculo partilha a lane `heavy` e o Guardian | Cálculo de 10 ms passa a 29 s | Lane determinística própria, sem passar pelo Guardian de inferência | 0 € | 2 pd | — | Sonda E: cálculo < 100 ms com chats lentos ativos |
| P1-2 (F05) | `Semaphore(1)`, `MAX_ACTIVE=1` | Débito de 1 | Servidor de inferência com batching; Guardian passa a política por organização | GPU de teste (fase 1) | 5–8 pd | B3 | B3: k medido; p95 dentro do SLO com k streams |
| P1-3 (F12) | Estado em JSON e memória | Um só processo | Postgres (chaves, uso, tarefas), Redis (limites) por trás das interfaces atuais | ≈ 50–300 €/mês | 8–12 pd | — | 2 réplicas do Gateway partilham limites; testes de revogação passam |
| P1-4 (F21) | Sem organização/produto | Sem faturação nem isolamento | Entidades Org → Produto → Chave; quotas org × produto × motor; RLS | 0 € | 8–12 pd | P1-3 | B5: 0 fugas entre organizações |
| P1-5 (F11) | Sem segredos em Linux | Implantação Linux insegura | Backend systemd-creds ou ficheiro 0600 fora de `/tmp` | 0 € | 1–2 pd | — | Bandit sem B108; teste de permissões |
| P1-6 (F09, F10) | Sem motor de medição | O ConstruPilot não mede | Motor IFC com BaseQuantities e proveniência ([06](06-MOTORES-CALCULO.md)) | 3 k€ (validação) | 15–25 pd | P0-2 | B2 ≤ 1 % por classe autorizada |
| P1-7 (F07) | Chat e visão com números não verificados | Números inventados apresentados como `completed` | Marcar `unverified` ou encaminhar para o motor | 0 € | 2 pd | P0-2 | Nenhum número de saída sem origem ou marca |
| P1-8 (F22) | Modelos pequenos | Teto de qualidade | B4 e router híbrido | ≈ 500 € | 5 pd | B4 | Router por tarefa documentado com dados |
| P1-9 (F03) | O orquestrador ignora `models`/`scopes` | Contorno do plano | Passar a chave ao orquestrador e validar em cada passo | 0 € | 1 pd | — | A sonda G devolve 403 ou só pede `aurora-fast` |

## P2: fiabilidade e manutenção

| ID | Causa | Impacto | Solução | Custo | Esforço | Dependências | Critério de aceitação |
|---|---|---|---|---|---|---|---|
| P2-1 (F13) | Harnesses com caminhos fixos e ficheiros ausentes; sem CI | Regressões silenciosas | Runner único (`pytest`), fixtures no repositório, CI em Linux e Windows | 0 € (CI gratuito/incluído) | 5–8 pd | — | Uma única ordem executa tudo num clone limpo; CI verde |
| P2-2 (F06) | Porta do Ollama fixa (`main.py:43`, `lab_v6.py:40`) | Core DEGRADED noutra porta | Ler `AUA_OLLAMA_PORT` | 0 € | 0,5 pd | — | Supervisor 52/52 com Ollama noutra porta |
| P2-3 (F16) | 13 routers de laboratório montados sempre | Superfície e chamadas à Internet desnecessárias | Montar só com `AURORA_LAB=1` | 0 € | 1 pd | — | Mapa de rotas de produção só com as rotas usadas |
| P2-4 (F17) | Três sistemas de memória, quatro tokenizadores, gateway legado | Manutenção cara, comportamentos divergentes | Consolidar; arquivar `gateway/` | 0 € | 5–10 pd | P2-1 | Uma implementação de cada; testes passam |
| P2-5 (F20) | Respostas inteiras em buffer | Sem streaming real; pico de memória | Streaming de tokens com validação incremental | 0 € | 3 pd | P1-2 | TTFT < 1 s em B3 |
| P2-6 (F23) | Sandbox WASI sem prazo em tempo real; truncatura silenciosa | Bloqueio do processo anfitrião | Prazo por epoch interruption; aviso de truncatura | 0 € | 1 pd | — | Teste de timeout passa |
| P2-7 (F26) | Documentos de estado contraditórios | Decisões com base em dados históricos | Estado gerado pelo CI | 0 € | 1 pd | P2-1 | Um único documento de estado coerente |

## P3: higiene

| ID | Causa | Impacto | Solução | Custo | Esforço | Dependências | Critério de aceitação |
|---|---|---|---|---|---|---|---|
| P3-1 (F14) | `SystemRoot`/PowerShell em `rc_audio`/`rc_creative` | Falha em Linux | Ramo Linux ou skip explícito | 0 € | 0,5 pd | — | Laboratório 101/101 em Linux (ou skip documentado) |
| P3-2 (F15) | `op_status` só procura `.exe` | Estado falso em Linux | Reutilizar `_exe()` | 0 € | 0,2 pd | — | `op_status` correto em Linux |
| P3-3 (F18) | `frac()` sem limite; `science.eval` fora de `ISOLATED` | 7 s de CPU por pedido | Limitar expoente e dígitos; isolar | 0 € | 0,5 pd | — | `'1e10000000'` → 400 em < 50 ms |
| P3-4 (F19) | Nome de ficheiro não sanitizado no `Content-Disposition` | Cabeçalho malformado | Sanitização e `filename*` em RFC 5987 | 0 € | 0,3 pd | — | Teste com aspas e CRLF |
| P3-5 (F24) | Pesquisa vetorial por força bruta | Lenta com volume | pgvector na arquitetura alvo | 0 € | incluído em P1-3 | P1-3 | p95 < 200 ms com 100 k vetores por organização |
| P3-6 (F25) | Falta a licença do `qwen3-vl` | Risco jurídico | Adicionar e rever todas as licenças | 0 € | 0,2 pd | — | `config/licenses` cobre todos os modelos do manifesto |
| P3-7 | `on_event` obsoleto no FastAPI | Aviso e futura quebra | Migrar para `lifespan` | 0 € | 0,3 pd | — | Sem avisos de obsolescência |

## P4: evolução futura (preparar, não implementar)

| ID | Causa | Impacto | Solução | Custo | Esforço | Dependências | Critério de aceitação |
|---|---|---|---|---|---|---|---|
| P4-1 | Sem catálogo de motores e modelos | Cada capacidade nova exige mexer no Gateway | Registo versionado de motores e fornecedores com esquema | 0 € | 5 pd | P1-3, P1-4 | Novo motor adicionado sem alterar o Gateway |
| P4-2 | Só Ollama local | Sem visão, voz, vídeo, 3D nem modelos grandes | Router de fornecedores (local / alugado / API) por política | Variável (API) | 5–8 pd | P1-8 | Fornecedor trocado por configuração; custo registado |
| P4-3 | Tarefas longas só em memória | Vídeo, 3D e agentes não cabem num pedido síncrono | Lane assíncrona com fila persistente e webhooks | 0 € | 5 pd | P1-3 | Tarefa sobrevive a reinício |
| P4-4 | Sem API comercial pública | Não há venda a terceiros | Portal de chaves, documentação OpenAPI, faturação por uso | ≈ 1–3 k€ (jurídico/pagamentos) | 10–15 pd | P1-4 | Cliente externo integra só com a documentação |

## Sequência sugerida

| Período | Trabalho |
|---|---|
| Semanas 1–2 | P0-1, P0-2, P1-9, P1-5, P2-2 |
| Semanas 3–6 | P1-1, P1-7, P2-1, B3/B4 |
| Meses 2–4 | P1-2, P1-3, P1-4 |
| Meses 3–6 | P1-6 com B1/B2 |
| Depois | P2/P3 contínuo |
