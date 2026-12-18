# Requisitos de GPU

**Sem medições em GPU nesta linha.** Medido apenas em CPU (`AURORA_BENCHMARKS.json`): Granite 2B Q4 responde a frases curtas em menos de 1 s, depois de cerca de 46 s de carga a frio.
O PR #3 (colaborador) prepara uma medição numa GPU alugada (`instalar_gpu.sh`). **Contratar essa GPU exige autorização do proprietário.**
Perfis a definir com medições: CPU Development (medido), Acer Development (o PR #3 tem medições de 4B e 30B-A3B em CPU), GPU Local, Single GPU Cloud, Multi GPU, Cluster.
Para imagem, vídeo, voz e música não há números: qualquer requisito de VRAM tem de vir do model card oficial ou de uma medição, e ser citado.

## Gestão dinâmica de modelos (preparada sem GPU)

`server/model_residency.py` é um planeador puro, com 7 testes em `test_model_residency.py`, incluindo 500 passos aleatórios com verificação de invariantes. Decide:
- que modelos ficam carregados em cada GPU;
- o que retirar para admitir um pedido.

Regras:
- Um modelo cabe numa só GPU; a VRAM nunca é somada.
- Modelos fixados ou com pedidos em curso nunca são retirados.
- Sai primeiro o menos usado recentemente.
- Se não houver lugar, o pedido é recusado (503), sem trocar por outro modelo.

**Ainda não está ligado ao caminho dos pedidos.** É uma alteração ao Core e precisa de revisão.

**Falta para o ligar:**
- um executor (Ollama: `keep_alive` para carregar, `keep_alive=0` para descarregar);
- os valores de VRAM de cada modelo, medidos numa GPU autorizada ou tirados do cartão oficial e citados;
- a margem `reserve_mb`, medida por runtime.
