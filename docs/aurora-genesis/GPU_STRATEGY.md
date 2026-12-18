# Estratégia de GPU

## Estado
- Uma H100 80 GB (Scaleway) com:
  - "qwen4" (36 GB, licença desconhecida, R2);
  - deepseek-r1:32b (19 GB);
  - qwen3:30b (18 GB);
  - qwen2.5vl:7b;
  - variantes aurora-4b (2,5 GB);
  - bge-m3;
  - os serviços multimédia, que libertam a GPU entre si (`bc05b4a`).
- Reserva RunPod.

Fonte: `producao-gpu/MODELOS.txt`.

## Recomendações (a validar com medição)
1. **Uma família principal com licença comercial clara.** Substituir ou identificar o "qwen4" antes de vender (R2).
2. **Separar a inferência de texto da multimédia** quando o tráfego o justificar. Hoje competem pela mesma GPU e o código já liberta a GPU entre serviços, o que indica contenção.
3. **vLLM só quando houver concorrência.** Para 1 a 4 utilizadores simultâneos, o Ollama ou o llama.cpp chegam. A mudança deve ser decidida por medição de débito, não por preferência.
4. **Quantização Q4/Q8 por modelo**, medida no exame congelado da fase 0, que já existe.
5. **Fine-tuning e LoRA** (ciclo noturno, Aurora-27B) só com:
   - conjuntos de dados de licença comercial;
   - exame congelado;
   - aprovação humana da troca (S6).
