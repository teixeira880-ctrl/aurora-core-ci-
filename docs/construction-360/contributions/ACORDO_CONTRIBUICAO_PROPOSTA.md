# Proposta de Acordo de Contribuição Profissional (Aurora / ConstruPilot)

> **RASCUNHO TÉCNICO PARA REVISÃO JURÍDICA. NÃO É UM CONTRATO NEM UM PARECER JURÍDICO.**
> Foi preparado pelo executor técnico para que um jurista (Portugal e, se aplicável, França) o reveja, corrija e adapte. Nenhum material profissional entra em produção antes de: (1) revisão jurídica deste texto; (2) assinatura por ambas as partes; (3) registo da referência do acordo em cada contribuição (`agreement` em `aurora_unified/contributions.py`).
> **Não se presume que as contribuições existentes já estejam cedidas ou licenciadas.** As contribuições anteriores ficam bloqueadas, sem uso em produção, até serem expressamente incluídas num acordo assinado (cláusula 9).

Campos entre `[ ]` a preencher pelas partes.

## Partes
- **Empresa:** [denominação, NIPC, sede], titular da plataforma Aurora e do produto ConstruPilot ("Empresa").
- **Contribuidor:** [nome, NIF, qualificação profissional, inscrição na ordem profissional se existir] ("Contribuidor"), a título individual ou em representação de [empresa], conforme a cláusula 2.

## 1. Objeto
O Contribuidor fornece à Empresa conhecimentos e materiais profissionais de construção ("Contribuições"), por exemplo:
- regras e critérios de medição;
- erros frequentes;
- patologias e métodos de execução;
- procedimentos;
- casos reais anonimizados;
- validações de resultados;
- fotografias, esquemas e notas técnicas.

A Empresa usa-os para desenvolver a Aurora e os seus produtos.

## 2. Qualidade em que o Contribuidor atua
- [ ] A título individual: as Contribuições são criação própria.
- [ ] Em representação de [empresa]: a empresa representada assina também e garante os mesmos direitos.

Se o Contribuidor for trabalhador ou prestador de serviços de terceiros, declara que esse terceiro não tem direitos sobre as Contribuições, ou junta a autorização desse terceiro.

## 3. Distinções fundamentais (lê-las antes das cláusulas 4 e 5)
| Conceito | O que é | Neste acordo |
|---|---|---|
| **Propriedade intelectual (titularidade)** | Quem é titular dos direitos patrimoniais de autor ou de outros direitos sobre a Contribuição | Opção A (licença) ou Opção B (cessão), na cláusula 4 |
| **Licença de utilização** | Autorização para usar sem transferir a titularidade | Na Opção A, o Contribuidor mantém a titularidade e concede a licença da cláusula 5 |
| **Direitos de terceiros** | Normas técnicas (por exemplo NP, EN, NF, DTU), documentação de fabricantes, projetos de clientes, fotografias de terceiros, dados pessoais | **Não são cedidos nem licenciados por este acordo.** O Contribuidor só pode entregar o que tem direito a entregar (cláusula 6) |
| **Conhecimento técnico geral** | Factos, princípios de engenharia, métodos de conhecimento comum | Não são apropriáveis. O acordo cobre a **expressão** e a **compilação** concretas fornecidas pelo Contribuidor |

**Direitos morais de autor:** pelo Código do Direito de Autor e dos Direitos Conexos (CDADC), os direitos morais são inalienáveis e irrenunciáveis. O acordo não os transfere. O Contribuidor pode escolher ser ou não identificado (cláusula 7).

## 4. Titularidade (escolher uma opção; decisão das partes, a validar pelo jurista)
- [ ] **Opção A, licença (recomendada pelo executor por ser menos intrusiva):** o Contribuidor mantém a titularidade e concede à Empresa a licença da cláusula 5.
- [ ] **Opção B, cessão:** o Contribuidor transmite à Empresa os direitos patrimoniais sobre as Contribuições identificadas no Anexo I, mediante [contrapartida]. A cessão tem a forma e o conteúdo que a lei exige (CDADC; o jurista confirma os requisitos de forma escrita e de identificação da obra).

Em ambas as opções:
- as **obras derivadas criadas pela Empresa** (motores, algoritmos, testes, perfis de medição, entradas de conhecimento estruturadas, modelos treinados) pertencem à Empresa, sem prejuízo da titularidade do Contribuidor sobre o material original na Opção A;
- os resultados que a Aurora gera para clientes não são obras do Contribuidor.

