"""GitHub: PRs, etiquetas e a issue «Sentinela — estado», que é o canal de supervisão do Claude.

Etiquetas:
  sentinela        — PR aberto por um agente
  aguarda-claude   — à espera da revisão do Claude (tarefa agendada)
  claude-aprovado  — o Claude aprovou: pode entrar na janela noturna (se o repositório permitir merge automático)
  claude-recusado  — o Claude recusou: o agente fecha o PR e regista a lição
"""
from __future__ import annotations

import base64

import httpx

API = "https://api.github.com"
LABELS = {"sentinela": "5b8c5a", "aguarda-claude": "d4a017", "claude-aprovado": "2e7d32", "claude-recusado": "b71c1c",
          "martinho-aprovado": "1b5e20", "martinho-recusado": "7f0000"}
STATUS_TITLE = "Sentinela — estado"


class GitHub:
    def __init__(self, token: str):
        self.token = token
        self.h = {"Authorization": "Bearer " + token, "Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}

    def git_auth_header(self) -> str:
        return "Authorization: Basic " + base64.b64encode(("x-access-token:" + self.token).encode()).decode()

    async def _req(self, method: str, path: str, **kw):
        async with httpx.AsyncClient(timeout=30) as c:
            r = await c.request(method, API + path, headers=self.h, **kw)
            if r.status_code >= 400:
                raise RuntimeError(f"GitHub {method} {path} -> {r.status_code}: {r.text[:200]}")
            return r.json() if r.content else {}

    async def ensure_labels(self, repo: str) -> None:
        for name, color in LABELS.items():
            try:
                await self._req("POST", f"/repos/{repo}/labels", json={"name": name, "color": color})
            except RuntimeError:
                pass  # já existe

    async def open_pr(self, repo: str, head: str, base: str, title: str, body: str) -> dict:
        pr = await self._req("POST", f"/repos/{repo}/pulls", json={"title": title, "head": head, "base": base, "body": body})
        await self._req("POST", f"/repos/{repo}/issues/{pr['number']}/labels", json={"labels": ["sentinela", "aguarda-claude"]})
        return pr

    async def sentinel_prs(self, repo: str, state: str = "open") -> list[dict]:
        prs = await self._req("GET", f"/repos/{repo}/pulls", params={"state": state, "per_page": 50})
        return [p for p in prs if any(l["name"] == "sentinela" for l in p.get("labels", []))]

    @staticmethod
    def labels(pr: dict) -> set[str]:
        return {l["name"] for l in pr.get("labels", [])}

    async def merge(self, repo: str, number: int, title: str) -> bool:
        try:
            await self._req("PUT", f"/repos/{repo}/pulls/{number}/merge", json={"merge_method": "squash", "commit_title": title})
            return True
        except RuntimeError:
            return False

    async def comment(self, repo: str, number: int, text: str) -> None:
        await self._req("POST", f"/repos/{repo}/issues/{number}/comments", json={"body": text})

    async def last_comment(self, repo: str, number: int) -> str:
        cs = await self._req("GET", f"/repos/{repo}/issues/{number}/comments", params={"per_page": 100})
        return cs[-1]["body"] if cs else ""

    async def add_label(self, repo: str, number: int, label: str) -> None:
        await self._req("POST", f"/repos/{repo}/issues/{number}/labels", json={"labels": [label]})

    async def close(self, repo: str, number: int) -> None:
        await self._req("PATCH", f"/repos/{repo}/pulls/{number}", json={"state": "closed"})

    async def upsert_status(self, repo: str, who: str, body: str) -> None:
        """Uma issue por agente («Sentinela — estado (construpilot)»), com o corpo substituído a cada atualização."""
        title = f"{STATUS_TITLE} ({who})"
        issues = await self._req("GET", f"/repos/{repo}/issues", params={"state": "open", "labels": "sentinela", "per_page": 50})
        cur = next((i for i in issues if i["title"] == title), None)
        if cur:
            await self._req("PATCH", f"/repos/{repo}/issues/{cur['number']}", json={"body": body})
        else:
            await self._req("POST", f"/repos/{repo}/issues", json={"title": title, "body": body, "labels": ["sentinela"]})
