# Benchmark multimodal — não iniciado

Não existe benchmark multimodal congelado. As capacidades de imagem, vídeo, voz e 3D estão declaradas pelo colaborador e não foram medidas com protocolo (ver `CAPABILITY_MATRIX.md`).

Proposta para quando houver acesso à GPU e autorização do proprietário:
- **Imagem**: conjunto de prompts congelado. Medir aderência (juízes humanos cegos), tempo, VRAM e custo por imagem.
- **Vídeo**: segundos de vídeo por minuto de GPU, taxa de falhas e custo por segundo.
- **Voz**:
  - WER do Whisper em pt-PT, com áudio de domínio público ou com consentimento;
  - latência de ida e volta;
  - MOS cego para o Piper e o StyleTTS2.
- **3D**: taxa de malhas válidas, tamanho e tempo.
- **Visão/OCR**: conjunto de capturas e plantas com respostas verificáveis.

Os conjuntos têm de ser congelados (hash) antes da primeira medição.
