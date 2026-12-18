"""Os dois agentes de melhoria contínua, 24/24h, que escrevem na mesma conversa fixa:

- «Aurora Dev» — avalia a Aurora com problemas de construção verificados e prepara exemplos certos para ela aprender.
- «Design» — percorre o ConstruPilot como utilizador e propõe o que simplificar e melhorar, por ordem de impacto.

Ambos só leem/medem e propõem; nenhum altera código ou dados de clientes. As correções de código continuam a passar
pelos PR da Sentinela e pela revisão do Claude.
"""
from __future__ import annotations

import asyncio
import json
import re
import time
from datetime import datetime
from zoneinfo import ZoneInfo

from . import design as DS
from . import dev_aurora as DV
from .brain import Brain
from .conversa import Conversa
from .github import GitHub
from .memory import Memory
from .systems import Aurora, ConstruPilot, Shell


class Base:
    nome = ""
    chamado = re.compile(r"$^")

    def __init__(self, cfg, shell: Shell | None = None, brain: Brain | None = None):
        self.cfg, self.sh = cfg, shell or Shell()
        self.mem = Memory(cfg.data_dir / "memoria.sqlite")
        self.brain = brain or Brain(cfg.llm_base, cfg.llm_key, cfg.llm_model)
        self.conv = Conversa(cfg.feed_url or cfg.aurora_public, cfg.aurora_key)
        self.gh = GitHub(cfg.github_token) if cfg.github_token else None
        self.ultimo = ""

    def now(self):
        return datetime.now(ZoneInfo(self.cfg.tz))

    def say(self, texto: str, tipo: str = "info") -> None:
        self.mem.say(self.nome, texto, tipo, "")

    async def flush(self) -> None:
        msgs = self.mem.feed_unsent()
        if msgs and await self.conv.publicar(msgs):
            self.mem.feed_mark_sent([m["id"] for m in msgs])

    async def ordens(self) -> None:
        desde = int(self.mem.tunable("ordens.desde", 0))
        for o in await self.conv.ordens(desde):
            self.mem.set_tunable("ordens.desde", float(o["id"]))
            if desde and self.chamado.search(o.get("texto", "")):
                self.say("💬 " + (self.ultimo or "Ainda não tenho resultados; estou na primeira ronda."), "resposta")

    async def ciclo(self) -> None:          # implementado por cada agente
        raise NotImplementedError

    async def run_forever(self) -> None:
        self.say(f"👋 Liguei-me. {self.apresentacao}", "arranque")
        if not self.mem.tunable("ordens.desde", 0):
            # não responder a mensagens antigas da conversa
            ant = await self.conv.ordens(0)
            if ant:
                self.mem.set_tunable("ordens.desde", float(ant[-1]["id"]))
        t_fl = t_or = 0.0
        while True:
            t = time.time()
            try:
                if t - t_fl > 5:
                    t_fl = t
                    await self.flush()
                if t - t_or > 15:
                    t_or = t
                    await self.ordens()
                await self.ciclo()
            except Exception as e:  # noqa: BLE001
                self.mem.log("erro", f"{type(e).__name__}: {e}"[:300])
            await asyncio.sleep(5)


