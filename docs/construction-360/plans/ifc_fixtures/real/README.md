# Ficheiros IFC reais de terceiros

## `Duplex_A_20110907.ifc`
- **Atribuição exigida pela licença:** BSI (2020) "Duplex Apartment Test Files," buildingSMART International — https://github.com/buildingsmart-community/Community-Sample-Test-Files (pasta `IFC 2.3.0.1 (IFC 2x3)/Duplex Apartment/`).
- **Licença:** Creative Commons Attribution 4.0 International (CC BY 4.0), declarada no README dessa pasta.
- **Alterações:** nenhuma. É uma cópia byte a byte com sha256 `b347a2c8aa8fff6db896a4417a9c50c22ac0ccd7c5cfc22b99b8d29336c606ed`, igual ao oid Git LFS do repositório de origem.
- **Origem do ficheiro:** exportado pelo Autodesk Revit Architecture 2011 (cabeçalho `FILE_NAME`), em IFC2X3, Coordination View.
- **Oráculo:** `real_oracle.json`, calculado pelo núcleo geométrico do IfcOpenShell (`make_real_oracle.py`, só em desenvolvimento).

Os outros ficheiros usados no relatório **não estão no repositório**, por causa do tamanho. A origem, o sha256 e o oráculo do núcleo de cada um estão em `external_oracle.json`; para os verificar, descarregue-os para uma pasta e corra os testes com `AURORA_IFC_REAL_DIR=<pasta>` (sem a variável, o teste é saltado e diz porquê).
- `Clinic_Architectural.ifc` (13 MB): BSI (2020) "Medical-Dental Test Files," buildingSMART International, CC BY 4.0. Revit 2011, IFC2X3.
- `Duplex_M_20111024_ROOMS_AND_SPACES.ifc` (8,8 MB): BSI (2020) "Duplex Apartment Test Files," buildingSMART International, CC BY 4.0. Revit MEP 2011, IFC2X3.
- `gym.ifc` = `IFC 4.0.2.1 (IFC 4)/Example project location/example project location.ifc` (2,9 MB, sha256 `2c12c00c…`): pavilhão em Amersfoort, autor Hans Hendriks (deBIMspecialist), publicado na mesma coleção sob CC BY 4.0 (termos de contribuição do repositório). Revit 2020, IFC4 Reference View. Guardado localmente com o nome `gym.ifc`, sem alterações.
