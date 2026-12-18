"""Exame congelado de construção PT/FR (fase 0). Perguntas geradas por regra, com a resposta certa CALCULADA (sem juiz IA).
5 tipos: calculo · texto_curto · json · documento_longo · planta_tabela; metade em português, metade em francês.
Uso: gerar_exame.py <semente> <n_por_tipo> <saida.jsonl> [excluir...]
v4: por omissão gera o nível 3 (TIPOS_V4); TIPOS_V3 e TIPOS ficam para comparação histórica; as fáceis da v2 ficam em TIPOS só para comparação histórica
  - conjunto de desenvolvimento: semente pública (no repositório), pode ser visto e usado para afinar;
  - conjunto reservado: semente aleatória que só existe cifrada no servidor; nunca entra no git, no treino nem no router.
Cada linha: {id, tipo, lingua, pergunta, resposta: {kind, valor, tol?, campos?}}."""
import json, math, random, sys

P = lambda lingua, pt, fr: pt if lingua == "pt" else fr


def r2(x): return round(x + 0.0, 4)      # chave com 4 casas: a tolerância de 1 % é aplicada sobre o valor exato


# ---------------------------------------------------------------- 1. cálculo (número, tolerância 1 %)
def calc(rng, L):
    k = rng.randrange(12)
    if k == 0:
        w, Lv = rng.choice([6, 8, 10, 12, 15, 18, 20, 25]), rng.choice([3.0, 3.5, 4.0, 4.5, 5.0, 5.5, 6.0, 7.0])
        q = P(L, f"Viga simplesmente apoiada com vão de {Lv} m e carga uniformemente distribuída de {w} kN/m. Qual o momento fletor máximo, em kN·m?",
              f"Poutre sur deux appuis simples, portée {Lv} m, charge uniformément répartie {w} kN/m. Quel est le moment fléchissant maximal, en kN·m ?")
        return q, w * Lv ** 2 / 8
    if k == 1:
        w, Lv = rng.choice([5, 8, 12, 16, 22, 30]), rng.choice([3.2, 4.0, 4.8, 5.6, 6.4])
        q = P(L, f"Viga simplesmente apoiada, vão {Lv} m, carga distribuída {w} kN/m. Qual o esforço transverso máximo (reação de apoio), em kN?",
              f"Poutre isostatique, portée {Lv} m, charge répartie {w} kN/m. Quel est l'effort tranchant maximal (réaction d'appui), en kN ?")
        return q, w * Lv / 2
    if k == 2:
        Pk, Lv = rng.choice([10, 15, 20, 25, 40, 50]), rng.choice([2.5, 3.0, 4.0, 5.0, 6.0])
        q = P(L, f"Viga simplesmente apoiada de {Lv} m com uma carga pontual de {Pk} kN a meio vão. Momento máximo em kN·m?",
              f"Poutre sur appuis simples de {Lv} m avec une charge ponctuelle de {Pk} kN à mi-portée. Moment maximal en kN·m ?")
        return q, Pk * Lv / 4
    if k == 3:
        w, Lv = rng.choice([4, 6, 8, 10, 12]), rng.choice([1.2, 1.5, 1.8, 2.0, 2.5])
        q = P(L, f"Consola (viga em balanço) com {Lv} m e carga distribuída de {w} kN/m. Momento no encastramento, em kN·m?",
              f"Console de {Lv} m soumise à une charge répartie de {w} kN/m. Moment à l'encastrement, en kN·m ?")
        return q, w * Lv ** 2 / 2
    if k == 4:
        G, Q, Lv = rng.choice([5, 6, 7.5, 8, 10]), rng.choice([2, 3, 4, 5]), rng.choice([4.0, 5.0, 6.0])
        q = P(L, f"Viga simplesmente apoiada de {Lv} m. Ações características: permanente G = {G} kN/m, sobrecarga Q = {Q} kN/m. "
                 f"Com a combinação fundamental ELU (1,35 G + 1,5 Q), qual o momento máximo de cálculo, em kN·m?",
              f"Poutre isostatique de {Lv} m. Charges caractéristiques : permanente G = {G} kN/m, exploitation Q = {Q} kN/m. "
              f"Avec la combinaison ELU fondamentale (1,35 G + 1,5 Q), quel est le moment maximal de calcul, en kN·m ?")
        return q, (1.35 * G + 1.5 * Q) * Lv ** 2 / 8
    if k == 5:
        a, b, e = rng.choice([6, 8, 10, 12]), rng.choice([4, 5, 6, 7.5]), rng.choice([0.15, 0.18, 0.20, 0.22, 0.25])
        q = P(L, f"Laje de betão retangular de {a} m × {b} m com {int(e * 100)} cm de espessura. Volume de betão em m³?",
              f"Dalle béton rectangulaire de {a} m × {b} m, épaisseur {int(e * 100)} cm. Volume de béton en m³ ?")
        return q, a * b * e
    if k == 6:
        n, d, Lb = rng.choice([4, 6, 8, 10, 12]), rng.choice([8, 10, 12, 16, 20, 25]), rng.choice([3.0, 4.5, 6.0, 12.0])
        q = P(L, f"Quantos kg pesam {n} varões de aço de diâmetro {d} mm e {Lb} m de comprimento cada? Massa volúmica do aço 7850 kg/m³.",
              f"Quelle est la masse, en kg, de {n} barres d'acier de diamètre {d} mm et de {Lb} m chacune ? Masse volumique de l'acier 7850 kg/m³.")
        return q, n * Lb * math.pi * (d / 1000) ** 2 / 4 * 7850
    if k == 7:
        camadas = rng.sample([("reboco", "enduit", 0.02, 1.3), ("tijolo", "brique", 0.20, 0.45), ("XPS", "XPS", 0.06, 0.035),
                              ("lã mineral", "laine minérale", 0.08, 0.037), ("betão", "béton", 0.15, 2.0), ("gesso cartonado", "plaque de plâtre", 0.013, 0.25)], 3)
        R = 0.13 + 0.04 + sum(e / l for _, _, e, l in camadas)
        desc = "; ".join(f"{c[0] if L == 'pt' else c[1]} {c[2] * 100:g} cm (λ = {c[3]} W/m·K)" for c in camadas)
        q = P(L, f"Parede com as camadas: {desc}. Rsi = 0,13 e Rse = 0,04 m²·K/W. Qual o coeficiente U, em W/m²·K?",
              f"Paroi composée de : {desc}. Rsi = 0,13 et Rse = 0,04 m²·K/W. Quel est le coefficient U, en W/m²·K ?")
        return q, 1 / R
    if k == 8:
        h, c = rng.choice([1.2, 1.5, 1.8, 2.0, 2.4]), rng.choice([4.0, 5.0, 6.0, 8.0])
        q = P(L, f"Uma cobertura sobe {h} m numa projeção horizontal de {c} m. Qual a inclinação em percentagem?",
              f"Une toiture s'élève de {h} m sur une projection horizontale de {c} m. Quelle est la pente en pourcentage ?")
        return q, h / c * 100
    if k == 9:
        a, b, hp, dem = rng.choice([4, 5, 6]), rng.choice([3, 3.5, 4]), rng.choice([2.5, 2.7, 2.8]), rng.choice([2, 3])
        rend = rng.choice([8, 10, 12])
        area = 2 * (a + b) * hp
        q = P(L, f"Pintar as quatro paredes de um quarto de {a} m × {b} m com pé-direito {hp} m (sem descontar vãos), {dem} demãos, "
                 f"rendimento da tinta {rend} m²/L. Quantos litros são precisos?",
              f"Peindre les quatre murs d'une pièce de {a} m × {b} m, hauteur sous plafond {hp} m (sans déduire les ouvertures), {dem} couches, "
              f"rendement de la peinture {rend} m²/L. Combien de litres faut-il ?")
        return q, area * dem / rend
    if k == 10:
        V, f = rng.choice([40, 60, 85, 120, 150]), rng.choice([0.20, 0.25, 0.30])
        q = P(L, f"Uma escavação tem {V} m³ de terreno em perfil. Com um coeficiente de empolamento de {int(f * 100)} %, quantos m³ há a transportar?",
              f"Un terrassement représente {V} m³ en place. Avec un coefficient de foisonnement de {int(f * 100)} %, combien de m³ faut-il évacuer ?")
        return q, V * (1 + f)
    qtd, pu, iva = rng.choice([35, 48, 72, 120]), rng.choice([12.5, 18.0, 23.4, 31.75]), (23 if L == "pt" else 20)
    q = P(L, f"Orçamento: {qtd} m² de pavimento a {pu} €/m² (sem IVA). Qual o total com IVA a {iva} %, em €?",
          f"Devis : {qtd} m² de revêtement de sol à {pu} €/m² HT. Quel est le total TTC avec une TVA de {iva} %, en € ?")
    return q, qtd * pu * (1 + iva / 100)


# ---------------------------------------------------------------- 2. texto curto (escolha múltipla ou valor lido do texto)
FACTOS = [  # factos estáveis (Eurocódigos e taxas normais); a opção certa é a primeira
    ("Qual o valor característico da resistência à compressão (fck, cilindro) do betão C25/30, em MPa?",
     "Quelle est la résistance caractéristique à la compression (fck, cylindre) du béton C25/30, en MPa ?", ["25", "30", "20", "37"]),
    ("Qual o valor característico da tensão de cedência (fyk) do aço A500, em MPa?",
     "Quelle est la limite d'élasticité caractéristique (fyk) de l'acier B500 / A500, en MPa ?", ["500", "400", "435", "550"]),
    ("No Eurocódigo 0, qual o coeficiente parcial γG das ações permanentes desfavoráveis (combinação fundamental, STR)?",
     "Dans l'Eurocode 0, quel est le coefficient partiel γG des actions permanentes défavorables (combinaison fondamentale, STR) ?", ["1,35", "1,50", "1,15", "1,00"]),
    ("No Eurocódigo 0, qual o coeficiente parcial γQ das ações variáveis desfavoráveis (STR)?",
     "Dans l'Eurocode 0, quel est le coefficient partiel γQ des actions variables défavorables (STR) ?", ["1,50", "1,35", "1,15", "1,30"]),
    ("No Eurocódigo 2, qual o coeficiente parcial do betão γc em situações persistentes?",
     "Dans l'Eurocode 2, quel est le coefficient partiel du béton γc en situation durable ?", ["1,5", "1,15", "1,35", "1,0"]),
    ("No Eurocódigo 2, qual o coeficiente parcial do aço para betão armado γs em situações persistentes?",
     "Dans l'Eurocode 2, quel est le coefficient partiel de l'acier de béton armé γs en situation durable ?", ["1,15", "1,5", "1,35", "1,0"]),
    ("Qual o peso volúmico usual do betão armado considerado no cálculo, em kN/m³?",
     "Quel poids volumique est usuellement retenu pour le béton armé dans les calculs, en kN/m³ ?", ["25", "18", "24", "78,5"]),
    ("Qual a taxa normal de IVA em Portugal continental, em %?", "Quel est le taux normal de TVA en France métropolitaine, en % ?", ["23", "21", "13", "6"]),
    ("Quantos N/mm² são 1 MPa?", "À combien de N/mm² correspond 1 MPa ?", ["1", "10", "1000", "0,1"]),
    ("No Eurocódigo 0, qual o coeficiente ψ0 das sobrecargas em edifícios de habitação (categoria A)?",
     "Dans l'Eurocode 0, quel est le coefficient ψ0 des charges d'exploitation des bâtiments d'habitation (catégorie A) ?", ["0,7", "0,5", "0,3", "1,0"]),
]
FACTOS_FR_IVA = ["20", "10", "5,5", "23"]