# ====================================================================================== Aurora Dev
class AuroraDev(Base):
    nome = "Aurora Dev"
    chamado = re.compile(r"aurora dev|aprendiza|desenvolvimento|treino", re.I)
    apresentacao = ("Avalio a Aurora de 10 em 10 minutos com contas de construção cuja resposta certa eu calculo, e preparo exemplos "
                    "verificados para ela aprender onde falha. Só trabalho com a GPU já ligada e fora do treino noturno.")
    POR_RONDA = 16                 # aprendizagem intensiva (pedido do Martinho, 14/12)
    EXEMPLOS_POR_FALHA = 50
    MAX_EXEMPLOS_DIA = 3000
    INTERVALO = 600                # uma ronda a cada 10 min enquanto a GPU estiver ligada

    def __init__(self, cfg, shell=None, brain=None):
        super().__init__(cfg, shell, brain)
        self.aurora = Aurora(cfg, self.mem, self.sh)
        self.t_ronda = 0.0

    async def ciclo(self) -> None:
        n = self.now()
        if n.hour < 4 or time.time() - self.t_ronda < self.INTERVALO:       # 00h–04h é do treino noturno
            if n.hour == 8 and self.mem.tunable("resumo.dia", 0) != float(n.strftime("%Y%m%d")):
                self.mem.set_tunable("resumo.dia", float(n.strftime("%Y%m%d")))
                self.resumo_diario()
            return
        self.t_ronda = time.time()
        if not self.cfg.aurora_public or not self.cfg.aurora_key or self.cfg.aurora_status_cmd:
            return
        if not await self.aurora.gpu_on():
            return
        await self.ronda()

    async def ronda(self) -> dict:
        import random
        semente = int(time.time())
        rng = random.Random(semente)
        probs = [DV.problema(DV.TIPOS[i % len(DV.TIPOS)], rng, "pt" if i % 2 == 0 else "fr") for i in range(self.POR_RONDA)]
        res = await DV.avaliar(self.cfg.aurora_public, self.cfg.aurora_key, self.cfg.llm_model, probs)
        if all(r["s"] != 200 for r in res):
            if self.now().minute < 10:
                self.say("⚠ Não consegui falar com a Aurora nesta ronda (sem resposta do modelo). Continuo a tentar de 10 em 10 minutos.", "problema")
            return {"bons": 0, "total": len(res)}
        bons = sum(r["ok"] for r in res)
        falhas = sorted({r["tipo"] for r in res if r["s"] == 200 and not r["ok"]})
        antes = self.mem.tunable("ult.bons", -1)
        self.mem.set_tunable("ult.bons", bons)
        self.mem.log("ronda", json.dumps({"bons": bons, "total": len(res), "falhas": falhas}))
        gerados = 0
        hoje = self.now().strftime("%Y%m%d")
        ja = self.mem.tunable(f"exemplos.{hoje}", 0)
        if falhas and ja < self.MAX_EXEMPLOS_DIA:
            linhas = [json.dumps(e, ensure_ascii=False) for t in falhas for e in DV.exemplos_treino(t, self.EXEMPLOS_POR_FALHA, semente + hash(t) % 997)]
            linhas = linhas[:max(0, self.MAX_EXEMPLOS_DIA - int(ja))]
            local = self.cfg.data_dir / f"aurora_dev_{hoje}.jsonl"
            with open(local, "a", encoding="utf-8") as f:
                f.write("\n".join(linhas) + "\n")
            gerados = len(linhas)
            self.mem.set_tunable(f"exemplos.{hoje}", ja + gerados)
        txt = (f"📈 Ronda de avaliação: a Aurora acertou {bons} de {len(res)} contas de construção"
               + (f" (antes: {int(antes)} de {len(res)})" if antes >= 0 else "") + ". "
               + ("Falhou em: " + ", ".join(DV.NOME_TIPO[t] for t in falhas) + ". " if falhas else "Acertou em todos os tipos. ")
               + (f"Preparei {gerados} exemplos resolvidos e verificados desses tipos para ela aprender." if gerados else ""))
        self.ultimo = txt
        if antes < 0 or bons < antes - 2 or self.now().minute < 10:   # resumo 1×/hora; alarme logo se cair muito
            self.say(txt, "teste" if bons == len(res) else "alarme" if bons < antes else "teste")
        return {"bons": bons, "total": len(res), "falhas": falhas, "gerados": gerados}

    def resumo_diario(self) -> None:
        rondas = [json.loads(e["text"]) for e in self.mem.events(200) if e["kind"] == "ronda" and time.time() - e["ts"] < 86400]
        if not rondas:
            self.say("☀ Ontem a GPU não esteve ligada fora do treino noturno, por isso não houve rondas de avaliação.", "resumo")
            return
        media = sum(r["bons"] for r in rondas) / len(rondas)
        tipos = {}
        for r in rondas:
            for t in r["falhas"]:
                tipos[t] = tipos.get(t, 0) + 1
        piores = ", ".join(f"{DV.NOME_TIPO[t]} ({n}×)" for t, n in sorted(tipos.items(), key=lambda x: -x[1])[:3]) or "nenhum"
        ex = int(self.mem.tunable(f"exemplos.{(self.now()).strftime('%Y%m%d')}", 0))
        self.say(f"☀ Aprendizagem nas últimas 24 h: {len(rondas)} rondas, média de {media:.1f} de {rondas[0]['total']} certas. "
                 f"Pontos fracos: {piores}. Exemplos verificados preparados: {ex}.", "resumo")


