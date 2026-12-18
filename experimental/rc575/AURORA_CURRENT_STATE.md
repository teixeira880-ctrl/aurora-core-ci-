# Estado atual em 2 de dezembro de 2026

O laboratório está em C:/AuroraAPI/experimental/rc575, na branch local lab/rc575. O checkpoint b0a4cab contém 72 scripts anteriores e 6 relatórios históricos. Os hashes SHA-256 estão em baseline/audit.json. O diretório C:/AuroraAPI não tem metadados Git próprios.

## Inventário

- server contém 17 módulos Python que cobrem API e laboratórios de computação, conhecimento, investigação, leitura, evidência, raciocínio, memória e controlo.
- dashboard contém a interface local e respetivos ativos. engines inclui projetos .NET para DWG e IFC.
- learning inclui avaliações, datasets e versões. Foram contados 860 ficheiros nas avaliações históricas. knowledge, library e training concentram conhecimento e material de treino.
- config, deployment, security, logs, backups e tools suportam operação. A raiz de backups contém seis versões de entrada API e dashboard.
- baseline/python-packages.json regista as dependências do Python 3.12.10 utilizado. baseline/ollama-models.json regista os nove modelos locais com os respetivos hashes.
- O HEAD remoto f0ca6f8507bbeb3baa8c48399ec9387b4d519642 tem estrutura de monorepo com apps, docs e experimental. A busca pelos nomes dos ficheiros RC5.7.4 e módulos distintivos da API na árvore remota não encontrou correspondência. A relação de linhagem permanece por confirmar.
- Os módulos versionados de investigação, memória e raciocínio apresentam sobreposição funcional. Antes de consolidar, é necessário mapear rotas, dependências e consumidores ativos.

## Baseline RC5.7.4E

Foram reproduzidos 10 testes do módulo RC5.7.4E, 12/12 casos anteriores e 14/14 casos novos, incluindo as verificações simbólicas e FTCS em laboratório. O relatório histórico contém 28 tentativas com motivo de paragem stop e confirma o hash do relatório predecessor. A reprodução determinística usou zero chamadas novas. A contagem acumulada de 307 testes continua sem protocolo de agregação verificável. A contagem de 677 definições estáticas em todos os 72 scripts tem outro âmbito.

## Reprodução

Na pasta experimental, usar o Python C:/AuroraAPI/.venv-vision/Scripts/python.exe.

- Auditoria do material recuperado com `-B audit_baseline.py`.
- Baseline com `-B baseline/scripts/aurora_rc574e_consensus.py --root . --report baseline/reports/rc574d_1796228129252262500.json`.
- Gerador com `-B rc575_generate.py "tarefa" destino.py`.
- Wasmtime 51.0.0 instalado em .runtime por pip com `--target .runtime wasmtime==51.0.0`. O binário .runtime/python.wasm é o Python WASI 3.12.0 da versão VMware Labs `python/3.12.0+20231211-040d5a6`. O runner verifica o SHA-256 antes de instanciar.
- Testes do laboratório com `-B -m unittest -v`. Avaliação funcional com `-B evaluate_drafts.py`. A geração e a reparação usam criação exclusiva para preservar evidências anteriores.

O inventário baseline/evaluations-inventory.json cobre os 187 relatórios estruturados JSON e JSONL, com hashes, estados e validação de leitura.

## Estado dos milestones

A geração RC5.7.5 e o isolamento RC5.7.5A funcionam no âmbito experimental. Cada série inicial teve 4/9 asserções aprovadas. A correção RC5.7.5B permanece em validação. O modelo alternativo passou 2/3 casos reservados, e a fusão de intervalos continuou a falhar com um iterador vazio após feedback de execução. Os dois contratos inéditos falharam. A admissão de competências na RC5.7.6 depende de corrigir estas regressões e validar noutros casos inéditos.

Os testes de integração locais cobrem o runtime WASI. A aprovação comercial do sandbox e a linhagem do repositório remoto continuam por confirmar.

A avaliação por contratos estruturados em learning/evaluations/rc575b_structured_contracts.json aprovou 1/5 contratos. O avaliador compara publicamente o comportamento observado e usa casos reservados na aceitação. A bateria inicial antecede a alteração que evita reutilizar o código anterior na segunda tentativa e reduz os diagnósticos a categorias conhecidas. A suite local mais recente tem 18 testes aprovados. A RC5.7.5B permanece em validação.

O ensaio híbrido posterior aprovou 5/5 contratos, com 22 testes locais aprovados. A RC5.7.5B passou no âmbito laboratorial descrito em learning/evaluations/rc575b_hybrid.json. Esta evidência abrange cinco contratos de iteráveis finitos e diagnósticos específicos. A RC5.7.6 pode avançar nesse âmbito.

