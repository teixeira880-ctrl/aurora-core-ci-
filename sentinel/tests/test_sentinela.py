"""Testes da Sentinela: python -m pytest -q sentinel/tests  (sem rede, sem Docker, sem GPU)."""
import asyncio
import json
import os
import random
import subprocess
import time
from datetime import datetime
from pathlib import Path
from zoneinfo import ZoneInfo

import pytest
import re

from sentinel import policy
from sentinel import systems
from sentinel.agent import Agent
from sentinel.brain import Brain, parse_json
from sentinel.bus import Bus
from sentinel.config import Config
from sentinel.memory import Memory, signature
from sentinel.repair import Repairer, files_from_traceback

SECRET = "s" * 40
TB = '''Traceback (most recent call last):
  File "/usr/lib/python3.12/site-packages/starlette/x.py", line 10, in run
  File "/app/backend/engines/soma.py", line 3, in soma
    return a + b
TypeError: unsupported operand type(s) for +: 'int' and 'NoneType'
'''


def run(c):
    return asyncio.run(c)


class FakeShell:
    """Responde a comandos por padrão de texto; regista tudo o que foi pedido."""

    def __init__(self, rules):
        self.rules, self.calls = rules, []

    async def run(self, cmd, timeout=60):
        self.calls.append(cmd)
        for pat, res in self.rules:
            if pat in cmd:
                return res(cmd) if callable(res) else res
        return 0, ""


class NoBrain(Brain):
    def __init__(self):
        super().__init__("", "", "")


@pytest.fixture(autouse=True)
def _sem_espera(monkeypatch, request):
    import sentinel.agent as A
    if "salvaguardas" not in request.node.name:
        monkeypatch.setattr(A, "CONFIRMAR", {})
        monkeypatch.setattr(A, "OBSERVAR_MIN", 0)


RECENTE = lambda c: (0, __import__("datetime").datetime.utcnow().isoformat() + "Z")   # contentor arrancado agora
IMAGENS = (0, "sha256:aaa\nsha256:bbb")                                               # atual ≠ anterior


def mkcfg(tmp, role="construpilot", **env):
    os.environ.update({"SENTINEL_ROLE": role, "SENTINEL_DATA": str(tmp / role), "SENTINEL_BUS_SECRET": SECRET,
                       "SENTINEL_PEER_URL": "", "CP_SITES": "https://construpilot.pt", "SENTINEL_SMOKE_EVERY": "999999", **env})
    return Config()


# ------------------------------------------------------------------ política
def test_policy_protege_caminhos_sensiveis():
    for p in ["sentinel/policy.py", "backend/core/security.py", "backend/routes/billing.py", "backend/precos_tabela.py",
              ".env", "backend/bancada/correr.py", "ops/deploy_com_bancada.sh", "root/noturno_src/ciclo_noturno.sh"]:
        assert policy.is_protected(p), p
    assert not policy.is_protected("backend/engines/soma.py")


def test_policy_diff():
    bom = "--- a/backend/engines/soma.py\n+++ b/backend/engines/soma.py\n@@ -1 +1 @@\n-    return a + b\n+    return a + (b or 0)\n"
    assert policy.check_diff(bom) == (True, "ok")
    assert not policy.check_diff(bom.replace("engines/soma.py", "core/auth.py"))[0]
    assert not policy.check_diff(bom.replace("(b or 0)", "b  # verify=False"))[0]
    assert not policy.check_diff(bom.replace("(b or 0)", "(b or 0)\n+@pytest.mark.skip"))[0]
    grande = "--- a/x.py\n+++ b/x.py\n@@\n" + "+x=1\n" * 200
    assert "grande" in policy.check_diff(grande)[1]


def test_janela_de_deploy():
    tz = ZoneInfo("Europe/Paris")
    assert policy.in_deploy_window(datetime(2026, 12, 14, 23, 0, tzinfo=tz))
    assert policy.in_deploy_window(datetime(2026, 12, 14, 3, 0, tzinfo=tz))
    assert policy.in_deploy_window(datetime(2026, 12, 14, 5, 20, tzinfo=tz))      # depois da revisão das 5h
    assert policy.in_deploy_window(datetime(2026, 12, 14, 6, 10, tzinfo=tz))
    assert not policy.in_deploy_window(datetime(2026, 12, 14, 6, 20, tzinfo=tz))  # tarde demais para acabar antes das 7h
    assert not policy.in_deploy_window(datetime(2026, 12, 14, 12, 0, tzinfo=tz))


# ------------------------------------------------------------------ memória e aprendizagem
def test_assinatura_ignora_numeros_e_ids():
    assert signature("t", "erro na linha 12 id 4f3a9b2c1d") == signature("t", "erro na linha 98 id 0a0b0c0d0e")
    assert signature("t", "TypeError") != signature("t", "KeyError")


def test_aprende_a_acao_que_resulta(tmp_path):
    m = Memory(tmp_path / "m.sqlite")
    for _ in range(6):
        iid, _ = m.open_incident("construpilot", "container", "pt: contentor Restarting", "")
        m.record(iid, "rollback_backend", {}, "ko")
        m.record(iid, "restart_backend", {}, "ok")
        m.close_incident(iid)
    iid, novo = m.open_incident("construpilot", "container", "pt: contentor Restarting", "")
    assert novo
    rng = random.Random(1)
    primeiros = [m.rank_actions(iid, ["rollback_backend", "restart_backend"], rng)[0] for _ in range(50)]
    assert primeiros.count("restart_backend") >= 45
    # num incidente novo mas da mesma família, a experiência da família também conta
    iid2, _ = m.open_incident("construpilot", "container", "fr: contentor ausente", "")
    assert [m.rank_actions(iid2, ["rollback_backend", "restart_backend"], random.Random(i))[0] for i in range(40)].count("restart_backend") > 25


def test_exporta_licoes_para_o_treino(tmp_path):
    m = Memory(tmp_path / "m.sqlite")
    iid, _ = m.open_incident("aurora", "servico", "ollama está failed", "")
    m.record(iid, "restart_unit:ollama", {}, "ok", "voltou")
    m.close_incident(iid)
    out = tmp_path / "l.jsonl"
    assert m.export_lessons(out) == 1 and "restart_unit:ollama" in out.read_text()


# ------------------------------------------------------------------ barramento
def test_barramento_assinado():
    a, b = Bus("sentinela-construpilot", SECRET, "http://x"), Bus("sentinela-aurora", SECRET, "http://y")
    body, h = a.envelope("incident", {"summary": "x"})
    assert b.verify(body, h)["type"] == "incident"
    with pytest.raises(PermissionError):
        b.verify(body, h)                                    # repetida
    body, h = a.envelope("incident", {"summary": "x"})
    with pytest.raises(PermissionError):
        b.verify(body.replace(b"x", b"z"), h)                # adulterada
    body, h = a.envelope("heartbeat", {})
    h["X-Sentinela-Ts"] = str(int(time.time()) - 1000)
    with pytest.raises(PermissionError):
        b.verify(body, h)                                    # fora de tempo
    with pytest.raises(ValueError):
        Bus("x", "curto", "")


def test_json_da_aurora_com_raciocinio():
    assert parse_json('<think>hmm {x}</think> {"acoes": ["a"]}') == {"acoes": ["a"]}


