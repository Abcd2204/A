FROM node:24-bookworm-slim AS ui
WORKDIR /ui
COPY frontend/package*.json ./
RUN npm ci
COPY frontend/ ./
RUN npm run build

FROM python:3.12-slim-bookworm AS runtime
WORKDIR /app
ENV PATH="/app/.venv/bin:$PATH" PYTHONDONTWRITEBYTECODE=1 UV_NO_CACHE=1
RUN pip install --no-cache-dir uv==0.12.23 && useradd --create-home --uid 10001 quantflow
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev && mkdir var && chown quantflow var
COPY . .
COPY --from=ui /ui/dist ./frontend/dist
RUN chmod -R a+rX backend backtesting config data execution features frontend models monitoring portfolio prop research risk scripts strategies uv.lock pyproject.toml && chmod 700 var
USER quantflow
EXPOSE 3000
CMD ["python","-m","uvicorn","backend.app:app","--host","0.0.0.0","--port","3000","--no-access-log"]
