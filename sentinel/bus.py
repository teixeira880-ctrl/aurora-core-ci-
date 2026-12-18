"""Barramento entre as duas Sentinelas: HTTP + HMAC-SHA256 (corpo, hora, nonce). Mensagens com mais de 120 s ou
com nonce repetido são recusadas (anti-repetição).

Tipos: heartbeat · incident (aviso ao outro sistema) · fix_request (pedido para corrigir o código do outro) ·
fix_result · lesson (partilha de aprendizagem: assinatura → ação que resultou) · ack
"""
from __future__ import annotations

import hashlib
import hmac
import json
import secrets
import time
from collections import OrderedDict

import httpx

MAX_SKEW = 120
TYPES = {"heartbeat", "incident", "fix_request", "fix_result", "lesson", "ack"}


def sign(secret: str, body: bytes, ts: str, nonce: str) -> str:
    return hmac.new(secret.encode(), ts.encode() + b"." + nonce.encode() + b"." + body, hashlib.sha256).hexdigest()


class Bus:
    def __init__(self, me: str, secret: str, peer_url: str):
        if not secret or len(secret) < 32:
            raise ValueError("SENTINEL_BUS_SECRET tem de ter pelo menos 32 caracteres")
        self.me, self.secret, self.peer_url = me, secret, peer_url.rstrip("/")
        self._seen: OrderedDict[str, float] = OrderedDict()
        self.last_peer_seen = 0.0

    def envelope(self, kind: str, payload: dict) -> tuple[bytes, dict]:
        if kind not in TYPES:
            raise ValueError(kind)
        body = json.dumps({"from": self.me, "type": kind, "payload": payload, "id": secrets.token_hex(8)},
                          ensure_ascii=False).encode()
        ts, nonce = str(int(time.time())), secrets.token_hex(12)
        return body, {"X-Sentinela-Ts": ts, "X-Sentinela-Nonce": nonce, "X-Sentinela-Sig": sign(self.secret, body, ts, nonce),
                      "Content-Type": "application/json"}

    async def send(self, kind: str, payload: dict, timeout: float = 10) -> bool:
        if not self.peer_url:
            return False
        body, headers = self.envelope(kind, payload)
        try:
            async with httpx.AsyncClient(timeout=timeout) as c:
                r = await c.post(self.peer_url + "/bus", content=body, headers=headers)
                return r.status_code == 200
        except httpx.HTTPError:
            return False

    def verify(self, body: bytes, headers) -> dict:
        ts, nonce, sig = (headers.get("X-Sentinela-Ts", ""), headers.get("X-Sentinela-Nonce", ""), headers.get("X-Sentinela-Sig", ""))
        if not (ts.isdigit() and nonce and sig):
            raise PermissionError("cabeçalhos em falta")
        if abs(time.time() - int(ts)) > MAX_SKEW:
            raise PermissionError("mensagem fora de tempo")
        if not hmac.compare_digest(sign(self.secret, body, ts, nonce), sig):
            raise PermissionError("assinatura inválida")
        if nonce in self._seen:
            raise PermissionError("mensagem repetida")
        self._seen[nonce] = time.time()
        while len(self._seen) > 5000:
            self._seen.popitem(last=False)
        msg = json.loads(body)
        if msg.get("type") not in TYPES or msg.get("from") == self.me:
            raise PermissionError("tipo ou origem inválidos")
        self.last_peer_seen = time.time()
        return msg
