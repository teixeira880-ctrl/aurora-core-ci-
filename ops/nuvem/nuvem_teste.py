"""Teste real da Aurora na nuvem com a chave do telemóvel (lida do ficheiro; nunca impressa)."""
import sys, time, httpx
HOST = sys.argv[1]
key = open(r"C:\temp\aurora-run\secrets\chave_telemovel.txt", encoding="ascii").read().strip()
base = "https://%s/v1" % HOST
c = httpx.Client(timeout=300, headers={"Authorization": "Bearer " + key})
def show(t, r, ms): print("%-40s HTTP %d  %6d ms  %s" % (t, r.status_code, ms, r.text[:300].replace("\n", " ")))
t = time.time(); r = c.get(base + "/models"); show("GET /v1/models", r, (time.time()-t)*1000)
for q in ["Olá, como te chamas?",
          "Volume de betão de 4 sapatas de 1,20 x 1,20 x 0,40 m",
          "Num percurso acessível, que largura útil mínima devem ter os vãos de porta?",
          "Quelle est la largeur minimale d'une porte d'entrée de logement accessible ?"]:
    t = time.time(); r = c.post(base + "/aurora/run", json={"input": q, "options": {"memory": True}})
    try:
        j = r.json(); print("%-40s HTTP %d  %6d ms  [%s] mem=%s\n    %s" % (q[:40], r.status_code, (time.time()-t)*1000, j.get("status"),
              [n.get("name") for n in j.get("memory_used", [])], (j.get("answer") or r.text)[:400].replace("\n", " ")))
    except Exception: show(q[:40], r, (time.time()-t)*1000)
for p in ["/admin", "/v1/aurora/memory", "/v1/files", "/docs"]:
    r = httpx.get("https://%s%s" % (HOST, p), timeout=20); print("%-40s HTTP %d (fechado ao exterior?)" % (p, r.status_code))
