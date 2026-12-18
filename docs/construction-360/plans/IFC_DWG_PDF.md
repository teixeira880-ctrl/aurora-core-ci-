# IFC, DWG e PDF vetorial: investigação (Fase III)

**Estado:** investigação e ensaio dos motores existentes. **Nada aqui autoriza medições.** `measurement_authorized=false` mantém-se em todos os caminhos. Não foi criado nenhum motor duplicado.

## Evidência executada em 2026-12-04 (contentor de laboratório, .NET 10.0.115)

**IFC**
- Motor: `engines/ifc` (GeometryGymIFC_Core 26.9.23).
- `dotnet build -c Release`: 0 avisos, 0 erros.
- Executado sobre as 3 fixtures do repositório. Todas devolveram `state: DECLARED_RECORDS_MATCHED`, `ifc_release: IFC4`, `missing_records: 0` e `type_mismatches: 0`.

| Fixture | Registos | Sólidos extrudidos | Relações de vazio | geometry_validated | opening_geometry_verified | measurement_authorized |
|---|---|---|---|---|---|---|
| aurora_test.ifc | 19 | 0 | 0 | false | false | false |
| aurora_opening_test.ifc | 32 | 2 | 1 | false | false | false |
| aurora_3d_test.ifc | 25 | 1 | 0 | false | false | false |

**DWG**
- Motor: `engines/dwg` (ACadSharp 3.8.35, licença MIT, texto em `ae894b0:docs/aurora-omega/licenses/texts/acadsharp__code-text.txt`).
- `dotnet build -c Release`: 0 avisos, 0 erros.
- **Não existe nenhuma fixture DWG no repositório** e o ezdxf não escreve DWG. Por isso, o motor DWG **não foi executado** nesta fase.

## Caminho proposto (por fazer, por esta ordem)

### 1. IFC: quantidades com duas proveniências que nunca se misturam
- **(a) Quantidades declaradas no ficheiro** (`IfcElementQuantity`, conjuntos `Qto_*`):
  - são valores exportados pela ferramenta de autor;
  - classe de evidência `professional_declared` (ou `document`), com a referência da entidade;
  - não são medição da Aurora.
- **(b) Geometria calculável exatamente:**
  - `IfcExtrudedAreaSolid` com `IfcRectangleProfileDef`: área do perfil × profundidade;
  - composição das `IfcLocalPlacement`;
  - subtração de `IfcOpeningElement` por `IfcRelVoidsElement`.
- **(c) Comparação (a) vs (b):**
  - qualquer diferença acima de uma tolerância declarada é sinalizada;
  - nada é corrigido automaticamente.
- **Pré-requisitos ainda por cumprir no motor:**
  - `spatial_transforms_verified`;
  - `opening_geometry_verified`;
  - `unit_validation_complete`.

  Todos estão `false` nas fixtures.
- **Licença por confirmar:** o texto da licença do GeometryGym **não está** entre os textos versionados em `ae894b0`. Tem de ser obtido e verificado antes de qualquer aprovação.

### 2. DWG: sem novo analisador
- Caminho: o ACadSharp lê o DWG; o worker escreve um DXF equivalente; esse DXF passa no `plans_dxf_analysis.py` já existente, com os mesmos papéis de camadas declarados e a mesma confirmação humana.
- Isto evita duplicar a análise.
- Falta uma fixture DWG **autorizada** (criada pelo proprietário numa ferramenta CAD, ou um caso real anonimizado) para testar a equivalência DWG → DXF.

### 3. PDF vetorial
- O worker PDFium existente (`experimental/rc575/rc_pdf_worker.py`) só extrai texto e faz render.
- Os segmentos de caminho dos objetos de página estão disponíveis na API do PDFium, mas um PDF **não tem unidades de desenho fiáveis**.
- **Regras para qualquer implementação:**
  - a escala é declarada pelo utilizador;
  - uma cota de calibração é confirmada por uma pessoa;
  - todas as outras medidas são verificadas contra essa calibração;
  - nenhuma dimensão é inferida a partir de texto não associado.
- Até lá, o PDF serve apenas para leitura de texto com página e proveniência (`documents.pdf`, `knowledge_store.py`).

## O que já é funcional na Fase III (DXF)
`plans.dxf.analysis` (ver `plans_dxf_analysis.py` e os testes `test_omega_plans_analysis.py`) cobre:
- camadas, polilinhas e contornos de divisões;
- paredes a partir de pares de linhas, com espessura declarada;
- vãos a partir de blocos (largura do bloco; altura **nunca** inferida);
- cotas medidas pelos pontos de definição;
- coerência texto/geometria e erros de escala de estilo de cota (DIMLFAC);
- associação cota–elemento com tolerância declarada;
- validação de unidades.

O fluxo v2 (`c360_flow_v2.py`) liga esta análise à confirmação humana e aos motores de medição e quantidades.

