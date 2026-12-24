FROM node:22-bookworm-slim AS ui
WORKDIR /src
COPY frontend/package.json frontend/package-lock.json ./
RUN npm ci --no-audit --no-fund
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm
ENV PYTHONDONTWRITEBYTECODE=1 PYTHONUNBUFFERED=1 PUBLIC_DEMO=true COOKIE_SECURE=true STORAGE_ROOT=/var/eaw
WORKDIR /workspace/backend
COPY backend/requirements.txt backend/requirements.lock ./
RUN pip install --no-cache-dir -r requirements.txt -c requirements.lock \
    && useradd --create-home --uid 10001 workspace \
    && mkdir -p /var/eaw && chown workspace:workspace /var/eaw
COPY backend/app/ ./app/
COPY backend/samples/ ./samples/
COPY --from=ui /src/dist /workspace/frontend/dist
USER workspace
EXPOSE 8000
CMD ["sh", "-c", "exec python -m uvicorn app.main:app --host 0.0.0.0 --port ${PORT:-8000}"]
