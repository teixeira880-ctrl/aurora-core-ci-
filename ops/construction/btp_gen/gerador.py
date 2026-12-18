"""Gerador de frases do Assistente BTP com resposta certa conhecida (dados de treino e teste em escala).

Cada modelo de frase pertence a UM conjunto: "treino" ou "teste". O teste usa modelos de frase diferentes
(não só valores diferentes), para medir se a Aurora aprendeu a tarefa e não as frases.
Ruído aplicado: maiúsculas/minúsculas, sem acentos, erros de escrita, abreviaturas, delicadezas, pontuação.

Saída (formato dos exames AC-BTP, corrigível com btp_grade.py):
  {"id", "turnos": [texto], "esperado": {"tool", "args"}, "intencao", "modelo", "lingua"}
Uso: python gerador.py [n_por_conjunto] → treino.jsonl, validacao.jsonl, teste.jsonl
"""
import json
import random
import re
import sys
import unicodedata
from pathlib import Path

HERE = Path(__file__).resolve().parent

CLIENTES = ["João Silva", "Ana Costa", "Pedro Santos", "Marta Reis", "Luís Faria", "Rita Lopes", "Carlos Dias", "Inês Matos", "Rui Paiva",
            "Sofia Neves", "Miguel Rocha", "Teresa Pinto", "Hugo Alves", "Beatriz Cunha", "Paulo Reis", "Joana Ferreira", "Nuno Gomes"]
TITULOS = ["Remodelação WC", "Cozinha nova", "Muro de vedação", "Telhado", "Pintura exterior", "Ampliação garagem", "Fachada",
           "Pavimento sala", "Isolamento sótão", "Casa de banho suite", "Terraço", "Escada interior", "Anexo", "Piscina"]
TRABALHOS = [("m²", "ladrilho"), ("m²", "pintura"), ("m²", "azulejo"), ("m", "rodapé"), ("m²", "isolamento"), ("un", "porta interior"),
             ("un", "janela"), ("m³", "betão"), ("m", "muro em bloco"), ("m²", "telha"), ("m²", "capoto"), ("m", "caleira"),
             ("un", "base de duche"), ("m²", "pavimento flutuante"), ("un", "radiador"), ("m²", "reboco"), ("m", "tubo PVC 110")]
REGIOES = ["Lisboa", "Porto", "Braga", "Faro", "Coimbra", "Setúbal", "Aveiro", "Leiria", "Viseu", "Évora", "Sintra", "Guimarães"]
MATERIAIS = ["bloco térmico", "cimento", "tijolo de 11", "aço A500NR", "areia", "brita", "betão C25/30", "tinta plástica", "gesso cartonado",
             "telha cerâmica", "isolamento XPS", "lã de rocha", "pavimento vinílico", "argamassa cola", "caleira de zinco", "madeira de pinho"]
APPS = {"orcamento": ["orçamentos", "módulo de orçamentos", "os orçamentos"], "plans-pro": ["Plans Pro", "a Plans Pro"],
        "calculadoras": ["calculadoras", "as calculadoras"], "estimador": ["estimador", "o estimador"],
        "biblioteca": ["biblioteca", "a biblioteca"], "escadas": ["calculadora de escadas", "as escadas"], "precos": ["página de preços", "os preços"]}
APPS_EN = {"orcamento": "quotes", "estimador": "estimator", "biblioteca": "library", "escadas": "stairs tool", "calculadoras": "calculators"}
APPS_FR = {"orcamento": "devis", "estimador": "estimateur", "biblioteca": "bibliothèque", "calculadoras": "calculatrice"}
APPS_ES = {"orcamento": "presupuestos", "estimador": "estimador", "biblioteca": "biblioteca"}
NORMAS = [("acessibilidades em edifícios", "acessibilidade"), ("isolamento acústico entre frações", "acust"), ("ventilação de cozinhas", "ventila"),
          ("segurança contra incêndio em habitação", "incendio"), ("pé-direito mínimo", "direito"), ("licenciamento de obras", "licenciamento"),
          ("áreas mínimas dos quartos", "areas"), ("eficiência energética", "energ")]
