import json, sys
OUT = sys.argv[1]
items = []
def add(domain, structure, question, answer_type, answerable, solution, function_name=None):
    it = {"domain": domain, "structure": structure, "question": question.strip(),
          "answer_type": answer_type, "answerable": answerable, "solution": solution.strip() + "\n"}
    if function_name:
        it["function_name"] = function_name
    items.append(it)

SD = 'def solve():\n    return "SEM_DADOS"'

# ---------------- MATH ----------------
add("math", "aumento_depois_desconto",
"Um casaco custava 80 €. A loja aumentou o preço em 15 % e, semanas depois, aplicou um desconto de 20 % sobre o novo preço. Qual é o preço final, em euros (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    p = Fraction(80) * Fraction(115, 100)
    return p * Fraction(80, 100)
""")
add("math", "area_composta_subtracao",
"Um terreno retangular mede 30 m por 20 m. Num dos cantos foi construído um canteiro triangular retângulo com catetos de 6 m e 4 m, e no centro existe um poço circular com 1 m de raio que também não é relvado. Qual é a área relvada, em m², arredondada às unidades?",
"number", True, """
from fractions import Fraction
import math
def solve():
    a = Fraction(30 * 20) - Fraction(6 * 4, 2) - Fraction(math.pi)
    return round(a)
""")
add("math", "proporcao_receita_embalagens",
"Uma receita de bolo leva 250 g de farinha para 6 pessoas. A Marta quer fazer bolo para 30 pessoas e a farinha vende-se em pacotes de 1 kg. Quantos pacotes tem de comprar, no mínimo?",
"number", True, """
from fractions import Fraction
import math
def solve():
    g = Fraction(250, 6) * 30
    return math.ceil(g / 1000)
""")
add("math", "velocidade_media_dois_trocos",
"Um ciclista percorre 24 km a 16 km/h e depois mais 12 km a 24 km/h. Qual é a velocidade média no percurso total, em km/h (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    t = Fraction(24, 16) + Fraction(12, 24)
    return Fraction(36) / t
""")
add("math", "torneiras_e_ralo",
"Um tanque enche-se em 6 horas só com a torneira A e em 4 horas só com a torneira B. Um ralo aberto esvazia o tanque cheio em 12 horas. Com as duas torneiras e o ralo abertos, a partir do tanque vazio, quantos minutos demora a encher?",
"number", True, """
from fractions import Fraction
def solve():
    r = Fraction(1, 6) + Fraction(1, 4) - Fraction(1, 12)
    return (1 / r) * 60
""")
add("math", "media_nota_em_falta",
"O Rui fez cinco testes. As quatro primeiras notas foram 12, 15, 13 e 17 valores. Os testes têm todos o mesmo peso, exceto o quinto, que conta a dobrar. Que nota precisa no quinto teste para ter média ponderada de 15 valores?",
"number", True, """
from fractions import Fraction
def solve():
    soma = 12 + 15 + 13 + 17
    total_pesos = 4 + 2
    return (Fraction(15) * total_pesos - soma) / 2
""")
add("math", "volume_cilindro_litros",
"Um bidão cilíndrico tem 50 cm de raio interior e 1,2 m de altura e está cheio até 80 % da altura. Quantos litros de água contém, arredondado às unidades?",
"number", True, """
from fractions import Fraction
import math
def solve():
    v_m3 = Fraction(math.pi) * Fraction(1, 2) ** 2 * Fraction(12, 10) * Fraction(80, 100)
    return round(v_m3 * 1000)
""")
add("math", "percentagem_inversa_encadeada",
"A população de uma vila diminuiu 25 % numa década e aumentou 10 % na década seguinte, ficando com 3960 habitantes. Quantos habitantes tinha no início?",
"number", True, """
from fractions import Fraction
def solve():
    return Fraction(3960) / (Fraction(75, 100) * Fraction(110, 100))
""")
add("math", "escala_mapa_hectares",
"Num mapa à escala 1:25 000, uma herdade retangular mede 8 cm por 6 cm. Qual é a área real da herdade, em hectares?",
"number", True, """
from fractions import Fraction
def solve():
    a_m = Fraction(8 * 25000, 100)
    b_m = Fraction(6 * 25000, 100)
    return a_m * b_m / 10000
""")
add("math", "pitagoras_escada_desliza",
"Uma escada de 5 m está encostada a uma parede vertical, com o pé a 1,4 m da parede. O pé escorrega até ficar a 3 m da parede. Quantos metros desceu o topo da escada (valor exato)?",
"number", True, """
from fractions import Fraction
import math
def solve():
    h1 = math.isqrt(2500 - 196)  # em decímetros: 50^2 - 14^2 = 48^2
    h2 = math.isqrt(2500 - 900)  # 50^2 - 30^2 = 40^2
    assert h1 * h1 == 2304 and h2 * h2 == 1600
    return Fraction(h1 - h2, 10)
""")
add("math", "cilindro_sem_raio",
"Um depósito cilíndrico tem 2 m de altura e está cheio até três quartos da altura. Quantos litros de água contém?",
"number", False, SD)
add("math", "trabalho_sem_numero_inicial",
"Um grupo de pintores, todos a trabalhar ao mesmo ritmo, pinta um pavilhão em 12 dias. Juntam-se ao grupo mais 2 pintores com o mesmo ritmo. Em quantos dias pintam agora o pavilhão?",
"number", False, SD)

