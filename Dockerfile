FROM python:3.12-slim-bookworm AS api
ENV PYTHONUNBUFFERED=1 PYTHONDONTWRITEBYTECODE=1 SVR_DATA=/data SVR_MODELS=/models
WORKDIR /srv
COPY requirements-api.txt .
RUN pip install --no-cache-dir -r requirements-api.txt && useradd -u 10001 --create-home svr && mkdir /data /models && chown svr:svr /data /models
COPY app ./app
COPY scripts ./scripts
USER svr
CMD ["uvicorn","app.api:create_app","--factory","--host","0.0.0.0","--port","8000","--forwarded-allow-ips","*"]

FROM api AS worker
USER root
ENV PYTHONPATH=/opt/uvr:/srv OMP_NUM_THREADS=2 OPENBLAS_NUM_THREADS=1
RUN apt-get update && apt-get install -y --no-install-recommends git ffmpeg libsndfile1 libsamplerate0 ca-certificates && rm -rf /var/lib/apt/lists/*
RUN git init /opt/uvr && git -C /opt/uvr fetch --depth 1 https://github.com/Anjok07/ultimatevocalremovergui.git d0b7d2a99c4dbf75258deb40e17877717621d638 && git -C /opt/uvr checkout --detach FETCH_HEAD && rm -rf /opt/uvr/.git
COPY requirements-worker.txt .
RUN pip install --no-cache-dir --index-url https://download.pytorch.org/whl/cpu torch==2.10.0 torchaudio==2.10.0 torchvision==0.25.0 && pip install --no-cache-dir -r requirements-worker.txt
USER svr
CMD ["python","-m","app.worker"]

FROM node:24-bookworm-slim AS frontend
WORKDIR /src
COPY web/package*.json ./
RUN npm ci
COPY web/ ./
RUN npm run build

FROM nginx:stable-alpine AS web
COPY deploy/nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=frontend /src/dist /usr/share/nginx/html