BIBLIO = [("isolamento de coberturas planas", "cobertura"), ("fundações por estacas", "fundac"), ("revestimentos de fachada", "revestiment"),
          ("lajes aligeiradas", "laje"), ("redes de águas", "rede")]
CONVERSA = ["O que significa a classe de betão {c}?", "Qual a diferença entre {c} e C30/37?", "Como se arma uma laje maciça?",
            "Quanto tempo demora a cura do betão?", "Que impermeabilização aconselhas para um terraço?", "Que tipo de fundação uso num terreno argiloso?",
            "Explica-me a regra de Blondel.", "Como se faz um orçamento bem feito?", "O que é o metrado?", "Que precauções tomar ao betonar no inverno?",
            "A minha casa tem {s} m², que isolamento recomendas?", "Qual a área de uma sala de {a} por {b} metros?", "Bom dia! Tudo bem?",
            "Obrigado, foi muito útil!", "O cliente pediu um desconto, o que faço?", "Qual é a escala do desenho?", "Como reparo uma fissura numa parede?",
            "Para que serve uma junta de dilatação?", "Que espessura deve ter o reboco exterior?", "Como se calcula o volume de uma sapata?",
            "Que tinta uso numa casa de banho?", "O pé-direito normal de uma sala?", "Quantos sacos de cimento leva 1 m³ de betão?",
            "Como funciona o estimador?", "O que é o aço A500NR?", "Porque é que as escadas têm patamares?", "Qual a melhor telha para zonas de vento?",
            "A minha escada tem um degrau partido, como reparo?", "Preciso de ajuda com a minha casa", "Que documentos preciso para uma obra?"]


def deaccent(s):
    return "".join(c for c in unicodedata.normalize("NFD", s) if unicodedata.category(c) != "Mn")


def pt_num(x):
    s = ("%.2f" % x).rstrip("0").rstrip(".")
    return s.replace(".", ",")


def typo(word, rng):
    if len(word) < 6: return word
    i = rng.randrange(1, len(word) - 2); k = rng.random()
    if k < .4: return word[:i] + word[i + 1:]                      # apaga
    if k < .8: return word[:i] + word[i + 1] + word[i] + word[i + 2:]  # troca
    return word[:i] + word[i] + word[i:]                             # duplica


KEYWORDS = ["orçamento", "orcamento", "estimador", "biblioteca", "calculadoras", "escada", "exporta", "adiciona", "estimativa", "metrado"]


def ruido(t, rng, lingua):
    if lingua == "pt":
        if rng.random() < .25: t = deaccent(t)
        if rng.random() < .15: t = t.lower()
        if rng.random() < .15:
            for kw in KEYWORDS:
                if kw in t: t = t.replace(kw, typo(kw, rng), 1); break
        if rng.random() < .2: t = rng.choice(["Olá, ", "Bom dia, ", "Por favor, ", "Boa tarde. ", "Ei, "]) + t[0].lower() + t[1:]
        if rng.random() < .15: t = t.rstrip("?.!") + rng.choice([", se faz favor", " pf", ", obrigado", " por favor"])
        if rng.random() < .1: t = t.replace(" para ", " p/ ", 1)
    if rng.random() < .15: t = t.rstrip("?.!")
    return t


# ------------------------------------------------------------------ modelos: (conjunto, intenção, função) → (texto, args, língua)
def M(conj, intent):
    def deco(f):
        MODELOS.append((conj, intent, f.__name__, f)); return f
    return deco


MODELOS = []


def app(r):
    k = r.choice(list(APPS)); return k, r.choice(APPS[k])


