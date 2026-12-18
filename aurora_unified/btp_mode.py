"""Modo «Assistente BTP» da Aurora (options.modo = "btp").

Reproduz o contrato do Assistente BTP da ConstruPilot.pt (engines/btp_assistant: 11 ferramentas, regras PT-PT)
SEM alterar a ConstruPilot:
- a ferramenta é escolhida e os argumentos são extraídos por regras determinísticas (um modelo de 4B escolhe mal);
- dado crítico em falta → `pedir_precisao`, nunca um valor assumido;
- criar/adicionar/exportar → `requires_user_confirmation=True` (como NOMES_FERRAMENTAS_COM_CONFIRMACAO);
- executa localmente só o que não precisa de dados da ConstruPilot: abrir_app (URL), calcular_escada
  (cópia do Stair Engine), pré-visualização dos totais do orçamento; as outras ferramentas (preços, estimador,
  metrado, normas, biblioteca, gravação de orçamentos) são devolvidas para a ConstruPilot executar;
- nenhum preço ou custo vem do modelo: o texto das respostas de ferramenta é gerado por modelo de frase fixo;
- perguntas sem ação → conversa com o modelo local, regras PT-PT do Assistente.
"""
import re
import unicodedata

from cp_engines.stair_engine import StairInputs, calculate_stair

# --------------------------------------------------------------------- contrato (de engines/btp_assistant/tools/registry.py)
URLS_APPS = {"orcamento": "/devis", "plans-pro": "/plans-pro", "calculadoras": "/calculadoras", "precos": "/precos",
             "estimador": "/estimador", "biblioteca": "/biblioteca", "escadas": "/calculadoras/escadas"}
NOME_APP = {"orcamento": "Orçamentos", "plans-pro": "Plans Pro", "calculadoras": "Calculadoras", "precos": "Preços",
            "estimador": "Estimador", "biblioteca": "Biblioteca", "escadas": "Escadas"}
REQUIRED = {"abrir_app": ["nome_app"], "criar_orcamento": ["cliente_nome", "titulo", "items"],
            "adicionar_item_orcamento": ["orcamento_id", "descricao", "qtd", "unidade", "preco_unit_eur"],
            "calcular_metrado": ["plan_id"], "estimar_custo": ["tipo_projecto", "surface_m2"], "pesquisar_norma": ["termo"],
            "obter_preco_material": ["material"], "exportar_excel": ["orcamento_id"],
            "calcular_escada": ["altura_total_m", "espaco_horizontal_m"], "pesquisar_biblioteca": ["query"]}
CONFIRM = {"criar_orcamento", "adicionar_item_orcamento", "exportar_excel"}
PERGUNTAS = {
    "cliente_nome": ("Qual é o nome do cliente?", None), "titulo": ("Que título dou ao orçamento?", None),
    "items": ("Que trabalhos entram no orçamento (quantidade, unidade e preço unitário de cada um)?", None),
    "orcamento_id": ("Qual é o orçamento (identificador orc_…)?", None), "preco_unit_eur": ("Qual é o preço unitário (EUR)?", "EUR"),
    "qtd": ("Qual é a quantidade?", None), "descricao": ("Que trabalho ou material devo acrescentar?", None),
    "plan_id": ("De qual plano Plans Pro quer o metrado (identificador pln_…)?", None),
    "surface_m2": ("Qual é a área bruta de construção, em m²?", "m²"),
    "tipo_projecto": ("É construção nova, remodelação ou reabilitação?", None),
    "altura_total_m": ("Qual é a altura total a vencer (do piso inferior ao superior), em metros?", "m"),
    "espaco_horizontal_m": ("Que comprimento horizontal tem disponível para a escada, em metros?", "m"),
    "material": ("Que material quer consultar?", None), "termo": ("Que norma ou tema quer pesquisar?", None),
    "query": ("O que procura na biblioteca?", None), "nome_app": ("Que módulo quer abrir?", None)}

REGIOES = ["Lisboa", "Porto", "Braga", "Faro", "Algarve", "Coimbra", "Setúbal", "Aveiro", "Leiria", "Viseu", "Évora", "Beja",
           "Santarém", "Viana do Castelo", "Vila Real", "Bragança", "Guarda", "Castelo Branco", "Portalegre", "Sintra", "Cascais",
           "Madeira", "Funchal", "Açores", "Ponta Delgada", "Guimarães", "Matosinhos", "Almada", "Oeiras", "Amadora"]
MATERIAIS_FR = {"béton": "betão", "beton": "betão", "ciment": "cimento", "acier": "aço", "parpaing": "bloco", "brique": "tijolo",
                "sable": "areia", "gravier": "brita", "plâtre": "gesso", "peinture": "tinta", "carrelage": "ladrilho", "bois": "madeira"}


def norm(s):
    s = unicodedata.normalize("NFD", (s or "").lower())
    return "".join(c for c in s if unicodedata.category(c) != "Mn")


def nmap(text):
    """Texto normalizado + índice do carácter original de cada carácter normalizado (para recortar no original)."""
    out, idx = [], []
    for i, ch in enumerate(text):
        for c in unicodedata.normalize("NFD", ch.lower()):
            if unicodedata.category(c) != "Mn": out.append(c); idx.append(i)
    return "".join(out), idx


