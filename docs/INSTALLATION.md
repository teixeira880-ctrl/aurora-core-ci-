# Instalação em Windows e Linux

Use um clone privado e independente com Python 3.12. Instale as dependências e execute primeiro o ensaio de clone do [README](../README.md). O manifesto de dependências base é `requirements.txt`. Os workers de produção usam `requirements/workers.txt`. As dependências de laboratório estão em `requirements/lab.txt` e as dos testes opcionais em `requirements/dev-test.txt`; o `requirements-lab.txt` remete para o grupo lab. Os grupos lab e dev-test não fazem parte da instalação comercial (`requirements/README.md`). Instale os extras apenas conforme os fluxos pretendidos.

A instalação nova usa `pip 26.3` e `pypdf 7.2.0` após a revisão das dependências. O Acer mantém o seu ambiente operacional separado.

## Modelos e motores opcionais

Instale Ollama pelo distribuidor oficial e mantenha-o em loopback. Execute `ollama pull <tag>` para os modelos necessários identificados em [models/manifest.json](../models/manifest.json). Compare o digest observado antes de reproduzir um benchmark. O manifesto inclui modelos opcionais e o tamanho observado. O nome de um alias da API não é necessariamente o nome do modelo em Ollama.

Para DWG e IFC instale o SDK .NET 10 e execute `dotnet build engines/dwg/dwg.csproj` e `dotnet build engines/ifc/ifc.csproj`. As versões NuGet estão nos projetos. Para OCR instale Tesseract, colocando o executável no PATH e instalando os dados de idioma utilizados, como português e inglês. Os testes de interface com Python Playwright precisam de um Chromium compatível. O gerador de fixtures PDF usa ReportLab.

Para o laboratório WASI, instale Wasmtime com a versão indicada no manifesto. Obtenha o artefacto Python WASI 3.12.0 da versão referenciada. Coloque o executável WebAssembly em `experimental/rc575/.runtime/python.wasm` e compare o SHA-256 com o manifesto. O runner repete a verificação antes de instanciar o convidado. Use a pasta de laboratório como diretório corrente para executar `python -B -m unittest discover -v`.

## Windows

Arranque manual a partir da raiz com `.\.venv\Scripts\python.exe -m supervisor.service`. Abra `http://127.0.0.1:8090/`. Configure a primeira sessão de administrador a partir do código produzido localmente em `aurora_unified/data/ADMIN_SETUP_CODE.txt`. Use o Dashboard para provisionar as credenciais e arrancar os serviços. O ambiente `.venv-vision` pode ser criado com Python 3.12 e `requirements/workers.txt` quando for necessário ao worker. Configure a tarefa agendada dos scripts existentes somente numa máquina de destino autorizada, depois do ensaio manual. O atalho e o manifesto de instalação são gerados no destino.

## Linux

Para desenvolvimento local do Supervisor em Linux, defina `AUA_SECRET_BACKEND=testfile` e `AUA_SECRET_DIR` para uma pasta privada, com permissões 0700, e arranque com `.venv/bin/python -m supervisor.service` a partir da raiz. Este backend escreve segredos em ficheiro e destina-se a ensaios isolados. A ativação dos serviços auxiliares e o suporte da interface dependem dos executáveis e da configuração presentes. Para inspeção independente também pode arrancar o Core com `python -m uvicorn server.main:app --host 127.0.0.1 --port 8000`, depois de fornecer `AURORA_API_KEY` no ambiente. Provisione credenciais próprias para cada instalação. Para um servidor remoto autorizado, faça o acesso administrativo por um canal privado.

O Cloudflared é opcional. A configuração e recuperação da exposição de um servidor ficam a cargo do operador autorizado.
