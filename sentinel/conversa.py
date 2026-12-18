"""Caixa de correio da conversa fixa, no porteiro da Aurora (sempre ligado, já validado pela app).

Os agentes publicam as suas mensagens em POST /porteiro/sentinela/publicar e vão buscar as ordens do Martinho a
GET /porteiro/sentinela/ordens. A app lê tudo em GET /porteiro/sentinela/conversa e escreve em POST /porteiro/sentinela/dizer.
Os agentes nunca ficam expostos na internet: só fazem pedidos de saída para o porteiro, com uma chave da Aurora.
"""
from __future__ import annotations

import httpx


class Conversa:
    def __init__(self, base: str, key: str):
        self.base = (base or "").rstrip("/")
        if self.base.endswith("/v1"):
            self.base = self.base[:-3]
        self.h = {"Authorization": "Bearer " + key} if key else {}
        self.ativo = bool(self.base and key)

    async def publicar(self, mensagens: list[dict]) -> bool:
        if not self.ativo or not mensagens:
            return False
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.post(self.base + "/porteiro/sentinela/publicar", headers=self.h,
                                 json={"mensagens": [{k: m[k] for k in ("ts", "autor", "texto", "tipo", "ref")} for m in mensagens]})
                return r.status_code == 200
        except httpx.HTTPError:
            return False

    async def ordens(self, desde: int) -> list[dict]:
        if not self.ativo:
            return []
        try:
            async with httpx.AsyncClient(timeout=15) as c:
                r = await c.get(self.base + "/porteiro/sentinela/ordens", headers=self.h, params={"desde": desde})
                return r.json().get("ordens", []) if r.status_code == 200 else []
        except (httpx.HTTPError, ValueError):
            return []
