"""Base de conhecimento de legislação oficial (Diário da República, texto consolidado).

Os textos são obtidos de diariodarepublica.pt e guardados como AURORA_KB_<SIGLA>.txt (cabeçalho FONTE/OBTIDO).
`build()` divide-os em artigos e grava um índice; `search()` devolve artigos por BM25 (determinístico, sem rede).
A Aurora só cita o que vem destes textos: diploma, artigo e a frase exata.
"""
import json
import math
import re
import unicodedata
from pathlib import Path

DIPLOMAS = {
    "RGEU": "Regulamento Geral das Edificações Urbanas (DL 38382/51)",
    "RJUE": "Regime Jurídico da Urbanização e Edificação (DL 555/99)",
    "REH": "Regulamento de Desempenho Energético dos Edifícios de Habitação (DL 101-D/2020)",
    "SCIE": "Regime Jurídico da Segurança Contra Incêndio em Edifícios (DL 220/2008)",
    "RT-SCIE": "Regulamento Técnico de Segurança Contra Incêndio em Edifícios (Portaria 1532/2008)",
    "ACESSIBILIDADES": "Regime da acessibilidade (DL 163/2006)",
    "RRAE": "Regulamento dos Requisitos Acústicos dos Edifícios (DL 129/2002)",
    "CIVA": "Código do Imposto sobre o Valor Acrescentado",
    # áreas profissionais (18/12): trabalho, contabilidade, fiscal, sociedades, dados pessoais, publicidade, contratação pública, SST
    "CT": "Código do Trabalho (Lei 7/2009)",
    "SST": "Regime jurídico da segurança e saúde no trabalho (Lei 102/2009)",
    "ESTALEIROS": "Segurança e saúde nos estaleiros temporários ou móveis (DL 273/2003)",
    "SNC": "Sistema de Normalização Contabilística (DL 158/2009)",
    "CIRC": "Código do Imposto sobre o Rendimento das Pessoas Coletivas",
    "CIRS": "Código do Imposto sobre o Rendimento das Pessoas Singulares",
    "LGT": "Lei Geral Tributária (DL 398/98)",
    "CSC": "Código das Sociedades Comerciais (DL 262/86)",
    "CC": "Código Civil (DL 47344/66)",
    "LEI-RGPD": "Execução nacional do RGPD (Lei 58/2019)",
    "RGPD": "Regulamento Geral sobre a Proteção de Dados (Regulamento (UE) 2016/679)",
    "CPUB": "Código da Publicidade (DL 330/90)",
    "CCP": "Código dos Contratos Públicos (DL 18/2008)",
    # Espanha (BOE e codigotecnico.org)
    "ES/LOE": "Ley 38/1999 de Ordenación de la Edificación (LOE)",
    "ES/CTE": "Real Decreto 314/2006, Código Técnico de la Edificación (CTE), parte I",
    "ES/DB-SUA": "CTE, Documento Básico SUA — Seguridad de utilización y accesibilidad",
    "ES/DB-SI": "CTE, Documento Básico SI — Seguridad en caso de incendio",
    "ES/DB-HS": "CTE, Documento Básico HS — Salubridad",
    "ES/DB-HE": "CTE, Documento Básico HE — Ahorro de energía",
    # França (Légifrance)
    "FR/ACCES-LOGEMENT": "Arrêté du 24 décembre 2015 (accessibilité des bâtiments d'habitation collectifs et maisons individuelles neufs)",
    "FR/ACCES-ERP": "Arrêté du 20 avril 2017 (accessibilité des établissements recevant du public neufs)",
}
PAISES = {"PT", "ES", "FR", "IT", "DE", "UK", "BE", "CH", "LU", "BR", "AO", "MZ", "CV", "MA", "DZ", "TN", "SN", "CI", "US", "CA", "MX", "AR", "CL", "CO", "PE",
          "ZA", "NG", "KE", "EG"}
VERSAO = 1
ART = re.compile(r"^Artigo\s+(\d+)\.?\s*[ºo°]?(?:\s*-\s*([A-Z]))?\s*$")
RUIDO = re.compile(r"^(?:Alterad[oa]s? pel[oa]s?|Aditad[oa]s? pel[oa]s?|Retificad[oa]s? pel[oa]s?|Ver altera(?:ç|c)(?:õ|o)es ao texto|"
                   r"Ver documento original|Consultar vers(?:õ|o)es|Partilhar|Imprimir)\b", re.I)
