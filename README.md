# Aurora AI Core

Fonte da instalação Aurora `0.9.0-rc0.1`, com **Unified Gateway 0.3.1**, importada da árvore de trabalho do Acer. Inclui os serviços de produção, os motores, o laboratório e as alterações locais presentes à data da importação. O repositório é privado.

## Começar

1. Obtenha acesso ao repositório na conta GitHub que vai utilizar e clone `https://github.com/angelocunha95-cell/aurora-core.git`.
2. Instale Python 3.12 e as dependências em ambiente virtual. O ensaio de clone não precisa do Ollama, de modelos ou das credenciais do Acer.

   **Windows · PowerShell**

   ```powershell
   py -3.12 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install --upgrade pip==26.3
   .\.venv\Scripts\python.exe -m pip install -r requirements.txt
   .\.venv\Scripts\python.exe -B ops\smoke_clone.py
   ```

   **Linux · shell**

   ```sh
   python3.12 -m venv .venv
   .venv/bin/python -m pip install --upgrade pip==26.3
   .venv/bin/python -m pip install -r requirements.txt
   .venv/bin/python -B ops/smoke_clone.py
   ```

3. Para uma instalação com inferência, siga [Instalação em Windows e Linux](docs/INSTALLATION.md) e o [manifesto de modelos](models/manifest.json).
4. Antes de alterar o código, leia [Arquitetura e limites conhecidos](docs/ARCHITECTURE.md), o [mapa de repositórios e integração](docs/ECOSSISTEMA.md) e as instruções para [Claude](CLAUDE.md) ou [Codex](AGENTS.md).

## Testes

`ops/smoke_clone.py` arranca Core, Gateway, worker e Supervisor em loopback, com portas e estado temporários. Verifica o Dashboard, a autorização do Gateway e do worker e o isolamento das rotas administrativas. Os testes de inferência real exigem uma instalação local de Ollama. A suíte experimental exige o runtime WASI descrito no guia de instalação.

```sh
python -B aurora_unified/tests/test_buffered_sse.py
python -B -m unittest discover -s experimental/rc575 -p 'test_rc_multiagent.py' -v
```

Alguns harnesses históricos contêm caminhos absolutos ou pressupõem contentores. Execute-os apenas depois de adaptar o ambiente de teste indicado no próprio script.

## Âmbito

O Core inclui o Guardian e os módulos de cálculo e pesquisa. A Unified API inclui o orquestrador, o controlo de acessos e a ligação aos workers. O Dashboard e o Supervisor operam localmente. Os motores IFC e DWG, o Gateway legado, testes e documentação histórica também estão presentes.

O snapshot remoto começa num commit raiz auditado. Os históricos locais e os repositórios anteriores foram preservados nos seus locais de origem. Configuração de clientes, credenciais, bases de dados, logs, backups, pesos e ambientes virtuais são provisionados localmente e ficam fora do Git.

Consulte [a auditoria da centralização](docs/CENTRALIZACAO.md) para a origem, os limites e a reprodução verificada.
