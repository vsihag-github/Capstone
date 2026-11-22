# One image, three roles (shop, investigator, UI): the command chosen in docker-compose.yml decides the role.
# Secrets are never baked in: keys arrive as environment variables at run time (see docker-compose.yml and .env.example).
FROM python:3.12-slim AS build
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never PIP_NO_CACHE_DIR=1
RUN pip install --no-cache-dir uv
WORKDIR /app
# dependencies first (cached until the lock file changes); public PyPI only, lock file must agree with pyproject.toml
COPY pyproject.toml uv.lock README.md .python-version ./
RUN uv sync --locked --no-dev --group ui --no-install-project
COPY src ./src
COPY spec ./spec
COPY corpus ./corpus
RUN uv sync --locked --no-dev --group ui

FROM python:3.12-slim
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 RCA_DATA_DIR=/app/data
# curl is only for the container health checks
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 rca && mkdir -p /app/data /app/models && chown -R rca /app/data /app/models
WORKDIR /app
COPY --from=build --chown=rca /app /app
COPY --chown=rca docker/init.sh /usr/local/bin/rca-init
RUN chmod 0755 /usr/local/bin/rca-init
USER rca
VOLUME ["/app/data"]
EXPOSE 8100 8200 8501
# default role: the front end; compose overrides the command for the shop and the investigator
CMD ["python", "-m", "rca.ui"]