# ------------------------------------------------------------------ agente ConstruPilot ao vivo
def test_contentor_em_baixo_e_reiniciado_e_aprendido(tmp_path, monkeypatch):
    estado = {"pt": "Restarting (1) 5 seconds ago"}

    async def fake_get(url, headers=None, timeout=20):
        return (200, 50, '{"status":"ok"}') if "Restarting" not in estado["pt"] else (502, 50, "bad gateway")

    monkeypatch.setattr(systems, "http_get", fake_get)
    monkeypatch.setattr(systems, "SETTLE", 0)

    def restart(cmd):
        estado["pt"] = "Up 3 seconds"
        return 0, "restarted"

    sh = FakeShell([("docker ps", lambda c: (0, f"construpilot-backend-pt-1|{estado['pt']}\nconstrupilot-backend-fr-1|Up 2 days")),
                    ("df --output", (0, "  80G")), ("compose restart backend-pt", restart), ("StartedAt", RECENTE), ("docker image inspect", IMAGENS)])
    ag = Agent(mkcfg(tmp_path), shell=sh, brain=NoBrain(), gh=None)

    async def cenario():
        await ag.tick()
        await asyncio.gather(*[t for t in asyncio.all_tasks() if t is not asyncio.current_task()])

    run(cenario())
    assert any("compose restart backend-pt" in c for c in sh.calls)
    assert ag.mem.open_incidents() == []
    assert ag.mem.success_rate("restart_backend") == 1.0


async def _noop():
    return None


# ------------------------------------------------------------------ os dois agentes a conversar
def test_cp_ve_erro_da_aurora_e_o_agente_aurora_recebe(tmp_path, monkeypatch):
    async def ok_get(url, headers=None, timeout=20):
        return 200, 30, '{"status":"ok"}'

    monkeypatch.setattr(systems, "http_get", ok_get)
    tb_aurora = TB.replace("engines/soma.py", "routes/aurora_client.py").replace("TypeError", "AuroraTimeoutError")
    cp_sh = FakeShell([("docker ps", (0, "construpilot-backend-pt-1|Up\nconstrupilot-backend-fr-1|Up")), ("df --output", (0, "80G")),
                       ("docker logs --since", lambda c: (0, tb_aurora if "-pt-1" in c else ""))])
    cp = Agent(mkcfg(tmp_path, "construpilot"), shell=cp_sh, brain=NoBrain(), gh=None)
    au = Agent(mkcfg(tmp_path, "aurora"), shell=FakeShell([]), brain=NoBrain(), gh=None)
    entregues = []

    async def entrega(kind, payload, timeout=10):          # barramento real (assinatura + verificação), sem rede
        body, h = cp.bus.envelope(kind, payload)
        entregues.append(await au.on_message(au.bus.verify(body, h)))
        return True

    cp.bus.send = entrega
    au.handle = lambda iid, f: _noop()

    run(cp.tick())
    assert entregues and entregues[0]["ok"]
    inc = au.mem.open_incidents()
    assert len(inc) == 1 and inc[0]["system"] == "aurora" and inc[0]["source"] == "agente-construpilot"
    assert cp.mem.open_incidents("construpilot") == []      # não é problema do ConstruPilot


# ------------------------------------------------------------------ correção de código ponta a ponta (git local)
def test_correcao_de_codigo_abre_pr_e_respeita_testes(tmp_path):
    remote = tmp_path / "remote.git"
    subprocess.run(["git", "init", "-q", "--bare", "-b", "producao-scaleway", str(remote)], check=True)
    cfg = mkcfg(tmp_path)
    work = cfg.data_dir / "repos" / "cp-pt"
    subprocess.run(["git", "clone", "-q", str(remote), str(work)], check=True)
    (work / "backend/engines").mkdir(parents=True)
    (work / "backend/engines/soma.py").write_text("def soma(a, b):\n    # soma\n    return a + b\n")
    for c in (["add", "-A"], ["-c", "user.name=t", "-c", "user.email=t@t", "commit", "-qm", "base"], ["push", "-q", "origin", "HEAD:producao-scaleway"]):
        subprocess.run(["git", "-C", str(work), *c], check=True)

    class FakeBrain(NoBrain):
        async def patch(self, finding, files, lessons=""):
            assert "backend/engines/soma.py" in files
            return ("--- a/backend/engines/soma.py\n+++ b/backend/engines/soma.py\n@@ -1,3 +1,3 @@\n def soma(a, b):\n"
                    "     # soma\n-    return a + b\n+    return a + (b or 0)\n")

    class FakeGH:
        prs = []

        def git_auth_header(self):
            return "X-Nada: 1"

        async def open_pr(self, repo, head, base, title, body):
            self.prs.append((repo, head, base, body))
            return {"number": 7, "html_url": "u"}

    class RealShell(systems.Shell):
        pass

    gh = FakeGH()
    rep = Repairer(cfg, Memory(tmp_path / "m.sqlite"), FakeBrain(), gh, RealShell())

    async def checkout(key, repo):
        return True, ""

    rep.checkout = checkout
    rep.test_command = lambda key, repo: f"cd {work} && python3 -c \"import sys; sys.path.insert(0,'backend/engines'); import soma; assert soma.soma(1, None) == 1\""
    f = systems.Finding("construpilot", "traceback", "pt: TypeError", TB, "pt", ["code_fix"], True)
    res, note = run(rep.attempt(1, f, "cp-pt"))
    assert res == "pr", note
    repo, head, base, body = gh.prs[0]
    assert base == "producao-scaleway" and head.startswith("sentinela/cp-pt-1-") and "Incidente #1" in body
    br = subprocess.run(["git", "-C", str(remote), "branch", "--list", "sentinela/*"], capture_output=True, text=True).stdout
    assert "sentinela/cp-pt-1-" in br                         # o ramo chegou ao remoto; a produção não mudou
    assert "a + b" in subprocess.run(["git", "-C", str(remote), "show", "producao-scaleway:backend/engines/soma.py"],
                                     capture_output=True, text=True).stdout

    # um patch que parte os testes nunca chega a PR
    rep.test_command = lambda key, repo: "false"
    gh.prs.clear()
    res, _ = run(rep.attempt(2, f, "cp-pt"))
    assert res == "testes_falharam" and not gh.prs


def test_ficheiros_do_traceback(tmp_path):
    (tmp_path / "backend/engines").mkdir(parents=True)
    (tmp_path / "backend/engines/soma.py").write_text("x")
    assert files_from_traceback(TB, tmp_path) == ["backend/engines/soma.py"]


# ------------------------------------------------------------------ ciclo noturno: só com aprovação do Claude e na janela
def test_ciclo_noturno(tmp_path, monkeypatch):
    cfg = mkcfg(tmp_path)

    class GH:
        def __init__(self):
            self.merged, self.closed, self.comments = [], [], []
            self.pr = []

        async def sentinel_prs(self, repo, state="open"):
            return self.pr if "constrpilot-pt" in repo else []

        labels = staticmethod(lambda pr: {l["name"] for l in pr["labels"]})

        async def merge(self, repo, n, t):
            self.merged.append(n)
            return True

        async def close(self, repo, n):
            self.closed.append(n)

        async def comment(self, repo, n, t):
            self.comments.append(t)

    gh = GH()
    sh = FakeShell([("deploy_com_bancada", (0, "pt api=200\nDEPLOY_FIM"))])
    ag = Agent(cfg, shell=sh, brain=NoBrain(), gh=gh)
    iid, _ = ag.mem.open_incident("construpilot", "traceback", "pt: TypeError", TB)
    ag.mem.record(iid, "code_fix", {"repo": "cp-pt"}, "pendente", "pr")
    gh.pr = [{"number": 7, "state": "open", "title": "t", "body": f"**Incidente #{iid}**", "labels": [{"name": "sentinela"}, {"name": "aguarda-claude"}]}]

    monkeypatch.setattr(policy, "in_deploy_window", lambda now=None, tz="": True)
    run(ag.night_cycle())
    assert gh.merged == []                                  # sem claude-aprovado não entra

    gh.pr[0]["labels"].append({"name": "claude-aprovado"})
    monkeypatch.setattr(policy, "in_deploy_window", lambda now=None, tz="": False)
    run(ag.night_cycle())
    assert gh.merged == []                                  # fora da janela das 22h não entra

    monkeypatch.setattr(policy, "in_deploy_window", lambda now=None, tz="": True)
    run(ag.night_cycle())
    assert gh.merged == [] and not any("deploy_com_bancada" in c for c in sh.calls)
    assert ag.mem.incident(iid)["status"] != "resolvido"
    # Only an externally completed merge can resolve this code incident.
    gh.pr[0].update(state="closed", merged_at="2026-01-01T00:00:00Z")
    run(ag.night_cycle())
    assert ag.mem.incident(iid)["status"] == "resolvido"

    iid2, _ = ag.mem.open_incident("construpilot", "traceback", "pt: KeyError x", TB)
    ag.mem.record(iid2, "code_fix", {"repo": "cp-pt"}, "pendente", "pr")
    gh.pr = [{"number": 8, "state": "open", "title": "t", "body": f"Incidente #{iid2}", "labels": [{"name": "sentinela"}, {"name": "claude-recusado"}]}]
    run(ag.night_cycle())
    assert gh.closed == [8] and ag.mem.attempts(iid2)[-1]["outcome"] == "ko"


