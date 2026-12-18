import json, os, re, subprocess, sys
sys.path.insert(0, os.path.dirname(__file__))
import exame as ex

AQUI = os.path.dirname(os.path.abspath(__file__)); OPS = os.path.dirname(AQUI); REPO = os.path.dirname(OPS)


def test_quotas_240_e_estratificado():
    it = ex.gerar(ex.QUOTAS, 7, "T")
    assert len(it) == 240 == sum(ex.QUOTAS.values())
    assert {t: sum(1 for i in it if i["tipo"] == t) for t in ex.QUOTAS} == ex.QUOTAS


def test_deterministico_e_semente_muda_tudo():
    a, b, c = ex.gerar(ex.QUOTAS, 1, "X"), ex.gerar(ex.QUOTAS, 1, "X"), ex.gerar(ex.QUOTAS, 2, "X")
    assert a == b and a != c


def test_correcao_por_regra():
    it = {"resposta": {"tipo": "num", "valor": 31.25, "tol": 0.01}}
    assert ex.corrigir(it, "O momento máximo é 31,25 kN·m") and not ex.corrigir(it, "62,5 kN·m")
    assert ex.corrigir({"resposta": {"tipo": "num", "valor": 10000.0, "tol": 0.005}}, "1 ha = 10.000 m²")
    t = {"resposta": {"tipo": "termo", "aceites": ["béton"]}}
    assert ex.corrigir(t, "Béton.") and not ex.corrigir(t, "bétonnière")
    j = {"resposta": {"tipo": "json", "campos": {"cidade": "Braga", "pisos": 3}}}
    assert ex.corrigir(j, 'Aqui está: {"cidade": "Braga", "pisos": 3}') and not ex.corrigir(j, '{"cidade": "Porto", "pisos": 3}')
    assert not ex.corrigir(it, "<think>31,25</think> não sei")


def test_respostas_certas_passam_todas():
    for i in ex.gerar(ex.QUOTAS, 3, "T"):
        a = i["resposta"]
        r = (str(round(a["valor"], 4)) if a["tipo"] == "num" else a["aceites"][0] if a["tipo"] == "termo" else json.dumps(a["campos"], ensure_ascii=False))
        assert ex.corrigir(i, r), i["id"]


def test_documento_longo_e_mesmo_longo_e_tem_remissao():
    d = [i for i in ex.gerar(ex.QUOTAS, 5, "T") if i["tipo"] == "documento_longo"]
    assert min(len(i["pergunta"]) for i in d) > 15000
    assert all(re.search(r"betão definido no artigo \d+\.º", i["pergunta"]) for i in d)


def test_cifra_manifesto_e_abertura_controlada(tmp_path):
    k1, k2 = tmp_path / "m.key", tmp_path / "a.key"
    man = ex.criar(str(tmp_path / "v1"), [str(k1), str(k2)])
    assert man["n"] == 240 and k1.read_bytes() == k2.read_bytes()
    enc = (tmp_path / "v1" / "exame_reservado.enc").read_bytes()
    # a cifra é um token Fernet (base64url): só letras, algarismos, "-", "_" e "=". O texto do exame (JSON com aspas,
    # espaços e acentos) não pode estar lá. Antes procurava-se b"Viga", mas em 2,5 MB de base64 aleatório essa
    # sequência aparece por acaso ~14% das vezes (falso positivo, não fuga de dados).
    assert enc[:1] == b"g" and set(enc.strip()) <= set(b"ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_=")
    assert b'"pergunta"' not in enc and "Viga".encode() + b" " not in enc
    try: ex.abrir_reservado(str(tmp_path / "v1"), str(k1), "afinar", "teste"); assert False
    except PermissionError: pass
    itens = ex.abrir_reservado(str(tmp_path / "v1"), str(k1), "decisao-final", "teste")
    assert len(itens) == 240 and len(json.load(open(tmp_path / "v1" / "manifesto.json"))["aberturas"]) == 1


def test_chave_dentro_do_repo_recusada(tmp_path):
    try: ex.criar(str(tmp_path / "v"), [os.path.join(AQUI, "chave.txt")]); assert False
    except SystemExit: pass
    assert not os.path.exists(os.path.join(AQUI, "chave.txt"))


def test_treino_router_e_destilacao_nunca_leem_o_exame():
    """Isolamento: nada do treino, da destilação, do cérebro ou do gateway lê o exame da fase 0."""
    proibido = re.compile(r"exame_reservado|ops[/.]fase0|from fase0|import exame\b|exame_desenvolvimento")
    pastas = [os.path.join(OPS, p) for p in ("treino_factual", "destilacao", "cerebro")] + [os.path.join(REPO, "aurora_unified"), os.path.join(REPO, "server")]
    culpados = []
    for p in pastas:
        for raiz, _, fs in os.walk(p):
            for f in fs:
                if f.endswith((".py", ".sh", ".json")):
                    c = os.path.join(raiz, f)
                    if proibido.search(open(c, errors="ignore").read()): culpados.append(c)
    assert not culpados, culpados
