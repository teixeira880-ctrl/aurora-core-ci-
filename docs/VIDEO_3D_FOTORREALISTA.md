# Aurora — vídeo fotorrealista a partir do modelo 3D (12/12/2026)

Objetivo: o editor 3D do ConstruPilot exporta uma animação simples (órbita, voo ou percurso interior) e a Aurora devolve um vídeo fotorrealista
em que o edifício, a câmara, as janelas, as portas e os materiais continuam a ser os do modelo — o equivalente aberto ao passo «Krea + Seedance».

## Escolha

- **Modelo:** LTX-2.5 22B destilado (Lightricks) com o IC-LoRA oficial **Layout to Render** (vídeo-a-vídeo condicionado por referência).
  O vídeo de layout fixa a câmara e a geometria; o primeiro fotograma, já fotorrealista, fixa materiais e luz.
- **Primeiro fotograma:** FLUX.2 klein 4B, o mesmo motor do `/v1/images/edits` (Apache-2.0; a versão 9B não é comercial e não é usada).
- **Plano B de controlo:** IC-LoRA Union Control (profundidade ou arestas) do LTX.
- **Alternativa só Apache-2.0:** Wan 2.2 VACE-Fun A14B com profundidade/arestas (mais lenta).
- **Pós-processamento:** FlashVSR (Apache-2.0) para 1080p; RIFE (MIT) só se for preciso subir os fps.
- **Excluídos:** HunyuanVideo e MiniMax H3 (licenças excluem a UE); Wan 2.5+ (sem pesos abertos).

## Licença LTX-2.x Community

Gratuita para uso comercial enquanto a receita anual do grupo for inferior a 10 M USD; acima disso é preciso licença paga da Lightricks.
A licença proíbe também usar o LTX para treinar outros modelos — a Aurora não o faz.

## Porque não as outras vias

- Editar fotograma a fotograma: cada imagem sai com decisões diferentes de textura e luz, e o vídeo cintila.
- Só primeiro e último fotograma: em órbitas grandes o modelo inventa as fachadas que não aparecem.
- Vídeo-a-vídeo do render cru com pouco ruído: continua a parecer 3D; com mais ruído a geometria deriva.

## O que o editor exporta por clip

1. Vídeo de layout a cores ao longo da câmara: 24 fps, lados múltiplos de 64 (1280×704 ou 1920×1088), 8k+1 fotogramas (121 = 5 s).
2. Fotograma 0 em PNG (render com materiais, não cinzento) — a Aurora fotorrealiza-o com o FLUX.2 klein.
3. Opcional: fotograma intermédio e último (órbitas acima de 90°).
4. Opcional (plano B): profundidade do z-buffer com normalização fixa para todo o clip e arestas da malha.
5. JSON com câmara e lista de materiais, para o prompt automático (sem as palavras «3D», «render» ou «clay»).

## API (compatível com OpenAI, extensão do `/v1/videos`)

```
POST /v1/videos   (multipart)
  model           aurora-arch-l2r
  prompt          descrição dos materiais e da luz
  layout_video    mp4 do editor
  first_frame     opcional: PNG/JPEG já fotorrealista (senão a Aurora usa o 1.º fotograma do layout e passa-o pelo FLUX.2 klein)
  size            1280x704 (omissão)
  seconds         5
GET /v1/videos/{id}           estado: keyframe | generate | done
GET /v1/videos/{id}/content   mp4
```

## Funcionamento na GPU partilhada

O trabalho de vídeo corre numa janela exclusiva: a pista de prioridade já pausa a imagem e o vídeo quando há chat; para o LTX-2.5 o serviço
espera que o chat esteja livre, pede ao Ollama para descarregar os modelos e só depois carrega o LTX. Os LLMs voltam a carregar sozinhos.
Tempo esperado: 30–90 s por clip de 5 s a 1280×704, mais o fotograma 0 (8–20 s). Números por confirmar com medição própria.

## Limites

- O Layout to Render está em beta e continua a ser generativo: detalhes finos (número de caixilhos, puxadores) podem variar.
  Para entregáveis contratuais é obrigatória revisão humana.
- Limitar órbitas a cerca de 120° por clip de 5 s e encadear clips (o último fotograma de um é o primeiro do seguinte).

## Fontes principais

- Model card do IC-LoRA: https://huggingface.co/Lightricks/LTX-2.5-22b-IC-LoRA-Layout-To-Render
- Documentação Layout to Render: https://docs.ltx.io/open-source-model/vfx-post-production/layout-to-render/
- Union Control: https://docs.ltx.io/open-source-model/feature-guides/structural-control/union-control
- Licença LTX-2.x: https://raw.githubusercontent.com/Lightricks/LTX-2/main/LICENSE-2_x
- Código: https://github.com/Lightricks/LTX-2 (Apache-2.0; os pesos têm a licença acima)
- Wan 2.2 VACE-Fun: https://huggingface.co/alibaba-pai/Wan2.2-VACE-Fun-A14B
- FlashVSR: https://arxiv.org/abs/2510.12747 · RIFE: https://github.com/hzwer/Practical-RIFE