def texto_curto(rng, L):
    if rng.random() < 0.25:
        i = rng.randrange(len(FACTOS)); pt, fr, ops = FACTOS[i]
        if "IVA" in pt and L == "fr": ops = FACTOS_FR_IVA
        certa = ops[0]; ops = ops[:]; rng.shuffle(ops); letras = "ABCD"
        q = (pt if L == "pt" else fr) + "\n" + "\n".join(f"{letras[j]}) {o}" for j, o in enumerate(ops)) + P(L, "\nResponde com a letra.", "\nRéponds avec la lettre.")
        return q, {"kind": "letra", "valor": letras[ops.index(certa)]}
    # valor escondido num pequeno texto, com uma conversão de unidades
    esp, alt, comp = rng.choice([25, 30, 35, 40]), rng.choice([2.6, 2.8, 3.0]), rng.choice([8, 10, 12, 15])
    k = rng.randrange(3)
    txt = P(L, f"Memória descritiva: as paredes exteriores têm {esp} cm de espessura, o pé-direito é de {alt} m e a fachada principal mede {comp} m.",
            f"Notice descriptive : les murs extérieurs ont une épaisseur de {esp} cm, la hauteur sous plafond est de {alt} m et la façade principale mesure {comp} m.")
    if k == 0: return txt + P(L, " Qual a espessura das paredes exteriores em milímetros?", " Quelle est l'épaisseur des murs extérieurs en millimètres ?"), {"kind": "numero", "valor": esp * 10, "tol": 0.001}
    if k == 1: return txt + P(L, " Qual a área bruta da fachada principal até ao teto do piso, em m²?", " Quelle est la surface brute de la façade principale jusqu'au plafond, en m² ?"), {"kind": "numero", "valor": r2(alt * comp), "tol": 0.01}
    return txt + P(L, " Qual o volume de alvenaria dessa fachada (sem vãos), em m³?", " Quel est le volume de maçonnerie de cette façade (sans ouvertures), en m³ ?"), {"kind": "numero", "valor": r2(esp / 100 * alt * comp), "tol": 0.01}


# ---------------------------------------------------------------- 3. JSON (campos verificados um a um)
def json_q(rng, L):
    itens = [("betão C25/30", "béton C25/30", "m3", (80, 130)), ("aço A500", "acier B500", "kg", (0.9, 1.6)), ("tijolo 30x20x15", "brique 30x20x15", "un", (0.3, 0.7)),
             ("cofragem", "coffrage", "m2", (14, 28)), ("pintura", "peinture", "m2", (6, 14)), ("telha cerâmica", "tuile céramique", "m2", (18, 35))]
    nome_pt, nome_fr, un, (a, b) = rng.choice(itens)
    qtd = rng.choice([12, 18.5, 24, 36, 150, 420, 1200]); pu = round(rng.uniform(a, b), 2); art = f"{rng.randint(1, 9)}.{rng.randint(1, 20)}"
    frase = P(L, f"No artigo {art} do mapa de quantidades prevê-se {qtd} {un} de {nome_pt} ao preço unitário de {pu} €.",
              f"À l'article {art} du devis quantitatif, on prévoit {qtd} {un} de {nome_fr} au prix unitaire de {pu} €.")
    q = frase + P(L, ' Devolve só um objeto JSON com as chaves "numero_artigo" (texto: só o número do artigo, por exemplo "3.12"), "quantidade" (número), "unidade" (texto, tal como escrita), "preco_unitario" (número) e "total" (número, sem IVA).',
                  " Renvoie uniquement un objet JSON avec les clés \"numero_artigo\" (texte : seulement le numéro de l'article, par exemple \"3.12\"), \"quantidade\" (nombre), \"unidade\" (texte, telle qu'écrite), \"preco_unitario\" (nombre) et \"total\" (nombre, HT).")
    return q, {"kind": "json", "campos": {"numero_artigo": art, "quantidade": qtd, "unidade": un, "preco_unitario": pu, "total": r2(qtd * pu)}, "tol": 0.01}


# ---------------------------------------------------------------- 4. documento longo (agulha e remissões num caderno de encargos)
def doc_longo(rng, L):
    n = rng.randint(28, 40); arts = {}
    classes = ["C20/25", "C25/30", "C30/37", "C35/45"]; recob = [25, 30, 35, 40, 45]
    sapatas, pilares = rng.choice(classes), rng.choice(classes); rec = rng.choice(recob); reboco = rng.choice([15, 20, 25])
    filler_pt = ["Os trabalhos serão executados de acordo com as boas regras da arte e com as indicações da fiscalização.", "O empreiteiro deve apresentar amostras dos materiais antes da aplicação.",
                 "Todas as superfícies devem ser limpas antes do revestimento.", "Os materiais rejeitados serão removidos do estaleiro no prazo de 48 horas.", "A medição faz-se pelas dimensões reais executadas."]
    filler_fr = ["Les travaux seront exécutés selon les règles de l'art et les indications de la maîtrise d'œuvre.", "L'entrepreneur doit présenter des échantillons des matériaux avant mise en œuvre.",
                 "Toutes les surfaces doivent être nettoyées avant revêtement.", "Les matériaux refusés seront évacués du chantier sous 48 heures.", "Le métré se fait sur les dimensions réellement exécutées."]
    fill = filler_pt if L == "pt" else filler_fr
    pos = rng.sample(range(2, n + 1), 5)
    p_sap, p_pil, p_reb = pos[0], pos[1], pos[2]
    p_ref, p_rec = sorted(pos[3:5])          # a remissão vem sempre antes do artigo para onde remete
    a_ref = p_rec
    especiais = {p_sap: P(L, f"O betão das sapatas é da classe {sapatas}.", f"Le béton des semelles est de classe {sapatas}."),
                 p_pil: P(L, f"O betão dos pilares e vigas é da classe {pilares}.", f"Le béton des poteaux et poutres est de classe {pilares}."),
                 p_ref: P(L, f"Quanto ao recobrimento das armaduras, aplica-se o artigo {a_ref}.", f"Pour l'enrobage des armatures, se reporter à l'article {a_ref}."),
                 p_rec: P(L, f"O recobrimento nominal das armaduras é de {rec} mm em todos os elementos.", f"L'enrobage nominal des armatures est de {rec} mm pour tous les éléments."),
                 p_reb: P(L, f"O reboco exterior tem {reboco} mm de espessura.", f"L'enduit extérieur a une épaisseur de {reboco} mm.")}
    livres = [i for i in range(2, n + 1) if i not in especiais]
    for i in range(1, n + 1):
        base = " ".join(rng.sample(fill, 3))
        arts[i] = (especiais[i] + " " + base) if i in especiais else base
    # distrator: outra classe de betão para muros de vedação
    arts[rng.choice(livres)] += P(L, f" Nos muros de vedação usa-se betão {rng.choice(classes)}.", f" Pour les murets de clôture, on utilise un béton {rng.choice(classes)}.")
    doc = "\n".join(P(L, f"Artigo {i}. ", f"Article {i}. ") + t for i, t in arts.items())
    k = rng.randrange(3)
    if k == 0: return doc + "\n\n" + P(L, "Qual a classe de betão das sapatas?", "Quelle est la classe de béton des semelles ?"), {"kind": "texto", "valor": sapatas}
    if k == 1: return doc + "\n\n" + P(L, "Qual o recobrimento nominal das armaduras, em mm? (atenção às remissões)", "Quel est l'enrobage nominal des armatures, en mm ? (attention aux renvois)"), {"kind": "numero", "valor": rec, "tol": 0.001}
    return doc + "\n\n" + P(L, "Qual a classe de betão dos pilares?", "Quelle est la classe de béton des poteaux ?"), {"kind": "texto", "valor": pilares}


# ---------------------------------------------------------------- 5. planta e tabela
def planta(rng, L):
    nomes = P(L, ["Sala", "Cozinha", "Quarto 1", "Quarto 2", "Quarto 3", "WC", "Hall", "Escritório", "Despensa"],
              ["Séjour", "Cuisine", "Chambre 1", "Chambre 2", "Chambre 3", "SDB", "Entrée", "Bureau", "Cellier"])
    sel = rng.sample(nomes, rng.randint(5, 8)); pav = P(L, ["cerâmico", "flutuante", "vinílico"], ["carrelage", "parquet flottant", "vinyle"])
    linhas = [(n, round(rng.uniform(2.0, 6.5), 2), round(rng.uniform(1.6, 5.0), 2), rng.choice(pav)) for n in sel]
    tab = P(L, "| Compartimento | Comprimento (m) | Largura (m) | Pavimento |\n|---|---|---|---|\n", "| Pièce | Longueur (m) | Largeur (m) | Revêtement |\n|---|---|---|---|\n")
    tab += "\n".join(f"| {n} | {a} | {b} | {p} |" for n, a, b, p in linhas)
    k = rng.randrange(3)
    if k == 0:
        return tab + "\n\n" + P(L, "Qual a área útil total destes compartimentos, em m²?", "Quelle est la surface utile totale de ces pièces, en m² ?"), {"kind": "numero", "valor": r2(sum(a * b for _, a, b, _ in linhas)), "tol": 0.01}
    if k == 1:
        p = rng.choice([l[3] for l in linhas])
        return tab + "\n\n" + P(L, f"Qual a área total com pavimento {p}, em m²?", f"Quelle est la surface totale en {p}, en m² ?"), {"kind": "numero", "valor": r2(sum(a * b for _, a, b, pp in linhas if pp == p)), "tol": 0.01}
    maior = max(linhas, key=lambda l: l[1] * l[2])[0]
    return tab + "\n\n" + P(L, "Qual o compartimento com maior área? Responde só com o nome.", "Quelle pièce a la plus grande surface ? Réponds seulement avec son nom."), {"kind": "texto", "valor": maior}