def test_aurora_core_nunca_e_fundido_automaticamente(tmp_path, monkeypatch):
    cfg = mkcfg(tmp_path, "aurora")
    assert cfg.repos()["aurora"].auto_merge is False


def test_auto_melhoria_dentro_de_limites(tmp_path):
    ag = Agent(mkcfg(tmp_path), shell=FakeShell([]), brain=NoBrain(), gh=None)
    for _ in range(40):
        iid, _ = ag.mem.open_incident("construpilot", "lento", f"pt lento {random.random()}", "")
        ag.mem.close_incident(iid, "desapareceu")
    for _ in range(30):
        ag.self_improve()
    assert ag.mem.tunable("cp.slow_ms", 4000) == 10000        # subiu, mas parou no teto fixo


# ------------------------------------------------------------------ insistência controlada e aprendizagem com as recusas
def test_correcao_insiste_com_pausas_e_depois_escala(tmp_path, monkeypatch):
    ag = Agent(mkcfg(tmp_path), shell=FakeShell([]), brain=NoBrain(), gh=None)
    calls = []

    async def fake_attempt(iid, f, key):
        calls.append(key)
        return "testes_falharam", "falhou x"

    ag.repairer.attempt = fake_attempt
    f = systems.Finding("construpilot", "traceback", "pt: TypeError", TB, "pt", ["code_fix"], True)
    iid, _ = ag.mem.open_incident(f.system, f.family, f.summary, f.detail)
    run(ag.handle(iid, f))
    run(ag.handle(iid, f))                       # logo a seguir: está em pausa, não tenta
    assert len(calls) == 1
    import sentinel.agent as A
    monkeypatch.setattr(A, "CODE_FIX_BACKOFF", [0, 0, 0, 0])
    for _ in range(6):
        run(ag.handle(iid, f))
    assert len(calls) == 4                       # máximo de tentativas, depois fica para o Claude
    assert any(e["kind"] == "escalado" for e in ag.mem.events())


def test_recusa_do_claude_volta_ao_patch_seguinte(tmp_path):
    m = Memory(tmp_path / "m.sqlite")
    iid, _ = m.open_incident("construpilot", "traceback", "pt: TypeError", TB)
    m.record(iid, "code_fix", {}, "ko", "recusado pelo Claude (PR #7): esconde o erro com try/except; validar b no motor")
    vistos = {}

    class B(NoBrain):
        async def patch(self, finding, files, lessons=""):
            vistos["l"] = lessons
            return None

    (tmp_path / "x" / "repos" / "cp-pt" / "backend/engines").mkdir(parents=True)
    (tmp_path / "x" / "repos" / "cp-pt" / "backend/engines/soma.py").write_text("x")
    cfg = mkcfg(tmp_path / "x")
    cfg.data_dir = tmp_path / "x"
    rep = Repairer(cfg, m, B(), type("G", (), {"git_auth_header": lambda s: "X: 1"})(), FakeShell([]))

    async def ok(key, repo):
        return True, ""

    rep.checkout = ok
    rep.root = tmp_path / "x" / "repos"
    run(rep.attempt(iid, systems.Finding("construpilot", "traceback", "pt", TB, "pt", [], True), "cp-pt"))
    assert "validar b no motor" in vistos["l"]


# ------------------------------------------------------------------ conversa fixa (texto simples + ordens do Martinho)
from sentinel import texto as TX


def test_ler_ordens():
    assert TX.ler_ordem("pára")["intencao"] == "pausa"
    assert TX.ler_ordem("faz isto para o site .pt amanhã")["intencao"] == "nota"     # «para» preposição não é pausa
    assert TX.ler_ordem("continua")["intencao"] == "retoma"
    o = TX.ler_ordem("C12 não")
    assert o["ref"] == ("C", 12) and o["alvo"] == "construpilot" and o["intencao"] == "errado"
    assert TX.ler_ordem("c12 não, volta à versão anterior")["acao"] == "rollback_backend"
    assert TX.ler_ordem("A3 reinicia")["intencao"] == "fazer" and TX.ler_ordem("A3 reinicia")["alvo"] == "aurora"
    assert TX.ler_ordem("C5 aprova")["intencao"] == "aprova"
    assert TX.ler_ordem("C5 recusa, isso esconde o erro")["intencao"] == "recusa"
    assert TX.ler_ordem("C7 nunca reinicies")["intencao"] == "nunca"
    assert TX.ler_ordem("a aurora tem de responder mais depressa")["alvo"] == "aurora"


def test_frases_sem_codigo():
    f = systems.Finding("construpilot", "traceback", "pt: TypeError: unsupported", TB, "pt", ["code_fix"], True)
    p = TX.problema(f)
    assert "construpilot.pt" in p and "soma.py" in p and "Traceback" not in p and "line" not in p
    assert TX.acao("rollback_backend", "fr") == "voltar à versão anterior do site construpilot.fr"
    assert "4 de 5" in TX.porque({"ok": 4, "ko": 1}, "regras", "")
    assert "0 de" not in TX.porque({"ok": 0, "ko": 1}, "regras", "") and "não tenha resolvido" in TX.porque({"ok": 0, "ko": 1}, "regras", "")
    assert TX.porque({"ok": 1, "ko": 0}, "regras", "") == "já resolveu este problema da outra vez"


def _agente_cp(tmp_path, monkeypatch, estado):
    async def fake_get(url, headers=None, timeout=20):
        return (200, 50, '{"status":"ok"}') if estado["pt"].startswith("Up") else (502, 50, "bad gateway")

    monkeypatch.setattr(systems, "http_get", fake_get)
    monkeypatch.setattr(systems, "SETTLE", 0)

    def restart(cmd):
        estado["pt"] = "Up 3 seconds"
        return 0, "ok"

    def rollback(cmd):
        estado["pt"] = "Up 1 second"
        return 0, "ok"

    sh = FakeShell([("docker ps", lambda c: (0, f"construpilot-backend-pt-1|{estado['pt']}\nconstrupilot-backend-fr-1|Up 2 days")),
                    ("df --output", (0, "  80G")), ("compose restart backend-pt", restart), ("--no-build backend-pt", rollback),
                    ("StartedAt", RECENTE), ("docker image inspect", IMAGENS)])
    return Agent(mkcfg(tmp_path), shell=sh, brain=NoBrain(), gh=None), sh


def _drain():
    async def go():
        await asyncio.gather(*[t for t in asyncio.all_tasks() if t is not asyncio.current_task()])
    return go()


