# AURORA KAGGLE LAB

Estado em 04/12/2026: **implementação experimental preparada; execução no Kaggle bloqueada pelos termos de utilização**. Não há treino GPU, modelo treinado, notebook remoto, token Kaggle ou ligação OAuth a repositórios privados configurados. Nenhum resultado de inferência foi produzido. Custo contratado: 0 €. Não foi alterado código de produção nem a branch `main`.

## Bloqueio confirmado

A conta `construpilotportugal` está criada e autenticada com Google. Nas definições foram observados GPU `00:00 / 30 hrs`, TPU `00:00 / 20 hrs`, e telefone ainda não verificado. Estes valores descrevem aquela observação; não são garantia de disponibilidade de hardware nem uma consulta automática permanente.

Os [termos ativos do Kaggle](https://www.kaggle.com/terms), versão de 22/06/2025, secção 3, limitam o serviço a uso pessoal e não comercial. A finalidade pedida é desenvolver a Aurora para a ConstruPilot. Falta autorização escrita do Kaggle para esse uso. Mudar o nome para investigação ou usar dados sintéticos não resolve a finalidade comercial. O controlo `provider-policy.json` bloqueia o lançamento antes de importar dependências GPU ou transmitir código. A confirmação do utilizador não substitui uma exceção do fornecedor.

Antes de desbloquear, rever a autorização escrita aplicável ao projeto ou novos termos. Não criar contas adicionais, contornar quotas, ligar faturação Google Cloud, usar BigQuery/GCS pagos ou automatizar mecanismos contra inatividade. Não foram pedidos documentos de identidade nem gerados segredos nesta execução.

## Conteúdo implementado e limites

| Área | Implementação | Validação efetivamente feita |
|---|---|---|
| Isolamento | Branch `research/kaggle-lab`, pasta própria, sem alterações de configuração de produção | Privacidade do repositório e SHA da base confirmados pelo GitHub |
| GitHub → Kaggle | Cliente oficial Kaggle com upload explícito de dois ficheiros, notebook autocontido, `is_private=true` | Testes de rejeição de ficheiros adicionais, destinos e visibilidade; sem transmissão real |
| Qwen3-4B | QLoRA NF4, LoRA rank 8, uma GPU, batch 1, acumulação 4, 20 passos | Código compilado; execução CUDA e compatibilidade conjunta das bibliotecas pendentes |
| Dados | 200 exemplos de treino, 24 de desenvolvimento, 12 de teste | Geração reproduzível, hashes, grupos geométricos sem sobreposição |
| Qualidade | Originais sintéticos, proveniência e direitos explícitos, sem dados de clientes | Revisão por engenheiro e corpus real diversificado pendentes |
| Antes/depois | Juiz JSON estrito, argumentos exatos, resultados por categoria e latência | Juiz testado; contagens antes/depois permanecem nulas |
| Motores | Bridge local para `server/compute.py::concrete_volume` | 36 comparações com oráculo `Fraction`, incluindo 240 m² × 18 cm + 7% |
| Checkpoints | Trainer completo, hashes de ficheiros, configuração/revisão/dados compatíveis | Recuperação de seleção e deteção de corrupção testadas com fixtures; reinício de treino real pendente |
| Exportação | `safetensors`, manifesto, descarga oficial CLI e staging separado | Integridade, rejeição de caminhos extra e recusa de substituir candidatos testadas com fixtures |
| Quotas | Observação datada, recusa se >1 h, insuficiente ou futura; reserva de 15 min | Validação testada; contador do Kaggle confirmado visualmente |
| Acer | PowerShell, ambiente virtual próprio, cliente oficial fixado | PowerShell não foi executado em Windows neste ambiente |

O benchmark é independente dos exemplos de treino e o oráculo do motor é uma implementação matemática separada. Não existe ainda avaliação externa independente por um especialista. Os 12 casos são uma bateria inicial de aceitação, não uma certificação de engenharia.

## Arquitetura e segurança

Base analisada: `ac6ce63eefdf0bcf00bd31aa73980d66454ba0aa`. Foram lidos README, AGENTS, arquitetura, estado experimental, registo de capacidades, orquestrador e motor de betão. A Aurora usa Core/Guardian em 8000, Unified API em 8001, worker em 8002, Supervisor em 8090 e Ollama em 11434. Este laboratório não arranca nem contacta esses serviços. O bridge importa apenas a função pura do motor existente.

No registo de capacidades, IFC/DWG são inventários experimentais e `plans.interpretation` não está implementado. O Qwen3-4B é textual. O treino inicial cobre extração de argumentos, unidades, propriedades BIM descritas em texto, pedidos de informação e abstenção. **Não lê pixels de plantas, não determina escala a partir de imagens, não aprova estruturas e não autoriza medições reais.** Visão exige um modelo multimodal, plantas com direitos de uso e cotações verificadas por pessoas; essa experiência não foi implementada nem validada.

O notebook exportado contém apenas cinco ficheiros selecionados do laboratório e dados sintéticos gerados no runtime. O código proprietário dos motores permanece no Acer. Não se clona `aurora-core` no Kaggle e não se coloca um token GitHub em notebooks, URLs, datasets ou variáveis de notebook. O cliente oficial usa o armazenamento de credenciais local do Kaggle; nunca se deve colocar o token neste repositório. Não existe GitHub Action a consumir minutos ou a lançar GPU automaticamente.

`import_adapter` verifica os ficheiros exportados e copia-os para um candidato separado. Não carrega pickle, não instala código, não altera os modelos ativos, `Modelfile`, portas ou manifesto de produção. Os hashes detetam corrupção; não provam autenticidade se alguém controlar também o manifesto. Importar apenas resultados da própria execução privada. Um adaptador PEFT não é um GGUF nem um modelo Ollama: a conversão, avaliação local e eventual promoção são etapas futuras separadas.

## Comandos no Acer

Utilizar um checkout separado para preservar alterações locais. Com Git e GitHub CLI já instalados e autenticados:

```powershell
gh repo clone angelocunha95-cell/aurora-core AuroraKaggleLab
Set-Location AuroraKaggleLab
git switch research/kaggle-lab
Set-Location research\kaggle_lab
.\AURORA_KAGGLE.ps1 -Action Setup
.\AURORA_KAGGLE.ps1 -Action Test
```

Estes comandos não iniciam a Aurora em produção. `Setup` instala apenas a CLI no ambiente virtual próprio. Se houver restrições locais a scripts PowerShell, executar os comandos Python equivalentes abaixo em vez de alterar a política global.

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install kaggle==2.2.5
.\.venv\Scripts\python.exe -B -m unittest discover -s tests -v
.\.venv\Scripts\python.exe lab.py data .runtime\data
.\.venv\Scripts\python.exe lab.py build .runtime\notebook
```

O notebook construído sem observação de quotas não executa treino. As operações de lançamento abaixo estão **bloqueadas** até revisão da autorização do Kaggle. Os parâmetros de horas devem vir do painel autenticado naquele momento, não dos números desta documentação.

```powershell
# Depois da autorização do fornecedor e de autenticação local na CLI:
# Introduzir os valores reais do painel; não existe valor predefinido.
$GpuRestante = [double](Read-Host 'Horas GPU restantes no painel Kaggle')
$TpuRestante = [double](Read-Host 'Horas TPU restantes no painel Kaggle')
.\AURORA_KAGGLE.ps1 -Action Quota -GpuHours $GpuRestante -TpuHours $TpuRestante
.\AURORA_KAGGLE.ps1 -Action Prepare -KaggleUser construpilotportugal -RunName smoke-001
.\AURORA_KAGGLE.ps1 -Action Push -KaggleUser construpilotportugal -RunName smoke-001
.\AURORA_KAGGLE.ps1 -Action Status -KaggleUser construpilotportugal
# Só depois de o Kaggle confirmar execução concluída:
.\AURORA_KAGGLE.ps1 -Action Fetch -KaggleUser construpilotportugal -RunName smoke-001
```

O último comando descarrega os resultados para `.runtime` e copia apenas a exportação verificada para `%LOCALAPPDATA%\AuroraLab\candidates\smoke-001`. Não ativa o candidato. As credenciais CLI, eventual telefone/OTP e criação de credenciais persistentes devem ser tratados pelo fluxo seguro do serviço. Não são necessários para os testes locais.

## Treino e recuperação, depois de permitido

O notebook usa PyTorch >=2.6 da imagem Kaggle e instala versões fixadas de Transformers/PEFT/bitsandbytes. Resolve o SHA imutável do modelo antes da carga e regista versões e dispositivo. Não usa código remoto do modelo, serviços de inferência pagos, W&B, Hub upload ou publicação. TPU não é usada por esta implementação CUDA/bitsandbytes. A presença de duas T4 não soma automaticamente VRAM; a experiência usa uma GPU.

O treino mascara os tokens do prompt, treina apenas a resposta e recusa truncagem. Guarda checkpoints a cada cinco passos com otimizador, scheduler e estado do Trainer; conserva dois. O limite configurado de 45 minutos é verificado entre passos e casos de avaliação; não é um limite rígido para transferências, inicialização CUDA ou uma operação individual. A CLI limita a duração das chamadas locais. O limite de sessão do próprio Kaggle continua a aplicar-se.

1. Guardar a versão privada com outputs antes de terminar. Checkpoints que só existem no disco de uma sessão perdida podem perder-se; não há garantia de recuperação de um crash anterior à persistência.
2. Na sessão seguinte, anexar o output privado da execução anterior. Confirmar no painel o caminho real do diretório `aurora_run`.
3. Na última célula definir `resume_root` para esse caminho, manter configuração e dados, escolher um novo diretório `output` e novo identificador da execução. `validate_resume` seleciona o último checkpoint completo com hashes válidos. A retoma conserva a revisão original do modelo.
4. Não retomar checkpoints de terceiros: o estado do otimizador contém ficheiros PyTorch. As verificações pressupõem a origem privada controlada pelo operador.

Os resultados reais ficarão em `run.json`, `evaluation.json`, `checkpoints/` e `export/`. Se não houver um `after` real, não existe melhoria medida. Uma pontuação maior nesta bateria pequena não aprova a utilização em obra.

## Fontes verificadas

- [Kaggle Terms, secções 3 e 9](https://www.kaggle.com/terms)
- [Kaggle Notebooks](https://www.kaggle.com/docs/notebooks)
- [Quotas GPU](https://www.kaggle.com/docs/efficient-gpu-usage) e [TPU](https://www.kaggle.com/docs/tpu); a documentação TPU assinala conteúdo de versões antigas, pelo que o painel da conta prevalece.
- [CLI oficial, comandos kernels](https://github.com/Kaggle/kaggle-cli/blob/main/docs/kernels.md); pacote `kaggle==2.2.5` descarregado e assinaturas relevantes inspecionadas sem autenticação.
- [Qwen3-4B](https://huggingface.co/Qwen/Qwen3-4B), modelo textual Apache 2.0; esta licença não elimina as restrições do fornecedor de computação.
- [PEFT e quantização](https://huggingface.co/docs/peft/developer_guides/quantization)