A RC5.7.6 passou no laboratório local. O catálogo SQLite, sob .runtime, guarda código, casos tipados, versão verificadora e proveniência. As cinco competências passaram novamente pelos verificadores antes da admissão. A revogação retira uma versão das pesquisas ativas.

A RC5.7.7 validou um núcleo de diferenciação e integração exatas do interpolante racional, com 115/115 verificações. A cobertura concentra-se em dados polinomiais sintéticos. Faltam benchmarks com referências independentes noutros domínios, incluindo controlo de erro para dados não polinomiais.

## Ciência com limite de erro e API RC5.8

O núcleo científico mede o erro absoluto máximo da interpolação linear por troços com amostras racionais. A garantia depende de limites válidos de curvatura e erro amostral fornecidos pelo utilizador. Os 28 casos adicionais com referências analíticas e abstenção passaram.

A API v1 experimental responde em 127.0.0.1. As rotas POST /v1/science/interpolant e POST /v1/science/bounded usam o token de ciência. GET /v1/skills/{id} usa o token de memória. GET /v1/health informa a versão. As rotas de memória devolvem competências ativas e os dados de validação. A execução de código gerado continua dentro do fluxo laboratorial WASI.

Para repetir os testes, usar o Python do projeto com -B -m unittest -v. O módulo rc58_api.py recebe o caminho da base SQLite e a opção --port. As variáveis AURORA_LAB_SCIENCE_TOKEN e AURORA_LAB_MEMORY_TOKEN devem conter tokens distintos. O servidor é experimental, com permissões por rota e sem identidade multiutilizador.

O benchmark local RC5.9 em learning/evaluations/rc59_api_smoke.json aprovou 43/43 pedidos. Ainda faltam as baterias globais de investigação, programação, ferramentas, raciocínio e multimodalidade, além das medições de recursos e robustez da versão final.

## Programação e investigação na RC5.9

A bateria de programação passou 3/3 tarefas e 27/27 casos, com rascunhos e hashes guardados em learning/evaluations/rc59_programming. Repetir a verificação sem Ollama com -B benchmark_rc59_programming.py --replay learning/evaluations/rc59_programming. Trata-se de funções locais isoladas. Faltam avaliações de projetos completos, bases de dados e fluxos de manutenção de código.

A investigação recupera excertos verificáveis dos ficheiros previamente selecionados pelo operador. A pesquisa é lexical e requer todos os termos na mesma linha. A API ativa POST /v1/research/search quando iniciada com --research-source e AURORA_LAB_RESEARCH_TOKEN distinto. A rota aceita query e limit e devolve citações com identificador, hash do texto UTF-8 sem BOM e intervalo de caracteres do texto decodificado. O conjunto de duas fontes locais passou 11/11 verificações. A avaliação de síntese crítica e diversidade de fontes fica pendente.

## Agentes de laboratório

O CLI rc_agent_local.py usa uma base SQLite, um proprietário e âmbitos configurados pelo operador. O comando propose usa Ollama para sugerir um plano. Submit valida e guarda o plano e advance executa um número limitado de etapas. Inspect devolve a definição e os eventos auditáveis. O exemplo reproduzível está em learning/evaluations/agent_demo_plan.json.

A execução atual liga ciência, pesquisa e leitura de competências. Cada ferramenta é local e só de leitura. As etapas são serializadas por transação e os limites de execução incluem oito etapas, duas tentativas por etapa e cinco segundos entre verificações do orçamento temporal. Um processo interrompido pode repetir uma leitura anterior ao commit. O proprietário e os âmbitos são declarações do operador local. A identidade comercial, a delegação multiagente, os efeitos externos e a avaliação em tarefas longas continuam pendentes.

## Leitura de imagens e tabelas

rc_vision.py recebe uma imagem PNG ou JPEG selecionada pelo operador e uma pergunta. O modelo Ollama local devolve uma observação ou abstenção. Os resultados guardam hashes dos bytes originais e da imagem enviada ao modelo, recorte, dimensões e identificação do modelo. O input é limitado a 5 MiB e quatro megapíxeis. A observação do modelo precisa de ser verificada quando usada como evidência.

rc_ocr.py usa Tesseract local para extrair palavras, caixas e confiança em imagens recodificadas. Os ensaios de etiqueta e tabela usaram recortes indicados pelo operador. rc_table.py calcula agregados exatos em CSV UTF-8 e indica o hash da fonte e as linhas físicas correspondentes, inclusive células multilinha. A suite local passou 59 testes.