# ====================================================================================== Design
class Design(Base):
    nome = "Design"
    chamado = re.compile(r"\bdesign\b|simplific|ergonom", re.I)
    apresentacao = ("Percorro o construpilot.pt e o construpilot.fr como um utilizador, no computador e no telemóvel, e digo-te o que "
                    "simplificar e melhorar primeiro: páginas lentas, erros, ecrãs que não cabem no telemóvel, botões pequenos, "
                    "páginas carregadas e palavras na língua errada.")
    INTERVALO = 6 * 3600

    def __init__(self, cfg, shell=None, brain=None):
        super().__init__(cfg, shell, brain)
        self.cp = ConstruPilot(cfg, self.mem, self.sh)
        self.t_ronda = time.time() - self.INTERVALO + 600         # primeira ronda 10 min depois de arrancar

    async def ciclo(self) -> None:
        if time.time() - self.t_ronda < self.INTERVALO:
            return
        self.t_ronda = time.time()
        if await self.cp.deploy_em_curso():
            self.t_ronda = time.time() - self.INTERVALO + 900
            return
        await self.ronda()

    async def ronda(self, limite: int | None = None) -> list[tuple[int, str]]:
        todos = []
        for url in self.cfg.cp_sites:
            site = self.cp.site_key(url)
            # Public-only until a dedicated, least-privilege test login exists.
            tok = None
            paginas = ["/"]
            med = await DS.auditar(url, site, paginas, tok)
            todos += DS.problemas(site, med)
            self.mem.log("ronda", json.dumps({"site": site, "paginas": len(paginas), "medicoes": len(med), "sessao": bool(tok)}))
        f_ult = self.cfg.data_dir / "design_ultimos.json"
        try:
            anteriores = set(json.loads(f_ult.read_text()))
        except (OSError, ValueError):
            anteriores = set()
        novos = [f for p, f in todos if f not in anteriores]
        resolvidos = len(anteriores - {f for _, f in todos})
        f_ult.write_text(json.dumps([f for _, f in todos], ensure_ascii=False))
        topo = "\n".join(f"• {f}" for p, f in todos[:8]) or "• nada a assinalar"
        self.ultimo = (f"🎨 Ronda de design: {len(todos)} pontos a melhorar nos dois sites ({len(novos)} novos, {resolvidos} resolvidos desde "
                       f"a última ronda). Os mais importantes para quem usa:\n{topo}")
        self.say(self.ultimo, "melhoria")
        if todos:
            txt = await self.brain.chat("És a Aurora, especialista em design de produto e simplicidade. Com base APENAS nestas medições reais do "
                                        "ConstruPilot, escreve em português de Portugal, sem código, no máximo 5 propostas concretas de "
                                        "simplificação ou de funções que poupem tempo ao utilizador, por ordem de impacto.",
                                        "\n".join(f for _, f in todos[:60]), 700)
            txt = re.sub(r"<think>.*?</think>", "", txt or "", flags=re.S).strip()
            if txt:
                self.say("💡 Propostas de simplificação:\n" + txt, "melhoria")
            if self.gh:
                try:
                    corpo = (f"Atualizado {self.now():%d/%m/%Y %H:%M} pelo agente Design da Sentinela. Lista ordenada pelo impacto para quem usa.\n\n"
                             + "\n".join(f"- [{p}] {f}" for p, f in todos[:150])
                             + ("\n\n### Propostas da Aurora\n" + txt if txt else ""))
                    await self._issue(corpo)
                except RuntimeError as e:
                    self.mem.log("github", str(e)[:200])
        return todos

    async def _issue(self, corpo: str) -> None:
        repo, titulo = "teixeira880-ctrl/constrpilot-pt-CLT", "Design — propostas da Sentinela (construpilot.pt e .fr)"
        iss = await self.gh._req("GET", f"/repos/{repo}/issues", params={"state": "open", "labels": "sentinela", "per_page": 50})
        cur = next((i for i in iss if i["title"] == titulo), None)
        if cur:
            await self.gh._req("PATCH", f"/repos/{repo}/issues/{cur['number']}", json={"body": corpo})
        else:
            await self.gh._req("POST", f"/repos/{repo}/issues", json={"title": titulo, "body": corpo, "labels": ["sentinela"]})
