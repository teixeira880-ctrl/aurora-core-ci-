#!/bin/bash
# O descarregamento do DeepSeek encheu o disco (a chave Scaleway não deixou aumentar o volume). Liberta o espaço e repõe o código.
C=/opt/aurora/core; H=/root/deepseek
echo "== espaço antes"; df -h / | tail -1
ls -la /usr/share/ollama/.ollama/models/blobs/ | grep -i partial | head
rm -f /usr/share/ollama/.ollama/models/blobs/*-partial*
echo "== espaço depois"; df -h / | tail -1
echo "== código: main.py e config.py = versões instaladas antes (híbrido 30B + 4b)"
cp $H/orig_main.py $C/server/main.py; cp $H/orig_config.py $C/aurora_unified/config.py
echo "== orchestrator: original + linha do híbrido"
cp $C/aurora_unified/orchestrator.py.antes_hibrido $C/aurora_unified/orchestrator.py
/opt/aurora/venv/bin/python - <<'PY'
p = "/opt/aurora/core/aurora_unified/orchestrator.py"; s = open(p).read()
a = '{"role": "user", "content": user[:config.MAX_CONTEXT_CHARS]}], 300, True)'
assert s.count(a) == 1
s = s.replace(a, '{"role": "user", "content": user[:config.MAX_CONTEXT_CHARS]}], 300, True, config.JSON_MODEL)'); open(p, "w").write(s); print("ok")
PY
rm -f $C/server/main.py.antes_deepseek $C/aurora_unified/config.py.antes_deepseek $C/aurora_unified/orchestrator.py.antes_deepseek /etc/aurora/aurora.env.antes_deepseek
/opt/aurora/venv/bin/python -m py_compile $C/server/main.py $C/aurora_unified/config.py $C/aurora_unified/orchestrator.py && echo "compila OK"
cmp $C/server/main.py $H/orig_main.py && cmp $C/aurora_unified/config.py $H/orig_config.py && echo "main/config iguais aos instalados antes"
grep -c "config.JSON_MODEL" $C/aurora_unified/orchestrator.py; wc -c $C/aurora_unified/orchestrator.py $C/aurora_unified/orchestrator.py.antes_hibrido
grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL|AUA_JSON_RAPIDO|CORE_THINK_MODEL|AUA_RACIOCINIO)=' /etc/aurora/aurora.env
for s in aurora-core aurora-gateway aurora-worker; do systemctl restart $s; done; sleep 6
for s in aurora-core aurora-gateway aurora-worker ollama aurora-video; do echo "$s $(systemctl is-active $s)"; done
K=$(grep ^AURORA_API_KEY= /etc/aurora/aurora.env | cut -d= -f2-)
for m in aurora-fast aurora-pro; do echo "$m: $(curl -s -m 120 http://127.0.0.1:8781/v1/chat/completions -H "Authorization: Bearer $K" -H 'Content-Type: application/json' -d "{\"model\":\"$m\",\"messages\":[{\"role\":\"user\",\"content\":\"Diz olá numa palavra.\"}],\"max_tokens\":20}" | head -c 160)"; done
du -sh /opt/aurora3d /opt/aurora-img /root/.cache/huggingface/hub/* 2>/dev/null | sort -h | tail -12
