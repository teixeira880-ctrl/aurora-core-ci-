"""Model Router for the conversation mode "auto".

1. classify(): a transparent, deterministic classifier puts the latest user message in one category: code, math, knowledge
   or chat. The rules were written BEFORE any benchmark result was seen and are not tuned on benchmark items.
2. The route table (data/route_table.json) gives, per category, the models in order of preference. It is produced by
   ops/bench/general/build_route_table.py from MEASURED benchmark results and carries its evidence; a category without
   evidence uses the default order. No route is changed without evidence.
3. choose() keeps only the models the API key may use (F03 policy) and returns the first, plus the reasons, which are stored
   in the message metadata so every routing decision can be audited.
Explicit modes (fast, reason, code, ...) are never re-routed: the user's choice wins.
"""
import json, re

import exactlane
from pathlib import Path

TABLE_FILE = Path(__file__).resolve().parent / "data" / "route_table.json"
DEFAULT = {"version": "default", "default": ["aurora-pro", "aurora-fast"], "routes": {}, "evidence": None}
CATEGORIES = ("code", "math", "knowledge", "chat")
CLASSIFIER = "v2.1"

# v2 (2026-12-09): signals chosen from first principles after review: code needs SYNTAX, a language/tool name or a developer
# term; ordinary prose words that v1 counted (let, return, class, programa, código...) no longer decide alone.
_CODE_SYNTAX = re.compile(r"```|traceback \(most recent call last\)|^\s*(def|class)\s+\w+\s*[(:]|^\s*(import|from)\s+[\w.]+|"
                          r"\bfunction\s*\w*\s*\(|=>|^\s*#include\b|\bselect\b[^\n]{1,80}\bfrom\b|\w+\([^()\n]*\)\s*[{:]\s*$|"
                          r"\b(for|while|if)\b[^\n]{0,60}:\s*\w|;\s*$|\w+\.\w+\([^)\n]*\)", re.I | re.M)
_CODE_WORDS = re.compile(r"\b(python|javascript|typescript|java|c\+\+|c#|rust|golang|kotlin|swift|php|ruby|sql|regex|bash|powershell|"
                         r"html|css|json|yaml|pip|npm|git|docker|api rest|rest api|debug\w*|bug|stack trace|compila\w*|compile\w*|"
                         r"script|query|endpoint|framework|biblioteca python|library)\b|"
                         # v2.1: a request VERB + a code ARTIFACT ("write a function", "implementa uma classe"); an assert line
                         r"\b(write|implement|create|code|escreve|escrever|implementa|implementar|cria|criar|programa)\b[^\n]{0,40}"
                         r"\b(functions?|funç(ão|ões)|methods?|métodos?|class|classes?|programs?|scripts?)\b|^\s*assert\s", re.I | re.M)
_ARITH = re.compile(r"\d\s*[-+*/×x^]\s*\d|\d\s*%|\b\d+(?:[.,]\d+)?\s*(€|\$|eur|euros?|dollars?|kg|km|cm|mm|m|m2|m²|m3|m³|l|litros?|"
                    r"horas?|hours?|minutes?|minutos?|km/h)(?![a-zà-ú])|\belevado a\b|\braiz quadrada\b|\bsquare root\b", re.I)
_MATHQ = re.compile(r"\b(how many|how much|calculate|compute|solve|equation|percent|average|total|quant[oa]s?|calcula\w*|resolve|"
                    r"equação|percentagem|média|soma|produto|probabilidade|probability|área|volume|perímetro|divide|multiplica)\b", re.I)
_MC = re.compile(r"(^|\n)\s*\(?[A-D][.)]\s+\S.*\n\s*\(?[B-E][.)]\s+\S", re.I)
_KNOW = re.compile(r"\b(what is|what are|who (is|was|were)|when (did|was)|where is|why (do|does|did|is)|explain|define|o que é|o que são|"
                   r"o que significa|o que diz|quem (é|foi)|quem escreveu|quando|onde fica|porque é que|porquê|explica\w*|define\w*|"
                   r"qual (é|foi) (a|o)|diferença entre|history of|história d)\b", re.I)


def classify(text):
    """Returns (category, signals). Order: code > math > knowledge > chat (a code question with numbers is still code)."""
    t = text or ""; sig = []
    if _CODE_SYNTAX.search(t): return "code", ["code_syntax"]
    if _CODE_WORDS.search(t): return "code", ["code_terms"]
    nums = len(re.findall(r"\d+(?:[.,]\d+)?", t))
    if _ARITH.search(t): sig.append("arithmetic")
    if _MATHQ.search(t): sig.append("quantity_question")
    if sig and (nums >= 2 or "arithmetic" in sig): return "math", sig + ["numbers=%d" % nums]
    if _MC.search(t): return "knowledge", ["multiple_choice"]
    if _KNOW.search(t): return "knowledge", ["factual_question"]
    return "chat", ["default"]


def load_table(path=None):
    p = Path(path) if path else TABLE_FILE
    try: tab = json.loads(p.read_text(encoding="utf-8"))
    except (OSError, ValueError): return DEFAULT
    if not isinstance(tab.get("default"), list) or not isinstance(tab.get("routes"), dict): return DEFAULT
    return tab


def choose(text, allowed, table=None):
    """allowed: predicate model -> bool (the key's policy). Returns (model or None, decision dict)."""
    tab = table or load_table(); cat, sig = classify(text)
    route = tab["routes"].get(cat) or {}
    prefs = list(route.get("models") or tab["default"])
    decision = {"router": "aurora-router/1", "classifier": CLASSIFIER, "table": tab.get("version"), "category": cat, "signals": sig,
                "preference": prefs, "basis": route.get("basis") or "default order (no measured evidence for this category)"}
    ok = lambda m: allowed(exactlane.base(m))      # 'exact:<alias>' is authorised exactly like <alias> (F03 on the real model)
    usable = [m for m in prefs if ok(m)]
    if not usable:                                  # outside the route but authorised for the key: still better than refusing
        usable = [m for m in candidates(tab) if ok(m)]
        if usable: decision["outside_route"] = True
    if not usable: return None, dict(decision, refused="no routable model is authorised for this key")
    if usable[0] in prefs and usable[0] != prefs[0]: decision["policy_skipped"] = prefs[:prefs.index(usable[0])]
    return usable[0], decision


def candidates(table=None):
    """Every model the router can choose (default order first). Used to refuse BEFORE anything is written."""
    tab = table or load_table(); out = list(tab["default"])
    for r in tab["routes"].values():
        out += [m for m in r.get("models") or [] if m not in out]
    return out
