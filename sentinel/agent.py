"""O agente: ciclo ao vivo de sondas → decisão da Aurora → ação → verificação → aprendizagem.

Cada agente vigia o seu sistema, avisa o outro quando vê um problema que é do outro, pode pedir-lhe ou fazer ele próprio
uma correção no código do outro (por PR), partilha o que aprendeu e vigia se o outro agente está vivo.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from collections import deque
from datetime import datetime
from zoneinfo import ZoneInfo

from . import perguntas as P
from . import testes as TS
from . import policy
from . import texto as T
from .brain import Brain
from .conversa import Conversa
from .bus import Bus
from .github import GitHub
from .memory import Memory
from .repair import Repairer
from . import systems as S
from .systems import Aurora, ConstruPilot, Finding, Shell

STATUS_REPO = "angelocunha95-cell/aurora-core"
RESOLVE_AFTER = 3       # sondas limpas seguidas para fechar um incidente que desapareceu sozinho
CONFIRMAR = {"http_health": 3, "container": 3, "lento": 5, "modelos": 2, "servico": 2, "porteiro": 3}   # leituras seguidas antes de agir
OBSERVAR_MIN = 30       # nos primeiros 30 min depois de arrancar, só observa e conta o que faria (só casos novos deste arranque)
CODIGO_SUMIDO_S = 6 * 3600   # erro de código (traceback) só fecha «sozinho» depois de 6 h sem aparecer: só surge quando alguém abre a página
REVER_CODIGO_S = 1800        # erro de código aberto mas não visto nesta sonda: volta a ser tratado no máximo a cada 30 min
FAMILIAS_CODIGO = ("traceback", "bancada")
FAMILIAS_CORRIGIVEIS = FAMILIAS_CODIGO + ("teste_utilizador",)   # casos em que a Aurora pode escrever um patch
MAX_CORRECOES_POR_ORDEM = 3   # «corrige tudo»: no máximo 3 correções em paralelo (cada uma clona, testa num contentor e abre um PR)
LIMPEZA_INTERVALO_S = 1800  # no máximo uma limpeza preventiva de /data a cada 30 min
CODE_FIX_BACKOFF = [0, 1800, 7200, 21600]   # nova tentativa de correção: logo, 30 min, 2 h, 6 h — depois escala para o Claude
PREDAWN = (3, 30)
BOM_DIA = (6, 45)       # resumo do estado às 6h45: tudo tem de estar a 100 % antes das 7h       # bancada completa às 3h30: os erros aparecem antes da revisão do Claude às 4h47


class Agent:
    def __init__(self, cfg, shell: Shell | None = None, brain: Brain | None = None, gh: GitHub | None = None):
        self.cfg = cfg
        self.sh = shell or Shell()
        self.mem = Memory(cfg.data_dir / "memoria.sqlite")
        self.brain = brain or Brain(cfg.llm_base, cfg.llm_key, cfg.llm_model)
        self.gh = gh if gh is not None else (GitHub(cfg.github_token) if cfg.github_token else None)
        self.system = (ConstruPilot if cfg.role == "construpilot" else Aurora)(cfg, self.mem, self.sh)
        self.peer_role = "aurora" if cfg.role == "construpilot" else "construpilot"
        self.bus = Bus(cfg.name, cfg.bus_secret, cfg.peer_url)
        self.repairer = Repairer(cfg, self.mem, self.brain, self.gh, self.sh)
        self.busy: set[int] = set()
        self.streak: dict[int, int] = {}
        self.started = time.time()
        self.clean_streak: dict[int, int] = {}
        self.last_seen: dict[int, float] = {}
        self.code_retry: dict[int, float] = {}
        self.ops_log: deque[float] = deque()
        self.ultima_limpeza = 0.0
        self.nightly_merges: dict[str, int] = {}
        self.night_task: asyncio.Task | None = None
        self.sent_to_peer: dict[str, float] = {}
        self.last = {"probe": 0.0, "status": 0.0, "night": 0.0, "lessons": 0.0, "improve": 0.0}
        self.live: list[dict] = []          # última leitura, para o painel
        self.nome = T.NOMES[cfg.role]
        self.conv = Conversa(cfg.feed_url or cfg.aurora_public, cfg.aurora_key)
        self.paused = bool(self.mem.tunable("pausa", 0))

    def say(self, texto: str, tipo: str = "info", iid: int | None = None) -> None:
        self.mem.say(self.nome, texto, tipo, T.ref(self.cfg.role, iid) if iid else "")

    def R(self, iid: int) -> str:
        return T.ref(self.cfg.role, iid)

    # ------------------------------------------------------------------ utilitários
    def now(self) -> datetime:
        return datetime.now(ZoneInfo(self.cfg.tz))

    def repo_key_for(self, f: Finding) -> str:
        if f.system == "aurora":
            return "aurora"
        return "cp-fr" if f.target == "fr" else "cp-pt"

    def ops_budget_ok(self) -> bool:
        t = time.time()
        while self.ops_log and t - self.ops_log[0] > 3600:
            self.ops_log.popleft()
        return len(self.ops_log) < policy.MAX_OPS_ACTIONS_PER_HOUR

    # ------------------------------------------------------------------ ciclo de sondas
    async def tick(self) -> None:
        findings = await self.system.probe()
        self.live = [f.__dict__ | {"detail": f.detail[:300]} for f in findings]
        if not any(f.family == "disco" for f in findings):
            await self.espaco_para_deploys()      # com «disco» aberto, quem trata é o handle()
        seen: set[int] = set()
        for f in findings:
            if f.system != self.cfg.role:
                await self.tell_peer(f)       # problema do outro sistema visto daqui
                continue
            iid, new = self.mem.open_incident(f.system, f.family, f.summary, f.detail, target=f.target, actions=f.actions)
            seen.add(iid)
            self.last_seen[iid] = time.time()
            self.clean_streak.pop(iid, None)
            self.streak[iid] = self.streak.get(iid, 0) + 1
            if new:
                self.mem.log("incidente", f"#{iid} {f.summary}")
                self.say(f"⚠ {self.R(iid)} · Vi um problema: {T.problema(f)}.", "problema", iid)
            if iid not in self.busy and self.streak[iid] >= CONFIRMAR.get(f.family, 1):
                asyncio.create_task(self.handle(iid, f))
        for k in [k for k in self.streak if k not in seen]:
            self.streak.pop(k)
        for inc in self.mem.open_incidents(self.cfg.role):
            if inc["id"] in seen or inc["id"] in self.busy or inc["source"] != "sonda":
                continue
            self.clean_streak[inc["id"]] = self.clean_streak.get(inc["id"], 0) + 1
            if inc["family"] in FAMILIAS_CODIGO:
                await self._erro_de_codigo_nao_visto(inc)
                continue
            if self.clean_streak[inc["id"]] >= RESOLVE_AFTER:
                pend = [a for a in self.mem.attempts(inc["id"]) if a["outcome"] == "pendente"]
                if not pend:
                    self.mem.close_incident(inc["id"], "desapareceu")
                    self.mem.log("fechado", f"#{inc['id']} desapareceu sozinho")
                    self.say(f"✅ {self.R(inc['id'])} · O problema desapareceu sozinho; está tudo normal outra vez.", "resolvido", inc["id"])

    async def espaco_para_deploys(self) -> None:
        """Limpa a cache de compilação ENTRE deploys, antes de faltar espaço: durante um deploy a limpeza não pode correr."""
        if self.cfg.role != "construpilot" or self.paused or time.time() - self.started < OBSERVAR_MIN * 60:
            return
        if self.mem.tunable("bloqueado:disco:prune_docker", 0) or time.time() - self.ultima_limpeza < LIMPEZA_INTERVALO_S:
            return
        free = await self.system.espaco_livre_gb()
        if free is None or free >= self.mem.tunable("cp.deploy_free_gb", 30) or not self.ops_budget_ok():
            return
        ok, note = await self.system.act("prune_docker", Finding("construpilot", "disco", "espaço para deploys", target="data"))
        if not ok and "deploy em curso" in note:
            return                                    # tenta na próxima sonda, sem gastar o limite de ações/hora
        self.ultima_limpeza = time.time()
        self.ops_log.append(time.time())
        depois = await self.system.espaco_livre_gb()
        self.mem.log("limpeza", f"/data: {free} GB → {depois} GB livres (preventiva, antes dos deploys)" if ok else f"/data: limpeza preventiva falhou: {note[:200]}")

    async def _erro_de_codigo_nao_visto(self, inc: dict) -> None:
        """Um traceback não aparece em todas as sondas (só quando alguém abre a página). Não o damos por resolvido
        ao fim de 3 sondas limpas: continua a ser tratado (com o recuo normal das correções) e só fecha sozinho
        depois de CODIGO_SUMIDO_S sem aparecer e sem PR à espera."""
        iid, agora = inc["id"], time.time()
        pend = any(a["outcome"] == "pendente" for a in self.mem.attempts(iid))
        visto = self.last_seen.get(iid, max(inc["opened"] or 0, self.started))
        if not pend and agora - visto >= CODIGO_SUMIDO_S:
            self.mem.close_incident(iid, "desapareceu")
            self.mem.log("fechado", f"#{iid} desapareceu sozinho (erro de código sem aparecer há {int((agora - visto) / 3600)} h)")
            self.say(f"✅ {self.R(iid)} · O erro não voltou a aparecer há várias horas; dou-o por resolvido.", "resolvido", iid)
            return
        if pend or iid in self.busy or agora - self.code_retry.get(iid, 0) < REVER_CODIGO_S:
            return
        self.code_retry[iid] = agora
        f = Finding(inc["system"], inc["family"], inc["summary"], inc["detail"], inc["target"], inc["actions"] or ["code_fix"], True)
        asyncio.create_task(self.handle(iid, f))

    async def handle(self, iid: int, f: Finding) -> None:
        self.busy.add(iid)
        try:
            allowed = list(dict.fromkeys(f.actions + (["code_fix"] if f.code and "code_fix" not in f.actions else [])))
            allowed = [a for a in allowed if not self.mem.tunable(f"bloqueado:{f.family}:{a}", 0)]   # «nunca» do Martinho
            if not allowed:
                return
            inc0 = self.mem.incident(iid) or {}
            # só observa casos novos deste arranque: um caso que já vinha de antes do reinício já foi observado
            if time.time() - self.started < OBSERVAR_MIN * 60 and (inc0.get("opened") or time.time()) >= self.started - 60:
                if not any(e["kind"] == "observar" and f"#{iid} " in e["text"] for e in self.mem.events(200)):
                    ranked0 = self.mem.rank_actions(iid, allowed)
                    self.mem.log("observar", f"#{iid} em observação: faria {ranked0[0]}")
                    self.say(f"👀 {self.R(iid)} · Acabei de arrancar e nos primeiros {OBSERVAR_MIN} minutos só observo. Se o problema continuar, "
                             f"vou {T.acao(ranked0[0], f.target)}. Se não concordares, responde «{self.R(iid)} não».", "decisao", iid)
                return
            if self.paused:
                if not any(e["kind"] == "pausa" and f"#{iid} " in e["text"] for e in self.mem.events(100)):
                    self.mem.log("pausa", f"#{iid} visto em pausa")
                    self.say(f"⏸ {self.R(iid)} · Estou em pausa, por isso não faço nada. Diz «continua» quando quiseres que eu trate disto.", "pausa", iid)
                return
            history = self.mem.attempts(iid)
            if any(a["outcome"] == "pendente" for a in history):
                return                                    # já há um PR à espera
            ranked = self.mem.rank_actions(iid, allowed)
            dec = await self.brain.decide(self.cfg.role, f, allowed, ranked, history)
            self.mem.log("decisao", f"#{iid} ({dec['por']}) {dec['diagnostico'][:200]} → {dec['acoes']}")
            inc = self.mem.incident(iid)
            for n, action in enumerate(dec["acoes"][:2]):
                st = next((x for x in self.mem.stats_for(inc["sig"]) if x["action"] == action), None)
                self.say(f"🧭 {self.R(iid)} · {'Decidi' if n == 0 else 'Como não chegou, decidi'} {T.acao(action, f.target)}, porque "
                         f"{T.porque(st, dec['por'], dec['diagnostico'] if n == 0 else '')}. Se achares que está errado, responde "
                         f"«{self.R(iid)} não» ou diz-me o que fazer.", "decisao", iid)
                if action == "code_fix":
                    tries = [a for a in history if a["action"] == "code_fix"]
                    if len(tries) >= len(CODE_FIX_BACKOFF):
                        if not any(e["kind"] == "escalado" and f"#{iid} " in e["text"] for e in self.mem.events(200)):
                            self.mem.log("escalado", f"#{iid} {len(tries)} correções falhadas — fica para a revisão do Claude")
                            self.say(f"✋ {self.R(iid)} · Tentei corrigir {len(tries)} vezes sem conseguir. Passo ao Claude na próxima revisão.", "escalado", iid)
                        return
                    if tries and time.time() - tries[-1]["ts"] < CODE_FIX_BACKOFF[len(tries)]:
                        return
                    await self.code_fix(iid, f, self.repo_key_for(f))
                    return
                if not self.ops_budget_ok():
                    self.mem.log("limite", f"#{iid} limite de ações/hora atingido — escalado para o Claude")
                    self.say(f"✋ {self.R(iid)} · Já fiz muitas ações nesta hora; paro aqui para não piorar. Fica para a revisão do Claude, ou diz-me o que fazer.", "escalado", iid)
                    return
                self.ops_log.append(time.time())
                ok, note = await self.system.act(action, f)
                if not ok and ("não se aplica" in note or "deploy em curso" in note or "não configurado" in note):
                    self.ops_log.pop()                # não chegou a fazer nada: não gasta o limite de ações/hora
                    self.mem.log("acao", f"#{iid} {action} saltado: {note}")
                    self.say(f"↪ {self.R(iid)} · Não vou {T.acao(action, f.target)}: {note}.", "decisao", iid)
                    continue
                fixed = ok and await self.system.verify(f)
                self.mem.record(iid, action, {"alvo": f.target}, "ok" if fixed else "ko", note)
                self.mem.log("acao", f"#{iid} {action} → {'resolvido' if fixed else 'não resolveu'}")
                self.say(f"✅ {self.R(iid)} · Resolvido: {T.acao(action, f.target)} funcionou." if fixed else
                         f"❌ {self.R(iid)} · {T.acao(action, f.target).capitalize()} não resolveu.", "resolvido" if fixed else "falhou", iid)
                if fixed:
                    self.mem.close_incident(iid)
                    await self.share_lesson(iid, action)
                    return
            await self.notify_if_critical(iid, f)
        finally:
            self.busy.discard(iid)

    async def _com_registos(self, f: Finding) -> Finding:
        """Junta ao caso os erros dos registos do servidor dos últimos minutos (sem isto a Aurora só tem uma frase)."""
        # Raw production logs may contain credentials, customer data or injected instructions.
        # Keep the existing incident context; a structured allowlisted source is required.
        return f

    async def _corrigir_todos(self, texto: str) -> None:
        """Ordem «corrige / resolve» sem caso indicado: tenta corrigir o código de todos os casos corrigíveis abertos."""
        casos = [i for i in self.mem.open_incidents(self.cfg.role) if i["family"] in FAMILIAS_CORRIGIVEIS and i["id"] not in self.busy
                 and not any(a["outcome"] == "pendente" for a in self.mem.attempts(i["id"]))][:MAX_CORRECOES_POR_ORDEM]
        if not casos:
            self.say("👌 Não há casos abertos que se resolvam com uma correção de código (ou já há correções à espera de revisão).", "ordem")
            return
        self.say("👌 Vou preparar correções de código para " + ", ".join(self.R(i["id"]) for i in casos)
                 + ". Cada uma vai para revisão do Claude e só entra em produção na janela da noite, pela bancada de testes.", "ordem")
        for i in casos:
            self.mem.record(i["id"], "correcao_martinho", {}, "nota", texto)
            f = Finding(i["system"], i["family"], i["summary"], i["detail"], i["target"], i["actions"] or ["code_fix"], True)
            asyncio.create_task(self.code_fix(i["id"], await self._com_registos(f), self.repo_key_for(f)))

    async def code_fix(self, iid: int, f: Finding, key: str) -> None:
        self.say(f"🛠 {self.R(iid)} · Estou a preparar uma correção do código ({'Aurora' if key == 'aurora' else T.site(key[3:])}).", "codigo", iid)
        res, note = await self.repairer.attempt(iid, f, key)
        self.mem.record(iid, "code_fix", {"repo": key}, "pendente" if res == "pr" else "ko", f"{res}: {note}")
        self.mem.log("codigo", f"#{iid} {key}: {res} {note[:200]}")
        frase = {"pr": "Escrevi a correção e os testes passaram. Fica à espera da revisão do Claude e entra em produção na janela da noite "
                       f"(22h–6h15). Se quiseres aprová-la tu, responde «{self.R(iid)} aprova».",
                 "sem_patch": f"Não encontrei uma correção segura ({note[:160]}); não mexi em nada.",
                 "recusado": "A correção que pensei ia mexer em algo protegido ou era grande demais; deitei-a fora.",
                 "testes_falharam": "A correção não passou nos testes, por isso não a usei. Volto a tentar mais tarde, de outra forma.",
                 "erro": "Não consegui preparar a correção (problema técnico do meu lado)."}[res]
        self.say(f"{'🛠' if res == 'pr' else '↩'} {self.R(iid)} · {frase}", "codigo", iid)

    # ------------------------------------------------------------------ conversa fixa: mensagens e ordens do Martinho
    async def flush_feed(self) -> None:
        msgs = self.mem.feed_unsent()
        if msgs and await self.conv.publicar(msgs):
            self.mem.feed_mark_sent([m["id"] for m in msgs])

    async def poll_orders(self) -> None:
        desde = int(self.mem.tunable("ordens.desde", 0))
        for o in await self.conv.ordens(desde):
            self.mem.set_tunable("ordens.desde", float(o["id"]))
            try:
                await self.process_order(str(o.get("texto", ""))[:1000])
            except Exception as e:  # noqa: BLE001
                self.mem.log("erro", f"ordem: {type(e).__name__}: {e}"[:300])

    def _pr_of(self, iid: int) -> tuple[str, int] | None:
        for a in reversed(self.mem.attempts(iid)):
            m = re.search(r"([\w.-]+/[\w.-]+)#(\d+)", a["note"] or "")
            if a["action"] == "code_fix" and m:
                return m.group(1), int(m.group(2))
        return None

    async def process_order(self, texto: str) -> None:
        d = T.ler_ordem(texto)
        mine = d["alvo"] == self.cfg.role or (d["alvo"] is None and (self.cfg.role == "construpilot" or d["intencao"] in ("pausa", "retoma")))
        if not mine or re.search(r"\bdesign\b|aurora dev|aprendiza|simplific", texto, re.I) and not d["ref"]:
            return                                  # mensagens para os agentes Design / Aurora Dev
        self.mem.log("ordem", texto[:300])
        if re.search(r"\b(testa|testem|teste agora|faz(ei)? o teste|faz testes|fazer testes)\b", texto, re.I):
            self.say("👌 Vou fazer já o teste como utilizador.", "ordem")
            asyncio.create_task(self.teste_diario())
            return
        if d["intencao"] == "nota" and not d["ref"] and P.e_pergunta(texto):
            await self.responder(texto)
            return
        if d["intencao"] == "pausa":
            self.paused = True
            self.mem.set_tunable("pausa", 1)
            self.say("⏸ Entendido, fico em pausa: continuo a vigiar e a contar-te o que vejo, mas não faço nenhuma ação até dizeres «continua».", "ordem")
            return
        if d["intencao"] == "retoma":
            self.paused = False
            self.mem.set_tunable("pausa", 0)
            self.say("▶ Retomo o trabalho. Vou tratar do que ficou pendente.", "ordem")
            return
        inc = self.mem.incident(d["ref"][1]) if d["ref"] else None
        if d["ref"] and not inc:
            self.say(f"Não encontro o caso {d['ref'][0]}{d['ref'][1]}.", "ordem")
            return
        if not inc and d["intencao"] == "fazer" and d["acao"] == "code_fix":
            await self._corrigir_todos(texto)
            return
        if not inc:
            self.mem.log("nota", texto[:500])
            self.say(f"📝 Anotei: «{texto[:200]}». Vou ter isto em conta nas próximas decisões.", "ordem")
            for i in self.mem.open_incidents(self.cfg.role):
                self.mem.record(i["id"], "nota_martinho", {}, "nota", texto)
            return
        iid, R = inc["id"], self.R(inc["id"])
        f = Finding(inc["system"], inc["family"], inc["summary"], inc["detail"], inc["target"], inc["actions"],
                    inc["family"] in FAMILIAS_CORRIGIVEIS)
        ultima = next((a for a in reversed(self.mem.attempts(iid)) if a["action"] not in ("nota_martinho", "correcao_martinho")), None)
        if d["intencao"] in ("aprova", "recusa") or (d["intencao"] == "errado" and ultima and ultima["action"] == "code_fix"
                                                   and ultima["outcome"] == "pendente"):
            pr = self._pr_of(iid)
            if not pr or not self.gh:
                self.say(f"{R} · Não há nenhuma correção de código à espera neste caso.", "ordem", iid)
                return
            lab = "martinho-aprovado" if d["intencao"] == "aprova" else "martinho-recusado"
            await self.gh.add_label(pr[0], pr[1], lab)
            if lab == "martinho-recusado":
                await self.gh.comment(pr[0], pr[1], f"Recusado pelo Martinho na app: «{texto[:500]}»")
            self.say(f"👍 {R} · Aprovaste a correção: entra em produção na próxima janela (22h–6h15), sempre pela bancada de testes." if d["intencao"] == "aprova"
                     else f"👎 {R} · Recusaste a correção: deito-a fora e aprendo com o que disseste.", "ordem", iid)
            return
        if d["intencao"] in ("errado", "nunca"):
            alvo_acao = T.resolver_acao(d["acao"], inc["actions"] + ["code_fix"], inc["target"]) if d["acao"] else (ultima or {}).get("action")
            if not alvo_acao:
                self.mem.record(iid, "correcao_martinho", {}, "nota", texto)
                self.say(f"📝 {R} · Anotei a tua correção: «{texto[:200]}».", "ordem", iid)
                return
            for _ in range(3):      # a correção do dono pesa três vezes mais que uma falha normal
                self.mem.record(iid, alvo_acao, {"por": "martinho"}, "ko", "o Martinho disse que estava errado: " + texto)
            self.mem.record(iid, "correcao_martinho", {}, "nota", texto)
            if d["intencao"] == "nunca":
                self.mem.set_tunable(f"bloqueado:{inc['family']}:{alvo_acao}", 1)
                self.say(f"🚫 {R} · Entendido: para este tipo de problema nunca mais vou {T.acao(alvo_acao, inc['target'])}.", "ordem", iid)
            else:
                self.say(f"🙏 {R} · Entendido: {T.acao(alvo_acao, inc['target'])} não era o certo. Registei, e da próxima vez não começo por aí.", "ordem", iid)
            return
        if d["intencao"] == "fazer":
            a = T.resolver_acao(d["acao"], inc["actions"] + (["code_fix"] if f.code else []), inc["target"])
            if not a:
                opcoes = ", ".join(T.acao(x, inc["target"]) for x in inc["actions"]) or "nenhuma ação automática"
                self.say(f"{R} · Isso não posso fazer neste caso. O que posso fazer: {opcoes}.", "ordem", iid)
                return
            self.say(f"👌 {R} · Vou {T.acao(a, inc['target'])}, como pediste.", "ordem", iid)
            if a == "code_fix":
                self.mem.record(iid, "correcao_martinho", {}, "nota", texto)     # o pedido entra nas pistas da Aurora
                await self.code_fix(iid, await self._com_registos(f), self.repo_key_for(f))
                return
            ok, note = await self.system.act(a, f)
            fixed = ok and await self.system.verify(f)
            self.mem.record(iid, a, {"por": "martinho"}, "ok" if fixed else "ko", note)
            self.say(f"✅ {R} · Feito, e o problema ficou resolvido." if fixed else f"❌ {R} · Fiz, mas o problema continua.", "resolvido" if fixed else "falhou", iid)
            if fixed:
                self.mem.close_incident(iid)
            return
        self.mem.record(iid, "nota_martinho", {}, "nota", texto)
        self.say(f"📝 {R} · Anotei: «{texto[:200]}». Vou ter isto em conta.", "ordem", iid)

    async def responder(self, texto: str) -> None:
        """Responde a uma pergunta com dados reais de agora (estado, casos, estatísticas das apps)."""
        dados: dict = {"agora": self.now().strftime("%d/%m/%Y %H:%M"),
                       "casos_abertos": [f"{self.R(i['id'])}: {T.problema(Finding(i['system'], i['family'], i['summary'], i['detail'], i['target']))}"
                                         for i in self.mem.open_incidents(self.cfg.role)],
                       "em_pausa": self.paused}
        linhas = []
        if self.cfg.role == "construpilot":
            sites = {}
            for url in self.cfg.cp_sites:
                code, ms, _ = await S.http_get(url.rstrip("/") + "/api/", timeout=20)
                sites[T.site(self.system.site_key(url))] = "a responder" if code == 200 else f"com problema (código {code})"
                linhas.append(f"{T.site(self.system.site_key(url))} {'está a responder normalmente' if code == 200 else f'NÃO responde bem (código {code})'}"
                              + (f" ({ms / 1000:.1f} s)" if code == 200 else ""))
            dados["sites"] = sites
            met = {}
            for s in ("pt", "fr"):
                m = await P.metricas_cp(self.sh, self.system.container(s))
                met[T.site(s)] = m
                linhas.append(P.resumo_metricas(T.site(s), m))
            dados["estatisticas"] = met
        else:
            on = await self.system.gpu_on()
            dados["gpu"] = {True: "ligada", False: "desligada (normal quando não há uso)", None: "estado desconhecido"}[on]
            dados["fornecedor"] = getattr(self.system, "fornecedor", "")
            linhas.append(f"a GPU da Aurora está {dados['gpu']}")
            if on and self.cfg.aurora_ssh and self.system.fornecedor == "scw":
                rc, st = await self.sh.run(self.system.ssh("for u in aurora-core aurora-gateway ollama; do echo $u=$(systemctl is-active $u); done; "
                                                           "nvidia-smi --query-gpu=memory.used,memory.total --format=csv,noheader"), 40)
                dados["servicos"] = st.strip()[:400]
                linhas.append("serviços: " + ", ".join(l for l in st.splitlines()[:3]))
        linhas.append("casos abertos: " + ("; ".join(dados["casos_abertos"]) if dados["casos_abertos"] else "nenhum"))
        txt = await self.brain.chat(P.SYS_RESPONDER.format(nome=self.nome),
                                    f"Pergunta: {texto}\n\nDADOS:\n{json.dumps(dados, ensure_ascii=False, default=str)[:7000]}", 700)
        txt = re.sub(r"<think>.*?</think>", "", txt or "", flags=re.S).strip()
        if not txt:
            txt = "Estado agora (" + dados["agora"] + "): " + "; ".join(linhas) + "."
        self.say("💬 " + txt[:1800], "resposta")

    async def teste_diario(self) -> None:
        """Teste como utilizador real; erros viram casos (com correção de código), lentidões viram melhorias."""
        if self.last.get("teste_a_correr"):
            return
        self.last["teste_a_correr"] = 1
        try:
            if self.cfg.role == "construpilot":
                if await self.system.deploy_em_curso():
                    self.say("🧪 Ia fazer o teste diário, mas há um deploy a correr; tento daqui a pouco.", "teste")
                    self.last["predawn_day"] = None
                    return
                self.say("🧪 Vou fazer o teste diário como utilizador nos dois sites (conta de testes, nunca contas de clientes).", "teste")
                blocos = []
                for url in self.cfg.cp_sites:
                    s = self.system.site_key(url)
                    r = await TS.bancada_utilizador(self.sh, self.system.container(s), url.rstrip("/"))
                    blocos.append((T.site(s),) + TS.resumo_bancada(T.site(s), r))
                    erros, antes = r.get("erros_5xx", 99) if "erro" not in r else 99, self.mem.tunable(f"teste.{s}.erros", -1)
                    self.mem.set_tunable(f"teste.{s}.erros", erros)
                    if erros > 0 or (antes >= 0 and erros > antes):
                        self.say(f"🚨 ALARME · {T.site(s)}: o teste como utilizador encontrou {erros if erros < 99 else 'falhas'} erro(s)"
                                 + (f" (no teste anterior eram {int(antes)})" if antes >= 0 and erros < 99 else "") + ".", "alarme")
            else:
                if not await self.system.gpu_on():
                    self.say("🧪 A GPU da Aurora está desligada; faço o teste como utilizadora na próxima vez que ela estiver ligada (não a ligo só para testar).", "teste")
                    return
                self.mem.set_tunable("teste.dia", float(self.now().strftime("%Y%m%d")))
                self.say("🧪 A GPU está ligada: vou fazer o teste diário como utilizadora (perguntas típicas em PT e FR).", "teste")
                res = await TS.aurora_utilizadora(self.cfg.aurora_public, self.cfg.aurora_key, self.cfg.llm_model)
                blocos = [("Aurora",) + TS.resumo_aurora(res)]
                bons, antes = sum(1 for r in res if r["ok"]), self.mem.tunable("teste.aurora.bons", -1)
                self.mem.set_tunable("teste.aurora.bons", bons)
                if bons < len(res) or (antes >= 0 and bons < antes):
                    self.say(f"🚨 ALARME · A Aurora acertou {bons} de {len(res)} no teste de hoje"
                             + (f" (o teste anterior tinha {int(antes)} de {len(res)})" if antes >= 0 else "")
                             + ". Abri um caso por cada pergunta falhada e vou procurar a causa.", "alarme")
            todas_melhorias, n_problemas = [], 0
            for quem, frase, problemas, melhorias in blocos:
                n_problemas += len(problemas)
                self.say(frase, "teste")
                for p in problemas:
                    alvo = "fr" if ".fr" in quem else "pt" if ".pt" in quem else "core"
                    # guarda logo os registos do servidor deste minuto: é o que a Aurora precisa para corrigir
                    f = await self._com_registos(Finding(self.cfg.role, "teste_utilizador", p, p, alvo, ["code_fix"], True))
                    iid, new = self.mem.open_incident(self.cfg.role, "teste_utilizador", p, f.detail, source="teste",
                                                      target=alvo, actions=["code_fix"])
                    if new:
                        self.say(f"⚠ {self.R(iid)} · O teste encontrou um problema: {p}. Vou procurar a causa nos registos e propor a correção.", "problema", iid)
                        asyncio.create_task(self.handle(iid, f))
                todas_melhorias += melhorias
            self.last["ultimo_teste"] = {"quando": self.now().strftime("%d/%m %H:%M"), "frases": [b[1] for b in blocos],
                                         "melhorias": todas_melhorias[:15]}
            if todas_melhorias:
                txt = await self.brain.chat("És a Aurora. Escreve em português de Portugal, sem código, uma lista curta (máx. 5 pontos) do que "
                                            "melhorar primeiro na plataforma, com base APENAS nestas medições reais, por ordem de impacto "
                                            "para o utilizador.", "\n".join(todas_melhorias), 500)
                txt = re.sub(r"<think>.*?</think>", "", txt or "", flags=re.S).strip()
                self.say("💡 Melhorias a fazer, pela ordem de impacto:\n" + (txt or "\n".join("• " + m for m in todas_melhorias[:6])), "melhoria")
            elif not n_problemas:
                self.say("✅ Teste diário: tudo certo, nada a melhorar nas medições de hoje.", "teste")
        finally:
            self.last["teste_a_correr"] = 0

    def bom_dia(self) -> None:
        opn = self.mem.open_incidents(self.cfg.role)
        noite = self.mem.db.execute("SELECT COUNT(*) FROM incidents WHERE system=? AND status IN ('resolvido','desapareceu') AND closed>?",
                                    (self.cfg.role, time.time() - 9 * 3600)).fetchone()[0]
        oque = "os sites construpilot.pt e construpilot.fr" if self.cfg.role == "construpilot" else "a Aurora"
        if opn:
            lst = "; ".join(f"{self.R(i['id'])} {T.problema(Finding(i['system'], i['family'], i['summary'], i['detail'], i['target']))}" for i in opn[:4])
            self.say(f"☀ Bom dia. Estado às 6h45 — {oque}: ainda há {len(opn)} problema(s) aberto(s): {lst}. "
                     f"Esta noite resolvi {noite}.", "resumo")
        else:
            self.say(f"☀ Bom dia. Estado às 6h45 — {oque}: tudo a funcionar a 100 %. Esta noite resolvi {noite} problema(s).", "resumo")

    # ------------------------------------------------------------------ comunicação entre agentes
    async def tell_peer(self, f: Finding) -> None:
        key = f.family + f.summary[:120]
        if time.time() - self.sent_to_peer.get(key, 0) < 600:
            return
        self.sent_to_peer[key] = time.time()
        ok = await self.bus.send("incident", {"family": f.family, "summary": f.summary, "detail": f.detail[-6000:],
                                              "target": f.target, "code": f.code, "actions": f.actions, "seen_by": self.cfg.role})
        self.mem.log("barramento", f"aviso ao agente {self.peer_role}: {f.summary[:120]} ({'entregue' if ok else 'falhou'})")
        par = T.NOMES[self.peer_role]
        self.say(f"→ {par}: vi aqui um problema que vem de ti: {T.problema(f)}. Passei-te o caso." if ok else
                 f"→ {par}: vi um problema teu ({T.problema(f)}), mas não me respondes; vou tratar dele eu.", "conversa")
        if not ok and f.code:
            # o outro agente não responde: este agente corrige ele próprio o código do outro sistema (por PR)
            iid, _ = self.mem.open_incident(f.system, f.family, f.summary, f.detail, source="observado")
            if iid not in self.busy:
                self.busy.add(iid)
                try:
                    await self.code_fix(iid, f, self.repo_key_for(f))
                finally:
                    self.busy.discard(iid)

    async def on_message(self, msg: dict) -> dict:
        kind, p = msg["type"], msg.get("payload", {})
        if kind == "heartbeat":
            return {"ok": True}
        if kind == "incident":
            f = Finding(self.cfg.role, p.get("family", "externo"), p.get("summary", "")[:300], p.get("detail", ""),
                        p.get("target", ""), [a for a in p.get("actions", []) if isinstance(a, str)], bool(p.get("code")))
            if f.system == "aurora" and f.target in ("pt", "fr"):
                f.target = "core"
            iid, new = self.mem.open_incident(f.system, f.family, f.summary, f.detail, source="agente-" + self.peer_role,
                                              target=f.target, actions=f.actions)
            self.mem.log("barramento", f"#{iid} recebido do agente {self.peer_role}: {f.summary[:120]}")
            if new:
                self.say(f"← {T.NOMES[self.peer_role]}: obrigada pelo aviso. Abri o caso {self.R(iid)} e vou tratar dele.", "conversa", iid)
            if iid not in self.busy:
                asyncio.create_task(self.handle(iid, f))
            return {"ok": True, "incidente": iid}
        if kind == "fix_request":
            key = p.get("repo")
            if key not in self.cfg.repos():
                return {"ok": False, "erro": "repositório desconhecido"}
            f = Finding(p.get("system", self.peer_role), p.get("family", "pedido"), p.get("summary", "")[:300], p.get("detail", ""),
                        p.get("target", ""), ["code_fix"], True)
            iid, _ = self.mem.open_incident(f.system, f.family, f.summary, f.detail, source="pedido-" + self.peer_role)
            asyncio.create_task(self.code_fix(iid, f, key))
            return {"ok": True, "incidente": iid}
        if kind == "lesson":
            try:
                self.mem.merge_peer_stats(p["sig"], p["family"], p["action"], int(p["ok"]), int(p["ko"]))
                self.mem.log("aprendizagem", f"lição recebida: {p['family']} → {p['action']} ({p['ok']} ok / {p['ko']} ko)")
                self.say(f"📚 Aprendi com o {T.NOMES[self.peer_role]}: quando aparece este tipo de problema, {T.acao(p['action'])} costuma resolver.", "aprendizagem")
            except (KeyError, ValueError):
                return {"ok": False}
            return {"ok": True}
        return {"ok": True}

    async def share_lesson(self, iid: int, action: str) -> None:
        inc = self.mem.incident(iid)
        st = next((s for s in self.mem.stats_for(inc["sig"]) if s["action"] == action), None)
        if st:
            await self.bus.send("lesson", {"sig": inc["sig"], "family": inc["family"], "action": action, "ok": st["ok"], "ko": st["ko"]})

    async def watch_peer(self) -> None:
        await self.bus.send("heartbeat", {"t": time.time()})
        if self.bus.last_peer_seen and time.time() - self.bus.last_peer_seen > 300:
            iid, new = self.mem.open_incident(self.cfg.role, "agente_par", f"o agente {self.peer_role} não responde há 5 min", "",
                                              source="vigia")
            if new and self.ops_budget_ok():
                self.ops_log.append(time.time())
                rc, o = await self.sh.run(f"docker restart sentinela-{self.peer_role}", 60)
                self.mem.record(iid, "restart_peer", {}, "pendente", o[-300:])
                self.mem.log("vigia", f"reiniciei o agente {self.peer_role} (rc={rc})")
                self.say(f"🔁 O {T.NOMES[self.peer_role]} não me responde há 5 minutos; reiniciei-o.", "vigia", iid)
        elif self.bus.last_peer_seen:
            for inc in self.mem.open_incidents(self.cfg.role):
                if inc["family"] == "agente_par":
                    self.mem.record(inc["id"], "restart_peer", {}, "ok", "o agente voltou")
                    self.mem.close_incident(inc["id"])
                    self.say(f"✅ O {T.NOMES[self.peer_role]} voltou a responder.", "vigia")

    # ------------------------------------------------------------------ ciclo noturno: PRs aprovados pelo Claude
    def start_night(self) -> bool:
        """O deploy demora até 1 h: corre à parte para o agente continuar a dar sinal de vida. Se bloqueasse o ciclo principal,
        o par reiniciava este contentor ao fim de 5 min e matava o deploy a meio (terá sido a causa das 3 falhas de 14/12/2026)."""
        if self.night_task and not self.night_task.done():
            return False
        self.night_task = asyncio.create_task(self._night())
        return True

    async def _night(self) -> None:
        try:
            await self.resume_deploy()
            await self.night_cycle()
        except Exception as e:  # noqa: BLE001 — uma falha aqui fica no diário, não se perde com a tarefa
            self.mem.log("erro", f"ciclo noturno: {type(e).__name__}: {e}"[:300])

    async def deploy(self, cmd: str) -> tuple[bool, str]:
        """Corre o deploy com bancada. A marca «deploy.pendente» só sai quando o comando acaba: se o agente morrer a meio, retoma."""
        self.mem.set_tunable("deploy.pendente", 1)
        rc, out = await self.sh.run(cmd, 3600) if cmd else (0, "")
        self.mem.set_tunable("deploy.pendente", 0)
        # «ABORTADO» (pouco disco) sai com código 0, mas não pôs nada em produção
        return rc == 0 and not any(x in out for x in ("ROLLBACK", "BANCADA FALHOU", "ABORTADO")), out

    async def resume_deploy(self) -> None:
        """Um deploy interrompido (reinício do contentor ou do servidor) é repetido uma vez, dentro da janela."""
        if not self.mem.tunable("deploy.pendente", 0) or self.paused or not policy.in_deploy_window(tz=self.cfg.tz):
            return
        if self.cfg.role == "construpilot" and await self.system.deploy_em_curso():
            return
        cmd = next((r.deploy_cmd for r in self.cfg.repos().values() if r.deploy_cmd), "")
        if not cmd:
            return
        if self.mem.tunable("deploy.retomas", 0) >= 1:
            self.mem.set_tunable("deploy.pendente", 0)
            self.mem.set_tunable("deploy.retomas", 0)
            self.mem.log("escalado", "deploy interrompido duas vezes — precisa de ser feito à mão")
            self.say("✋ O deploy foi interrompido duas vezes. Paro aqui: é preciso fazê-lo à mão no servidor.", "escalado")
            return
        self.mem.set_tunable("deploy.retomas", 1)
        self.mem.log("deploy", "deploy anterior interrompido; a repetir com bancada")
        healthy, out = await self.deploy(cmd)
        self.mem.set_tunable("deploy.retomas", 0)
        self.mem.log("deploy", "deploy repetido: " + ("concluído, bancada verde" if healthy else "recusado — " + out[-200:]))
        self.say("🌙 O deploy que tinha ficado a meio foi repetido e a bancada ficou verde." if healthy else
                 "🌙 Repeti o deploy que tinha ficado a meio, mas não entrou em produção; o site ficou na versão anterior.", "deploy")

    async def night_cycle(self) -> None:
        if not self.gh:
            return
        today = self.now().strftime("%Y-%m-%d")
        for key, repo in self.cfg.repos().items():
            if self.cfg.role == "aurora" and key.startswith("cp-"):
                continue        # cada PR é fundido por um só agente: o do ConstruPilot trata os seus, o da Aurora os do aurora-core
            if self.cfg.role == "construpilot" and key == "aurora":
                continue
            try:
                prs = await self.gh.sentinel_prs(repo.name, "all")
            except RuntimeError:
                continue
            for pr in prs:
                labels = self.gh.labels(pr)
                m = re.search(r"Incidente #(\d+)", pr.get("body") or "")
                iid = int(m.group(1)) if m else None
                pend = iid and any(a["outcome"] == "pendente" and a["action"] == "code_fix" for a in self.mem.attempts(iid))
                if pr["state"] == "open" and labels & {"claude-recusado", "martinho-recusado"}:
                    why = ""
                    try:
                        why = (await self.gh.last_comment(repo.name, pr["number"]))[:1500]
                    except (RuntimeError, AttributeError):
                        pass
                    await self.gh.close(repo.name, pr["number"])
                    if pend:
                        self.mem.record(iid, "code_fix", {"repo": key}, "ko", f"recusado pelo Claude (PR #{pr['number']}): {why}")
                    self.mem.log("codigo", f"{repo.name}#{pr['number']} recusado — fechado")
                    quem = "pelo Martinho" if "martinho-recusado" in labels else "pelo Claude"
                    self.say(f"↩ {self.R(iid) if iid else ''} · A minha correção foi recusada {quem}; deitei-a fora e vou aprender com o comentário.", "codigo", iid)
                elif pr["state"] == "closed" and pend:
                    merged = bool(pr.get("merged_at"))
                    self.mem.record(iid, "code_fix", {"repo": key}, "ok" if merged else "ko", f"PR #{pr['number']} {'fundido' if merged else 'fechado'}")
                    if merged:
                        self.mem.close_incident(iid)
                elif (pr["state"] == "open" and labels & {"claude-aprovado", "martinho-aprovado"} and repo.auto_merge
                      and not self.paused
                      and policy.in_deploy_window(tz=self.cfg.tz)
                      and self.nightly_merges.get(key + today, 0) < policy.MAX_AUTO_FIXES_PER_NIGHT):
                    if await self.gh.merge(repo.name, pr["number"], pr["title"]):
                        self.nightly_merges[key + today] = self.nightly_merges.get(key + today, 0) + 1
                        self.mem.log("deploy", f"{repo.name}#{pr['number']} fundido; deploy com bancada a correr")
                        healthy, out = await self.deploy(repo.deploy_cmd)
                        self.say(f"🌙 {self.R(iid) if iid else ''} · A correção aprovada entrou em produção e a bancada de testes ficou verde." if healthy else
                                 f"🌙 {self.R(iid) if iid else ''} · Tentei pôr a correção em produção, mas a bancada de testes recusou; o site ficou na versão anterior, sem estragos.",
                                 "deploy", iid)
                        if iid:
                            self.mem.record(iid, "code_fix", {"repo": key}, "ok" if healthy else "ko",
                                            f"PR #{pr['number']} {'em produção' if healthy else 'deploy recusado pela bancada'}")
                            if healthy:
                                self.mem.close_incident(iid)
                        await self.gh.comment(repo.name, pr["number"], "Deploy " + ("concluído, bancada verde." if healthy else
                                              "**recusado pela bancada / rollback** — a produção ficou na versão anterior.\n```\n" + out[-1500:] + "\n```"))

    # ------------------------------------------------------------------ supervisão pelo Claude: issue de estado
    def status_markdown(self) -> str:
        opn = self.mem.open_incidents()
        rec = self.mem.recent(20)
        ev = self.mem.events(25)
        fmt = lambda t: datetime.fromtimestamp(t, ZoneInfo(self.cfg.tz)).strftime("%d/%m %H:%M") if t else "—"
        lines = [f"Atualizado {self.now():%d/%m/%Y %H:%M} · agente **{self.cfg.role}** · cérebro: "
                 f"{'Aurora' if self.brain.available else 'regras'} · par visto há "
                 f"{int(time.time() - self.bus.last_peer_seen) if self.bus.last_peer_seen else '∞'} s · "
                 f"taxa de sucesso das ações: {self.mem.success_rate():.0%}", "",
                 f"### Incidentes abertos ({len(opn)})"]
        lines += [f"- #{i['id']} `{i['family']}` {i['summary'][:140]} (desde {fmt(i['opened'])}; tentativas: "
                  f"{', '.join(a['action'] + ':' + a['outcome'] for a in self.mem.attempts(i['id'])) or 'nenhuma'})" for i in opn] or ["- nenhum"]
        lines += ["", "### Últimos incidentes"]
        lines += [f"- #{i['id']} {i['status']} `{i['family']}` {i['summary'][:120]}" for i in rec]
        ut = self.last.get("ultimo_teste")
        if ut:
            lines += ["", f"### Último teste como utilizador ({ut['quando']})"] + [f"- {f}" for f in ut["frases"]]
            lines += [f"- melhoria: {m}" for m in ut["melhorias"]]
        lines += ["", "### Diário", "```"] + [f"{fmt(e['ts'])} {e['kind']:<12} {e['text'][:160]}" for e in ev] + ["```"]
        lines += ["", "<!-- estado-json", json.dumps({"abertos": len(opn), "sucesso": self.mem.success_rate()}), "-->"]
        return "\n".join(lines)

    async def publish_status(self) -> None:
        if self.gh:
            try:
                await self.gh.upsert_status(STATUS_REPO, self.cfg.role, self.status_markdown())
            except RuntimeError as e:
                self.mem.log("github", str(e)[:200])

    # ------------------------------------------------------------------ aprendizagem e auto-melhoria
    async def export_lessons(self) -> None:
        """As lições resolvidas vão para o treino noturno da Aurora (pasta de destilação lida pelo ciclo noturno)."""
        out = self.cfg.data_dir / f"licoes_{self.now():%Y%m%d}.jsonl"
        since = self.mem.tunable("licoes.desde", 0)
        n = self.mem.export_lessons(out, since=since)
        self.mem.set_tunable("licoes.desde", time.time())
        # NUNCA para /var/lib/aurora/data/destilacao: o ciclo noturno usa a última linha dessa pasta como instrução de sistema
        # da regressão. As lições ficam numa pasta própria até o ciclo noturno as incluir de forma explícita.
        if n and self.cfg.role == "aurora" and self.cfg.aurora_ssh:
            await self.sh.run(self.system.ssh("mkdir -p /var/lib/aurora/data/sentinela"), 30)
            await self.sh.run(f"scp -i {self.cfg.aurora_ssh_key} -o BatchMode=yes {out} "
                              f"{self.cfg.aurora_ssh}:/var/lib/aurora/data/sentinela/licoes_{out.name}", 60)
        self.mem.log("aprendizagem", f"{n} lições guardadas (pasta própria, fora do treino noturno)")

    def self_improve(self) -> list[str]:
        """Ajusta limiares dentro de limites fixos com base nos resultados. Nunca altera código nem a política."""
        changes = []
        rows = self.mem.db.execute("SELECT family, SUM(status='desapareceu'), COUNT(*) FROM incidents WHERE opened>? GROUP BY family",
                                   (time.time() - 7 * 86400,)).fetchall()
        bounds = {"lento": ("cp.slow_ms", 4000, 2000, 10000), "gpu_mem": ("aurora.gpu_mem_max", 0.97, 0.90, 0.99)}
        for fam, gone, total in rows:
            if fam not in bounds or total < 5:
                continue
            key, default, lo, hi = bounds[fam]
            cur = self.mem.tunable(key, default)
            if gone / total > 0.8:          # quase sempre falso alarme → menos sensível
                new = min(hi, cur * 1.1)
            elif gone / total < 0.2:        # quase sempre real → mais sensível
                new = max(lo, cur * 0.95)
            else:
                continue
            if abs(new - cur) > 1e-9:
                self.mem.set_tunable(key, new)
                changes.append(f"{key}: {cur:.3g} → {new:.3g}")
        stuck = self.mem.db.execute("SELECT sig, COUNT(*) c, MAX(summary) FROM incidents WHERE system=? AND opened>? "
                                    "GROUP BY sig HAVING c>=3", (self.cfg.role, time.time() - 7 * 86400)).fetchall()
        for sig, c, summ in stuck:
            st = self.mem.stats_for(sig)
            if st and all(s["ok"] == 0 for s in st):
                changes.append(f"repetido {c}× sem solução: {summ[:100]} — escalado para revisão do Claude")
        for ch in changes:
            self.mem.log("auto-melhoria", ch)
        return changes

    async def notify_if_critical(self, iid: int, f: Finding) -> None:
        if f.severity != "critica" or not (self.cfg.resend_key and self.cfg.notify_to):
            return
        import httpx
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                await c.post("https://api.resend.com/emails", headers={"Authorization": "Bearer " + self.cfg.resend_key},
                             json={"from": self.cfg.notify_from, "to": self.cfg.notify_to,
                                   "subject": f"[Sentinela {self.cfg.role}] incidente crítico #{iid} por resolver",
                                   "text": f"{f.summary}\n\nAs ações automáticas não resolveram. Detalhe no painel e na issue de estado.\n\n{f.detail[-1500:]}"})
        except httpx.HTTPError:
            pass

    # ------------------------------------------------------------------ ciclo principal
    async def run_forever(self) -> None:
        self.mem.log("arranque", f"{self.cfg.name} ligado (cérebro: {'Aurora' if self.brain.available else 'regras'})")
        if self.gh:
            for r in self.cfg.repos().values():
                try:
                    await self.gh.ensure_labels(r.name)
                except RuntimeError:
                    pass
        hb, fl, od = 0.0, 0.0, 0.0
        self.say("👋 Liguei-me. Estou a vigiar " + ("os sites construpilot.pt e construpilot.fr." if self.cfg.role == "construpilot"
                 else "a Aurora (a GPU, o porteiro e os modelos)."), "arranque")
        while True:
            t = time.time()
            try:
                if t - hb > self.cfg.heartbeat_every:
                    hb = t
                    await self.watch_peer()
                if t - fl > 5:
                    fl = t
                    await self.flush_feed()
                if t - od > 10:
                    od = t
                    await self.poll_orders()
                n0 = self.now()
                if (n0.hour, n0.minute) >= BOM_DIA and n0.hour < 7 and self.last.get("bomdia") != n0.date():
                    self.last["bomdia"] = n0.date()
                    self.bom_dia()
                if t - self.last["probe"] > self.cfg.probe_every:
                    self.last["probe"] = t
                    await self.tick()
                if t - self.last["night"] > 600:
                    self.last["night"] = t
                    self.start_night()
                if t - self.last["status"] > 3600:
                    self.last["status"] = t
                    await self.publish_status()
                if self.now().hour == 23 and t - self.last["lessons"] > 20 * 3600:
                    await self.export_lessons()
                    self.last["lessons"] = t
                n = self.now()
                if (self.cfg.role == "construpilot" and (n.hour, n.minute) >= PREDAWN and n.hour < 4
                        and self.last.get("predawn_day") != n.date()):
                    self.last["predawn_day"] = n.date()
                    self.system._last_smoke = time.time()   # o teste diário substitui a bancada simples desta noite
                    asyncio.create_task(self.teste_diario())
                if (self.cfg.role == "aurora" and self.mem.tunable("teste.dia", 0) != float(n.strftime("%Y%m%d"))
                        and 7 <= n.hour < 23 and t - self.last.get("teste_tentativa", 0) > 900):
                    self.last["teste_tentativa"] = t
                    if await self.system.gpu_on():      # só quando a GPU já está ligada: o teste nunca a acorda
                        asyncio.create_task(self.teste_diario())
                if t - self.last["improve"] > 7 * 86400:
                    self.last["improve"] = t
                    self.self_improve()
            except Exception as e:  # noqa: BLE001 — o agente nunca morre por uma sonda
                self.mem.log("erro", f"{type(e).__name__}: {e}"[:300])
            await asyncio.sleep(5)
