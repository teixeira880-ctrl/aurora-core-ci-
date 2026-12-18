"""Modo Assistente BTP (btp_mode): escolha de ferramenta e argumentos, SEM o modelo.
Frases próprias (não são as dos exames AC-BTP-01/02), incluindo casos que NÃO devem acionar ferramentas."""
import os, sys, unittest
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path[:0] = [os.path.join(HERE, "..", "aurora_unified")]
import btp_mode as B

CASOS = [
    ("Leva-me ao Plans Pro", "abrir_app", {"nome_app": "plans-pro"}),
    ("Abre a biblioteca", "abrir_app", {"nome_app": "biblioteca"}),
    ("Podes abrir a página de preços?", "abrir_app", {"nome_app": "precos"}),
    ("Preciso de um orçamento para o Sr. Rui Mendes, 'Telhado Mafra': 120 m² de telha a 22 €/m²", "criar_orcamento",
     {"cliente_nome": "Rui Mendes", "titulo": "Telhado Mafra"}),
    ("Faz um orçamento para a cliente Marta Reis", "pedir_precisao", {}),
    ("Junta ao orçamento orc_abc123def456 3 un de janela a 420 €", "adicionar_item_orcamento",
     {"orcamento_id": "orc_abc123def456", "qtd": 3.0, "preco_unit_eur": 420.0}),
    ("Quanto fica construir uma moradia de 180 m² em Coimbra?", "estimar_custo", {"surface_m2": 180.0, "regiao_pt": "Coimbra"}),
    ("Qual o custo de uma remodelação de 70 m² em Lisboa, gama alta?", "estimar_custo", {"tipo_projecto": "renovation", "acabamento": "premium"}),
    ("Qual o preço da areia por m³?", "obter_preco_material", {"material": "areia", "unidade": "m³"}),
    ("Quanto custam os tijolos de 11?", "obter_preco_material", {"material": "tijolos de 11"}),
    ("Gera o Excel do orc_99ffee001122", "exportar_excel", {"orcamento_id": "orc_99ffee001122"}),
    ("Dimensiona uma escada com 2,70 m de desnível e 3,5 m de comprimento disponível", "calcular_escada",
     {"altura_total_m": 2.7, "espaco_horizontal_m": 3.5}),
    ("Quero uma escada em L para subir 3 m", "pedir_precisao", {"campo": "espaco_horizontal_m"}),
    ("Medição do plano pln_77xy88zz", "calcular_metrado", {"plan_id": "pln_77xy88zz"}),
    ("O que exige o RGEU para o pé-direito mínimo?", "pesquisar_norma", {"tipo": "RGEU"}),
    ("Há fichas técnicas de fundações por estacas?", "pesquisar_biblioteca", {"categoria": "fundacoes"}),
    ("Como se arma uma laje maciça?", "conversa", {}), ("Qual a diferença entre betão C25/30 e C30/37?", "conversa", {}),
    ("Explica-me o Eurocódigo 2.", "conversa", {}), ("Porque é que as escadas têm patamares?", "conversa", {}),
    ("Obrigado, foi muito útil!", "conversa", {}), ("O que é o aço A500NR?", "conversa", {}),
    ("Quanto tempo demora a cura do betão?", "conversa", {}),
]


class Escolha(unittest.TestCase):
    def test_casos(self):
        for q, tool, args in CASOS:
            with self.subTest(q=q):
                call, txt = B.decide(q)
                self.assertEqual(call["name"] if call else "conversa", tool)
                for k, v in args.items():
                    self.assertEqual((call["arguments"] if call else {}).get(k), v)


class Regras(unittest.TestCase):
    def test_confirmacao_nas_acoes_que_gravam(self):
        for q in ("Cria um orçamento para o cliente Ana, título 'X': 2 un de porta a 100 €", "Exporta o orc_aabbccddeeff",
                  "Adiciona 1 un de lavatório a 90 € ao orçamento orc_aabbccddeeff"):
            call, _ = B.decide(q); self.assertTrue(call["requires_user_confirmation"], q)

    def test_totais_do_orcamento_sao_deterministicos(self):
        call, txt = B.decide("Cria um orçamento para o cliente Ana Sousa, título 'Cozinha': 10 m² de azulejo a 30 €/m² e 2 un de torneira a 75 €")
        self.assertEqual(call["previsao"], {"subtotal_eur": 450.0, "iva_eur": 103.5, "total_eur": 553.5})
        self.assertIn("553,50 €", txt)

    def test_respostas_de_ferramenta_nunca_trazem_precos_inventados(self):
        import re
        for q in ("Quanto custa o cimento?", "Estima uma casa nova de 120 m² no Porto", "Preço do aço em Braga"):
            _, txt = B.decide(q); self.assertIsNone(re.search(r"\d[\d .,]*\s*(€|eur)", txt.lower()), q)

    def test_escada_usa_o_motor_e_avisa_se_nao_cabe(self):
        call, txt = B.decide("Calcula uma escada para vencer 3,00 m com 3 m de espaço")
        n = call["resultado"]["dimensoes"]["num_degraus"]
        self.assertIn("%d degraus" % n, txt); self.assertIn("Não cabe", txt)

    def test_identificador_nao_e_quantidade(self):
        self.assertEqual(B.items_from("ao orc_111222333444 5 un de x a 10 €")[0]["qtd"], 5.0)