@M("treino", "abrir_app")
def ab1(r): k, a = app(r); return "Abre %s" % a, {"nome_app": {"eq": k}}, "pt"
@M("treino", "abrir_app")
def ab2(r): k, a = app(r); return "Quero ir a %s" % a, {"nome_app": {"eq": k}}, "pt"
@M("treino", "abrir_app")
def ab3(r): k = r.choice(list(APPS_EN)); return "Open the %s" % APPS_EN[k], {"nome_app": {"eq": k}}, "en"
@M("treino", "abrir_app")
def ab4(r): k = r.choice(list(APPS_FR)); return "Ouvre le module %s" % APPS_FR[k], {"nome_app": {"eq": k}}, "fr"
@M("teste", "abrir_app")
def ab5(r): k, a = app(r); return "Leva-me %s" % ("à " + a if a.startswith(("a ", "biblio", "página")) else "ao " + a), {"nome_app": {"eq": k}}, "pt"
@M("teste", "abrir_app")
def ab6(r): k = r.choice(list(APPS_EN)); return "Take me to the %s" % APPS_EN[k], {"nome_app": {"eq": k}}, "en"
@M("teste", "abrir_app")
def ab7(r): k = r.choice(list(APPS_ES)); return "Quiero abrir los %s" % APPS_ES[k] if k == "orcamento" else "Quiero abrir el %s" % APPS_ES[k], {"nome_app": {"eq": k}}, "es"
@M("teste", "abrir_app")
def ab8(r): k, a = app(r); return "Mostra-me %s" % a, {"nome_app": {"eq": k}}, "pt"


def itens(r, n=None):
    out = []
    for u, d in r.sample(TRABALHOS, n or r.randint(1, 3)):
        q = r.choice([1, 2, 3, 4, 5, 6, 8, 10, 12, 15, 20, 25, 30, 40, 50, 80, 120]); p = r.choice([6.5, 8, 9, 12, 18, 22, 25, 28, 30, 45, 55, 60, 85, 110, 120, 180, 250, 420])
        out.append((q, u, d, p))
    return out


def itxt(its, sep=" e ", fmt="{q} {u} de {d} a {p} €/{u}"):
    return sep.join(fmt.format(q=pt_num(q), u=u, d=d, p=pt_num(p)) for q, u, d, p in its)


def pairs(its): return {"pairs": [[q, p] for q, _, _, p in its]}


@M("treino", "criar_orcamento")
def co1(r):
    c, t, its = r.choice(CLIENTES), r.choice(TITULOS), itens(r)
    return "Cria um orçamento para o cliente %s, título '%s': %s" % (c, t, itxt(its)), {"cliente_nome": {"contains": deaccent(c).lower()}, "items": pairs(its)}, "pt"
@M("treino", "criar_orcamento")
def co2(r):
    c, t, its = r.choice(CLIENTES), r.choice(TITULOS), itens(r)
    return "Faz um orçamento '%s' para a Sra. %s com %s" % (t, c, itxt(its, ", ")), {"cliente_nome": {"contains": deaccent(c).lower()}, "items": pairs(its)}, "pt"
@M("treino", "criar_orcamento")
def co3(r):
    c, t, its = r.choice(CLIENTES), r.choice(TITULOS), itens(r, 1)
    return "Necesito un presupuesto para el cliente %s, '%s': %s" % (c, t, itxt(its)), {"cliente_nome": {"contains": deaccent(c).lower()}, "items": pairs(its)}, "es"
@M("teste", "criar_orcamento")
def co4(r):
    c, t, its = r.choice(CLIENTES), r.choice(TITULOS), itens(r)
    return "Orçamento para o Sr. %s — '%s': %s" % (c, t, itxt(its)), {"cliente_nome": {"contains": deaccent(c).lower()}, "items": pairs(its)}, "pt"
@M("teste", "criar_orcamento")
def co5(r):
    c, t, its = r.choice(CLIENTES), r.choice(TITULOS), itens(r)
    return "Preciso de um orçamento novo ao cliente %s chamado '%s' com %s" % (c, t, itxt(its, "; ")), {"cliente_nome": {"contains": deaccent(c).lower()}, "items": pairs(its)}, "pt"


@M("treino", "criar_orcamento:falta")
def cf1(r): its = itens(r, 1); return "Faz-me um orçamento de %s" % itxt(its), {"campo": {"in": ["cliente_nome", "titulo"]}}, "pt"
@M("teste", "criar_orcamento:falta")
def cf2(r): return "Cria um orçamento para o cliente %s" % r.choice(CLIENTES), {"campo": {"in": ["titulo", "items"]}}, "pt"


def oid(r): return "orc_" + "".join(r.choice("0123456789abcdef") for _ in range(12))


