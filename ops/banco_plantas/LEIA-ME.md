# Banco de plantas reais

Processos verdadeiros com resultados certos conhecidos. Servem só para testar e nunca para treinar.
Os ficheiros e as referências ficam na GPU em /scratch/banco_plantas e não entram no repositório, porque são dados de clientes.

- `medir.py`: envia cada processo pelas rotas que o ConstruPilot usa (/v1/chat/completions com ficheiro e /v1/aurora/run) e compara a resposta com a referência.
- Referências: `referencias/ref_<caso>.json`, com os valores impressos no próprio dossier e confirmados por Martinho.
- Linha de base de 14/12/2026 11:24 UTC, caso Conflans: rota chat 9/14 (falha todo o rés-do-chão e troca os níveis), rota run 0/14 («Não encontrei no documento passagem»).

Regra: a Aurora só volta a ler plantas no ConstruPilot quando o banco der 100 %, e cada deploy que piore o banco é revertido.