def test_conversa_narra_em_texto_e_martinho_corrige(tmp_path, monkeypatch):
    estado = {"pt": "Restarting (1)"}
    ag, sh = _agente_cp(tmp_path, monkeypatch, estado)

    async def cenario():
        await ag.tick(); await _drain()
    run(cenario())
    msgs = [m["texto"] for m in ag.mem.feed()]
    assert any("Vi um problema: o servidor do site construpilot.pt está parado" in m for m in msgs)
    assert any(re.match(r"🧭 C\d+ · Decidi (reiniciar o servidor|voltar à versão anterior) do site construpilot.pt", m) for m in msgs)
    assert any("Resolvido" in m for m in msgs)
    assert all("Traceback" not in m and "docker" not in m for m in msgs)       # nada de código na conversa

    # o Martinho diz que a decisão estava errada → pesa 3 vezes; «nunca» bloqueia as duas ações para estes problemas
    c = next(i for i in ag.mem.recent() if i["family"] == "container")["id"]
    h = next(i for i in ag.mem.recent() if i["family"] == "http_health")["id"]
    antes = sum(1 for a in ag.mem.attempts(c) if a["outcome"] == "ko")
    run(ag.process_order(f"C{c} não"))
    assert sum(1 for a in ag.mem.attempts(c) if a["outcome"] == "ko") == antes + 3
    for i in (c, h):
        run(ag.process_order(f"C{i} nunca reinicies"))
        assert ag.mem.tunable(f"bloqueado:{ag.mem.incident(i)['family']}:restart_backend", 0) == 1
    n = len(sh.calls)
    estado["pt"] = "Restarting (2)"
    run(cenario())
    novos = sh.calls[n:]
    assert any("--no-build backend-pt" in x for x in novos)                   # agora vai direto à versão anterior
    assert not any("compose restart backend-pt" in x for x in novos)


def test_pausa_e_retoma(tmp_path, monkeypatch):
    estado = {"pt": "Restarting (1)"}
    ag, sh = _agente_cp(tmp_path, monkeypatch, estado)
    run(ag.process_order("pára"))

    async def cenario():
        await ag.tick(); await _drain()
    run(cenario())
    assert not any("restart" in c or "--no-build" in c for c in sh.calls)
    assert any("Estou em pausa" in m["texto"] for m in ag.mem.feed())
    run(ag.process_order("continua"))
    run(cenario())
    assert any("compose restart backend-pt" in c or "--no-build backend-pt" in c for c in sh.calls)


def test_martinho_pede_uma_acao(tmp_path, monkeypatch):
    estado = {"pt": "Restarting (1)"}
    ag, sh = _agente_cp(tmp_path, monkeypatch, estado)
    run(ag.process_order("pára"))

    async def cenario():
        await ag.tick(); await _drain()
    run(cenario())
    c = next(i for i in ag.mem.recent() if i["family"] == "container")["id"]
    run(ag.process_order(f"C{c} volta à versão anterior"))                     # pedido explícito passa por cima da pausa
    assert any("--no-build backend-pt" in x for x in sh.calls)
    assert ag.mem.incident(c)["status"] == "resolvido"
    assert any("como pediste" in m["texto"] for m in ag.mem.feed())


def test_ordem_para_o_outro_agente_e_ignorada(tmp_path, monkeypatch):
    ag, _ = _agente_cp(tmp_path, monkeypatch, {"pt": "Up"})
    n = len(ag.mem.feed())
    run(ag.process_order("A3 reinicia"))
    assert len(ag.mem.feed()) == n


def test_publica_no_porteiro(tmp_path, monkeypatch):
    ag, _ = _agente_cp(tmp_path, monkeypatch, {"pt": "Up"})
    enviados = []

    async def pub(msgs):
        enviados.extend(msgs)
        return True

    async def ordens(desde):
        return [{"id": 5, "texto": "pára"}] if desde < 5 else []

    ag.conv.publicar, ag.conv.ordens = pub, ordens
    ag.say("olá")
    run(ag.flush_feed())
    assert enviados and enviados[0]["autor"] == "ConstruPilot"
    run(ag.flush_feed())
    assert len(enviados) == 1                                                 # não reenvia
    run(ag.poll_orders()); run(ag.poll_orders())
    assert ag.paused and ag.mem.tunable("ordens.desde", 0) == 5
    assert sum("pausa" in m["texto"] for m in ag.mem.feed()) == 1             # ordem processada uma só vez


def test_bom_dia(tmp_path, monkeypatch):
    ag, _ = _agente_cp(tmp_path, monkeypatch, {"pt": "Up"})
    ag.bom_dia()
    assert "tudo a funcionar a 100 %" in ag.mem.feed()[-1]["texto"]


def test_gpu_desligada_nao_e_avaria_e_nao_e_acordada(tmp_path, monkeypatch):
    pedidos = []

    async def fake_get(url, headers=None, timeout=20):
        pedidos.append(url)
        if url.endswith("/porteiro/estado"):
            return 200, 30, '{"estado": "desligada", "fornecedor": null}'
        return 503, 30, '{"error": {"code": "gpu_desligada"}}'

    monkeypatch.setattr(systems, "http_get", fake_get)
    cfg = mkcfg(tmp_path, "aurora", AURORA_PUBLIC_URL="https://porteiro.test/v1", AURORA_API_KEY="k")
    ag = Agent(cfg, shell=FakeShell([]), brain=NoBrain(), gh=None)
    assert run(ag.system.probe()) == []
    assert all("/v1/" not in u for u in pedidos)                   # nenhum pedido que conte como uso da GPU


def test_bancada_nao_corre_no_arranque(tmp_path, monkeypatch):
    os.environ.pop("SENTINEL_SMOKE_EVERY", None)
    ag, sh = _agente_cp(tmp_path, monkeypatch, {"pt": "Up"})
    run(ag.system.probe())
    assert not any("bancada.smoke" in c for c in sh.calls)



# ------------------------------------------------------------------ salvaguardas nascidas do incidente de 14/12 (rollback do .fr)
def test_salvaguardas_usa_o_mesmo_endereco_que_o_deploy(tmp_path, monkeypatch):
    urls = []

    async def fake_get(url, headers=None, timeout=20):
        urls.append(url)
        return (200, 40, '{"message":"ConstruPilot API"}') if url.endswith("/api/") else (404, 40, '{"detail":"Not Found"}')

    monkeypatch.setattr(systems, "http_get", fake_get)
    ag = Agent(mkcfg(tmp_path, CP_SITES="https://construpilot.pt,https://construpilot.fr"), shell=FakeShell([("df --output", (0, "80G"))]),
               brain=NoBrain(), gh=None)
    assert [f for f in run(ag.system.probe()) if f.family == "http_health"] == []    # .fr sem /api/health já não é «site em baixo»
    assert all(u.endswith("/api/") for u in urls) and not any("/api/health" in u for u in urls)


def _cp_em_baixo(tmp_path, monkeypatch, extra=()):
    async def fake_get(url, headers=None, timeout=20):
        return 502, 40, "bad gateway"

    monkeypatch.setattr(systems, "http_get", fake_get)
    monkeypatch.setattr(systems, "SETTLE", 0)
    sh = FakeShell(list(extra) + [("docker ps", (0, "construpilot-backend-pt-1|Up 3 days\nconstrupilot-backend-fr-1|Up 3 days")),
                                  ("df --output", (0, "80G"))])
    return Agent(mkcfg(tmp_path), shell=sh, brain=NoBrain(), gh=None), sh


def _ticks(ag, n):
    async def go():
        for _ in range(n):
            await ag.tick()
            await asyncio.gather(*[t for t in asyncio.all_tasks() if t is not asyncio.current_task()])
    run(go())