def cut(text, idx, a, b):
    return text[idx[a]: (idx[b - 1] + 1)] if b > a else ""


def fnum(s):
    s = s.strip().replace(" ", "")
    if "," in s and "." in s: s = s.replace(".", "").replace(",", ".")
    else: s = s.replace(",", ".")
    try: return float(s)
    except ValueError: return None


NUM = r"(\d+(?:[.,]\d+)?)"


def eur(x):
    s = "{:,.2f}".format(x)
    return s.replace(",", " ").replace(".", ",").replace(" ", ".")


# --------------------------------------------------------------------- escolha da ferramenta
NAV = re.compile(r"\b(abre|abrir|abra|mostra|mostrar|mostra-me|ir (?:a|as|ao|aos|para)|vai para|vamos (?:a|ao|as|para)|leva-me|navega\w*|entra\w* n|ouvr\w*|affich\w*|aller (?:a|au|aux|sur)|leva(?:-| )me|vai a)")
APPS = [("plans-pro", r"plans?[ -]?pro"), ("orcamento", r"orcament|\bdevis\b"), ("escadas", r"\bescadas?\b|\bescaliers?\b"),
        ("calculadoras", r"calculadora|calculatrice"), ("estimador", r"estimador|estimateur"), ("biblioteca", r"biblioteca|bibliotheque"),
        ("precos", r"\bprecos\b|tabela de precos")]
MATERIAL = r"(bloco|cimento|aco|betao|beton|tijolo|areia|brita|ferro|tinta|ladrilho|azulejo|gesso|pladur|madeira|telha|vidro|cal\b|argamassa|isolamento|xps|eps|la de rocha|ciment|acier|parpaing|brique|sable|carrelage|bois|platre)"


# ------------------------------------------------------------------ robustez: erros de escrita, espanhol/inglês, negações
VOCAB = ["orcamento", "orcamentos", "estimador", "estimativa", "estimar", "biblioteca", "calculadora", "calculadoras", "escada", "escadas",
         "metrado", "exporta", "exportar", "adiciona", "acrescenta", "preco", "precos", "cimento", "tijolo", "betao", "cliente",
         "remodelar", "reabilitar", "construir", "moradia", "norma", "normas", "regulamento", "desnivel", "largura", "espaco"]
LEX = {  # espanhol e inglês → português (só termos de construção e de comando)
    "presupuesto": "orcamento", "presupuestos": "orcamento", "precio": "preco", "precios": "precos", "cemento": "cimento",
    "ladrillo": "tijolo", "ladrillos": "tijolos", "hormigon": "betao", "escalera": "escada", "escaleras": "escadas", "anade": "adiciona",
    "agrega": "adiciona", "necesito": "preciso", "quiero": "quero", "del": "do", "el": "o", "en": "em", "para el": "para o",
    "open": "abre", "show": "mostra", "quote": "orcamento", "quotes": "orcamentos", "estimate": "estimativa", "price": "preco",
    "prices": "precos", "cost": "custo", "rebar": "aco", "steel": "aco", "cement": "cimento", "concrete": "betao", "brick": "tijolo",
    "bricks": "tijolos", "stair": "escada", "stairs": "escadas", "library": "biblioteca", "add": "adiciona", "calculate": "calcula",
    "calculator": "calculadora", "in": "em", "of": "de", "for": "para", "the": "", "module": "modulo",
    "orcam": "orcamento", "orc": "orcamento", "orcto": "orcamento", "estimator": "estimador", "take": "leva", "to": "a", "need": "preciso",
    "plasterboard": "gesso cartonado", "drywall": "gesso cartonado", "sand": "areia", "tile": "ladrilho", "tiles": "ladrilho", "paint": "tinta",
    "tool": "", "page": "pagina", "go": "vai", "lisbon": "lisboa", "oporto": "porto"}


NAO_CORRIGIR = {"normal", "normais", "escala", "escalas", "estimado", "estimada", "estimados", "estimadas", "moradas", "clientes",
                "espacos", "precisa", "preciso", "tijolos", "escadaria"}


def damerau1(a, b):
    """Distância de edição ≤ 1 (com troca de letras adjacentes)."""
    if a == b: return True
    la, lb = len(a), len(b)
    if abs(la - lb) > 1: return False
    if la == lb:
        d = [i for i in range(la) if a[i] != b[i]]
        return len(d) == 1 or (len(d) == 2 and d[1] == d[0] + 1 and a[d[0]] == b[d[1]] and a[d[1]] == b[d[0]])
    if la > lb: a, b = b, a
    i = 0
    while i < len(a) and a[i] == b[i]: i += 1
    return a[i:] == b[i + 1:]


