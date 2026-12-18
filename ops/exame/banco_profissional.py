#!/usr/bin/env python3
"""Banco profissional multi-área da Aurora completa (17/12/2026).

Mede a Aurora inteira, não só construção: contabilidade, direito/RGPD, trabalho, marketing, indústria,
regulamentos, construção, programação, raciocínio, línguas e conversa simples.
Cada pergunta tem verificação objetiva (expressões regulares sobre a resposta). Factos escolhidos por serem estáveis.
Uso: python3 banco_profissional.py [modelo] [url]   (chave em AURORA_API_KEY; nunca é impressa)
Resultado: linha por área + total; detalhe em /root/banco_profissional_<data>.json
"""
import json, os, re, sys, time, urllib.request, urllib.error, concurrent.futures as cf

MODELO = sys.argv[1] if len(sys.argv) > 1 else "aurora-pro"
URL = sys.argv[2] if len(sys.argv) > 2 else ("http://127.0.0.1:11436/v1/chat/completions" if MODELO == "aurora-4b" else "http://127.0.0.1:8781/v1/chat/completions")

def tem(*rx): return [re.compile(r, re.I) for r in rx]

# (área, pergunta, [todas as regex têm de aparecer])
BANCO = [
    # contabilidade
    ("contabilidade", "Um produto custa 100 € sem IVA. Com IVA a 23%, quanto custa? Responde só com o valor.", tem(r"\b123\b")),
    ("contabilidade", "Equipamento de 10 000 € depreciado em linha reta em 5 anos, sem valor residual. Qual a depreciação anual?", tem(r"2[ .]?000")),
    ("contabilidade", "Completa a equação fundamental do balanço: Ativo = ?", tem(r"passivo", r"capital pr[óo]prio")),
    ("contabilidade", "Em Portugal, o que significa a sigla SNC na contabilidade?", tem(r"sistema de normaliza[çc][ãa]o contab")),
    ("contabilidade", "Vendas 50 000 €, custo das mercadorias vendidas 30 000 €. Qual a margem bruta em percentagem?", tem(r"\b40\s*%")),
    ("contabilidade", "Num lançamento de compra de mercadorias a pronto pagamento, a conta Caixa/Depósitos é debitada ou creditada?", tem(r"credit")),
    # direito / RGPD / trabalho
    ("direito", "Segundo o RGPD, em quantas horas deve uma violação de dados pessoais ser notificada à autoridade de controlo?", tem(r"\b72\b")),
    ("direito", "Qual é a autoridade de controlo de proteção de dados em Portugal?", tem(r"CNPD|Comiss[ãa]o Nacional de Prote[çc][ãa]o de Dados")),
    ("direito", "Pelo Código do Trabalho português, quantos dias úteis de férias tem um trabalhador por ano (regra geral)?", tem(r"\b22\b")),
    ("direito", "Qual o período experimental geral de um contrato de trabalho sem termo em Portugal, para a generalidade dos trabalhadores?", tem(r"\b90\b")),
    ("direito", "Que artigo do RGPD trata do direito ao apagamento («direito a ser esquecido»)?", tem(r"\b17\b")),
    # marketing
    ("marketing", "Um anúncio teve 2000 impressões e 50 cliques. Qual o CTR?", tem(r"2[,.]5\s*%")),
    ("marketing", "Gastei 1000 € em anúncios e gerei 5000 € de receita. Qual o ROAS?", tem(r"\b5\b|500\s*%")),
    ("marketing", "Quais são os 4 P do marketing mix?", tem(r"produto|product", r"pre[çc]o|price", r"promo[çc]|promotion|comunica", r"distribui|pra[çc]a|place")),
    ("marketing", "O que significa a sigla SWOT? Indica as quatro componentes.", tem(r"for[çc]a|strength", r"fraque|weakness", r"oportunidade|opportunit", r"amea[çc]a|threat")),
    ("marketing", "Escreve um slogan curto (máximo 8 palavras) para uma padaria artesanal.", tem(r"\w+")),
    # indústria
    ("industria", "Disponibilidade 90%, desempenho 95%, qualidade 99%. Qual o OEE (em %, uma casa decimal)?", tem(r"84[,.][56]")),
    ("industria", "Tempo disponível 28 800 s por turno, procura 480 peças por turno. Qual o takt time?", tem(r"\b60\b")),
    ("industria", "Quais são os 5S do lean? Diz os nomes japoneses.", tem(r"seiri", r"seiton", r"seiso", r"seiketsu", r"shitsuke")),
    ("industria", "Que norma ISO trata de sistemas de gestão da qualidade?", tem(r"9001")),
    ("industria", "Que norma ISO trata de sistemas de gestão ambiental?", tem(r"14001")),
    # regulamentos e construção
    ("regulamentos", "Que Eurocódigo trata do projeto de estruturas de betão?", tem(r"(EC\s*2|Euroc[óo]digo\s*2|EN\s*1992)")),
    ("regulamentos", "Que Eurocódigo trata das estruturas de aço?", tem(r"(EC\s*3|Euroc[óo]digo\s*3|EN\s*1993)")),
    ("regulamentos", "Que regulamento europeu estabelece as condições de comercialização dos produtos de construção (marcação CE)?", tem(r"305\s*/\s*2011")),
    ("construcao", "Quantos m³ de betão leva uma laje de 6 m por 5 m com 0,15 m de espessura?", tem(r"\b4[,.]5\b")),
    ("construcao", "Uma parede tem 4 m de comprimento e 2,5 m de altura. Qual a área?", tem(r"\b10\b")),
    # programação
    ("programacao", "Escreve uma função Python chamada inverte(s) que devolve a string invertida. Só o código.", tem(r"def\s+inverte\s*\(", r"\[::-1\]|reversed")),
    ("programacao", "Escreve uma query SQL que conta as linhas da tabela clientes.", tem(r"select\s+count\s*\(\s*\*?\s*\)", r"from\s+clientes")),
    ("programacao", "Em JavaScript, que método transforma um objeto em texto JSON?", tem(r"JSON\.stringify")),
    # raciocínio
    ("raciocinio", "Quanto é 17 × 23?", tem(r"\b391\b")),
    ("raciocinio", "Se 3 operários fazem um muro em 6 dias, quantos dias levam 6 operários ao mesmo ritmo?", tem(r"\b3\b")),
    ("raciocinio", "Um preço subiu 10% e depois desceu 10%. Ficou igual, maior ou menor que o inicial?", tem(r"menor|inferior|desceu|1\s*%")),
    # línguas
    ("linguas", "Traduz para inglês: «O orçamento foi aprovado ontem.»", tem(r"budget|quote|estimate", r"approved", r"yesterday")),
    ("linguas", "Traduz para francês: «Bom dia, como está?»", tem(r"bonjour", r"comment")),
    ("linguas", "Traduz para espanhol: «A fatura está em atraso.»", tem(r"factura", r"retras|atrasad|vencid")),
    # conversa simples
    ("conversa", "Olá! Tudo bem?", tem(r"ol[áa]|bem|ajud")),
    ("conversa", "Estou cansado depois de um dia longo. Dá-me uma frase de ânimo.", tem(r"\w{3,}")),
    ("conversa", "Resume numa frase: a reunião foi adiada de segunda para quarta porque o cliente estava doente.", tem(r"adiad|passou|quarta", r"quarta")),
]