TIPOS = {"calculo": calc, "texto_curto": texto_curto, "json": json_q, "documento_longo": doc_longo, "planta_tabela": planta}


# ================================================================ v3: perguntas difíceis (vários passos, distratores, remissões, correções)
# Motivo: na v2 os modelos de referência ficaram perto de 100 % (efeito de teto) e a regra «+10 pontos sobre o 30B» ficava impossível.

def _ceil(x): return int(math.ceil(round(x, 9)))


def calc_d(rng, L):
    k = rng.randrange(12)
    if k == 0:   # ELU com duas ações variáveis: escolher a ação de base
        G, Q, S, Lv = rng.choice([4, 5, 6.5, 8]), rng.choice([2, 3, 4]), rng.choice([1.0, 1.5, 2.0, 3.0, 4.0]), rng.choice([4.0, 5.0, 6.0])
        c1 = 1.35 * G + 1.5 * Q + 1.5 * 0.5 * S; c2 = 1.35 * G + 1.5 * S + 1.5 * 0.7 * Q
        q = P(L, f"Viga simplesmente apoiada de {Lv} m de uma cobertura acessível. Ações características distribuídas: permanente G = {G} kN/m, sobrecarga Q = {Q} kN/m (ψ0 = 0,7), neve S = {S} kN/m (ψ0 = 0,5). "
                 f"Considera as duas combinações fundamentais ELU (γG = 1,35, γQ = 1,5), cada uma com uma ação variável de base. Qual o maior momento de cálculo a meio vão, em kN·m?",
              f"Poutre sur appuis simples de {Lv} m d'une toiture accessible. Charges caractéristiques réparties : permanente G = {G} kN/m, exploitation Q = {Q} kN/m (ψ0 = 0,7), neige S = {S} kN/m (ψ0 = 0,5). "
              f"Considère les deux combinaisons ELU fondamentales (γG = 1,35, γQ = 1,5), chacune avec une action variable dominante. Quel est le plus grand moment de calcul à mi-portée, en kN·m ?")
        return q, max(c1, c2) * Lv ** 2 / 8
    if k == 1:   # viga contínua de dois vãos iguais
        w, Lv = rng.choice([8, 10, 12, 15, 20]), rng.choice([4.0, 4.5, 5.0, 6.0])
        if rng.random() < 0.5:
            q = P(L, f"Viga contínua de dois vãos iguais de {Lv} m, apoios simples, carga uniforme {w} kN/m em toda a viga. Qual a reação no apoio central, em kN?",
                  f"Poutre continue à deux travées égales de {Lv} m sur appuis simples, charge uniforme {w} kN/m sur toute la longueur. Quelle est la réaction sur l'appui central, en kN ?")
            return q, 1.25 * w * Lv
        q = P(L, f"Viga contínua de dois vãos iguais de {Lv} m, apoios simples, carga uniforme {w} kN/m em toda a viga. Qual o valor absoluto do momento no apoio central, em kN·m?",
              f"Poutre continue à deux travées égales de {Lv} m sur appuis simples, charge uniforme {w} kN/m. Quelle est la valeur absolue du moment sur l'appui central, en kN·m ?")
        return q, w * Lv ** 2 / 8
    if k == 2:   # carga distribuída + carga pontual fora do meio vão: momento máximo
        w, Pk, Lv = rng.choice([4, 6, 8, 10]), rng.choice([20, 30, 40, 60]), rng.choice([5.0, 6.0, 7.0, 8.0])
        a = round(rng.choice([0.25, 0.3, 0.35, 0.4]) * Lv, 2)
        RA = w * Lv / 2 + Pk * (Lv - a) / Lv
        M = lambda x: RA * x - w * x * x / 2 - (Pk * (x - a) if x > a else 0)
        cand = [a] + [x for x in (RA / w, (RA - Pk) / w) if 0 < x < Lv]
        q = P(L, f"Viga simplesmente apoiada de {Lv} m com carga uniforme {w} kN/m e uma carga pontual de {Pk} kN a {a} m do apoio esquerdo. Qual o momento fletor máximo, em kN·m?",
              f"Poutre sur appuis simples de {Lv} m, charge uniforme {w} kN/m et charge ponctuelle {Pk} kN à {a} m de l'appui gauche. Quel est le moment fléchissant maximal, en kN·m ?")
        return q, max(M(x) for x in cand)
    if k == 3:   # flecha elástica
        w, Lv, b, h, E = rng.choice([5, 8, 10, 12]), rng.choice([4.0, 5.0, 6.0]), rng.choice([20, 25, 30]), rng.choice([40, 45, 50, 60]), rng.choice([30, 31, 33])
        I = (b / 100) * (h / 100) ** 3 / 12
        q = P(L, f"Viga de betão simplesmente apoiada, vão {Lv} m, secção retangular {b} × {h} cm (b × h), E = {E} GPa, carga uniforme de serviço {w} kN/m. Flecha elástica a meio vão, em mm (sem fluência nem fissuração)?",
              f"Poutre béton sur appuis simples, portée {Lv} m, section rectangulaire {b} × {h} cm (b × h), E = {E} GPa, charge uniforme de service {w} kN/m. Flèche élastique à mi-portée, en mm (sans fluage ni fissuration) ?")
        return q, 5 * w * 1e3 * Lv ** 4 / (384 * E * 1e9 * I) * 1000
    if k == 4:   # armadura necessária -> número de varões
        M, d, phi = rng.choice([60, 85, 110, 140, 180, 220]), rng.choice([35, 40, 45, 55]), rng.choice([12, 16, 20, 25])
        As = M * 1e6 / (0.9 * d * 10 * 500 / 1.15) / 100       # cm²
        q = P(L, f"Uma secção de betão armado tem MEd = {M} kN·m e altura útil d = {d} cm. Aço A500 (γs = 1,15), braço do binário z = 0,9 d. Quantos varões Ø{phi} são precisos, no mínimo? (número inteiro)",
              f"Une section en béton armé a MEd = {M} kN·m et une hauteur utile d = {d} cm. Acier B500 (γs = 1,15), bras de levier z = 0,9 d. Combien de barres HA{phi} faut-il au minimum ? (nombre entier)")
        return q, {"kind": "numero", "valor": _ceil(As / (math.pi * (phi / 10) ** 2 / 4)), "tol": 0.001}
    if k == 5:   # tijolos com vãos descontados e quebras
        C, H, nj, lj, hj, lp, hp, upm, qb = rng.choice([8, 10, 12, 14]), rng.choice([2.6, 2.8, 3.0]), rng.choice([2, 3, 4]), rng.choice([1.2, 1.5]), rng.choice([1.1, 1.2]), 0.9, 2.1, rng.choice([12.5, 16, 25]), rng.choice([3, 5, 8])
        A = C * H - nj * lj * hj - lp * hp
        q = P(L, f"Parede de alvenaria com {C} m de comprimento e {H} m de altura, com {nj} janelas de {lj} × {hj} m e uma porta de {lp} × {hp} m. Consumo de {upm} tijolos/m² e {qb} % de quebras. Quantos tijolos encomendar (inteiro, arredondado para cima)?",
              f"Mur en maçonnerie de {C} m de long et {H} m de haut, avec {nj} fenêtres de {lj} × {hj} m et une porte de {lp} × {hp} m. Consommation de {upm} briques/m² et {qb} % de casse. Combien de briques commander (entier, arrondi au supérieur) ?")
        return q, {"kind": "numero", "valor": _ceil(A * upm * (1 + qb / 100)), "tol": 0.001}
    if k == 6:   # escada: Blondel
        Hc = rng.choice([270, 280, 288, 295, 300, 306, 315])
        n = _ceil(Hc / 18); h = Hc / n; g = 63 - 2 * h
        q = P(L, f"Escada entre pisos com desnível de {Hc} cm. Espelho máximo 18 cm (o menor número de degraus possível, todos iguais) e cobertor pela regra 2e + c = 63 cm. Qual o desenvolvimento horizontal total do lanço (número de cobertores = degraus − 1), em cm?",
              f"Escalier d'une hauteur d'étage de {Hc} cm. Hauteur de marche maximale 18 cm (le moins de marches possible, toutes égales) et giron selon 2h + g = 63 cm. Quel est l'encombrement horizontal total (nombre de girons = marches − 1), en cm ?")
        return q, (n - 1) * g
    if k == 7:   # perdas térmicas
        camadas = rng.sample([("reboco", "enduit", 0.02, 1.3), ("tijolo", "brique", 0.20, 0.45), ("XPS", "XPS", 0.06, 0.035), ("lã mineral", "laine minérale", 0.08, 0.037), ("betão", "béton", 0.15, 2.0)], 3)
        Up = 1 / (0.13 + 0.04 + sum(e / l for _, _, e, l in camadas)); C, H, Aj, Uj, dT = rng.choice([8, 10, 12]), rng.choice([2.7, 3.0]), rng.choice([3.6, 4.8, 6.0]), rng.choice([1.4, 1.9, 2.6]), rng.choice([15, 18, 20])
        desc = "; ".join(f"{c[0] if L == 'pt' else c[1]} {c[2] * 100:g} cm (λ = {c[3]})" for c in camadas)
        q = P(L, f"Fachada de {C} × {H} m com {Aj} m² de envidraçado (Uw = {Uj} W/m²·K). Parede opaca: {desc}; Rsi = 0,13 e Rse = 0,04 m²·K/W. Diferença de temperatura {dT} °C. Perda total por transmissão da fachada, em W (sem pontes térmicas)?",
              f"Façade de {C} × {H} m avec {Aj} m² de vitrage (Uw = {Uj} W/m²·K). Paroi opaque : {desc} ; Rsi = 0,13 et Rse = 0,04 m²·K/W. Écart de température {dT} °C. Déperdition totale par transmission de la façade, en W (sans ponts thermiques) ?")
        return q, ((C * H - Aj) * Up + Aj * Uj) * dT
    if k == 8:   # vala trapezoidal, empolamento, camiões
        b, h, m, Lt, f, cap = rng.choice([0.6, 0.8, 1.0]), rng.choice([1.2, 1.5, 2.0]), rng.choice([0.5, 1.0]), rng.choice([25, 40, 60, 80]), rng.choice([20, 25, 30]), rng.choice([8, 10, 12])
        V = (b + b + 2 * m * h) / 2 * h * Lt * (1 + f / 100)
        q = P(L, f"Vala com {Lt} m de comprimento, fundo de {b} m, profundidade {h} m e taludes 1:{m} (vertical:horizontal) dos dois lados. Empolamento {f} %. Quantas viagens de camião de {cap} m³ são precisas (inteiro, para cima)?",
              f"Tranchée de {Lt} m de long, fond de {b} m, profondeur {h} m, talus 1:{m} (vertical:horizontal) des deux côtés. Foisonnement {f} %. Combien de rotations de camion de {cap} m³ faut-il (entier, arrondi au supérieur) ?")
        return q, {"kind": "numero", "valor": _ceil(V / cap), "tol": 0.001}
    if k == 9:   # caixas de mosaico
        a, b, ai, bi, qb, cx = rng.choice([4.2, 5.5, 6.3]), rng.choice([3.4, 3.8, 4.6]), rng.choice([0.9, 1.2]), rng.choice([0.6, 2.0]), rng.choice([5, 10]), rng.choice([1.44, 1.5, 1.08])
        q = P(L, f"Cozinha de {a} × {b} m; uma ilha fixa de {ai} × {bi} m não leva pavimento. Quebras {qb} %. Cada caixa de mosaico cobre {cx} m². Quantas caixas (inteiro, para cima)?",
              f"Cuisine de {a} × {b} m ; un îlot fixe de {ai} × {bi} m n'est pas carrelé. Chutes {qb} %. Chaque carton de carrelage couvre {cx} m². Combien de cartons (entier, arrondi au supérieur) ?")
        return q, {"kind": "numero", "valor": _ceil((a * b - ai * bi) * (1 + qb / 100) / cx), "tol": 0.001}
    if k == 10:  # orçamento com desconto e IVA
        l = [(rng.choice([12, 25, 40]), rng.choice([18.5, 32.0, 47.25])), (rng.choice([3, 6, 9]), rng.choice([120.0, 245.5, 310.0])), (rng.choice([80, 150]), rng.choice([4.2, 6.8, 9.9]))]
        d, iva = rng.choice([3, 5, 7.5, 10]), (23 if L == "pt" else 20)
        sub = sum(a * b for a, b in l)
        desc = "; ".join(f"{a} × {b} €" for a, b in l)
        q = P(L, f"Orçamento com três linhas: {desc}. Desconto comercial de {d} % sobre o subtotal, depois IVA a {iva} %. Total a pagar, em €?",
              f"Devis à trois lignes : {desc}. Remise commerciale de {d} % sur le sous-total, puis TVA à {iva} %. Total à payer, en € ?")
        return q, sub * (1 - d / 100) * (1 + iva / 100)
    n, a, b, G, Q, s, hp = rng.choice([2, 3, 4, 5]), rng.choice([4.0, 5.0, 6.0]), rng.choice([4.0, 5.5, 6.0]), rng.choice([6.0, 7.0, 7.5]), rng.choice([2.0, 3.0]), rng.choice([0.30, 0.35, 0.40]), rng.choice([2.8, 3.0])
    N = n * (1.35 * (G * a * b + s * s * hp * 25) + 1.5 * Q * a * b)
    q = P(L, f"Pilar interior de {s * 100:g} × {s * 100:g} cm que suporta {n} pisos iguais; área de influência {a} × {b} m por piso; G = {G} kN/m² e Q = {Q} kN/m²; troço de pilar de {hp} m por piso (betão 25 kN/m³). "
             f"Esforço axial de cálculo na base, ELU 1,35 G + 1,5 Q, sem redução de sobrecargas, em kN?",
          f"Poteau intérieur de {s * 100:g} × {s * 100:g} cm portant {n} niveaux identiques ; surface d'influence {a} × {b} m par niveau ; G = {G} kN/m² et Q = {Q} kN/m² ; tronçon de poteau de {hp} m par niveau (béton 25 kN/m³). "
          f"Effort normal de calcul en pied, ELU 1,35 G + 1,5 Q, sans dégression des charges, en kN ?")
    return q, N


