"""Sondas e ações dos dois sistemas.

ConstruPilot (servidor construpilot-prod-01, Docker): saúde dos dois sites, contentores, disco /data, erros nos registos,
bancada em produção (python -m bancada.smoke), falhas das chamadas à Aurora.
Aurora (GPU Scaleway/RunPod, systemd): estado da GPU pelo porteiro, /health e /ready, modelos de produção, serviços
aurora-*, erros nos registos, memória da GPU, disco, relatório do ciclo noturno.

Regra da GPU: se estiver desligada, a Sentinela NÃO a acorda para a vigiar (a GPU desliga-se sozinha por inatividade
para não pagar horas paradas). Só sondas passivas no porteiro.
"""
from __future__ import annotations

import asyncio
import re
import shlex
import time
from dataclasses import dataclass, field

import httpx

SETTLE = 20   # segundos de espera depois de uma ação antes de verificar
ROLLBACK_MAX_IDADE_S = 2 * 3600   # só se volta à versão anterior se o deploy tiver menos de 2 h


@dataclass
class Finding:
    system: str                    # construpilot | aurora
    family: str                    # ex.: http_health, container, disk, traceback, gpu_mem
    summary: str
    detail: str = ""
    target: str = ""               # site, contentor ou serviço
    actions: list[str] = field(default_factory=list)   # ações candidatas, por ordem de preferência inicial
    code: bool = False             # erro de código: candidato a correção por patch
    severity: str = "media"        # baixa | media | critica


class Shell:
    """Corre comandos com timeout. Substituído por um falso nos testes."""

    async def run(self, cmd: str, timeout: int = 60) -> tuple[int, str]:
        p = await asyncio.create_subprocess_shell(cmd, stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.STDOUT)
        try:
            out, _ = await asyncio.wait_for(p.communicate(), timeout)
        except asyncio.TimeoutError:
            p.kill()
            return 124, "timeout"
        return p.returncode or 0, out.decode(errors="replace")


RUIDO = re.compile(r"CancelledError|KeyboardInterrupt|SystemExit|ClientDisconnect|BrokenPipeError|ConnectionResetError")
TB = re.compile(r"Traceback \(most recent call last\):.*?(?:\n\S[^\n]*Error[^\n]*|\n\S[^\n]*Exception[^\n]*)", re.S)


def tracebacks(text: str) -> list[str]:
    seen, out = set(), []
    for m in TB.finditer(text):
        last = m.group(0).strip().splitlines()[-1]
        if last not in seen:
            seen.add(last)
            out.append(m.group(0)[-4000:])
    return out


async def http_get(url: str, headers: dict | None = None, timeout: float = 20) -> tuple[int | None, float, str]:
    t = time.perf_counter()
    try:
        async with httpx.AsyncClient(timeout=timeout, follow_redirects=True) as c:
            r = await c.get(url, headers=headers or {})
            return r.status_code, (time.perf_counter() - t) * 1000, r.text[:3000]
    except httpx.HTTPError as e:
        return None, (time.perf_counter() - t) * 1000, type(e).__name__


