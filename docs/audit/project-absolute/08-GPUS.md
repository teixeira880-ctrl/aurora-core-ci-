# Comparação de GPUs e infraestrutura

**Fontes.** Pesquisas web feitas em 2026-12-03. Os preços indicados têm a data da fonte, nenhuma de dezembro de 2026. São indicativos: confirmar antes de contratar. **Nenhuma compra nem contratação foi feita.** Conversão usada: 1 $ ≈ 0,92 € (estimativa).

## Opções

| Opção | VRAM | Preço | Fonte (data) |
|---|---|---|---|
| **Cloud à hora: H100** (PCIe/SXM) | 80 GB | 1,99–4,39 $/h (Runpod Community/Secure); mediana de mercado ≈ 2,49 $/h; AWS P5 ≈ 3,93 $/GPU-h | [Runpod](https://www.runpod.io/gpu-cloud/pricing), [getdeploying](https://getdeploying.com/reference/cloud-gpu) (2026) |
| Cloud à hora: H200 | 141 GB | 2,60–6,31 $/h (GMI, Hyperstack, Lambda, CoreWeave) | [GMI](https://gmicloud.ai/en/blog/h200-gpu-provider-pricing), [Hyperstack](https://hyperstack.cloud/pricing), [Lambda](https://lambda.ai/pricing), [Spheron](https://www.spheron.network/blog/coreweave-h100-h200-pricing-2026/) |
| Cloud à hora: L40S | 48 GB | 1,10–1,50 $/h (Nebius, Lambda, Scaleway, Crusoe) | [Lambda](https://lambda.ai/pricing), [gcore](https://gcore.com/pricing/ai) |
| **Dedicado mensal: Hetzner GEX44** (RTX 4000 SFF Ada) | 20 GB | 184 €/mês; a página de ajuste indica 232,30 €; setup 79–159 € (fontes contraditórias); sem IVA | [Hetzner GPU](https://www.hetzner.com/gpu), [ajuste de preços](https://docs.hetzner.com/general/infrastructure-and-availability/price-adjustment/) |
| **Dedicado mensal: Hetzner GEX130** (RTX 6000 Ada) | 48 GB | 838 €/mês ou 1,3429 €/h; setup 0–79 €; sem IVA | [Hetzner press](https://www.hetzner.com/pressroom/gpu-server-gex130) |
| **Compra: RTX PRO 6000 Blackwell** Workstation | 96 GB | Placa ≈ 11 000–15 000 € no retalho da UE (lançamento a 10 815 €); Server Edition ≈ 17 600 € | [PCGH](https://www.pcgameshardware.de/Grafikkarten-Grafikkarte-97980/News/RTX-Pro-6000-Preis-13250-US-Dollar-1545247/), [Galaxus](https://www.galaxus.de/en/s1/product/nvidia-rtx-pro-6000-blackwell-96-gb-gddr7-graphics-card-60616594), [Caseking](https://www.caseking.de/en/nvidia-rtx-pro-6000-blackwell-workstation-edition-graphics-card-96gb-gddr7-retail/GCNV-017.html) |

## Custos anualizados e TCO a 3 anos (estimativas)

| Opção | Mensal | Anual | TCO 3 anos | Pressupostos |
|---|---|---|---|---|
| H100 cloud 24/7 a 2,49 $/h | ≈ 1 650 € | ≈ 20 000 € | ≈ 60 000 € | 730 h/mês; sem descontos de reserva |
| H100 cloud 8 h/dia, 22 dias | ≈ 400 € | ≈ 4 800 € | ≈ 14 500 € | Para benchmarks e desenvolvimento |
| L40S cloud 24/7 a 1,20 $/h | ≈ 800 € | ≈ 9 700 € | ≈ 29 000 € | — |
| Hetzner GEX44 | 184–232 € | 2 200–2 800 € | 6 600–8 400 € | Sem IVA; 20 GB chega para os modelos atuais e para 14B quantizado |
| Hetzner GEX130 | 838 € | ≈ 10 000 € | ≈ 30 200 € | Sem IVA; 48 GB permite 32B quantizado |
| Compra: estação com RTX PRO 6000 | Eletricidade ≈ 80–150 €/mês + manutenção | — | ≈ 18 000–27 000 € + reparações | Placa 11–15 k€ + resto do sistema 4–7 k€ (estimativa) + energia ≈ 0,6 kW × 24 h a 0,20–0,30 €/kWh + reparações. Sem redundância nem centro de dados. Ligação e uptime da responsabilidade da empresa |


## Opção híbrida orçamentada (recomendada; estimativa)

| Componente | Mensal |
|---|---|
| Hetzner GEX130 (carga base) | 838 € |
| Cloud à hora para picos e benchmarks (≈ 40 h H100 a 2,49 $/h) | ≈ 90 € |
| API externa com teto (tarefas difíceis; ver [07](07-MODELOS.md)) | 150–300 € |
| Servidor CPU, Postgres e Redis, backups | ≈ 300 € |
| **Total** | **≈ 1 380–1 530 €/mês**, ≈ 16 500–18 400 €/ano, ≈ 50–55 k€ a 3 anos |

## Análise

- **Gargalo atual.** É de software: `Semaphore(1)` (F05). Comprar uma GPU de 96 GB hoje **não** aumenta o número de utilizadores servidos até a lane de inferência ser substituída por um servidor com batching.
- **Compra vs aluguer.** A compra só compensa a partir de uma utilização elevada e sustentada (estimativa: mais de 50–60 % de ocupação durante 2–3 anos) e com tolerância a um único ponto de falha. Ainda não há dados de procura que o justifiquem.
- **Dedicado mensal (Hetzner).** Melhor relação custo/previsibilidade para a primeira produção na UE (RGPD), sem capex e com possibilidade de cancelar.
- **Cloud à hora.** Ideal para medir: B3 e B4 custam centenas de euros, não milhares.
- **Híbrido.** Recomendado: dedicado mensal para a carga base, cloud à hora para picos e benchmarks, e API externa para tarefas difíceis.

As decisões devem ser tomadas **depois** do benchmark B3 ([05](05-BENCHMARKS.md)), que determina quantos utilizadores simultâneos cada GPU suporta.