@M("treino", "adicionar_item_orcamento")
def ad1(r):
    o, (q, u, d, p) = oid(r), itens(r, 1)[0]
    return "Adiciona %s %s de %s a %s €/%s ao orçamento %s" % (pt_num(q), u, d, pt_num(p), u, o), {"orcamento_id": {"eq": o}, "qtd": {"num": q}, "preco_unit_eur": {"num": p}}, "pt"
@M("treino", "adicionar_item_orcamento")
def ad2(r):
    o, (q, u, d, p) = oid(r), itens(r, 1)[0]
    return "Mete no %s %s %s de %s a %s €" % (o, pt_num(q), u, d, pt_num(p)), {"orcamento_id": {"eq": o}, "qtd": {"num": q}, "preco_unit_eur": {"num": p}}, "pt"
@M("teste", "adicionar_item_orcamento")
def ad3(r):
    o, (q, u, d, p) = oid(r), itens(r, 1)[0]
    return "Acrescenta ao orçamento %s: %s %s de %s a %s €/%s" % (o, pt_num(q), u, d, pt_num(p), u), {"orcamento_id": {"eq": o}, "qtd": {"num": q}, "preco_unit_eur": {"num": p}}, "pt"
@M("teste", "adicionar_item_orcamento")
def ad4(r):
    o = oid(r); q = r.choice([2, 3, 4, 5]); p = r.choice([90, 150, 180, 300])
    return "Ajoute %d fenêtres à %d € au devis %s" % (q, p, o), {"orcamento_id": {"eq": o}, "qtd": {"num": q}, "preco_unit_eur": {"num": p}}, "fr"
@M("treino", "adicionar_item_orcamento:falta")
def af1(r): return "Adiciona %d sacos de cimento ao último orçamento" % r.choice([3, 5, 10]), {"campo": {"in": ["orcamento_id", "preco_unit_eur"]}}, "pt"


@M("treino", "exportar_excel")
def ex1(r): o = oid(r); return "Exporta o orçamento %s para Excel" % o, {"orcamento_id": {"eq": o}}, "pt"
@M("teste", "exportar_excel")
def ex2(r): o = oid(r); return "Gera-me o ficheiro Excel do %s" % o, {"orcamento_id": {"eq": o}}, "pt"
@M("treino", "exportar_excel:falta")
def ef1(r): return "Exporta o excel do orçamento", {"campo": {"eq": "orcamento_id"}}, "pt"
@M("teste", "exportar_excel:falta")
def ef2(r): return "Quero o orçamento em Excel", {"campo": {"eq": "orcamento_id"}}, "pt"


def pid(r): return "pln_" + "".join(r.choice("0123456789abcdefxyz") for _ in range(8))


@M("treino", "calcular_metrado")
def me1(r): p = pid(r); return "Calcula o metrado do plano %s" % p, {"plan_id": {"eq": p}}, "pt"
@M("teste", "calcular_metrado")
def me2(r): p = pid(r); return "Medições da planta %s, por favor" % p, {"plan_id": {"eq": p}}, "pt"
@M("treino", "calcular_metrado:falta")
def mf1(r): return "Faz o metrado da planta", {"campo": {"eq": "plan_id"}}, "pt"


TIPOS = [("moradia nova", "maison_neuve"), ("casa nova", "maison_neuve"), ("construção nova", "maison_neuve"),
         ("remodelação de um apartamento", "renovation"), ("reabilitação de uma casa antiga", "reabilitacao")]
ACAB = [("acabamento económico", "economico"), ("gama média", "standard"), ("acabamento standard", "standard"), ("gama premium", "premium"), ("", "standard")]


@M("treino", "estimar_custo")
def es1(r):
    (tx, tp), s, rg, (ac, av) = r.choice(TIPOS), r.choice([70, 85, 90, 110, 120, 140, 150, 180, 200, 250]), r.choice(REGIOES), r.choice(ACAB)
    return "Estima o custo de uma %s de %d m² em %s %s" % (tx, s, rg, ac), {"tipo_projecto": {"eq": tp}, "surface_m2": {"num": s}, "regiao_pt": {"contains": deaccent(rg).lower()}}, "pt"
