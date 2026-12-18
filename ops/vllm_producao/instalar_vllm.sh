#!/bin/bash
set -u
A=/opt/aurora-vllm; E=/etc/aurora/aurora.env; C=/root/noturno_src/ciclo_noturno.sh; B=/root/backup_vllm_$(date +%Y%m%d%H%M)
mkdir -p $B $A/tokenizer && cp $E $B/aurora.env && cp $C $B/ && chmod 600 $B/aurora.env && echo "backup $B"
while systemctl is-active --quiet aurora-noturno.service; do echo "ciclo noturno a correr, espero"; sleep 60; done
export PIP_CACHE_DIR=/scratch/pipcache TMPDIR=/scratch/tmp
[ -x $A/venv-gguf/bin/vllm ] || { python3 -m venv $A/venv-gguf && $A/venv-gguf/bin/pip install -q --upgrade pip && $A/venv-gguf/bin/pip install -q "vllm==0.10.2" gguf 2>&1 | tail -1; }
$A/venv-gguf/bin/pip install -q "transformers==4.56.2" 2>&1 | tail -1
$A/venv-gguf/bin/python -c "import vllm; print('vllm', vllm.__version__)" || { echo FALHA_VENV; exit 1; }
HF_HOME=/scratch/hf $A/venv-gguf/bin/python -c "
from huggingface_hub import snapshot_download as s
print(s('Qwen/Qwen3-4B-Instruct-2507', local_dir='$A/tokenizer', allow_patterns=['tokenizer*','vocab.json','merges.txt','config.json','generation_config.json','special_tokens_map.json']))" | tail -1
cp /root/router.py $A/router.py; install -m 755 /root/aurora-vllm-recarregar /usr/local/bin/aurora-vllm-recarregar
cat > /etc/systemd/system/aurora-vllm.service <<'U'
[Unit]
Description=Aurora vLLM (modelo rápido aurora-4b, mesmo GGUF do Ollama)
After=network.target ollama.service
[Service]
Environment=HF_HUB_OFFLINE=1
Environment=VLLM_NO_USAGE_STATS=1
ExecStart=/opt/aurora-vllm/venv-gguf/bin/vllm serve /opt/aurora-vllm/aurora-4b.gguf --tokenizer /opt/aurora-vllm/tokenizer --hf-config-path /opt/aurora-vllm/tokenizer --served-model-name aurora-4b --host 127.0.0.1 --port 8799 --gpu-memory-utilization 0.25 --max-model-len 32768 --enable-prefix-caching --disable-log-requests
Restart=on-failure
RestartSec=20
[Install]
WantedBy=multi-user.target
U
cat > /etc/systemd/system/aurora-router.service <<'U'
[Unit]
Description=Aurora router de modelos (vLLM para a aurora-4b, Ollama para o resto e como reserva)
After=network.target
[Service]
ExecStart=/usr/bin/python3 /opt/aurora-vllm/router.py
Restart=always
RestartSec=3
[Install]
WantedBy=multi-user.target
U
systemctl daemon-reload && systemctl enable --now aurora-router && systemctl enable aurora-vllm
/usr/local/bin/aurora-vllm-recarregar || { journalctl -u aurora-vllm -n 25 --no-pager | cut -c1-220; echo "FALHA_VLLM: nada mudou na produção"; systemctl disable --now aurora-vllm aurora-router; exit 1; }
nvidia-smi --query-gpu=memory.used --format=csv,noheader
# teste direto: mesmo pedido no vLLM e no Ollama
python3 - <<'P'
import json, urllib.request
def q(port):
    d = {"model": "aurora-4b", "messages": [{"role": "user", "content": "Em duas frases: o que é uma viga?"}], "max_tokens": 120, "temperature": 0}
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:%d/v1/chat/completions" % port, json.dumps(d).encode(), {"Content-Type": "application/json"}), timeout=120))["choices"][0]["message"]["content"]
print("vLLM  :", q(8799)[:200].replace("\n", " ")); print("Ollama:", q(11434)[:200].replace("\n", " ")); print("router:", q(11436)[:120].replace("\n", " "))
print(urllib.request.urlopen("http://127.0.0.1:11436/router/estado").read().decode())
P
# ligar o núcleo ao router
grep -q '^CORE_OLLAMA_URL=' $E && sed -i 's#^CORE_OLLAMA_URL=.*#CORE_OLLAMA_URL=http://127.0.0.1:11436#' $E || echo 'CORE_OLLAMA_URL=http://127.0.0.1:11436' >> $E
systemctl restart aurora-core; sleep 10
# ciclo noturno: vLLM desligado durante o treino/exames; no fim (sucesso ou erro) volta com os pesos em produção
grep -q aurora-vllm $C || sed -i 's#^( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) \& VIVO=\$!; trap "kill \$VIVO" EXIT#systemctl stop aurora-vllm 2>/dev/null   \# o router usa o Ollama durante a noite\n( while true; do touch /var/lib/aurora/data/usage/instalacao.jsonl; sleep 120; done ) \& VIVO=$!; trap "kill $VIVO; /usr/local/bin/aurora-vllm-recarregar" EXIT#' $C
grep -n "aurora-vllm" $C | head -3; bash -n $C || { cp $B/ciclo_noturno.sh $C; echo "ciclo reposto"; }
R=$(bash /root/reg_check4.sh 2>&1); echo "$R" | grep -E "[0-9]+ */ *24" | tail -1
curl -s http://127.0.0.1:11436/router/estado; echo
if echo "$R" | grep -qE "24 */ *24"; then echo "== REGRESSAO_OK"
else echo "$R" | grep -iE "falh|fail" | head -5; echo "== REGRESSAO_FALHOU: reverter"; cp $B/aurora.env $E; cp $B/ciclo_noturno.sh $C; systemctl restart aurora-core; systemctl disable --now aurora-vllm aurora-router; sleep 10; bash /root/reg_check4.sh 2>&1 | grep -E "[0-9]+ */ *24" | tail -1; fi
