FROM node:22-alpine AS dashboard
WORKDIR /build
COPY web/package.json web/package-lock.json ./
RUN npm ci
COPY web/index.html web/src.jsx web/style.css web/vite.config.js ./
RUN npm run build

FROM python:3.11-slim
WORKDIR /app
ENV SIM_BIND=0.0.0.0 \
    PYTHONUNBUFFERED=1 \
    PYTHONDONTWRITEBYTECODE=1 \
    OPENBLAS_NUM_THREADS=1 \
    OMP_NUM_THREADS=1
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt
COPY twin twin
COPY data/ data/
COPY public-evidence/ public-evidence/
COPY --from=dashboard /build/dist web/dist
USER 65534
EXPOSE 8000
CMD ["python", "-m", "twin.api"]
