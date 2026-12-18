# Matriz de riscos

P = probabilidade, I = impacto, ambos de 1 a 5. Score = P × I.

| # | Risco | P | I | Score | Origem | Mitigação |
|---|---|---|---|---|---|---|
| R1 | Um orçamento errado (×10, ÷100) entregue a um cliente com o rótulo `deterministic` | 4 | 5 | **20** | F02, F08, F09 | Unidades tipadas, limites de plausibilidade, B1 como gate |
| R2 | Negação de serviço anónima pelo túnel (lockout EXEC em loopback; túnel N/V) | 5 | 4 | **20** | F01 | Corrigir F01 antes de qualquer exposição comercial |
| R3 | Capacidade insuficiente no lançamento (1 inferência de cada vez) | 5 | 4 | **20** | F05, F04 | Lanes separadas e servidor com batching |
| R4 | Cliente contorna o plano contratado (modelo ou âmbito) | 4 | 3 | 12 | F03 | Política aplicada no orquestrador |
| R5 | Compra de hardware sem procura nem débito medidos | 3 | 4 | 12 | [08](08-GPUS.md) | Gate B3 e 3 meses de dados |
| R6 | Mistura de dados entre empresas ao escalar | 3 | 5 | 15 | F21, F12 | `org_id` + RLS + B5 |
| R7 | Fuga de segredos em servidor Linux | 3 | 4 | 12 | F11 | Backend de segredos adequado |
| R8 | Regressões silenciosas por falta de CI e harnesses não portáveis | 4 | 3 | 12 | F13 | Runner único e CI |
| R9 | Qualidade dos modelos pequenos insuficiente para Law/Finance/código | 4 | 3 | 12 | F22 | B4 e router híbrido |
| R10 | Laboratório carregado pela produção sem fronteira clara | 3 | 3 | 9 | F16, F17 | Flag `AURORA_LAB`, pacote de produção mínimo |
| R11 | Dependência de uma só pessoa/máquina (Acer, Windows) | 4 | 4 | **16** | Arquitetura atual | Implantação reprodutível em Linux; backups e restauro testados |
| R12 | Documentação contraditória que leva a decisões com base em dados históricos | 3 | 2 | 6 | F26 | Fonte única de estado, gerada pelo CI |
| R13 | Licenças de modelos incompatíveis com uso comercial | 2 | 4 | 8 | F25 | Revisão jurídica por modelo |
| R14 | Variação de preços ou câmbio de GPU e API | 3 | 2 | 6 | [08](08-GPUS.md) | Contingência de 5 k€; contratos mensais |