# ======================================================================================== ConstruPilot
class ConstruPilot:
    name = "construpilot"

    def __init__(self, cfg, mem, shell: Shell | None = None):
        self.cfg, self.mem, self.sh = cfg, mem, shell or Shell()
        self._last_smoke = time.time()      # a bancada completa corre às 3h30 (ver agent.PREDAWN), nunca no arranque

    @staticmethod
    def site_key(url: str) -> str:
        return "fr" if url.rstrip("/").endswith(".fr") else "pt"

    def container(self, site: str) -> str:
        return f"construpilot-backend-{site}-1"

    async def espaco_livre_gb(self) -> int | None:
        rc, df = await self.sh.run(f"df --output=avail -BG {shlex.quote(self.cfg.cp_data_mount)} | tail -1", 10)
        n = re.sub(r"\D", "", df)
        return int(n) if rc == 0 and n else None

    async def probe(self) -> list[Finding]:
        out: list[Finding] = []
        slow_ms = self.mem.tunable("cp.slow_ms", 4000)
        for url in self.cfg.cp_sites:
            s = self.site_key(url)
            # o mesmo endereço que o deploy oficial verifica (deploy_com_bancada.sh): /api/ → 200. O .fr não tem /api/health.
            code, ms, body = await http_get(url.rstrip("/") + "/api/")
            if code != 200:
                out.append(Finding(self.name, "http_health", f"{s}: /api/ -> {code} ({body[:80]})", body, s,
                                   ["restart_backend", "rollback_backend"], severity="critica"))
            elif ms > slow_ms:
                out.append(Finding(self.name, "lento", f"{s}: /api/health demorou {int(ms)} ms", "", s, ["restart_backend"], severity="baixa"))
        rc, ps = await self.sh.run("docker ps -a --format '{{.Names}}|{{.Status}}'", 20)
        for s in ("pt", "fr"):
            line = next((l for l in ps.splitlines() if l.startswith(self.container(s) + "|")), "")
            if rc == 0 and (not line or "Restarting" in line or "Exited" in line):
                out.append(Finding(self.name, "container", f"{s}: contentor {line.split('|')[-1] if line else 'ausente'}",
                                   ps[-1500:], s, ["restart_backend", "rollback_backend"], severity="critica"))
        free = await self.espaco_livre_gb()
        if free is not None and free < self.mem.tunable("cp.min_free_gb", 15):
            out.append(Finding(self.name, "disco", f"/data só com {free} GB livres", f"{free}G", "data", ["prune_docker"], severity="critica"))
        for s in ("pt", "fr"):
            rc, logs = await self.sh.run(f"docker logs --since {int(self.cfg.probe_every) + 30}s {self.container(s)} 2>&1 | tail -4000", 30)
            for tb in tracebacks(logs):
                last = tb.strip().splitlines()[-1]
                if RUIDO.search(last):
                    continue                  # interrupções normais de um reinício/paragem, não são erros do programa
                aurora = bool(re.search(r"aurora", tb, re.I))
                out.append(Finding("aurora" if aurora else self.name, "traceback", f"{s}: {last[:200]}", tb, s,
                                   [] if aurora else ["code_fix"], code=not aurora))
        if time.time() - self._last_smoke > self.cfg.smoke_every:
            self._last_smoke = time.time()
            out += await self.smoke()
        return out

    async def smoke(self) -> list[Finding]:
        out = []
        for url in self.cfg.cp_sites:
            s = self.site_key(url)
            rc, txt = await self.sh.run(f"docker exec {self.container(s)} sh -c 'cd /app/backend && timeout 600 python -m bancada.smoke {shlex.quote(url)}'", 700)
            if rc in (126, 127) or "No such container" in txt or "Cannot connect to the Docker daemon" in txt:
                continue                      # sem Docker/contentor: isso já é apanhado pela sonda «container»
            reg = [l for l in txt.splitlines() if re.search(r"regress|REGRESS|FALH", l)]
            if rc != 0 or reg:
                out.append(Finding(self.name, "bancada", f"{s}: bancada em produção com {len(reg) or 'erros'} regressões",
                                   "\n".join(reg)[-4000:] or txt[-3000:], s, ["code_fix"], code=True))
        return out

    # ---------------- ações (N0, reversíveis)
    async def deploy_em_curso(self) -> bool:
        # lê /proc diretamente (o contentor vê os processos do servidor com pid: host); não depende do pgrep
        rc, o = await self.sh.run("for f in /proc/[0-9]*/cmdline; do tr '\\0' ' ' < $f 2>/dev/null; echo; done "
                                  "| grep -E 'deploy_com_bancada|job_run\\.sh|docker compose (build|up)' | grep -v -E 'grep|sentinela|/proc/' || true", 20)
        return any(l.strip() for l in o.splitlines() if "not found" not in l)

    async def idade_contentor_s(self, site: str) -> float | None:
        rc, o = await self.sh.run(f"docker inspect {self.container(site)} --format '{{{{.State.StartedAt}}}}'", 15)
        try:
            from datetime import datetime, timezone
            t = datetime.fromisoformat(o.strip().split(".")[0].replace("Z", "")).replace(tzinfo=timezone.utc)
            return (datetime.now(timezone.utc) - t).total_seconds()
        except ValueError:
            return None

    async def act(self, action: str, f: Finding) -> tuple[bool, str]:
        s, stack = f.target, shlex.quote(self.cfg.cp_stack_dir)
        if await self.deploy_em_curso():
            return False, "há um deploy em curso: não mexo"
        if action == "rollback_backend":
            # voltar atrás só faz sentido se o site foi atualizado há pouco (foi a versão nova que o partiu)
            idade = await self.idade_contentor_s(s)
            rc, ids = await self.sh.run(f"docker image inspect construpilot/backend-{s}:atual construpilot/backend-{s}:anterior --format '{{{{.Id}}}}'", 15)
            iguais = len(set(ids.split())) < 2
            if idade is None or idade > ROLLBACK_MAX_IDADE_S or iguais:
                return False, "voltar atrás não se aplica (o site não foi atualizado há pouco)"
        if action == "restart_backend" and s in ("pt", "fr"):
            rc, o = await self.sh.run(f"cd {stack} && docker compose restart backend-{s}", 180)
        elif action == "rollback_backend" and s in ("pt", "fr"):
            rc, o = await self.sh.run(f"cd {stack} && docker tag construpilot/backend-{s}:anterior construpilot/backend-{s}:atual "
                                      f"&& docker compose up -d --no-build backend-{s}", 240)
        elif action == "prune_docker":
            rc, o = await self.sh.run("docker builder prune -a -f; docker image prune -f", 300)
        else:
            return False, f"ação desconhecida: {action}"
        await asyncio.sleep(SETTLE if action != "prune_docker" else 0)
        return rc == 0, o[-800:]

    async def verify(self, f: Finding) -> bool:
        again = [x for x in await self.probe_family(f.family) if x.target == f.target]
        return not again

    async def probe_family(self, family: str) -> list[Finding]:
        saved, self._last_smoke = self._last_smoke, time.time()       # nunca relança a bancada numa verificação
        try:
            return [x for x in await self.probe() if x.family == family]
        finally:
            self._last_smoke = saved


