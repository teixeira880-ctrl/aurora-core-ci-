"""Contas com código: pedidos de cálculo genérico (percentagens, juros, conversões, áreas, médias, prestações…) que os motores
determinísticos não cobrem passam a ser calculados por um programa Python escrito pelo modelo e corrido na sandbox
(sem rede). Só se aceitam números que estão no pedido (grounded); o resultado entra como facto para o modelo explicar.
Se algo falhar, o pedido segue como conversa normal (sem abstenção). Idempotente."""
import sys, pathlib
o = pathlib.Path(sys.argv[1]) / "orchestrator.py"; s = o.read_text(encoding="utf-8")
if "async def s_codigo" in s: print("já tinha"); sys.exit(0)
a = '''        return ["calc", "chat"]   # motor determinístico (cp_engines) e depois o modelo explica com o resultado como facto
    return [it]
'''
b = '''        return ["calc", "chat"]   # motor determinístico (cp_engines) e depois o modelo explica com o resultado como facto
    if it == "chat" and opts.get("calc", True) is not False and len(numbers(text)) >= 2 and CONTA.search(norm(text)):
        return ["codigo", "chat"]   # contas genéricas: programa na sandbox, o modelo explica com o resultado como facto
    return [it]
'''
if s.count(a) != 1: sys.exit("FALHA plan")
s = s.replace(a, b)
a = "\n\ndef plan(text, kinds, opts):"
FUNC = r'''

CONTA = re.compile(r"\b(calcul\w*|quanto (?:e|da|custa|fica|sao|sobra|falta)|soma\w*|some|multiplic\w*|divid\w*|percent\w*|juro\w*|prestac\w*|"
                   r"media|converte\w*|convers\w*|raiz|potencia|perimetro|hipotenusa|regra de tres|proporc\w*|desconto|iva|lucro|margem|"
                   r"combien|calcule\w*|how much|compute|calculate)\b")
CODIGO_SYS = ("Escreve um programa Python 3 curto que calcula exatamente o que o utilizador pede. Usa APENAS os números que aparecem no pedido "
              "(não inventes valores; constantes matemáticas como pi são permitidas). Sem input(), sem internet, sem ficheiros. "
              "Imprime no fim linhas «RESULTADO: <descrição> = <valor> <unidade>». Devolve JSON {\"codigo\": \"...\"}.")


async def s_codigo(run, text, out):
    """Contas genéricas por código na sandbox; números do código têm de estar no pedido. Falhas → segue para conversa."""
    import asyncio, ast, sandbox
    try: d = await run.llm_json(CODIGO_SYS, "Pedido: " + text[:2000], "codigo")
    except ApiError: return
    cod = str((d or {}).get("codigo") or "").strip()
    if not cod or len(cod) > 8000: return
    try: arv = ast.parse(cod)
    except SyntaxError: run.limits.append("Contas por código: o programa não era válido; respondi sem ele."); return
    lits = [n.value for n in ast.walk(arv) if isinstance(n, ast.Constant) and isinstance(n.value, (int, float)) and not isinstance(n.value, bool)]
    soltos = [x for x in lits if x not in (0, 1, 2, 100, 1000, 12, 60, 24, 365) and not grounded(x, text)]
    if soltos:
        run.limits.append("Contas por código: o programa usava números que não estão no pedido (%s); respondi sem ele." % ", ".join(str(x) for x in soltos[:4])); return
    r = await asyncio.to_thread(sandbox.correr, cod, 20)
    run.engines.append("aurora/sandbox-python")
    linhas = [l.split("RESULTADO:", 1)[1].strip() for l in r["stdout"].splitlines() if "RESULTADO:" in l]
    if r["exit_code"] != 0 or not linhas:
        run.limits.append("Contas por código: o programa não terminou bem; respondi sem ele."); return
    out["codigo"] = {"programa": cod, "saida": r["stdout"][-2000:], "ms": r["ms"]}
    out["deterministic"] = True; out["answer"] = "Resultado calculado por programa (sandbox): " + "; ".join(linhas)[:1500]
'''
if s.count(a) != 1: sys.exit("FALHA def plan")
s = s.replace(a, FUNC + a, 1)
a = '''        elif st == "calc": await s_calc(run, text, out)
'''
if s.count(a) != 1: sys.exit("FALHA execute calc")
s = s.replace(a, a + '''        elif st == "codigo": await s_codigo(run, text, out)
''')
o.write_text(s, encoding="utf-8"); print("orchestrator.py corrigido (contas com código)")