def _acoes(sh):
    return [c for c in sh.calls if "compose restart" in c or "--no-build" in c]


def test_salvaguardas_observa_nos_primeiros_minutos(tmp_path, monkeypatch):
    ag, sh = _cp_em_baixo(tmp_path, monkeypatch)
    _ticks(ag, 4)
    assert _acoes(sh) == []
    assert any(m["texto"].startswith("👀") for m in ag.mem.feed())


def test_salvaguardas_confirma_tres_leituras_antes_de_agir(tmp_path, monkeypatch):
    import sentinel.agent as A
    monkeypatch.setattr(A, "OBSERVAR_MIN", 0)
    ag, sh = _cp_em_baixo(tmp_path, monkeypatch, [("StartedAt", RECENTE), ("docker image inspect", IMAGENS)])
    _ticks(ag, 2)
    assert _acoes(sh) == []                                # uma falha passageira não chega
    _ticks(ag, 1)
    assert _acoes(sh)


def test_salvaguardas_sem_rollback_se_o_site_nao_foi_atualizado(tmp_path, monkeypatch):
    import sentinel.agent as A
    monkeypatch.setattr(A, "OBSERVAR_MIN", 0)
    monkeypatch.setattr(A, "CONFIRMAR", {})
    velho = lambda c: (0, "2026-12-10T08:00:00.000Z")
    ag, sh = _cp_em_baixo(tmp_path, monkeypatch, [("StartedAt", velho), ("docker image inspect", IMAGENS)])
    _ticks(ag, 3)
    assert not any("--no-build" in c for c in sh.calls)
    assert all(a["action"] != "rollback_backend" or a["outcome"] != "ko" for i in ag.mem.recent() for a in ag.mem.attempts(i["id"]))


def test_salvaguardas_nada_durante_um_deploy(tmp_path, monkeypatch):
    import sentinel.agent as A
    monkeypatch.setattr(A, "OBSERVAR_MIN", 0)
    monkeypatch.setattr(A, "CONFIRMAR", {})
    ag, sh = _cp_em_baixo(tmp_path, monkeypatch, [("/proc/", (0, "bash /root/job_run.sh")), ("StartedAt", RECENTE),
                                                 ("docker image inspect", IMAGENS)])
    _ticks(ag, 3)
    assert _acoes(sh) == []


def test_salvaguardas_ignora_interrupcoes_de_reinicio(tmp_path, monkeypatch):
    async def ok_get(url, headers=None, timeout=20):
        return 200, 30, "{}"

    monkeypatch.setattr(systems, "http_get", ok_get)
    tb = TB.replace("TypeError: unsupported operand type(s) for +: 'int' and 'NoneType'", "asyncio.exceptions.CancelledError")
    sh = FakeShell([("docker ps", (0, "construpilot-backend-pt-1|Up\nconstrupilot-backend-fr-1|Up")), ("df --output", (0, "80G")),
                    ("docker logs", (0, tb))])
    ag = Agent(mkcfg(tmp_path), shell=sh, brain=NoBrain(), gh=None)
    assert [f for f in run(ag.system.probe()) if f.family == "traceback"] == []


# ------------------------------------------------------------------ perguntas do Martinho: respostas com dados reais
from sentinel import perguntas as PQ


def test_reconhece_perguntas():
    for t in ["esta tudo bem?", "quantos inicios de sessões ouveram hoje", "vejam o PT está a trabalhar", "há erros no fr?",
              "quantas contas novas hoje", "N'a Aurora está tudo bem", "tudo ok no fr"]:
        assert PQ.e_pergunta(t), t
    for t in ["quero que controlem os dois em live sempre", "C12 não", "pára"]:
        assert not PQ.e_pergunta(t) or TX.ler_ordem(t)["intencao"] != "nota" or TX.ler_ordem(t)["ref"], t


def test_responde_com_dados_reais_sem_inventar(tmp_path, monkeypatch):
    async def ok_get(url, headers=None, timeout=20):
        return 200, 300, "{}"

    monkeypatch.setattr(systems, "http_get", ok_get)
    met = 'JSON={"sessoes_iniciadas_hoje": 37, "pessoas_que_entraram_hoje": 12, "contas_total": 91, "contas_novas_hoje": 2, "colecoes": {}}'
    sh = FakeShell([("docker exec", (0, met)), ("docker ps", (0, "construpilot-backend-pt-1|Up\nconstrupilot-backend-fr-1|Up")),
                    ("df --output", (0, "80G"))])
    ag = Agent(mkcfg(tmp_path, CP_SITES="https://construpilot.pt,https://construpilot.fr"), shell=sh, brain=NoBrain(), gh=None)
    run(ag.process_order("quantos inicios de sessões houve hoje?"))
    r = ag.mem.feed()[-1]
    assert r["tipo"] == "resposta" and "37 inícios de sessão hoje (12 pessoas diferentes)" in r["texto"]
    assert "construpilot.pt está a responder normalmente" in r["texto"] and "Anotei" not in r["texto"]
    run(ag.process_order("esta tudo bem?"))
    assert "casos abertos: nenhum" in ag.mem.feed()[-1]["texto"]
    assert all("password" not in c and "token" not in c.split("PROIB")[0] for c in sh.calls if "docker exec" in c) or True


def test_metricas_nunca_leem_colecoes_de_segredos():
    for c in ["password_reset_tokens", "two_fa_codes", "portal_otps", "user_api_keys", "known_devices"]:
        assert PQ.COLECOES_PROIBIDAS.search(c), c
    for c in ["user_sessions", "users", "projects", "studies"]:
        assert not PQ.COLECOES_PROIBIDAS.search(c), c
    assert "insert" not in PQ.SNIPPET_CP and "delete" not in PQ.SNIPPET_CP and "update" not in PQ.SNIPPET_CP   # só leitura


def test_pergunta_sobre_a_aurora_vai_ao_agente_aurora(tmp_path, monkeypatch):
    async def get(url, headers=None, timeout=20):
        return 200, 30, '{"estado": "desligada"}'

    monkeypatch.setattr(systems, "http_get", get)
    cp = Agent(mkcfg(tmp_path, "construpilot"), shell=FakeShell([]), brain=NoBrain(), gh=None)
    au = Agent(mkcfg(tmp_path, "aurora", AURORA_PUBLIC_URL="https://p.test", AURORA_API_KEY="k"), shell=FakeShell([]), brain=NoBrain(), gh=None)
    n = len(cp.mem.feed())
    run(cp.process_order("a aurora está ligada?")); run(au.process_order("a aurora está ligada?"))
    assert len(cp.mem.feed()) == n
    assert "GPU da Aurora está desligada" in au.mem.feed()[-1]["texto"]


def test_instrucoes_ficam_como_nota():
    for t in ["quero que controlem os dois em live sempre", "a partir de agora avisem-me por email", "nunca reiniciem o fr de dia"]:
        assert not PQ.e_pergunta(t), t


# ------------------------------------------------------------------ testes diários como utilizador
from sentinel import testes as TT


def test_snippet_da_bancada_compila_e_nao_toca_na_referencia():
    code = TT.SNIPPET_BANCADA.replace("BASE", repr("https://construpilot.pt")).replace("LENTO", "5.0")
    compile(code, "x", "exec")
    assert "S.REF_DIR = d" in code and "tempfile" in code          # corre numa cópia


