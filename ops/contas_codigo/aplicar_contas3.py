"""Contas com código v3: o programa é pedido ao aurora-pro em texto (bloco ```python```), não em JSON — o modelo rápido em JSON
escrevia código inválido (teste 12/12: invalid syntax / NameError). Idempotente."""
import sys, pathlib
o = pathlib.Path(sys.argv[1]) / "orchestrator.py"; s = o.read_text(encoding="utf-8")
if "CODIGO_V3" in s: print("já tinha"); sys.exit(0)
a = '''    try: d = await run.llm_json(CODIGO_SYS, "Pedido: " + text[:2000], "codigo")
    except ApiError: return
    cod = _limpar_codigo(str((d or {}).get("codigo") or ""))
'''
b = '''    try:   # CODIGO_V3: aurora-pro, resposta em bloco de código (não JSON)
        ans, _ = await run.chat([{"role": "system", "content": CODIGO_SYS.replace("Devolve JSON {\\"codigo\\": \\"...\\"}.", "Responde só com um bloco ```python ... ``` com o programa completo.")},
                                 {"role": "user", "content": "Pedido: " + text[:2000]}], 1500, model="aurora-pro")
    except ApiError: return
    cod = _limpar_codigo(config.sem_raciocinio(ans or ""))
'''
if s.count(a) != 1: sys.exit("FALHA: %d" % s.count(a))
s = s.replace(a, b); o.write_text(s, encoding="utf-8"); print("orchestrator.py corrigido (contas v3)")
