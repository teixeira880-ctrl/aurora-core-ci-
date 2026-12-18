"""Correção por regra do exame congelado: número com tolerância, letra, texto exato normalizado, JSON campo a campo. Sem juiz IA."""
import json, re, unicodedata

NUM = r"[-+]?\d[\d\s  .,]*"


def _num(s):
    """'1 234,56' · '1,234.56' · '1234.56' · '31,25' -> float. None se não houver número."""
    s = s.strip().replace(" ", " ").replace(" ", " ")
    s = re.sub(r"(?<=\d) (?=\d{3}\b)", "", s)          # espaço de milhares
    if "," in s and "." in s:
        if s.rfind(",") > s.rfind("."): s = s.replace(".", "").replace(",", ".")
        else: s = s.replace(",", "")
    elif "," in s:
        s = s.replace(",", ".") if s.count(",") == 1 else s.replace(",", "")
    s = re.sub(r"[^\d.+-]", "", s)
    if s.count(".") > 1: s = s.replace(".", "", s.count(".") - 1)
    try: return float(s)
    except ValueError: return None


def _linha_resposta(t):
    m = re.findall(r"(?:RESPOSTA|R[ÉE]PONSE)\s*[:：]\s*(.+)", t, re.I)
    return m[-1].strip() if m else None


def _norm(s):
    s = unicodedata.normalize("NFKD", str(s)).encode("ascii", "ignore").decode().lower()
    s = s.replace("³", "3").replace("²", "2")
    return re.sub(r"[\s*_`\"'«».]+", " ", s).strip()


def _json(t):
    t = re.sub(r"```(?:json)?", "", t)
    i = t.find("{")
    while i >= 0:
        prof = 0
        for j in range(i, len(t)):
            if t[j] == "{": prof += 1
            elif t[j] == "}":
                prof -= 1
                if prof == 0:
                    try: return json.loads(t[i:j + 1])
                    except ValueError: break
        i = t.find("{", i + 1)
    return None


def _perto(a, b, tol):
    if a is None or b is None: return False
    return abs(a - b) <= max(abs(b) * tol, 1e-9 if b else tol)


def corrigir(resposta_certa, texto):
    """-> (certo: bool, extraido: str)"""
    k = resposta_certa["kind"]; t = re.sub(r"<think>.*?</think>", "", texto or "", flags=re.S).strip()
    linha = _linha_resposta(t)
    if k == "numero":
        alvo = linha if linha else t
        nums = re.findall(NUM, alvo)
        if not nums: return False, ""
        v = _num(nums[0] if linha else nums[-1])
        return _perto(v, float(resposta_certa["valor"]), resposta_certa.get("tol", 0.01)), str(v)
    if k == "letra":
        alvo = linha if linha else t[-200:]
        m = re.search(r"\b([A-D])\b", alvo)
        return (m is not None and m.group(1) == resposta_certa["valor"]), (m.group(1) if m else "")
    if k == "texto":
        alvo = _norm(linha if linha else t[-300:]); certo = _norm(resposta_certa["valor"])
        ok = re.search(r"(?<![a-z0-9])" + re.escape(certo) + r"(?![a-z0-9])", alvo) is not None
        m = re.fullmatch(r"c(\d+/\d+)", certo)            # classe de betão: «30/37» identifica C30/37 sem ambiguidade
        if not ok and m: ok = re.search(r"(?<![0-9/])" + re.escape(m.group(1)) + r"(?![0-9/])", alvo) is not None
        return ok, alvo[:80]
    if k == "json":
        d = _json(t)
        if not isinstance(d, dict): return False, ""
        tol = resposta_certa.get("tol", 0.01)
        for campo, v in resposta_certa["campos"].items():
            x = d.get(campo)
            if isinstance(v, (int, float)) and not isinstance(v, bool):
                xv = x if isinstance(x, (int, float)) else (_num(str(x)) if x is not None else None)
                if not _perto(xv, float(v), tol): return False, json.dumps(d, ensure_ascii=False)[:200]
            elif (",".join(map(str, x)) if isinstance(x, list) else re.sub(r"\s+", "", str(x))).replace(" ", "") != str(v).replace(" ", "") and \
                    re.sub(r"\s+", "", _norm(",".join(map(str, x)) if isinstance(x, list) else x)) != re.sub(r"\s+", "", _norm(v)):
                return False, json.dumps(d, ensure_ascii=False)[:200]
        return True, json.dumps(d, ensure_ascii=False)[:200]
    return False, ""


