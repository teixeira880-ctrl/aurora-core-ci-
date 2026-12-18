"""Memória que aprende: incidentes por assinatura, ações tentadas e o seu resultado.

Escolha da ação: amostragem de Thompson sobre Beta(sucessos+1, falhas+1) por (assinatura, ação), com uma
prior partilhada por família de sondas — o que resultou num caso parecido é tentado primeiro num caso novo.
As lições resolvidas são exportadas em JSONL para o ciclo noturno da Aurora (dados próprios, sem APIs externas).
"""
from __future__ import annotations

import hashlib
import json
import random
import re
import sqlite3
import time
from pathlib import Path

SCHEMA = """
CREATE TABLE IF NOT EXISTS incidents(id INTEGER PRIMARY KEY, sig TEXT, family TEXT, system TEXT, summary TEXT,
  detail TEXT, opened REAL, closed REAL, status TEXT, source TEXT);
CREATE TABLE IF NOT EXISTS attempts(id INTEGER PRIMARY KEY, incident INTEGER, action TEXT, params TEXT, ts REAL,
  outcome TEXT, note TEXT);
CREATE TABLE IF NOT EXISTS stats(sig TEXT, family TEXT, action TEXT, ok INTEGER DEFAULT 0, ko INTEGER DEFAULT 0,
  PRIMARY KEY(sig, action));
CREATE TABLE IF NOT EXISTS tunables(key TEXT PRIMARY KEY, value REAL, updated REAL);
CREATE TABLE IF NOT EXISTS events(id INTEGER PRIMARY KEY, ts REAL, kind TEXT, text TEXT);
CREATE INDEX IF NOT EXISTS i_inc_sig ON incidents(sig, status);
CREATE TABLE IF NOT EXISTS feed(id INTEGER PRIMARY KEY, ts REAL, autor TEXT, texto TEXT, tipo TEXT, ref TEXT, enviado INTEGER DEFAULT 0);
"""


def signature(family: str, text: str) -> str:
    """Normaliza a mensagem (números, ids, caminhos de linha, horas) para incidentes iguais terem a mesma assinatura."""
    t = text.lower()
    t = re.sub(r"0x[0-9a-f]+|[0-9a-f]{8,}", "#", t)
    t = re.sub(r"line \d+", "line #", t)
    t = re.sub(r"\d+(\.\d+)?", "#", t)
    t = re.sub(r"\s+", " ", t).strip()[:400]
    return family + ":" + hashlib.sha1(t.encode()).hexdigest()[:12]