SEC_ANEXO = re.compile(r"^Sec(?:ç|c)[ãa]o\s+(\d+(?:\.\d+)*)\s*[-—]\s*(.*?):?\s*$")
CORTE = re.compile(r"^(?:ANEXO\b|Anexo(?:\s+[IVXLC\d]+)?\s*$)")
STOP = set("a o os as de do da dos das e em no na nos nas um uma uns umas por para com sem que se ao aos ou mais menos "
           "qual quais quanto e/ou sao ser deve devem pode podem nao sua seu suas seus este esta estes estas esse essa "
           "artigo artigos n.o n.os numero alinea "
           "le la les des du un une et est pour dans pas avec sont sur au aux ce cette il elle doit doivent "
           "el los las del y para con es son una unos al lo su sus debe deben articulo apartado".split())
SIN = {"pe-direito": "pe direito", "pedireito": "pe direito", "wc": "instalacoes sanitarias", "casa de banho": "instalacoes sanitarias",
       "casas de banho": "instalacoes sanitarias", "quarto": "compartimento", "quartos": "compartimentos", "janela": "vaos", "janelas": "vaos"}


def norm(s):
    s = unicodedata.normalize("NFKD", s.lower())
    return "".join(c for c in s if not unicodedata.combining(c))


def tokens(s):
    s = norm(s)
    for k, v in SIN.items():
        s = re.sub(r"\b%s\b" % re.escape(k), v, s)
    out = []
    for w in re.findall(r"[a-z0-9]+(?:,[0-9]+)?", s):
        if w in STOP or len(w) < 2 and not w.isdigit():
            continue
        out.append(w[:7] if w.isalpha() and len(w) > 7 else w)   # radical curto: compartimento/compartimentos
    return out


def parse_comum(txt, sigla, pais):
    """Formato comum (kb_converter): «@@UNIDADE id | título» seguido do texto."""
    fonte = (re.search(r"^FONTE:\s*(\S+)", txt, re.M) or [None, ""])[1]
    out, cur, pos = [], None, {}
    def fecha(c):
        if not c: return
        texto = "\n".join(c.pop("linhas")).strip()
        if not texto: return
        if c["artigo"] in pos:   # o mesmo apartado repetido (índice do documento): fica o que tem mais texto
            if len(out[pos[c["artigo"]]]["texto"]) >= len(texto): return
            out[pos[c["artigo"]]] = None
        c.update(texto=(c.pop("titulo") + "\n" + texto).strip(), fonte=fonte, revogado=bool(re.match(r"^\(?(?:derogad|abrog|revogad)", norm(texto))))
        pos[c["artigo"]] = len(out); out.append(c)
    for raw in txt.splitlines():
        if raw.startswith("@@UNIDADE "):
            fecha(cur)
            uid, _, tit = raw[10:].partition("|")
            cur = {"diploma": sigla, "pais": pais, "artigo": uid.strip(), "titulo": tit.strip(), "linhas": [], "secao": ""}
        elif cur is not None and raw.strip():
            cur["linhas"].append(raw.strip())
    fecha(cur)
    return [a for a in out if a]


