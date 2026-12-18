# Plano multimodal: imagem, voz, vídeo, música

Estado:
- **Imagem, vídeo, música e TTS não estão implementados.**
- **STT:** existe como motor do worker (`aurora_unified/stt.py`, operação `audio.transcribe`), só no contentor de desenvolvimento. Não tem rota na API e foi avaliado em pt-BR.

O resto do documento lista candidatos, licenças e requisitos.

## Método de verificação das licenças (2026-12-09)

- **Etiqueta do cartão:** é o campo `license:` da API pública do Hugging Face, fixado ao `sha` do repositório. O registo bruto está em `evidence/licences/hf_card_tags_2026-12-09.psv`. A etiqueta **não equivale** a ter lido a licença.
- **Texto lido:** licenças descarregadas no `sha` fixado e lidas nas cláusulas relevantes. Os hashes estão em `evidence/licences/licence_texts_2026-12-09.sha256`.
- **Âmbito:** a etiqueta cobre os pesos desse repositório. Codificadores de texto, VAE, fonemizadores (G2P) e vozes podem ter licenças próprias e ainda **não foram verificados**.
- **Repositórios `gated=auto`:** obrigam a aceitar termos com uma conta HF. Isso é uma ação externa e precisa de autorização do proprietário.
- **VRAM:** nenhum valor aqui. Cada requisito tem de vir do cartão oficial ou de uma medição, com citação, conforme `AURORA_GPU_REQUIREMENTS.md`.

## Candidatos (licença compatível com uso comercial segundo a etiqueta)

| Domínio | Repositório (id canónico) | Etiqueta | Gated | Por verificar |
|---|---|---|---|---|
| Imagem | black-forest-labs/FLUX.1-schnell | apache-2.0 | auto | Aceitação de termos; codificador T5 |
| Imagem | Qwen/Qwen-Image | apache-2.0 | não | Ficheiro LICENSE presente, não lido |
| Imagem | Efficient-Large-Model/Sana_600M_1024px_diffusers | apache-2.0 | não | Codificador de texto (Gemma?) |
| Imagem | HiDream-ai/HiDream-I1-Full | mit | não | Codificador Llama, possivelmente gated |
| Imagem | stabilityai/stable-diffusion-xl-base-1.0 | openrail++ | não | Restrições de uso da OpenRAIL, por ler |
| Imagem | PixArt-alpha/PixArt-Sigma-XL-2-1024-MS | openrail++ | não | Idem |
| Voz (STT) | openai/whisper-large-v3-turbo | mit | não | — |
| Voz (STT) | Systran/faster-whisper-small | mit | não | Runtime CTranslate2 (MIT, a confirmar) |
| Voz (TTS) | hexgrad/Kokoro-82M | apache-2.0 | não | O fonemizador usa espeak-ng, possivelmente GPL |
| Voz (TTS) | rhasspy/piper-voices | mit | não | Termos de cada voz e dataset; espeak-ng |
| Voz (TTS) | ResembleAI/chatterbox | mit | não | Suporte a pt-PT por confirmar |
| Voz (TTS) | nari-labs/Dia-1.6B | apache-2.0 | não | Só inglês segundo o cartão (por confirmar) |
| Vídeo | Wan-AI/Wan2.1-T2V-1.3B | apache-2.0 | não | Codificador umT5 |
| Vídeo | Wan-AI/Wan2.2-TI2V-5B | apache-2.0 | não | Idem |
| Vídeo | zai-org/CogVideoX-2b | apache-2.0 | não | LICENSE presente, não lido |
| Música | ACE-Music/ACE-Step-v1-3.5B | apache-2.0 | não | Id antigo `ACE-Step/...` redireciona |
| Música | ACE-Music/Ace-Step1.5 | mit | não | — |
| Música | m-a-p/YuE-s1-7B-anneal-en-cot | apache-2.0 | não | Codec e estágio 2 |

## Condicionados (texto lido)

| Repositório | Condição lida no texto |
|---|---|
| tencent/HunyuanVideo | **Excluído para uso na UE.** A licença "does not apply in the European Union, United Kingdom and South Korea" (linha 3). A concessão vale só para o "Territory", que exclui a UE (linha 17). |
| stabilityai/stable-diffusion-3.5-medium | Stability Community: gratuito abaixo de 1 M USD de receita anual; acima disso exige licença paga. Também é gated. Precisa de decisão do proprietário. |
| Lightricks/LTX-Video | Open Weights License 0.X, cláusula 2: concessão mundial, sem royalties e "for any purpose", sujeita às restrições de uso do Anexo A. Entidades com receita anual ≥ 10 M USD têm de obter um acordo comercial pago; fora desse acordo, o uso comercial por elas é proibido. A cláusula 3.1 obriga a repassar as restrições do Anexo A aos utilizadores (também em SaaS). O Anexo A ainda não foi lido. Precisa de decisão do proprietário. |
| stabilityai/stable-audio-open-1.0 | Stability Community (etiqueta), gated. Texto não lido. |

## Excluídos pela etiqueta (uso não comercial ou licença restritiva)

FLUX.1-dev (non-commercial), sdxl-turbo (sai-nc-community), XTTS-v2 (Coqui CPML), F5-TTS, musicgen-small e MMAudio (cc-by-nc-4.0).
`genmo/mochi-1-preview` não devolveu metadados pela API e fica **NÃO VERIFICADO**.

## Ordem de implementação proposta

1. **Voz, STT** (whisper/faster-whisper). É o único domínio com inferência real viável em CPU neste ambiente.
   - Avaliação com um conjunto real de fala em português, de licença verificada e fixado por hash, com WER reportada.
   - Um teste com voz sintética é só um teste de fumo e não mede exatidão.
   - Arranca depois de o benchmark acabar, para não contaminar as medições.
2. **Voz, TTS.** Antes de qualquer código é preciso resolver a questão do fonemizador GPL.
3. **Imagem, vídeo e música: bloqueados por GPU.**
   - Antes da GPU: contrato de API (`/v1/media/*`, tarefas assíncronas), testes com motor falso e fixação de pesos por sha.
   - Medição: só numa GPU autorizada pelo proprietário.