# ---------------- ENGINEERING ----------------
add("engineering", "area_paredes_pintura",
"Um quarto mede 5 m por 4 m em planta e tem 2,7 m de pé-direito. Vão pintar-se só as paredes, com duas demãos. Há uma porta de 0,9 m × 2,1 m e duas janelas de 1,2 m × 1,2 m, que não se pintam. A tinta rende 10 m² por litro e por demão. Quantos litros de tinta são necessários (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    paredes = 2 * (5 + 4) * Fraction(27, 10)
    vaos = Fraction(9, 10) * Fraction(21, 10) + 2 * Fraction(12, 10) * Fraction(12, 10)
    area = paredes - vaos
    return area * 2 / 10
""")
add("engineering", "volume_betao_sapatas",
"Uma moradia tem 8 sapatas isoladas, cada uma com 1,2 m × 1,2 m em planta e 0,5 m de altura. Considera 10 % de desperdício. Que volume de betão se deve encomendar, em m³ (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    v = 8 * Fraction(12, 10) * Fraction(12, 10) * Fraction(5, 10)
    return v * Fraction(110, 100)
""")
add("engineering", "momento_viga_combinacao",
"Uma viga simplesmente apoiada tem 6 m de vão e suporta uma carga permanente uniforme de 4 kN/m e uma sobrecarga uniforme de 3 kN/m. Usa os coeficientes de majoração 1,35 para a carga permanente e 1,5 para a sobrecarga. Qual é o momento fletor máximo de cálculo, em kN·m, com M = w·L²/8 (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    w = Fraction(135, 100) * 4 + Fraction(15, 10) * 3
    L = 6
    return w * L * L / 8
""")
add("engineering", "contagem_blocos_alvenaria",
"Uma parede de alvenaria tem 12 m de comprimento e 3 m de altura, com um vão de porta de 2 m × 1,5 m. Os blocos ocupam 0,50 m × 0,20 m de face cada, já com junta. Juntando 5 % de quebras e arredondando para cima, quantos blocos são precisos?",
"number", True, """
from fractions import Fraction
import math
def solve():
    area = 12 * 3 - 2 * Fraction(15, 10)
    por_m2 = 1 / (Fraction(5, 10) * Fraction(2, 10))
    return math.ceil(area * por_m2 * Fraction(105, 100))
""")
add("engineering", "darcy_weisbach_perda",
"Uma conduta de 200 m de comprimento e 100 mm de diâmetro interior transporta água a 1,5 m/s. O fator de atrito é 0,02 e g = 9,81 m/s². Usando a fórmula de Darcy-Weisbach, h = f·(L/D)·v²/(2g), qual é a perda de carga, em metros, arredondada às centésimas?",
"number", True, """
from fractions import Fraction
def solve():
    f = Fraction(2, 100); L = 200; D = Fraction(100, 1000); v = Fraction(15, 10); g = Fraction(981, 100)
    h = f * (L / D) * v * v / (2 * g)
    return Fraction(round(h * 100), 100)
""")
add("engineering", "sabine_sala_aula",
"Uma sala mede 10 m × 8 m × 4 m (altura). Coeficientes de absorção: pavimento 0,05, teto 0,60 e paredes 0,10; ignora portas e janelas. Usando a fórmula de Sabine T = 0,161·V/A, em que A é a soma das áreas multiplicadas pelos coeficientes, qual é o tempo de reverberação, em segundos, arredondado às centésimas?",
"number", True, """
from fractions import Fraction
def solve():
    V = 10 * 8 * 4
    A = 80 * Fraction(5, 100) + 80 * Fraction(60, 100) + 2 * (10 + 8) * 4 * Fraction(10, 100)
    T = Fraction(161, 1000) * V / A
    return Fraction(round(T * 100), 100)
""")
add("engineering", "conversao_caudal_enchimento",
"Uma bomba debita 2,5 L/s para encher um reservatório de obra de 27 m³ que já tem 4,5 m³ de água. Quantos minutos demora a encher o reservatório?",
"number", True, """
from fractions import Fraction
def solve():
    falta_l = (Fraction(27) - Fraction(45, 10)) * 1000
    return falta_l / Fraction(25, 10) / 60
""")
add("engineering", "volume_argamassa_reboco",
"Vão rebocar-se 40 m² de parede com uma camada de 1,5 cm de espessura. Considera 15 % de perdas. Quantos litros de argamassa são necessários?",
"number", True, """
from fractions import Fraction
def solve():
    v = 40 * Fraction(15, 1000) * Fraction(115, 100)
    return v * 1000
""")
add("engineering", "escada_blondel",
"Uma escada vence um desnível de 2,88 m entre pisos. Os espelhos não podem exceder 18 cm e todos têm a mesma altura, com o menor número possível de espelhos. O cobertor obtém-se pela regra de Blondel, 2e + c = 63 cm. O número de cobertores é igual ao número de espelhos menos um. Qual é o desenvolvimento horizontal total da escada, em cm?",
"number", True, """
from fractions import Fraction
import math
def solve():
    n = math.ceil(Fraction(288, 18))
    e = Fraction(288, n)
    c = 63 - 2 * e
    return (n - 1) * c
""")
add("engineering", "massa_varoes_aco",
"Uma armadura usa 24 varões de aço com 12 mm de diâmetro e 6 m de comprimento cada. A massa volúmica do aço é 7850 kg/m³. Qual é a massa total, em kg, arredondada às décimas?",
"number", True, """
from fractions import Fraction
import math
def solve():
    r = Fraction(6, 1000)
    area = Fraction(math.pi) * r * r
    m = area * 24 * 6 * 7850
    return Fraction(round(m * 10), 10)
""")
add("engineering", "laje_sem_espessura",
"Uma laje maciça retangular mede 6 m por 4,5 m em planta e será betonada de uma só vez com 5 % de desperdício. Quantos m³ de betão se devem encomendar?",
"number", False, SD)
add("engineering", "momento_sem_vao",
"Uma viga simplesmente apoiada recebe uma carga uniformemente distribuída de 12 kN/m, já majorada, e tem secção de 0,25 m × 0,50 m. Qual é o momento fletor máximo, em kN·m, com M = w·L²/8?",
"number", False, SD)

# ---------------- FINANCE ----------------
add("finance", "juro_composto_anual",
"Um depósito de 5000 € rende 3 % ao ano em regime de juro composto, com capitalização anual. Qual é o capital acumulado ao fim de 4 anos, em euros, arredondado ao cêntimo?",
"number", True, """
from fractions import Fraction
def solve():
    c = Fraction(5000) * Fraction(103, 100) ** 4
    return Fraction(round(c * 100), 100)
""")
add("finance", "descontos_sucessivos_iva",
"Um artigo custa 250 € sem IVA. Tem um desconto de 20 % e, sobre esse valor, um desconto adicional de 10 %. Depois aplica-se IVA de 23 %. Quanto paga o cliente, em euros (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    return Fraction(250) * Fraction(80, 100) * Fraction(90, 100) * Fraction(123, 100)
""")
add("finance", "iva_extraido_duas_taxas",
"Uma fatura tem duas linhas com IVA incluído: produtos alimentares, 106 €, à taxa de 6 %, e material de limpeza, 246 €, à taxa de 23 %. Quanto IVA foi pago no total, em euros?",
"number", True, """
from fractions import Fraction
def solve():
    a = Fraction(106) - Fraction(106) / Fraction(106, 100)
    b = Fraction(246) - Fraction(246) / Fraction(123, 100)
    return a + b
""")
add("finance", "amortizacao_capital_constante",
"Um empréstimo de 12 000 € é reembolsado em 4 prestações anuais com amortização de capital constante. O juro é de 5 % ao ano sobre o capital em dívida no início de cada ano. Quanto se paga de juros no total, em euros?",
"number", True, """
from fractions import Fraction
def solve():
    divida = Fraction(12000); amort = divida / 4; juros = Fraction(0)
    for _ in range(4):
        juros += divida * Fraction(5, 100)
        divida -= amort
    return juros
""")
add("finance", "custo_medio_ponderado",
"Uma loja comprou um produto em três lotes: 200 unidades a 4,50 €, 300 unidades a 5,20 € e 500 unidades a 4,80 €. Qual é o custo médio por unidade, em euros (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    lotes = [(200, Fraction(450, 100)), (300, Fraction(520, 100)), (500, Fraction(480, 100))]
    return sum(q * p for q, p in lotes) / sum(q for q, _ in lotes)
""")
add("finance", "juro_simples_dias",
"Um capital de 8000 € é aplicado a juro simples à taxa anual de 4,5 % durante 146 dias, com ano de 365 dias. Qual é o juro obtido, em euros?",
"number", True, """
from fractions import Fraction
def solve():
    return Fraction(8000) * Fraction(45, 1000) * Fraction(146, 365)
""")
add("finance", "desconto_pronto_pagamento_iva",
"Uma fatura tem 1200 € de base tributável. O fornecedor dá 2 % de desconto de pronto pagamento sobre a base, antes do IVA de 23 %. Quanto paga o cliente que paga a pronto, em euros (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    return Fraction(1200) * Fraction(98, 100) * Fraction(123, 100)
""")
add("finance", "deposito_retencao_fonte",
"A Joana aplica 10 000 € num depósito a prazo de 18 meses, com taxa anual nominal de 2,4 % e juro simples pago no fim. O juro tem retenção na fonte de 28 %. Qual é o montante líquido que recebe no fim, em euros (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    juro = Fraction(10000) * Fraction(24, 1000) * Fraction(18, 12)
    return Fraction(10000) + juro * Fraction(72, 100)
""")
add("finance", "markup_iva_promocao",
"Um comerciante compra um artigo por 40 € sem IVA. Aplica uma margem de 25 % sobre o custo e soma IVA de 23 % para obter o preço de venda ao público. Numa promoção, esse preço baixa 10 %. Qual é o preço promocional, em euros (valor exato)?",
"number", True, """
from fractions import Fraction
def solve():
    return Fraction(40) * Fraction(125, 100) * Fraction(123, 100) * Fraction(90, 100)
""")
add("finance", "prestacao_constante_francesa",
"Um empréstimo de 6000 € é pago em 12 prestações mensais constantes, à taxa de juro mensal de 0,5 %. Usando P = C·i / (1 − (1 + i)^(−n)), qual é o valor da prestação, em euros, arredondado ao cêntimo?",
"number", True, """
from fractions import Fraction
def solve():
    C = Fraction(6000); i = Fraction(5, 1000); n = 12
    P = C * i / (1 - 1 / (1 + i) ** n)
    return Fraction(round(P * 100), 100)
""")
add("finance", "capitalizacao_sem_taxa",
"O Pedro aplica 3000 € num depósito a 2 anos em regime de juro composto com capitalização anual. Os juros não são levantados. Qual é o capital acumulado no fim, em euros?",
"number", False, SD)
add("finance", "poupanca_sem_preco",
"Numa campanha, um eletrodoméstico tem dois descontos sucessivos, de 10 % e de 15 %. Quantos euros poupa o cliente face ao preço original?",
"number", False, SD)

# ---------------- INTERPRETATION ----------------
add("interpretation", "custo_viagem_dados_irrelevantes",
"O Hugo, de 42 anos, vai de Lisboa a Coimbra num carro com 1300 kg e 5 lugares. A viagem tem 205 km e o carro gasta 6,4 L de gasóleo aos 100 km. O gasóleo custa 1,75 €/L e as portagens custam 13,20 €. A viagem demora 2 h 10 min. Quanto custa a viagem, em euros, arredondado ao cêntimo?",
"number", True, """
from fractions import Fraction
def solve():
    litros = Fraction(205) * Fraction(64, 10) / 100
    c = litros * Fraction(175, 100) + Fraction(1320, 100)
    return Fraction(round(c * 100), 100)
""")
add("interpretation", "velocidade_unidades_mistas",
"Num treino, a Sofia corre 1,5 km em 6 minutos e depois 2400 m em 0,2 h. Qual é a velocidade média no treino completo, em m/s, arredondada às centésimas?",
"number", True, """
from fractions import Fraction
def solve():
    d = Fraction(1500) + 2400
    t = 6 * 60 + Fraction(2, 10) * 3600
    return Fraction(round(d / t * 100), 100)
""")
add("interpretation", "compra_minimo_custo_packs",
"Uma loja vende garrafas de água a 0,75 € cada ou em packs de 6 a 3,90 €. A Ana precisa de pelo menos 20 garrafas para uma festa com 35 convidados e não se importa de ficar com garrafas a mais. Qual é o menor valor que pode gastar, em euros?",
"number", True, """
from fractions import Fraction
def solve():
    best = None
    for packs in range(0, 5):
        for soltas in range(0, 21):
            if packs * 6 + soltas >= 20:
                c = packs * Fraction(390, 100) + soltas * Fraction(75, 100)
                if best is None or c < best:
                    best = c
    return best
""")
add("interpretation", "perimetro_vedacao_nao_area",
"Um quintal retangular mede 12 m por 8 m. A terra vegetal custa 18 € por m³ e a relva 4 € por m². O dono quer vedar o quintal todo, deixando um portão de 1,5 m de largura, que não leva rede. Quantos metros de rede tem de comprar?",
"number", True, """
from fractions import Fraction
def solve():
    return 2 * (12 + 8) - Fraction(15, 10)
""")
add("interpretation", "massa_total_unidades_mistas",
"Uma massa de pão leva 0,75 kg de farinha, 350 g de água, 2 dl de leite (densidade 1,03 g/ml) e 12 g de sal. Qual é a massa total dos ingredientes, em gramas?",
"number", True, """
from fractions import Fraction
def solve():
    return Fraction(750) + 350 + 200 * Fraction(103, 100) + 12
""")
add("interpretation", "salario_semanal_horas_extra",
"Uma empresa com 37 trabalhadores paga 9,50 €/h. A Rita trabalha 7,5 h por dia de segunda a sexta e, nesta semana, 4 h no sábado, pagas com um acréscimo de 50 %. Quanto recebe a Rita nesta semana, em euros?",
"number", True, """
from fractions import Fraction
def solve():
    h = Fraction(95, 10)
    return 5 * Fraction(75, 10) * h + 4 * h * Fraction(150, 100)
""")
add("interpretation", "diferenca_tempos_chegada",
"Um comboio e um autocarro saem ao mesmo tempo da mesma cidade para outra a 210 km. O comboio anda a 140 km/h, custa 22 € e não para. O autocarro anda a 70 km/h, custa 14 € e faz uma paragem de 20 minutos. Quantos minutos antes do autocarro chega o comboio?",
"number", True, """
from fractions import Fraction
def solve():
    comboio = Fraction(210, 140) * 60
    autocarro = Fraction(210, 70) * 60 + 20
    return autocarro - comboio
""")
add("interpretation", "caixas_ladrilho_cm_m",
"Um pavimento mede 3,6 m por 250 cm. O ladrilho escolhido tem 30 cm × 30 cm e vende-se em caixas que cobrem 1,44 m² cada. Junta 10 % de margem para cortes. Quantas caixas inteiras é preciso comprar?",
"number", True, """
from fractions import Fraction
import math
def solve():
    area = Fraction(36, 10) * Fraction(250, 100)
    return math.ceil(area * Fraction(110, 100) / Fraction(144, 100))
""")
add("interpretation", "percentagem_aprovados_ambas",
"Numa turma de 28 alunos, 9 chumbaram a Matemática e 7 chumbaram a Física. Dos que chumbaram a Matemática, 3 também chumbaram a Física. Que percentagem da turma passou às duas disciplinas, arredondada às décimas?",
"number", True, """
from fractions import Fraction
def solve():
    chumbou_alguma = 9 + 7 - 3
    p = Fraction(28 - chumbou_alguma, 28) * 100
    return Fraction(round(p * 10), 10)
""")
add("interpretation", "custo_eletrico_potencia_tempo",
"Um aquecedor de 1500 W, da marca X e que custou 89 €, está ligado 40 minutos por dia durante 30 dias. A eletricidade custa 0,16 €/kWh. Quanto custa a eletricidade gasta pelo aquecedor nesse período, em euros?",
"number", True, """
from fractions import Fraction
def solve():
    kwh = Fraction(1500, 1000) * Fraction(40, 60) * 30
    return kwh * Fraction(16, 100)
""")
add("interpretation", "viagem_sem_consumo",
"A Carla vai do Porto a Faro, 550 km, num carro com 4 anos e 1200 kg. A gasolina custa 1,82 €/L e as portagens custam 41,35 €. Vai parar duas vezes para descansar. Quanto vai gastar em combustível e portagens, em euros?",
"number", False, SD)
add("interpretation", "salario_sem_horas",
"O Tiago ganha 10,20 € por hora e trabalhou de segunda a sábado numa empresa de 15 pessoas. Ao sábado o valor por hora tem um acréscimo de 25 %. Quanto ganhou nessa semana, em euros?",
"number", False, SD)

# ---------------- LOGIC ----------------
add("logic", "ordenacao_chegada_quatro",
"""Quatro amigos, Ana, Bruno, Carla e Duarte, terminaram uma corrida sem empates. Sabe-se que:
- o Bruno chegou antes da Ana;
- a Carla não foi a primeira nem a última;
- o Duarte chegou imediatamente a seguir à Ana.
Quem ficou em segundo lugar?
A) Ana  B) Bruno  C) Carla  D) Duarte""",
"choice", True, """
def permutations(seq):
    seq = list(seq)
    if len(seq) <= 1:
        yield tuple(seq); return
    for k in range(len(seq)):
        for rest in permutations(seq[:k] + seq[k+1:]):
            yield (seq[k],) + rest
