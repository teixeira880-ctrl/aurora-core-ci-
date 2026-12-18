"""Espaço em /data para os deploys (15/12: 1 GB livre durante um deploy e a limpeza bloqueada pelo limite de ações)."""
import asyncio

import pytest

from sentinel import policy
from sentinel import agent as A
from sentinel.systems import Finding
from sentinel.tests.test_sentinela import FakeShell, NoBrain, mkcfg


class Servidor:
    def __init__(self, livre, deploy=False):
        self.livre, self.deploy = livre, deploy
        self.sh = FakeShell([("df --output", lambda c: (0, f" {self.livre}G")),
                             ("/proc/", lambda c: (0, "bash deploy_com_bancada.sh pt" if self.deploy else "")),
                             ("builder prune", self.limpar)])

    def limpar(self, cmd):
        self.livre += 25
        return 0, "ok"

    @property
    def limpezas(self):
        return sum("builder prune" in c for c in self.sh.calls)


@pytest.fixture
def novo(tmp_path, monkeypatch):
    monkeypatch.setattr(A, "CONFIRMAR", {})
    monkeypatch.setattr(A, "OBSERVAR_MIN", 0)

    def f(livre, deploy=False):
        srv = Servidor(livre, deploy)
        return A.Agent(mkcfg(tmp_path), shell=srv.sh, brain=NoBrain(), gh=None), srv
    return f


DISCO = Finding("construpilot", "disco", "/data só com 5 GB livres", target="data", actions=["prune_docker"], severity="critica")


def test_limpeza_saltada_por_deploy_nao_gasta_o_limite(novo, monkeypatch):
    ag, srv = novo(5, deploy=True)

    async def so_disco():
        n = await ag.system.espaco_livre_gb()
        return [DISCO] if n < 15 else []
    monkeypatch.setattr(ag.system, "probe", so_disco)
    iid, _ = ag.mem.open_incident("construpilot", "disco", DISCO.summary, "", target="data", actions=["prune_docker"])
    for _ in range(policy.MAX_OPS_ACTIONS_PER_HOUR + 3):
        asyncio.run(ag.handle(iid, DISCO))
    assert srv.limpezas == 0 and len(ag.ops_log) == 0
    srv.deploy = False                       # o deploy acabou: a limpeza tem de poder correr logo
    asyncio.run(ag.handle(iid, DISCO))
    assert srv.limpezas == 1 and len(ag.ops_log) == 1 and not ag.mem.open_incidents("construpilot")


def test_limpeza_preventiva_entre_deploys(novo):
    ag, srv = novo(20)
    asyncio.run(ag.espaco_para_deploys())
    assert srv.limpezas == 1 and srv.livre == 45
    srv.livre = 20
    asyncio.run(ag.espaco_para_deploys())
    assert srv.limpezas == 1                 # no máximo uma a cada 30 min


def test_preventiva_espera_pelo_fim_do_deploy(novo):
    ag, srv = novo(20, deploy=True)
    asyncio.run(ag.espaco_para_deploys())
    assert srv.limpezas == 0 and len(ag.ops_log) == 0
    srv.deploy = False
    asyncio.run(ag.espaco_para_deploys())
    assert srv.limpezas == 1


@pytest.mark.parametrize("caso", ["espaco_suficiente", "pausa", "nunca"])
def test_preventiva_nao_corre(novo, caso):
    ag, srv = novo(60 if caso == "espaco_suficiente" else 20)
    if caso == "pausa":
        ag.paused = True
    if caso == "nunca":
        ag.mem.set_tunable("bloqueado:disco:prune_docker", 1)
    asyncio.run(ag.espaco_para_deploys())
    assert srv.limpezas == 0
