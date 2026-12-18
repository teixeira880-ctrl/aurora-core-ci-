#!/usr/bin/env bash
# Aurora na RunPod (reserva quando a Scaleway está esgotada). Corre DENTRO do pod, a cada arranque.
# Tudo o que tem de sobreviver fica no volume persistente /workspace (modelos, venv, código, dados, chaves);
# o disco do contentor é recriado a cada arranque, por isso os pacotes do sistema são reinstalados aqui (≈1 min).
# Exposição: só a porta 8080 (proxy HTTPS da RunPod) com /health, /v1/models, /v1/aurora/run e /app/. SSH só com a chave aurora_gpu.
set -uo pipefail
W=/workspace/aurora; mkdir -p $W/logs $W/models $W/data $W/app-web; export PIP_NO_CACHE_DIR=1
exec >> $W/logs/pod_start.log 2>&1
echo "== $(date -u +%FT%TZ) arranque do pod ${RUNPOD_POD_ID:-?}"
export DEBIAN_FRONTEND=noninteractive PATH=/usr/local/bin:$PATH

echo "== pacotes do sistema"
apt-get update -qq && apt-get install -y -qq python3-venv curl ffmpeg tesseract-ocr tesseract-ocr-por tesseract-ocr-fra tesseract-ocr-spa >/dev/null || echo "AVISO: apt falhou"

echo "== Ollama"
# o binário vai para o disco do contentor (reinstalado a cada arranque, ~1 min); os modelos ficam no volume
command -v zstd >/dev/null || apt-get install -y -qq zstd >/dev/null
command -v ollama >/dev/null || curl -fsSL https://ollama.com/install.sh | sh
# O Ollama precisa de mudar permissões aos ficheiros, o que o volume global não deixa: os modelos são copiados
# do volume para o disco do contentor (rápido) e os que faltarem são descarregados e depois guardados no volume.
M=/opt/aurora/models; mkdir -p $M
cp -rn --no-preserve=mode,ownership $W/models/. $M/ 2>/dev/null
export OLLAMA_MODELS=$M OLLAMA_HOST=127.0.0.1:11434 OLLAMA_KEEP_ALIVE=-1
pkill -f "ollama serve"; sleep 1; nohup ollama serve >> $W/logs/ollama.out 2>&1 &
for i in $(seq 1 60); do curl -sf http://127.0.0.1:11434/api/version >/dev/null && break; sleep 1; done
for m in qwen3:30b-a3b-instruct-2507-q4_K_M qwen2.5vl:7b bge-m3:latest qwen3:4b-instruct-2507-q4_K_M granite3.3:2b; do
  ollama list | grep -q "^${m%%:*}:${m#*:}" || ollama pull "$m" 2>&1 | tail -1
done
ollama list
cp -rn --no-preserve=mode,ownership $M/. $W/models/ 2>/dev/null   # guarda no volume o que foi descarregado agora

echo "== código (no disco do contentor: o volume global não permite executar nem mudar permissões)"
C=/opt/aurora; mkdir -p $C
[ -f $W/aurora-core.tgz ] || { echo "ERRO: falta $W/aurora-core.tgz (enviado pelo PC)"; exit 1; }
rm -rf $C/core && mkdir $C/core && tar xzf $W/aurora-core.tgz -C $C/core --no-same-permissions
[ -x $C/venv/bin/python ] || python3 -m venv $C/venv
$C/venv/bin/pip install -q -r $C/core/requirements.txt
$C/venv/bin/pip install -q ddgs pypdfium2 faster-whisper "av<14" piper-tts >/dev/null 2>&1 || echo "AVISO: extras de voz/PDF não instalados"

echo "== dados e chaves"
if [ -f $W/aurora-dados.tgz ] && [ ! -f $W/data/.restaurado ]; then tar xzf $W/aurora-dados.tgz -C $W/data && touch $W/data/.restaurado; fi
if [ ! -f $W/aurora.env ]; then
  CK=$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))'); WT=$(python3 -c 'import secrets;print(secrets.token_urlsafe(32))')
  umask 077; cat > $W/aurora.env <<CONF
