import json, os, sys
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", "..", "aurora_unified"))
import config, kb


def _a(t): return json.loads(t.split("ACAO", 1)[1].strip())


def test_acao_formatos_do_modelo_passam_a_ter_tipo():
    assert _a(config.normalizar_acao('Olá\nACAO {"sms":{"numero":"912345678","texto":"x"}}')) == {"tipo": "sms", "numero": "912345678", "texto": "x"}
    assert _a(config.normalizar_acao('ACAO {"sms":"912345678","texto":"x"}')) == {"tipo": "sms", "numero": "912345678", "texto": "x"}
    assert _a(config.normalizar_acao('ACAO {"abrir":"https://www.construpilot.pt"}')) == {"tipo": "abrir", "url": "https://www.construpilot.pt"}
    assert _a(config.normalizar_acao('ACAO {"telefonar":"912345678"}')) == {"tipo": "telefonar", "numero": "912345678"}


def test_acao_correta_e_texto_normal_ficam_iguais():
    for t in ['ACAO {"tipo":"email","para":"a@b"}', "Bonjour !", 'Resultado {"x": 1}', "ACAO {partido"]:
        assert config.normalizar_acao(t) == t


def test_lingua_de_cumprimentos_curtos():
    assert [kb.lingua(t) for t in ["hello", "hi", "buenas tardes", "bonjour", "olá", "obrigado!"]] == ["en", "en", "es", "fr", "pt", "pt"]