def canon(n):
    """Texto normalizado → texto com erros de escrita corrigidos, termos ES/EN em português e partes negadas removidas."""
    toks = re.findall(r"[a-z0-9_]+|[^a-z0-9_]", n)
    out = []
    for tk in toks:
        if tk in LEX: tk = LEX[tk]
        elif tk.endswith("s") and tk[:-1] in LEX and len(tk) > 4: tk = LEX[tk[:-1]] + "s"
        elif len(tk) >= 5 and tk.isalpha() and tk not in VOCAB and tk not in NAO_CORRIGIR:
            tk = next((v for v in VOCAB if len(v) >= 6 and (len(tk) >= 6 or len(v) == len(tk) + 1) and damerau1(tk, v)), tk)
        out.append(tk)
    n = "".join(out)
    # «não quero orçamento nenhum, …» / «não preciso de estimativa, …»: a parte negada não é o pedido
    n = re.sub(r"\bnao (?:quero|preciso|e preciso|vou querer|queria)\b[^,.;!?]*[,.;!?]?", " ", n)
    return n


def classify(t):
    n = canon(norm(t))
    if NAV.search(n) and any(re.search(rx, n) for _, rx in APPS) and len(n.split()) <= 8: return "abrir_app"
    # pergunta de explicação («como se faz um orçamento?», «o que é…») sem identificadores nem preços: é conversa, não ação
    q = re.sub(r"^\s*(?:(?:ola|oi|ei|bom dia|boa tarde|boa noite|por favor|desculpa)\W+)+", "", n)
    if re.match(r"\s*(como (?:se |e que )?(?:faz|faco|fazer|calcula|elabora|prepara|deve)|como funciona|o que (?:e|sao)\b|porque\b|explica|qual a diferenca)", q) \
            and not re.search(r"\b(?:orc|pln)_|\d\s*(?:€|eur)", n): return "conversa"
    if re.search(r"\bexport\w*|\bexcel\b", n): return "exportar_excel"
    if re.search(r"\b(adiciona|acrescenta|junta|inclui|mete|poe|ajout\w*|rajout\w*)\w*", n) and re.search(r"orcament|\bdevis\b|\borc_[0-9a-z]{6,}", n): return "adicionar_item_orcamento"
    if re.search(r"\b(cria|criar|crie|faz|faca|faz-me|fazer|elabora|prepara|gera|novo|preciso|quero|queria|necessito)\w*\b[^.?!]*\borcament", n) or re.match(r"\s*orcamento para\b", n):
        return "criar_orcamento"
    if re.search(r"\borcament\w*", n) and not re.search(r"\borc_[0-9a-z]{6,}", n) and client_of(t) and items_from(t): return "criar_orcamento"
    if re.search(r"metrado|\bpln_|medic\w* (?:da|do) (?:planta|plano)", n): return "calcular_metrado"
    regra_q = re.search(r"\b(a partir de que|tem de ter|tem que ter|deve(?:m)? ter|minim\w*|maxim\w*|obrigatori\w*|acessiv\w*|exigid\w*|permitid\w*)\b", n)
    if re.search(r"\bescadas?\b", n) and not re.search(r"\b(explica|o que e|regra|porque|como funciona|significa)\b", n) and \
            not (regra_q and not stair_numbers(n)) and \
            (re.search(r"\b(calcul|dimension|preciso|quero|projet|desenh|faz|vencer|desnivel)\w*", n) or stair_numbers(n)): return "calcular_escada"
    if re.search(r"\b(decreto|dl|lei|portaria|regulamento|rgeu|reh|recs|rebap|eurocodigo|nrau|rjue|scie|diario da republica)\b", n) and \
            re.search(r"\b(qual|quais|que diz|o que diz|atual|actual|em vigor|exig\w*|pesquis\w*|procura|mostra\w*|norma|artigo|sobre)\b", n): return "pesquisar_norma"
    if re.search(r"\b(normas?|regras?|legislacao|regulamentacao|exigencias? legais?|requisitos? legais?)\b", n) and \
            re.search(r"\b(procura|pesquis\w*|encontra|busca|quais sao|o que diz|que diz|mostra\w*)\b", n) and not re.search(r"\bexplica", n):
        return "pesquisar_norma"
    if re.search(r"biblioteca|fichas? tecnicas?|solucoes? construtivas?", n): return "pesquisar_biblioteca"
    if re.search(r"\bestim\w*", n) or re.search(r"quanto (?:custa|fica|sai)\w* (?:construir|remodelar|reabilitar|renovar|fazer|uma obra|a obra)", n) \
            or re.search(r"custo (?:de|da|do) (?:uma |um )?(?:obra|moradia|casa|apartamento|remodelacao|reabilitacao|construcao)", n) \
            or (re.search(r"\b(custo|custa|fica|preco|orcamento estimado)\b", n) and re.search(r"\b(constru\w*|remodel\w*|reabilit\w*|renov\w*)\b", n)):
        return "estimar_custo"
    if re.search(r"\b(preco|precos|prix|custa|custam|valor|quanto e)\b", n) and (re.search(MATERIAL, n) or
            re.search(r"\b(?:preco|precos|prix)\s+(?:por \w+ )?(?:d[oae]s?|de)\s+[a-z]", n) or
            re.search(r"\bquanto (?:custa|custam|e)\s+(?:o|a|os|as|um|uma)\s+[a-z]{3,}", n)): return "obter_preco_material"
    return "conversa"


# --------------------------------------------------------------------- argumentos
REGIAO_ALIAS = {"lisbon": "Lisboa", "lisbonne": "Lisboa", "lisboa": "Lisboa", "oporto": "Porto", "algarve": "Algarve"}