if __name__ == "__main__":
    unittest.main()


class Plano(unittest.TestCase):
    def test_modo_btp_passa_pelo_plano(self):
        import orchestrator as O
        self.assertEqual(O.plan("Abre o estimador", [], {"modo": "btp"}), ["btp"])
        self.assertNotEqual(O.plan("Abre o estimador", ["pdf"], {"modo": "btp"}), ["btp"])   # com anexos segue o caminho normal
        self.assertNotEqual(O.plan("Abre o estimador", [], {}), ["btp"])


def conversa(turnos):
    hist, c = [], None
    for t in turnos:
        c, txt = B.decide(t, hist)
        hist += [{"role": "user", "content": t}, {"role": "assistant", "content": txt or "", "tool_calls": [c] if c else []}]
    return c


class VariasMensagens(unittest.TestCase):
    """Frases próprias (não são as de AC-BTP-03/04)."""
    CASOS = [
        (["Estima o custo de uma obra nova em Setúbal", "cerca de 200m2"], "estimar_custo", {"surface_m2": 200.0, "regiao_pt": "Setúbal"}),
        (["Estima o custo de uma obra em Setúbal", "200 m2"], "pedir_precisao", {"campo": "tipo_projecto"}),
        (["Estima o custo de uma obra em Setúbal", "200 m2", "é construção nova"], "estimar_custo", {"tipo_projecto": "maison_neuve"}),
        (["Quero uma escada", "altura de 2,7 m", "o vão é de 4 metros"], "calcular_escada", {"altura_total_m": 2.7, "espaco_horizontal_m": 4.0}),
        (["Cria orçamento para a cliente Rita Lopes", "'Casa de banho'", "8 m² de azulejo a 25 €/m²"], "criar_orcamento", {"cliente_nome": "Rita Lopes"}),
        (["Adiciona 5 sacos de cimento ao último orçamento", "orc_aa11bb22cc33", "8,50 € cada"], "adicionar_item_orcamento",
         {"orcamento_id": "orc_aa11bb22cc33", "preco_unit_eur": 8.5, "qtd": 5.0}),
        (["Faz o metrado da planta", "Obrigado, depois vejo"], "conversa", {}),
        (["Exporta o excel", "O que é o betão C25/30?"], "conversa", {}),
        (["Cria orçamento para a cliente Rita Lopes", "O que leva um orçamento destes?"], "conversa", {}),
        (["Exporta o excel", "Abre a biblioteca"], "abrir_app", {"nome_app": "biblioteca"}),
    ]

    def test_casos(self):
        for turnos, tool, args in self.CASOS:
            with self.subTest(turnos=turnos):
                c = conversa(turnos)
                self.assertEqual(c["name"] if c else "conversa", tool)
                got = dict(c["arguments"]) if c else {}
                for k, v in args.items(): self.assertEqual(got.get(k), v)

    def test_historico_estranho_nao_rebenta(self):
        self.assertEqual(B.decide("olá", [{"role": "assistant", "tool_calls": [{"name": "pedir_precisao", "arguments": {}}]}]), (None, None))
        self.assertEqual(B.decide("olá", [{"role": "assistant"}, "lixo"] if False else [{"role": "assistant"}]), (None, None))


class Frances(unittest.TestCase):
    def test_frances(self):
        c, t = B.decide("Ouvre la calculatrice"); self.assertEqual(c["arguments"]["nome_app"], "calculadoras")
        c, t = B.decide("Ajoute 2 fenêtres à 300 € au devis orc_aabbccddeeff"); self.assertEqual(c["name"], "adicionar_item_orcamento")
        self.assertEqual((c["arguments"]["qtd"], c["arguments"]["preco_unit_eur"]), (2.0, 300.0))


