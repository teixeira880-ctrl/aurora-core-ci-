"""Static audit: every call to control.http() must pass the key (3rd positional) as str/None/name, never a body. Usage: audit_http_calls.py [control.py]"""
import ast, sys
src = open(sys.argv[1] if len(sys.argv) > 1 else "control.py", encoding="utf-8").read(); bad = []; n = 0
for node in ast.walk(ast.parse(src)):
    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name) and node.func.id == "http":
        n += 1; pos = node.args
        if len(pos) > 4: bad.append((node.lineno, "mais de 4 argumentos posicionais"))
        if len(pos) >= 3 and isinstance(pos[2], (ast.Dict, ast.List, ast.Set, ast.Tuple)): bad.append((node.lineno, "3.º posicional é um corpo (dict/list), não a chave"))
        if len(pos) >= 3 and isinstance(pos[2], ast.Call) and getattr(pos[2].func, "id", "") == "m": bad.append((node.lineno, "3.º posicional é m() (corpo)"))
        if len(pos) >= 4 and isinstance(pos[3], ast.Constant) and isinstance(pos[3].value, str): bad.append((node.lineno, "corpo str"))
print("chamadas a http():", n, "| problemas:", len(bad))
for b in bad: print("  linha %d: %s" % b)
sys.exit(1 if bad else 0)