def region(t):
    n = norm(t)
    for k, v in REGIAO_ALIAS.items():
        if re.search(r"\b%s\b" % k, n): return v
    for r in REGIOES:
        if re.search(r"\b%s\b" % re.escape(norm(r)), n): return r
    return None


def find_m(n, pats):
    for p in pats:
        m = re.search(p, n)
        if m: return fnum(m.group(1))
    return None


def items_from(t):
    """«12 m² de ladrilho a 28 €/m²», «2 portas interiores a 250 € cada» → [{descricao, qtd, unidade, preco_unit_eur}]."""
    n, idx = nmap(t); out = []
    n = re.sub(r"\b(?:orc|pln)_[0-9a-z_]+", lambda m: " " * len(m.group(0)), n)   # dígitos de identificadores não são quantidades
    rx = re.compile(r"(?<![\w.,])" + NUM + r"\s*(m2|m²|m3|m³|ml|m|un\.?|unid\w*|kg|h|horas?|sacos?|vg|cx|caixas?)?\s+(?:de\s+)?(.+?)\s+a\s+" + NUM +
                    r"\s*(?:€|eur\w*)(?:\s*/\s*(m2|m²|m3|m³|ml|m|un|kg|h|saco))?")
    for m in rx.finditer(n):
        q, p = fnum(m.group(1)), fnum(m.group(4))
        desc = cut(t, idx, m.start(3), m.end(3)).strip(" ,;:-")
        unit = (m.group(2) or m.group(5) or "un").replace("m2", "m²").replace("m3", "m³")
        if unit.startswith(("unid", "un")) or re.match(r"(sacos?|caixas?|cx|horas?)$", unit or ""):
            unit = {"saco": "un", "sacos": "un", "hora": "h", "horas": "h"}.get(unit, "un")
        if not m.group(2) and not m.group(5): desc = cut(t, idx, m.start(3), m.end(3)).strip()
        if q is not None and p is not None and desc: out.append({"descricao": desc, "qtd": q, "unidade": unit, "preco_unit_eur": p})
    return out


PARA_NOME = r"(?:titulo|título|com|chamado|para|a|o|ao|no|na|de|em|que|e|:|,|;|—|-|'|\"|«)"


def client_of(t):
    m = re.search(r"\b(?i:cliente|sra?\.?|senhora?|dona|dono da obra)\s+((?:[A-ZÀ-Ý][\w'’-]+)(?:\s+(?:da|de|do|dos|das|e)?\s*[A-ZÀ-Ý][\w'’-]+)*)", t)
    if m: return m.group(1).strip()
    # escrito em minúsculas: 2 a 4 palavras depois de «cliente»/«sr./sra.», até à pontuação ou a uma palavra de ligação
    m = re.search(r"(?i)\b(?:cliente|sra?\.|senhora?|dona)\s+((?:(?!" + PARA_NOME + r"\b)[^\W\d_]{2,}\s*){2,4})", t)
    if not m: return None
    nome = m.group(1).strip()
    return " ".join(w[:1].upper() + w[1:] for w in nome.split()) if len(nome.split()) >= 2 else None


def title_of(t):
    m = re.search(r"[\"'“‘«]([^\"'”’»]{3,80})[\"'”’»]", t)
    if m: return m.group(1).strip()
    m = re.search(r"\bt[íi]tulo\s*:?\s*([^,.:;]{3,80})", t, re.I)
    return m.group(1).strip() if m else None


PISTAS = [("altura_total_m", r"vencer|desnivel|altura|pe[- ]direito|sob(?:e|em)\b|sub(?:a|ir|ida|o|am)\b|entre pisos|andar|piso"),
          ("espaco_horizontal_m", r"espaco|comprimento|livres?|disponi\w*|disponho|planta|vao|horizontal|projecao"),
          ("largura_m", r"largura|larga\b|de largo")]


def stair_numbers(n):
    """Atribui cada «N m» a altura / espaço / largura pela forma da frase:
    1) pista logo a seguir («4 m de espaço», «4,40 m livres»); 2) pista antes, sem outro número pelo meio («desnível de 3,06 m»);
    3) pista mais à frente, sem outro número pelo meio."""
    out, nums = {}, list(re.finditer(r"(?<![\w.,])" + NUM + r"\s*(?:m|metros?)\b", n))
    for i, m in enumerate(nums):
        val = fnum(m.group(1))
        lo = nums[i - 1].end() if i else max(0, m.start() - 40)      # antes: só até ao número anterior
        hi = nums[i + 1].start() if i + 1 < len(nums) else m.end() + 30   # depois: só até ao número seguinte
        before, after = n[lo: m.start()], n[m.end(): hi]
        pick = None
        for campo, rx in PISTAS:   # 1) colada a seguir
            if re.match(r"\s*(?:de |em |da |do )?(?:" + rx + r")", after): pick = campo; break
        if not pick:                # 2) antes, a mais próxima
            best = None
            for campo, rx in PISTAS:
                for c in re.finditer(rx, before):
                    d = len(before) - c.end(); best = min(best, (d, campo)) if best else (d, campo)
            pick = best[1] if best else None
        if not pick:                # 3) depois, a mais próxima
            best = None
            for campo, rx in PISTAS:
                c = re.search(rx, after)
                if c: best = min(best, (c.start(), campo)) if best else (c.start(), campo)
            pick = best[1] if best else None
        if pick and pick not in out and val is not None: out[pick] = val
    return out


