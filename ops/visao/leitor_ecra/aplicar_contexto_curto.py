"""s_document: em documentos curtos (≤ 6000 caracteres) o modelo recebe o texto todo como passagens,
em vez de só as linhas devolvidas pela pesquisa (que podia dar apenas o título e levar a «não permitem responder»).
A verificação de números contra as passagens mantém-se. Idempotente."""
import sys, pathlib
o = pathlib.Path(sys.argv[1]) / "orchestrator.py"; s = o.read_text(encoding="utf-8")
if "DOC_CURTO" in s: print("já tinha"); sys.exit(0)
a = '''            ev = await run.worker("evidence", "research.search", documents=srcs, queries=queries, limit=3)
            evid = ev.get("evidence") or []
'''
b = '''            if sum(len(v) for v in srcs.values()) <= DOC_CURTO:   # documento curto: o texto todo é a evidência
                evid = [{"source": k, "quote": v} for k, v in srcs.items()]
            else:
                ev = await run.worker("evidence", "research.search", documents=srcs, queries=queries, limit=3)
                evid = ev.get("evidence") or []
'''
if s.count(a) != 1: sys.exit("FALHA: bloco de evidência encontrado %d vezes" % s.count(a))
s = s.replace(a, b)
a2 = "\n\nasync def s_document("
s = s.replace(a2, "\n\nDOC_CURTO = 6000" + a2, 1)
o.write_text(s, encoding="utf-8"); print("orchestrator.py corrigido (contexto curto)")
