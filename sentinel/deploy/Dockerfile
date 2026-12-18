# Sentinela — imagem única para os dois agentes (o papel vem de SENTINEL_ROLE)
FROM docker:27-cli AS dockercli
FROM python:3.12-slim
RUN apt-get update && apt-get install -y --no-install-recommends git openssh-client curl ca-certificates procps \
    && rm -rf /var/lib/apt/lists/*
COPY --from=dockercli /usr/local/bin/docker /usr/local/bin/docker
COPY --from=dockercli /usr/local/libexec/docker/cli-plugins/docker-compose /usr/local/libexec/docker/cli-plugins/docker-compose
RUN pip install --no-cache-dir fastapi==0.115.* uvicorn==0.32.* httpx==0.27.*
WORKDIR /srv
COPY sentinel /srv/sentinel
HEALTHCHECK --interval=30s --timeout=5s CMD curl -fs http://127.0.0.1:${SENTINEL_PORT:-8890}/health || exit 1
CMD ["python", "-m", "sentinel"]