def solve():
    ops = {"A": "Ana", "B": "Bruno", "C": "Carla", "D": "Duarte"}
    sols = []
    for p in permutations(["Ana", "Bruno", "Carla", "Duarte"]):
        i = {n: k for k, n in enumerate(p)}
        if i["Bruno"] < i["Ana"] and i["Carla"] not in (0, 3) and i["Duarte"] == i["Ana"] + 1:
            sols.append(p[1])
    assert len(set(sols)) == 1
    return [k for k, v in ops.items() if v == sols[0]][0]
""")
add("logic", "cavaleiros_patifes_tres",
"""Numa ilha, os cavaleiros dizem sempre a verdade e os patifes mentem sempre. Encontras três habitantes, X, Y e Z.
X diz: "O Y é patife."
Y diz: "O X e o Z são do mesmo tipo."
Z diz: "O Y é cavaleiro."
Quantos cavaleiros há entre os três?
A) 0  B) 1  C) 2  D) 3""",
"choice", True, """
def product(vals, repeat):
    if repeat == 0:
        yield (); return
    for v in vals:
        for rest in product(vals, repeat - 1):
            yield (v,) + rest
def solve():
    ops = {"A": 0, "B": 1, "C": 2, "D": 3}
    res = set()
    for x, y, z in product([True, False], repeat=3):
        if x == (not y) and y == (x == z) and z == y:
            res.add(x + y + z)
    assert len(res) == 1
    v = res.pop()
    return [k for k, n in ops.items() if n == v][0]
