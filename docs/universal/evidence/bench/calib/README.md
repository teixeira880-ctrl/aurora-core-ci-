# Calibração — protocolo general-v4 (inferência real em CPU)

- **Braços:** `direct-fast` = granite3.3:2b Q4_K_M; `direct-pro` = Qwen3-4B Q4_K_M com /no_think. A produção usa o build 2507 instruct.
- **Runtime:** adaptador de desenvolvimento llama-cpp-python, contentor com 4 vCPU. Não é o runtime de produção.
- **Amostra:** `ops/bench/general/sample_calib.json` (semente 20261210), 60 itens por suíte; inclui os 15 itens do piloto.
- **Completude:** 360/360 registos por braço, sem duplicados e sem erros de transporte por responder. Nenhum item de código teve timeout ou erro de recursos, nem nas notas guardadas nem na re-avaliação (`check_complete_regraded.json`, com o CPU livre).
- **Execuções:** houve uma interrupção (reinício do contentor). A execução foi retomada a partir dos registos gravados e o último registo de cada braço foi validado antes de retomar.
- **Ficheiros congelados:** hashes de avaliador, sandbox, `exactmath`, adaptador, amostra e pesos em `grader_sha256.txt`.
- **Resultados:** `report_calib.json`. Este conjunto serve para decidir as rotas; a confirmação é feita no held-out.
