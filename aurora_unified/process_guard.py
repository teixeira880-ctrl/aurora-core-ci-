"""F1-P1: quotas, pedidos em curso (_inflight), limites do vídeo e da pesquisa web vivem em memória de UM processo.
Com vários processos do Gateway cada um teria os seus contadores e os limites multiplicavam-se. Até esse estado passar
para armazenamento partilhado, o Gateway recusa arrancar com mais de um processo."""
import os


def check(env=None):
    env = os.environ if env is None else env
    for k in ("WEB_CONCURRENCY", "UVICORN_WORKERS", "GUNICORN_WORKERS", "AUA_WORKERS"):
        v = (env.get(k) or "").strip()
        if v.isdigit() and int(v) > 1:
            raise SystemExit("Gateway: %s=%s recusado. Quotas e limites estão em memória de um só processo (F1-P1); "
                             "usar um processo ou mover primeiro o estado para armazenamento partilhado." % (k, v))