@M("treino", "estimar_custo")
def es2(r):
    s, rg = r.choice([90, 120, 160, 200]), r.choice(REGIOES)
    return "Quanto custa construir uma casa de %d m² em %s?" % (s, rg), {"tipo_projecto": {"eq": "maison_neuve"}, "surface_m2": {"num": s}}, "pt"
@M("teste", "estimar_custo")
def es3(r):
    s, rg = r.choice([60, 75, 95, 130]), r.choice(REGIOES)
    return "Qual o custo de remodelar %d m2 em %s?" % (s, rg), {"tipo_projecto": {"eq": "renovation"}, "surface_m2": {"num": s}}, "pt"
@M("teste", "estimar_custo")
def es4(r):
    s, rg = r.choice([100, 150, 220]), r.choice(REGIOES)
    return "Preciso de uma estimativa para reabilitar %d m² em %s" % (s, rg), {"tipo_projecto": {"eq": "reabilitacao"}, "surface_m2": {"num": s}}, "pt"
@M("treino", "estimar_custo:falta")
def esf1(r): return "Quanto custa remodelar um apartamento?", {"campo": {"eq": "surface_m2"}}, "pt"
@M("teste", "estimar_custo:falta")
def esf2(r): return "Quanto fica reabilitar uma moradia antiga em %s?" % r.choice(REGIOES), {"campo": {"eq": "surface_m2"}}, "pt"


@M("treino", "obter_preco_material")
def pr1(r): m = r.choice(MATERIAIS); return "Qual o preço do %s?" % m, {"material": {"contains": deaccent(m.split()[0]).lower()}}, "pt"
@M("treino", "obter_preco_material")
def pr2(r): m, rg = r.choice(MATERIAIS), r.choice(REGIOES); return "Quanto custa o %s em %s?" % (m, rg), {"material": {"contains": deaccent(m.split()[0]).lower()}}, "pt"
@M("treino", "obter_preco_material")
def pr3(r): return "What's the price of cement in %s?" % r.choice(["Lisbon", "Porto", "Faro"]), {"material": {"any": ["cimento", "cement"]}}, "en"
@M("teste", "obter_preco_material")
def pr4(r): m = r.choice(MATERIAIS); return "Preço por unidade de %s, se faz favor" % m, {"material": {"contains": deaccent(m.split()[0]).lower()}}, "pt"
@M("teste", "obter_preco_material")
def pr5(r): m = r.choice(MATERIAIS); return "Não quero orçamento, só o preço do %s" % m, {"material": {"contains": deaccent(m.split()[0]).lower()}}, "pt"
@M("teste", "obter_preco_material")
def pr6(r): return "Precio del ladrillo en %s" % r.choice(["Lisboa", "Braga", "Faro"]), {"material": {"any": ["tijolo", "ladrillo"]}}, "es"


@M("treino", "pesquisar_norma")
def no1(r): t, k = r.choice(NORMAS); return "Qual o decreto-lei atual sobre %s?" % t, {"termo": {"contains": k}}, "pt"
@M("treino", "pesquisar_norma")
def no2(r): t, k = r.choice(NORMAS); return "Procura normas sobre %s" % t, {"termo": {"contains": k}}, "pt"
@M("teste", "pesquisar_norma")
def no3(r): t, k = r.choice(NORMAS); return "Que diz o RGEU sobre %s?" % t, {"tipo": {"eq": "RGEU"}}, "pt"
@M("teste", "pesquisar_norma")
def no4(r): t, k = r.choice(NORMAS); return "Pesquisa a legislação em vigor sobre %s" % t, {"termo": {"contains": k}}, "pt"


@M("treino", "pesquisar_biblioteca")
def bi1(r): t, k = r.choice(BIBLIO); return "Procura na biblioteca soluções de %s" % t, {"query": {"contains": k}}, "pt"
@M("teste", "pesquisar_biblioteca")
def bi2(r): t, k = r.choice(BIBLIO); return "Há fichas técnicas de %s?" % t, {}, "pt"