""")
add("logic", "casas_cores_moradores",
"""Três casas em fila, numeradas 1, 2 e 3 da esquerda para a direita, são pintadas de vermelho, verde e azul (uma cor cada). Moram nelas o Rui, a Sara e o Tiago (um por casa).
- A casa verde fica imediatamente à esquerda da casa azul.
- A casa azul não fica numa ponta.
- A Sara mora na casa vermelha.
- O Rui não mora na casa do meio.
Quem mora na casa verde?
A) Sara  B) Tiago  C) Rui  D) Não é possível determinar""",
"choice", True, """
def permutations(seq):
    seq = list(seq)
    if len(seq) <= 1:
        yield tuple(seq); return
    for k in range(len(seq)):
        for rest in permutations(seq[:k] + seq[k+1:]):
            yield (seq[k],) + rest
def solve():
    ops = {"A": "Sara", "B": "Tiago", "C": "Rui"}
    res = set()
    for cores in permutations(["vermelho", "verde", "azul"]):
        if cores.index("verde") + 1 != cores.index("azul"):
            continue
        if cores.index("azul") in (0, 2):
            continue
        for pes in permutations(["Rui", "Sara", "Tiago"]):
            if cores[pes.index("Sara")] != "vermelho":
                continue
            if pes.index("Rui") == 1:
                continue
            res.add(pes[cores.index("verde")])
    if len(res) != 1:
        return "D"
    v = res.pop()
    return [k for k, n in ops.items() if n == v][0]
