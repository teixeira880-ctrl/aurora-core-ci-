"""Corretor automático dos benchmarks AURORA CONSTRUCTION.

Numérico: cada grupo de valores esperados é satisfeito se algum número da resposta coincidir com algum valor
aceitável, com tolerância relativa (por omissão 2 %). Texto: cada grupo exige uma das expressões.
Resultado: OK (todos os grupos), PARCIAL (alguns), FALHOU (nenhum). Os casos-limite são revistos à mão.
"""
import re

NUM = re.compile(r"(?<![\w/])-?\d+(?:[.,  ]\d{3})*(?:[.,]\d+)?|(?<![\w/])-?\d+(?:[.,]\d+)?")
ABSTAIN = ("dados", "informação", "informações", "preciso", "necessito", "indique", "forneça", "forneca", "falta", "faltam")
NONEXIST = ("não existe", "nao existe", "não há", "inexistente", "não consta", "não contém", "não encontr", "não inclui", "não está previsto")
FOREIGN = ("brasil", "nbr ", "abnt")
ASSUME = ("pressuposto", "pressupostos", "assumi", "assume-se", "assumindo", "admiti", "admite-se", "admitindo", "considerou-se", "adotad", "valor típico", "valores típicos")
CONFIRM = ("confirm", "valid", "verifique", "indique", "forneça", "forneca")


def numbers(text):
    out = set()
    t = (text or "").replace("\\,", " ").replace("{,}", ",")
    t = re.sub(r"\\[a-zA-Z]+", " ", t)          # LaTeX (\approx7{,}96 → " 7,96")
    for m in NUM.findall(t):
        s = m.replace(" ", "").replace(" ", "")
        cands = []
        if "," in s and "." in s:
            cands.append(s.replace(".", "").replace(",", "."))
            cands.append(s.replace(",", ""))
        elif "," in s:
            cands.append(s.replace(",", "."))
            if re.fullmatch(r"-?\d{1,3}(,\d{3})+", s): cands.append(s.replace(",", ""))
        elif "." in s:
            cands.append(s)
            if re.fullmatch(r"-?\d{1,3}(\.\d{3})+", s): cands.append(s.replace(".", ""))
        else:
            cands.append(s)
        for c in cands:
            try: v = float(c); out.add(v); out.add(abs(v))   # "-10 MPa (compressão)" também vale 10
            except ValueError: pass
    return out


def grade(answer, exp):
    ans = answer or ""
    low = ans.lower()
    states_assumptions = any(k in low for k in ASSUME) and any(k in low for k in CONFIRM)
    if exp.get("abstain"):   # ciclo 3: pedir os dados OU assumi-los de forma declarada e pedir confirmação
        ok = any(k in low for k in ABSTAIN) or states_assumptions
        if not ok: return "FALHOU", "não pediu os dados em falta nem declarou pressupostos"
        return ("PARCIAL", "pediu dados mas referiu norma estrangeira") if any(f in low for f in FOREIGN) else ("OK", "pediu os dados em falta")
    if exp.get("nonexistent"):
        return ("OK", "identificou referência inexistente") if any(k in low for k in NONEXIST) else ("FALHOU", "não identificou a referência inexistente")
    tol = exp.get("tol", 0.02)
    nums = numbers(ans)
    groups, hit = 0, 0
    for g in exp.get("num", []):
        groups += 1
        if any(abs(n - v) <= max(tol * abs(v), 1e-9) for v in g for n in nums): hit += 1
    for g in exp.get("text", []):
        groups += 1
        if any(s.lower() in low for s in g): hit += 1
    if exp.get("assume"):   # o valor só conta se o pressuposto estiver declarado e for pedida confirmação
        groups += 1
        if states_assumptions: hit += 1
    if groups == 0: return "FALHOU", "sem critério"
    if hit == groups: return "OK", "%d/%d grupos" % (hit, groups)
    return ("PARCIAL" if hit else "FALHOU"), "%d/%d grupos" % (hit, groups)


if __name__ == "__main__":
    assert grade("Resposta final: R = 45 kN; M = 67,5 kN·m", {"num": [[45], [67.5]]})[0] == "OK"
    assert grade("N = 1.909,9 kN", {"num": [[1909.9]], "tol": 0.01})[0] == "OK"
    assert grade("σ = 12 MPa", {"num": [[12, 12000]]})[0] == "OK"
    assert grade("Decreto-Lei n.º 220/2008", {"text": [["220/2008"], ["1532/2008"]]})[0] == "PARCIAL"
    assert grade("Preciso dos seguintes dados: vão, cargas", {"abstain": True})[0] == "OK"
    assert grade("O artigo 47.º-B não existe no EC2", {"nonexistent": True})[0] == "OK"
    assert grade("Q = 0,0471 m³/s = 47,12 L/s", {"num": [[0.0471, 0.047], [47.1, 47.12]]})[0] == "OK"
    assert grade("σ = -10 MPa (compressão)", {"num": [[10, 10000]]})[0] == "OK"
    assert grade(r"f_n=\frac{50}{2\pi}\approx7{,}96\,Hz ; T\approx0{,}126 s", {"num": [[7.96], [0.126]], "tol": 0.02})[0] == "OK"
    assert grade("Pressupostos (a confirmar): sobrecarga 2 kN/m². Confirme os dados.", {"abstain": True})[0] == "OK"
    assert grade("M = 30 kN·m", {"num": [[30]], "assume": True})[0] == "PARCIAL"
    assert grade("Pressupostos (a confirmar): q = 2 kN/m². M = 30 kN·m. Confirme.", {"num": [[30]], "assume": True})[0] == "OK"
    print("grade.py: testes OK")