def args_for(tool, t):
    n, idx = nmap(t); a = {}
    if tool == "abrir_app":
        a["nome_app"] = next((k for k, rx in APPS if re.search(rx, canon(n))), None)
    elif tool in ("criar_orcamento",):
        a["cliente_nome"] = client_of(t); a["titulo"] = title_of(t); a["items"] = items_from(t) or None
        m = re.search(r"iva\D{0,6}" + NUM + r"\s*%", n)
        a["iva_pct"] = fnum(m.group(1)) if m else None
    elif tool == "adicionar_item_orcamento":
        m = re.search(r"\borc_[0-9a-z]{6,}\b", n); a["orcamento_id"] = m.group(0) if m else None
        it = items_from(t)
        if it: a.update(it[0])
        else:
            m = re.search(NUM + r"\s*(m2|m²|m3|m³|ml|m|un|kg|sacos?)?\s+(?:de\s+)?([a-z][^,.;]*?)\s+(?:ao|a|no|para)\s+(?:ultimo|o|orc)", n)
            if m: a.update(qtd=fnum(m.group(1)), unidade="un" if (m.group(2) or "").startswith("saco") or not m.group(2) else m.group(2),
                           descricao=cut(t, idx, m.start(3), m.end(3)).strip())
            a.setdefault("preco_unit_eur", None)
    elif tool == "exportar_excel":
        m = re.search(r"\borc_[0-9a-z]{6,}\b", n); a["orcamento_id"] = m.group(0) if m else None
    elif tool == "calcular_metrado":
        m = re.search(r"\bpln_[0-9a-z_]{4,}\b", n); a["plan_id"] = m.group(0) if m else None
    elif tool == "estimar_custo":
        a["surface_m2"] = find_m(n, [NUM + r"\s*(?:m2|m²|metros quadrados)"])
        a["tipo_projecto"] = ("reabilitacao" if re.search(r"reabilit", n) else "renovation" if re.search(r"remodel|renov|recuper", n)
                              else "maison_neuve" if re.search(r"constru|nova|novo|moradia|casa|vivenda|edificio", n) else None)
        a["acabamento"] = ("economico" if re.search(r"econom|basic|baixo custo", n) else "premium" if re.search(r"premium|luxo|alto padrao|gama alta", n)
                           else "standard" if re.search(r"standard|medi[oa]|normal|corrente", n) else None)
        a["regiao_pt"] = region(t)
    elif tool == "obter_preco_material":
        if canon(n) != n and not re.search(r"\b(preco|prix|custa|custam|valor)\b", n):   # pedido noutra língua: extrai da versão em português
            return args_for(tool, canon(n))
        m = re.search(r"(?:preco|precos|prix|valor)\s+por\s+(m2|m²|m3|m³|kg|un|saco|metro)\s+(?:d[oae]s?|de)\s+(.+?)(?=\s+(?:em|no|na)\b|[?.,!]|$)", n)
        if m: a["material"] = cut(t, idx, m.start(2), m.end(2)).strip(); a["unidade"] = m.group(1); a["regiao_pt"] = region(t); return {k: v for k, v in a.items() if v}
        m = re.search(r"(?:preco|precos|prix|valor|custa|custam)\s+(?:dos|das|do|da|de la|des|de|du|os|as|uns|umas|um|uma|o|a)?\s*(.+?)(?=\s+(?:por|em|no|na|ao|a granel|hoje|atual|actual)\b|[?.,!]|$)", n)
        mat = cut(t, idx, m.start(1), m.end(1)).strip() if m else None
        if mat: mat = re.sub(r"^(?:quel est le|qual o|qual e o)\s+", "", mat, flags=re.I)
        if mat and norm(mat) in {norm(k) for k in MATERIAIS_FR}: mat = MATERIAIS_FR.get(mat.lower(), MATERIAIS_FR.get(norm(mat), mat))
        a["material"] = mat
        mu = re.search(r"(?:por|/)\s*(kg|tonelada|ton|m2|m²|m3|m³|saco|un|unidade|litro|l)\b", n) or re.search(r"(saco de \d+\s*kg)", n)
        a["unidade"] = mu.group(1).replace("saco de ", "saco ") if mu else None
        a["regiao_pt"] = region(t)
    elif tool == "pesquisar_norma":
        a["termo"] = t.strip().rstrip("?")
        m = re.search(r"\b(rgeu|reh|rebap|eurocodigo)\b", n)
        a["tipo"] = {"rgeu": "RGEU", "reh": "REH", "rebap": "REBAP", "eurocodigo": "Eurocodigo"}[m.group(1)] if m else \
            ("DL" if re.search(r"decreto|\bdl\b", n) else "outros")
    elif tool == "pesquisar_biblioteca":
        q = re.sub(r"(?i)^\s*(procura|pesquisa|busca|encontra|mostra)(?:-me)?\s+(?:na|da)\s+biblioteca\s*", "", t).strip().rstrip("?.")
        a["query"] = q or t
        cats = [("fundacoes", r"funda"), ("coberturas", r"cobertura|telhad"), ("isolamento", r"isolament|termic|acustic"),
                ("estrutura", r"estrutur|pilar|viga|laje"), ("revestimentos", r"revestiment|reboco|pavimento|azulejo"), ("redes", r"rede|canaliza|eletric|esgoto")]
        a["categoria"] = next((c for c, rx in cats if re.search(rx, n)), "outros")
    elif tool == "calcular_escada":
        a.update(stair_numbers(n))
        a["altura_total_m"] = a.get("altura_total_m") or find_m(n, [NUM + r"\s*m\s+de\s+(?:altura|desnivel)", r"(?:vencer|desnivel|altura(?: total)?|pe[- ]direito|subir)\D{0,12}?" + NUM + r"\s*m\b"])
        a["espaco_horizontal_m"] = a.get("espaco_horizontal_m") or find_m(n, [NUM + r"\s*m\s+de\s+(?:espaco|comprimento|vao)", r"\bvao(?: livre| disponivel)?(?: de)?\D{0,6}?" + NUM + r"\s*m\b", r"espaco(?: disponivel| em planta| horizontal| livre)?(?: de)?\D{0,6}?" + NUM + r"\s*m\b",
                                             r"comprimento(?: disponivel)?(?: de)?\D{0,6}?" + NUM + r"\s*m\b"])
        a["largura_m"] = a.get("largura_m") or find_m(n, [r"largura(?: de)?\D{0,6}?" + NUM + r"\s*m\b", NUM + r"\s*m\s+de\s+largura"])
        a["tipo_escada"] = "em_L" if re.search(r"\bem l\b", n) else "em_U" if re.search(r"\bem u\b", n) else "circular" if re.search(r"circular|caracol|helicoidal", n) else None
    return {k: v for k, v in a.items() if v is not None}


