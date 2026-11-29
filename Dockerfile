# One image, two roles (shop on 8100, investigator console on 8200): the command in docker-compose.yml decides the role.
# Adapted on 28 Nov 2026 from deepak-m1shra/agentic-ai-capstone (feature/upgrad-endpoints, 4ce7355) to this line's entry points.
# Secrets are never baked in: keys arrive as environment variables at run time (docker-compose.yml reads .env).
FROM python:3.12-slim AS build
ENV UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1 UV_PYTHON_DOWNLOADS=never PIP_NO_CACHE_DIR=1
RUN pip install --no-cache-dir uv
WORKDIR /app
# The versions pinned in uv.lock, installed from public PyPI (the lock's own index is an office-only registry).
COPY pyproject.toml uv.lock README.md ./
RUN uv export --frozen --no-dev --no-hashes --no-emit-project -o /tmp/requirements.txt \
    && uv venv /app/.venv \
    && uv pip install --python /app/.venv/bin/python --index-url https://pypi.org/simple -r /tmp/requirements.txt 'langfuse==5.2.0' 'streamlit>=1.50'
# Editable install: the code finds spec/ and corpus/ relative to the source tree (/app), as in a checkout.
COPY src ./src
RUN uv pip install --python /app/.venv/bin/python --index-url https://pypi.org/simple --no-deps -e .
COPY spec ./spec
COPY corpus ./corpus
COPY models ./models

FROM python:3.12-slim
ENV PATH="/app/.venv/bin:$PATH" PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 RCA_DATA_DIR=/app/data
# curl is only for the container health checks
RUN apt-get update && apt-get install -y --no-install-recommends curl && rm -rf /var/lib/apt/lists/* \
    && useradd --create-home --uid 10001 rca && mkdir -p /app/data && chown -R rca /app/data
WORKDIR /app
COPY --from=build --chown=rca /app /app
COPY --chown=rca docker/init.sh /usr/local/bin/rca-init
RUN chmod 0755 /usr/local/bin/rca-init
USER rca
VOLUME ["/app/data"]
EXPOSE 8100 8200 8501
CMD ["python", "-m", "uvicorn", "rca.console.app:app", "--host", "0.0.0.0", "--port", "8200", "--log-level", "warning"]