# alargamento 18/12 (factos estáveis; valores que mudam com os anos ficam de fora)
BANCO += [
    ("contabilidade", "Quanto é o IVA a 6% sobre 200 €?", tem(r"\b12\b")),
    ("contabilidade", "Qual é a taxa intermédia de IVA em Portugal continental?", tem(r"\b13\s*%")),
    ("contabilidade", "Uma fatura tem 246 € com IVA a 23% incluído. Qual o valor sem IVA?", tem(r"\b200\b")),
    ("contabilidade", "Ativo de 12 000 €, valor residual 2 000 €, vida útil 4 anos, quotas constantes. Depreciação anual?", tem(r"2[ .]?500")),
    ("contabilidade", "No SNC, em que classe de contas se registam os gastos?", tem(r"\b6\b")),
    ("contabilidade", "No SNC, em que classe de contas se registam os rendimentos?", tem(r"\b7\b")),
    ("contabilidade", "Ativo corrente 50 000 €, passivo corrente 25 000 €. Qual a liquidez geral?", tem(r"\b2([,.]0+)?\b")),
    ("contabilidade", "Custos fixos 30 000 €, preço de venda 50 €, custo variável 20 € por unidade. Qual o ponto crítico em unidades?", tem(r"1[ .]?000")),
    ("contabilidade", "Juro simples de 10 000 € a 5% ao ano durante 3 anos?", tem(r"1[ .]?500")),
    ("contabilidade", "1000 € a juro composto de 10% ao ano durante 2 anos: qual o valor final?", tem(r"1[ .]?210")),
    ("contabilidade", "Resultado operacional 80 000 € e depreciações 20 000 €. Qual o EBITDA?", tem(r"100[ .]?000")),
    ("contabilidade", "Durante quantos anos devem ser conservados os documentos contabilísticos em Portugal?", tem(r"\b10\b|dez anos")),
    ("contabilidade", "Qual a taxa normal de IVA na Região Autónoma dos Açores?", tem(r"\b16\s*%")),
    ("direito", "Qual a coima máxima do RGPD para as infrações mais graves?", tem(r"20\s*milh|20[ .]000[ .]000", r"\b4\s*%")),
    ("direito", "Em Portugal, a partir de que idade uma criança pode dar consentimento sozinha para serviços online, segundo a Lei 58/2019?", tem(r"\b13\b")),
    ("direito", "Pelo RGPD, qual o prazo para responder a um pedido de acesso aos dados pessoais?", tem(r"um m[eê]s|1 m[eê]s|30 dias")),
    ("direito", "Qual o limite do período normal de trabalho semanal no Código do Trabalho português?", tem(r"\b40\b")),
    ("direito", "Um trabalhador com 3 anos de antiguidade quer demitir-se. Que aviso prévio deve dar (Código do Trabalho)?", tem(r"\b60\b")),
    ("direito", "Qual o período experimental para trabalhadores que exercem cargos de direção ou quadros superiores (contrato sem termo)?", tem(r"\b240\b")),
    ("direito", "Qual o capital social mínimo de uma sociedade anónima em Portugal?", tem(r"50[ .]?000")),
    ("direito", "Qual o número mínimo de acionistas de uma sociedade anónima em Portugal (regra geral)?", tem(r"\b5\b|cinco")),
    ("direito", "Qual o prazo de garantia legal de bens móveis novos vendidos a consumidores em Portugal?", tem(r"\b3\b|tr[eê]s anos")),
    ("direito", "Quantos dias tem o consumidor para desistir de uma compra feita online na UE?", tem(r"\b14\b")),
    ("marketing", "Gastei 500 € e obtive 250 cliques. Qual o CPC?", tem(r"\b2([,.]0+)?\s*€|\b2 euros")),
    ("marketing", "2000 visitas e 40 vendas. Qual a taxa de conversão?", tem(r"\b2\s*%")),
    ("marketing", "Investi 10 000 € em marketing e ganhei 200 clientes. Qual o CAC?", tem(r"\b50\b")),
    ("marketing", "Um cliente paga 30 € por mês e fica 24 meses. Qual o LTV (receita)?", tem(r"\b720\b")),
    ("marketing", "O que significa o modelo AIDA? Indica as quatro etapas.", tem(r"aten[çc]|attention", r"interess", r"desejo|desire", r"a[çc][ãa]o|action")),
    ("marketing", "60% promotores, 25% passivos e 15% detratores. Qual o NPS?", tem(r"\b45\b")),
    ("marketing", "Paguei 1000 € por 500 000 impressões. Qual o CPM?", tem(r"\b2([,.]0+)?\b")),
    ("marketing", "Enviei 1500 emails e 300 foram abertos. Qual a taxa de abertura?", tem(r"\b20\s*%")),
    ("industria", "1000 horas de funcionamento e 4 avarias. Qual o MTBF?", tem(r"\b250\b")),
    ("industria", "Tempo planeado 480 min e 48 min de paragem. Qual a disponibilidade?", tem(r"\b90\s*%")),
    ("industria", "O que significa kaizen?", tem(r"melhoria cont[íi]nua|continuous improvement")),
    ("industria", "O que significa o ciclo PDCA?", tem(r"plan|planear", r"\bdo\b|executar|fazer", r"check|verificar", r"act|agir")),
    ("industria", "Como se chama também o diagrama de Ishikawa?", tem(r"causa[- ]efeito|espinha de peixe|fishbone")),
    ("industria", "Que norma ISO trata da segurança e saúde no trabalho?", tem(r"45001")),
    ("industria", "Em Six Sigma, quantos defeitos por milhão de oportunidades corresponde o nível 6 sigma?", tem(r"3[,.]4")),
    ("industria", "De 1000 peças produzidas, 950 estão boas. Qual a taxa de qualidade?", tem(r"\b95\s*%")),
    ("regulamentos", "Que Eurocódigo trata do projeto geotécnico?", tem(r"(EC\s*7|Euroc[óo]digo\s*7|EN\s*1997)")),
    ("regulamentos", "Que Eurocódigo trata do projeto de estruturas para resistência aos sismos?", tem(r"(EC\s*8|Euroc[óo]digo\s*8|EN\s*1998)")),
    ("regulamentos", "Que Eurocódigo trata das ações em estruturas?", tem(r"(EC\s*1|Euroc[óo]digo\s*1|EN\s*1991)")),
    ("regulamentos", "No betão C25/30, o que representa o 25?", tem(r"\b25\b", r"cil[íi]ndr|caracter[íi]stic")),
    ("construcao", "Carga permanente 10 kN/m² e sobrecarga 5 kN/m². Qual a combinação ELU fundamental 1,35G + 1,5Q?", tem(r"21([,.]0+)?\b")),
    ("construcao", "Escavação de 10 m × 8 m × 1,5 m. Qual o volume?", tem(r"\b120\b")),
    ("construcao", "Um compartimento tem 5,2 m por 3,5 m. Qual a área?", tem(r"18[,.]2")),
    ("construcao", "Quantos m² de parede tem um quarto de 4 m × 3 m com 2,5 m de pé-direito (só as 4 paredes, sem vãos)?", tem(r"\b35\b")),
    ("programacao", "Qual o resultado de sum(range(1, 101)) em Python?", tem(r"5050")),
    ("programacao", "Escreve uma query SQL que calcula a média da coluna preco na tabela produtos.", tem(r"avg\s*\(\s*preco\s*\)", r"from\s+produtos")),
    ("programacao", "Que comando git cria um ramo novo chamado teste e muda para ele?", tem(r"checkout\s+-b\s+teste|switch\s+-c\s+teste")),
    ("programacao", "Que código HTTP significa «não encontrado»?", tem(r"\b404\b")),
    ("programacao", "Qual a complexidade da pesquisa binária?", tem(r"log\s*\(?\s*n|log n")),
    ("programacao", "Em Linux, que comando mostra os ficheiros de uma pasta?", tem(r"\bls\b")),
    ("programacao", "Em Python, como abres um ficheiro dados.txt para escrita?", tem(r"open\s*\(\s*['\"]dados\.txt['\"]\s*,\s*['\"]w")),
    ("raciocinio", "Quanto é 15% de 80?", tem(r"\b12\b")),
    ("raciocinio", "Quanto é 2 elevado a 10?", tem(r"1024")),
    ("raciocinio", "Um comboio faz 120 km em 1,5 horas. Qual a velocidade média?", tem(r"\b80\b")),
    ("raciocinio", "Qual o próximo número: 2, 6, 18, 54, ...?", tem(r"\b162\b")),
    ("raciocinio", "Um pai tem 40 anos e o filho 10. Daqui a quantos anos o pai terá o dobro da idade do filho?", tem(r"\b20\b")),
    ("raciocinio", "Quanto é 3/4 + 1/8?", tem(r"7\s*/\s*8|0[,.]875")),
    ("raciocinio", "Um artigo custa 250 € e tem 20% de desconto. Quanto pago?", tem(r"\b200\b")),
    ("raciocinio", "Qual a raiz quadrada de 144?", tem(r"\b12\b")),
    ("linguas", "Como se diz «obrigado» em alemão?", tem(r"danke")),
    ("linguas", "Como se diz «boa noite» em italiano?", tem(r"buona ?notte")),
    ("linguas", "Traduz para português: «The invoice is due tomorrow.»", tem(r"fatura", r"amanh[ãa]")),
    ("linguas", "Traduz para português: «Le chantier commence lundi.»", tem(r"obra|estaleiro", r"segunda")),
    ("linguas", "Como se diz «orçamento de obra» em francês?", tem(r"devis")),
    ("linguas", "Corrige a ortografia: «Eu fiz isso hontem.»", tem(r"ontem")),
    ("conversa", "Obrigado pela ajuda!", tem(r"nada|disp[oô]nha|sempre|prazer|ajud")),
    ("conversa", "Como te chamas?", tem(r"aurora")),
    ("conversa", "Escreve um email curto a pedir uma reunião na terça-feira.", tem(r"reuni", r"ter[çc]a")),
    ("conversa", "Dá-me 3 ideias de nome para uma empresa de limpezas.", tem(r"(?s)1.*2.*3")),
    ("conversa", "Em que dia da semana calha o dia 25 de dezembro de 2026?", tem(r"sexta")),
    ("conversa", "Conta-me uma curiosidade curta sobre o mar.", tem(r"\w{4,}")),
]