NUMERIC = {"qtd", "preco_unit_eur", "surface_m2", "altura_total_m", "espaco_horizontal_m", "largura_m", "iva_pct"}


def clean(a):
    """Tipos seguros antes de executar (os argumentos parciais vêm do histórico enviado pelo cliente)."""
    out = {}
    for k, v in a.items():
        if k in NUMERIC:
            v = v if isinstance(v, (int, float)) and not isinstance(v, bool) else fnum(str(v)) if isinstance(v, str) else None
            if v is None or not (0 < v < 1e7): continue
        elif k == "items":
            v = [i for i in (v if isinstance(v, list) else []) if isinstance(i, dict) and isinstance(i.get("qtd"), (int, float))
                 and isinstance(i.get("preco_unit_eur"), (int, float)) and isinstance(i.get("descricao"), str) and 0 < i["qtd"] < 1e7 and 0 <= i["preco_unit_eur"] < 1e7]
            v = [{"descricao": i["descricao"][:200], "qtd": float(i["qtd"]), "unidade": str(i.get("unidade") or "un")[:12],
                  "preco_unit_eur": float(i["preco_unit_eur"])} for i in v][:100] or None
        elif isinstance(v, str): v = v[:300]
        if v is not None: out[k] = v
    return out


def missing(tool, a):
    return [k for k in REQUIRED.get(tool, []) if a.get(k) in (None, "", [])]


# --------------------------------------------------------------------- execução e texto (modelo de frase, sem LLM)
def pedir(campo, tool, parciais=None):
    q, unit = PERGUNTAS.get(campo, ("Falta o dado «%s». Pode indicá-lo?" % campo, None))
    call = {"name": "pedir_precisao", "arguments": {"campo": campo, "pergunta_pt": q, "criticidade": "bloqueante",
                                                    **({"unidade": unit} if unit else {})},
            "requires_user_confirmation": False, "executado": True, "para_ferramenta": tool, "argumentos_parciais": parciais or {}}
    return call, "Para avançar preciso de um dado: **%s**" % q


DEFAULTS = {"criar_orcamento": {"iva_pct": 23.0}, "estimar_custo": {"acabamento": "standard"}, "calcular_escada": {"tipo_escada": "recta"}}