""")
add("logic", "agenda_reunioes_dias",
"""Quatro reuniões, Finanças, Recursos Humanos, Informática e Jurídico, decorrem de segunda a quinta-feira, uma por dia.
- A de Informática é antes da do Jurídico.
- A de Recursos Humanos é na quarta ou na quinta-feira.
- A de Finanças não é na segunda-feira.
- A do Jurídico é no dia imediatamente a seguir à de Finanças.
Em que dia é a reunião de Informática?
A) Terça-feira  B) Quarta-feira  C) Segunda-feira  D) Quinta-feira""",
"choice", True, """
def permutations(seq):
    seq = list(seq)
    if len(seq) <= 1:
        yield tuple(seq); return
    for k in range(len(seq)):
        for rest in permutations(seq[:k] + seq[k+1:]):
            yield (seq[k],) + rest
def solve():
    dias = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira"]
    ops = {"A": "Terça-feira", "B": "Quarta-feira", "C": "Segunda-feira", "D": "Quinta-feira"}
    res = set()
    for p in permutations(["F", "RH", "I", "J"]):
        d = {r: k for k, r in enumerate(p)}
        if d["I"] < d["J"] and d["RH"] in (2, 3) and d["F"] != 0 and d["J"] == d["F"] + 1:
            res.add(dias[d["I"]])
    assert len(res) == 1
    v = res.pop()
    return [k for k, n in ops.items() if n == v][0]
""")
add("logic", "suspeitos_um_mentiroso",
"""Um vaso partiu-se e um, e só um, de quatro irmãos o partiu. Exatamente um deles mente.
Alice: "Foi o Bernardo."
Bernardo: "Foi o Daniel."
Catarina: "Não fui eu."
Daniel: "O Bernardo está a mentir."
Quem partiu o vaso?
A) Alice  B) Catarina  C) Daniel  D) Bernardo""",
"choice", True, """
def solve():
    ops = {"A": "Alice", "B": "Catarina", "C": "Daniel", "D": "Bernardo"}
    res = []
    for c in ["Alice", "Bernardo", "Catarina", "Daniel"]:
        sa = c == "Bernardo"
        sb = c == "Daniel"
        sc = c != "Catarina"
        sd = not sb
        if [sa, sb, sc, sd].count(False) == 1:
            res.append(c)
    assert len(res) == 1
    return [k for k, n in ops.items() if n == res[0]][0]
""")
add("logic", "ordenacao_alturas_cinco",
"""Cinco colegas, Paulo, Quitéria, Rodrigo, Sílvia e Teresa, têm alturas todas diferentes.
- O Rodrigo é mais alto do que a Quitéria.
- A Quitéria é mais alta do que o Paulo.
- A Sílvia é mais baixa do que o Paulo.
- A Teresa é mais alta do que o Paulo, mas mais baixa do que a Quitéria.
Quem é o terceiro mais alto?
A) Paulo  B) Quitéria  C) Teresa  D) Sílvia""",
"choice", True, """
def permutations(seq):
    seq = list(seq)
    if len(seq) <= 1:
        yield tuple(seq); return
    for k in range(len(seq)):
        for rest in permutations(seq[:k] + seq[k+1:]):
            yield (seq[k],) + rest
def solve():
    ops = {"A": "Paulo", "B": "Quitéria", "C": "Teresa", "D": "Sílvia"}
    res = set()
    for p in permutations(["Paulo", "Quitéria", "Rodrigo", "Sílvia", "Teresa"]):
        h = {n: 5 - k for k, n in enumerate(p)}  # p[0] é o mais alto
        if h["Rodrigo"] > h["Quitéria"] > h["Paulo"] > h["Sílvia"] and h["Paulo"] < h["Teresa"] < h["Quitéria"]:
            res.add(p[2])
    assert len(res) == 1
    v = res.pop()
    return [k for k, n in ops.items() if n == v][0]
""")
add("logic", "quadrado_latino_3x3",
"""Preenche uma grelha 3×3 com os números 1, 2 e 3, de modo que cada linha e cada coluna tenha os três números uma só vez. Já estão colocados: o 1 na linha 1, coluna 1; o 2 na linha 2, coluna 3; e o 3 na linha 3, coluna 2.
Que número fica na casa central (linha 2, coluna 2)?
A) 2  B) 1  C) 3  D) A grelha não tem solução""",
"choice", True, """
def permutations(seq):
    seq = list(seq)
    if len(seq) <= 1:
        yield tuple(seq); return
    for k in range(len(seq)):
        for rest in permutations(seq[:k] + seq[k+1:]):
            yield (seq[k],) + rest
def solve():
    ops = {"A": 2, "B": 1, "C": 3}
    linhas = list(permutations([1, 2, 3]))
    res = set()
    for a in linhas:
        for b in linhas:
            for c in linhas:
                g = [a, b, c]
                if any(len({g[r][k] for r in range(3)}) != 3 for k in range(3)):
                    continue
                if g[0][0] == 1 and g[1][2] == 2 and g[2][1] == 3:
                    res.add(g[1][1])
    if not res:
        return "D"
    assert len(res) == 1
    v = res.pop()
    return [k for k, n in ops.items() if n == v][0]
""")
add("logic", "idades_irmaos_relacoes",
"""Três irmãos, Inês, João e Luís, têm idades inteiras. A Inês tem mais 4 anos do que o João. O Luís tem o dobro da idade do João menos 2 anos. A soma das três idades é 30.
Qual é o irmão mais velho?
A) João  B) Inês  C) Luís  D) A Inês e o Luís têm a mesma idade""",
"choice", True, """
def solve():
    ops = {"A": "João", "B": "Inês", "C": "Luís"}
    res = []
    for j in range(0, 31):
        i = j + 4; l = 2 * j - 2
        if l >= 0 and i + j + l == 30:
            res.append((i, j, l))
    assert len(res) == 1
    i, j, l = res[0]
    if i == l:
        return "D"
    idades = {"Inês": i, "João": j, "Luís": l}
    v = max(idades, key=idades.get)
    return [k for k, n in ops.items() if n == v][0]
""")
add("logic", "implicacao_contrapositivo",
"""Considera as premissas:
1. Se chover, o jogo é adiado.
2. Se o jogo for adiado, o Pedro fica em casa.
3. O Pedro não ficou em casa.
Qual das afirmações é necessariamente verdadeira?
A) Choveu.  B) O jogo foi adiado.  C) Não choveu.  D) Choveu e o jogo não foi adiado.""",
"choice", True, """
def product(vals, repeat):
    if repeat == 0:
        yield (); return
    for v in vals:
        for rest in product(vals, repeat - 1):
            yield (v,) + rest
