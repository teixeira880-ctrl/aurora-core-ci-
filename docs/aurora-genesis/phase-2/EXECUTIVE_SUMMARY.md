# Resumo executivo: Aurora Genesis, fase II

## Em resumo
- A fase II tornou a Aurora **mais segura e mais fiel ao que está instalado**.
- **Ainda não está pronta para o público.**
- Nada foi instalado em servidores, nada foi gasto e nada foi publicado.
- Todo o trabalho está no ramo `integration/aurora-genesis-phase2`. A `main` e os ramos dos colaboradores não foram tocados.

## O que mudou
1. **Cada chave só usa o que lhe foi dado.**
   - Vídeo, 3D, imagens, internet, agente e voz verificam a autorização da chave **antes** de fazer qualquer coisa.
   - Antes, estas funções contornavam as regras.
2. **A visão nas conversas faz parte do código.**
   - Antes era um "remendo" aplicado à mão no servidor, que falava diretamente com o modelo sem passar pelos controlos de segurança.
   - Agora passa pelo Core e pelo Guardian.
3. **A identificação de voz e a leitura de DWG também deixaram de ser remendos.**
   - Com isto, nenhuma função do servidor fica de fora do código oficial.
4. **Um modelo novo nunca substitui o atual sem uma pessoa aprovar** (decisão 7).
   - O ciclo noturno volta sempre ao modelo anterior.
   - Para promover a candidata, uma pessoa tem de indicar a impressão digital que vem no relatório dessa noite.
5. **Existe um "modo comercial".** Um interruptor no Gateway desliga o que não pode ser vendido. O serviço de vídeo precisa de um ficheiro de configuração próprio, já preparado mas por instalar. O que fica desligado:
   - o agente do telemóvel;
   - a pesquisa na internet;
   - a identificação biométrica pela voz;
   - componentes com licença incompatível, como o PyMuPDF e o som dos vídeos.
6. **A pesquisa na internet foi refeita com proteções** e continua **desligada** (decisão 4). As proteções:
   - limpeza **parcial** de dados pessoais (e-mails, IBAN, telefones, NIF; nomes e moradas ainda passam);
   - limites de utilização;
   - verificação de citações.

## O que se sabe e o que não se sabe
| Pergunta | Resposta |
|---|---|
| Funciona? | O código passa 604 testes automáticos e os restantes conjuntos. **Nenhuma capacidade foi experimentada com os modelos reais nesta fase**: não havia acesso à GPU nem autorização de custos |
| Quantos utilizadores aguenta? | **Não medido.** |
| Quanto custa por utilizador? | **Não medido.** |
| Podemos vender? | **Ainda não.** O modelo principal ("qwen4") não tem origem nem licença confirmadas, e nenhum componente tem aprovação de licença assinada |
| Está conforme o RGPD e o AI Act? | **Não certificado.** Faltam a eliminação e a exportação completas da conta e a marcação do conteúdo gerado por IA |
| A produção está protegida? | **Ainda não.** O servidor corre o código antigo e tem dois problemas: as autorizações podem ser contornadas, e a troca automática de modelo continua ligada |

## Revisão independente
- Um revisor separado, só de leitura, analisou o trabalho. Encontrou dois defeitos graves e vários menores. Os graves eram:
  - uma forma de ler ficheiros sem autorização;
  - o ciclo noturno podia falhar "aberto".
- Os defeitos graves e quase todos os médios foram corrigidos, com testes que provam a correção.
- A exceção é a limpeza de dados pessoais da pesquisa, que fica em aberto: a pesquisa continua desligada.
- O mesmo revisor voltou a verificar as correções: confirmam-se todas e não há defeitos novos.
- Como a identidade do revisor não pode ser confirmada por terceiros e foi o próprio executor que o lançou, a revisão fica classificada, pela regra do CEO, como **não independente**.

**Veredicto:** a fase II pode tornar-se a referência oficial depois dessa confirmação. **A beta pública fica em NO-GO.**

## Decisões pedidas ao CEO
1. **Já:** parar a troca automática de modelo no servidor.
2. Autorizar comandos **só de leitura** no servidor, para identificar o "qwen4" e fechar o inventário.
3. Autorizar uma máquina GPU de ensaio, com custo, para testar com modelos reais e medir capacidade e custos.
4. Aprovar as licenças uma a uma e decidir o que fazer ao som dos vídeos (MMAudio).
5. Pedir uma revisão humana ou externa antes de qualquer lançamento.

Os detalhes de cada capacidade (o que é, se funciona, como foi testada, se pode ser vendida e o que falta) estão em `CAPABILITY_MATRIX.md`. O veredicto por gate está em `FINAL_VERDICT.md`.