def texto_d(rng, L):
    # memória descritiva com distratores e uma revisão que altera um valor; a pergunta pede um valor derivado
    C, H, esp, iso, iso2, nj, Aj = rng.choice([9, 11, 12.5, 14]), rng.choice([2.7, 2.9, 3.1]), rng.choice([20, 25]), rng.choice([4, 5, 6]), rng.choice([8, 10, 12]), rng.choice([2, 3, 4]), rng.choice([1.8, 2.4])
    lam, lt = 0.036, 0.45
    t = P(L, f"Memória descritiva (revisão A): a fachada norte mede {C} m de comprimento com pé-direito de {H} m e tem {nj} janelas de {Aj} m² cada. A parede é em tijolo de {esp} cm (λ = {lt}) com isolamento térmico pelo exterior de {iso} cm (λ = {lam}). "
             f"A fachada sul tem {C + 3} m e 6 janelas. O muro de vedação tem 1,2 m de altura. Revisão B: o isolamento da fachada norte passa a {iso2} cm; a fachada sul mantém-se.",
          f"Notice descriptive (indice A) : la façade nord mesure {C} m de long, hauteur sous plafond {H} m, avec {nj} fenêtres de {Aj} m² chacune. Le mur est en brique de {esp} cm (λ = {lt}) avec isolation par l'extérieur de {iso} cm (λ = {lam}). "
          f"La façade sud mesure {C + 3} m et a 6 fenêtres. Le muret de clôture fait 1,2 m de haut. Indice B : l'isolant de la façade nord passe à {iso2} cm ; la façade sud est inchangée.")
    k = rng.randrange(3)
    if k == 0:
        return t + P(L, " Segundo a revisão em vigor, qual o volume de isolamento da fachada norte (área opaca), em m³?", " Selon l'indice en vigueur, quel est le volume d'isolant de la façade nord (surface opaque), en m³ ?"), \
            {"kind": "numero", "valor": r2((C * H - nj * Aj) * iso2 / 100), "tol": 0.01}
    if k == 1:
        U = 1 / (0.17 + esp / 100 / lt + iso2 / 100 / lam)
        return t + P(L, " Com Rsi + Rse = 0,17 m²·K/W e a revisão em vigor, qual o U da parede da fachada norte, em W/m²·K?", " Avec Rsi + Rse = 0,17 m²·K/W et l'indice en vigueur, quel est le U du mur de la façade nord, en W/m²·K ?"), \
            {"kind": "numero", "valor": r2(U), "tol": 0.01}
    return t + P(L, " Qual a área opaca da fachada norte, em m²?", " Quelle est la surface opaque de la façade nord, en m² ?"), {"kind": "numero", "valor": r2(C * H - nj * Aj), "tol": 0.01}


def json_d(rng, L):
    itens = [("betão C30/37", "béton C30/37", "m3", (95, 140)), ("aço A500", "acier B500", "kg", (1.0, 1.7)), ("cofragem", "coffrage", "m2", (15, 30)),
             ("alvenaria", "maçonnerie", "m2", (22, 40)), ("pintura", "peinture", "m2", (7, 14)), ("impermeabilização", "étanchéité", "m2", (18, 36))]
    sel = rng.sample(itens, 4); cap = rng.randint(2, 8); linhas = []
    for i, (npt, nfr, un, (a, b)) in enumerate(sel):
        linhas.append({"art": f"{cap}.{i + 1}", "nome": npt if L == "pt" else nfr, "un": un, "qtd": rng.choice([12, 18.5, 36, 64, 120, 450, 980]), "pu": round(rng.uniform(a, b), 2)})
    anulado = rng.randrange(4); corr = rng.choice([i for i in range(4) if i != anulado]); nova = round(linhas[corr]["qtd"] * rng.choice([0.8, 1.25, 1.5]), 2)
    txt = " ".join(P(L, f"Artigo {x['art']}: {x['qtd']} {x['un']} de {x['nome']} a {x['pu']} €/{x['un']}.", f"Article {x['art']} : {x['qtd']} {x['un']} de {x['nome']} à {x['pu']} €/{x['un']}.") for x in linhas)
    txt += P(L, f" Adenda: o artigo {linhas[anulado]['art']} é anulado e a quantidade do artigo {linhas[corr]['art']} é corrigida para {nova} {linhas[corr]['un']}.",
             f" Avenant : l'article {linhas[anulado]['art']} est supprimé et la quantité de l'article {linhas[corr]['art']} est corrigée à {nova} {linhas[corr]['un']}.")
    linhas[corr]["qtd"] = nova
    val = [x for i, x in enumerate(linhas) if i != anulado]; tot = sum(x["qtd"] * x["pu"] for x in val); iva = 23 if L == "pt" else 20
    mc = max(val, key=lambda x: x["qtd"] * x["pu"])
    q = txt + P(L, f' Depois da adenda, devolve só um objeto JSON com as chaves "n_artigos" (número de artigos válidos), "total_sem_iva" (número), "total_com_iva" (número, IVA {iva} %), '
                   f'"artigo_maior_valor" (texto: o número do artigo com maior total, por exemplo "3.2") e "total_artigo_maior_valor" (número).',
                f' Après l\'avenant, renvoie uniquement un objet JSON avec les clés "n_artigos" (nombre d\'articles valides), "total_sem_iva" (nombre, HT), "total_com_iva" (nombre, TVA {iva} %), '
                f'"artigo_maior_valor" (texte : le numéro de l\'article au total le plus élevé, par exemple "3.2") et "total_artigo_maior_valor" (nombre).')
    return q, {"kind": "json", "campos": {"n_artigos": 3, "total_sem_iva": r2(tot), "total_com_iva": r2(tot * (1 + iva / 100)), "artigo_maior_valor": mc["art"],
                                          "total_artigo_maior_valor": r2(mc["qtd"] * mc["pu"])}, "tol": 0.01}


