# pypdfium2 5.15.2: revisão de licença e de segurança antes de entrar em `requirements.txt` (Fase IV)

**Estado:** revisão técnica feita pelo executor. **Não é aprovação.** O proprietário aprova (ou não) no manifesto `first_version_manifest.json`, e o Commercial License Gate continua a exigir `approval.document`. **Não é parecer jurídico.**

## Porquê agora
O §3 da Fase IV torna obrigatória a leitura de PDF. A operação `pdf.read` do worker (`orchestrator.py:117`, rotas `/v1/documents/analyze`, `/v1/aurora/run`, `/v1/tasks`) usa `experimental/rc575/rc_pdf_worker.py`, que importa `pypdfium2`. Até à Fase III o pacote estava só em `requirements-lab.txt`, e uma instalação de produção ficava sem a rota de PDF. O CI já o instalava explicitamente (`gate-b-ci.yml`, linhas 24 e 42), por isso os testes não mostravam a falta.

## Licença
- Metadados do pacote: `BSD-3-Clause, Apache-2.0, dependency licenses`.
- O wheel traz `BUILD_LICENSES/`, com os textos do PDFium e de cada biblioteca compilada nele: abseil, agg23, dragonbox, fast_float, freetype, harfbuzz, highway, icu, lcms, libjpeg-turbo, libopenjpeg, libpng, libtiff, simdutf, zlib, v8/xfa e outras específicas de plataforma (android, musl).
- Todos estão no rascunho `THIRD_PARTY_NOTICES.draft.md`, gerado a partir do próprio wheel instalado.
- Binário nativo: `pypdfium2_raw/libpdfium.so`, build `159.0.8149.0` (`version.json`, `origin: sourcebuild-toolchained`).
- Obrigação principal: reproduzir os avisos e textos de licença na distribuição. Não foi encontrada nenhuma licença copyleft entre os textos do wheel. Isto foi verificado pelos títulos dos ficheiros; não houve leitura jurídica integral.

## Segurança
- **Superfície:** o PDFium é um analisador C++ de ficheiros PDF não confiáveis.
- **Mitigações já no código:**
  - a análise corre num **subprocesso** (`rc_pdf.py:28`, `subprocess.run`) com `timeout=12`;
  - limites: `MAX_PDF_BYTES` 8 MiB; o ficheiro tem de começar por `%PDF-`; 200 páginas de origem; 8 páginas selecionadas; 32 000 caracteres por página; lado de render ≤ 1280 px; render ≤ 4 MiB; resultado ≤ 9 MiB (`rc_pdf_worker.py:10-16`, `rc_pdf.py:13-34`);
  - dimensões de página não finitas ou fora de 1–20 000 são recusadas.
- **Sem mitigação (risco residual):**
  - não há limite de memória (`setrlimit`) no subprocesso;
  - não há sandbox de sistema (seccomp, namespaces);
  - o processo corre com o utilizador do worker.
  - **Recomendação:** acrescentar `RLIMIT_AS` e sem rede no subprocesso antes do uso comercial. Fica por fazer: altera a execução no Acer, o que exige autorização própria.
- **Vulnerabilidades conhecidas:** a API JSON do PyPI não reporta nenhuma para `pypdfium2==5.15.2` (`data/pypi_vulnerabilities_2026-12-04.json`; o `api.osv.dev` está bloqueado neste contentor). Isto **não cobre** as vulnerabilidades do próprio PDFium nem das bibliotecas compiladas nele. Para essas é preciso comparar o build `159.0.8149.0` com os avisos de segurança do Chromium/PDFium, o que não foi feito.

## Alteração feita
- `pypdfium2==5.15.2` passou de `requirements-lab.txt` para `requirements.txt`. O `requirements-lab.txt` inclui `-r requirements.txt` e continua a instalá-lo.
- Não houve alteração no Acer nem na configuração externa.
