"""Banco de plantas reais da Aurora: mede o que a Aurora devolve para processos verdadeiros e compara com a referência.
Corre na GPU. Ficheiros e referências em /scratch/banco_plantas (fora do repositório e fora do treino).
Uso: medir.py [caso ...]   (sem argumentos: todos os que têm referência)"""
import base64, glob, json, os, re, sys, time, urllib.request, urllib.error
sys.path.insert(0, "/opt/aurora/core/aurora_unified"); import keystore
B = "/scratch/banco_plantas"; GW = "http://127.0.0.1:8790"
PERG = ("Lê este processo de arquitetura. Para cada página que seja uma planta de piso, indica o nível, a escala e todas as divisões "
        "com a área em m². Responde só com JSON: {\"paginas\":[{\"pagina\":1,\"nivel\":\"\",\"escala\":\"1:100\",\"divisoes\":[{\"nome\":\"\",\"area_m2\":0}]}]}")
NADA = re.compile(r"nenhum (desenho|ficheiro|anexo)|não (recebi|vejo|consigo ver)|no (drawing|image|file)", re.I)

def nums(txt): return [float(x.replace(",", ".")) for x in re.findall(r"\d+[.,]\d+", txt or "")]

def chama(rota, corpo, key):
    t = time.time(); rq = urllib.request.Request(GW + rota, json.dumps(corpo).encode(), {"Content-Type": "application/json", "Authorization": "Bearer " + key})
    try:
        with urllib.request.urlopen(rq, timeout=900) as r: j = json.loads(r.read())
    except urllib.error.HTTPError as e: j = {"erro_http": e.code, "msg": e.read()[:300].decode("utf-8", "replace")}
    except Exception as e: j = {"erro": str(e)[:200]}
    return j, round(time.time() - t, 1)

def avalia(ref, txt):
    tol = ref["tolerancia"]["area_rel"]; ns = nums(txt); res = []
    for pg, p in ref["paginas"].items():
        for nome, a in list((p.get("divisoes") or {}).items()) + list((p.get("apartamentos") or {}).items()):
            ok = any(abs(n - a) <= tol * a for n in ns); res.append(("p%s %s %.2f" % (pg, nome, a), ok))
        if p.get("escala") and p.get("divisoes") or p.get("apartamentos"):
            res.append(("p%s escala %s" % (pg, p["escala"]), p["escala"] in (txt or "")))
    return res

def main():
    casos = sys.argv[1:] or [os.path.basename(f)[4:-5] for f in sorted(glob.glob(B + "/referencias/ref_*.json"))]
    key, kid = keystore.create(label="banco-plantas-temporario", scopes=["chat", "vision", "files", "documents", "plans", "orchestrate"], rate_chat=20)
    out = {"quando": time.strftime("%Y-%m-%d %H:%M"), "casos": {}}
    try:
        for c in casos:
            ref = json.load(open(B + "/referencias/ref_%s.json" % c)); raw = open(B + "/originais/" + ref["ficheiro"], "rb").read()
            b64 = base64.b64encode(raw).decode(); r = {}
            j, s = chama("/v1/chat/completions", {"model": "aurora-pro", "max_tokens": 4000, "messages": [{"role": "user", "content": [
                {"type": "text", "text": PERG}, {"type": "file", "file": {"filename": ref["ficheiro"], "file_data": "data:application/pdf;base64," + b64}}]}]}, key)
            txt = j.get("choices", [{}])[0].get("message", {}).get("content") if "choices" in j else json.dumps(j, ensure_ascii=False)
            r["chat"] = {"segundos": s, "resposta": (txt or "")[:6000]}
            j, s = chama("/v1/aurora/run", {"input": PERG, "files": [{"filename": ref["ficheiro"], "data_base64": b64}]}, key)
            r["run"] = {"segundos": s, "estado": j.get("status"), "resposta": str(j.get("answer") or j)[:6000],
                        "paginas_lidas": (j.get("document") or {}).get("page_count")}
            for rota in ("chat", "run"):
                a = avalia(ref, r[rota]["resposta"]); r[rota]["acertos"] = sum(ok for _, ok in a); r[rota]["total"] = len(a)
                r[rota]["falhas"] = [n for n, ok in a if not ok]; r[rota]["nada_recebido"] = bool(NADA.search(r[rota]["resposta"]))
                print("%-10s %-5s %3d/%-3d %6.1fs  nada_recebido=%s" % (c, rota, r[rota]["acertos"], r[rota]["total"], r[rota]["segundos"], r[rota]["nada_recebido"]))
            out["casos"][c] = r
    finally:
        keystore.revoke(kid)
    os.makedirs(B + "/resultados", exist_ok=True); f = B + "/resultados/%s.json" % time.strftime("%Y%m%d_%H%M")
    json.dump(out, open(f, "w"), ensure_ascii=False, indent=1); print("RESULTADO", f)

if __name__ == "__main__": main()