def solve():
    ops = {
        "A": lambda c, a, p: c,
        "B": lambda c, a, p: a,
        "C": lambda c, a, p: not c,
        "D": lambda c, a, p: c and not a,
    }
    modelos = [(c, a, p) for c, a, p in product([True, False], repeat=3)
               if ((not c) or a) and ((not a) or p) and (not p)]
    certas = [k for k, f in ops.items() if all(f(*m) for m in modelos)]
    assert len(certas) == 1
    return certas[0]
""")
add("logic", "dias_mentira_semana",
"""O Tomás mente às segundas, quartas e sextas-feiras e diz a verdade nos outros dias. Num certo dia, disse duas frases:
"Ontem menti." e "Amanhã vou dizer a verdade."
Em que dia da semana o disse?
A) Sexta-feira  B) Sábado  C) Quinta-feira  D) Domingo""",
"choice", True, """
def solve():
    nomes = ["Segunda-feira", "Terça-feira", "Quarta-feira", "Quinta-feira", "Sexta-feira", "Sábado", "Domingo"]
    ops = {"A": "Sexta-feira", "B": "Sábado", "C": "Quinta-feira", "D": "Domingo"}
    mente = {0, 2, 4}
    res = []
    for d in range(7):
        f1 = ((d - 1) % 7) in mente
        f2 = ((d + 1) % 7) not in mente
        if d in mente:
            ok = (not f1) and (not f2)
        else:
            ok = f1 and f2
        if ok:
            res.append(nomes[d])
    assert len(res) == 1
    return [k for k, n in ops.items() if n == res[0]][0]
""")
add("logic", "caminhos_grelha_bloqueios",
"""Numa cidade em grelha, um estafeta vai do cruzamento (0,0) ao cruzamento (3,3), andando sempre um quarteirão para leste (x+1) ou para norte (y+1). Os cruzamentos (1,1) e (2,2) estão fechados e não podem ser atravessados.
Quantos percursos diferentes existem?
A) 4  B) 6  C) 8  D) 2""",
"choice", True, """
def solve():
    ops = {"A": 4, "B": 6, "C": 8, "D": 2}
    fechados = {(1, 1), (2, 2)}
    def conta(x, y):
        if (x, y) in fechados:
            return 0
        if (x, y) == (3, 3):
            return 1
        t = 0
        if x < 3:
            t += conta(x + 1, y)
        if y < 3:
            t += conta(x, y + 1)
        return t
    v = conta(0, 0)
    return [k for k, n in ops.items() if n == v][0]
""")
add("logic", "lugares_fila_contagem",
"""Quatro amigos, Eva, Filipe, Gil e Hugo, sentam-se em quatro lugares seguidos de uma fila de cinema.
- A Eva e o Filipe ficam lado a lado.
- O Gil não fica em nenhuma das pontas.
- O Hugo fica algures à esquerda da Eva (não necessariamente ao lado).
Quantas disposições cumprem todas as condições?
A) 1  B) 3  C) 4  D) 2""",
"choice", True, """
def permutations(seq):
    seq = list(seq)
    if len(seq) <= 1:
        yield tuple(seq); return
    for k in range(len(seq)):
        for rest in permutations(seq[:k] + seq[k+1:]):
            yield (seq[k],) + rest
def solve():
    ops = {"A": 1, "B": 3, "C": 4, "D": 2}
    n = 0
    for p in permutations(["Eva", "Filipe", "Gil", "Hugo"]):
        i = {x: k for k, x in enumerate(p)}
        if abs(i["Eva"] - i["Filipe"]) == 1 and i["Gil"] not in (0, 3) and i["Hugo"] < i["Eva"]:
            n += 1
    return [k for k, v in ops.items() if v == n][0]
