"""Exame «factos nus»: pergunta direta ao modelo no Ollama, SEM base de conhecimento, e verifica o valor.
Uso: python avaliar_factos.py exame.jsonl modelo [modelo ...]  → tabela por modelo, grupo (treinado/controlo) e língua"""
import json, sys, urllib.request, collections
from pathlib import Path
from factos import resposta_certa

ex = [json.loads(l) for l in Path(sys.argv[1]).read_text(encoding="utf-8").splitlines() if l.strip()]
res = {}
for mod in sys.argv[2:]:
    c = collections.Counter(); t = collections.Counter(); vazias = 0; det = []
    for it in ex:
        corpo = {"model": mod, "messages": [{"role": "user", "content": it["pergunta"]}], "stream": False,
                 "options": {"temperature": 0, "num_predict": 900}, "keep_alive": "10m"}
        r = urllib.request.Request("http://127.0.0.1:11434/api/chat", json.dumps(corpo).encode(), {"Content-Type": "application/json"})
        try:
            with urllib.request.urlopen(r, timeout=300) as f: a = json.loads(f.read())["message"]["content"]
        except Exception as x: a = ""
        if not a.strip(): vazias += 1
        ok = resposta_certa(a, it["valor"], it["unidade"])
        for k in (it["grupo"], it["grupo"] + ":" + it["lang"]): t[k] += 1; c[k] += ok
        det.append({"kb_id": it["kb_id"], "lang": it["lang"], "grupo": it["grupo"], "ok": ok, "resposta": a[:400]})
    res[mod] = {k: [c[k], t[k]] for k in sorted(t)}; res[mod]["vazias"] = vazias
    Path(sys.argv[1]).with_name("resultado_%s.json" % mod.replace(":", "_").replace("/", "_")).write_text(json.dumps(det, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"== {mod}: treinado {c['treinado']}/{t['treinado']} = {100*c['treinado']/max(1,t['treinado']):.0f} %  |  "
          f"controlo {c['controlo']}/{t['controlo']} = {100*c['controlo']/max(1,t['controlo']):.0f} %  |  vazias {vazias}", flush=True)
    for lg in ("pt", "fr", "es", "en"):
        k = "treinado:" + lg; print(f"   {lg}: treinado {c[k]}/{t[k]}", flush=True)
print("RESULTADO " + json.dumps(res, ensure_ascii=False))
