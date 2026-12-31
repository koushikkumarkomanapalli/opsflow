# OpsFlow backend image. NOTE: not built/verified in the dev environment
# (no docker available there); standard python-slim shape, verify on first
# build in CI or locally with docker.
FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PORT=8000 \
    OPSFLOW_DB=/data/opsflow.db OPSFLOW_DOCSTORE=/data/opsflow_docstore.json

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

COPY app ./app
# React build: frontend/dist must be built first (cd frontend && npm run build);
# if present in the build context it
# is served at / (app/main.py checks at runtime); otherwise vanilla UI.
COPY frontend/dist ./frontend/dist

RUN useradd --create-home --uid 10001 opsflow \
    && mkdir -p /data && chown opsflow:opsflow /data
USER opsflow
VOLUME ["/data"]
EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request,os; urllib.request.urlopen(f'http://127.0.0.1:{os.environ.get(\"PORT\",\"8000\")}/health', timeout=3)" || exit 1

CMD ["sh", "-c", "uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
