FROM node:22-bookworm-slim AS ui
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PUBLIC_DEMO=true COOKIE_SECURE=true STORAGE_ROOT=/var/eaw
WORKDIR /workspace/backend
ENV MINILM_DIR=/opt/minilm OMP_NUM_THREADS=1 OPENBLAS_NUM_THREADS=1 RAYON_NUM_THREADS=1 TOKENIZERS_PARALLELISM=false MALLOC_ARENA_MAX=2
COPY backend/requirements.txt backend/requirements.lock backend/requirements-portfolio.txt backend/fetch_minilm.py ./
RUN apt-get update && apt-get install -y --no-install-recommends libgomp1 ca-certificates && rm -rf /var/lib/apt/lists/*
RUN pip install --no-cache-dir -r requirements-portfolio.txt -c requirements.lock \
    && python fetch_minilm.py \
    && useradd --create-home --uid 10001 workspace \
    && mkdir -p /var/eaw && chown workspace:workspace /var/eaw
COPY backend/app/ ./app/
COPY backend/samples/ ./samples/
COPY --from=ui /src/dist /workspace/frontend/dist
USER workspace
RUN python -c "from app.ai.embeddings.compact import MiniLM; import chromadb; assert len(MiniLM().embed_text('hello')) == 384"
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