def parse(txt, sigla):
    """Texto do DRE → [{diploma, artigo, texto, fonte, revogado}]. O que vem antes do 1.º artigo (preâmbulo) é ignorado."""
    fonte = ""
    m = re.search(r"^FONTE:\s*(\S+)", txt, re.M)
    if m: fonte = m.group(1)
    arts, cur, titulo, nome, anexo = [], None, "", False, False
    for raw in txt.splitlines():
        ln = raw.strip()
        if not ln or RUIDO.match(ln):
            continue
        a = ART.match(ln)
        if a:   # também dentro do anexo: o RRAE e o RT-SCIE são regulamentos publicados em anexo ao diploma que os aprova
            nome = False
            if cur: arts.append(cur)
            cur = {"diploma": sigla, "artigo": a.group(1) + (("-" + a.group(2)) if a.group(2) else ""), "linhas": [], "secao": titulo,
                   "anexo": anexo}
            continue
        if CORTE.match(ln):   # anexo: fecha o último artigo; daqui em diante cada «Secção N.N» é uma unidade citável
            if cur: arts.append(cur)
            cur, anexo, titulo = None, True, ""; continue
        if anexo:
            sc = SEC_ANEXO.match(ln)
            if sc:
                if cur: arts.append(cur)
                cur = {"diploma": sigla, "artigo": "anexo-" + sc.group(1), "linhas": [sc.group(2)], "secao": titulo}; continue
            if re.match(r"^Cap[ií]tulo\s+\d+\s*-", ln):
                if cur: arts.append(cur)
                cur, titulo = None, ln.rstrip(":"); continue
        if re.match(r"^(?:Cap[ií]tulo|T[ií]tulo|Sec(?:ç|c)[ãa]o|Subsec(?:ç|c)[ãa]o)\s+[IVXLC\d]+\.?\s*$", ln, re.I):
            titulo = ln; nome = True; continue
        if nome:   # a linha a seguir a «Capítulo III» é o nome da divisão, não texto do artigo anterior
            titulo += " — " + ln; nome = False; continue
        if cur is not None:
            cur["linhas"].append(ln)
    if cur: arts.append(cur)
    out, pos = [], {}
    for a in arts:
        texto = "\n".join(a.pop("linhas")).strip()
        no_anexo = a.pop("anexo", False)
        if not texto:
            continue
        if a["artigo"] in pos:   # mesmo número: o artigo do regulamento em anexo prevalece sobre o do diploma de aprovação
            if not no_anexo or out[pos[a["artigo"]]].get("_anexo"):
                continue
            out[pos[a["artigo"]]] = None
        pos[a["artigo"]] = len(out)
        a["_anexo"] = no_anexo
        a["texto"] = texto
        a["fonte"] = fonte
        a["revogado"] = bool(re.match(r"^\(?revogad[oa]", norm(texto))) or norm(texto).startswith("notas") and len(texto) < 600
        out.append(a)
    out = [a for a in out if a]
    for a in out: a.pop("_anexo", None)
    return out


def build(raw_dir, out_file):
    arts = []
    for f in sorted(Path(raw_dir).glob("AURORA_KB_*.txt")):
        sigla = f.stem[len("AURORA_KB_"):].upper()
        pais = sigla[:2] if len(sigla) > 3 and sigla[2] == "_" and sigla[:2] in PAISES else "PT"
        txt = f.read_text(encoding="utf-8", errors="replace")
        if pais != "PT":
            arts += parse_comum(txt, sigla[3:], pais)
        else:
            arts += [dict(a, pais="PT") for a in parse(txt, sigla)]
    docs = [tokens(a["diploma"] + " " + a["secao"] + " " + a["texto"]) for a in arts]
    df = {}
    for d in docs:
        for w in set(d): df[w] = df.get(w, 0) + 1
    idx = {"versao": VERSAO, "artigos": arts, "len": [len(d) for d in docs], "df": df,
           "tf": [{w: d.count(w) for w in set(d)} for d in docs]}
    Path(out_file).parent.mkdir(parents=True, exist_ok=True)
    tmp = Path(str(out_file) + ".tmp")
    tmp.write_text(json.dumps(idx, ensure_ascii=False), encoding="utf-8")
    tmp.replace(out_file)
    return {k: sum(1 for a in arts if chave(a) == k) for k in sorted({chave(a) for a in arts})}


def chave(a):
    return a["diploma"] if a.get("pais", "PT") == "PT" else "%s/%s" % (a["pais"], a["diploma"])


_CACHE = {}


def load(path):
    p = Path(path)
    if not p.exists():
        return None
    k = (str(p), p.stat().st_mtime)
    if k not in _CACHE:
        _CACHE.clear(); _CACHE[k] = json.loads(p.read_text(encoding="utf-8"))
    return _CACHE[k]