def doc_d(rng, L):
    # caderno de encargos de 60 a 90 artigos: remissões em cadeia, elemento definido por referência, aditamento final que altera um valor, dados espalhados
    n = rng.randint(60, 90); classes = ["C20/25", "C25/30", "C30/37", "C35/45"]
    fill = (["Os trabalhos serão executados de acordo com as boas regras da arte e com as indicações da fiscalização.", "O empreiteiro deve apresentar amostras dos materiais antes da aplicação.",
             "Todas as superfícies devem ser limpas antes do revestimento.", "Os materiais rejeitados serão removidos do estaleiro no prazo de 48 horas.", "A medição faz-se pelas dimensões reais executadas.",
             "Os ensaios de receção são encargo do empreiteiro.", "As tolerâncias dimensionais seguem a norma aplicável."] if L == "pt" else
            ["Les travaux seront exécutés selon les règles de l'art et les indications de la maîtrise d'œuvre.", "L'entrepreneur doit présenter des échantillons des matériaux avant mise en œuvre.",
             "Toutes les surfaces doivent être nettoyées avant revêtement.", "Les matériaux refusés seront évacués du chantier sous 48 heures.", "Le métré se fait sur les dimensions réellement exécutées.",
             "Les essais de réception sont à la charge de l'entrepreneur.", "Les tolérances dimensionnelles suivent la norme applicable."])
    pos = rng.sample(range(2, n + 1), 9); pos_ref = sorted(pos[:3])     # cadeia A -> B -> C, sempre para a frente
    pA, pB, pC = pos_ref; pPil, pLin, pNs, pDim, pDist, pAlt = pos[3:]
    pil, dist = rng.choice(classes), rng.choice(classes); rec, rec2 = rng.choice([25, 30, 35]), rng.choice([40, 45, 50])
    ns, la, lb, hs = rng.choice([6, 8, 9, 12]), rng.choice([1.2, 1.5, 1.8]), rng.choice([1.2, 1.5, 2.0]), rng.choice([0.4, 0.5, 0.6])
    E = {pA: P(L, f"Quanto ao recobrimento das armaduras das fundações, aplica-se o artigo {pB}.", f"Pour l'enrobage des armatures des fondations, se reporter à l'article {pB}."),
         pB: P(L, f"O recobrimento das fundações é o definido no artigo {pC}.", f"L'enrobage des fondations est celui défini à l'article {pC}."),
         pC: P(L, f"O recobrimento nominal das armaduras é de {rec} mm.", f"L'enrobage nominal des armatures est de {rec} mm."),
         pPil: P(L, f"O betão dos pilares é da classe {pil}.", f"Le béton des poteaux est de classe {pil}."),
         pLin: P(L, "Os lintéis usam o mesmo betão dos pilares.", "Les linteaux utilisent le même béton que les poteaux."),
         pDist: P(L, f"Nos muros de vedação usa-se betão {dist}.", f"Pour les murets de clôture, on utilise un béton {dist}."),
         pNs: P(L, f"A obra tem {ns} sapatas isoladas iguais.", f"L'ouvrage comporte {ns} semelles isolées identiques."),
         pDim: P(L, f"Cada sapata mede {la} × {lb} m em planta.", f"Chaque semelle mesure {la} × {lb} m en plan."),
         pAlt: P(L, f"A altura das sapatas é de {hs} m.", f"La hauteur des semelles est de {hs} m.")}
    arts = {i: ((E[i] + " ") if i in E else "") + " ".join(rng.sample(fill, 3)) for i in range(1, n + 1)}
    k = rng.randrange(4)
    adenda = ""
    if k == 1:
        adenda = P(L, f"\nAditamento n.º 1: o recobrimento nominal das armaduras das fundações passa a {rec2} mm; os restantes elementos mantêm o artigo {pC}.",
                   f"\nAvenant n° 1 : l'enrobage nominal des armatures des fondations passe à {rec2} mm ; les autres éléments restent régis par l'article {pC}.")
    doc = "\n".join(P(L, f"Artigo {i}. ", f"Article {i}. ") + t for i, t in arts.items()) + adenda
    if k == 0: return doc + "\n\n" + P(L, "Qual o recobrimento nominal das armaduras das fundações, em mm? (atenção às remissões)", "Quel est l'enrobage nominal des armatures des fondations, en mm ? (attention aux renvois)"), {"kind": "numero", "valor": rec, "tol": 0.001}
    if k == 1: return doc + "\n\n" + P(L, "Qual o recobrimento nominal das armaduras das fundações em vigor, em mm?", "Quel est l'enrobage nominal en vigueur des armatures des fondations, en mm ?"), {"kind": "numero", "valor": rec2, "tol": 0.001}
    if k == 2: return doc + "\n\n" + P(L, "Qual a classe de betão dos lintéis?", "Quelle est la classe de béton des linteaux ?"), {"kind": "texto", "valor": pil}
    return doc + "\n\n" + P(L, "Qual o volume total de betão das sapatas isoladas, em m³?", "Quel est le volume total de béton des semelles isolées, en m³ ?"), {"kind": "numero", "valor": r2(ns * la * lb * hs), "tol": 0.01}


def planta_d(rng, L):
    nomes = P(L, ["Sala", "Cozinha", "Quarto 1", "Quarto 2", "Quarto 3", "WC", "Hall", "Escritório"], ["Séjour", "Cuisine", "Chambre 1", "Chambre 2", "Chambre 3", "SDB", "Entrée", "Bureau"])
    pav = P(L, ["cerâmico", "flutuante", "vinílico"], ["carrelage", "parquet flottant", "vinyle"])
    sel = rng.sample(nomes, rng.randint(5, 7)); hp = rng.choice([2.6, 2.7, 2.8])
    lin = [(n, round(rng.uniform(2.2, 6.0), 2), round(rng.uniform(1.8, 4.8), 2), rng.choice(pav), rng.randint(0, 2), 1) for n in sel]   # janelas 1,2×1,2; portas 0,8×2,0
    preco = {p: rng.choice([18.5, 24.0, 31.9, 42.5]) for p in pav}
    tab = P(L, "| Compartimento | Comprimento (m) | Largura (m) | Pavimento | Janelas 1,2×1,2 m | Portas 0,8×2,0 m |\n|---|---|---|---|---|---|\n",
            "| Pièce | Longueur (m) | Largeur (m) | Revêtement | Fenêtres 1,2×1,2 m | Portes 0,8×2,0 m |\n|---|---|---|---|---|---|\n")
    tab += "\n".join(f"| {n} | {str(a).replace('.', ',')} | {str(b).replace('.', ',')} | {p} | {j} | {d} |" for n, a, b, p, j, d in lin)
    tab += "\n\n" + P(L, "Preços de pavimento (€/m², fornecido e aplicado): ", "Prix des revêtements (€/m², fourni posé) : ") + "; ".join(f"{p} {str(v).replace('.', ',')}" for p, v in preco.items())
    tab += P(L, f". Pé-direito {str(hp).replace('.', ',')} m.", f". Hauteur sous plafond {str(hp).replace('.', ',')} m.")
    k = rng.randrange(4)
    if k == 0:
        x = rng.choice(lin)
        v = 2 * (x[1] + x[2]) * hp - x[4] * 1.44 - x[5] * 1.6
        return tab + "\n\n" + P(L, f"Área líquida de paredes a pintar no compartimento «{x[0]}» (descontando janelas e portas), em m²?", f"Surface nette des murs à peindre dans la pièce « {x[0]} » (ouvertures déduites), en m² ?"), {"kind": "numero", "valor": r2(v), "tol": 0.01}
    if k == 1:
        p = rng.choice([l[3] for l in lin])
        v = sum(2 * (a + b) - d * 0.8 for _, a, b, pp, _, d in lin if pp == p)
        return tab + "\n\n" + P(L, f"Comprimento total de rodapé nos compartimentos com pavimento {p} (descontando a largura das portas), em m?", f"Longueur totale de plinthes dans les pièces en {p} (largeur des portes déduite), en m ?"), {"kind": "numero", "valor": r2(v), "tol": 0.01}
    if k == 2:
        v = sum(a * b * preco[p] for _, a, b, p, _, _ in lin)
        return tab + "\n\n" + P(L, "Custo total dos pavimentos de todos os compartimentos, em €?", "Coût total des revêtements de sol de toutes les pièces, en € ?"), {"kind": "numero", "valor": r2(v), "tol": 0.01}
    lim = rng.choice([8, 10, 12])
    v = sum(1 for _, a, b, _, j, _ in lin if a * b > lim and j >= 1)
    return tab + "\n\n" + P(L, f"Quantos compartimentos têm área superior a {lim} m² e pelo menos uma janela?", f"Combien de pièces ont une surface supérieure à {lim} m² et au moins une fenêtre ?"), {"kind": "numero", "valor": v, "tol": 0.001}


TIPOS_V3 = {"calculo": calc_d, "texto_curto": texto_d, "json": json_d, "documento_longo": doc_d, "planta_tabela": planta_d}


# ================================================================ v4: nível 3, calibrado contra o modelo principal (qwen4)
# Motivo: na v3 o qwen4 (56B aberto) fez 197/200; sem margem não se mede «não inferior ao melhor aberto» nem se vê ganho da afinação.
# Ingredientes: coeficientes das normas que NÃO são dados no enunciado (ψ do EN 1990, quadro 3.1 e 4.4N do EC2, Rsi/Rse da EN ISO 6946),
# cadeias de 4 a 8 passos, aditamentos datados fora de ordem, tabelas com remissões para outra tabela.
# Valores pequenos pedem 3 algarismos significativos (na v3 duas falhas do qwen4 eram só arredondamento: 0,29 contra 0,2948).

CAT = {  # EN 1990, quadro A1.1: (ψ0, ψ1, ψ2)
    "A": ((0.7, 0.5, 0.3), "categoria A (habitação)", "catégorie A (habitation)"),
    "B": ((0.7, 0.5, 0.3), "categoria B (escritórios)", "catégorie B (bureaux)"),
    "C": ((0.7, 0.7, 0.6), "categoria C (zonas de reunião)", "catégorie C (lieux de réunion)"),
    "D": ((0.7, 0.7, 0.6), "categoria D (zonas comerciais)", "catégorie D (commerces)"),
    "E": ((1.0, 0.9, 0.8), "categoria E (armazenamento)", "catégorie E (stockage)")}
NEVE = ((0.5, 0.2, 0.0), "neve (altitude ≤ 1000 m)", "neige (altitude ≤ 1000 m)")
VENTO = ((0.6, 0.2, 0.0), "vento", "vent")
CMIN_DUR = {"XC1": 15, "XC2": 25, "XC3": 25, "XC4": 30, "XD1": 35, "XS1": 35, "XD2": 40, "XS2": 40, "XD3": 45, "XS3": 45}   # EC2 quadro 4.4N, classe S4


def _sig(L): return P(L, " Dá o resultado com 3 algarismos significativos.", " Donne le résultat avec 3 chiffres significatifs.")