O segundo ensaio visual passou 5/5 casos sintéticos com resposta textual. O modo textual é o predefinido da ferramenta visual. O esquema JSON continua disponível para comparação. A validação não abrange ainda fotografias ou documentos reais, desenhos técnicos, áudio ou vídeo.

## PDF e pesquisa com proveniência

rc_pdf.py extrai texto nativo por página num subprocesso PDFium com prazo e limites de entrada, páginas e saída. Em modo auto, aplica OCR a páginas sem texto nativo. O modo always preserva os dois canais em páginas mistas. O modo off permite inspeção de texto nativo apenas. O processamento continua local, em ficheiros selecionados pelo operador. O subprocesso limita a duração e o volume do trabalho. A proteção contra documentos hostis ainda precisa de isolamento de privilégios.

rc_pdf_search.py pesquisa nos canais selecionados e devolve citações com número de página e hash do PDF. Para citações OCR, preserva a imagem de referência por hash e as caixas das palavras. O relatório indica as páginas pesquisadas e se a seleção inclui todas as páginas. O fixture de quatro páginas e o benchmark reproduzível estão em learning/evaluations.

## Aurora Creative e áudio/vídeo

O CLI rc_creative.py recebe o storyboard, sintetiza a narração através do Windows e compõe o MP4 com FFmpeg. O ensaio produziu seis cenas, 306 segundos, 960 × 540, com 13,078 segundos de renderização na máquina local. O verificador descodificou ambas as faixas e encontrou 306,000 segundos de imagem e 306,005 segundos de áudio. O vídeo local e os elementos intermédios estão em .runtime/creative-field-notes-v2. O manifesto e o storyboard ficam no checkpoint Git.

rc_audio.py transcreve WAV PCM16 mono em inglês dos EUA e devolve segmentos, posição temporal, confiança e hash. O ensaio usou três clipes sintetizados e silêncio. rc_video.py amostra um fotograma do MP4 num timestamp indicado e associa a observação visual a um hash do ficheiro. A validação atual não cobre transcrição de gravações reais, reconhecimento em português, interpretação temporal contínua, edição generativa de imagem ou vídeo, nem distribuição comercial.

O laboratório usou o FFmpeg 7.1 do pacote imageio-ffmpeg 0.6.0 instalado em .runtime/media, com GPL ativada e libx264 para o ensaio. A redistribuição do binário, os codecs e os termos das vozes devem ser avaliados antes de qualquer empacotamento comercial.

## Aplicações geradas com persistência

O laboratório de empréstimos executa dois módulos Python gerados, policy e app, num convidado WASI. Uma API em 127.0.0.1 expõe GET /v1/state e POST /v1/actions com token único de operador. O anfitrião controla a transação e a revisão SQLite, valida a capacidade do catálogo e confirma que a alteração proposta corresponde à ação. A revisão do código fica associada à base de dados. Uma versão diferente exige uma base nova ou um processo de migração ainda por desenvolver.

O código gerado recebe apenas o estado e a ação em JSON. A API, a base SQLite e os controlos de transação são código confiável do laboratório. A API pode ser ensaiada com benchmark_lending.py e um destino novo. O caso de empréstimos ainda não representa geração de interface gráfica, alteração autónoma de repositórios ou aplicação comercial multiutilizador.

O backend de referência com política revista passou 15 cenários e 48 operações de ponta a ponta, incluindo reinício do servidor, devolução, capacidade e revisões concorrentes. A versão original do modelo passou 8/15 no anfitrião final. As variantes posteriores de geração local ainda não cumprem o contrato. Os resultados da referência revista e da geração autónoma mantêm proveniências explícitas.

## Aurora Studio local

O protótipo em studio/ é servido por rc_studio.py apenas em 127.0.0.1. Usa quatro tokens distintos do operador, configurados nas variáveis AURORA_LAB_PROJECT_TOKEN, AURORA_LAB_SCIENCE_TOKEN, AURORA_LAB_RESEARCH_TOKEN e AURORA_LAB_MEMORY_TOKEN. A página recebe os tokens no diálogo de acesso e retém-nos somente na memória do separador. A opção --state-dir escolhe a pasta de estado do laboratório. A opção --skills-db permite reutilizar a base de competências previamente validada.

A interface suporta empréstimo e devolução em estado persistente, cálculo exato, pesquisa com citações e consulta de competências. O ensaio de browser iniciou um servidor temporário com estado isolado, validou os quatro fluxos e confirmou o layout móvel sem deslocamento horizontal. Conversa, programação, agentes, carregamento de documentos, Creative, gestão de modelos e telemetria ainda aguardam integração no Studio. Identidade e isolamento multiutilizador continuam pendentes.

## Identidades e recuperação local

