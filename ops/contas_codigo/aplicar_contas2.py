"""Contas com código v2: limpa o programa (blocos ```, \\n literais) e diz nas limitações porque falhou (última linha do erro)."""
import sys, pathlib
o = pathlib.Path(sys.argv[1]) / "orchestrator.py"; s = o.read_text(encoding="utf-8")
if "_limpar_codigo" in s: print("já tinha"); sys.exit(0)
pares = [
 ('    cod = str((d or {}).get("codigo") or "").strip()\n',
  '    cod = _limpar_codigo(str((d or {}).get("codigo") or ""))\n'),
 ('    except SyntaxError: run.limits.append("Contas por código: o programa não era válido; respondi sem ele."); return\n',
  '    except SyntaxError as e: run.limits.append("Contas por código: o programa não era válido (%s, linha %s); respondi sem ele." % (e.msg, e.lineno)); return\n'),
 ('        run.limits.append("Contas por código: o programa não terminou bem; respondi sem ele."); return\n',
  '        ult = (r["stderr"].strip().splitlines() or ["sem linha RESULTADO na saída"])[-1][:160]\n'
  '        run.limits.append("Contas por código: o programa não terminou bem (%s); respondi sem ele." % ult); return\n'),
 ('\n\nasync def s_codigo(run, text, out):',
  '''


def _limpar_codigo(c):
    import re as _re
    c = c.strip()
    m = _re.search(r"```(?:python|py)?\\s*\\n(.*?)```", c, _re.S)
    if m: c = m.group(1)
    if "\\n" not in c and "\\\\n" in c: c = c.replace("\\\\n", "\\n").replace("\\\\t", "\\t")
    return c.strip()


async def s_codigo(run, text, out):'''),
]
for a, b in pares:
    if s.count(a) != 1: sys.exit("FALHA: %d x %r" % (s.count(a), a[:60]))
    s = s.replace(a, b)
o.write_text(s, encoding="utf-8"); print("orchestrator.py corrigido (contas v2)")