## Fase V (2026-12-05): o IFC passa a medir espaços (`plans.ifc.spaces`, experimental, não ligado a nenhuma rota)
- **Implementação:** `aurora_unified/plans_ifc.py`, só biblioteca padrão e aritmética exata. Lê o texto STEP do IFC e, para cada `IfcSpace`, ou mede ou abstém-se com uma razão. Executado no contentor de laboratório.
- **O que mede:**
  - um único `IfcExtrudedAreaSolid` vertical, com perfil retângulo ou contorno de segmentos retos (`IfcPolyline` ou `IfcIndexedPolyCurve` sem arcos);
  - unidades SI.
- **Como calcula:** área, perímetro e volume vêm do **motor de divisões existente** (`construction_math.room`), o mesmo do DXF. Nenhum cálculo foi duplicado.
- **Pé-direito:** a profundidade da extrusão é só uma **candidata** a pé-direito e exige confirmação (`to_room_request` recusa-a sem confirmação).
- **Quantidades declaradas:** as quantidades `Qto_*` são lidas com a sua própria unidade e comparadas com as calculadas da mesma natureza (bruto com bruto). Uma diferença acima de 0,5 % é **assinalada, nunca corrigida**.
- **Abstém-se** (por espaço) em:
  - arcos;
  - vazios no perfil;
  - extrusões ou posicionamentos não verticais;
  - `IfcMappedItem`;
  - sólidos recortados, Brep ou com vários itens;
  - referências cíclicas;
  - grafos de entidades malformados.
- **Abstém-se** (ficheiro inteiro) em:
  - unidades imperiais ou em falta;
  - esquema não verificado (só IFC2X3, IFC4 e IFC4X3_ADD2 são aceites);
  - ficheiro truncado;
  - mais de 64 MiB ou mais de 1 000 000 entidades.
- **Oráculo externo** (o autor do analisador não é o oráculo):
  - Os ficheiros de `ifc_fixtures/` são **serializados pelo IfcOpenShell 0.9.0.post1** (LGPL-3.0-or-later). É usado **só em desenvolvimento**, não é dependência do produto e não é distribuído. O gerador é `make_fixtures.py`.
  - Os valores esperados vêm do **seu núcleo geométrico (OpenCASCADE)** (`oracle.json`).
  - As posições dos atributos foram extraídas dos esquemas EXPRESS desse pacote (`ifc_schema_attributes.json`) e são verificadas no teste.
  - Os ficheiros de exemplo da buildingSMART **não foram usados**: estão sob "Copyright © buildingSMART", sem licença de redistribuição.