def search(idx, query, k=3, diploma=None, k1=1.4, b=0.75, pais=None):
    """BM25. `diploma` restringe à sigla pedida. Artigos revogados só aparecem se nada mais tiver pontuação."""
    if not idx:
        return []
    q = tokens(query)
    n = len(idx["artigos"]); avg = sum(idx["len"]) / max(n, 1)
    ref = re.search(r"\bart(?:igo|\.)?\s*(\d+)", norm(query))
    sec = re.search(r"\bsec(?:cao|\.)?\s*(\d+\.\d+)", norm(query))
    res = []
    for i, a in enumerate(idx["artigos"]):
        if diploma and a["diploma"] not in (diploma if isinstance(diploma, tuple) else (diploma,)):
            continue
        if pais and a.get("pais", "PT") != pais:
            continue
        tf = idx["tf"][i]; s = 0.0
        for w in q:
            f = tf.get(w)
            if not f: continue
            dfw = idx["df"].get(w, 0)
            s += math.log(1 + (n - dfw + 0.5) / (dfw + 0.5)) * f * (k1 + 1) / (f + k1 * (1 - b + b * idx["len"][i] / avg))
        if ref and a["artigo"].split("-")[0] == ref.group(1) or sec and a["artigo"] == "anexo-" + sec.group(1):
            s += 5.0
        if s > 0:
            res.append((s - (100 if a["revogado"] else 0), i))
    res.sort(reverse=True)
    return [dict(idx["artigos"][i], score=round(s, 3)) for s, i in res[:k]]


def nome(a):
    return DIPLOMAS.get(chave(a), a["diploma"])


def diploma_of(text):
    t = norm(text)
    for s, rx in (("DB-SUA", r"\bdb[- ]?sua\b|\bsua\b"), ("DB-SI", r"\bdb[- ]?si\b"), ("DB-HS", r"\bdb[- ]?hs\b"), ("DB-HE", r"\bdb[- ]?he\b"),
                  ("LOE", r"\bloe\b|ordenacion de la edificacion"), ("CTE", r"\bcte\b|codigo tecnico de la edificacion")):
        if re.search(rx, t): return ("CTE", "DB-SUA", "DB-SI", "DB-HS", "DB-HE") if s == "CTE" else s   # o CTE inclui os documentos básicos
    if re.search(r"\brt[- ]?scie\b|regulamento tecnico de seguranca", t): return "RT-SCIE"
    for s, rx in (("RGEU", r"\brgeu\b"), ("RJUE", r"\brjue\b"), ("REH", r"\breh\b"), ("SCIE", r"\bscie\b|incendio"),
                  ("ACESSIBILIDADES", r"acessibilidade|mobilidade condicionada|\b163/2006\b"), ("RRAE", r"\brrae\b|acustic"),
                  ("CIVA", r"\bciva\b|\biva\b"),
                  ("CT", r"codigo do trabalho|\bferias\b|contrato de trabalho|periodo experimental|despedimento|trabalho suplementar|horas extra|teletrabalho"),
                  ("ESTALEIROS", r"estaleiro|plano de seguranca e saude|coordenador de seguranca"),
                  ("SST", r"seguranca e saude no trabalho|medicina do trabalho|\b102/2009\b"),
                  ("SNC", r"\bsnc\b|normalizacao contabilistica|\bncrf\b"),
                  ("CIRC", r"\bcirc\b|\birc\b|pessoas coletivas"), ("CIRS", r"\bcirs\b|\birs\b|pessoas singulares"),
                  ("LGT", r"lei geral tributaria|\blgt\b"),
                  ("CSC", r"sociedades comerciais|\bcsc\b|sociedade por quotas|sociedade anonima|capital social|gerente|assembleia geral"),
                  ("LEI-RGPD", r"\b58/2019\b"),
                  ("RGPD", r"\brgpd\b|\bgdpr\b|dados pessoais|protecao de dados|encarregado de protecao|\bdpo\b"),
                  ("CPUB", r"codigo da publicidade|publicidade"),
                  ("CCP", r"contratos publicos|contratacao publica|\bccp\b|concurso publico|ajuste direto|empreitada de obras publicas"),
                  ("CC", r"codigo civil|arrendamento|compra e venda|empreitada|usucapiao|heranca|prescricao")):
        if re.search(rx, t): return s
    return None


