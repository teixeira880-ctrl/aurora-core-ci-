import os, sys
sys.path.insert(0, os.path.dirname(__file__))
import estatistica as e


def test_mcnemar_simetrico_e_sem_diferenca():
    a = [True, False] * 50
    r = e.mcnemar(a, a)
    assert r["b"] == r["c"] == 0 and r["p"] == 1.0


def test_mcnemar_valor_conhecido():
    # b=0, c=6 → p = 2/2^6 = 0.03125
    a = [False] * 6 + [True] * 10; b = [True] * 16
    assert abs(e.mcnemar(a, b)["p"] - 0.03125) < 1e-12


def test_pares_incompletos_recusados():
    try: e.mcnemar([True], [True, False]); assert False
    except ValueError: pass


def test_holm():
    r = e.holm({"calculo": 0.01, "json": 0.04, "texto": 0.03})
    assert r["calculo"][1] and not r["json"][1] and not r["texto"][1]
    assert abs(r["calculo"][0] - 0.03) < 1e-12


def test_tamanho_amostra_240_chega_para_10_pontos():
    assert e.tamanho_amostra(0.30, 0.10) <= 240 and e.tamanho_amostra(0.25, 0.10) <= 200


def test_regra_de_falha():
    ctrl = [False] * 60 + [True] * 180
    cand = [True] * 240
    assert e.decisao(ctrl, cand)["entra"]
    cand2 = [True] * 10 + [False] * 50 + [True] * 180   # +10 respostas só = 4 pontos
    assert not e.decisao(ctrl, cand2)["entra"]
