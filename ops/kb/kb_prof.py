"""Obtém o texto consolidado oficial dos diplomas profissionais (DRE; RGPD no EUR-Lex) e junta-os ao índice da base de legislação.
Só hosts oficiais; 1 pedido por diploma, 3 s entre pedidos. Diploma com menos de 10 artigos lidos não entra (página vazia ou SPA).
Uso: python kb_prof.py DIR_CORE_UNIFIED KB_DIR"""
import html, json, re, sys, time, urllib.request
from pathlib import Path
sys.path.insert(0, sys.argv[1]); import kb
KB = Path(sys.argv[2]); RAW = KB / "raw_prof"; RAW.mkdir(parents=True, exist_ok=True)
OK_HOSTS = ("data.dre.pt", "dre.pt", "diariodarepublica.pt", "www.diariodarepublica.pt", "files.diariodarepublica.pt", "eur-lex.europa.eu")
D = [("CT", "lei", "7", "2009"), ("SST", "lei", "102", "2009"), ("ESTALEIROS", "dec-lei", "273", "2003"), ("SNC", "dec-lei", "158", "2009"),
     ("CIRC", "dec-lei", "442-b", "1988"), ("CIRS", "dec-lei", "442-a", "1988"), ("LGT", "dec-lei", "398", "1998"), ("CSC", "dec-lei", "262", "1986"),
     ("CC", "dec-lei", "47344", "1966"), ("LEI-RGPD", "lei", "58", "2019"), ("CPUB", "dec-lei", "330", "1990"), ("CCP", "dec-lei", "18", "2008")]
URLS = {s: ["https://data.dre.pt/eli/%s/%s/%s/p/cons/pt/html" % (t, n, y)] for s, t, n, y in D}
URLS["RGPD"] = ["https://eur-lex.europa.eu/legal-content/PT/TXT/HTML/?uri=CELEX:32016R0679"]

def get(url):
    req = urllib.request.Request(url, headers={"User-Agent": "Aurora-KB/1.0 (consulta de legislacao)"})
    with urllib.request.urlopen(req, timeout=60) as r:
        if r.geturl().split("/")[2] not in OK_HOSTS: raise RuntimeError("redirecionado para fora")
        return r.read(40 * 1024 * 1024).decode("utf-8", "ignore"), r.geturl()

def texto(h):
    h = re.sub(r"(?is)<(script|style|noscript)[^>]*>.*?</\1>", " ", h)
    h = re.sub(r"(?i)<br\s*/?>|</(p|div|h\d|li|tr|td|section|article|span class=\"oj-ti-art\")>", "\n", h)
    t = html.unescape(re.sub(r"<[^>]+>", " ", h))
    return "\n".join(re.sub(r"[ \t\u00a0]+", " ", l).strip() for l in t.splitlines() if l.strip())

novos = []
for s, us in URLS.items():
    for u in us:
        try:
            h, final = get(u); t = texto(h)
            arts = kb.parse("FONTE: %s\n%s" % (final, t), s)
            print("%-10s %-4s artigos=%d %s" % (s, "ok" if len(arts) >= 10 else "POUCO", len(arts), final[:80]), flush=True)
            if len(arts) >= 10:
                (RAW / ("AURORA_KB_%s.txt" % s)).write_text("FONTE: %s\nOBTIDO: %s\n%s" % (final, time.strftime("%Y-%m-%d"), t), encoding="utf-8")
                novos += [dict(a, pais="PT") for a in arts]; break
        except Exception as e:
            print("%-10s ERRO %s: %s" % (s, type(e).__name__, str(e)[:120]), flush=True)
        time.sleep(3)

idxf = KB / "index.json"
old = json.loads(idxf.read_text(encoding="utf-8")) if idxf.exists() else {"artigos": []}
if idxf.exists(): (KB / ("index.json.antes_prof_%s" % time.strftime("%Y%m%d%H%M"))).write_text(idxf.read_text(encoding="utf-8"), encoding="utf-8")
siglas = {a["diploma"] for a in novos}
arts = [a for a in old["artigos"] if not (a.get("pais", "PT") == "PT" and a["diploma"] in siglas)] + novos
docs = [kb.tokens(a["diploma"] + " " + a.get("secao", "") + " " + a["texto"]) for a in arts]
df = {}
for d in docs:
    for w in set(d): df[w] = df.get(w, 0) + 1
idx = {"versao": kb.VERSAO, "artigos": arts, "len": [len(d) for d in docs], "df": df, "tf": [{w: d.count(w) for w in set(d)} for d in docs]}
tmp = Path(str(idxf) + ".tmp"); tmp.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8"); tmp.replace(idxf)
kb._CACHE.clear() if hasattr(kb, "_CACHE") else None
print("índice: antes %d artigos, agora %d (novos %d de %s)" % (len(old["artigos"]), len(arts), len(novos), sorted(siglas)))
i2 = kb.load(idxf)
for q in ("dias úteis de férias do trabalhador", "notificação de violação de dados pessoais à autoridade de controlo", "capital social mínimo sociedade anónima"):
    r = kb.search(i2, q, 1); print("  teste <%s> -> %s score=%s" % (q, kb.citar(r[0]) if r else "nada", r[0]["score"] if r else "-"))