## 5. Âmbito da licença (Opção A) ou dos direitos cedidos (Opção B)
A Empresa fica autorizada, a título [não exclusivo / exclusivo], [gratuito / oneroso: valor], em [todo o mundo / territórios], por [prazo / duração legal dos direitos], com possibilidade de sublicenciar a prestadores técnicos e clientes na medida necessária ao serviço, a:
1. **utilizar comercialmente** os conhecimentos e materiais autorizados;
2. **incorporá-los na Aurora**: bases de conhecimento, perfis de medição, casos de teste e benchmarks;
3. **adaptá-los e modificá-los**: tradução, reorganização, correção e normalização de unidades e terminologia;
4. **criar motores e algoritmos derivados**, incluindo regras determinísticas, testes, verificações independentes e, se as partes o assinalarem, [ ] **treino ou afinação de modelos de IA**;
5. **usá-los em produtos SaaS** operados pela Empresa ou para ela;
6. **distribuir resultados através de APIs** e de relatórios a clientes, incluindo excertos curtos quando necessários para justificar um resultado, com indicação da fonte.

**Limites:**
- a Empresa não apresenta uma Contribuição como norma, regulamento ou regra universal;
- cada uso mantém o âmbito declarado (país, especialidade, obra) e a menção "experiência profissional individual" ou "prática de empresa". Isto já é imposto pelo código: `basis`, `universal: false`, `binding: false`.

## 6. Garantias do Contribuidor e direitos de terceiros
O Contribuidor declara que:
- as Contribuições são próprias ou que tem autorização para as entregar;
- não inclui:
  - textos de normas técnicas protegidas, salvo citações curtas permitidas por lei;
  - documentação de fabricantes cuja licença o proíba;
  - projetos, desenhos ou dados de clientes sem autorização escrita;
  - **dados pessoais**;
- os **casos reais** estão anonimizados (sem cliente, morada nem pessoas identificáveis) e foram autorizados pelo dono da obra ou do projeto. A referência dessa autorização é registada (`real_case.authorisation`);
- informa a Empresa se souber que algum material está sujeito a sigilo profissional ou contratual.

Se um material de terceiros for necessário, a Empresa obtém a licença diretamente do titular. Este acordo não a substitui.

## 7. Identificação e reconhecimento
- [ ] O Contribuidor deseja ser identificado como autor das Contribuições (nome e qualificação) nos registos internos e [ ] nos relatórios a clientes.
- [ ] O Contribuidor prefere não ser identificado publicamente. Fica identificado apenas nos registos internos de proveniência, que são obrigatórios para a rastreabilidade.

## 8. Responsabilidade técnica
- As Contribuições são conhecimento de apoio. **Não constituem projeto, parecer técnico, termo de responsabilidade nem fiscalização de obra.**
- A Empresa valida cada Contribuição antes do uso em produção: duas revisões por profissionais distintos do autor (estado `expert_reviewed`), testes automáticos e indicação do estado de validação em cada resultado.
- A responsabilidade do Contribuidor limita-se a [dolo ou culpa grave / montante], salvo violação da cláusula 6. A redação final cabe ao jurista.

## 9. Contribuições anteriores a este acordo
Ficam abrangidas **apenas** as listadas no Anexo II e aceites expressamente pelo Contribuidor. As restantes continuam sem uso em produção: no código ficam `unreviewed` e com `production_use: blocked`.

## 10. Confidencialidade e dados
- Informação confidencial da Empresa ou do Contribuidor: [cláusula padrão].
- O tratamento de dados pessoais, se excecionalmente existir, segue o RGPD. Em princípio, as Contribuições **não devem conter dados pessoais**.

## 11. Duração, revogação e efeitos
- Na Opção A, a revogação da licença só produz efeitos para usos futuros. Mantém-se o que já tiver sido incorporado em versões distribuídas e nas obras derivadas, salvo acordo diferente.
- Na Opção B, o regime da cessão é definido pelo jurista.

## 12. Lei aplicável e foro
[Lei portuguesa; foro da comarca de ...]. Se o Contribuidor atuar em França, o jurista avalia se são necessárias cláusulas específicas, por exemplo os requisitos de cessão do Code de la propriété intellectuelle.

## Anexos
- **Anexo I:** lista das Contribuições abrangidas (identificador, tipo, data).
- **Anexo II:** contribuições anteriores expressamente incluídas.
- **Anexo III:** autorizações de terceiros (casos reais, fotografias).

---

### Como o acordo se liga ao código (já implementado na Fase IV)
- `contributions.py`:
  - o campo opcional `agreement` tem a forma `{reference, version, signed_date}`;
  - sem ele, a contribuição fica com `production_use: "blocked: no recorded contribution agreement"` e a licença indica "NO recorded agreement".
- `knowledge_store.review`:
  - recusa **aprovações** de entradas de contribuição sem acordo registado, que ficam `unreviewed`;
  - a rejeição continua possível.
- Teste: `tests/test_omega_contributions.py`.

### Decisões que só o proprietário e o jurista podem tomar
1. Opção A ou B.
2. Exclusividade e contrapartida.
3. Inclusão (ou não) de treino de modelos de IA.
4. Identificação pública do Contribuidor.
5. Lei e foro.
6. Quem assina pela Empresa.