O modo local opcional --identities de rc_studio.py usa a base de identidades criada por rc_identity.py. O operador local pode provisionar, rodar ou revogar credenciais aleatórias de 32 bytes codificadas em base64url. Cada identidade recebe apenas os âmbitos solicitados. O serviço separa empréstimos e competências em bases por identidade e apresenta uma autenticação única no navegador. A base de identidades guarda hashes, prazos e histórico de revogação. O modo anterior com tokens por âmbito continua disponível.

rc_workspace_backup.py copia as bases SQLite de um espaço para um destino novo e produz um manifesto com hashes. O restauro confirma identidade, hashes e integridade SQLite antes de disponibilizar um espaço novo. A base de credenciais fica fora da cópia. O ensaio restaurou empréstimos e competências num diretório diferente, usando a base de identidades existente. Os snapshots são consistentes por base. A recuperação conjunta de várias bases, autenticação federada, backups externos, faturação e governação comercial continuam pendentes.

## Conversa e planos no Studio

As identidades podem receber os novos âmbitos chat e agents. Conversa guarda histórico SQLite por espaço, aceita texto e usa Qwen3 local com contexto limitado aos quatro turnos mais recentes. A revisão protege as gravações concorrentes, e o serviço volta a verificar a credencial antes de guardar uma resposta. A interface mostra os 20 turnos mais recentes, com um máximo de 500 turnos guardados por espaço.

Planos propõe passos via Ollama exclusivamente no catálogo autorizado. Guardar um plano só persiste a definição. Cada pedido de execução avança uma etapa no executor auditado e verifica os âmbitos da identidade. É possível retomar pelo identificador. O Studio aceita até oito ligações em tratamento e uma inferência por vez neste protótipo. A delegação entre agentes, sessões de conversa múltiplas, eliminação de históricos, capacidade sustentada e isolamento de serviço comercial continuam pendentes.

O manifesto de cópia de espaço passa a incluir as bases de conversa e planos quando existem. A recuperação foi verificada em espaço novo com a identidade existente, sem incluir credenciais no snapshot.

## Delegação entre especialistas — Multi-Agent V1

A exportação do Acer contém alterações posteriores ao checkpoint b4c27e8, incluindo programação no Studio. Os relatórios históricos studio_code_live.json (3/3), studio_code_browser.json (15 verificações listadas) e workspace_backup_code.json (12/12) foram inspecionados, mas não reproduzidos integralmente neste ambiente.

O protótipo Multi-Agent V1 usa o Qwen3 local com uma chamada de coordenação e chamadas separadas por especialista. O catálogo limitado inclui ciência, pesquisa e leitura de competências. Só propõe tarefas independentes entre especialistas; as referências internas de cada subplano são preservadas. O plano conjunto conserva a atribuição por papel, respeita os âmbitos da identidade e exige revisão, gravação e autorização individual de cada etapa. A recuperação reutiliza a base de planos existente, sem migrações.

A integração controlada passou 15 novos testes e 15 regressões, com HTTP, ferramentas de pesquisa e ciência, SQLite, cópia/restauro e recusa após revogação. O harness de quatro casos passou com respostas simuladas (8 chamadas controladas); não constitui evidência de inferência real. A validação integral foi bloqueada pela ausência de Wasmtime, python.wasm e ambiente Windows; o navegador deste ambiente recusou a navegação local. A inferência real, a interface em navegador e as dependências entre especialistas continuam por validar. A avaliação fica em learning/evaluations/multiagent_controlled_v1.json. Não há integração comercial, treino de pesos, nem alteração de produção.

## Kaggle Lab — 04/12/2026

Implementação isolada em `research/kaggle_lab/`, branch `research/kaggle-lab`, a partir de `ac6ce63`. Conta Kaggle `construpilotportugal` confirmada por navegador; painel com GPU 00:00/30 h e TPU 00:00/20 h, telefone não verificado. Os termos ativos (22/06/2025, secção 3) limitam uso a pessoal e não comercial. A execução destinada à ConstruPilot fica bloqueada no código até revisão de autorização escrita do fornecedor. Não foi criado notebook remoto nem credencial, e não houve treino GPU, inferência antes/depois ou publicação.

Há gerador de dados sintéticos (200/24/12), notebook QLoRA Qwen3-4B, juiz estrito, retoma com hashes, cliente oficial para transferência privada, staging de adaptadores e comandos PowerShell. Validação local: 15 testes aprovados, incluindo 36 comparações do motor existente de betão com oráculo Fraction. Não houve execução CUDA, retoma de otimizador real ou teste Windows. O modelo textual não lê plantas raster; corpus especializado e revisão independente de engenharia continuam pendentes. Ver `../../research/kaggle_lab/README.md`.
