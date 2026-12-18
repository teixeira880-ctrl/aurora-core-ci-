"""Cloudflare Tunnel management. The tunnel may only point at the authorised gateway (127.0.0.1:<gateway port>); any security failure blocks exposure.
Quick Tunnel (temporary trycloudflare address, changes on every restart) vs Named Tunnel (permanent; token in the Credential Manager)."""
import asyncio, glob, os, re, shutil, socket, time
from pathlib import Path
import httpx, psutil
from . import procs, secrets_store as sec

METRICS = "127.0.0.1:20241"
ADMIN_PATHS = ["/admin", "/admin/api/session", "/admin/api/keys", "/v1/system", "/v1/guardian/status", "/openapi.json", "/docs", "/metrics", "/v1/stats"]
EXE_GUESS = [r"C:\Program Files (x86)\cloudflared\cloudflared.exe", r"C:\Program Files\cloudflared\cloudflared.exe", r"C:\Program Files\Cloudflare\Cloudflared\cloudflared.exe"]
SCHEME = os.environ.get("AUA_TUNNEL_SCHEME", "https")       # test hook ONLY (Linux simulation points the fake tunnel at the local gateway over http); never set on a real install
URL_RE = re.compile(r"https://[a-z0-9][a-z0-9\-]*\.trycloudflare\.com")
# (regex on the cloudflared log) -> (cause, solution). Order matters: first match wins. Only causes that the log really shows are reported.
LOG_CAUSES = [
    (re.compile(r"no such host|lookup [^\n]* (on|failed)|dial tcp: lookup|Temporary failure in name resolution", re.I), "O Windows não conseguiu resolver o nome do serviço Cloudflare (DNS).",
     "Verifique a ligação à Internet. Se estiver ligado, mude o DNS do adaptador para 1.1.1.1 / 8.8.8.8 ou desative VPN/filtros DNS."),
    (re.compile(r"x509|certificate|tls: |TLS handshake", re.I), "A ligação segura ao Cloudflare foi rejeitada (certificado/TLS): normalmente um antivírus, firewall ou proxy a inspecionar HTTPS.",
     "Desative a inspeção HTTPS para cloudflared.exe no antivírus/firewall ou use outra rede."),
    (re.compile(r"429|Too Many Requests|rate.?limit|1015", re.I), "O Cloudflare limitou temporariamente a criação de túneis (demasiados pedidos).", "Aguarde 5–10 minutos e tente de novo."),
    (re.compile(r"failed to request quick Tunnel|api\.trycloudflare\.com", re.I), "Não foi possível contactar api.trycloudflare.com (criação do endereço temporário).",
     "Verifique a Internet, o firewall/antivírus (HTTPS saída, porta 443) e proxies. Teste no browser: https://api.trycloudflare.com"),
    (re.compile(r"failed to dial to edge|quic|no recent network activity|7844|i/o timeout|connectex", re.I), "A ligação ao Cloudflare (porta 7844, QUIC/UDP) está bloqueada ou muito lenta.",
     "A Aurora tenta automaticamente o protocolo HTTP/2. Se continuar, liberte a porta 7844 (UDP e TCP) no firewall ou use outra rede."),
    (re.compile(r"address already in use|only one usage of each socket|bind:", re.I), "A porta de métricas do cloudflared já está ocupada por outro processo.", "Feche outros cloudflared (Gestor de Tarefas) e tente de novo."),
    (re.compile(r"Access is denied|Acesso negado|permission denied", re.I), "O Windows ou o antivírus bloqueou a execução do cloudflared.exe.", "Permita cloudflared.exe no antivírus/SmartScreen e tente de novo."),
]


FIX = {"gateway responde": "Inicie a Aurora: o Gateway tem de estar ligado.", "API exige autenticação": "Reinicie a Aurora: o Gateway em execução não está a exigir chave de acesso.",
       "endpoints administrativos": "Reinicie a Aurora com o código atual. Não é seguro expor enquanto isto falhar.", "identidade do código": "Reinicie a Aurora para o código em disco ficar ativo.",
       "todos os serviços só em localhost": "Há um serviço a ouvir fora de 127.0.0.1 (ver detalhe): reinicie-o apenas em localhost.", "palavra-passe administrativa": "Defina a palavra-passe da dashboard em Configurações.",
       "cloudflared disponível": "Instale com «winget install Cloudflare.cloudflared» ou indique o caminho em Configurações."}


