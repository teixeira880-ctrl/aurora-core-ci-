# Serviços da GPU de produção (cópia de 17/12/2026 23:25)

Unidades systemd tal como estão na GPU Scaleway (H100, aurora-gpu). Sem segredos: as chaves vivem em /etc/aurora/aurora.env, que nunca entra no git.
O código Python do core e do gateway em produção foi comparado ficheiro a ficheiro com este ramo: igual.
Também iguais: router.py (ops/vllm_producao), ponte_vllm.py (ops/vllm_qwen4), leitor.py (ops/leitor_plantas), ciclo_noturno.sh (ops/noturno).

Principais:
- aurora-qwen4-vllm: qwen4 (aurora-pro) no vLLM, Docker, porta 8802 — desde 17/12.
- aurora-ponte: traduz a API do Ollama para o vLLM do qwen4 (11437), reserva no Ollama.
- aurora-router (+ aurora-router.service.d/ponte.conf): 11436, aurora-4b → vLLM 8799, resto → ponte.
- aurora-vllm: aurora-4b no vLLM (8799). aurora-core (8781), aurora-gateway (8790), aurora-noturno (ciclo às 00:00 Paris).