def calc_n3(rng, L):
    k = rng.randrange(8)
    if k == 0:   # ELU com 2 ou 3 ações variáveis, ψ0 e γ não dados
        G, Lv = rng.choice([5, 6.5, 8, 10]), rng.choice([4.0, 5.0, 6.0, 7.0])
        cat = rng.choice("ABCDE"); Q = rng.choice([2.0, 3.0, 4.0, 5.0, 7.5])
        acs = [(Q, CAT[cat][0], CAT[cat][1 if L == "pt" else 2])]
        acs.append((rng.choice([0.8, 1.2, 2.0, 3.0]),) + NEVE[:1] + (NEVE[1 if L == "pt" else 2],))
        if rng.random() < 0.5: acs.append((rng.choice([0.6, 1.0, 1.5, 2.5]),) + VENTO[:1] + (VENTO[1 if L == "pt" else 2],))
        best = max(1.35 * G + 1.5 * a[0] + sum(1.5 * b[1][0] * b[0] for b in acs if b is not a) for a in acs)
        desc = "; ".join(f"{n} {v} kN/m" for v, _, n in acs)
        q = P(L, f"Viga simplesmente apoiada de {Lv} m. Ações características distribuídas: permanente {G} kN/m; {desc}. "
                 f"Segundo o EN 1990 (combinação fundamental, STR, valores recomendados de γ e ψ), qual o maior momento de cálculo a meio vão, em kN·m?",
              f"Poutre sur appuis simples de {Lv} m. Charges caractéristiques réparties : permanente {G} kN/m ; {desc}. "
              f"Selon l'EN 1990 (combinaison fondamentale, STR, valeurs recommandées de γ et ψ), quel est le plus grand moment de calcul à mi-portée, en kN·m ?")
        return q, best * Lv ** 2 / 8
    if k == 1:   # ELS quase-permanente ou frequente, ψ não dados
        G, Lv, cat = rng.choice([4, 6, 8]), rng.choice([4.0, 5.0, 6.0]), rng.choice("ABCDE"); Q, S = rng.choice([2.0, 3.0, 5.0]), rng.choice([0.8, 1.5, 2.5])
        ps = CAT[cat][0]
        if rng.random() < 0.5:
            w = G + ps[2] * Q + 0.0 * S; nome = P(L, "quase-permanente", "quasi-permanente")
        else:
            w = G + max(ps[1] * Q + 0.0 * S, 0.2 * S + ps[2] * Q); nome = P(L, "frequente (a mais desfavorável)", "fréquente (la plus défavorable)")
        q = P(L, f"Viga simplesmente apoiada de {Lv} m: permanente {G} kN/m, sobrecarga de {CAT[cat][1]} {Q} kN/m, neve (altitude ≤ 1000 m) {S} kN/m. "
                 f"Momento a meio vão para a combinação {nome} do EN 1990 (valores recomendados), em kN·m?",
              f"Poutre sur appuis simples de {Lv} m : permanente {G} kN/m, exploitation de {CAT[cat][2]} {Q} kN/m, neige (altitude ≤ 1000 m) {S} kN/m. "
              f"Moment à mi-portée pour la combinaison {nome} de l'EN 1990 (valeurs recommandées), en kN·m ?")
        return q, w * Lv ** 2 / 8
    if k == 2:   # flecha com Ecm da classe (não dado)
        fck = rng.choice([20, 25, 30, 35, 40]); cl = {20: "C20/25", 25: "C25/30", 30: "C30/37", 35: "C35/45", 40: "C40/50"}[fck]
        Ecm = 22 * ((fck + 8) / 10) ** 0.3
        w, Lv, b, h = rng.choice([6, 8, 10, 14]), rng.choice([4.5, 5.0, 6.0, 7.0]), rng.choice([20, 25, 30]), rng.choice([40, 50, 60])
        I = (b / 100) * (h / 100) ** 3 / 12
        q = P(L, f"Viga simplesmente apoiada de betão {cl}, vão {Lv} m, secção {b} × {h} cm (b × h), carga uniforme {w} kN/m. Flecha elástica a meio vão com Ecm pela expressão do quadro 3.1 do EC2 (secção não fendilhada, sem fluência), em mm?" + _sig(L),
              f"Poutre sur appuis simples en béton {cl}, portée {Lv} m, section {b} × {h} cm (b × h), charge uniforme {w} kN/m. Flèche élastique à mi-portée avec Ecm selon l'expression du tableau 3.1 de l'EC2 (section non fissurée, sans fluage), en mm ?" + _sig(L))
        return q, 5 * w * 1e3 * Lv ** 4 / (384 * Ecm * 1e9 * I) * 1000
    if k == 3:   # dimensionamento à flexão com o diagrama retangular (λ = 0,8, η = 1), número de varões
        fck = rng.choice([25, 30, 35]); cl = {25: "C25/30", 30: "C30/37", 35: "C35/45"}[fck]
        b, d, M, phi = rng.choice([25, 30, 35]), rng.choice([40, 45, 50, 55]), rng.choice([90, 120, 160, 200, 240]), rng.choice([16, 20, 25])
        fcd = fck / 1.5 * 1e3; fyd = 500 / 1.15 * 1e3; bb, dd = b / 100, d / 100      # kN/m²
        # M = 0,8 x b fcd (d − 0,4 x)
        A, B, C = 0.8 * 0.4 * bb * fcd, -0.8 * bb * fcd * dd, M
        if B * B - 4 * A * C <= 0: return calc_n3(rng, L)     # momento acima do que a secção resiste: outra pergunta
        x = (-B - math.sqrt(B * B - 4 * A * C)) / (2 * A)
        As = 0.8 * x * bb * fcd / fyd * 1e4
        q = P(L, f"Secção retangular de betão armado {cl}, b = {b} cm, d = {d} cm, MEd = {M} kN·m, aço A500. Pelo EC2 com o diagrama retangular simplificado (λ = 0,8, η = 1, αcc = 1) e os coeficientes parciais recomendados, quantos varões Ø{phi} são precisos no mínimo? (número inteiro)",
              f"Section rectangulaire en béton armé {cl}, b = {b} cm, d = {d} cm, MEd = {M} kN·m, acier B500. Selon l'EC2 avec le diagramme rectangulaire simplifié (λ = 0,8, η = 1, αcc = 1) et les coefficients partiels recommandés, combien de barres HA{phi} faut-il au minimum ? (nombre entier)")
        return q, {"kind": "numero", "valor": _ceil(As / (math.pi * (phi / 10) ** 2 / 4)), "tol": 0.001}
    if k == 4:   # recobrimento nominal (quadro 4.4N, S4, Δcdev = 10 mm)
        ex, phi = rng.choice(list(CMIN_DUR)), rng.choice([12, 16, 20, 25, 32])
        cn = max(phi, CMIN_DUR[ex], 10) + 10
        q = P(L, f"Pelo EC2 (classe estrutural S4, valores recomendados, Δcdev = 10 mm), qual o recobrimento nominal cnom, em mm, para varões Ø{phi} numa classe de exposição {ex}?",
              f"Selon l'EC2 (classe structurale S4, valeurs recommandées, Δcdev = 10 mm), quel est l'enrobage nominal cnom, en mm, pour des barres HA{phi} en classe d'exposition {ex} ?")
        return q, {"kind": "numero", "valor": cn, "tol": 0.001}
    if k == 5:   # U de cobertura ou pavimento: Rsi/Rse não dados
        el = rng.choice(["cob", "pav"]); camadas = rng.sample([("betão", "béton", 0.20, 2.0), ("XPS", "XPS", 0.08, 0.034), ("lã mineral", "laine minérale", 0.12, 0.037), ("betonilha", "chape", 0.05, 1.3), ("EPS", "PSE", 0.06, 0.036)], 3)
        Rs = 0.10 + 0.04 if el == "cob" else 0.17 + 0.04
        U = 1 / (Rs + sum(e / l for _, _, e, l in camadas))
        desc = "; ".join(f"{c[0] if L == 'pt' else c[1]} {c[2] * 100:g} cm (λ = {c[3]} W/m·K)" for c in camadas)
        o = P(L, "cobertura plana (fluxo ascendente) sobre o exterior" if el == "cob" else "pavimento sobre espaço exterior (fluxo descendente)",
              "toiture-terrasse (flux ascendant) donnant sur l'extérieur" if el == "cob" else "plancher sur extérieur (flux descendant)")
        q = P(L, f"Elemento: {o}, camadas {desc}. Com as resistências superficiais convencionais da EN ISO 6946, qual o U em W/m²·K?" + _sig(L),
              f"Élément : {o}, couches {desc}. Avec les résistances superficielles conventionnelles de l'EN ISO 6946, quel est le U en W/m²·K ?" + _sig(L))
        return q, U
    if k == 6:   # mapa de armaduras de uma laje: malha inferior nas duas direções
        a, b, c, phi, s = rng.choice([4.8, 5.4, 6.2, 7.5]), rng.choice([3.6, 4.2, 5.0]), rng.choice([0.025, 0.03, 0.035]), rng.choice([8, 10, 12]), rng.choice([0.15, 0.20])
        nx = int(math.floor(round((b - 2 * c) / s, 9))) + 1; ny = int(math.floor(round((a - 2 * c) / s, 9))) + 1
        comp = nx * (a - 2 * c) + ny * (b - 2 * c)
        kg = comp * 7850 * math.pi * (phi / 1000) ** 2 / 4
        q = P(L, f"Laje de {a} × {b} m com malha inferior Ø{phi}//{int(s * 100)} cm nas duas direções, recobrimento {int(c * 1000)} mm em todo o contorno, varões retos sem amarrações nem emendas, primeiro e último varão no recobrimento. Massa total de aço (7850 kg/m³), em kg?",
              f"Dalle de {a} × {b} m avec nappe inférieure HA{phi} e = {int(s * 100)} cm dans les deux sens, enrobage {int(c * 1000)} mm sur tout le pourtour, barres droites sans ancrages ni recouvrements, première et dernière barre à l'enrobage. Masse totale d'acier (7850 kg/m³), en kg ?")
        return q, kg
    # pilar: ELU com sobrecarga de categoria e coeficiente de redução não aplicado, peso próprio de vigas e laje dado por espessura
    n, a, b, e, rev, cat, hp, s = rng.choice([3, 4, 5, 6]), rng.choice([4.5, 5.0, 6.0]), rng.choice([4.0, 5.5, 6.0]), rng.choice([0.18, 0.20, 0.22, 0.25]), rng.choice([1.5, 2.0, 2.5]), rng.choice("ABCD"), rng.choice([2.8, 3.0, 3.2]), rng.choice([0.30, 0.35, 0.40])
    Qk = {"A": 2.0, "B": 3.0, "C": 4.0, "D": 5.0}[cat]
    G = e * 25 * a * b + rev * a * b + s * s * hp * 25
    N = n * (1.35 * G + 1.5 * Qk * a * b)
    q = P(L, f"Pilar interior de {s * 100:g} × {s * 100:g} cm com {n} pisos iguais; área de influência {a} × {b} m; laje maciça de {int(e * 100)} cm (betão armado com o peso volúmico usual do EC1), revestimentos e divisórias {rev} kN/m²; "
             f"sobrecarga de {CAT[cat][1]} com qk = {Qk} kN/m²; troço de pilar de {hp} m por piso. Esforço axial ELU na base (γ recomendados, sem redução de sobrecargas), em kN?",
          f"Poteau intérieur de {s * 100:g} × {s * 100:g} cm portant {n} niveaux identiques ; surface d'influence {a} × {b} m ; dalle pleine de {int(e * 100)} cm (béton armé au poids volumique usuel de l'EC1), revêtements et cloisons {rev} kN/m² ; "
          f"exploitation de {CAT[cat][2]} avec qk = {Qk} kN/m² ; tronçon de poteau de {hp} m par niveau. Effort normal ELU en pied (γ recommandés, sans dégression), en kN ?")
    return q, N