if __name__ == "__main__":   # testes do corretor
    N = {"kind": "numero", "valor": 31.25, "tol": 0.01}
    casos = [(N, "O momento é wL²/8 = 31,25 kN·m.\nRESPOSTA: 31,25", True), (N, "RESPOSTA: 31.3 kN·m", True), (N, "RESPOSTA: 62,5", False),
             (N, "<think>talvez 62,5</think>Logo M = 31,25 kN·m", True), ({"kind": "numero", "valor": 1234.56, "tol": 0.01}, "RÉPONSE : 1 234,56 €", True),
             ({"kind": "numero", "valor": 1234.56, "tol": 0.01}, "RESPOSTA: 1,234.56", True), ({"kind": "letra", "valor": "B"}, "A resposta certa é a B.\nRESPOSTA: B", True),
             ({"kind": "letra", "valor": "B"}, "RESPOSTA: C", False), ({"kind": "texto", "valor": "C30/37"}, "RESPOSTA: betão C30/37", True),
             ({"kind": "texto", "valor": "C30/37"}, "RESPOSTA: C30/370", False), ({"kind": "texto", "valor": "C30/37"}, "RÉPONSE : 30/37", True),
             ({"kind": "texto", "valor": "C30/37"}, "RÉPONSE : 35", False), ({"kind": "texto", "valor": "C30/37"}, "RESPOSTA: C25/30", False), ({"kind": "texto", "valor": "Quarto 1"}, "RESPOSTA: **Quarto 1**", True),
             ({"kind": "texto", "valor": "Quarto 1"}, "RESPOSTA: Quarto 2", False),
             ({"kind": "json", "campos": {"numero_artigo": "3.12", "quantidade": 1200, "unidade": "un", "preco_unitario": 0.67, "total": 804.0}, "tol": 0.01},
              '```json\n{"numero_artigo": "3.12", "quantidade": 1200, "unidade": "un", "preco_unitario": 0.67, "total": 804}\n```', True),
             ({"kind": "json", "campos": {"numero_artigo": "3.12", "quantidade": 1200, "unidade": "m3", "preco_unitario": 0.67, "total": 804.0}, "tol": 0.01},
              '{"numero_artigo": 3.12, "quantidade": "1200", "unidade": "m³", "preco_unitario": 0.67, "total": 804.00}', True),
             ({"kind": "json", "campos": {"numero_artigo": "3.12", "quantidade": 1200, "unidade": "un", "preco_unitario": 0.67, "total": 804.0}, "tol": 0.01},
              '{"numero_artigo": "3.12", "quantidade": 1200, "unidade": "un", "preco_unitario": 0.67, "total": 950}', False),
             ({"kind": "json", "campos": {"artigos": "2.1,2.3,2.8", "n_artigos": 3}, "tol": 0.01}, '{"artigos": "2.1, 2.3, 2.8", "n_artigos": 3}', True),
             ({"kind": "json", "campos": {"artigos": "2.1,2.3,2.8", "n_artigos": 3}, "tol": 0.01}, '{"artigos": ["2.1", "2.3", "2.8"], "n_artigos": 3}', True),
             ({"kind": "json", "campos": {"artigos": "2.1,2.3,2.8", "n_artigos": 3}, "tol": 0.01}, '{"artigos": "2.1,2.3,2.7", "n_artigos": 3}', False),
             ({"kind": "json", "campos": {"artigos": "2.1,2.3,2.8", "n_artigos": 3}, "tol": 0.01}, '{"artigos": "2.13,2.8", "n_artigos": 3}', False)]
    falhas = [(i, t) for i, (r, t, e) in enumerate(casos) if corrigir(r, t)[0] != e]
    print("corretor: %d/%d testes certos" % (len(casos) - len(falhas), len(casos)), falhas or "")
    raise SystemExit(1 if falhas else 0)