class Memory:
    def __init__(self, path: Path):
        self.db = sqlite3.connect(str(path), check_same_thread=False)
        self.db.executescript(SCHEMA)
        cols = {r[1] for r in self.db.execute("PRAGMA table_info(incidents)")}
        for c in ("target", "actions"):
            if c not in cols:
                self.db.execute(f"ALTER TABLE incidents ADD COLUMN {c} TEXT DEFAULT ''")
        self.db.commit()

    # ---------- incidentes
    def open_incident(self, system: str, family: str, summary: str, detail: str, source: str = "sonda",
                      target: str = "", actions: list[str] | None = None) -> tuple[int, bool]:
        """Devolve (id, novo). Um incidente aberto com a mesma assinatura é reutilizado."""
        sig = signature(family, summary)
        row = self.db.execute("SELECT id FROM incidents WHERE sig=? AND status='aberto'", (sig,)).fetchone()
        if row:
            return row[0], False
        cur = self.db.execute("INSERT INTO incidents(sig,family,system,summary,detail,opened,status,source,target,actions) "
                              "VALUES(?,?,?,?,?,?,?,?,?,?)", (sig, family, system, summary[:500], detail[:20000], time.time(),
                                                               "aberto", source, target, json.dumps(actions or [])))
        self.db.commit()
        return cur.lastrowid, True

    def incident(self, iid: int) -> dict | None:
        r = self.db.execute("SELECT id,sig,family,system,summary,detail,opened,closed,status,source,target,actions FROM incidents "
                            "WHERE id=?", (iid,)).fetchone()
        if not r:
            return None
        d = dict(zip(("id", "sig", "family", "system", "summary", "detail", "opened", "closed", "status", "source", "target", "actions"), r))
        try:
            d["actions"] = json.loads(d["actions"] or "[]")
        except ValueError:
            d["actions"] = []
        return d

    def close_incident(self, iid: int, status: str = "resolvido") -> None:
        self.db.execute("UPDATE incidents SET status=?, closed=? WHERE id=?", (status, time.time(), iid))
        self.db.commit()

    def open_incidents(self, system: str | None = None) -> list[dict]:
        q = "SELECT id FROM incidents WHERE status='aberto'" + (" AND system=?" if system else "") + " ORDER BY opened"
        return [self.incident(r[0]) for r in self.db.execute(q, (system,) if system else ())]

    def recent(self, n: int = 50) -> list[dict]:
        return [self.incident(r[0]) for r in self.db.execute("SELECT id FROM incidents ORDER BY id DESC LIMIT ?", (n,))]

    # ---------- tentativas e aprendizagem
    def record(self, iid: int, action: str, params: dict, outcome: str, note: str = "") -> None:
        """outcome: ok | ko | pendente. Só ok/ko alimentam as estatísticas."""
        inc = self.incident(iid)
        self.db.execute("INSERT INTO attempts(incident,action,params,ts,outcome,note) VALUES(?,?,?,?,?,?)",
                        (iid, action, json.dumps(params, ensure_ascii=False), time.time(), outcome, note[:2000]))
        if inc and outcome in ("ok", "ko"):
            col = "ok" if outcome == "ok" else "ko"
            self.db.execute("INSERT INTO stats(sig,family,action) VALUES(?,?,?) ON CONFLICT(sig,action) DO NOTHING",
                            (inc["sig"], inc["family"], action))
            self.db.execute(f"UPDATE stats SET {col}={col}+1 WHERE sig=? AND action=?", (inc["sig"], action))
        self.db.commit()

    def attempts(self, iid: int) -> list[dict]:
        return [dict(zip(("action", "params", "ts", "outcome", "note"), r)) for r in
                self.db.execute("SELECT action,params,ts,outcome,note FROM attempts WHERE incident=? ORDER BY id", (iid,))]

    def _beta(self, sig: str, family: str, action: str) -> tuple[int, int]:
        r = self.db.execute("SELECT ok,ko FROM stats WHERE sig=? AND action=?", (sig, action)).fetchone()
        f = self.db.execute("SELECT COALESCE(SUM(ok),0),COALESCE(SUM(ko),0) FROM stats WHERE family=? AND action=?",
                            (family, action)).fetchone()
        ok, ko = (r or (0, 0))
        # a experiência da família pesa 1/4 — ajuda nos casos novos sem abafar a experiência própria
        return ok + 1 + f[0] / 4, ko + 1 + f[1] / 4

    def rank_actions(self, iid: int, candidates: list[str], rng: random.Random | None = None) -> list[str]:
        """Ordena as ações candidatas pela probabilidade amostrada de resolver; ações já falhadas neste incidente vão para o fim."""
        inc = self.incident(iid)
        rng = rng or random.Random()
        tried_ko = {a["action"] for a in self.attempts(iid) if a["outcome"] == "ko"}
        scored = []
        for a in candidates:
            al, be = self._beta(inc["sig"], inc["family"], a)
            scored.append((a in tried_ko, -rng.betavariate(al, be), a))
        return [a for _, _, a in sorted(scored)]

    def lessons(self, family: str, action: str = "code_fix", n: int = 5) -> list[str]:
        """Notas das correções que resultaram em incidentes da mesma família (dão contexto aos próximos patches)."""
        rows = self.db.execute("SELECT a.note FROM attempts a JOIN incidents i ON i.id=a.incident WHERE i.family=? AND "
                               "a.action=? AND a.outcome='ok' ORDER BY a.id DESC LIMIT ?", (family, action, n))
        return [r[0] for r in rows]

    def merge_peer_stats(self, sig: str, family: str, action: str, ok: int, ko: int) -> None:
        """Aprendizagem partilhada: a experiência do outro agente entra com metade do peso."""
        self.db.execute("INSERT INTO stats(sig,family,action) VALUES(?,?,?) ON CONFLICT(sig,action) DO NOTHING", (sig, family, action))
        self.db.execute("UPDATE stats SET ok=ok+?, ko=ko+? WHERE sig=? AND action=?", (ok // 2, ko // 2, sig, action))
        self.db.commit()

    def stats_for(self, sig: str) -> list[dict]:
        return [dict(zip(("action", "ok", "ko"), r)) for r in self.db.execute("SELECT action,ok,ko FROM stats WHERE sig=?", (sig,))]

    def success_rate(self, action: str | None = None) -> float:
        q = "SELECT COALESCE(SUM(ok),0), COALESCE(SUM(ko),0) FROM stats" + (" WHERE action=?" if action else "")
        ok, ko = self.db.execute(q, (action,) if action else ()).fetchone()
        return ok / (ok + ko) if ok + ko else 0.0

    # ---------- parâmetros ajustáveis (a auto-melhoria mexe aqui, nunca no código da política)
    def tunable(self, key: str, default: float) -> float:
        r = self.db.execute("SELECT value FROM tunables WHERE key=?", (key,)).fetchone()
        return r[0] if r else default

    def set_tunable(self, key: str, value: float) -> None:
        self.db.execute("INSERT INTO tunables(key,value,updated) VALUES(?,?,?) ON CONFLICT(key) DO UPDATE SET value=?, updated=?",
                        (key, value, time.time(), value, time.time()))
        self.db.commit()

    # ---------- conversa fixa (texto para o Martinho)
    def say(self, autor: str, texto: str, tipo: str = "info", ref: str = "") -> int:
        cur = self.db.execute("INSERT INTO feed(ts,autor,texto,tipo,ref) VALUES(?,?,?,?,?)", (time.time(), autor, texto[:2000], tipo, ref))
        self.db.commit()
        return cur.lastrowid

    def feed(self, since: int = 0, n: int = 200) -> list[dict]:
        rows = self.db.execute("SELECT id,ts,autor,texto,tipo,ref FROM feed WHERE id>? ORDER BY id DESC LIMIT ?", (since, n)).fetchall()
        return [dict(zip(("id", "ts", "autor", "texto", "tipo", "ref"), r)) for r in reversed(rows)]

    def feed_unsent(self, n: int = 50) -> list[dict]:
        rows = self.db.execute("SELECT id,ts,autor,texto,tipo,ref FROM feed WHERE enviado=0 ORDER BY id LIMIT ?", (n,)).fetchall()
        return [dict(zip(("id", "ts", "autor", "texto", "tipo", "ref"), r)) for r in rows]

    def feed_mark_sent(self, ids: list[int]) -> None:
        self.db.executemany("UPDATE feed SET enviado=1 WHERE id=?", [(i,) for i in ids])
        self.db.commit()

    # ---------- diário
    def log(self, kind: str, text: str) -> None:
        self.db.execute("INSERT INTO events(ts,kind,text) VALUES(?,?,?)", (time.time(), kind, text[:2000]))
        self.db.commit()

    def events(self, n: int = 100) -> list[dict]:
        return [dict(zip(("ts", "kind", "text"), r)) for r in
                self.db.execute("SELECT ts,kind,text FROM events ORDER BY id DESC LIMIT ?", (n,))]

    # ---------- lições para o treino noturno da Aurora
    def export_lessons(self, path: Path, since: float = 0) -> int:
        rows = self.db.execute("SELECT id,system,family,summary,detail FROM incidents WHERE status='resolvido' AND closed>?", (since,))
        n = 0
        with open(path, "a", encoding="utf-8") as f:
            for iid, system, family, summary, detail in rows:
                fix = [a for a in self.attempts(iid) if a["outcome"] == "ok"]
                if not fix:
                    continue
                f.write(json.dumps({"messages": [
                    {"role": "system", "content": "És a Sentinela da Aurora: diagnosticas incidentes de produção e escolhes a correção segura."},
                    {"role": "user", "content": f"Sistema: {system}\nSonda: {family}\nSintoma: {summary}\n{detail[:1500]}"},
                    {"role": "assistant", "content": f"Ação: {fix[-1]['action']} {fix[-1]['params']}\n{fix[-1]['note'][:800]}"},
                ], "fonte": "sentinela", "incidente": iid}, ensure_ascii=False) + "\n")
                n += 1
        return n
