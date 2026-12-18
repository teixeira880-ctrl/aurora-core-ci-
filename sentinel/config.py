"""Configuração por variáveis de ambiente. Nenhum segredo tem valor por omissão."""
from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path


def _env(k: str, d: str = "") -> str:
    return os.environ.get(k, d).strip()


def _int(k: str, d: int) -> int:
    try:
        return int(_env(k, str(d)))
    except ValueError:
        return d


def _list(k: str, d: str = "") -> list[str]:
    return [x.strip() for x in _env(k, d).split(",") if x.strip()]


@dataclass
class Repo:
    """Repositório que um agente pode corrigir. `auto_merge` só vale dentro da janela e com testes verdes."""
    name: str                 # owner/repo
    base: str                 # ramo de produção (destino do PR)
    test_cmd: str             # comando de testes de regressão, corrido na raiz do clone
    auto_merge: bool          # False = PR fica à espera de aprovação humana
    approver: str = ""        # quem aprova quando auto_merge=False
    deploy_cmd: str = ""      # comando de deploy depois do merge (já com portão de regressão)


@dataclass
class Config:
    role: str = field(default_factory=lambda: _env("SENTINEL_ROLE", "construpilot"))   # construpilot | aurora | aurora-dev | design
    name: str = ""
    data_dir: Path = field(default_factory=lambda: Path(_env("SENTINEL_DATA", "/var/lib/sentinela")))
    listen_port: int = field(default_factory=lambda: _int("SENTINEL_PORT", 8890))
    tz: str = field(default_factory=lambda: _env("SENTINEL_TZ", "Europe/Paris"))

    # barramento entre os dois agentes
    peer_url: str = field(default_factory=lambda: _env("SENTINEL_PEER_URL"))
    bus_secret: str = field(default_factory=lambda: _env("SENTINEL_BUS_SECRET"))
    approve_token: str = field(default_factory=lambda: _env("SENTINEL_APPROVE_TOKEN"))

    # cérebro (API compatível OpenAI). Por omissão a própria Aurora: custo zero.
    llm_base: str = field(default_factory=lambda: _env("SENTINEL_LLM_BASE"))
    llm_key: str = field(default_factory=lambda: _env("SENTINEL_LLM_KEY"))
    llm_model: str = field(default_factory=lambda: _env("SENTINEL_LLM_MODEL", "aurora-pro"))

    # intervalos (s)
    probe_every: int = field(default_factory=lambda: _int("SENTINEL_PROBE_EVERY", 60))
    smoke_every: int = field(default_factory=lambda: _int("SENTINEL_SMOKE_EVERY", 24 * 3600))   # a bancada faz pedidos reais à Aurora: só de madrugada
    heartbeat_every: int = field(default_factory=lambda: _int("SENTINEL_HEARTBEAT_EVERY", 30))

    # ConstruPilot
    cp_sites: list[str] = field(default_factory=lambda: _list("CP_SITES", "https://construpilot.pt,https://construpilot.fr"))
    cp_stack_dir: str = field(default_factory=lambda: _env("CP_STACK_DIR", "/opt/construpilot/stack"))
    cp_data_mount: str = field(default_factory=lambda: _env("CP_DATA_MOUNT", "/data"))

    # Aurora
    aurora_public: str = field(default_factory=lambda: _env("AURORA_PUBLIC_URL"))        # porteiro / API pública
    aurora_key: str = field(default_factory=lambda: _env("AURORA_API_KEY"))
    aurora_ssh: str = field(default_factory=lambda: _env("AURORA_SSH"))                  # ex.: root@IP-da-GPU
    aurora_ssh_key: str = field(default_factory=lambda: _env("AURORA_SSH_KEY", "/run/secrets/aurora_ssh"))
    aurora_status_cmd: str = field(default_factory=lambda: _env("AURORA_STATUS_CMD"))    # comando do porteiro: GPU ligada?
    aurora_failover_cmd: str = field(default_factory=lambda: _env("AURORA_FAILOVER_CMD"))  # comando do porteiro: passar à GPU de reserva

    # conversa fixa na app (caixa de correio no porteiro); por omissão o próprio AURORA_PUBLIC_URL
    feed_url: str = field(default_factory=lambda: _env("SENTINEL_FEED_URL"))

    # GitHub e notificações
    github_token: str = field(default_factory=lambda: _env("GITHUB_TOKEN"))
    resend_key: str = field(default_factory=lambda: _env("RESEND_API_KEY"))
    notify_to: list[str] = field(default_factory=lambda: _list("SENTINEL_NOTIFY_TO"))
    notify_from: str = field(default_factory=lambda: _env("SENTINEL_NOTIFY_FROM", "sentinela@construpilot.pt"))

    def __post_init__(self) -> None:
        self.name = "sentinela-" + self.role
        self.data_dir.mkdir(parents=True, exist_ok=True)

    # repositórios que este agente pode corrigir — os DOIS sistemas, para cada um poder corrigir o outro
    def repos(self) -> dict[str, Repo]:
        cp_test = ("cd backend && timeout 900 python -m pytest -q -x -n 0 tests/test_ai_failover.py "
                   "tests/test_assistant_cascade.py && timeout 600 python -m bancada.correr && timeout 300 python -m bancada.sondas")
        deploy = _env("CP_DEPLOY_CMD", "bash /opt/construpilot/pt/ops/deploy_com_bancada.sh")
        return {
            "cp-pt": Repo("teixeira880-ctrl/constrpilot-pt-CLT", "producao-scaleway", cp_test, False, deploy_cmd=deploy),
            "cp-fr": Repo("teixeira880-ctrl/construpilot.fr_1", "producao-scaleway", cp_test, False, deploy_cmd=deploy),
            # regra do projeto: fusões no main do aurora-core passam pela aprovação do Ângelo
            "aurora": Repo("angelocunha95-cell/aurora-core", "main",
                           "timeout 600 python -B ops/smoke_clone.py && python -B aurora_unified/tests/test_buffered_sse.py",
                           False, approver="angelocunha95-cell"),
        }