def run_tool(tool, a):
    """Devolve (tool_call, texto PT-PT). Nunca escreve preços que não venham do utilizador."""
    a = {**DEFAULTS.get(tool, {}), **a}
    call = {"name": tool, "arguments": a, "requires_user_confirmation": tool in CONFIRM, "executado": False}
    if tool == "abrir_app":
        call.update(executado=True, resultado={"action": "navigate", "url": URLS_APPS[a["nome_app"]], "target": "_self"})
        return call, "A abrir o módulo **%s** (`%s`)." % (NOME_APP[a["nome_app"]], URLS_APPS[a["nome_app"]])
    if tool == "criar_orcamento":
        sub = sum(i["qtd"] * i["preco_unit_eur"] for i in a["items"]); iva = sub * a["iva_pct"] / 100.0
        call["previsao"] = {"subtotal_eur": round(sub, 2), "iva_eur": round(iva, 2), "total_eur": round(sub + iva, 2)}
        linhas = "\n".join("| %s | %s %s | %s € | %s € |" % (i["descricao"], eur(i["qtd"]).rstrip("0").rstrip(","), i["unidade"],
                                                         eur(i["preco_unit_eur"]), eur(i["qtd"] * i["preco_unit_eur"])) for i in a["items"])
        return call, ("## Orçamento «%s» — %s\n\n| Trabalho | Quantidade | Preço unitário | Valor |\n|---|---|---|---|\n%s\n\n"
                      "Subtotal: **%s €** · IVA %s%%: **%s €** · Total: **%s €**\n\n"
                      "Os preços unitários são os que indicou. Confirma que crio este orçamento na ConstruPilot?"
                      % (a["titulo"], a["cliente_nome"], linhas, eur(sub), eur(a["iva_pct"]).rstrip("0").rstrip(","), eur(iva), eur(sub + iva)))
    if tool == "adicionar_item_orcamento":
        v = a["qtd"] * a["preco_unit_eur"]
        return call, ("Vou acrescentar ao orçamento `%s`: %s — %s %s × %s € = **%s €** (sem IVA). Confirma?"
                      % (a["orcamento_id"], a["descricao"], eur(a["qtd"]).rstrip("0").rstrip(","), a["unidade"], eur(a["preco_unit_eur"]), eur(v)))
    if tool == "exportar_excel":
        return call, "Vou gerar o Excel do orçamento `%s`. Confirma?" % a["orcamento_id"]
    if tool == "calcular_escada":
        r = calculate_stair(StairInputs(altura_total_m=a["altura_total_m"], pe_direito_m=a["altura_total_m"], largura_m=a.get("largura_m", 1.0)))
        call.update(executado=True, resultado={k: r[k] for k in ("dimensoes", "resumo_verificacoes", "alertas", "patamares", "conforto_score")})
        d = r["dimensoes"]; cabe = d["projecao_horizontal_m"] <= a["espaco_horizontal_m"]
        txt = ("## Escada — Stair Engine (RGEU/REH)\n\n- **%d degraus** de %s cm de altura × %s cm de cobertor (Blondel 2h + g = %s cm)\n"
               "- Inclinação %s° · projeção horizontal **%s m** · rampante %s m · largura %s m\n"
               % (d["num_degraus"], eur(d["altura_degrau_cm"]), eur(d["profundidade_cobertor_cm"]), eur(d["blondel"]),
                  eur(d["inclinacao_graus"]).rstrip("0").rstrip(","), eur(d["projecao_horizontal_m"]), eur(d["comprimento_rampante_m"]),
                  eur(a.get("largura_m", 1.0))))
        txt += ("- Cabe no espaço disponível (%s m).\n" % eur(a["espaco_horizontal_m"]) if cabe else
                "- **Não cabe** em linha reta nos %s m disponíveis (precisa de %s m): considere escada em L ou em U, ou degraus mais altos dentro dos limites.\n"
                % (eur(a["espaco_horizontal_m"]), eur(d["projecao_horizontal_m"])))
        for al in r["alertas"] + r["patamares"]: txt += "- ⚠ %s\n" % al
        s = r["resumo_verificacoes"]
        txt += "\nVerificações: %d conformes, %d a confirmar, %d não conformes." % (s["conforme"], s["atencao"], s["nao_conforme"])
        return call, txt
    if tool == "estimar_custo":
        return call, ("Pedido enviado ao **Estimador** da ConstruPilot: %s, %s m², %s, acabamento %s. "
                      "O valor vem do motor de estimação da plataforma; não apresento custos de memória."
                      % ({"maison_neuve": "construção nova", "renovation": "remodelação", "reabilitacao": "reabilitação"}.get(a["tipo_projecto"], a["tipo_projecto"]),
                         eur(a["surface_m2"]).rstrip("0").rstrip(","), a.get("regiao_pt") or "região não indicada (média nacional)", a.get("acabamento", "standard")))
    if tool == "obter_preco_material":
        return call, ("Vou procurar o preço de **%s**%s%s na biblioteca de preços da ConstruPilot (e, se não existir, na pesquisa web, com fonte). "
                      "Não indico preços de memória." % (a["material"], " por %s" % a["unidade"] if a.get("unidade") else "",
                                                          " em %s" % a["regiao_pt"] if a.get("regiao_pt") else ""))
    if tool == "calcular_metrado":
        return call, "Vou pedir à **Plans Pro** o metrado do plano `%s` (elementos, dimensões e dados em falta)." % a["plan_id"]
    if tool == "pesquisar_norma":
        return call, ("Vou pesquisar «%s» nas fontes oficiais (Diário da República, Eurocódigos, LNEC) através da pesquisa de normas da ConstruPilot. "
                      "Não cito artigos ou diplomas de memória." % a["termo"])
    if tool == "pesquisar_biblioteca":
        return call, "Vou procurar na **biblioteca** da ConstruPilot: «%s» (categoria %s)." % (a["query"], a["categoria"])
    return call, ""