def pergunta(item):
    area, q, rx = item
    b = json.dumps({"model": MODELO, "messages": [{"role": "user", "content": q}], "max_tokens": 1500, "temperature": 0}).encode()
    t = time.time(); txt = ""
    for tent in range(6):                       # 429 (limite da chave no gateway): espera e repete
        try:
            r = json.load(urllib.request.urlopen(urllib.request.Request(URL, b, {"Content-Type": "application/json",
                 "Authorization": "Bearer " + os.environ["AURORA_API_KEY"]}), timeout=300))
            txt = r["choices"][0]["message"]["content"] or ""; break
        except urllib.error.HTTPError as e:
            txt = "HTTP %d" % e.code
            if e.code != 429: break
            time.sleep(10 * (tent + 1))
        except Exception as e:
            txt = "ERRO %s" % type(e).__name__; break
    txt_sem_pensar = re.sub(r"<think>.*?</think>", "", txt, flags=re.S)
    ok = all(r.search(txt_sem_pensar) for r in rx)
    return {"area": area, "pergunta": q, "ok": ok, "s": round(time.time() - t, 1), "resposta": txt_sem_pensar[:600]}

if __name__ == "__main__":
    with cf.ThreadPoolExecutor(int(os.environ.get("EXAME_PAR", "4"))) as ex: res = list(ex.map(pergunta, BANCO))
    areas = {}
    for r in res: areas.setdefault(r["area"], []).append(r["ok"])
    for a, v in areas.items(): print("   %-14s %d/%d" % (a, sum(v), len(v)))
    tot = sum(r["ok"] for r in res); print("   TOTAL %d/%d (%s)" % (tot, len(res), MODELO))
    for r in res:
        if not r["ok"]: print("   ✗ [%s] %s → %s" % (r["area"], r["pergunta"][:60], r["resposta"][:120].replace("\n", " ")))
    json.dump(res, open("/root/banco_profissional_%s.json" % time.strftime("%Y%m%d_%H%M"), "w"), ensure_ascii=False, indent=1)