""")

# ---------------- PROGRAMMING ----------------
add("programming", "codificar_sequencias_repetidas",
"""Escreve em Python a função `codificar_repeticoes(s: str) -> str`, que substitui cada bloco de caracteres iguais e consecutivos pelo caráter seguido do comprimento do bloco. Uma string vazia devolve uma string vazia.
Exemplos:
codificar_repeticoes("aaabcc") == "a3b1c2"
codificar_repeticoes("xyz") == "x1y1z1\"""",
"code", True, """
def ref(s):
    out = []
    i = 0
    while i < len(s):
        j = i
        while j < len(s) and s[j] == s[i]:
            j += 1
        out.append(s[i] + str(j - i))
        i = j
    return "".join(out)

TESTS = [
    'assert codificar_repeticoes("aaabcc") == "a3b1c2"',
    'assert codificar_repeticoes("xyz") == "x1y1z1"',
    'assert codificar_repeticoes("") == ""',
    'assert codificar_repeticoes("a") == "a1"',
    'assert codificar_repeticoes("aaaaaaaaaaaa") == "a12"',
    'assert codificar_repeticoes("aabbaa") == "a2b2a2"',
    'assert codificar_repeticoes("  !!") == " 2!2"',
]
""", "codificar_repeticoes")
add("programming", "segundo_maior_distinto",
"""Escreve em Python a função `segundo_maior(valores: list[int]) -> int | None`, que devolve o segundo maior valor distinto da lista. Se não existirem pelo menos dois valores distintos, devolve `None`.
Exemplos:
segundo_maior([4, 9, 2, 9, 7]) == 7
segundo_maior([5, 5]) is None""",
"code", True, """
def ref(valores):
    d = sorted(set(valores), reverse=True)
    return d[1] if len(d) >= 2 else None

TESTS = [
    'assert segundo_maior([4, 9, 2, 9, 7]) == 7',
    'assert segundo_maior([5, 5]) is None',
    'assert segundo_maior([]) is None',
    'assert segundo_maior([1]) is None',
    'assert segundo_maior([-3, -1, -2]) == -2',
    'assert segundo_maior([0, 10]) == 0',
    'assert segundo_maior([8, 8, 8, 3, 3]) == 3',
]
""", "segundo_maior")
add("programming", "validar_nif_digito_controlo",
"""Escreve em Python a função `nif_valido(nif: str) -> bool`. Um NIF é válido se tiver exatamente 9 algarismos e o último for o dígito de controlo: multiplica os 8 primeiros algarismos pelos pesos 9, 8, 7, 6, 5, 4, 3 e 2, soma os produtos e calcula o resto r da divisão por 11. O dígito de controlo é 0 se r < 2 e 11 − r nos outros casos. Não verifiques o primeiro algarismo. Qualquer string com carateres que não sejam algarismos é inválida.
Exemplos:
nif_valido("123456789") == True
nif_valido("123456780") == False""",
"code", True, """
def ref(nif):
    if len(nif) != 9 or not all(c in "0123456789" for c in nif):
        return False
    s = sum(int(nif[k]) * (9 - k) for k in range(8))
    r = s % 11
    dc = 0 if r < 2 else 11 - r
    return dc == int(nif[8])

TESTS = [
    'assert nif_valido("123456789") == True',
    'assert nif_valido("123456780") == False',
    'assert nif_valido("") == False',
    'assert nif_valido("12345678") == False',
    'assert nif_valido("1234567890") == False',
    'assert nif_valido("12345678a") == False',
    'assert nif_valido("000000000") == True',
    'assert nif_valido("100000010") == True',
    'assert nif_valido("100000019") == False',
]
""", "nif_valido")
add("programming", "fundir_intervalos",
"""Escreve em Python a função `fundir_intervalos(intervalos: list[tuple[int, int]]) -> list[tuple[int, int]]`. Cada intervalo (a, b), com a <= b, é fechado. Funde os intervalos que se sobrepõem ou se tocam (por exemplo, (1, 3) e (3, 5)) e devolve-os ordenados pelo início. A lista de entrada pode vir desordenada.
Exemplos:
fundir_intervalos([(5, 8), (1, 3), (2, 4)]) == [(1, 4), (5, 8)]
fundir_intervalos([(1, 3), (3, 5)]) == [(1, 5)]""",
"code", True, """
def ref(intervalos):
    res = []
    for a, b in sorted(intervalos):
        if res and a <= res[-1][1]:
            res[-1] = (res[-1][0], max(res[-1][1], b))
        else:
            res.append((a, b))
    return res

TESTS = [
    'assert fundir_intervalos([(5, 8), (1, 3), (2, 4)]) == [(1, 4), (5, 8)]',
    'assert fundir_intervalos([(1, 3), (3, 5)]) == [(1, 5)]',
    'assert fundir_intervalos([]) == []',
    'assert fundir_intervalos([(2, 2)]) == [(2, 2)]',
    'assert fundir_intervalos([(1, 10), (2, 3), (4, 5)]) == [(1, 10)]',
    'assert fundir_intervalos([(1, 2), (4, 5)]) == [(1, 2), (4, 5)]',
    'assert fundir_intervalos([(-5, -1), (-2, 0), (7, 9)]) == [(-5, 0), (7, 9)]',
]
""", "fundir_intervalos")
add("programming", "contar_dias_uteis",
"""Escreve em Python a função `dias_uteis(inicio: str, fim: str) -> int`, que recebe duas datas no formato "AAAA-MM-DD" e devolve quantos dias de segunda a sexta-feira existem entre elas, incluindo as duas datas. Ignora feriados. Se `inicio` for posterior a `fim`, devolve 0.
Exemplos:
dias_uteis("2024-03-04", "2024-03-10") == 5
dias_uteis("2024-03-09", "2024-03-10") == 0""",
"code", True, """
import datetime
def ref(inicio, fim):
    a = datetime.date.fromisoformat(inicio)
    b = datetime.date.fromisoformat(fim)
    n = 0
    while a <= b:
        if a.weekday() < 5:
            n += 1
        a += datetime.timedelta(days=1)
    return n

TESTS = [
    'assert dias_uteis("2024-03-04", "2024-03-10") == 5',
    'assert dias_uteis("2024-03-09", "2024-03-10") == 0',
    'assert dias_uteis("2024-03-04", "2024-03-04") == 1',
    'assert dias_uteis("2024-03-10", "2024-03-04") == 0',
    'assert dias_uteis("2024-02-26", "2024-03-01") == 5',
    'assert dias_uteis("2023-12-29", "2024-01-02") == 3',
    'assert dias_uteis("2024-01-01", "2024-01-31") == 23',
]
""", "dias_uteis")
add("programming", "rodar_matriz_horario",
"""Escreve em Python a função `rodar_horario(m: list[list[int]]) -> list[list[int]]`, que devolve uma nova matriz igual a `m` rodada 90° no sentido dos ponteiros do relógio. A matriz pode ser retangular. Uma matriz vazia devolve `[]`.
Exemplos:
rodar_horario([[1, 2], [3, 4]]) == [[3, 1], [4, 2]]
rodar_horario([[1, 2, 3]]) == [[1], [2], [3]]""",
"code", True, """
def ref(m):
    if not m:
        return []
    return [list(r) for r in zip(*m[::-1])]

TESTS = [
    'assert rodar_horario([[1, 2], [3, 4]]) == [[3, 1], [4, 2]]',
    'assert rodar_horario([[1, 2, 3]]) == [[1], [2], [3]]',
    'assert rodar_horario([]) == []',
    'assert rodar_horario([[7]]) == [[7]]',
    'assert rodar_horario([[1], [2], [3]]) == [[3, 2, 1]]',
    'assert rodar_horario([[1, 2, 3], [4, 5, 6]]) == [[4, 1], [5, 2], [6, 3]]',
    'assert rodar_horario([[1, 2, 3], [4, 5, 6], [7, 8, 9]]) == [[7, 4, 1], [8, 5, 2], [9, 6, 3]]',
]
""", "rodar_horario")
add("programming", "palavras_frequentes_topk",
"""Escreve em Python a função `mais_frequentes(texto: str, k: int) -> list[str]`. Considera palavra cada sequência máxima de letras (usa `str.isalpha`, para incluir letras acentuadas) e ignora maiúsculas, convertendo tudo para minúsculas. Devolve as k palavras mais frequentes, por ordem decrescente de frequência e, em caso de empate, por ordem alfabética. Se houver menos de k palavras distintas, devolve todas.
Exemplos:
mais_frequentes("O gato e o cão. O GATO!", 2) == ["o", "gato"]
mais_frequentes("", 3) == []""",
"code", True, """
def ref(texto, k):
    cont = {}
    atual = []
    for ch in texto + " ":
        if ch.isalpha():
            atual.append(ch.lower())
        elif atual:
            w = "".join(atual)
            cont[w] = cont.get(w, 0) + 1
            atual = []
    ordem = sorted(cont.items(), key=lambda t: (-t[1], t[0]))
    return [w for w, _ in ordem[:k]]

TESTS = [
    'assert mais_frequentes("O gato e o cão. O GATO!", 2) == ["o", "gato"]',
    'assert mais_frequentes("", 3) == []',
    'assert mais_frequentes("b a c", 2) == ["a", "b"]',
    'assert mais_frequentes("Ação ação, ACÇÃO", 5) == ["ação", "acção"]',
    'assert mais_frequentes("um2um três", 1) == ["um"]',
    'assert mais_frequentes("x y x y z", 0) == []',
    'assert mais_frequentes("sol", 10) == ["sol"]',
]
""", "mais_frequentes")
add("programming", "troco_minimo_moedas",
"""Escreve em Python a função `menos_moedas(valor: int, moedas: list[int]) -> int`, que devolve o menor número de moedas cujos valores somam exatamente `valor` (em cêntimos), podendo cada tipo de moeda ser usado várias vezes. Se não for possível, devolve -1. Para `valor` igual a 0, devolve 0.
Exemplos:
menos_moedas(63, [1, 2, 5, 10, 20, 50]) == 4
menos_moedas(3, [2]) == -1""",
"code", True, """
def ref(valor, moedas):
    INF = valor + 1
    best = [0] + [INF] * valor
    for v in range(1, valor + 1):
        for m in moedas:
            if m <= v and best[v - m] + 1 < best[v]:
                best[v] = best[v - m] + 1
    return best[valor] if best[valor] < INF else -1

TESTS = [
    'assert menos_moedas(63, [1, 2, 5, 10, 20, 50]) == 4',
    'assert menos_moedas(3, [2]) == -1',
    'assert menos_moedas(0, [1, 2]) == 0',
    'assert menos_moedas(0, []) == 0',
    'assert menos_moedas(5, []) == -1',
    'assert menos_moedas(6, [1, 3, 4]) == 2',
    'assert menos_moedas(12, [5, 6, 9]) == 2',
    'assert menos_moedas(7, [5, 3]) == -1',
]
""", "menos_moedas")
add("programming", "delimitadores_equilibrados",
"""Escreve em Python a função `delimitadores_ok(s: str) -> bool`, que verifica se os parênteses (), parênteses retos [] e chavetas {} estão equilibrados e bem encaixados. Os outros carateres são ignorados.
Exemplos:
delimitadores_ok("f(a[1], {b: 2})") == True
delimitadores_ok("([)]") == False""",
"code", True, """
def ref(s):
    pares = {")": "(", "]": "[", "}": "{"}
    pilha = []
    for ch in s:
        if ch in "([{":
            pilha.append(ch)
        elif ch in pares:
            if not pilha or pilha[-1] != pares[ch]:
                return False
            pilha.pop()
    return not pilha

TESTS = [
    'assert delimitadores_ok("f(a[1], {b: 2})") == True',
    'assert delimitadores_ok("([)]") == False',
    'assert delimitadores_ok("") == True',
    'assert delimitadores_ok("abc") == True',
    'assert delimitadores_ok("(") == False',
    'assert delimitadores_ok(")(") == False',
    'assert delimitadores_ok("{[()()]}") == True',
    'assert delimitadores_ok("(()") == False',
]
""", "delimitadores_ok")
add("programming", "romano_para_inteiro",
"""Escreve em Python a função `romano_para_int(s: str) -> int`, que converte um numeral romano válido em maiúsculas (entre 1 e 3999, com a notação subtrativa habitual: IV, IX, XL, XC, CD, CM) no inteiro correspondente.
Exemplos:
romano_para_int("XIV") == 14
romano_para_int("MCMXCIX") == 1999""",
"code", True, """
def ref(s):
    v = {"I": 1, "V": 5, "X": 10, "L": 50, "C": 100, "D": 500, "M": 1000}
    total = 0
    for k, ch in enumerate(s):
        if k + 1 < len(s) and v[ch] < v[s[k + 1]]:
            total -= v[ch]
        else:
            total += v[ch]
    return total

TESTS = [
    'assert romano_para_int("XIV") == 14',
    'assert romano_para_int("MCMXCIX") == 1999',
    'assert romano_para_int("I") == 1',
    'assert romano_para_int("MMMCMXCIX") == 3999',
    'assert romano_para_int("XL") == 40',
    'assert romano_para_int("CDXLIV") == 444',
    'assert romano_para_int("LXXXVIII") == 88',
]
""", "romano_para_int")
add("programming", "formatar_montante_euros",
"""Escreve em Python a função `formatar_euros(cent: int) -> str`, que recebe um montante inteiro em cêntimos e o formata como "1.234,56 €": ponto como separador de milhares, vírgula decimal, sempre duas casas decimais, um espaço e o símbolo €. Montantes negativos começam por "-".
Exemplos:
formatar_euros(123456) == "1.234,56 €"
formatar_euros(-5) == "-0,05 €\"""",
"code", True, """
def ref(cent):
    sinal = "-" if cent < 0 else ""
    c = abs(cent)
    inteiro, dec = divmod(c, 100)
    s = str(inteiro)
    grupos = []
    while len(s) > 3:
        grupos.insert(0, s[-3:])
        s = s[:-3]
    grupos.insert(0, s)
    return sinal + ".".join(grupos) + "," + str(dec).zfill(2) + " €"

TESTS = [
    'assert formatar_euros(123456) == "1.234,56 €"',
    'assert formatar_euros(-5) == "-0,05 €"',
    'assert formatar_euros(0) == "0,00 €"',
    'assert formatar_euros(100) == "1,00 €"',
    'assert formatar_euros(99999) == "999,99 €"',
    'assert formatar_euros(100000000) == "1.000.000,00 €"',
    'assert formatar_euros(-123456789) == "-1.234.567,89 €"',
]
""", "formatar_euros")
add("programming", "achatar_listas_aninhadas",
"""Escreve em Python a função `achatar(lst: list) -> list`, que recebe uma lista com elementos e listas aninhadas a qualquer profundidade e devolve uma lista plana com todos os elementos que não são listas, pela ordem em que aparecem. Tuplos e strings não são achatados.
Exemplos:
achatar([1, [2, [3, 4]], 5]) == [1, 2, 3, 4, 5]
achatar([[], [[]]]) == []""",
"code", True, """
def ref(lst):
    out = []
    for x in lst:
        if isinstance(x, list):
            out.extend(ref(x))
        else:
            out.append(x)
    return out

TESTS = [
    'assert achatar([1, [2, [3, 4]], 5]) == [1, 2, 3, 4, 5]',
    'assert achatar([[], [[]]]) == []',
    'assert achatar([]) == []',
    'assert achatar(["ab", ("c", "d")]) == ["ab", ("c", "d")]',
    'assert achatar([[[[[7]]]]]) == [7]',
    'assert achatar([None, [0, [False]]]) == [None, 0, False]',
    'assert achatar([1, [2], [[3], 4], [[[5]]]]) == [1, 2, 3, 4, 5]',
]
""", "achatar")

assert len(items) == 72, len(items)
with open(OUT, "w", encoding="utf-8") as f:
    for k, it in enumerate(items, 1):
        it = {"id": "rh-%03d" % k, **it}
        f.write(json.dumps(it, ensure_ascii=False) + "\n")
print("written", len(items))
