FROM python:3.12-slim
RUN python -m pip install --timeout 120 --retries 5 --disable-pip-version-check --no-cache-dir --only-binary=:all: uv==0.13.15
WORKDIR /app
COPY pyproject.toml uv.lock README.md ./
COPY api_server api_server
COPY arx_cli arx_cli
COPY kernel kernel
COPY modules modules
COPY alembic alembic
COPY alembic.ini .
RUN mkdir -p /var/lib/arxmod && UV_HTTP_TIMEOUT=120 uv sync --frozen --no-dev --no-editable && useradd --create-home app && chown app:app /var/lib/arxmod
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1
USER app
EXPOSE 8000
CMD ["uvicorn","api_server:app","--host","0.0.0.0","--port","8000"]