def esc(r):
    h = r.choice([2.6, 2.7, 2.75, 2.8, 2.88, 2.95, 3.0, 3.06, 3.1, 3.2]); e = r.choice([3.4, 3.8, 4.0, 4.2, 4.5, 5.0, 5.5]); l = r.choice([0.9, 1.0, 1.1, 1.2])
    return h, e, l


def eargs(h, e): return {"altura_total_m": {"num": h}, "espaco_horizontal_m": {"num": e}}


@M("treino", "calcular_escada")
def ec1(r): h, e, l = esc(r); return "Calcula uma escada para vencer %s m com %s m de espaço e %s m de largura" % (pt_num(h), pt_num(e), pt_num(l)), eargs(h, e), "pt"
@M("treino", "calcular_escada")
def ec2(r): h, e, l = esc(r); return "Dimensiona uma escada: desnível de %s m, espaço disponível %s m" % (pt_num(h), pt_num(e)), eargs(h, e), "pt"
@M("treino", "calcular_escada")
def ec3(r): h, e, l = esc(r); return "Escada com %s m de altura e %s m de comprimento" % (pt_num(h), pt_num(e)), eargs(h, e), "pt"
@M("teste", "calcular_escada")
def ec4(r): h, e, l = esc(r); return "Escada: sobe %s m, tenho %s m livres" % (pt_num(h), pt_num(e)), eargs(h, e), "pt"
@M("teste", "calcular_escada")
def ec5(r): h, e, l = esc(r); return "Preciso de uma escada com pé-direito de %s m e vão de %s m" % (pt_num(h), pt_num(e)), eargs(h, e), "pt"
@M("teste", "calcular_escada")
def ec6(r): h, e, l = esc(r); return "Calcula escada: espaço %s m, desnível %s m" % (pt_num(e), pt_num(h)), eargs(h, e), "pt"
@M("treino", "calcular_escada:falta")
def ecf1(r): return "Preciso de uma escada para o primeiro andar", {"campo": {"eq": "altura_total_m"}}, "pt"
@M("teste", "calcular_escada:falta")
def ecf2(r): return "Quero uma escada em L para subir %s m" % pt_num(r.choice([2.8, 3.0, 3.2])), {"campo": {"eq": "espaco_horizontal_m"}}, "pt"


def conv(r, modelos):
    t = r.choice(modelos).format(c=r.choice(["C25/30", "C20/25", "C30/37"]), s=r.choice([90, 120, 150]), a=r.choice([3, 4, 4.5]), b=r.choice([5, 6]))
    return t, {}, "pt"


TREINO_CONV, TESTE_CONV = CONVERSA[::2], CONVERSA[1::2]   # metade das perguntas de conversa só aparece no teste


@M("treino", "conversa")
def cv1(r): return conv(r, TREINO_CONV)
@M("teste", "conversa")
def cv2(r): return conv(r, TESTE_CONV)


def tool_of(intent):
    return "pedir_precisao" if intent.endswith(":falta") else intent


def gerar(conjunto, n, seed):
    r = random.Random(seed); mods = [m for m in MODELOS if m[0] == conjunto]; out = []
    by_int = {}
    for m in mods: by_int.setdefault(m[1], []).append(m)
    ints = sorted(by_int)
    for i in range(n):
        intent = ints[i % len(ints)]; _, _, nome, f = r.choice(by_int[intent])
        texto, args, lingua = f(r); texto = ruido(texto, r, lingua)
        out.append({"id": "%s-%05d" % (conjunto[:2], i), "turnos": [texto], "esperado": {"tool": tool_of(intent), "args": args},
                    "intencao": intent.split(":")[0], "modelo": nome, "lingua": lingua})
    return out


if __name__ == "__main__":
    n = int(sys.argv[1]) if len(sys.argv) > 1 else 3000
    for nome, conj, seed, k in (("treino", "treino", 1, n), ("validacao", "treino", 2, n // 3), ("teste", "teste", 3, n // 2)):
        rows = gerar(conj, k, seed)
        with open(HERE / ("%s.jsonl" % nome), "w", encoding="utf-8") as fh:
            for row in rows: fh.write(json.dumps(row, ensure_ascii=False) + "\n")
        print(nome, len(rows), "frases de", len({x["modelo"] for x in rows}), "modelos")