- **Resultados nas fixtures geradas** (`tests/test_plans_ifc.py`, 14 testes):
  - **51 de 51 espaços coincidem com o núcleo** em área, perímetro, volume e altura (diferença inferior a 10⁻⁶). Inclui:
    - 40 espaços aleatórios em milímetros, com rotações arbitrárias em Z;
    - IFC2X3, IFC4 e IFC4X3_ADD2;
    - arestas diagonais e um contorno no sentido horário.
  - 5 de 5 abstenções têm a razão exata, e o ficheiro em pés abstém-se por inteiro.
  - **Quantidades declaradas:**
    - a área declarada errada (13 contra 11,2 m²) é assinalada;
    - duas declarações em conflito para o mesmo espaço são assinaladas, em vez de ganhar a última lida;
    - uma quantidade com unidade própria (mm², cm) é convertida com essa unidade.
  - **Robustez:**
    - um `ENDSEC;` ou um `#999=IFCSPACE(` dentro de uma string não altera a leitura;
    - os nomes com acentos (`\X2\…\X0\`) são descodificados;
    - 300 mutações aleatórias nunca causam exceção.
- **Ficheiros reais exportados por ferramentas de autor**, todos CC BY 4.0, da coleção comunitária da buildingSMART. O Revit exportou-os sem intervenção nossa, e o oráculo é o núcleo do IfcOpenShell.

| Ficheiro (sha256) | Ferramenta | Espaços | Medidos | Abstidos (razão) | Diferença máxima face ao núcleo |
|---|---|---|---|---|---|
| Duplex_A_20110907.ifc (`b347a2c8…`, **no repositório**) | Revit Architecture 2011, IFC2X3 | 21 | **17 (81 %)** | 2 secção vertical extrudida na horizontal, 2 `IfcFaceBasedSurfaceModel` | área 5,7×10⁻⁷ m², volume 1,3×10⁻⁶ m³ |
| Duplex_M_20111024_ROOMS_AND_SPACES.ifc (`3cd577ec…`) | Revit MEP 2011, IFC2X3 | 37 | **30 (81 %)** | 1 secção vertical, 6 `IfcFaceBasedSurfaceModel` | área 5,7×10⁻⁷ m², volume 2,2×10⁻⁶ m³ |
| Clinic_Architectural.ifc (`2ac970ce…`) | Revit, IFC2X3 | 269 | **264 (98 %)** | 2 perfis com vazios, 3 `IfcCompositeCurve` | área 5,0×10⁻⁶ m², volume 1,9×10⁻⁵ m³ |
| example project location.ifc (`2c12c00c…`) | Revit 2020, **IFC4** Reference View | 48 | **48 (100 %)** | — | área 9,0×10⁻⁶ m², volume 3,2×10⁻⁵ m³ |

- **Âmbito da amostra (ler antes do total):** são **4 ficheiros de 3 edifícios** (os dois Duplex são o mesmo edifício), **todos exportados pelo Revit** (2011 e 2020), em metros ou milímetros. O resultado vale para exportações IFC2X3 do Revit 2011 e para uma exportação IFC4 do Revit 2020; **não é uma taxa de leitura geral de IFC**. Faltam outras ferramentas de autor (ArchiCAD, Tekla, Allplan, Vectorworks) e corpos tesselados, que o leitor abstém por desenho.
- **Totais por grupo:** IFC2X3 / Revit 2011: 311 de 327 espaços medidos (95 %). IFC4 / Revit 2020: 48 de 48. **Nenhum dos 359 difere do núcleo mais de 10⁻⁴** (tolerância do teste), e não houve nenhuma abstenção `invalid_ifc`.
- **Quantidades declaradas, contadas por estado:**
  - nos três ficheiros do Revit 2011 **não há nenhuma quantidade `Qto_SpaceBaseQuantities`** (1 244 verificações `not_declared`); o `flagged: 0` desses ficheiros **não é uma concordância**, é ausência de comparação;
  - no ficheiro IFC4: área bruta, altura e volume **concordam em 48 de 48** (diferença relativa máxima 1×10⁻⁶); o `GrossPerimeter` **discorda em 48 de 48**, cerca de 300 vezes menor do que o perímetro do contorno. Lido em pés (×0,3048), ficaria a menos de 1,9 % do calculado, o que sugere um defeito de unidades do exportador; **é uma hipótese, não está demonstrada**. O leitor assinala e não corrige, como previsto. O README de origem já refere problemas de unidades corrigidos à mão nesse ficheiro;
  - portanto, a tolerância de 0,5 % só foi exercida com dados reais nesse ficheiro, onde as concordâncias ficam três ordens de grandeza abaixo dela.
- **As 3 abstenções `non_vertical_placement` do Duplex** (A105, B105, B104) são sólidos válidos segundo o núcleo (pegada de 3,80 e 3,16 m², alturas de 5,68 e 2,78 m). A extrusão é horizontal no mundo, e o leitor só tira a planta de perfis horizontais. **É um limite do leitor, não um defeito do ficheiro.**
- **Reprodução:** `real/external_oracle.json` guarda o sha256, a origem e o oráculo do núcleo dos ficheiros não versionados, e um teste corre-os quando `AURORA_IFC_REAL_DIR` aponta para eles (resultado em 2026-12-05: OK).
- **Duas correções do leitor resultaram destes ficheiros:**
  - o Revit exporta extrusões para baixo num referencial invertido; o prisma é vertical, e a composição exata dos referenciais (eixos ±Z ou alinhados) passou a aceitá-las;
  - a tolerância da verificação independente passou a contar com o arredondamento ao micrómetro das coordenadas em milímetros.
- **Verificação independente:** os números do perfil são relidos do texto do ficheiro por uma segunda leitura com expressões regulares, separada do analisador, e a área é recalculada.
  - Um espaço que essa leitura não confirma passa a abstido (`validation_failed`).
  - Se o número de `IFCSPACE` encontrado pela segunda leitura for diferente do reportado, o ficheiro inteiro é recusado.
- **Esquema EXPRESS:** só foram extraídos os nomes e a ordem dos atributos (`ifc_schema_attributes.json`), que são dados factuais da especificação IFC (buildingSMART, ISO 16739). **A licença do texto da especificação não foi verificada** e nenhum texto dela foi copiado.
- **Desempenho medido:** 6 000 espaços sintéticos (7 MB, 116 705 entidades) em cerca de 28 s em CPU. Cerca de 60 % é a verificação exata de polígono simples do motor de divisões. O Clinic (13 MB, 269 espaços) leva cerca de 2,4 s.
- **Por fazer:**
  - paredes, lajes e vãos (`IfcRelVoidsElement`);
  - perfis com vazios e `IfcCompositeCurve` de segmentos retos;
  - `IfcFaceBasedSurfaceModel` (exige um fecho de sólido verificado);
  - outras ferramentas de autor e ficheiros IFC4 com corpos tesselados (`IfcPolygonalFaceSet`);
  - passar um espaço lido pela confirmação do fluxo existente (`c360_flow_v2`), em vez da função isolada `to_room_request`.