AUA_ROOT=/opt/aurora/core
AUA_DATA=$W/data
AUA_LOGS=$W/logs
AUA_SECRET_DIR=$W/secrets
AUA_SECRET_BACKEND=testfile
AURORA_API_KEY=$CK
AUA_CORE_KEY=$CK
AUA_WORKER_TOKEN=$WT
AUA_CORE_URL=http://127.0.0.1:8781
AUA_WORKER_URL=http://127.0.0.1:8782
AUA_GATEWAY_PORT=8790
AUA_WORKER_PORT=8782
CORE_PRO_MODEL=qwen3:30b-a3b-instruct-2507-q4_K_M
AURORA_VOICES=$W/voices
CONF
  mkdir -p $W/secrets
fi


if [ -f $W/chaves_telemoveis.txt ]; then   # chaves dos telemóveis (só o hash fica guardado; o ficheiro é apagado)
  (cd $C/core && set -a && . $W/aurora.env && AUA_ROOT=$C/core && set +a && $C/venv/bin/python -B $W/importar_chaves.py $W/chaves_telemoveis.txt) && { shred -u $W/chaves_telemoveis.txt 2>/dev/null || rm -f $W/chaves_telemoveis.txt; }
fi

echo "== serviços"
pkill -f "aurora-svc-" ; sleep 1   # recomeça sempre com o código acabado de instalar
corre(){ # nome, comando: reinicia sozinho se cair
  pgrep -f "aurora-svc-$1" >/dev/null && return
  nohup bash -c "exec -a aurora-svc-$1 bash -c 'cd $C/core; set -a; . $W/aurora.env; AUA_ROOT=$C/core; set +a; while true; do $2 >> $W/logs/$1.out 2>&1; sleep 3; done'" >/dev/null 2>&1 &
}
corre core "$C/venv/bin/python -B -m uvicorn server.main:app --host 127.0.0.1 --port 8781"
corre worker "$C/venv/bin/python -B aurora_unified/worker.py"
corre gateway "$C/venv/bin/python -B aurora_unified/run_gateway.py"
for i in $(seq 1 90); do curl -sf http://127.0.0.1:8790/health >/dev/null && break; sleep 1; done
echo "gateway: $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8790/health)"

echo "== HTTPS (proxy RunPod) -> Caddy :8080"
[ -x $C/caddy ] || { curl -fsSL "https://caddyserver.com/api/download?os=linux&arch=amd64" -o $C/caddy && chmod +x $C/caddy; }
cat > $W/Caddyfile <<CADDY
{
	auto_https off
	admin off
}
:8080 {
	@api path /health /v1/models /v1/aurora/run
	handle @api {
		reverse_proxy 127.0.0.1:8790 {
			transport http {
				response_header_timeout 900s
			}
		}
	}
	handle_path /app/* {
		header Cache-Control "no-cache"
		root * $W/app-web
		file_server
	}
	handle {
		respond "Aurora" 200
	}
}
CADDY
pkill -f "caddy run" ; nohup $C/caddy run --config $W/Caddyfile --adapter caddyfile >> $W/logs/caddy.out 2>&1 &
sleep 2; echo "caddy /health -> $(curl -s -o /dev/null -w '%{http_code}' http://127.0.0.1:8080/health)"
echo "== modelo principal já carregado na GPU (a primeira pergunta não espera pelo carregamento)"
curl -s -m 300 http://127.0.0.1:11434/api/generate -d '{"model":"qwen3:30b-a3b-instruct-2507-q4_K_M","prompt":"ok","keep_alive":-1,"options":{"num_predict":1}}' >/dev/null
echo "== desligar sozinho após 30 min sem uso"
pgrep -f autooff_pod.sh >/dev/null || nohup bash $W/autooff_pod.sh >/dev/null 2>&1 &
echo "ENDERECO=https://${RUNPOD_POD_ID:-POD}-8080.proxy.runpod.net"
echo "== PRONTO $(date -u +%FT%TZ)"
