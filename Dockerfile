FROM node:24-bookworm-slim@sha256:115c0283a4266dd3efe6c0cd3841738842d8fd66fb8b4fd2eebbaee2ff7d27b8 AS ui
WORKDIR /ui
COPY frontend/ ./
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export NODE_EXTRA_CA_CERTS=/run/secrets/proxy_ca; fi && npm ci && npm run build

FROM python:3.12-slim-bookworm@sha256:44cf1793efa7c7a476bb0f2cff81443f4a072c90c1cb127e2924933daa3e8c64 AS runtime
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 UV_NO_CACHE=1
COPY . .
COPY --from=ui /ui/dist ./frontend/dist
RUN --mount=type=secret,id=proxy_ca \
    if [ -f /run/secrets/proxy_ca ]; then export PIP_CERT=/run/secrets/proxy_ca SSL_CERT_FILE=/run/secrets/proxy_ca; fi && \
    pip install --no-cache-dir uv==0.12.23 && useradd --create-home --uid 10001 quantflow && \
    chmod -R a+rX /app && uv sync --frozen --no-dev && mkdir -m 700 var && chown quantflow var
USER quantflow
EXPOSE 3000
CMD ["python","-m","uvicorn","backend.app:app","--host","0.0.0.0","--port","3000","--no-access-log"]
