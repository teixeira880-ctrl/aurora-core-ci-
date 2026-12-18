"""python -m sentinel  — arranca o agente definido por SENTINEL_ROLE (construpilot | aurora)."""
import asyncio

import uvicorn

from .agent import Agent
from .config import Config
from .web import build_app


async def main() -> None:
    cfg = Config()
    if cfg.role in ("aurora-dev", "design"):
        from fastapi import FastAPI
        from .extra import AuroraDev, Design
        ag = (AuroraDev if cfg.role == "aurora-dev" else Design)(cfg)
        app = FastAPI(docs_url=None, redoc_url=None, openapi_url=None)
        app.get("/health")(lambda: {"ok": True, "papel": cfg.role})
        server = uvicorn.Server(uvicorn.Config(app, host="0.0.0.0", port=cfg.listen_port, log_level="warning"))
        await asyncio.gather(server.serve(), ag.run_forever())
        return
    agent = Agent(cfg)
    server = uvicorn.Server(uvicorn.Config(build_app(agent), host="0.0.0.0", port=cfg.listen_port, log_level="warning"))
    await asyncio.gather(server.serve(), agent.run_forever())


if __name__ == "__main__":
    asyncio.run(main())