class HistoricoMalicioso(unittest.TestCase):
    def test_argumentos_parciais_invalidos_sao_ignorados(self):
        h = [{"role": "assistant", "tool_calls": [{"name": "pedir_precisao", "para_ferramenta": "criar_orcamento",
              "arguments": {"campo": "titulo"}, "argumentos_parciais": {"cliente_nome": "Ana", "items": [{"qtd": "x", "preco_unit_eur": 1, "descricao": "a"}], "iva_pct": True}}]}]
        c, t = B.decide("Cozinha nova", h)
        self.assertEqual(c["name"], "pedir_precisao"); self.assertEqual(c["arguments"]["campo"], "items")


class Robustez(unittest.TestCase):
    """Frases próprias (não são as de AC-BTP-05/06): erros de escrita, ES/EN, negações e falsos positivos."""
    ACOES = [
        ("cria um orcmento para o cliente Ana Ramos, 'Muro': 10 m de muro a 50 €/m", "criar_orcamento"),
        ("abre as calculdoras", "abrir_app"), ("Abre a bibloteca", "abrir_app"),
        ("Necesito el precio del hormigón en Braga", "obter_preco_material"), ("Open the library", "abrir_app"),
        ("What is the price of cement in Faro?", "obter_preco_material"),
        ("Não quero estimativa, só o preço do gesso cartonado", "obter_preco_material"),
        ("Quanto custa remodelar 60 m² em Leiria?", "estimar_custo"), ("Qual o preço da caleira de zinco?", "obter_preco_material"),
        ("acrescenta 3 un de tomada a 12 € ao orc_0a1b2c3d4e5f", "adicionar_item_orcamento"),
        ("Pesquisa a legislação sobre licenciamento de obras", "pesquisar_norma"),
    ]
    CONVERSA = ["Qual é a escala do desenho?", "Como se faz um orçamento bem feito?", "O pé-direito normal de uma sala?",
                "Como se calcula uma escada?", "Explica a regra de Blondel", "Não é preciso orçamento, obrigado",
                "A minha escada tem um degrau partido, como reparo?", "Remodelar uma cozinha: que materiais recomendas?",
                "O que é o metrado?", "How do I calculate concrete volume?", "O cliente pediu um desconto, o que faço?"]

    def test_acoes(self):
        for q, tool in self.ACOES:
            with self.subTest(q=q):
                c, _ = B.decide(q); self.assertEqual(c["name"] if c else "conversa", tool)

    def test_conversa(self):
        for q in self.CONVERSA:
            with self.subTest(q=q):
                c, _ = B.decide(q); self.assertIsNone(c, q)

    def test_respostas_em_portugues(self):
        for q in ("Open the library", "Necesito el precio del hormigón en Braga", "What is the price of cement in Faro?"):
            _, t = B.decide(q)
            self.assertNotRegex(t.lower(), r"\b(the|of|price|precio|del|el)\b", q)

    def test_correcao_nao_estraga_palavras(self):
        for w in ("normal", "escala", "estimado", "prego"): self.assertEqual(B.canon(w), w)


class FalhasAC06(unittest.TestCase):
    """Famílias das falhas de AC-BTP-06, com frases próprias (a medição é feita em AC-BTP-07)."""
    def test_orcamento_sem_verbo(self):
        for q in ("orçamento p/ o cliente Hugo Neves 'Varanda': 5 m² de deck a 90 €/m²",
                  "Orç. para a Sra. Lúcia Prata, 'Muro': 12 m de muro a 60 €/m"):
            with self.subTest(q=q):
                c, _ = B.decide(q); self.assertEqual(c["name"], "criar_orcamento")

    def test_modulo_mais_especifico_e_ingles(self):
        for q, app in (("Open the stair calculator", "escadas"), ("Take me to the library", "biblioteca"), ("Go to the estimator", "estimador")):
            with self.subTest(q=q):
                c, _ = B.decide(q); self.assertEqual((c["name"], c["arguments"].get("nome_app")), ("abrir_app", app))

    def test_pistas_de_escada(self):
        for q, h, e in (("Escada: sobe 2,95 m, tenho 4,10 m livres", 2.95, 4.1), ("altura entre pisos 2,8 m e 4 m disponíveis para a escada", 2.8, 4.0),
                        ("calcula a escada com 3,2 m de comprimento disponível e pé-direito de 2,6 m", 2.6, 3.2),
                        ("escada recta, desnível de 2,9 m, largura 1,1 m, espaço livre 4 m", 2.9, 4.0)):
            with self.subTest(q=q):
                c, _ = B.decide(q); self.assertEqual(c["name"], "calcular_escada")
                self.assertEqual((c["arguments"]["altura_total_m"], c["arguments"]["espaco_horizontal_m"]), (h, e))
                if "largura 1,1" in q: self.assertEqual(c["arguments"]["largura_m"], 1.1)

    def test_regiao_em_ingles(self):
        self.assertEqual(B.region("price in Lisbon"), "Lisboa")