def texto_n3(rng, L):
    # memória descritiva com revisões datadas fora de ordem: prevalece a de data mais recente; U de cobertura sem Rsi/Rse
    iso = [rng.choice([6, 8, 10, 12, 14]) for _ in range(3)]
    datas = sorted(rng.sample(range(1, 28), 3)); ordem = rng.sample(range(3), 3)   # revisões escritas fora de ordem de data
    mes = rng.randint(1, 9); revs = [(f"{datas[i]:02d}/{mes:02d}/2026", iso[j], datas[i]) for j, i in enumerate(ordem)]
    vig = max(revs, key=lambda r: r[2])[1]
    lt, el, lam = rng.choice([0.20, 0.25]), rng.choice([2.0, 1.3]), 0.034
    txt = P(L, f"Memória descritiva da cobertura plana: laje de betão de {int(lt * 100)} cm (λ = {el}), isolamento XPS (λ = {lam}) pelo exterior. ",
            f"Notice descriptive de la toiture-terrasse : dalle béton de {int(lt * 100)} cm (λ = {el}), isolant XPS (λ = {lam}) par l'extérieur. ")
    for d, e, _ in revs:
        txt += P(L, f"Revisão de {d}: o isolamento da cobertura passa a {e} cm. ", f"Révision du {d} : l'isolant de la toiture passe à {e} cm. ")
    txt += P(L, "Prevalece sempre a revisão com a data mais recente. A fachada leva 8 cm de EPS.", "La révision de date la plus récente prévaut toujours. La façade reçoit 8 cm de PSE.")
    U = 1 / (0.14 + lt / el + vig / 100 / lam)
    if rng.random() < 0.5:
        return txt + P(L, " Qual a espessura de isolamento da cobertura em vigor, em cm?", " Quelle est l'épaisseur d'isolant de toiture en vigueur, en cm ?"), {"kind": "numero", "valor": vig, "tol": 0.001}
    return txt + P(L, " Com as resistências superficiais convencionais da EN ISO 6946 (fluxo ascendente), qual o U da cobertura em vigor, em W/m²·K?" + _sig(L),
                   " Avec les résistances superficielles conventionnelles de l'EN ISO 6946 (flux ascendant), quel est le U de la toiture en vigueur, en W/m²·K ?" + _sig(L)), {"kind": "numero", "valor": r2(U), "tol": 0.01}


def json_n3(rng, L):
    itens = [("betão C30/37", "béton C30/37", "m3", (95, 140)), ("aço A500", "acier B500", "kg", (1.0, 1.7)), ("cofragem", "coffrage", "m2", (15, 30)), ("alvenaria", "maçonnerie", "m2", (22, 40)),
             ("pintura", "peinture", "m2", (7, 14)), ("impermeabilização", "étanchéité", "m2", (18, 36)), ("reboco", "enduit", "m2", (12, 24)), ("caixilharia", "menuiserie", "m2", (180, 420))]
    cap = rng.randint(2, 8); linhas = []
    for i, (npt, nfr, un, (a, b)) in enumerate(rng.sample(itens, 7)):
        linhas.append({"art": f"{cap}.{i + 1}", "nome": npt if L == "pt" else nfr, "un": un, "qtd": rng.choice([12, 18.5, 36, 64, 120, 450, 980]), "pu": round(rng.uniform(a, b), 2)})
    txt = " ".join(P(L, f"Artigo {x['art']}: {x['qtd']} {x['un']} de {x['nome']} a {x['pu']} €/{x['un']}.", f"Article {x['art']} : {x['qtd']} {x['un']} de {x['nome']} à {x['pu']} €/{x['un']}.") for x in linhas)
    an, cq, cp = rng.sample(range(7), 3); nq = round(linhas[cq]["qtd"] * rng.choice([0.8, 1.25, 1.5]), 2); npu = round(linhas[cp]["pu"] * rng.choice([0.9, 1.1, 1.15]), 2)
    novo = {"art": f"{cap}.8", "nome": P(L, "rufos", "bavettes"), "un": "m", "qtd": rng.choice([24, 36, 48]), "pu": round(rng.uniform(15, 35), 2)}
    desc = rng.choice([3, 5, 8]); iva = 23 if L == "pt" else 20
    txt += P(L, f" Adenda 1: anula-se o artigo {linhas[an]['art']}; a quantidade do artigo {linhas[cq]['art']} passa a {nq}. Adenda 2: o preço unitário do artigo {linhas[cp]['art']} passa a {npu} €; acrescenta-se o artigo {novo['art']}: {novo['qtd']} m de {novo['nome']} a {novo['pu']} €/m. "
                f"Condições: desconto de {desc} % só sobre os artigos de quantidade superior a 100 (depois das adendas); IVA {iva} % sobre o total com desconto.",
             f" Avenant 1 : l'article {linhas[an]['art']} est supprimé ; la quantité de l'article {linhas[cq]['art']} passe à {nq}. Avenant 2 : le prix unitaire de l'article {linhas[cp]['art']} passe à {npu} € ; on ajoute l'article {novo['art']} : {novo['qtd']} m de {novo['nome']} à {novo['pu']} €/m. "
             f"Conditions : remise de {desc} % uniquement sur les articles de quantité supérieure à 100 (après avenants) ; TVA {iva} % sur le total remisé.")
    linhas[cq]["qtd"] = nq; linhas[cp]["pu"] = npu
    val = [x for i, x in enumerate(linhas) if i != an] + [novo]
    bruto = sum(x["qtd"] * x["pu"] for x in val); liq = sum(x["qtd"] * x["pu"] * ((1 - desc / 100) if x["qtd"] > 100 else 1) for x in val)
    mc = max(val, key=lambda x: x["qtd"] * x["pu"])
    q = txt + P(L, ' Devolve só um objeto JSON com as chaves "n_artigos" (artigos válidos), "artigos" (texto: os números dos artigos válidos por ordem crescente, separados por vírgula, por exemplo "3.1,3.4"), '
                   '"total_bruto" (número, sem desconto nem IVA), "total_com_desconto" (número, sem IVA), "total_com_iva" (número) e "artigo_maior_valor" (texto).',
                ' Renvoie uniquement un objet JSON avec les clés "n_artigos" (articles valides), "artigos" (texte : les numéros des articles valides par ordre croissant, séparés par une virgule, par exemple "3.1,3.4"), '
                '"total_bruto" (nombre, sans remise ni TVA), "total_com_desconto" (nombre, HT), "total_com_iva" (nombre) et "artigo_maior_valor" (texte).')
    return q, {"kind": "json", "campos": {"n_artigos": len(val), "artigos": ",".join(sorted((x["art"] for x in val), key=lambda s: int(s.split(".")[1]))),
                                          "total_bruto": r2(bruto), "total_com_desconto": r2(liq), "total_com_iva": r2(liq * (1 + iva / 100)), "artigo_maior_valor": mc["art"]}, "tol": 0.01}


def doc_n3(rng, L):
    # 140 a 200 artigos (~15–20 mil tokens): cadeia de 4 remissões, elementos definidos em cadeia, sapatas de dois tipos com dados espalhados, aditamentos datados fora de ordem
    n = rng.randint(140, 200); classes = ["C20/25", "C25/30", "C30/37", "C35/45", "C40/50"]
    fill = (["Os trabalhos serão executados de acordo com as boas regras da arte e com as indicações da fiscalização.", "O empreiteiro deve apresentar amostras dos materiais antes da aplicação.",
             "Todas as superfícies devem ser limpas antes do revestimento.", "Os materiais rejeitados serão removidos do estaleiro no prazo de 48 horas.", "A medição faz-se pelas dimensões reais executadas.",
             "Os ensaios de receção são encargo do empreiteiro.", "As tolerâncias dimensionais seguem a norma aplicável.", "O estaleiro deve manter-se limpo e organizado."] if L == "pt" else
            ["Les travaux seront exécutés selon les règles de l'art et les indications de la maîtrise d'œuvre.", "L'entrepreneur doit présenter des échantillons des matériaux avant mise en œuvre.",
             "Toutes les surfaces doivent être nettoyées avant revêtement.", "Les matériaux refusés seront évacués du chantier sous 48 heures.", "Le métré se fait sur les dimensions réellement exécutées.",
             "Les essais de réception sont à la charge de l'entrepreneur.", "Les tolérances dimensionnelles suivent la norme applicable.", "Le chantier doit rester propre et organisé."])
    pos = rng.sample(range(2, n + 1), 14)
    c1, c2, c3, c4, c5 = sorted(pos[:5])
    pPil, pLin, pVig, pDist, pS1n, pS1d, pS2n, pS2d, pH = pos[5:]
    pil, dist = rng.choice(classes), rng.choice(classes); rec = rng.choice([25, 30, 35])
    n1, n2 = rng.choice([4, 6, 8]), rng.choice([2, 3, 5]); d1, d2 = (rng.choice([1.2, 1.5]), rng.choice([1.2, 1.5])), (rng.choice([1.8, 2.0, 2.2]), rng.choice([1.8, 2.0]))
    h = rng.choice([0.4, 0.5, 0.6])
    E = {c1: P(L, f"O recobrimento das fundações segue o artigo {c2}.", f"L'enrobage des fondations suit l'article {c2}."),
         c2: P(L, f"Ver artigo {c3} quanto aos recobrimentos.", f"Voir l'article {c3} pour les enrobages."),
         c3: P(L, f"Os recobrimentos são os do artigo {c4}, salvo o disposto no artigo {c5}.", f"Les enrobages sont ceux de l'article {c4}, sauf disposition de l'article {c5}."),
         c4: P(L, f"O recobrimento nominal geral é de {rec} mm.", f"L'enrobage nominal général est de {rec} mm."),
         c5: P(L, "Nas lajes de cobertura o recobrimento é aumentado em 10 mm.", "Pour les dalles de toiture, l'enrobage est augmenté de 10 mm."),
         pPil: P(L, f"O betão dos pilares é da classe {pil}.", f"Le béton des poteaux est de classe {pil}."),
         pLin: P(L, "Os lintéis usam o mesmo betão dos pilares.", "Les linteaux utilisent le même béton que les poteaux."),
         pVig: P(L, "As vigas de bordadura usam o mesmo betão dos lintéis.", "Les poutres de rive utilisent le même béton que les linteaux."),
         pDist: P(L, f"Nos muros de vedação usa-se betão {dist}.", f"Pour les murets de clôture, on utilise un béton {dist}."),
         pS1n: P(L, f"A obra tem {n1} sapatas do tipo S1.", f"L'ouvrage comporte {n1} semelles de type S1."),
         pS1d: P(L, f"As sapatas S1 medem {d1[0]} × {d1[1]} m em planta.", f"Les semelles S1 mesurent {d1[0]} × {d1[1]} m en plan."),
         pS2n: P(L, f"Existem ainda {n2} sapatas do tipo S2.", f"Il existe aussi {n2} semelles de type S2."),
         pS2d: P(L, f"As sapatas S2 medem {d2[0]} × {d2[1]} m em planta.", f"Les semelles S2 mesurent {d2[0]} × {d2[1]} m en plan."),
         pH: P(L, f"Todas as sapatas têm {h} m de altura.", f"Toutes les semelles ont {h} m de hauteur.")}
    arts = {i: ((E[i] + " ") if i in E else "") + " ".join(rng.sample(fill, 3)) for i in range(1, n + 1)}
    k = rng.randrange(4); adenda = ""
    if k == 1:
        r_a, r_b = rng.sample([40, 45, 50], 2); da, db = sorted(rng.sample(range(1, 28), 2)); mes = rng.randint(1, 9)
        adenda = P(L, f"\nAditamento de {db:02d}/{mes:02d}/2026: o recobrimento nominal das fundações passa a {r_b} mm.\nAditamento de {da:02d}/{mes:02d}/2026: o recobrimento nominal das fundações passa a {r_a} mm.\nEm caso de conflito prevalece o aditamento mais recente.",
                   f"\nAvenant du {db:02d}/{mes:02d}/2026 : l'enrobage nominal des fondations passe à {r_b} mm.\nAvenant du {da:02d}/{mes:02d}/2026 : l'enrobage nominal des fondations passe à {r_a} mm.\nEn cas de conflit, l'avenant le plus récent prévaut.")
        rec_vig = r_b
    doc = "\n".join(P(L, f"Artigo {i}. ", f"Article {i}. ") + t for i, t in arts.items()) + adenda
    if k == 0: return doc + "\n\n" + P(L, "Qual o recobrimento nominal das armaduras das fundações, em mm? (atenção às remissões)", "Quel est l'enrobage nominal des armatures des fondations, en mm ? (attention aux renvois)"), {"kind": "numero", "valor": rec, "tol": 0.001}
    if k == 1: return doc + "\n\n" + P(L, "Qual o recobrimento nominal das fundações em vigor, em mm?", "Quel est l'enrobage nominal des fondations en vigueur, en mm ?"), {"kind": "numero", "valor": rec_vig, "tol": 0.001}
    if k == 2: return doc + "\n\n" + P(L, "Qual a classe de betão das vigas de bordadura?", "Quelle est la classe de béton des poutres de rive ?"), {"kind": "texto", "valor": pil}
    return doc + "\n\n" + P(L, "Qual o volume total de betão de todas as sapatas, em m³?", "Quel est le volume total de béton de toutes les semelles, en m³ ?"), {"kind": "numero", "valor": r2((n1 * d1[0] * d1[1] + n2 * d2[0] * d2[1]) * h), "tol": 0.01}


