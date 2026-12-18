"""O deploy não pode calar o agente nem perder-se num reinício (14/12/2026): python -m pytest -q sentinel/tests"""
import asyncio

import pytest

from sentinel import policy
from sentinel.agent import Agent
from sentinel.tests.test_sentinela import FakeShell, NoBrain, mkcfg, run


def test_deploy_longo_nao_bloqueia_o_sinal_de_vida(tmp_path, monkeypatch):
    """14/12/2026: o deploy corria dentro do ciclo principal; o par não via sinais há 5 min, reiniciava o agente e matava-o."""
    import sentinel.agent as A
    ag = Agent(mkcfg(tmp_path), shell=FakeShell([]), brain=NoBrain(), gh=None)
    ag.cfg.heartbeat_every = 0
    ag.gh = None                                  # outros testes deixam GITHUB_TOKEN no ambiente: aqui nunca há rede
    beats, nights, dormir = [], [], asyncio.sleep

    async def nada(*a, **k):
        return None

    async def bate():
        beats.append(1)
        if len(beats) >= 5:
            raise asyncio.CancelledError          # termina o ciclo infinito

    async def deploy_lento():
        nights.append(1)
        await dormir(3600)

    for n in ("flush_feed", "poll_orders", "tick", "publish_status", "export_lessons", "teste_diario"):
        monkeypatch.setattr(ag, n, nada)
    monkeypatch.setattr(ag, "watch_peer", bate)
    monkeypatch.setattr(ag, "night_cycle", deploy_lento)
    monkeypatch.setattr(A.asyncio, "sleep", lambda s: dormir(0))

    async def corre():
        with pytest.raises(asyncio.CancelledError):
            await asyncio.wait_for(ag.run_forever(), 5)
        assert not ag.start_night()               # nunca dois deploys ao mesmo tempo
        ag.night_task.cancel()

    run(corre())
    assert len(beats) == 5 and nights == [1]


def test_deploy_interrompido_e_retomado_uma_vez(tmp_path, monkeypatch):
    sh = FakeShell([("deploy_com_bancada.sh", (0, "DEPLOY_FIM")), ("/proc/", (0, ""))])
    ag = Agent(mkcfg(tmp_path), shell=sh, brain=NoBrain(), gh=None)
    feitos = lambda: sum(c.startswith("bash ") and "deploy_com_bancada" in c for c in sh.calls)
    monkeypatch.setattr(policy, "in_deploy_window", lambda now=None, tz="": True)
    run(ag.resume_deploy())
    assert feitos() == 0                           # nada pendente
    ag.mem.set_tunable("deploy.pendente", 1)       # o agente morreu a meio
    monkeypatch.setattr(policy, "in_deploy_window", lambda now=None, tz="": False)
    run(ag.resume_deploy())
    assert feitos() == 0                           # fora da janela não
    monkeypatch.setattr(policy, "in_deploy_window", lambda now=None, tz="": True)
    run(ag.resume_deploy())
    assert feitos() == 1 and not ag.mem.tunable("deploy.pendente", 0)
    ag.mem.set_tunable("deploy.pendente", 1)
    ag.mem.set_tunable("deploy.retomas", 1)        # a repetição também foi interrompida
    run(ag.resume_deploy())
    assert feitos() == 1 and any(e["kind"] == "escalado" for e in ag.mem.events())


def test_deploy_abortado_por_falta_de_disco_nao_conta_como_feito(tmp_path):
    ag = Agent(mkcfg(tmp_path), shell=FakeShell([("deploy", (0, "ABORTADO: menos de 15 GB livres\nDEPLOY_FIM"))]), brain=NoBrain(), gh=None)
    assert run(ag.deploy("bash deploy"))[0] is False
