# Reprodução do laboratório experimental (`experimental/rc575`), 2026-12-09

| Plataforma | Estado | Evidência |
|---|---|---|
| Linux (contentor do executor, Python 3.12) | **Reproduzido: 100/101** | `ops/lab/setup_lab_runtime.sh` foi corrido numa cópia nova do laboratório. O hash do `python.wasm` confere. `unittest discover` deu 101 testes, com 1 erro. |
| Windows | **Não executado** | `ops/lab/setup_lab_runtime.ps1` está escrito, mas não foi corrido: não há nenhuma máquina Windows ligada à sessão. |

**O único erro em Linux** é `test_audio_rejects_invalid_timeline`, com `KeyError: 'SystemRoot'`. O teste lê uma variável de ambiente que só existe em Windows. É o mesmo resultado registado anteriormente.

**Dependências:**
- O `test_rc_creative` precisa do `cv2` (opencv-python-headless).
- Com um Python sem `cv2`, o módulo não importa. O guião pede um interpretador com as dependências do laboratório.

**Transferência do `python.wasm`:** não foi verificada.
- O URL da release da VMware Labs devolveu 403 a partir deste contentor, e o nome do ficheiro na release não foi confirmado.
- A reprodução usou uma cópia local, verificada pelo sha256 `e5dc5a39…a7763`.
- Os guiões verificam sempre o hash, seja qual for a origem do ficheiro.

**Limites:** os binários (`python.wasm` e o wheel do wasmtime) ficam em `.runtime`, que é ignorado pelo git, e nunca são commitados.