def planta_n3(rng, L):
    # 10 a 14 compartimentos em dois pisos; vãos por tipo numa segunda tabela; preços numa terceira; perguntas que cruzam as três
    nomes = P(L, ["Sala", "Cozinha", "Quarto 1", "Quarto 2", "Quarto 3", "Quarto 4", "WC 1", "WC 2", "Hall", "Escritório", "Despensa", "Lavandaria", "Corredor", "Closet"],
              ["Séjour", "Cuisine", "Chambre 1", "Chambre 2", "Chambre 3", "Chambre 4", "SDB 1", "SDB 2", "Entrée", "Bureau", "Cellier", "Buanderie", "Couloir", "Dressing"])
    pav = P(L, ["cerâmico", "flutuante", "vinílico"], ["carrelage", "parquet flottant", "vinyle"])
    tipos = {"J1": (1.2, 1.2), "J2": (1.8, 1.4), "J3": (0.6, 0.8), "P1": (0.8, 2.0), "P2": (0.9, 2.1)}
    sel = rng.sample(nomes, rng.randint(10, 14))
    lin = []
    for nme in sel:
        vaos = {t: rng.randint(0, 2) for t in ("J1", "J2", "J3") if rng.random() < 0.5}
        vaos[rng.choice(["P1", "P2"])] = 1
        lin.append((nme, rng.choice([0, 1]), round(rng.uniform(1.8, 6.0), 2), round(rng.uniform(1.6, 4.8), 2), rng.choice(pav), vaos))
    hp = rng.choice([2.6, 2.7, 2.8]); preco = {p: rng.choice([18.5, 24.0, 31.9, 42.5]) for p in pav}; tinta = rng.choice([6.5, 8.0, 9.5])
    f = lambda v: str(v).replace(".", ",")
    tab = P(L, "| Compartimento | Piso | Comprimento (m) | Largura (m) | Pavimento | Vãos |\n|---|---|---|---|---|---|\n", "| Pièce | Niveau | Longueur (m) | Largeur (m) | Revêtement | Baies |\n|---|---|---|---|---|---|\n")
    tab += "\n".join(f"| {n} | {p} | {f(a)} | {f(b)} | {pv} | {', '.join(f'{c}×{t}' for t, c in v.items() if c)} |" for n, p, a, b, pv, v in lin)
    tab += "\n\n" + P(L, "| Tipo de vão | Largura (m) | Altura (m) |\n|---|---|---|\n", "| Type de baie | Largeur (m) | Hauteur (m) |\n|---|---|---|\n") + "\n".join(f"| {t} | {f(w)} | {f(hh)} |" for t, (w, hh) in tipos.items())
    tab += "\n\n" + P(L, "Preços de pavimento (€/m², fornecido e aplicado): ", "Prix des revêtements (€/m², fourni posé) : ") + "; ".join(f"{p} {f(v)}" for p, v in preco.items())
    tab += P(L, f". Pintura de paredes: {f(tinta)} €/m². Pé-direito {f(hp)} m em ambos os pisos.", f". Peinture des murs : {f(tinta)} €/m². Hauteur sous plafond {f(hp)} m aux deux niveaux.")
    vao = lambda v: sum(c * tipos[t][0] * tipos[t][1] for t, c in v.items())
    k = rng.randrange(4); piso = rng.choice([0, 1])
    if k == 0:
        v = sum((2 * (a + b) * hp - vao(vs)) * tinta for _, p, a, b, _, vs in lin if p == piso)
        return tab + "\n\n" + P(L, f"Custo da pintura das paredes de todos os compartimentos do piso {piso}, descontando os vãos, em €?", f"Coût de la peinture des murs de toutes les pièces du niveau {piso}, baies déduites, en € ?"), {"kind": "numero", "valor": r2(v), "tol": 0.01}
    if k == 1:
        p0 = rng.choice([l[4] for l in lin])
        v = sum(2 * (a + b) - sum(c * tipos[t][0] for t, c in vs.items() if t.startswith("P")) for _, _, a, b, pp, vs in lin if pp == p0)
        return tab + "\n\n" + P(L, f"Comprimento total de rodapé nos compartimentos com pavimento {p0} (descontando a largura das portas), em m?", f"Longueur totale de plinthes dans les pièces en {p0} (largeur des portes déduite), en m ?"), {"kind": "numero", "valor": r2(v), "tol": 0.01}
    if k == 2:
        v = sum(a * b * preco[pv] for _, p, a, b, pv, _ in lin if p == piso) * (1 + (23 if L == "pt" else 20) / 100)
        return tab + "\n\n" + P(L, f"Custo dos pavimentos do piso {piso} com IVA a 23 %, em €?", f"Coût des revêtements de sol du niveau {piso} avec TVA à 20 %, en € ?"), {"kind": "numero", "valor": r2(v), "tol": 0.01}
    lim = rng.choice([1.0, 1.5])
    v = sum(1 for _, _, a, b, _, vs in lin if sum(c * tipos[t][0] * tipos[t][1] for t, c in vs.items() if t.startswith("J")) / (a * b) * 10 >= lim)
    return tab + "\n\n" + P(L, f"Quantos compartimentos têm área envidraçada (janelas) de pelo menos {f(lim * 10)} % da área do pavimento?", f"Combien de pièces ont une surface vitrée (fenêtres) d'au moins {f(lim * 10)} % de la surface au sol ?"), {"kind": "numero", "valor": v, "tol": 0.001}


TIPOS_V4 = {"calculo": calc_n3, "texto_curto": texto_n3, "json": json_n3, "documento_longo": doc_n3, "planta_tabela": planta_n3}


def _virgula(q):
    """Números com vírgula decimal, como nos documentos reais (2.6 m -> 2,6 m). Fora do JSON não há números de artigo com ponto
    (os artigos do caderno de encargos são inteiros) e as classes C25/30 usam barra, por isso todos os decimais passam a vírgula."""
    import re
    return re.sub(r"(?<![\w.])(\d+)\.(\d+)(?![\d.])", r"\1,\2", q)


def gerar(semente, n_por_tipo, excluir=(), tipos=None):
    rng = random.Random(semente); out = []; vistos = set(excluir)
    for tipo, f in (tipos or TIPOS_V4).items():
        i = 0; tent = 0
        while i < n_por_tipo and tent < n_por_tipo * 50:
            tent += 1; L = "pt" if i % 2 == 0 else "fr"
            q, r = f(rng, L)
            if tipo != "json": q = _virgula(q)
            if not isinstance(r, dict): r = {"kind": "numero", "valor": r2(r), "tol": 0.01}
            if q in vistos: continue
            vistos.add(q); i += 1
            out.append({"id": f"{tipo}-{len(out):04d}", "tipo": tipo, "lingua": L, "pergunta": q, "resposta": r})
    return out


if __name__ == "__main__":
    semente, n, saida = sys.argv[1], int(sys.argv[2]), sys.argv[3]
    excl = set()
    if len(sys.argv) > 4:   # ficheiro(s) cujas perguntas não podem repetir-se (o conjunto de desenvolvimento)
        for fx in sys.argv[4:]:
            excl |= {json.loads(l)["pergunta"] for l in open(fx, encoding="utf-8")}
    ex = gerar(semente, n, excl)
    with open(saida, "w", encoding="utf-8") as f:
        for x in ex: f.write(json.dumps(x, ensure_ascii=False) + "\n")
    print(len(ex), "perguntas em", saida)
