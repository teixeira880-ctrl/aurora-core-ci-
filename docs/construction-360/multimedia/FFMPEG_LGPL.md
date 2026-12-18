# FFmpeg para geração de vídeo da Aurora: configuração compatível com exploração comercial (Fase IV, §11)

**Estado:**
- proposta técnica; **nada foi compilado nem integrado**;
- trabalho secundário em relação à ConstruPilot;
- **não é parecer jurídico**: patentes e redistribuição exigem revisão jurídica.

## 1. Situação atual (verificada em 2026-12-04)
**`experimental/rc575/rc_creative.py` não é compatível com distribuição comercial fechada tal como está:**
- `rc_creative.py:175` codifica vídeo com `-c:v libx264`. O x264 é **GPL-2.0-or-later**, e o FFmpeg compilado com ele fica **GPL** (`--enable-gpl` é obrigatório).
- `rc_creative.py:189` usa o codificador `aac` nativo. A licença é LGPL, mas o formato AAC está **sujeito a pools de patentes** (revisão jurídica).
- `rc_creative.py:81` procura binários `imageio_ffmpeg` em `.runtime/media`. Os binários distribuídos pelo imageio-ffmpeg são normalmente builds **GPL**. A licença concreta do binário que existir no Acer não foi verificada: exige o inventário do Acer, com autorização própria.
- O ffmpeg deste contentor de laboratório (Ubuntu 6.1.1) é **GPL**, com x264, x265, xvid, vidstab, rubberband, frei0r e libcdio. O verificador recusa-o (`ffmpeg_check_container_2026-12-04.json`, saída 1).

**Consequência:** enquanto o `rc_creative` usar `libx264`, a geração de vídeo **não pode ser distribuída comercialmente** em produto fechado. Não foi integrado nada.

## 2. Configuração proposta (LGPL-2.1-or-later)
Ver `configure_ffmpeg_lgpl.sh`. Princípios:
- sem `--enable-gpl` e sem `--enable-nonfree`. Sem `--enable-version3` mantém-se LGPL-2.1+; com ela, LGPL-3.0+, com obrigações adicionais (instruções de instalação para dispositivos de consumo);
- **ligação dinâmica** (`--enable-shared --disable-static`): o utilizador pode substituir as bibliotecas FFmpeg, como a LGPL exige;
- `--disable-everything` mais uma lista explícita de componentes, para uma superfície mínima e auditável;
- codecs **sem royalties declarados**:

| Uso | Componente | Licença | Patentes (a confirmar juridicamente) |
|---|---|---|---|
| Vídeo | VP9 via `libvpx` | BSD-3-Clause | Licença de patentes do WebM Project (Google); reivindicações de terceiros já foram públicas |
| Vídeo | AV1 via `libsvtav1` (codifica) e `libdav1d` (descodifica) | BSD-3-Clause-Clear e BSD-2-Clause | Licença de patentes da AOMedia; existem pools de terceiros que reivindicam patentes AV1 |
| Áudio | Opus via `libopus` | BSD-3-Clause | Licenças de patentes royalty-free dos contribuidores (IETF RFC 6716) |
| Contentores | WebM/Matroska, MP4 (só contentor), Ogg | parte do FFmpeg (LGPL) | — |

**H.264 e AAC ficam excluídos** até haver decisão:
- **Opção 1 (recomendada pelo executor):** WebM com VP9/AV1 e Opus. Sem royalties declarados; todos os navegadores atuais reproduzem.
- **Opção 2:** H.264 via `libopenh264` (BSD-2). A cobertura de patentes da Cisco **só se aplica ao binário compilado pela Cisco e descarregado pelo utilizador final**; uma compilação própria não fica coberta.
- **Opção 3:** H.264 e AAC com licença dos pools (Via LA, Access Advance). Decisão comercial e jurídica.

## 3. Obrigações de redistribuição (LGPL)
1. Incluir o texto da LGPL-2.1 e os avisos de copyright do FFmpeg e de cada biblioteca externa.
2. Oferecer o **código-fonte exato** do FFmpeg usado, com o `configure` e as modificações, durante pelo menos 3 anos ou ao lado do binário.
3. Não proibir engenharia reversa para depuração das modificações à biblioteca LGPL. Verificar os termos dos contratos com clientes.
4. Ligação dinâmica, ou fornecer os objetos para nova ligação.
5. Num serviço SaaS em que o binário nunca é distribuído, a LGPL não impõe entrega de código. Se a Aurora for instalada no cliente (Acer ou outro), passa a ser **distribuição**.

## 4. Verificação automática
`check_ffmpeg_licence.py [/caminho/ffmpeg]` lê `-version` e `-encoders`. Recusa (saída 1):
- builds GPL ou non-free;
- bibliotecas só-GPL: x264, x265, xvid, vidstab, rubberband, frei0r, libcdio;
- bibliotecas non-free, como fdk-aac.

Sinaliza para revisão jurídica os codificadores com exposição a patentes (H.264, HEVC, AAC, MP3). Está testado em `aurora_unified/tests/test_omega_ffmpeg_check.py`, com executáveis falsos.

## 5. Próximos passos (cada um com autorização própria)
1. Decidir entre as opções 1, 2 e 3.
2. Compilar o FFmpeg com `configure_ffmpeg_lgpl.sh` numa máquina de build, registando a versão e o sha256 da fonte, e correr o verificador.
3. Alterar o `rc_creative.py` para `libvpx-vp9` ou `libsvtav1` e `libopus` em WebM. Hoje usa x264 e AAC em MP4.
4. Fazer o inventário do binário FFmpeg existente no Acer (autorização própria).
