"""Gateway: guardar no registo de uso o TIPO e o motivo-modelo dos erros 4xx/5xx (sem dados pessoais).
Antes: os 400 do core apareciam só como status 400, sem motivo.
- app.py (Guard.snd): captura até 4 KB do corpo de respostas >= 400 e extrai error.type / error.code / message.
  A mensagem é cortada no primeiro ':' (fica o modelo da frase, sem nomes de ficheiro nem texto do utilizador), máx 80.
- usage.py: record(..., er="") -> campo "er".
Idempotente. Uso: python3 aplicar_erros400.py /opt/aurora/core/aurora_unified
"""
import sys, re, pathlib
D = pathlib.Path(sys.argv[1])
app = D / "app.py"; s = app.read_text(encoding="utf-8")
if "_erro_resumo" not in s:
    a1 = 'status = [0]; cap = [bytearray(), False]'
    b1 = 'status = [0]; cap = [bytearray(), False]; errcap = bytearray()'
    a2 = '            if m["type"] == "http.response.body" and cap[1] and len(cap[0]) < 2_500_000: cap[0] += m.get("body", b"")'
    b2 = a2 + '\n            if m["type"] == "http.response.body" and status[0] >= 400 and len(errcap) < 4096: errcap.extend(m.get("body", b"")[:4096 - len(errcap)])'
    a3 = '                      tin=tin, tout=tout, rej=rj, rid=rid, light=light)'
    b3 = '                      tin=tin, tout=tout, rej=rj, rid=rid, light=light, er=_erro_resumo(errcap) if st >= 400 else "")'
    a4 = 'app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)'
    b4 = '''def _erro_resumo(b):
    """Tipo e modelo da mensagem de erro, sem conteúdo do utilizador (corta no primeiro ':' e em aspas)."""
    try:
        e = json.loads(bytes(b).decode("utf-8", "replace")); e = e.get("error", e) if isinstance(e, dict) else {}
        if not isinstance(e, dict): return ""
        t = str(e.get("type") or e.get("code") or "")[:40]
        msg = re.split(r"[:«\\"“(]", str(e.get("message") or e.get("detail") or ""), 1)[0].strip()[:80]
        return (t + "|" + msg) if msg else t
    except Exception: return "?"


''' + a4
    for a, b in ((a1, b1), (a2, b2), (a3, b3), (a4, b4)):
        n = s.count(a)
        if n != 1: sys.exit("FALHA: padrão encontrado %d vezes: %s" % (n, a[:70]))
        s = s.replace(a, b)
    if not re.search(r"^import re\b|^import .*\bre\b", s, re.M): s = "import re\n" + s
    app.write_text(s, encoding="utf-8"); print("app.py corrigido")
else: print("app.py já tinha a correção")
u = D / "usage.py"; t = u.read_text(encoding="utf-8")
if 'er=""' not in t:
    a = 'rej="", rid="", light=False):\n        e = {'
    if t.count(a) != 1: sys.exit("FALHA usage.py")
    t = t.replace(a, 'rej="", rid="", light=False, er=""):\n        e = {')
    a = '        if light: e["l"] = 1\n'
    t = t.replace(a, a + '        if er: e["er"] = str(er)[:120]\n', 1)
    u.write_text(t, encoding="utf-8"); print("usage.py corrigido")
else: print("usage.py já tinha a correção")