# ======================================================================================== Aurora
AURORA_UNITS = ["aurora-core", "aurora-gateway", "aurora-worker", "ollama"]


class Aurora:
    name = "aurora"

    def __init__(self, cfg, mem, shell: Shell | None = None):
        self.cfg, self.mem, self.sh = cfg, mem, shell or Shell()
        self.fornecedor = "scw"

    def ssh(self, cmd: str) -> str:
        return (f"ssh -i {shlex.quote(self.cfg.aurora_ssh_key)} -o BatchMode=yes -o ConnectTimeout=8 "
                f"-o StrictHostKeyChecking=accept-new {shlex.quote(self.cfg.aurora_ssh)} {shlex.quote(cmd)}")

    async def gpu_on(self) -> bool | None:
        """True/False pelo porteiro; None se não houver forma de saber (então assume-se ligada se o SSH responder)."""
        if self.cfg.aurora_public and self.cfg.aurora_key and not self.cfg.aurora_status_cmd:
            base = self.cfg.aurora_public.rstrip("/").removesuffix("/v1")
            code, _, body = await http_get(base + "/porteiro/estado", {"Authorization": "Bearer " + self.cfg.aurora_key}, 30)
            if code == 200:
                b = body.replace(" ", "")
                self.fornecedor = "runpod" if '"fornecedor":"rp' in b or '"fornecedor":"runpod' in b else "scw"
                return '"ligada"' in b
            return None
        if self.cfg.aurora_status_cmd:
            rc, o = await self.sh.run(self.cfg.aurora_status_cmd, 20)
            return rc == 0 and bool(re.search(r"\b(on|ligad[ao]|running|ready)\b", o, re.I))
        if self.cfg.aurora_ssh:
            rc, _ = await self.sh.run(self.ssh("true"), 15)
            return rc == 0
        return None

    async def probe(self) -> list[Finding]:
        out: list[Finding] = []
        on = await self.gpu_on()
        if on is False:
            # GPU desligada (normal, poupança): só se verifica que o porteiro responde
            if self.cfg.aurora_public:
                code, _, body = await http_get(self.cfg.aurora_public.rstrip("/").removesuffix("/v1") + "/porteiro/estado",
                                               {"Authorization": "Bearer " + self.cfg.aurora_key} if self.cfg.aurora_key else {}, 15)
                if code is None or code >= 500:
                    out.append(Finding(self.name, "porteiro", f"porteiro sem resposta ({body})", body, "porteiro",
                                       ["failover_gpu"], severity="critica"))
            return out
        hdr = {"Authorization": "Bearer " + self.cfg.aurora_key} if self.cfg.aurora_key else {}
        if self.cfg.aurora_public:
            base = self.cfg.aurora_public.rstrip("/").removesuffix("/v1")
            code, ms, body = await http_get(base + "/health", hdr)
            if code != 200:
                out.append(Finding(self.name, "http_health", f"/health -> {code} ({body[:80]})", body, "gateway",
                                   ["restart_unit:aurora-gateway", "restart_unit:aurora-core", "failover_gpu"], severity="critica"))
            code, ms, body = await http_get(base + "/v1/models", hdr)
            if code == 200 and '"data": []' in body.replace('"data":[]', '"data": []'):
                out.append(Finding(self.name, "modelos", "nenhum modelo de produção carregado", body, "ollama",
                                   ["reload_models", "restart_unit:ollama"], severity="critica"))
        if not self.cfg.aurora_ssh or self.fornecedor != "scw":
            return out                    # na GPU de reserva (RunPod) não há SSH: fica só a vigilância pelo porteiro
        rc, st = await self.sh.run(self.ssh("for u in " + " ".join(AURORA_UNITS) + "; do echo $u=$(systemctl is-active $u); done"), 30)
        for line in st.splitlines():
            u, _, state = line.partition("=")
            if u in AURORA_UNITS and state.strip() not in ("active", ""):
                out.append(Finding(self.name, "servico", f"{u} está {state.strip()}", st, u, [f"restart_unit:{u}"], severity="critica"))
        rc, logs = await self.sh.run(self.ssh(f"tail -c 400000 /var/log/aurora/core.out /var/log/aurora/gateway.out 2>/dev/null"), 30)
        for tb in tracebacks(logs):
            out.append(Finding(self.name, "traceback", tb.strip().splitlines()[-1][:200], tb, "core", ["code_fix"], code=True))
        rc, g = await self.sh.run(self.ssh("nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader,nounits; "
                                           "df --output=avail -BG / | tail -1; cat $(ls -t /root/noturno/relatorio_*.txt 2>/dev/null | head -1) 2>/dev/null | head -3"), 30)
        nums = [int(x) for x in re.findall(r"\d+", g.splitlines()[0])] if g.strip() else []
        if len(nums) >= 2 and nums[1] and nums[0] / nums[1] > self.mem.tunable("aurora.gpu_mem_max", 0.97):
            out.append(Finding(self.name, "gpu_mem", f"memória da GPU a {nums[0]}/{nums[1]} MiB", g, "ollama",
                               ["unload_idle_models", "restart_unit:ollama"]))
        if len(g.splitlines()) > 1:
            free = int(re.sub(r"\D", "", g.splitlines()[1]) or 999)
            if free < self.mem.tunable("aurora.min_free_gb", 20):
                out.append(Finding(self.name, "disco", f"disco da GPU com {free} GB livres", g, "disco", ["clean_scratch"]))
        if "ERRO" in g:
            out.append(Finding(self.name, "noturno", "o ciclo noturno terminou em ERRO (produção ficou intacta)", g, "noturno",
                               [], severity="baixa"))
        return out

    async def act(self, action: str, f: Finding) -> tuple[bool, str]:
        if action != "failover_gpu" and not self.cfg.aurora_ssh:
            return False, "AURORA_SSH não configurado"
        if action.startswith("restart_unit:"):
            unit = action.split(":", 1)[1]
            if unit not in AURORA_UNITS + ["aurora-img", "aurora-video", "aurora-visao", "aurora-vozid"]:
                return False, "serviço não permitido"
            rc, o = await self.sh.run(self.ssh(f"systemctl restart {unit} && sleep 15 && systemctl is-active {unit}"), 120)
        elif action == "reload_models":
            rc, o = await self.sh.run(self.ssh(
                "for m in $(grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL|CORE_THINK_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2); do "
                "curl -s -m 300 http://127.0.0.1:11434/api/generate -d \"{\\\"model\\\":\\\"$m\\\",\\\"prompt\\\":\\\"ok\\\",\\\"keep_alive\\\":-1,"
                "\\\"options\\\":{\\\"num_predict\\\":1}}\" >/dev/null; done; echo feito"), 900)
        elif action == "unload_idle_models":
            rc, o = await self.sh.run(self.ssh(
                "P=$(grep -E '^(CORE_PRO_MODEL|CORE_FAST_MODEL|CORE_THINK_MODEL)=' /etc/aurora/aurora.env | cut -d= -f2); "
                "for m in $(curl -s http://127.0.0.1:11434/api/ps | python3 -c 'import json,sys; print(\" \".join(x[\"name\"] for x in json.load(sys.stdin).get(\"models\",[])))'); do "
                "echo \"$P\" | grep -qx \"$m\" || curl -s http://127.0.0.1:11434/api/generate -d \"{\\\"model\\\":\\\"$m\\\",\\\"keep_alive\\\":0}\" >/dev/null; done; echo feito"), 120)
        elif action == "clean_scratch":
            rc, o = await self.sh.run(self.ssh("find /scratch -mindepth 1 -maxdepth 2 -mtime +3 -name 'tmp*' -exec rm -rf {} + ; "
                                               "journalctl --vacuum-size=500M; df -h / | tail -1"), 300)
        elif action == "failover_gpu":
            if not self.cfg.aurora_failover_cmd:
                return False, "AURORA_FAILOVER_CMD não configurado"
            rc, o = await self.sh.run(self.cfg.aurora_failover_cmd, 900)
        else:
            return False, f"ação desconhecida: {action}"
        return rc == 0, o[-800:]

    async def verify(self, f: Finding) -> bool:
        again = [x for x in await self.probe() if x.family == f.family and x.target == f.target]
        return not again
