FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY frontend/package*.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/index.html frontend/tsconfig.json frontend/vite.config.ts ./
COPY frontend/src/ ./src/
RUN npm run build

FROM python:3.13-slim-bookworm
ENV PYTHONUTF8=1 PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1
WORKDIR /atlas/backend
COPY backend/requirements.txt ./
RUN python -m pip install --no-cache-dir -r requirements.txt && python -m pip check
COPY backend/local_app.py backend/check_local.py backend/evaluate.py backend/evaluate_guides.py ./
COPY backend/knowledge/*.jsonl ./knowledge/
COPY backend/app/ ./app/
COPY --from=web /web/dist /atlas/frontend/dist
RUN groupadd --gid 10001 atlas && useradd --create-home --uid 10001 --gid atlas atlas \
    && install -d -o atlas -g atlas /atlas/backend/runtime
USER atlas
RUN python check_local.py
EXPOSE 8130
HEALTHCHECK --interval=10s --timeout=4s --start-period=30s --retries=5 \
    CMD ["python", "-c", "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8130/health', timeout=3).close()"]
CMD ["python","-m","uvicorn","local_app:app","--host","0.0.0.0","--port","8130","--no-access-log"]