def frase(a, query, n=2, maximo=700):
    """As frases do artigo que mais partilham termos com a pergunta (texto literal, para citar)."""
    q = set(tokens(query))
    partes = [p.strip() for p in re.split(r"(?<=[.;:])\s+(?=\d+\s*[-.]|[A-Z]|[a-z]\))", a["texto"].replace("\n", " ")) if p.strip()]
    sc = sorted(((len(q & set(tokens(p))), -i, p) for i, p in enumerate(partes)), reverse=True)
    escolhidas = sorted([(-i, p) for s, i, p in sc[:n] if s > 0])
    return " … ".join(p for _, p in escolhidas)[:maximo] or a["texto"][:400]


def citar(a):
    if a.get("pais", "PT") != "PT":
        return "%s, %s" % (a["diploma"], a["artigo"])
    if a["artigo"].startswith("anexo-"):
        return "%s, anexo, secção %s" % (a["diploma"], a["artigo"][6:])
    return "%s, art. %s.º" % (a["diploma"], a["artigo"])


def janela(a, query, tamanho=2000):
    """Trecho contínuo do artigo (linhas inteiras, até `tamanho` caracteres) com mais termos da pergunta.
    Ao contrário de `frase`, mantém juntas a alínea e as suas subalíneas (ex.: RRAE art. 5.º a) i) 33 dB)."""
    linhas = [l for l in a["texto"].split("\n") if l.strip()]
    if sum(len(l) + 1 for l in linhas) <= tamanho:
        return a["texto"]
    q = set(tokens(query)); melhor, ini = -1, 0
    for i in range(len(linhas)):
        tot, ws, j = 0, set(), i
        while j < len(linhas) and tot + len(linhas[j]) <= tamanho:
            tot += len(linhas[j]) + 1; ws |= set(tokens(linhas[j])); j += 1
        sc = len(q & ws)
        if sc > melhor: melhor, ini = sc, i
    while ini + 1 < len(linhas) and not (q & set(tokens(linhas[ini + 1]))) and not (q & set(tokens(linhas[ini]))):
        ini += 1   # começa junto da 1.ª linha com termos da pergunta (deixa uma linha antes, que costuma ser o título da alínea)
    out, tot = [], 0
    for l in linhas[ini:]:
        if tot + len(l) > tamanho: break
        out.append(l); tot += len(l) + 1
    return ("… " if ini else "") + "\n".join(out) + (" …" if ini + len(out) < len(linhas) else "")


LINGUAS = {"pt": set("o os as do da dos das que não uma em no na para com é são pelo pela você qual quais "
                     "olá ola obrigado chamas fazes podes falar tudo bem estás és".split()),
           "fr": set("le la les des du un une est et pour dans que pas avec sont vous il elle sur au aux quelle quel "
                     "en je j' quoi fais fait faire peux peut parles sais comment pourquoi où ça c'est cette mon ton ma ta mes "
                     "bonjour salut merci oui chantier devis combien".split()),
           "es": set("el los las del un una es y para en que no con son usted por al lo cuál cuánto qué "
                     "hola cómo puedes haces gracias llamas hablas buenas buenos días tardes noches".split()),
           "en": set("the a an is are and for of in that not with you it be on to this what which hello hi hey thanks thank please morning evening how".split()),
           "it": set("il lo gli di del della un una è che non con sono per mi ciao aiuti puoi come".split()),
           "de": set("der die das und ist ein eine nicht mit für zu den von auf sie sind kannst hallo bei was weißt über ich wie bitte "
                     "guten abend morgen tag können wir ihr mir dich mich".split())}


def lingua(txt):
    w = re.findall(r"[a-zà-ÿ']+", txt.lower())
    sc = {k: sum(1 for x in w if x in v) for k, v in LINGUAS.items()}
    if re.search(r"[äöüß]", txt.lower()): sc["de"] += 2   # letras que só o alemão usa
    return max(sc, key=sc.get) if any(sc.values()) else "pt"


def pais_do_pedido(txt, detetado=None):
    """País cuja legislação se pesquisa: o detetado no pedido; senão, a língua (francês → França, espanhol → Espanha); senão Portugal."""
    if detetado: return detetado
    return {"fr": "FR", "es": "ES"}.get(lingua(txt), "PT")
