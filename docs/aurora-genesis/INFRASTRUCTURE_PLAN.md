# Plano de infraestrutura — Fase I (método; números por medir)

## Infraestrutura existente (a preservar)
- GPU H100 80 GB na Scaleway com Ollama, contexto de 64k e serviços `deploy/*`; reserva na RunPod.
- Porteiro (`deploy/porteiro`): endereço fixo; liga a GPU quando há pedidos e desliga-a por inatividade.
- Caddy/HTTPS.
- Armazenamento compatível com S3 (`tigris_store`, testado em simulação).

## Porque não há números de capacidade nesta ronda
A capacidade (pedidos simultâneos, tokens/s, custo por conversa, imagem, vídeo ou minuto de voz) depende de medições na GPU real que não foram feitas pelo executor. O único valor medido aqui é em CPU e não serve para dimensionar: 13,9 tokens/s com um modelo de 4B no contentor. **Inventar estes números violaria as regras da missão.**

## Método para os três cenários (A 500 €/mês · B 2 500 €/mês · C 10 000 €/mês)
São limites de planeamento e **não autorizam nenhuma contratação**.
1. **Medir na GPU atual com carga sintética** (perfis de conversa, documento, imagem, vídeo de 5 s, minuto de voz):
   - débito agregado (tokens/s) com 1, 4, 8 e 16 pedidos simultâneos;
   - p50 e p95 de latência;
   - GPU·s por tarefa multimédia.
2. **Custo por unidade** = preço/hora da GPU (fatura real do proprietário) × GPU·s ÷ 3600.
3. **Utilizadores ativos sustentáveis** = capacidade em horas de pico ÷ pedidos por utilizador ativo em hora de pico (hipótese a medir na beta). Os utilizadores registados derivam dos ativos através da taxa de atividade observada, **nunca o contrário**.
4. **Em cada cenário**, escolher:
   - o número de GPUs e se estão sempre ligadas ou ligadas a pedido (o porteiro já existe);
   - PostgreSQL, Redis e S3 geridos ou próprios;
   - backups com teste de restauro mensal.
5. **Margem operacional** = receita por plano (`COMMERCIAL_MODEL.md`) − custo medido. Sem margem positiva medida, os planos com vídeo ficam fechados.

## Lacunas operacionais a fechar antes da beta
- Backups com restauro testado.
- Monitorização com alertas: GPU, fila, 5xx, latência, custo diário.
- Gestão de segredos fora dos ficheiros `/etc/aurora/*.key`.
- Instalação reprodutível a partir de um commit marcado (risco R1).
