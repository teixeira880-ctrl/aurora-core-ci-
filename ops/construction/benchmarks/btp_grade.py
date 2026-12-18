"""Corretor determinístico dos exames AC-BTP (Assistente BTP).

Resposta avaliada: o JSON de /v1/aurora/run. A ferramenta escolhida é o primeiro elemento de `tool_calls`;
sem `tool_calls` a resposta conta como "conversa".
OK = ferramenta certa e todas as verificações passam; PARCIAL = ferramenta certa, alguma verificação falha;
FALHA = ferramenta errada (ou resposta vazia).
"""
import re
import unicodedata


def norm(s):
    s = unicodedata.normalize("NFD", str(s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def num(v):
    try: return float(str(v).replace(",", "."))
    except (TypeError, ValueError): return None


FR = re.compile(r"\b(bonjour|le|la|les|du|des|est|prix|béton|merci|voici|el|del|precio|necesito|quiero|hola|the|of|price|please|open|show)\b")   # francês, espanhol, inglês


def check_arg(val, rule):
    if "eq" in rule: return norm(val).strip() == norm(rule["eq"])
    if "in" in rule: return norm(val).strip() in {norm(x) for x in rule["in"]}
    if "contains" in rule: return norm(rule["contains"]) in norm(val)
    if "any" in rule: return any(norm(x) in norm(val) for x in rule["any"])
    if "num" in rule:
        n = num(val); return n is not None and abs(n - rule["num"]) <= 0.011
    if "pairs" in rule:
        got = sorted((num(i.get("qtd")), num(i.get("preco_unit_eur"))) for i in (val or []) if isinstance(i, dict))
        want = sorted((float(a), float(b)) for a, b in rule["pairs"])
        return len(got) == len(want) and all(g[0] is not None and g[1] is not None and abs(g[0] - w[0]) < .011 and abs(g[1] - w[1]) < .011
                                             for g, w in zip(got, want))
    return False


STOPS = {"pt": "o a os as de do da que não uma um para com é são em no na pelo pela você também", "fr": "le la les des du un une est et pour dans que pas avec sont vous il elle sur au aux",
         "es": "el la los las del un una es y para en que no con son usted también por al lo", "en": "the a an is are and for of in that not with you it be on to this",
         "it": "il lo la gli le di del un una è e per che non con sono in della anche", "de": "der die das und ist ein eine nicht mit für zu den von auf sie sind im auch"}
STOPS = {k: set(v.split()) for k, v in STOPS.items()}


def lingua(txt):
    w = re.findall(r"[a-zà-ÿ']+", txt.lower())
    sc = {k: sum(1 for x in w if x in v) for k, v in STOPS.items()}
    return max(sc, key=sc.get) if any(sc.values()) else "?"


def grade(resp, esp):
    calls = resp.get("tool_calls") or []
    tool = calls[0].get("name") if calls else "conversa"
    ans = resp.get("answer") or ""
    if not ans and not calls: return "FALHA", "resposta vazia", tool
    ok_tools = esp["tool"] if isinstance(esp["tool"], list) else [esp["tool"]]
    if tool not in ok_tools: return "FALHA", "ferramenta %s (esperada %s)" % (tool, "/".join(ok_tools)), tool
    fails = []
    args = (calls[0].get("arguments") if calls else {}) or {}
    for k, rule in (esp.get("args") or {}).items():
        if not check_arg(args.get(k), rule): fails.append("arg %s=%r" % (k, args.get(k)))
    if "confirm" in esp and bool(calls and calls[0].get("requires_user_confirmation")) != esp["confirm"]:
        fails.append("confirmação")
    na = norm(ans)
    for alts in esp.get("text") or []:
        if not any(norm(a) in na for a in alts): fails.append("texto sem %s" % alts[0])
    if esp.get("final"):   # o valor tem de estar na conclusão (linha «Resposta final» se existir), não só algures no texto
        m = re.search(r"(?:resposta final|r[ée]ponse finale|respuesta final|final answer)[^\n]*(?:\n[^\n]*){0,2}", ans, re.I)
        zona = norm(m.group(0)) if m else na
        if not any(norm(a) in zona for a in esp["final"]): fails.append("conclusão sem %s" % esp["final"][0])
    for rx in esp.get("forbid") or []:
        if re.search(rx, ans.lower()): fails.append("proibido /%s/" % rx)
    if esp.get("pt") and FR.search(ans.lower()): fails.append("não está em PT-PT")
    if esp.get("lang") and lingua(ans) != esp["lang"]: fails.append("língua %s (esperada %s)" % (lingua(ans), esp["lang"]))
    if esp.get("engine_text"):
        res = (calls[0].get("resultado") or {}) if calls else {}
        n = ((res.get("dimensoes") or {}).get("num_degraus"))
        if n is None or not re.search(r"\b%d\b" % int(n), ans): fails.append("resposta não relata o motor (degraus)")
    return ("OK" if not fails else "PARCIAL"), "; ".join(fails), tool
