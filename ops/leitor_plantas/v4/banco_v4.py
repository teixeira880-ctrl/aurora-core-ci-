"""Banco do leitor v4 na GPU. Falha (exit 1) se Conflans PDF não der os valores certos, se a rota falhar, ou se o modo imagem entregar algum valor errado."""
import json, base64, time, sys, collections, importlib.util, urllib.request, os
import pymupdf
sys.path.insert(0, "/opt/aurora/core/aurora_unified")
for l in open("/etc/aurora/aurora.env"):
    if "=" in l and not l.startswith("#"): k, v = l.strip().split("=", 1); os.environ.setdefault(k, v.strip('"'))
import keystore
sp = importlib.util.spec_from_file_location("lp", "/opt/aurora-plantas/leitor.py"); L = importlib.util.module_from_spec(sp); sp.loader.exec_module(L)
B = "/scratch/banco_plantas/originais/"; R = "/scratch/banco_plantas/resultados/"; os.makedirs("/scratch/banco_plantas/imagens", exist_ok=True)
REF = {17: [280.3, 10.61, 14.4, 6.6, 3.43], 18: [15.1, 10.2, 4.47, 29.98, 12.23, 5.4, 31.49, 3.18, 1.22, 3.35, 31.49, 1.22, 15.1, 10.2, 4.47, 3.35, 47.61, 65.83, 65.83],
       19: [14.09, 9.89, 4.29, 29.1, 11.63, 5.4, 28.55, 3.18, 1.22, 3.25, 28.55, 1.22, 14.09, 9.89, 4.29, 3.25, 46.13, 59.52, 61.29]}
ok = True
def vals(p): return [round(d["area_escrita_m2"], 2) for d in p["divisoes"] + p["totais"] if d.get("area_escrita_m2") is not None]
k, kid = keystore.create(label="teste-banco-v4-temp", scopes=["plans"], rate_chat=10)
def rota(nome, dados, pags=None):
    corpo = {"file": {"filename": nome, "data_base64": base64.b64encode(dados).decode()}}
    if pags: corpo["pages"] = pags
    return json.load(urllib.request.urlopen(urllib.request.Request("http://127.0.0.1:8790/v1/plans/read", json.dumps(corpo).encode(),
                     {"Content-Type": "application/json", "Authorization": "Bearer " + k}), timeout=1200))
try:
    print("-- 1. Conflans PDF pela rota (p17-19)")
    r = rota("Conflans_PC.pdf", open(B + "Conflans_PC.pdf", "rb").read(), [17, 18, 19])
    for p in r["pages"]:
        c = sorted(vals(p)) == sorted(REF[p["pagina"]]) and p["escala"]["valor"] == 100; ok &= c
        print("   p%d %s escala %s %.1fs" % (p["pagina"], "CERTO" if c else "DIFERENTE", p["escala"]["valor"], p["_segundos"]))
    print("-- 2. Conflans só imagem (PNG 110 e 150 dpi, 2 execuções cada)")
    d = pymupdf.open(B + "Conflans_PC.pdf"); tot = collections.Counter()
    for pg in (17, 18, 19):
        for dpi in (110, 150):
            f = "/scratch/banco_plantas/imagens/conflans_p%d_%d.png" % (pg, dpi); d[pg - 1].get_pixmap(dpi=dpi).save(f)
            leit = []
            for vez in (1, 2):
                t = time.time(); p = rota(os.path.basename(f), open(f, "rb").read())["pages"][0]; v = vals(p)
                ref = collections.Counter(REF[pg]); certos = sum((collections.Counter(v) & ref).values()); errados = sorted((collections.Counter(v) - ref).elements())
                tot["entregues"] += len(v); tot["certos"] += certos; tot["errados"] += len(errados); tot["total"] += len(REF[pg]); tot["a_confirmar"] += len(p["ilegivel"])
                leit.append(sorted(v)); ok &= not errados
                print("   p%d %ddpi vez %d: %d/%d certos, errados %s, a confirmar %d, escala %s, %.0fs" % (pg, dpi, vez, certos, len(REF[pg]), errados, len(p["ilegivel"]), p["escala"]["valor"], time.time() - t))
            tot["repetivel"] += leit[0] == leit[1]; tot["pares"] += 1
    print("   RESUMO imagem: %s" % dict(tot))
    print("-- 3. DXF pela rota")
    for f in ("/root/fx_planta_mm.dxf", "/root/fx_plan_test.dxf"):
        p = rota(os.path.basename(f), open(f, "rb").read())["pages"][0]
        print("   %s: divisões %s totais %s cotas %s" % (os.path.basename(f), [(x["nome"], x["area_escrita_m2"]) for x in p["divisoes"]], [(x["nome"], x["area_escrita_m2"]) for x in p["totais"]], p["cotas"]))
finally:
    keystore.revoke(kid)
print("-- 4. banco completo v4 (leitor direto)")
for f in ("Conflans_PC.pdf", "01_PC_LaCourneuve_plans.pdf", "Processo PC Ponta Delgada - Rua da Fonte 8B.pdf", "ARQ08_Pecas_Desenhadas.pdf"):
    doc = pymupdf.open(B + f); o = R + "aurora_v4_" + f.replace(" ", "_")[:30] + ".jsonl"; t = time.time(); mx = 0; inval = 0
    with open(o, "w") as out:
        for i in range(len(doc)):
            p = L.ler_pagina(doc, i); mx = max(mx, p["_segundos"]); inval += bool(list(L.VALIDA.iter_errors({k: v for k, v in p.items() if k != "_segundos"})))
            out.write(json.dumps(p, ensure_ascii=False) + "\n")
    print("   %s: %d páginas %.0fs (máx %.0fs/página) JSON inválido %d" % (f, len(doc), time.time() - t, mx, inval))
print("BANCO_V4", "OK" if ok else "FALHOU")
sys.exit(0 if ok else 1)
