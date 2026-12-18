# Registo de riscos

| Risco | Evidência | Estado |
|---|---|---|
| Linhagem Git incerta | Instalação sem Git e estrutura remota diferente | Integração pendente de correspondência verificável |
| Cobertura histórica incerta | Total de 307 testes sem manifesto de execução | Baseline reproduzida no âmbito RC5.7.4E |
| Rascunhos semanticamente incorretos | Iteradores vazios, entradas de passagem única e desempate | Casos de contrato em WASI e revisão experimental |
| Execução de código gerado | Runtime Wasmtime com combustível, memória e saída limitados | Provas locais aprovadas. Falta avaliação externa e separação do processo anfitrião para serviço multiutilizador |
| Avaliação manipulável | Rascunho e asserções partilham a instância Python no laboratório | Métricas aplicam-se a rascunhos cooperativos. Validação adversarial exige juiz externo |
| Licenças e recursos comerciais | Modelos e runtime inventariados | Avaliação comercial pendente |
| Validação científica | FTCS aprovado para o contrato laboratorial restrito | Validação externa pendente |
| Limites da interpolação | Casos exatos em polinómios sintéticos | Não generalizar a dados ruidosos, extrapolação ou interpretações de engenharia sem referência e controlo de erro |
| Limites do ensaio HTTP | Métricas mistas em loopback e carga baixa | Medir por operação e concorrência em ensaios separados antes de formular objetivos comerciais |
| Investigação lexical | Correspondência com termos obrigatórios na mesma linha e fontes selecionadas pelo operador | Medir recuperação semântica, cobertura e interpretações sustentadas antes de usar em pesquisa aberta |
| Planos propostos pelo modelo | Foram testados dois objetivos suportados e uma abstenção | Executar com capacidades locais limitadas e alargar a avaliação a objetivos ambíguos, delegação e recuperação prolongada |
| Generalização multimodal | Casos sintéticos de imagem e conversão CSV. OCR em recortes explícitos | Avaliar documentos e fotografias inéditos, layouts reais, áudio e vídeo antes de declarar cobertura multimodal |
| PDFs de origem não confiável | PDFium com prazo em subprocesso e OCR local só em documentos selecionados | Restringir privilégios e recursos do processo antes de expor ficheiros não confiáveis a um serviço comercial |
| Distribuição Creative | FFmpeg de laboratório com GPL ativada e vozes pré-instaladas | Validar licenças de distribuição, codecs e termos das vozes antes do empacotamento comercial |
| Aplicações geradas com estado | Estado validado no anfitrião e transações SQLite persistentes em loopback | Ampliar a avaliação para outros domínios e definir migrações e isolamento multiutilizador |
| Identidades e recuperação | A separação atual abrange espaços SQLite e permissões locais. O restauro pressupõe a base de identidades disponível | Definir recuperação do serviço de identidade, cifragem, auditoria, partilha entre membros e isolamento na infraestrutura comercial |
| Histórico e planos no Studio | As bases do espaço guardam conteúdo e resultados no anfitrião local | Definir retenção, eliminação, exportação e cifragem para o serviço comercial |

## Riscos adicionais — Multi-Agent V1

| Risco | Evidência | Estado |
|---|---|---|
| Parâmetros ou subtarefas inventados | O coordenador e especialistas são modelos de linguagem com a mesma família de pesos | Revisão humana obrigatória; validação semântica geral pendente |
| Consenso aparente | Chamadas por papel não são modelos independentes nem votação formal | Não apresentar a separação de papéis como prova de correção |
| Dependências entre especialistas | A proposta só admite grupos independentes, com referências internas | DAG interagente, revisão de resultados e replaneamento pendentes |
| Inferência e navegador não reproduzidos | Testes de modelos controlados, navegador bloqueado neste ambiente | Executar benchmark real no Acer antes de aprovar a etapa |
| Latência da delegação | Até quatro chamadas sequenciais com orçamento configurado de 240 segundos | Medir capacidade, interrupção e tempos de resposta no Acer; não equivale a limite rígido de execução de processo |

## Kaggle Lab — 04/12/2026

| Risco observado | Controlo e estado |
|---|---|
| Termos restringem uso pessoal e não comercial | Finalidade ConstruPilot: lançamento bloqueado antes de uploads/treino; exige revisão de autorização escrita do fornecedor |
| Quotas e hardware variáveis | Painel observado: GPU 30 h / TPU 20 h sem utilização; registo com validade de 1 h e reserva; sem API de quota inventada |
| Exposição de propriedade intelectual | Notebook autocontido por allowlist, sem clone privado, token GitHub, motores ou dados de clientes; nada enviado ao Kaggle |
| Dataset sintético demasiado estreito | 200/24/12 exemplos, grupos separados; revisão especializada e benchmark externo pendentes |
| Perda de sessão | Checkpoints locais com hashes; só outputs persistidos podem ser retomados; crash antes de guardar versão não está coberto |
| Execução e retoma não ensaiadas em GPU | Testes de seleção/integridade com fixtures; CUDA, otimizador real, compatibilidade e segunda sessão por validar |
| Promoção precipitada | Exportação apenas para candidato PEFT isolado; sem ativação de Ollama/produção; não equivale a GGUF |
| Confundir modelo textual com leitura de plantas | Qwen3-4B sem visão; inventário IFC/DWG não autoriza medições; experiência multimodal distinta |