def explain_log(text):
    """(cause, fix) from the cloudflared log, or (None, None). Pure function: used by activation and by the diagnostic."""
    for rx, cause, fix in LOG_CAUSES:
        if rx.search(text or ""): return cause, fix
    return None, None


def free_port(lo=20241, hi=20262):
    for p in range(lo, hi):
        with socket.socket() as sk:
            try: sk.bind(("127.0.0.1", p)); return p
            except OSError: continue
    return None



class TunnelError(Exception): pass


def _arg(c, flag): return next((c[i + 1] for i, x in enumerate(c[:-1]) if x == flag), None)


class Tunnel:
    def __init__(self, mgr): self.m = mgr; self.ext = None; self._pf_busy = False

    def find(self):
        out = []
        for p in psutil.process_iter(["name"]):
            if "cloudflared" not in (p.info["name"] or "").lower():
                continue
            try:
                c = p.cmdline()
                created = p.create_time()
            except psutil.Error:
                continue
            out.append({"pid": p.pid, "created": created, "target": _arg(c, "--url"), "metrics": _arg(c, "--metrics"),
                        "named": ("run" in c) or ("--token" in c) or ("--hostname" in c) or bool(os.environ.get("TUNNEL_TOKEN") and "--url" not in c)})
        return out

    def is_ours(self, f):
        """Only a cloudflared that exposes our gateway (--url on the gateway port) or that we started ourselves is ours to stop; anything else belongs to someone else."""
        rec = self.m.st["tunnel"].get("rec") or {}
        if rec.get("pid") == f["pid"]: return True
        tgt = (f.get("target") or "").replace("localhost", "127.0.0.1").rstrip("/")
        return tgt.endswith(":%d" % self.m.ports["gateway"])

    def exe_candidates(self):
        """Where cloudflared may live. The supervisor runs from pythonw/Task Scheduler and may NOT see the PATH of the user's interactive PowerShell, so besides shutil.which
        we read the machine+user PATH straight from the registry and try the usual install locations (winget, choco, scoop, Program Files, Downloads, running process)."""
        c = [self.m.cfg["tunnel"].get("cloudflared") or "", shutil.which("cloudflared") or "", str(self.m.ROOT / "tools" / "cloudflared.exe"), str(self.m.ROOT / "cloudflared.exe"), *EXE_GUESS]
        if os.name == "nt":
            env = os.environ.get; la, pf, up = env("LOCALAPPDATA", ""), env("ProgramFiles", r"C:\Program Files"), env("USERPROFILE", "")
            c += [la + r"\Microsoft\WinGet\Links\cloudflared.exe", env("ProgramData", r"C:\ProgramData") + r"\chocolatey\bin\cloudflared.exe", up + r"\scoop\shims\cloudflared.exe", r"C:\cloudflared\cloudflared.exe",
                  pf + r"\cloudflared\cloudflared.exe", up + r"\.cloudflared\cloudflared.exe"]
            c += sorted(glob.glob(la + r"\Microsoft\WinGet\Packages\Cloudflare.cloudflared*\cloudflared.exe")) + sorted(glob.glob(up + r"\Downloads\cloudflared*.exe"))
            try:
                import winreg
                for hive, sub in ((winreg.HKEY_CURRENT_USER, "Environment"), (winreg.HKEY_LOCAL_MACHINE, r"SYSTEM\CurrentControlSet\Control\Session Manager\Environment")):
                    try:
                        with winreg.OpenKey(hive, sub) as k: path = winreg.QueryValueEx(k, "Path")[0]
                        c += [os.path.join(os.path.expandvars(d), "cloudflared.exe") for d in path.split(";") if d.strip()]
                    except OSError: pass
            except ImportError: pass
        for p in psutil.process_iter(["name"]):
            try:
                if "cloudflared" in (p.info["name"] or "").lower(): c.append(p.exe())
            except psutil.Error: pass
        return [x for x in c if x]

    def exe(self):
        for c in self.exe_candidates():
            if Path(c).exists(): return c
        return None

    def _target(self): return "http://127.0.0.1:%d" % self.m.ports["gateway"]

    async def info(self, found=None):
        if found is None:
            found = await asyncio.to_thread(self.find)
        res = {"running": bool(found), "mode": None, "external_url": None, "ready": None, "uptime_s": None, "target": None, "adopted": False,
               "warnings": [], "cloudflared_found": bool(await asyncio.to_thread(self.exe)), "configured_mode": self.m.cfg["tunnel"]["mode"], "url_changed": self.m.state.get("tunnel", {}).get("url_changed_at")}
        if not found: return res
        p = found[0]; res.update(target=p["target"], uptime_s=int(time.time() - p["created"]), mode="named" if p["named"] else "quick")
        rec = self.m.st["tunnel"]["rec"]; res["adopted"] = not (rec and rec.get("pid") == p["pid"])
        if len(found) > 1: res["warnings"].append("Há %d processos cloudflared (esperado 1)." % len(found))
        if p["target"] and not re.search(r"(127\.0\.0\.1|localhost):%d\b" % self.m.ports["gateway"], p["target"]):
            res["warnings"].append("O túnel aponta para %s e não para o gateway (127.0.0.1:%d): exposição indevida. Pare-o." % (p["target"], self.m.ports["gateway"]))
        cands = [p["metrics"]] if p["metrics"] else ["127.0.0.1:%d" % x for x in range(20241, 20262)]
        async with httpx.AsyncClient(timeout=1.5, trust_env=False) as c:
            for mt in cands:
                try:
                    q = await c.get("http://%s/quicktunnel" % mt)
                    if q.status_code == 200 and q.json().get("hostname"): res["external_url"] = SCHEME + "://" + q.json()["hostname"]
                    rd = await c.get("http://%s/ready" % mt)
                    if rd.status_code in (200, 503): res["ready"] = rd.json()
                    if res["external_url"] or res["ready"]: break
                except Exception: continue
        if res["mode"] == "named" and not res["external_url"]: res["external_url"] = ("https://" + self.m.cfg["tunnel"]["named_hostname"]) if self.m.cfg["tunnel"].get("named_hostname") else None
        if not res["external_url"]: res["warnings"].append("Endereço externo não detetável (túnel sem --metrics). Reiniciar o túnel por aqui torna-o visível, mas o endereço temporário muda.")
        last = self.m.state.setdefault("tunnel", {})
        if res["external_url"] and last.get("last_url") and last["last_url"] != res["external_url"]:
            last["url_changed_at"] = int(time.time()); res["url_changed"] = last["url_changed_at"]; self.m.log("tunnel_url_changed", "tunnel", True, "%s -> %s" % (last["last_url"], res["external_url"]))
        if res["external_url"]: last["last_url"] = res["external_url"]; self.m.save_state()
        return res

    async def preflight(self, for_adoption=False, force=True):
        """Critical checks before exposing the gateway. Returns (all_critical_ok, [ {check, ok, critical, detail} ]). Probes use deliberately invalid keys, which feed the gateway's
        failure throttle, so the dashboard's polling reuses a 60 s cached result (force=False); starting/adopting always re-checks."""
        c = getattr(self, "_pf", None)
        if not force and c and time.time() - c[0] < 60 and c[1] == for_adoption: return c[2], c[3]
        r = await self._preflight(for_adoption); self._pf = (time.time(), for_adoption, *r); return r

    async def _preflight(self, for_adoption=False):
        out = []; m = self.m; gw = "http://127.0.0.1:%d" % m.ports["gateway"]
        def add(n, ok, d="", crit=True): out.append({"check": n, "ok": bool(ok), "critical": crit, "detail": str(d)[:200], "fix": next((v for k, v in FIX.items() if n.startswith(k)), "")})
        async with httpx.AsyncClient(timeout=6, trust_env=False) as c:
            try: h = await c.get(gw + "/health"); add("gateway responde (guarda ativa)", h.status_code in (200, 401), h.status_code); ver = None
            except Exception as e: add("gateway responde (guarda ativa)", False, type(e).__name__); ver = None
            for label, hdr in (("sem chave", {}), ("com chave inválida", {"Authorization": "Bearer chavedatuaaurora_invalida_teste"})):
                try: r = await c.get(gw + "/v1/models", headers=hdr); add("API exige autenticação (%s)" % label, r.status_code == 401, r.status_code)
                except Exception as e: add("API exige autenticação (%s)" % label, False, type(e).__name__)
            bad = []
            for pth in ADMIN_PATHS:
                try: r = await c.get(gw + pth); (bad.append("%s->%d" % (pth, r.status_code)) if r.status_code not in (401, 403, 404, 405) else None)
                except Exception: bad.append(pth + "->erro")
            add("endpoints administrativos bloqueados no gateway (%d testados)" % len(ADMIN_PATHS), not bad, bad[:4])
        ok_ver, why = m.code_identity(ver); add("identidade do código em execução", ok_ver, why)
        notloop = [(p, l) for p in (m.ports["core"], m.ports["gateway"], m.ports["worker"], m.ports["ollama"]) for l in procs.listeners(p) if l["addr"] not in procs.LOOP]
        add("todos os serviços só em localhost", not notloop, notloop[:2])
        add("palavra-passe administrativa definida", m.admin_configured(), "", crit=True)
        if not for_adoption:
            add("modo não é «exclusivamente local»", m.cfg["runtime_mode"] == "server", m.cfg["runtime_mode"])
            add("cloudflared disponível", bool((await asyncio.to_thread(self.exe))), "", crit=True)
            if m.cfg["tunnel"]["mode"] == "named": add("Named Tunnel: token guardado no Credential Manager", bool(sec.get("cloudflare_tunnel_token")), "")
        add("modo de manutenção desativado", not m.cfg["maintenance"], "", crit=False)
        return all(x["ok"] for x in out if x["critical"]), out

    STEPS = [("services", "Verificar serviços"), ("security", "Verificar segurança"), ("start", "Iniciar cloudflared"), ("follow", "Seguir a ligação"),
             ("url", "Obter o endereço público"), ("verify", "Confirmar que o túnel responde"), ("base", "Mostrar o Base URL")]

    def job(self): return self.m.jobs.get("tunnel_activate")

    def _step(self, sid, state, detail="", fix=""):
        j = self.job()
        for x in j["steps"]:
            if x["id"] == sid: x.update(state=state, detail=str(detail)[:300], fix=fix)

    def _log_since(self, pos):
        try:
            with open(self.m.LOGS / "cloudflared.log", "rb") as f: f.seek(pos); return f.read().decode("utf-8", "replace")
        except OSError: return ""

    def _spawn(self, exe, port, proto=None):
        m = self.m; env = {k: v for k, v in os.environ.items() if k not in ("AURORA_API_KEY", "AUA_CORE_KEY", "AUA_WORKER_TOKEN", "TUNNEL_TOKEN")}
        if os.name == "nt":      # a service started from the Task Scheduler / pythonw may lack variables that an interactive PowerShell has
            for k, v in (("SystemRoot", r"C:\Windows"), ("USERPROFILE", str(Path.home())), ("TEMP", os.environ.get("TEMP") or r"C:\Windows\Temp")): env.setdefault(k, v)
        flags = ["--no-autoupdate", "--metrics", "127.0.0.1:%d" % port] + (["--protocol", proto] if proto else [])
        if m.cfg["tunnel"]["mode"] == "named": env["TUNNEL_TOKEN"] = sec.get("cloudflare_tunnel_token") or ""; cmd = [exe, "tunnel", *flags, "run"]
        else: cmd = [exe, "tunnel", *flags, "--url", self._target()]
        try: pos = (m.LOGS / "cloudflared.log").stat().st_size
        except OSError: pos = 0
        rec = procs.spawn(cmd, env, m.ROOT, m.LOGS / "cloudflared.log", "tunnel"); m.st["tunnel"].update(rec=rec, desired=True, circuit=False, last_error=""); return rec, pos

    @staticmethod
    def _kill(rec):
        p = procs.proc_of(rec)
        if p is not None: procs.terminate(p, 5)

    async def activate(self, by="dashboard"):
        """«Ativar acesso externo»: the whole procedure as visible steps, each with the real result and, on failure, the concrete cause and what to do. The security checks are NOT
        relaxed: the only thing the explicit activation does is move the runtime mode to «server», which is exactly what the user asks for by activating."""
        m = self.m
        if self.job() and self.job()["state"] == "running": return self.job()
        j = m.jobs["tunnel_activate"] = {"state": "running", "ok": None, "started": int(time.time()), "steps": [{"id": a, "label": b, "state": "pending", "detail": "", "fix": ""} for a, b in self.STEPS],
                                          "cause": None, "fix": None, "url": None, "base_url": None, "checks": [], "output": ""}
        prev_mode = m.cfg["runtime_mode"]; spawned = None

        def fail(sid, cause, fix=""):
            self._step(sid, "fail", cause, fix); j.update(state="done", ok=False, cause=cause, fix=fix, ended=int(time.time())); m.log("tunnel_activate_failed", "tunnel", False, "%s: %s" % (sid, cause), by)
        async with m.locks["tunnel"]:
            m.set_busy("tunnel", "STARTING")
            try:
                # 1. services
                self._step("services", "running"); found = (await asyncio.to_thread(self.find))
                gw = m.st["gateway"]["state"]
                if not found and gw not in ("ONLINE", "MAINTENANCE"):
                    return fail("services", "O Gateway da Aurora não está ligado (estado: %s): sem ele não há nada para expor." % gw, "Clique em «Iniciar Aurora» e depois em «Ativar acesso externo».") or j
                self._step("services", "ok", "Gateway ligado" if not found else "túnel já em execução (reutilizado)")
                # 2. security (never relaxed); explicit activation = server mode
                self._step("security", "running")
                if prev_mode != "server": m.cfg["runtime_mode"] = "server"; m.save_cfg(); m.log("mode_server", "", True, "ativado por «Ativar acesso externo»", by)
                ok, checks = await self.preflight(for_adoption=bool(found)); j["checks"] = checks; bad = [x for x in checks if x["critical"] and not x["ok"] and not x["check"].startswith("cloudflared disponível")]     # a missing cloudflared is reported by the «start» step with the searched paths
                if bad: return fail("security", "Verificação de segurança falhou: %s (%s)." % (bad[0]["check"], bad[0]["detail"] or "sem detalhe"), bad[0].get("fix") or "Corrija e tente de novo.") or j
                self._step("security", "ok", "%d verificações críticas aprovadas (gateway protegido, endpoints administrativos bloqueados, só localhost)" % sum(1 for x in checks if x["critical"]))
                # 3. start cloudflared
                self._step("start", "running"); proto = None; port = None; pos = 0
                if found: self._step("start", "ok", "já em execução (pid %d)" % found[0]["pid"])
                else:
                    exe = (await asyncio.to_thread(self.exe))
                    if not exe:
                        tried = [c for c in self.exe_candidates()][:5]
                        return fail("start", "O ficheiro cloudflared.exe não foi encontrado (procurado em: %s…)." % "; ".join(tried), "Instale com «winget install Cloudflare.cloudflared» ou indique o caminho em Configurações → Cloudflare.") or j
                    port = free_port()
                    if port is None: return fail("start", "Não há porta de métricas livre entre 20241 e 20261.", "Feche processos cloudflared antigos no Gestor de Tarefas.") or j
                    spawned, pos = await asyncio.to_thread(self._spawn, exe, port); await asyncio.sleep(1.5)
                    if not procs.proc_of(spawned):
                        cause, fix = explain_log(self._log_since(pos)); return fail("start", cause or "O cloudflared terminou ao arrancar (código %s)." % procs.exit_code(spawned["pid"]), fix or "Veja o registo cloudflared em Logs.") or j
                    self._step("start", "ok", "cloudflared iniciado (pid %d, %s)" % (spawned["pid"], Path(exe).name))
                # 4-5. follow the connection and extract the address
                self._step("follow", "running"); t0 = time.time(); inf = None; url = None; limit = 90; tried_h2 = False
                while time.time() - t0 < limit:
                    await asyncio.sleep(1.5); inf = await self.info(); txt = self._log_since(pos) if spawned else ""
                    if spawned and not procs.proc_of(spawned):
                        cause, fix = explain_log(txt); return fail("follow", cause or "O cloudflared terminou antes de ligar (código %s)." % procs.exit_code(spawned["pid"]), fix or "Veja o registo cloudflared em Logs.") or j
                    url = inf.get("external_url") or (URL_RE.search(txt).group(0) if txt and m.cfg["tunnel"]["mode"] != "named" and URL_RE.search(txt) else None)
                    conns = (inf.get("ready") or {}).get("readyConnections", 0); el = int(time.time() - t0)
                    self._step("follow", "running", ("ligação ativa (%d)" % conns) if conns else "a estabelecer ligação ao Cloudflare… %ds" % el)
                    if conns >= 1 and url: break
                    if spawned and not tried_h2 and el >= 30 and not conns:       # QUIC (UDP 7844) is often filtered: retry once over HTTP/2 (TCP), which is the usual fix
                        tried_h2 = True; self._step("follow", "running", "sem ligação ao fim de 30 s por QUIC: a tentar HTTP/2"); await asyncio.to_thread(self._kill, spawned)
                        spawned, pos = await asyncio.to_thread(self._spawn, exe, port, "http2"); t0 = time.time()
                else:
                    cause, fix = explain_log(self._log_since(pos) if spawned else "")
                    return fail("follow", cause or "Sem ligação ao Cloudflare ao fim de %ds (sem erro explícito no registo)." % limit, fix or "Verifique a Internet e o firewall; veja o registo cloudflared em Logs.") or j
                self._step("follow", "ok", "ligação ao Cloudflare ativa" + (" (HTTP/2)" if tried_h2 else ""))
                if not url: return fail("url", "O cloudflared ligou mas não indicou o endereço público.", "Desative e ative de novo o acesso externo.") or j
                self._step("url", "ok", url); j["url"] = url
                # 6. the tunnel really answers, and the administration is NOT reachable through it
                self._step("verify", "running"); last = ""; good = False
                # The connection can be ready before a new Quick Tunnel hostname resolves.
                public_wait = 150 if m.cfg["tunnel"]["mode"] == "quick" else 45
                deadline = time.monotonic() + public_wait
                async with httpx.AsyncClient(timeout=8, trust_env=False) as c:
                    while time.monotonic() < deadline and not good:
                        try:
                            r = await c.get(url + "/v1/models")
                            last = "HTTP %d" % r.status_code
                            if r.status_code == 200:
                                return fail("verify", "O Gateway público respondeu sem autenticação.") or j
                            good = r.status_code == 401
                        except Exception as e: last = type(e).__name__
                        if not good: await asyncio.sleep(2.5)
                    if not good: return fail("verify", "O endereço %s não confirmou a autenticação ao fim de %d s (%s). O DNS do endereço temporário pode demorar ou estar bloqueado." % (url, public_wait, last), "Verifique o DNS e volte a ativar o túnel.") or j
                    leaked = []
                    for pth in ("/admin", "/admin/api/session", "/admin/api/control/status", "/v1/guardian/status"):
                        try:
                            r = await c.get(url + pth)
                            if r.status_code == 200 or (pth.startswith("/admin") and r.status_code not in (401, 403, 404, 405)): leaked.append("%s→%d" % (pth, r.status_code))
                        except httpx.HTTPError: leaked.append("%s→sem resposta" % pth)
                    if leaked:
                        await self.stop(); return fail("verify", "A administração está acessível pelo túnel (%s). O túnel foi fechado." % ", ".join(leaked), "Não use o acesso externo; reinicie a Aurora e contacte o suporte.") or j
                self._step("verify", "ok", "responde (%s) e a administração não está exposta" % last)
                # 7. base url
                base = url + "/v1"; j["base_url"] = base; self._step("base", "ok", base)
                m.st["tunnel"]["desired"] = True; m.save_state(); m.log("tunnel_start", "tunnel", True, url, by); m.tinfo, m.tinfo_t = await self.info(), time.time(); j.update(state="done", ok=True, ended=int(time.time())); return j
            except Exception as e:
                cause = "Erro inesperado: %s" % type(e).__name__; run = next((x["id"] for x in j["steps"] if x["state"] == "running"), "start"); fail(run, cause, "Veja o registo do supervisor em Logs.")
                return j
            finally:
                if j["ok"] is not True:
                    if spawned: await asyncio.to_thread(self._kill, spawned)      # never leave a half-open tunnel behind
                    if spawned:
                        m.st["tunnel"].update(desired=False, rec=None)
                        m.save_state()
                    if prev_mode != "server" and m.cfg["runtime_mode"] == "server": m.cfg["runtime_mode"] = prev_mode; m.save_cfg()
                m.set_busy("tunnel", None)

    async def start(self):
        """Used by server mode / the watchdog: the same procedure, as an exception for callers that expect one."""
        if (await asyncio.to_thread(self.find)): raise TunnelError("O Cloudflare Tunnel já está a correr (não foi reiniciado).")
        j = await self.activate("supervisor")
        if not j["ok"]: raise TunnelError("%s %s" % (j["cause"], j["fix"] or ""))
        return await self.info()

    async def stop(self):
        m = self.m; m.set_busy("tunnel", "STOPPING")
        try:
            n = 0
            for f in (await asyncio.to_thread(self.find)):
                if not self.is_ours(f): m.log("tunnel_stop_skipped", "tunnel", True, "cloudflared pid %d não aponta para o gateway da Aurora: não tocado" % f["pid"]); continue
                try: await asyncio.to_thread(procs.terminate, psutil.Process(f["pid"]), 8); n += 1
                except psutil.Error: pass
            m.st["tunnel"].update(desired=False, rec=None, last_error=""); m.tinfo = None; m.log("tunnel_stop", "tunnel", True, "%d processo(s)" % n); m.save_state(); return n
        finally: m.set_busy("tunnel", None)

    async def check_external(self):
        """«Testar ligação»: asks the PUBLIC address (through the Internet, as a client would) and reports the real cause of a failure. Result is kept in self.ext."""
        inf = await self.info(); t0 = time.time()
        if not inf.get("external_url"): r = {"ok": False, "detail": "sem endereço externo conhecido", "cause": "O acesso externo não está ativo.", "fix": "Clique em «Ativar acesso externo»."}
        else:
            url = inf["external_url"]; r = {"url": url, "base_url": url + "/v1"}
            try:
                async with httpx.AsyncClient(timeout=15, trust_env=False) as c: x = await c.get(url + "/health")
                r.update(ok=x.status_code in (200, 401), status=x.status_code, ms=int((time.time() - t0) * 1000))
                if x.status_code in (530, 1033, 502, 504): r.update(ok=False, cause="O endereço existe mas o túnel já não está ligado ao Cloudflare (HTTP %d)." % x.status_code, fix="Desative e ative de novo o acesso externo.")
                elif not r["ok"]: r.update(cause="Resposta inesperada (HTTP %d)." % x.status_code, fix="Veja o registo cloudflared e o estado do Gateway.")
            except httpx.ConnectError as e: r.update(ok=False, detail=type(e).__name__, cause="Este computador não conseguiu resolver/ligar ao endereço público (DNS ou Internet).", fix="Verifique a Internet e o DNS; o endereço temporário pode demorar ~1 minuto a propagar.")
            except Exception as e: r.update(ok=False, detail=type(e).__name__, cause="Sem resposta do endereço público em 15 s.", fix="Verifique a Internet; se persistir, desative e ative de novo.")
        r["t"] = int(time.time()); self.ext = r; return r
