"""Sonda: que endereços do Diário da República devolvem o texto (sem JavaScript)? Só diariodarepublica.pt / dre.pt.
Grava o HTML em C:\\temp\\aurora-run\\data\\kb\\raw e um relatório em sonda_dre.json (pasta atual). Máx. 6 MB por página."""
import json, re, sys, time, urllib.request
from pathlib import Path

RAW = Path(r"C:\temp\aurora-run\data\kb\raw"); RAW.mkdir(parents=True, exist_ok=True)
ALLOWED = ("data.dre.pt", "dre.pt", "diariodarepublica.pt", "www.diariodarepublica.pt", "files.diariodarepublica.pt")
DIPLOMAS = [   # (nome, tipo ELI, número, ano, data de publicação aaaa/mm/dd)
    ("RGEU", "dec-lei", "38382", "1951", "1951/08/07"), ("RJUE", "dec-lei", "555", "1999", "1999/12/16"),
    ("REH", "dec-lei", "101-d", "2020", "2020/12/07"), ("SCIE", "dec-lei", "220", "2008", "2008/11/12"),
    ("RT-SCIE", "port", "1532", "2008", "2008/12/29"), ("ACESSIBILIDADES", "dec-lei", "163", "2006", "2006/08/08"),
    ("RRAE", "dec-lei", "129", "2002", "2002/05/11"), ("CIVA", "dec-lei", "394-b", "1984", "1984/12/26")]


def variants(t, n, y, d):
    return {"original": "https://data.dre.pt/eli/%s/%s/%s/p/dre/pt/html" % (t, n, d),
            "cons": "https://data.dre.pt/eli/%s/%s/%s/p/cons/pt/html" % (t, n, y)}


def get(url):
    host = url.split("/")[2]
    if host not in ALLOWED: return {"erro": "host não autorizado"}
    req = urllib.request.Request(url, headers={"User-Agent": "Aurora-KB/1.0 (consulta de legislação; contacto local)"})
    try:
        with urllib.request.urlopen(req, timeout=40) as r:
            final = r.geturl()
            if final.split("/")[2] not in ALLOWED: return {"erro": "redirecionado para fora: " + final}
            body = r.read(6 * 1024 * 1024 + 1)
            return {"status": r.status, "final": final, "bytes": len(body), "body": body, "ctype": r.headers.get("content-type", "")}
    except Exception as e:
        return {"erro": "%s: %s" % (type(e).__name__, str(e)[:200])}


rep = []
for nome, t, n, y, d in DIPLOMAS:
    for var, url in variants(t, n, y, d).items():
        r = get(url); body = r.pop("body", b"")
        txt = body.decode("utf-8", "ignore")
        r.update(nome=nome, variante=var, url=url, artigos=len(re.findall(r"Artigo\s+\d+", txt)),
                 texto_aprox=len(re.sub(r"<[^>]+>", " ", txt)), parece_spa=("<app-root" in txt or "__NEXT_DATA__" in txt or "OutSystems" in txt))
        if body: (RAW / ("%s__%s.html" % (nome, var))).write_bytes(body)
        rep.append(r); print(nome, var, r.get("status"), r.get("bytes"), "artigos=%s" % r["artigos"], r.get("erro", ""), r.get("final", "")[:90])
        time.sleep(2)   # sem pedidos excessivos
Path("sonda_dre.json").write_text(json.dumps(rep, ensure_ascii=False, indent=1), encoding="utf-8")