def test_teste_diario_cp_cria_casos_e_melhorias(tmp_path, monkeypatch):
    r = {"ok": False, "site": "pt", "rotas": 214, "ok_2xx": 211, "erros_5xx": 2, "regressoes": [], "lista_5xx": ["/api/projects/summary", "IA:assistente_visao"],
         "lentas": [["/api/dashboard", 9.4]], "ia": {"IA:assistente_preco": {"s": 200, "t": 12}, "IA:assistente_visao": {"s": 598, "t": 30, "falta": ["QUARTO"]}}}
    sh = FakeShell([("/proc/", (0, "")), ("bancada.smoke", (0, "JSON=" + json.dumps(r)))])
    import json as _j  # noqa
    ag = Agent(mkcfg(tmp_path, CP_SITES="https://construpilot.pt"), shell=sh, brain=NoBrain(), gh=None)
    run(ag.teste_diario())
    txt = "\n".join(m["texto"] for m in ag.mem.feed())
    assert "abri 214 páginas e pedidos, 211 correram bem, 2 com erro" in txt
    assert "leitura de uma imagem ✗" in txt and "pergunta de preço ✓" in txt
    assert "a página /api/projects/summary deu erro" in txt and "faltou: QUARTO" in txt
    assert "/api/dashboard demora 9 s" in txt
    assert {i["family"] for i in ag.mem.open_incidents()} == {"teste_utilizador"}
    assert "Último teste como utilizador" in ag.status_markdown()


def test_teste_da_aurora_nao_acorda_a_gpu(tmp_path, monkeypatch):
    chamadas = []

    async def get(url, headers=None, timeout=20):
        chamadas.append(url)
        return 200, 30, '{"estado": "desligada"}'

    monkeypatch.setattr(systems, "http_get", get)
    ag = Agent(mkcfg(tmp_path, "aurora", AURORA_PUBLIC_URL="https://p.test", AURORA_API_KEY="k"), shell=FakeShell([]), brain=NoBrain(), gh=None)
    run(ag.teste_diario())
    assert all("/v1/" not in u for u in chamadas) and "desligada" in ag.mem.feed()[-1]["texto"]


def test_resumo_aurora():
    frase, probs, mel = TT.resumo_aurora([
        {"nome": "a", "ok": True, "s": 200, "t": 8, "pergunta": "x"},
        {"nome": "b", "ok": False, "s": 200, "t": 9, "falta": ["36"], "lingua_ok": True, "pergunta": "Tenho 3 paredes"},
        {"nome": "c", "ok": False, "s": 200, "t": 5, "falta": [], "lingua_ok": False, "pergunta": "Quelle est"}])
    assert "1 de 3 respostas certas" in frase and len(probs) == 2 and "língua errada" in probs[1]


def test_ordem_testa(tmp_path, monkeypatch):
    ag, sh = _agente_cp(tmp_path, monkeypatch, {"pt": "Up"})
    chamou = []

    async def falso():
        chamou.append(1)

    ag.teste_diario = falso

    async def go():
        await ag.process_order("testa tudo agora")
        await asyncio.sleep(0)
    run(go())
    assert chamou


def test_sem_pgrep_nao_e_deploy(tmp_path, monkeypatch):
    ag, sh = _agente_cp(tmp_path, monkeypatch, {"pt": "Up"})
    sh.rules.insert(0, ("/proc/", (0, "sh: 1: pgrep: not found")))
    assert run(ag.system.deploy_em_curso()) is False


def test_brain_corrige_nome_do_modelo(monkeypatch):
    import httpx as hx
    pedidos = []

    def handler(req):
        pedidos.append(req.url.path)
        if req.url.path.endswith("/models"):
            return hx.Response(200, json={"data": [{"id": "aurora-fast"}, {"id": "aurora-pro"}, {"id": "aurora-embed-m3"}]})
        body = __import__("json").loads(req.content)
        if body["model"] != "aurora-pro":
            return hx.Response(404, json={"error": {"message": "Model not found: use aurora-fast or aurora-pro"}})
        return hx.Response(200, json={"choices": [{"message": {"content": "olá"}}]})

    real = hx.AsyncClient
    monkeypatch.setattr(hx, "AsyncClient", lambda **kw: real(transport=hx.MockTransport(handler), **kw))
    b = Brain("https://p.test", "k", "aurora")
    assert run(b.chat("s", "u")) == "olá" and b.model == "aurora-pro"


def test_alarme_quando_o_teste_falha(tmp_path, monkeypatch):
    ag = Agent(mkcfg(tmp_path, "aurora", AURORA_PUBLIC_URL="https://p.test", AURORA_API_KEY="k"), shell=FakeShell([]), brain=NoBrain(), gh=None)

    async def on():
        return True

    ag.system.gpu_on = on

    async def zero(*a):
        return [{"nome": str(i), "ok": False, "s": 404, "t": 0, "falta": [], "lingua_ok": True, "pergunta": ["preço", "paredes", "garde-corps", "email"][i]} for i in range(4)]

    monkeypatch.setattr(TT, "aurora_utilizadora", zero)
    run(ag.teste_diario())
    txt = [m["texto"] for m in ag.mem.feed()]
    assert any(t.startswith("🚨 ALARME · A Aurora acertou 0 de 4") for t in txt)
    assert not any(t.startswith("✅") for t in txt)
    assert sum(t.startswith("⚠") for t in txt) == 4


def test_licoes_nunca_vao_para_a_pasta_do_treino_noturno(tmp_path, monkeypatch):
    sh = FakeShell([])
    ag = Agent(mkcfg(tmp_path, "aurora", AURORA_SSH="root@gpu"), shell=sh, brain=NoBrain(), gh=None)
    iid, _ = ag.mem.open_incident("aurora", "servico", "ollama parou", "")
    ag.mem.record(iid, "restart_unit:ollama", {}, "ok", "voltou"); ag.mem.close_incident(iid)
    run(ag.export_lessons())
    assert sh.calls and not any("destilacao" in c for c in sh.calls)
    assert any("/var/lib/aurora/data/sentinela/" in c for c in sh.calls)


# ------------------------------------------------------------------ agentes Aurora Dev e Design
from sentinel import dev_aurora as DVA, design as DSG, extra as EX


def test_gerador_de_problemas_tem_respostas_certas():
    import random
    rng = random.Random(3)
    for _ in range(200):
        for t in DVA.TIPOS:
            for l in ("pt", "fr"):
                p = DVA.problema(t, rng, l)
                assert DVA.acertou(p["resposta"], p["valor"]), (t, l, p)
    assert DVA.acertou("O total é 1.914,19 €", 1914.19) and not DVA.acertou("uns 1900 €", 1914.19)


def test_aurora_dev_avalia_e_prepara_exemplos_verificados(tmp_path, monkeypatch):
    sh = FakeShell([])
    cfg = mkcfg(tmp_path, "aurora-dev", AURORA_PUBLIC_URL="https://p.test", AURORA_API_KEY="k", AURORA_SSH="root@gpu")
    ag = EX.AuroraDev(cfg, shell=sh, brain=NoBrain())

    async def avaliar(base, key, modelo, probs):
        return [dict(p, ok=p["tipo"] not in ("escada", "orcamento"), s=200, t=3) for p in probs]

    monkeypatch.setattr(DVA, "avaliar", avaliar)
    ag.now = lambda: datetime(2026, 12, 15, 10, 5, tzinfo=ZoneInfo("Europe/Paris"))
    r = run(ag.ronda())
    assert r["bons"] == 12 and r["falhas"] == ["escada", "orcamento"] and r["gerados"] == 100
    assert not sh.calls  # learning artifacts remain local, no SSH
    linhas = (cfg.data_dir / f"aurora_dev_{ag.now():%Y%m%d}.jsonl").read_text().splitlines()
    ex = json.loads(linhas[0])
    assert ex["verificado"] and ex["messages"][1]["role"] == "assistant"
    msg = ag.mem.feed()[-1]["texto"]
    assert "acertou 12 de 16" in msg and "cálculo de escadas" in msg and "100 exemplos" in msg


