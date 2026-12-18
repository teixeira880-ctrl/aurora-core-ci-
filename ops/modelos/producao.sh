#!/bin/bash
# 1) respostas até 4096 tokens (o Qwen4 pensa antes de responder e 2048 ainda cortava o pedido do dossier) + regressão
E=/etc/aurora/aurora.env; T=$(date +%Y%m%d%H%M); cp $E $E.antes_4096_$T
grep -q '^AUA_TOKENS_RESPOSTA=' $E && sed -i 's/^AUA_TOKENS_RESPOSTA=.*/AUA_TOKENS_RESPOSTA=4096/' $E || echo 'AUA_TOKENS_RESPOSTA=4096' >> $E
systemctl restart aurora-gateway aurora-worker; sleep 8
R=$(bash /root/reg_check4.sh 2>&1 | grep -E "RESULTADO|FALHA"); echo "$R"
echo "$R" | grep -q "RESULTADO: 24/24" || { cp $E.antes_4096_$T $E; systemctl restart aurora-gateway aurora-worker; echo "4096 REVERTIDO"; }
# 2) fotografia do que está em produção, sem segredos
S=/scratch/producao; rm -rf $S; mkdir -p $S/opt-aurora-core $S/systemd $S/etc-aurora
cd /opt/aurora/core && tar --exclude='.git' --exclude='__pycache__' --exclude='*.pyc' --exclude='venv' --exclude='.venv' --exclude='data' --exclude='logs' \
  --exclude='*.antes*' --exclude='*.anterior' --exclude='*.bak' --exclude='*.orig' --exclude='node_modules' --exclude='*.gguf' --exclude='*.safetensors' --exclude='*.bin' \
  --exclude='secrets' --exclude='*.env' --exclude='keys.json' --exclude='*.key' --exclude='*.pem' -cf - . | tar -xf - -C $S/opt-aurora-core
cp /etc/systemd/system/aurora-*.service /etc/systemd/system/aurora-*.timer $S/systemd/ 2>/dev/null
mkdir -p $S/systemd/ollama.service.d && cp /etc/systemd/system/ollama.service.d/*.conf $S/systemd/ollama.service.d/ 2>/dev/null
# variáveis de ambiente: nomes e valores não secretos; tudo o que pareça segredo fica ***
python3 - <<'PY'
import re
out = []
for l in open("/etc/aurora/aurora.env"):
    l = l.rstrip("\n")
    m = re.match(r"\s*([A-Za-z_][A-Za-z0-9_]*)=(.*)", l)
    if not m: out.append(l if l.strip().startswith("#") or not l.strip() else "# (linha omitida)"); continue
    k, v = m.groups()
    if re.search(r"KEY|SECRET|TOKEN|PASS|PRIVATE|CRED|AUTH|SIGN|SALT|COOKIE|SESSION", k, re.I) or re.search(r"(sk-|ghp_|gho_|xox|AKIA|-----BEGIN)", v): v = "***"
    out.append(k + "=" + v)
open("/scratch/producao/etc-aurora/aurora.env.sem-segredos", "w").write("\n".join(out) + "\n")
PY
{ echo "ollama:"; ollama list | awk 'NR>1{print "  "$1, $3, $4}'; echo "modelos em uso:"; grep -E "^(CORE_|AURORA_MODELO|AUA_TOKENS)" $S/etc-aurora/aurora.env.sem-segredos; } > $S/MODELOS.txt
# verificação de segredos no que vai sair
grep -rIlE "(sk-[A-Za-z0-9]{20,}|ghp_[A-Za-z0-9]{30,}|AKIA[0-9A-Z]{16}|-----BEGIN [A-Z ]*PRIVATE KEY|xox[bp]-[A-Za-z0-9-]{20,})" $S && { echo "SEGREDO_ENCONTRADO — não enviar"; exit 1; }
cd /scratch && tar -czf producao.tgz producao && ls -la producao.tgz && echo "ficheiros: $(find producao -type f | wc -l)"
echo FIM_PRODUCAO