SYSTEM_BTP = ("És a Aurora, no papel de Assistente BTP da ConstruPilot. Responde SEMPRE em português de Portugal (PT-PT), mesmo que a pergunta venha "
              "noutra língua. Não inventes preços, custos, artigos de lei nem números de diplomas: se não tens a certeza, diz que deve ser confirmado "
              "na pesquisa de normas ou na biblioteca da ConstruPilot. Usa Markdown (## títulos, listas) e termina com um próximo passo útil.\n"
              "Factos de referência (usa-os quando forem pertinentes):\n"
              "- Classe de betão Cx/y (NP EN 206 / EC2): x = fck em provete cilíndrico (MPa), y = fck,cube em provete cúbico (MPa); ex.: C25/30, C30/37.\n"
              "- Aço A500NR: fyk = 500 MPa, varão nervurado (EC2 / LNEC).\n"
              "- Escadas, regra de Blondel: 2h + g entre 60 e 64 cm (h = altura do degrau, g = cobertor), usada pelo motor de escadas da ConstruPilot.\n"
              "- IVA em Portugal continental: taxa normal 23 %; taxas reduzidas só em casos previstos no Código do IVA (confirmar caso a caso).")


def answer_for(campo, t):
    """Resposta curta a uma pergunta pedir_precisao: «tenho 5 m», «São 85 m²», «Cliente: Pedro Santos», «é o orc_…»."""
    n, idx = nmap(t)
    if campo in ("altura_total_m", "espaco_horizontal_m", "largura_m"):
        return find_m(n, [NUM + r"\s*(?:m|metros?)\b", r"^\D*" + NUM + r"\D*$"])
    if campo == "surface_m2":
        return find_m(n, [NUM + r"\s*(?:m2|m²|metros quadrados)", r"^\D*" + NUM + r"\D*$"])
    if campo == "preco_unit_eur":
        return find_m(n, [NUM + r"\s*(?:€|eur)", r"^\D*" + NUM + r"\D*$"])
    if campo == "qtd": return find_m(n, [r"^\D*" + NUM])
    if campo == "orcamento_id":
        m = re.search(r"\borc_[0-9a-z]{6,}\b", n); return m.group(0) if m else None
    if campo == "plan_id":
        m = re.search(r"\bpln_[0-9a-z_]{4,}\b", n); return m.group(0) if m else None
    if campo == "items": return items_from(t) or None
    if campo in ("cliente_nome", "titulo", "descricao", "material", "termo", "query"):
        v = client_of(t) if campo == "cliente_nome" else (title_of(t) if campo == "titulo" else None)
        pergunta = "?" in t or re.match(r"\s*(o que|qual|quais|como|porque|quanto|quando|onde|obrigad|ok\b|nao|não|depois)", n)
        if not v and (pergunta or len(t.split()) > 8): return None   # mudança de assunto, não é o dado pedido
        if not v:
            v = re.sub(r"(?i)^\s*(?:o\s+|a\s+)?(?:cliente|nome|t[íi]tulo|é|e|chama-se|o nome é)\s*[:\-]?\s*(?:é\s+)?(?:o\s+|a\s+)?", "", t).strip(" .\"'«»“”")
        return v or None
    if campo == "tipo_projecto":
        return args_for("estimar_custo", t + " 1 m2").get("tipo_projecto")
    return None


def pending(historico):
    """Último pedir_precisao da Aurora ainda por responder → (ferramenta, campo, argumentos parciais) ou None."""
    for msg in reversed(historico or []):
        if not isinstance(msg, dict) or msg.get("role") != "assistant": continue
        calls = msg.get("tool_calls")
        c = calls[0] if isinstance(calls, list) and calls and isinstance(calls[0], dict) else {}
        argsd = c.get("arguments") if isinstance(c.get("arguments"), dict) else {}
        parc = c.get("argumentos_parciais") if isinstance(c.get("argumentos_parciais"), dict) else {}
        if c.get("name") == "pedir_precisao" and c.get("para_ferramenta") in REQUIRED and argsd.get("campo") in PERGUNTAS:
            # o histórico vem do cliente: só se aceitam argumentos conhecidos da ferramenta, com tipos simples
            ok = {k: v for k, v in parc.items() if isinstance(k, str) and len(k) < 40 and isinstance(v, (str, int, float, list)) and not isinstance(v, bool)}
            return c["para_ferramenta"], argsd["campo"], ok
        return None
    return None


def decide(text, historico=None):
    """→ (tool_call | None, texto | None). None = conversa (responde o modelo).
    Com histórico: se a Aurora acabou de pedir um dado, a mensagem completa esse pedido, salvo se for um pedido novo."""
    tool = classify(text); pend = pending(historico)
    cont = None
    if pend and (tool == "conversa" or tool == pend[0]):
        ptool, campo, a = pend
        v = answer_for(campo, text)
        extra = {k: val for k, val in args_for(ptool, text).items() if k not in a and val not in (None, "", [])}
        if v not in (None, "", []) or extra or tool == ptool:   # a mensagem traz dados para o pedido em curso
            if v not in (None, "", []): a[campo] = v
            a.update(extra); tool, cont = ptool, a
    if cont is not None:
        a = cont
    elif tool == "conversa":
        return None, None
    else:
        a = args_for(tool, text)
    a = clean(a)
    if tool == "abrir_app" and a.get("nome_app") not in URLS_APPS: a.pop("nome_app", None)
    falta = missing(tool, a)
    if falta: return pedir(falta[0], tool, a)
    return run_tool(tool, a)