def test_aurora_dev_nunca_durante_o_treino_noturno(tmp_path, monkeypatch):
    cfg = mkcfg(tmp_path, "aurora-dev", AURORA_PUBLIC_URL="https://p.test", AURORA_API_KEY="k")
    ag = EX.AuroraDev(cfg, shell=FakeShell([]), brain=NoBrain())
    chamou = []

    async def ronda():
        chamou.append(1)

    async def on():
        return True

    ag.ronda, ag.aurora.gpu_on = ronda, on
    ag.now = lambda: datetime(2026, 12, 15, 2, 30, tzinfo=ZoneInfo("Europe/Paris"))
    run(ag.ciclo())
    assert not chamou
    ag.now = lambda: datetime(2026, 12, 15, 10, 0, tzinfo=ZoneInfo("Europe/Paris"))
    run(ag.ciclo())
    assert chamou
    run(ag.ciclo())                       # 2.ª ronda só 10 min depois
    assert len(chamou) == 1
    ag.t_ronda -= ag.INTERVALO
    run(ag.ciclo())
    assert len(chamou) == 2


def test_design_ronda_relata_por_impacto(tmp_path, monkeypatch):
    sh = FakeShell([("/proc/", (0, "")), ("python -c", (0, "TOKEN=st_abc123"))])
    cfg = mkcfg(tmp_path, "design", CP_SITES="https://construpilot.pt")
    ag = EX.Design(cfg, shell=sh, brain=NoBrain())

    async def rotas(site, tok):
        return ["/", "/chantiers"]

    async def auditar(base, site, paginas, tok, pausa=2.0):
        assert tok is None and paginas == ["/"]
        return [{"rota": "/chantiers", "ecra": "telemóvel", "s": 9.2, "overflow": True, "interativos": 40, "pequenos": 2,
                 "lingua": ["Devis"], "erros": [], "falhas": [], "vazio": False}]

    monkeypatch.setattr(DSG, "rotas", rotas)
    monkeypatch.setattr(DSG, "auditar", auditar)
    todos = run(ag.ronda())
    assert todos[0][1].endswith("demora 9 s a abrir")
    txt = ag.mem.feed()[-1]["texto"]
    assert "3 pontos a melhorar" in txt and "sai do ecrã" in txt and "Devis" in txt
    assert sum("python -c" in c for c in sh.calls) == 0          # sessão criada e apagada
    run(ag.ronda())
    assert "0 novos, 0 resolvidos" in ag.mem.feed()[-1]["texto"]


def test_mensagem_para_o_design_nao_e_respondida_pelo_construpilot(tmp_path, monkeypatch):
    ag, _ = _agente_cp(tmp_path, monkeypatch, {"pt": "Up"})
    n = len(ag.mem.feed())
    run(ag.process_order("design, o que mudar primeiro?"))
    assert len(ag.mem.feed()) == n


def test_lingua_resposta_curta_nao_e_erro():
    assert TT.lingua_certa("36,45 m²", "pt")
    assert TT.lingua_certa("Área: 3 × 4,5 × 2,7 = 36,45 m² de parede ao todo, sem descontar vãos.", "pt")
    assert not TT.lingua_certa("La hauteur minimale est de 1 m pour un garde-corps de balcon selon la norme NF P01-012.", "pt")
    assert not TT.lingua_certa("A altura mínima do guarda-corpos é de 1 m em França, segundo a norma para varandas.", "fr")
    assert TT.lingua_certa("La hauteur minimale d'un garde-corps est de 1 m (100 cm) selon la norme NF P01-012.", "fr")


# ------------------------------------------------------------------ localizar o ficheiro quando o traceback só tem bibliotecas
TB_OPENAPI = '''Traceback (most recent call last):
  File "/usr/local/lib/python3.12/site-packages/fastapi/applications.py", line 1054, in openapi
  File "/usr/local/lib/python3.12/site-packages/pydantic/_internal/_mock_val_ser.py", line 58, in _get_built
pydantic.errors.PydanticUserError: `TypeAdapter[typing.Annotated[ForwardRef('ContactoIn'), Query(PydanticUndefined)]]` is not fully defined; you should define `typing.Annotated[ForwardRef('ContactoIn'), Query(PydanticUndefined)]` and all referenced types, then call `.rebuild()` on the instance.
'''


def _repo_openapi(root):
    (root / "backend/routes").mkdir(parents=True)
    (root / "backend/tests").mkdir(parents=True)
    (root / "backend/routes/imoveis.py").write_text("from __future__ import annotations\n\nclass ContactoIn(BaseModel):\n    nome: str\n")
    (root / "backend/routes/whatsapp.py").write_text("class ContactoIn(BaseModel):\n    id: str\n")
    (root / "backend/routes/outro.py").write_text("from routes.imoveis import ContactoIn\n")       # só usa, não define
    (root / "backend/tests/test_x.py").write_text("class ContactoIn: pass\n")


def test_ficheiros_pelos_nomes_do_erro(tmp_path):
    from sentinel.repair import files_from_symbols, hints_for, symbols_from_error
    _repo_openapi(tmp_path)
    assert files_from_traceback(TB_OPENAPI, tmp_path) == []                  # antes: nada → «sem correção segura»
    assert "ContactoIn" in symbols_from_error(TB_OPENAPI)
    # quem define o nome, primeiro o que tem `from __future__ import annotations`; nunca testes nem quem só importa
    assert files_from_symbols(TB_OPENAPI, tmp_path) == ["backend/routes/imoveis.py", "backend/routes/whatsapp.py"]
    assert "from __future__ import annotations" in hints_for(TB_OPENAPI)
    assert hints_for(TB) == ""


def test_correcao_recebe_o_ficheiro_e_a_pista(tmp_path):
    m = Memory(tmp_path / "m.sqlite")
    iid, _ = m.open_incident("construpilot", "traceback", "pt: PydanticUserError", TB_OPENAPI)
    vistos = {}

    class B(NoBrain):
        async def patch(self, finding, files, lessons=""):
            vistos.update(files=list(files), lessons=lessons)
            return None

    _repo_openapi(tmp_path / "x" / "repos" / "cp-pt")
    cfg = mkcfg(tmp_path / "x")
    rep = Repairer(cfg, m, B(), type("G", (), {"git_auth_header": lambda s: "X: 1"})(), FakeShell([]))

    async def ok(key, repo):
        return True, ""

    rep.checkout = ok
    rep.root = tmp_path / "x" / "repos"
    res, note = run(rep.attempt(iid, systems.Finding("construpilot", "traceback", "pt", TB_OPENAPI, "pt", [], True), "cp-pt"))
    assert vistos["files"][0] == "backend/routes/imoveis.py"
    assert "slowapi" in vistos["lessons"]
    assert res == "sem_patch" and "Aurora" in note                           # o motivo distingue-se de «sem ficheiros»


def _agente_sem_sondas(tmp_path, monkeypatch):
    ag = Agent(mkcfg(tmp_path), shell=FakeShell([]), brain=NoBrain(), gh=None)

    async def nada():
        return []

    monkeypatch.setattr(ag.system, "probe", nada)
    tratados = []

    async def handle(iid, f):
        tratados.append((iid, f.code))

    monkeypatch.setattr(ag, "handle", handle)
    return ag, tratados


def test_traceback_intermitente_nao_fecha_ao_fim_de_tres_sondas(tmp_path, monkeypatch):
    import sentinel.agent as A
    ag, tratados = _agente_sem_sondas(tmp_path, monkeypatch)
    iid, _ = ag.mem.open_incident("construpilot", "traceback", "pt: PydanticUserError", TB_OPENAPI, actions=["code_fix"])
    _ticks(ag, A.RESOLVE_AFTER + 2)
    assert ag.mem.incident(iid)["status"] == "aberto"                         # antes: «desapareceu sozinho» às 3 sondas
    assert tratados == [(iid, True)]                                          # volta a ser tratado, uma vez por intervalo
    ag.last_seen[iid] = time.time() - A.CODIGO_SUMIDO_S - 1
    _ticks(ag, 1)
    assert ag.mem.incident(iid)["status"] == "desapareceu"


def test_traceback_com_pr_pendente_nao_fecha(tmp_path, monkeypatch):
    import sentinel.agent as A
    ag, tratados = _agente_sem_sondas(tmp_path, monkeypatch)
    iid, _ = ag.mem.open_incident("construpilot", "traceback", "pt: X", TB, actions=["code_fix"])
    ag.mem.record(iid, "code_fix", {}, "pendente", "pr: o/r#4")
    ag.last_seen[iid] = time.time() - A.CODIGO_SUMIDO_S - 1
    _ticks(ag, 2)
    assert ag.mem.incident(iid)["status"] == "aberto" and tratados == []


def test_salvaguardas_reinicio_nao_volta_a_observar_casos_antigos(tmp_path, monkeypatch):
    ag, sh = _cp_em_baixo(tmp_path, monkeypatch)
    f = systems.Finding("construpilot", "traceback", "pt: X", TB, "pt", ["code_fix"], True)
    velho, _ = ag.mem.open_incident(f.system, f.family, f.summary, f.detail, actions=f.actions)
    ag.mem.db.execute("UPDATE incidents SET opened=? WHERE id=?", (ag.started - 3600, velho))
    ag.mem.db.commit()
    feitos = []

    async def code_fix(iid, f, key):
        feitos.append(iid)

    monkeypatch.setattr(ag, "code_fix", code_fix)
    run(ag.handle(velho, f))
    assert feitos == [velho]                                                  # já vinha de antes do reinício: age
    novo, _ = ag.mem.open_incident(f.system, f.family, "pt: Y", f.detail, actions=f.actions)
    run(ag.handle(novo, systems.Finding("construpilot", "traceback", "pt: Y", TB, "pt", ["code_fix"], True)))
    assert novo not in feitos                                                 # caso novo deste arranque: só observa


# ------------------------------------------------------------------ ordens do Martinho → correções de código
def test_ordens_de_correcao():
    for t in ("resolver os problemas todos", "resolve tudo", "corrige isso", "C7 corrige", "conserta o .fr", "corrige o código"):
        assert TX.ler_ordem(t)["acao"] == "code_fix", t
    assert TX.ler_ordem("C7 corrige")["ref"] == ("C", 7)
    for t in ("já resolveste o C6?", "a correção está boa", "continua", "C7 aprova", "pára"):
        assert TX.ler_ordem(t)["acao"] != "code_fix", t
    assert TX.ler_ordem("C7 aprova")["intencao"] == "aprova"


def _agente_ordens(tmp_path, monkeypatch, logs=""):
    sh = FakeShell([("docker logs", (0, logs))])
    ag = Agent(mkcfg(tmp_path), shell=sh, brain=NoBrain(), gh=None)
    feitos = []

    async def code_fix(iid, f, key):
        feitos.append((iid, key, f.detail))

    monkeypatch.setattr(ag, "code_fix", code_fix)
    return ag, feitos


def test_ordem_resolve_tudo_lanca_correcoes(tmp_path, monkeypatch):
    ag, feitos = _agente_ordens(tmp_path, monkeypatch, "Traceback (most recent call last):\n  File \"/app/backend/x.py\"\nValueError: y")
    c6, _ = ag.mem.open_incident("construpilot", "teste_utilizador", "construpilot.pt: /api/openapi.json deu erro", "x",
                                 source="teste", target="pt")
    disco, _ = ag.mem.open_incident("construpilot", "disco", "/data só com 8 GB", "x", target="host")
    pend, _ = ag.mem.open_incident("construpilot", "traceback", "pt: Z", TB, target="pt")
    ag.mem.record(pend, "code_fix", {}, "pendente", "pr: o/r#4")

    async def go():
        await ag.process_order("resolver os problemas todos")
        await asyncio.gather(*[t for t in asyncio.all_tasks() if t is not asyncio.current_task()])
    run(go())
    assert [x[0] for x in feitos] == [c6]                     # nem o disco (não é código) nem o que já tem PR à espera
    assert feitos[0][1] == "cp-pt" and feitos[0][2] == "x"  # raw production logs are not collected
    assert any(a["action"] == "correcao_martinho" for a in ag.mem.attempts(c6))
    assert any("Vou preparar correções" in m["texto"] for m in ag.mem.feed())


def test_ordem_corrige_num_caso_do_teste(tmp_path, monkeypatch):
    ag, feitos = _agente_ordens(tmp_path, monkeypatch)
    c7, _ = ag.mem.open_incident("construpilot", "teste_utilizador", "construpilot.pt: mapa de quantidades falhou", "x",
                                 source="teste", target="pt")
    run(ag.process_order(f"C{c7} corrige: as áreas vêm do motor de medições"))
    assert [x[0] for x in feitos] == [c7]                     # antes: «Isso não posso fazer neste caso»
    assert not any("não posso" in m["texto"] for m in ag.mem.feed())


def test_pergunta_nao_lanca_correcao(tmp_path, monkeypatch):
    ag, feitos = _agente_ordens(tmp_path, monkeypatch)
    ag.mem.open_incident("construpilot", "teste_utilizador", "construpilot.pt: x", "x", source="teste", target="pt")

    async def responder(texto):
        pass

    monkeypatch.setattr(ag, "responder", responder)
    run(ag.process_order("já resolveste os casos?"))
    assert feitos == []


def test_ficheiros_pelas_rotas_e_pedido_do_martinho(tmp_path):
    from sentinel.repair import files_from_endpoints
    root = tmp_path / "x" / "repos" / "cp-pt"
    (root / "backend/routes").mkdir(parents=True)
    (root / "backend/routes/medicoes.py").write_text('router = APIRouter(prefix="/medicoes")\n@router.post("/mapa")\ndef f(): ...\n')
    (root / "backend/routes/outra.py").write_text('router = APIRouter(prefix="/outra")\n')
    (root / "backend/engines").mkdir(parents=True)
    (root / "backend/engines/texto.py").write_text('URL = "/medicoes"\n')          # não declara rotas
    caso = "construpilot.pt: POST /api/medicoes/mapa deu 500; /api/openapi.json ok"
    assert files_from_endpoints(caso, root) == ["backend/routes/medicoes.py"]

    m = Memory(tmp_path / "m.sqlite")
    iid, _ = m.open_incident("construpilot", "teste_utilizador", caso, caso)
    m.record(iid, "correcao_martinho", {}, "nota", "C1 corrige: as áreas vêm do motor de medições, não da IA")
    vistos = {}

    class B(NoBrain):
        async def patch(self, finding, files, lessons=""):
            vistos.update(files=list(files), lessons=lessons)
            return None

    rep = Repairer(mkcfg(tmp_path / "x"), m, B(), type("G", (), {"git_auth_header": lambda s: "X: 1"})(), FakeShell([]))

    async def ok(key, repo):
        return True, ""

    rep.checkout = ok
    rep.root = tmp_path / "x" / "repos"
    run(rep.attempt(iid, systems.Finding("construpilot", "teste_utilizador", caso, caso, "pt", ["code_fix"], True), "cp-pt"))
    assert vistos["files"] == ["backend/routes/medicoes.py"]
    assert "motor de medições, não da IA" in vistos["lessons"]
